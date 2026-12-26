"""운영체제마다 다른 일: 폴더 위치, 프로세스 끝내기, 파일 위치 열기, 바탕 화면 바로가기."""

import contextlib
import ctypes
import os
import signal
import subprocess
import sys
from pathlib import Path

NAME = "유튜브 다운로더"
FOLDER = "YoutubeDownloader"
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))

# 화면 없는 프로그램이 다른 프로그램을 띄울 때 검은 창이 뜨지 않게 한다.
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
SPAWN = HIDDEN if WINDOWS else {"start_new_session": True}


def child_env() -> dict[str, str]:
    # yt-dlp도 PyInstaller로 만든 프로그램이라, 우리 프로그램의 설정을 물려받지 않게 한다.
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def data_folder() -> Path:
    if os.environ.get("DOWNLOADER_DATA"):
        return Path(os.environ["DOWNLOADER_DATA"])
    if WINDOWS:
        return Path(os.environ["LOCALAPPDATA"]) / FOLDER
    if MAC:
        return Path.home() / "Library" / "Application Support" / FOLDER
    return Path.home() / ".local" / "share" / FOLDER


def _known_folder(guid: str) -> Path | None:
    """Windows에서 사용자가 옮긴 폴더까지 정확히 찾는다."""
    found = ctypes.c_wchar_p()
    raw = (ctypes.c_byte * 16)()
    if ctypes.windll.ole32.CLSIDFromString(guid, ctypes.byref(raw)):
        return None
    failed = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(raw), 0, None, ctypes.byref(found))
    path = None if failed or not found.value else Path(found.value)
    ctypes.windll.ole32.CoTaskMemFree(found)
    return path


def downloads_folder() -> Path:
    if os.environ.get("DOWNLOADER_OUTPUT"):
        return Path(os.environ["DOWNLOADER_OUTPUT"])
    found = _known_folder("{374DE290-123F-4565-9164-39C4925E467B}") if WINDOWS else None
    return found or Path.home() / "Downloads"


def desktop_folder() -> Path:
    found = _known_folder("{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}") if WINDOWS else None
    return found or Path.home() / "Desktop"


def kill_tree(pid: int) -> None:
    """프로그램과, 그것이 띄운 프로그램까지 모두 끝낸다."""
    if WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, **HIDDEN)
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)


def reveal(file: Path) -> None:
    """파일이 있는 폴더를 열고 그 파일을 고른다."""
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{file}"')
    elif MAC:
        subprocess.Popen(["open", "-R", str(file)])
    else:
        subprocess.Popen(["xdg-open", str(file.parent)])


def can_make_shortcut() -> bool:
    return FROZEN and (WINDOWS or MAC)


def make_shortcut() -> None:
    """바탕 화면에 앱 아이콘을 만든다. 만들 수 없으면 까닭을 담아 OSError를 낸다."""
    if WINDOWS:
        link = desktop_folder() / f"{NAME}.lnk"
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK);"
                  "$s.TargetPath = $env:TARGET; $s.WorkingDirectory = $env:FOLDER; $s.Save()")
        env = {**os.environ, "LINK": str(link), "TARGET": sys.executable, "FOLDER": str(Path(sys.executable).parent)}
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              env=env, capture_output=True, timeout=30, **HIDDEN)
        if done.returncode or not link.is_file():
            raise OSError("바로가기 아이콘을 만들지 못했습니다.")
        return
    bundle = Path(sys.executable).parents[2]
    if "/AppTranslocation/" in str(bundle) or str(bundle).startswith("/Volumes/"):
        raise OSError("먼저 앱을 '응용 프로그램' 폴더로 옮긴 뒤 다시 열어 주세요.")
    link = desktop_folder() / bundle.name
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        raise OSError("바탕 화면에 같은 이름의 파일이 이미 있습니다.")
    link.symlink_to(bundle)
