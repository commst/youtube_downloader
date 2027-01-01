"""다운로드 대기열."""

import asyncio
import json
import logging
import shutil
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from . import system, ytdlp
from .cookies import CookieStore
from .tools import Tools

AT_ONCE = 2
INFO_TIMEOUT = 90


class YtdlpError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


async def _start(args: list[str]) -> asyncio.subprocess.Process:
    return await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        limit=1 << 26, env=system.child_env(), **system.SPAWN)


async def _stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        system.kill_tree(process.pid)
        await process.wait()


def unused(folder: Path, name: str) -> Path:
    """이미 있는 파일을 덮어쓰지 않도록 '제목 (2).mp4'처럼 빈 이름을 찾는다."""
    path = folder / name
    number = 2
    while path.exists():
        path = folder / f"{Path(name).stem} ({number}){Path(name).suffix}"
        number += 1
    return path


async def _read(stream: asyncio.StreamReader, feed) -> None:
    async for line in stream:
        feed(line.decode(errors="replace").rstrip("\r\n"))


async def fetch_info(tools: Tools, url: str, cookies: CookieStore, progress: ytdlp.InfoProgress) -> dict:
    found, errors = [], []

    def feed(line: str) -> None:
        if line.startswith("{"):
            found.append(line)
        else:
            progress.feed(line)

    base = await tools.command()
    progress.connect()
    with cookies.copy() as jar:
        process = await _start(ytdlp.info_args(base, url, jar))
        try:
            async with asyncio.timeout(INFO_TIMEOUT):
                await asyncio.gather(_read(process.stdout, feed), _read(process.stderr, errors.append))
                code = await process.wait()
        except TimeoutError:
            raise YtdlpError("network", "유튜브가 응답하지 않습니다. 잠시 후 다시 시도해 주세요.") from None
        finally:
            await _stop(process)
    if code or not found:
        raise YtdlpError(*ytdlp.explain("\n".join(errors)))
    return ytdlp.summarize(json.loads(found[-1]))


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
    def __init__(self, folder: Path, output: Path, tools: Tools, cookies: CookieStore, at_once: int = AT_ONCE):
        self.folder, self.output = folder, output  # 받는 중인 파일과 다 받은 파일의 위치
        self.tools, self.cookies, self.at_once = tools, cookies, at_once
        self.jobs: list[Job] = []  # 앞에 있을수록 먼저 받는다

    def get(self, job_id: str) -> Job | None:
        return next((j for j in self.jobs if j.id == job_id), None)

    @property
    def busy(self) -> bool:
        return any(j.state in ("active", "waiting") for j in self.jobs)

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
        state, code, error = "done", None, None
        try:
            job.file = await self._download(job)
        except YtdlpError as e:
            state, code, error = "failed", e.code, e.message
        except Exception as e:  # 한 항목의 문제로 대기열이 멈추지 않게 한다
            logging.exception("다운로드 실패")
            state, code, error = "failed", "unknown", f"다운로드하지 못했습니다. {e}"
        await asyncio.to_thread(shutil.rmtree, self.folder / job.id, True)
        job.state, job.code, job.error = state, code, error
        self._fill()

    async def _download(self, job: Job) -> Path:
        self._ready_output()  # 저장할 수 없으면 받기 전에 알린다
        folder = self.folder / job.id
        folder.mkdir(parents=True, exist_ok=True)
        errors: deque[str] = deque(maxlen=40)
        base = await self.tools.command()
        with self.cookies.copy() as jar:
            process = await _start(ytdlp.download_args(base, job.url, job.spec, str(folder), jar))
            try:
                await asyncio.gather(_read(process.stdout, job.progress.feed),
                                     _read(process.stderr, errors.append))
                code = await process.wait()
            finally:
                await _stop(process)
        if code:
            raise YtdlpError(*ytdlp.explain("\n".join(errors)))
        file = Path(job.progress.file or "")
        if not file.is_file() or not file.resolve().is_relative_to(folder.resolve()):
            raise YtdlpError("unknown", "받은 파일을 찾지 못했습니다. 다시 시도해 주세요.")
        target = unused(self._ready_output(), file.name)
        await asyncio.to_thread(shutil.move, file, target)
        return target

    def _ready_output(self) -> Path:
        try:
            self.output.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise YtdlpError("folder", "저장 폴더를 찾을 수 없습니다. 저장 위치를 확인한 뒤 다시 시도해 주세요.") from None
        return self.output
