"""yt-dlp 명령을 만들고, 출력과 오류를 해석한다."""

import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

QUALITIES = [2160, 1440, 1080, 720, 480, 360]
CONTAINERS = ["mp4", "webm", "mkv"]
AUDIO_FORMATS = ["mp3", "m4a", "opus", "wav", "flac"]
BITRATES = [320, 256, 192, 128]

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def video_url(text: str) -> str | None:
    """유튜브 영상 주소면 표준 주소를, 아니면 None을 돌려준다."""
    text = text.strip()
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    path = parts.path.strip("/").split("/")
    if host == "youtu.be":
        found = path[0]
    elif host in HOSTS and path == ["watch"]:
        found = parse_qs(parts.query).get("v", [""])[0]
    elif host in HOSTS and len(path) >= 2 and path[0] in ("shorts", "live", "embed"):
        found = path[1]
    else:
        return None
    return f"https://www.youtube.com/watch?v={found}" if VIDEO_ID.fullmatch(found) else None


def info_args(base: list[str], url: str, cookies: str | None = None) -> list[str]:
    return [*base, "--dump-single-json", "--no-quiet", *_cookies(cookies), "--", url]


# 영상을 불러올 때 yt-dlp가 차례로 적는 말과, 그때까지 온 정도(%)
INFO_STEPS = [
    (" Downloading webpage", 25, "영상 페이지를 열고 있습니다"),
    (" client config", 40, "영상 정보를 요청하고 있습니다"),
    (" player API JSON", 60, "영상 정보를 받고 있습니다"),
    ("Solving JS challenges", 75, "받을 수 있는 화질을 확인하고 있습니다"),
    (" m3u8 information", 90, "화질 목록을 정리하고 있습니다"),
]


class InfoProgress:
    """영상을 어디까지 불러왔는지. 뒤로 가지는 않는다."""

    def __init__(self):
        self.percent, self.text = 5, "다운로드 도구를 준비하고 있습니다"

    def connect(self) -> None:
        self.percent, self.text = 15, "유튜브에 연결하고 있습니다"

    def feed(self, line: str) -> None:
        for words, percent, text in INFO_STEPS:
            if words in line and percent > self.percent:
                self.percent, self.text = percent, text


def summarize(info: dict) -> dict:
    """화면에 필요한 정보만 추린다."""
    best = 0
    for f in info.get("formats") or []:
        w, h = f.get("width") or 0, f.get("height") or 0
        if f.get("vcodec") in (None, "none") or not (w and h):
            continue
        # 세로 영상(1080x1920)과 와이드 영상(1920x804)도 유튜브에서는 1080p로 부른다.
        best = max(best, min(w, h), round(max(w, h) * 9 / 16))
    thumbnail = info.get("thumbnail") or ""
    return {
        "title": info.get("title") or "제목 없음",
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration"),
        "live": info.get("live_status") in ("is_live", "is_upcoming"),
        # 올린 사람이 막았거나 나이 제한이 있으면 유튜브 밖에서는 재생되지 않는다.
        "playable": info.get("playable_in_embed") is not False and not info.get("age_limit"),
        "thumbnail": thumbnail if thumbnail.startswith("https://") else "",
        "qualities": [q for q in QUALITIES if q <= best * 1.02],
    }


@dataclass(frozen=True)
class Spec:
    """무엇을 어떤 형식으로 받을지."""

    mode: str
    format: str
    quality: int | None = None
    bitrate: int | None = None

    def __post_init__(self):
        if self.mode == "video":
            ok = self.format in CONTAINERS and self.quality in QUALITIES and self.bitrate is None
        else:
            # M4A와 OPUS는 유튜브 원본을 그대로 담고 WAV와 FLAC은 무손실이라, 비트레이트는 MP3에만 있다.
            rate_ok = self.bitrate in BITRATES if self.format == "mp3" else self.bitrate is None
            ok = self.mode == "audio" and self.format in AUDIO_FORMATS and self.quality is None and rate_ok
        if not ok:
            raise ValueError("지원하지 않는 옵션입니다.")

    def args(self) -> list[str]:
        if self.mode == "audio":
            source = {"m4a": "ba[ext=m4a]/ba/b", "opus": "ba[acodec=opus]/ba/b"}.get(self.format, "ba/b")
            rate = ["--audio-quality", f"{self.bitrate}K"] if self.bitrate else []
            return ["-f", source, "-x", "--audio-format", self.format, *rate]
        res = f"res:{self.quality}"
        if self.format == "webm":
            return ["-f", "bv[ext=webm]+ba[ext=webm]/b[ext=webm]", "-S", res, "--merge-output-format", "webm"]
        # 고른 화질을 먼저 지키고, 그 안에서 MP4는 재생이 잘 되는 H.264와 AAC를 고른다.
        sort = f"{res},fps,vcodec:h264,acodec:aac" if self.format == "mp4" else res
        return ["-f", "bv*+ba/b", "-S", sort, "--merge-output-format", self.format, "--remux-video", self.format]


