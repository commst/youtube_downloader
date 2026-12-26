"""로그인에 쓰는 쿠키 파일을 보관한다."""

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

DOMAINS = ("youtube.com", "google.com")
# 유튜브에 로그인한 브라우저에만 있는 쿠키
LOGIN_NAMES = {"SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID", "LOGIN_INFO"}


def _wanted(domain: str) -> bool:
    domain = domain.removeprefix("#HttpOnly_").lstrip(".").lower()
    return any(domain == d or domain.endswith("." + d) for d in DOMAINS)


class CookieStore:
    def __init__(self, path: Path):
        self.path = path

    @property
    def connected(self) -> bool:
        return self.path.is_file()

    def save(self, text: str) -> None:
        """유튜브와 구글의 쿠키만 골라 저장한다. 다른 사이트의 쿠키는 버린다."""
        rows = [line.split("\t") for line in text.lstrip("\ufeff").splitlines()]
        rows = [r for r in rows if len(r) == 7 and _wanted(r[0])]
        if not rows:
            raise ValueError("유튜브 쿠키가 없습니다. Netscape 형식의 cookies.txt인지 확인해 주세요.")
        if not any(r[5] in LOGIN_NAMES and "youtube.com" in r[0] for r in rows):
            raise ValueError("로그인 정보가 없습니다. 유튜브에 로그인한 뒤 쿠키를 다시 내보내 주세요.")
        body = "# Netscape HTTP Cookie File\n" + "".join("\t".join(r) + "\n" for r in rows)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.path.parent)  # 소유자만 읽을 수 있는 파일
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        os.replace(temp, self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    @contextmanager
    def copy(self):
        """yt-dlp가 쿠키 파일을 고쳐 쓰므로, 작업마다 사본을 준다."""
        if not self.connected:
            yield None
            return
        fd, temp = tempfile.mkstemp(suffix=".txt")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(self.path.read_bytes())
            yield temp
        finally:
            Path(temp).unlink(missing_ok=True)
