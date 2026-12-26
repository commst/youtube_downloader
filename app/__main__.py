"""프로그램의 시작점. 서버를 띄우고 브라우저로 화면을 연다."""

import asyncio
import json
import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import urllib.request
import webbrowser

import uvicorn

from app import system
from app.app import create_app
from app.tools import Tools

PORT = 47820


def running(port: int) -> bool:
    """이 프로그램이 이미 켜져 있는지 본다."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/app", timeout=2) as r:
            return json.load(r).get("app") == system.FOLDER
    except (OSError, ValueError, AttributeError):
        return False


def listen(port: int) -> socket.socket:
    s = socket.socket()
    if not system.WINDOWS:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
    except OSError:  # 다른 프로그램이 쓰고 있으면 빈 곳을 쓴다
        s.bind(("127.0.0.1", 0))
    return s


def open_browser(port: int) -> None:
    if not os.environ.get("DOWNLOADER_NO_BROWSER"):
        webbrowser.open(f"http://127.0.0.1:{port}/")


async def serve(port: int) -> None:
    data = system.data_folder()
    app = create_app(data, system.downloads_folder(), Tools(data / "tools"))
    sock = listen(port)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    while not server.started and not task.done():
        await asyncio.sleep(0.05)
    open_browser(sock.getsockname()[1])
    while not task.done():
        await asyncio.sleep(1)
        if app.state.presence.gone and not app.state.queue.busy:
            server.should_exit = True
    await task


async def check(report: str) -> int:
    """설치 파일을 만든 뒤, 들어 있는 도구가 실제로 움직이는지 적어 남긴다."""
    command = await Tools(system.data_folder() / "tools").command()
    done = subprocess.run([*command, "-v"], capture_output=True, env=system.child_env(), **system.HIDDEN)
    text = (done.stdout + done.stderr).decode(errors="replace")
    with open(report, "w", encoding="utf-8") as f:
        f.write(text)
    return 0 if "exe versions: ffmpeg" in text and "JS runtimes: deno" in text else 1


def main() -> None:
    data = system.data_folder()
    data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.handlers.RotatingFileHandler(data / "log.txt", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    try:
        if "--check" in sys.argv:
            sys.exit(asyncio.run(check(sys.argv[-1])))
        port = int(os.environ.get("DOWNLOADER_PORT", PORT))
        if running(port):
            open_browser(port)
        else:
            asyncio.run(serve(port))
    except Exception:
        logging.exception("프로그램이 멈췄습니다")
        raise


if __name__ == "__main__":
    main()
