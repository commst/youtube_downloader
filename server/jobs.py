"""다운로드 대기열."""

import asyncio
import contextlib
import json
import os
import shutil
import signal
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from . import ytdlp
from .cookies import CookieStore

AT_ONCE = 2
INFO_TIMEOUT = 90


class YtdlpError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _stop(process: asyncio.subprocess.Process) -> None:
    """yt-dlp와, 그것이 띄운 ffmpeg까지 함께 끝낸다."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


async def fetch_info(url: str, cookies: CookieStore) -> dict:
    with cookies.copy() as jar:
        process = await asyncio.create_subprocess_exec(
            *ytdlp.info_args(url, jar), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True)
        try:
            out, err = await asyncio.wait_for(process.communicate(), INFO_TIMEOUT)
        except TimeoutError:
            raise YtdlpError("network", "유튜브가 응답하지 않습니다. 잠시 후 다시 시도해 주세요.") from None
        finally:
            _stop(process)
    if process.returncode:
        raise YtdlpError(*ytdlp.explain(err.decode(errors="replace")))
    return ytdlp.summarize(json.loads(out))


@dataclass
class Job:
    url: str
    title: str
    spec: ytdlp.Spec
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: str = "waiting"  # waiting, active, done, failed
    progress: ytdlp.Progress = field(default_factory=ytdlp.Progress)
    code: str | None = None
    error: str | None = None
    file: Path | None = None
    task: asyncio.Task | None = None

    def view(self) -> dict:
        return {
            "id": self.id, "title": self.title, "state": self.state,
            "mode": self.spec.mode, "format": self.spec.format,
            "quality": self.spec.quality, "bitrate": self.spec.bitrate,
            "percent": 100 if self.state == "done" else self.progress.percent,
            "converting": self.state == "active" and self.progress.converting,
            "code": self.code, "error": self.error,
        }


class Queue:
    def __init__(self, folder: Path, cookies: CookieStore, at_once: int = AT_ONCE):
        self.folder, self.cookies, self.at_once = folder, cookies, at_once
        self.jobs: list[Job] = []  # 앞에 있을수록 먼저 받는다

    def get(self, job_id: str) -> Job | None:
        return next((j for j in self.jobs if j.id == job_id), None)

    def add(self, job: Job) -> None:
        self.jobs.append(job)
        self._fill()

    def move_first(self, job: Job) -> None:
        if job.state == "waiting":
            self.jobs.remove(job)
            self.jobs.insert(0, job)

    def retry(self, job: Job) -> None:
        if job.state != "failed":
            return
        self.jobs.remove(job)
        job.state, job.code, job.error = "waiting", None, None
        job.progress = ytdlp.Progress()
        self.add(job)

    async def remove(self, job: Job) -> None:
        if job in self.jobs:
            self.jobs.remove(job)
        if job.task and not job.task.done():
            job.task.cancel()
            await asyncio.wait([job.task])
        shutil.rmtree(self.folder / job.id, ignore_errors=True)
        self._fill()

    async def clear_done(self) -> None:
        for job in [j for j in self.jobs if j.state == "done"]:
            await self.remove(job)

    async def close(self) -> None:
        tasks = [j.task for j in self.jobs if j.task and not j.task.done()]
        self.jobs = []
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _fill(self) -> None:
        active = sum(j.state == "active" for j in self.jobs)
        for job in [j for j in self.jobs if j.state == "waiting"][:max(0, self.at_once - active)]:
            job.state = "active"
            job.task = asyncio.create_task(self._run(job))

    async def _run(self, job: Job) -> None:
        try:
            job.file = await self._download(job)
            job.state = "done"
        except YtdlpError as e:
            job.state, job.code, job.error = "failed", e.code, e.message
        except Exception as e:  # 한 항목의 문제로 대기열이 멈추지 않게 한다
            job.state, job.code, job.error = "failed", "unknown", f"다운로드하지 못했습니다. {e}"
        if job.state == "failed":
            shutil.rmtree(self.folder / job.id, ignore_errors=True)
        self._fill()

    async def _download(self, job: Job) -> Path:
        folder = self.folder / job.id
        folder.mkdir(parents=True, exist_ok=True)
        errors: deque[str] = deque(maxlen=40)
        with self.cookies.copy() as jar:
            process = await asyncio.create_subprocess_exec(
                *ytdlp.download_args(job.url, job.spec, str(folder), jar), stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                start_new_session=True, limit=1 << 20)
            try:
                await asyncio.gather(self._read(process.stdout, job.progress.feed),
                                     self._read(process.stderr, errors.append))
                code = await process.wait()
            finally:
                _stop(process)
                await process.wait()
        if code:
            raise YtdlpError(*ytdlp.explain("\n".join(errors)))
        file = Path(job.progress.file or "")
        if not file.is_file() or not file.resolve().is_relative_to(folder.resolve()):
            raise YtdlpError("unknown", "받은 파일을 찾지 못했습니다. 다시 시도해 주세요.")
        return file

    @staticmethod
    async def _read(stream: asyncio.StreamReader, feed) -> None:
        async for line in stream:
            feed(line.decode(errors="replace").rstrip("\n"))
