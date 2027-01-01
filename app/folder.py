"""받은 파일을 저장할 폴더. 고르지 않았으면 PC의 다운로드 폴더다."""

import tempfile
from pathlib import Path


class FolderStore:
    def __init__(self, data: Path, default: Path):
        self.path, self.default = data / "folder", default

    def get(self) -> Path:
        try:
            text = self.path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return self.default
        return Path(text) if text else self.default

    def save(self, folder: Path) -> None:
        """파일을 만들 수 있는 폴더인지 보고 기억한다. 아니면 OSError를 낸다."""
        with tempfile.TemporaryFile(dir=folder):
            pass
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(str(folder), encoding="utf-8")
