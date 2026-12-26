"""yt-dlp, ffmpeg, deno를 준비한다."""

import asyncio
import contextlib
import shutil
import sys
import time
import zipfile
from pathlib import Path

from . import system

EXE = ".exe" if system.WINDOWS else ""
UPDATE_EVERY = 12 * 3600
UPDATE_TIMEOUT = 60


class Tools:
    """yt-dlp를 부르는 명령을 준비해 둔다. 설치판에서는 yt-dlp를 최신으로 맞춘다."""

    def __init__(self, folder: Path):
        self.folder = folder
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._prepare())

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.wait([self._task])

    async def command(self) -> list[str]:
        if not self._task or (self._task.done() and (self._task.cancelled() or self._task.exception())):
            self.start()
        return await asyncio.shield(self._task)

    async def _prepare(self) -> list[str]:
        if system.FROZEN:
            await asyncio.to_thread(self._copy)
            await self._update()
            ytdlp = [str(self.folder / f"yt-dlp{EXE}")]
            ffmpeg, deno = self.folder / f"ffmpeg{EXE}", self.folder / f"deno{EXE}"
        else:
            import deno as deno_package
            import imageio_ffmpeg
            ytdlp = [sys.executable, "-m", "yt_dlp"]
            ffmpeg, deno = imageio_ffmpeg.get_ffmpeg_exe(), deno_package.find_deno_bin()
        # Windows의 한글 환경에서도 제목이 깨지지 않게 출력 문자를 UTF-8로 정한다.
        return [*ytdlp, "--ignore-config", "--encoding", "utf-8", "--no-playlist",
                "--ffmpeg-location", str(ffmpeg), "--js-runtimes", f"deno:{deno}"]

    def _copy(self) -> None:
        """도구를 사용자 폴더에 복사한다. 그래야 yt-dlp를 업데이트할 수 있다."""
        with zipfile.ZipFile(Path(sys._MEIPASS) / "tools.zip") as bundle:
            built = bundle.read("build.txt").decode()
            names = [n for n in bundle.namelist() if n != "build.txt"]
            mark = self.folder / "build.txt"
            if mark.is_file() and mark.read_text() == built and all((self.folder / n).is_file() for n in names):
                return
            self.folder.mkdir(parents=True, exist_ok=True)
            for name in names:
                temp = self.folder / f"{name}.new"
                with bundle.open(name) as source, open(temp, "wb") as target:
                    shutil.copyfileobj(source, target)
                temp.chmod(0o755)
                temp.replace(self.folder / name)
            mark.write_text(built)

    async def _update(self) -> None:
        """유튜브가 자주 바뀌므로 yt-dlp를 최신으로 맞춘다. 실패하면 있는 것을 쓴다."""
        mark = self.folder / "updated"
        if mark.is_file() and 0 <= time.time() - mark.stat().st_mtime < UPDATE_EVERY:
            return
        process = await asyncio.create_subprocess_exec(
            str(self.folder / f"yt-dlp{EXE}"), "--ignore-config", "-U", stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            env=system.child_env(), **system.SPAWN)
        try:
            if await asyncio.wait_for(process.wait(), UPDATE_TIMEOUT) == 0:
                mark.touch()
        except TimeoutError:
            pass
        finally:
            if process.returncode is None:
                system.kill_tree(process.pid)
                with contextlib.suppress(ProcessLookupError):
                    await process.wait()
