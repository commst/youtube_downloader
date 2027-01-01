"""내 PC 안에서만 열리는 웹 서버."""

import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import VERSION, system, ytdlp
from .cookies import CookieStore
from .folder import FolderStore
from .jobs import Job, Queue, YtdlpError, fetch_info
from .theme import ThemeStore
from .tools import Tools
from .window import Window

ROOT = Path(__file__).resolve().parent
MAX_COOKIES = 1_000_000
IDLE = 30 * 60  # 화면에서 이만큼 소식이 없으면 끝낸다
GONE = 15  # 화면을 닫은 뒤에는 이만큼만 기다린다. 새로 고침일 수도 있다


class InfoIn(BaseModel):
    url: str = Field(max_length=2000)


class VideoIn(InfoIn):
    key: str = Field("", max_length=64)  # 진행 상태를 물을 때 쓰는 이름


class ThemeIn(BaseModel):
    theme: str


class JobIn(InfoIn):
    title: str = Field(max_length=500)
    mode: str
    format: str
    quality: int | None = None
    bitrate: int | None = None


def _url(text: str) -> str:
    url = ytdlp.video_url(text)
    if not url:
        raise YtdlpError("url", "유튜브 영상 주소가 아닙니다. 주소를 다시 확인해 주세요.")
    return url


class Presence:
    """화면이 아직 열려 있는지 기억한다. 다 닫히면 프로그램을 끝내기 위해서다."""

    def __init__(self):
        self.seen()

    def seen(self) -> None:
        self.until = time.monotonic() + IDLE

    def leaving(self) -> None:
        self.until = time.monotonic() + GONE

    @property
    def gone(self) -> bool:
        return time.monotonic() > self.until