def download_args(base: list[str], url: str, spec: Spec, folder: str, cookies: str | None = None) -> list[str]:
    return [
        *base, *spec.args(), *_cookies(cookies),
        "--no-simulate", "--progress", "--newline", "--no-mtime", "--windows-filenames",
        "--progress-template",
        "download:PROG|%(info.format_id)s|%(progress.downloaded_bytes)s"
        "|%(progress.total_bytes)s|%(progress.total_bytes_estimate)s",
        "--progress-template", "postprocess:POST|",
        "--print", "before_dl:FMT|%(requested_formats.:.{format_id,filesize,filesize_approx})j",
        "--print", "after_move:FILE|%(filepath)s",
        "-P", folder, "-o", "%(title).150B.%(ext)s", "--", url,
    ]


def _cookies(path: str | None) -> list[str]:
    return ["--cookies", path] if path else []


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return 0.0


@dataclass
class Progress:
    """영상과 음성을 따로 받아도 하나의 진행률로 합친다."""

    percent: int = 0
    converting: bool = False
    file: str | None = None
    _weights: dict[str, float] = field(default_factory=dict)
    _parts: dict[str, float] = field(default_factory=dict)

    def feed(self, line: str) -> None:
        kind, _, rest = line.rstrip("\r\n").partition("|")
        if kind == "FMT":
            try:
                formats = json.loads(rest) or []
            except ValueError:
                formats = []
            sizes = {str(f["format_id"]): f.get("filesize") or f.get("filesize_approx") or 0
                     for f in formats if isinstance(f, dict) and f.get("format_id")}
            self._weights = sizes if all(sizes.values()) else dict.fromkeys(sizes, 1)
        elif kind == "PROG" and rest.count("|") >= 3:
            name, done, total, estimate = rest.rsplit("|", 3)
            whole = _number(total) or _number(estimate)
            if not whole:
                return
            self._parts[name] = min(1.0, _number(done) / whole)
            weights = self._weights if name in self._weights else {name: 1}
            got = sum(w * self._parts.get(k, 0) for k, w in weights.items()) / sum(weights.values())
            # 저장이 끝나기 전에는 100%로 보이지 않게 하고, 뒤로 가지도 않게 한다.
            self.percent = max(self.percent, min(99, int(got * 100)))
        elif kind == "POST":
            self.converting = self.percent >= 99
        elif kind == "FILE":
            self.file = rest


ERRORS = [
    ("age", r"confirm your age|age.restricted|inappropriate for some users",
     "성인인증이 필요한 영상입니다."),
    ("bot", r"not a bot",
     "유튜브가 자동 접속으로 보고 막았습니다. 잠시 뒤 다시 시도하거나 유튜브 계정을 연결해 보세요."),
    ("login", r"private video|members.only|join this channel|login required|sign in",
     "로그인해야 볼 수 있는 영상입니다."),
    ("limit", r"try again later|HTTP Error 429|rate.limit",
     "유튜브가 요청을 잠시 제한했습니다. 시간을 두고 다시 시도해 주세요."),
    ("blocked", r"HTTP Error 403", "유튜브가 다운로드를 거부했습니다. 잠시 후 다시 시도해 주세요."),
    ("format", r"Requested format is not available", "이 영상에는 고른 형식이 없습니다. 다른 형식을 골라 주세요."),
    ("gone", r"video unavailable|has been removed|not available|been terminated",
     "볼 수 없는 영상입니다. 삭제되었거나 지역 제한이 있을 수 있습니다."),
    ("disk", r"No space left", "저장 공간이 부족합니다. PC의 공간을 비운 뒤 다시 시도해 주세요."),
    ("network", r"timed out|unable to connect|connection|resolve|getaddrinfo|tunnel", "유튜브에 연결하지 못했습니다."),
]


def explain(stderr: str) -> tuple[str, str]:
    """yt-dlp 오류를 (종류, 안내 문구)로 바꾼다."""
    lines = [x for x in stderr.splitlines() if x.startswith("ERROR:")] or stderr.splitlines()[-1:]
    text = " ".join(lines)
    for code, pattern, message in ERRORS:
        if re.search(pattern, text, re.IGNORECASE):
            return code, message
    return "unknown", "다운로드하지 못했습니다. " + text.removeprefix("ERROR:").strip()[:200]
