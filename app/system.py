"""운영체제마다 다른 일: 폴더 위치, 프로세스 끝내기, 파일 위치 열기, 바탕 화면 바로가기."""

import contextlib
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

NAME = "Youtube Downloader"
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


def _windows_clipboard() -> str:
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [ctypes.c_uint], ctypes.c_void_p
    kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    for _ in range(10):  # 다른 프로그램이 잠깐 쓰고 있을 수 있다
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        memory = kernel32.GlobalLock(handle) if handle else None
        if not memory:
            return ""
        try:
            return ctypes.wstring_at(memory)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def clipboard_text() -> str:
    """복사해 둔 글자를 돌려준다. 없으면 빈 글자다."""
    if WINDOWS:
        return _windows_clipboard()
    command = ["pbpaste"] if MAC else ["xclip", "-selection", "clipboard", "-o"]
    try:
        return subprocess.run(command, capture_output=True, timeout=5).stdout.decode(errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def can_make_shortcut() -> bool:
    return FROZEN and (WINDOWS or MAC)


def make_shortcut() -> None:
    """바탕 화면에 앱 아이콘을 만든다. 만들 수 없으면 까닭을 담아 OSError를 낸다."""
    if WINDOWS:
        # 설치할 때 시작 메뉴에 만든 바로가기를 복사한다.
        name = f"{NAME}.lnk"
        programs = _known_folder("{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}")
        if not programs or not (programs / name).is_file():
            raise OSError("시작 메뉴의 바로가기를 찾지 못했습니다. 프로그램을 다시 설치해 주세요.")
        shutil.copyfile(programs / name, desktop_folder() / name)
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