def create_app(data: Path, output: Path, tools: Tools, window: Window | None = None) -> FastAPI:
    cookies = CookieStore(data / "cookies.txt")
    folder = FolderStore(data, output)
    queue = Queue(data / "downloads", folder.get(), tools, cookies)
    presence = Presence()
    theme = ThemeStore(data)
    loading: dict[str, ytdlp.InfoProgress] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # 대기열은 메모리에만 있으므로, 지난번에 남은 파일은 비우고 시작한다.
        shutil.rmtree(queue.folder, ignore_errors=True)
        tools.start()
        yield
        await queue.close()
        await tools.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.queue, app.state.presence = queue, presence

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # 다른 사이트가 자기 주소를 내 PC로 돌려 이 서버에 들어오는 것을 막는다.
        if request.url.hostname not in ("127.0.0.1", "localhost"):
            return JSONResponse({"code": "forbidden", "message": "허용되지 않은 주소입니다."}, 403)
        # 다른 사이트가 이 서버에 몰래 요청하지 못하게, 바꾸는 요청에는 전용 헤더를 요구한다.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-downloader") != "1":
            return JSONResponse({"code": "forbidden", "message": "허용되지 않은 요청입니다."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"  # 새 버전을 설치하면 새 화면이 바로 보이게 한다
        return response

    @app.exception_handler(YtdlpError)
    async def failed(_: Request, e: YtdlpError):
        return JSONResponse({"code": e.code, "message": e.message}, 422)

    def find(job_id: str) -> Job:
        job = queue.get(job_id)
        if not job:
            raise HTTPException(404)
        return job

    @app.post("/api/info")
    async def info(body: VideoIn):
        url = _url(body.url)
        loading[body.key] = progress = ytdlp.InfoProgress()
        try:
            return {"url": url, **await fetch_info(tools, url, cookies, progress)}
        finally:
            loading.pop(body.key, None)

    @app.get("/api/info/{key}")
    async def info_progress(key: str):
        progress = loading.get(key)
        return progress and {"percent": progress.percent, "text": progress.text}

    @app.get("/api/jobs")
    async def jobs():
        presence.seen()
        return {"login": cookies.source, "jobs": [j.view() for j in queue.jobs]}

    @app.post("/api/jobs")
    async def add(body: JobIn):
        try:
            spec = ytdlp.Spec(body.mode, body.format, body.quality, body.bitrate)
        except ValueError as e:
            raise YtdlpError("option", str(e)) from None
        job = Job(_url(body.url), body.title, spec)
        queue.add(job)
        return job.view()

    @app.post("/api/jobs/clear-done")
    async def clear_done():
        await queue.clear_done()

    @app.post("/api/jobs/{job_id}/first")
    async def first(job_id: str):
        queue.move_first(find(job_id))

    @app.post("/api/jobs/{job_id}/retry")
    async def retry(job_id: str):
        queue.retry(find(job_id))

    @app.delete("/api/jobs/{job_id}")
    async def remove(job_id: str):
        await queue.remove(find(job_id))

    @app.post("/api/jobs/{job_id}/reveal")
    async def reveal(job_id: str):
        job = find(job_id)
        if not job.file or not job.file.is_file():
            raise YtdlpError("moved", "파일이 없습니다. 옮기거나 지우셨을 수 있습니다.")
        system.reveal(job.file)

    @app.get("/api/app")
    async def about():
        return {"app": system.FOLDER, "version": VERSION, "shortcut": system.can_make_shortcut(), "output": str(queue.output),
                "window": bool(window), "opened": bool(window and window.loaded)}

    @app.put("/api/theme")
    async def set_theme(body: ThemeIn):
        try:
            theme.save(body.theme)
        except ValueError as e:
            raise YtdlpError("theme", str(e)) from None

    @app.post("/api/folder")
    def choose_folder():
        if not window:
            raise HTTPException(404)
        chosen = window.choose_folder(queue.output)
        if chosen:
            try:
                folder.save(chosen)
            except OSError:
                raise YtdlpError("folder", "이 폴더에는 저장할 수 없습니다. 다른 폴더를 골라 주세요.") from None
            queue.output = chosen
        return {"output": str(queue.output)}

    @app.post("/api/clipboard")
    def clipboard():
        # 복사해 둔 다른 내용이 화면으로 나가지 않게, 유튜브 영상 주소일 때만 돌려준다.
        url = ytdlp.video_url(system.clipboard_text())
        if not url:
            raise YtdlpError("clipboard", "복사한 유튜브 링크가 없습니다. 유튜브에서 링크를 복사한 뒤 다시 눌러 주세요.")
        return {"url": url}

    @app.post("/api/show")
    def show() -> bool:
        if window:
            window.show()
        return bool(window)

    @app.post("/api/shortcut")
    def shortcut():
        try:
            system.make_shortcut()
        except OSError as e:
            raise YtdlpError("shortcut", str(e)) from None

    @app.post("/api/leaving")
    async def leaving():
        presence.leaving()

    @app.put("/api/login")
    async def login(request: Request):
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_COOKIES:
                raise YtdlpError("cookies", "파일이 너무 큽니다. cookies.txt인지 확인해 주세요.")
        try:
            cookies.save(body.decode("utf-8"))
        except UnicodeDecodeError:
            raise YtdlpError("cookies", "텍스트 파일이 아닙니다. cookies.txt인지 확인해 주세요.") from None
        except ValueError as e:
            raise YtdlpError("cookies", str(e)) from None

    @app.post("/api/login/window")
    def login_with_window():
        if not window:
            raise HTTPException(404)
        window.log_in(cookies.save)

    @app.post("/api/login/firefox")
    def login_with_firefox():
        try:
            cookies.use_firefox()
        except ValueError as e:
            raise YtdlpError("cookies", str(e)) from None

    @app.delete("/api/login")
    async def logout():
        cookies.clear()

    @app.get("/")
    async def page():
        # 고른 테마를 처음부터 넣어, 다른 색이 잠깐 보이지 않게 한다.
        html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace('data-theme="auto"', f'data-theme="{theme.name}"', 1))

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
    return app

