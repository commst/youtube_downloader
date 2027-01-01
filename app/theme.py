"""고른 색상 테마를 기억한다. 전용 창은 시크릿 모드라 화면 쪽에는 저장할 수 없다."""

from pathlib import Path

# 이름과 바탕색. 색은 static/style.css와 같아야 한다.
THEMES = {"auto": "#F3F1EC", "hanji": "#F3F1EC", "cheongja": "#ECF1EE", "hongmae": "#F7F0EF",
          "meok": "#111319", "nam": "#0D1830"}


class ThemeStore:
    def __init__(self, data: Path):
        self.path = data / "theme"

    @property
    def name(self) -> str:
        try:
            name = self.path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return "auto"
        return name if name in THEMES else "auto"

    @property
    def background(self) -> str:
        return THEMES[self.name]

    def save(self, name: str) -> None:
        if name not in THEMES:
            raise ValueError("없는 테마입니다.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(name, encoding="utf-8")
