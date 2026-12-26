"""웹 서버."""

import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ytdlp
from .cookies import CookieStore
from .jobs import Job, Queue, YtdlpError, fetch_info

ROOT = Path(__file__).resolve().parent
MAX_COOKIES = 1_000_000


class InfoIn(BaseModel):
    url: str = Field(max_length=2000)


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


def create_app(data: Path) -> FastAPI:
    cookies = CookieStore(data / "cookies.txt")
    queue = Queue(data / "downloads", cookies)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # 대기열은 메모리에만 있으므로, 지난번에 남은 파일은 비우고 시작한다.
        shutil.rmtree(queue.folder, ignore_errors=True)
        yield
        await queue.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.queue = queue

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # 다른 사이트가 이 서버에 몰래 요청하지 못하게, 바꾸는 요청에는 전용 헤더를 요구한다.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-downloader") != "1":
            return JSONResponse({"code": "forbidden", "message": "허용되지 않은 요청입니다."}, 403)
        return await call_next(request)

    @app.exception_handler(YtdlpError)
    async def failed(_: Request, e: YtdlpError):
        return JSONResponse({"code": e.code, "message": e.message}, 422)

    def find(job_id: str) -> Job:
        job = queue.get(job_id)
        if not job:
            raise HTTPException(404)
        return job

    @app.post("/api/info")
    async def info(body: InfoIn):
        url = _url(body.url)
        return {"url": url, **await fetch_info(url, cookies)}

    @app.get("/api/jobs")
    async def jobs():
        return {"connected": cookies.connected, "jobs": [j.view() for j in queue.jobs]}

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

    @app.get("/api/jobs/{job_id}/file")
    async def file(job_id: str):
        job = find(job_id)
        if job.state != "done" or not job.file or not job.file.is_file():
            raise HTTPException(404)
        return FileResponse(job.file, filename=job.file.name, media_type="application/octet-stream")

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

    @app.delete("/api/login")
    async def logout():
        cookies.clear()

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
    return app


app = create_app(Path(os.environ.get("DOWNLOADER_DATA") or ROOT.parent / "data"))
