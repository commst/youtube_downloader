"""유튜브 로그인에 쓰는 쿠키를 다룬다. 파이어폭스에서 읽거나 쿠키 파일을 보관한다."""

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import firefox

DOMAINS = ("youtube.com", "google.com")
# 유튜브에 로그인한 브라우저에만 있는 쿠키
LOGIN_NAMES = {"SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID", "LOGIN_INFO"}


def _wanted(domain: str) -> bool:
    domain = domain.removeprefix("#HttpOnly_").lstrip(".").lower()
    return any(domain == d or domain.endswith("." + d) for d in DOMAINS)


def _logged_in(rows: list[list[str]]) -> bool:
    return any(r[5] in LOGIN_NAMES and "youtube.com" in r[0] for r in rows)


def _text(rows: list[list[str]]) -> str:
    return "# Netscape HTTP Cookie File\n" + "".join("\t".join(r) + "\n" for r in rows)


def _from_firefox() -> str:
    """유튜브에 로그인한 프로필을 찾아 유튜브와 구글의 쿠키만 돌려준다."""
    files = firefox.databases()
    if not files:
        raise ValueError("이 PC에서 파이어폭스를 찾지 못했습니다. 설치한 뒤 유튜브에 로그인해 주세요.")
    broken = False
    for file in files:
        try:
            rows = [r for r in firefox.read(file) if _wanted(r[0])]
        except (OSError, sqlite3.Error):
            broken = True
            continue
        if _logged_in(rows):
            return _text(rows)
    if broken:
        raise ValueError("파이어폭스의 로그인 정보를 읽지 못했습니다. 파이어폭스를 완전히 닫고 다시 눌러 주세요.")
    raise ValueError("파이어폭스에 유튜브 로그인이 없습니다. 파이어폭스로 유튜브에 로그인한 뒤 다시 눌러 주세요.")


class CookieStore:
    def __init__(self, path: Path):
        self.path = path
        self.mark = path.with_name("firefox")  # 있으면 파이어폭스와 연결된 것이다

    @property
    def source(self) -> str | None:
        if self.mark.is_file():
            return "firefox"
        return "file" if self.path.is_file() else None

    def use_firefox(self) -> None:
        """쿠키는 저장하지 않고, 받을 때마다 파이어폭스에서 새로 읽는다."""
        _from_firefox()
        self.mark.parent.mkdir(parents=True, exist_ok=True)
        self.mark.touch()
        self.path.unlink(missing_ok=True)

    def save(self, text: str) -> None:
        """유튜브와 구글의 쿠키만 골라 저장한다. 다른 사이트의 쿠키는 버린다."""
        rows = [line.split("\t") for line in text.lstrip("\ufeff").splitlines()]
        rows = [r for r in rows if len(r) == 7 and _wanted(r[0])]
        if not rows:
            raise ValueError("유튜브 쿠키가 없습니다. Netscape 형식의 cookies.txt인지 확인해 주세요.")
        if not _logged_in(rows):
            raise ValueError("로그인 정보가 없습니다. 유튜브에 로그인한 뒤 쿠키를 다시 내보내 주세요.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.path.parent)  # 소유자만 읽을 수 있는 파일
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(_text(rows))
        os.replace(temp, self.path)
        self.mark.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
        self.mark.unlink(missing_ok=True)

    def _read(self) -> str | None:
        if self.source == "firefox":
            try:
                return _from_firefox()
            except ValueError:
                return None  # 로그인이 풀렸어도 공개 영상은 받을 수 있게 한다
        return self.path.read_text(encoding="utf-8") if self.source else None

    @contextmanager
    def copy(self):
        """yt-dlp가 쿠키 파일을 고쳐 쓰므로, 작업마다 사본을 준다."""
        text = self._read()
        if text is None:
            yield None
            return
        fd, temp = tempfile.mkstemp(suffix=".txt")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            yield temp
        finally:
            Path(temp).unlink(missing_ok=True)
