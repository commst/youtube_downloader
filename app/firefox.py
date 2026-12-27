"""파이어폭스에 저장된 유튜브 로그인 쿠키를 읽는다."""

import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from . import system


def _roots() -> list[Path]:
    if os.environ.get("DOWNLOADER_FIREFOX"):
        return [Path(os.environ["DOWNLOADER_FIREFOX"])]
    if system.WINDOWS:
        store = Path(os.environ["LOCALAPPDATA"], "Packages", "Mozilla.Firefox_n80bbvh6b1yt2", "LocalCache", "Roaming")
        return [folder / "Mozilla" / "Firefox" / "Profiles" for folder in (Path(os.environ["APPDATA"]), store)]
    if system.MAC:
        return [Path.home() / "Library" / "Application Support" / "Firefox" / "Profiles"]
    return [Path.home() / ".config" / "mozilla" / "firefox", Path.home() / ".mozilla" / "firefox",
            Path.home() / "snap" / "firefox" / "common" / ".mozilla" / "firefox"]


def _wal(database: Path) -> Path:
    return database.with_name(database.name + "-wal")


def _changed(database: Path) -> float:
    return max(f.stat().st_mtime for f in (database, _wal(database)) if f.exists())


def databases() -> list[Path]:
    """프로필마다 있는 쿠키 파일을 최근에 쓴 것부터 돌려준다."""
    found = [f for root in _roots() for f in root.glob("*/cookies.sqlite")]
    return sorted(found, key=_changed, reverse=True)


def read(database: Path) -> list[list[str]]:
    """쿠키를 cookies.txt의 일곱 칸 형식으로 돌려준다."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / database.name
        shutil.copyfile(database, copy)
        # 켜져 있는 파이어폭스는 방금 한 로그인을 -wal 파일에만 적어 두므로 함께 복사한다.
        if _wal(database).exists():
            shutil.copyfile(_wal(database), _wal(copy))
        with closing(sqlite3.connect(copy)) as db:
            # 16판부터 만료 시각의 단위가 밀리초다.
            unit = 1000 if db.execute("PRAGMA user_version").fetchone()[0] >= 16 else 1
            rows = db.execute("SELECT host, path, isSecure, expiry, name, value FROM moz_cookies"
                              " WHERE originAttributes = ''").fetchall()
    return [[host, "TRUE" if host.startswith(".") else "FALSE", path, "TRUE" if secure else "FALSE",
             str(int(expiry or 0) // unit), name, value] for host, path, secure, expiry, name, value in rows]
