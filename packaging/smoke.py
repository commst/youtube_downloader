"""만든 프로그램을 실제로 켜서 확인한다. Windows에서는 설치 파일로 설치한 것을 켠다."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.system import FOLDER, MAC, NAME, SPAWN, desktop_folder, kill_tree  # noqa: E402

URL = "http://127.0.0.1:47820/"


def call(path: str, body: dict | None = None, method: str | None = None) -> tuple[int, dict | None]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, {"X-Downloader": "1", "Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=150) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def main() -> None:
    temp = Path(tempfile.mkdtemp())
    if MAC:
        program = ROOT / "dist" / f"{NAME}.app" / "Contents" / "MacOS" / FOLDER
    else:
        subprocess.run([ROOT / "dist" / f"{FOLDER}-windows-setup.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
        program = Path(os.environ["LOCALAPPDATA"]) / "Programs" / FOLDER / f"{FOLDER}.exe"
    env = {**os.environ, "DOWNLOADER_DATA": str(temp / "data"), "DOWNLOADER_OUTPUT": str(temp / "out"),
           "DOWNLOADER_NO_BROWSER": "1", "DOWNLOADER_FIREFOX": str(temp / "firefox")}

    report = temp / "check.txt"
    code = subprocess.run([program, "--check", report], env=env, timeout=240).returncode
    lines = report.read_text(encoding="utf-8").splitlines() if report.exists() else ["보고서 없음"]
    print(*[x for x in lines if "version" in x or "runtimes" in x or "없음" in x], sep="\n")
    assert code == 0, "\n".join(lines)

    check_window(program, env, temp)

    app = subprocess.Popen([program], env=env)
    try:
        about = wait_for_app()
        print(about)
        assert about["shortcut"]
        with urllib.request.urlopen(URL) as r:
            assert "<title>Youtube Downloader" in r.read().decode()

        status, answer = call("api/shortcut", {})
        assert status == 200, answer
        names = [f.name for f in desktop_folder().iterdir()]
        print("바탕 화면:", names)
        assert any(n.startswith(NAME) for n in names)

        subprocess.run(["pbcopy"] if MAC else ["clip"], input=b"https://youtu.be/jNQXAC9IVRw", check=True)
        status, answer = call("api/clipboard", {})
        print("복사한 링크:", status, answer)
        assert answer == {"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}

        with firefox_with_login(temp / "firefox" / "test"):
            status, answer = call("api/login/firefox", {})
            print("켜져 있는 파이어폭스와 연결:", status, answer)
            assert status == 200
        call("api/login", method="DELETE")

        # 유튜브가 이 시험용 서버를 막을 수 있으므로 결과는 기록만 한다.
        print("유튜브:", call("api/info", {"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}))

        call("api/leaving", {})
        app.wait(40)
        print("화면을 닫은 뒤 끝남")
    finally:
        app.kill()
        log = temp / "data" / "log.txt"
        if log.exists():
            print(log.read_text(encoding="utf-8"))


def wait_for_app(opened: bool = False) -> dict:
    for _ in range(60):
        try:
            _, about = call("api/app")
            if about["opened"] or not opened:
                return about
        except OSError:
            pass
        time.sleep(1)
    raise AssertionError("프로그램이 켜지지 않았습니다.")


def check_window(program: Path, env: dict[str, str], temp: Path) -> None:
    """전용 창이 열리는지, 다시 실행하면 그 창을 부르는지, 로그인 창에서 쿠키를 읽는지 본다."""
    env = {k: v for k, v in env.items() if k != "DOWNLOADER_NO_BROWSER"}
    report = temp / "window.txt"
    log = temp / "data" / "log.txt"
    try:
        code = subprocess.run([program, "--check-window", report], env=env, timeout=180).returncode
        print(report.read_text(encoding="utf-8"))
        assert code == 0, "전용 창 확인에서 실패한 것이 있습니다. 위의 내용을 보세요."

        app = subprocess.Popen([program], env=env)
        try:
            print("전용 창:", wait_for_app(opened=True))
            subprocess.run([program], env=env, check=True, timeout=60)
            assert app.poll() is None
            if not MAC:  # 창의 닫기 단추를 누른 것과 같다
                subprocess.run(["taskkill", "/PID", str(app.pid)], check=True)
                app.wait(40)
                print("창을 닫은 뒤 끝남")
        finally:
            app.kill()
            app.wait()
    finally:
        if log.exists():
            print(log.read_text(encoding="utf-8"))


@contextmanager
def firefox_with_login(profile: Path):
    """진짜 파이어폭스를 켜 두고, 그 프로필에 가짜 유튜브 로그인을 넣는다."""
    profile.mkdir(parents=True)
    places = [shutil.which("firefox"), r"C:\Program Files\Mozilla Firefox\firefox.exe",
              "/Applications/Firefox.app/Contents/MacOS/firefox"]
    program = next(p for p in places if p and Path(p).is_file())
    database = profile / "cookies.sqlite"

    def start() -> subprocess.Popen:
        browser = subprocess.Popen([program, "--headless", "--no-remote", "--wait-for-browser", "--profile", profile,
                                    "https://example.com/"], **SPAWN)
        time.sleep(20)
        return browser

    def stop(browser: subprocess.Popen) -> None:
        kill_tree(browser.pid)
        browser.wait(20)
        time.sleep(3)

    stop(start())
    with closing(sqlite3.connect(database)) as db, db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        expiry = int(time.time() + 86400) * (1000 if version >= 16 else 1)
        now = time.time_ns() // 1000
        db.execute("INSERT INTO moz_cookies (originAttributes, name, value, host, path, expiry, lastAccessed,"
                   " creationTime, isSecure, isHttpOnly) VALUES ('', 'LOGIN_INFO', 'test', '.youtube.com', '/',"
                   " ?, ?, ?, 1, 1)", (expiry, now, now))
    print("파이어폭스 쿠키 파일:", version)
    browser = start()
    try:
        assert browser.poll() is None, "파이어폭스가 꺼졌습니다."
        yield
    finally:
        stop(browser)


if __name__ == "__main__":
    main()
