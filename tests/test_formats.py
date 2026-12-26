"""진짜 yt-dlp, ffmpeg, deno로, 이 컴퓨터에 띄운 시험용 영상을 모든 형식으로 받아 본다."""

import asyncio
import functools
import http.server
import re
import subprocess
import threading

import pytest

from app import ytdlp
from app.tools import Tools

BASE = asyncio.run(Tools(None).command())
FFMPEG = BASE[BASE.index("--ffmpeg-location") + 1]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve_dash(folder, *codecs):
    subprocess.run([
        FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:r=10:d=3",
        "-f", "lavfi", "-i", "sine=d=3", "-map", "0:v", "-map", "0:v", "-map", "1:a",
        *codecs, "-pix_fmt", "yuv420p", "-s:v:0", "1280x720", "-s:v:1", "640x360",
        "-f", "dash", str(folder / "시험.mpd")], check=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/시험.mpd"


@pytest.fixture(scope="module")
def manifest(tmp_path_factory):
    """유튜브처럼 영상과 음성이 나뉘어 있고 화질이 여러 개인 DASH 영상."""
    server, url = serve_dash(tmp_path_factory.mktemp("mp4"), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac")
    yield url
    server.shutdown()


@pytest.fixture(scope="module")
def webm_manifest(tmp_path_factory):
    server, url = serve_dash(tmp_path_factory.mktemp("webm"), "-c:v", "libvpx-vp9", "-deadline", "realtime",
                             "-cpu-used", "8", "-c:a", "libopus", "-dash_segment_type", "webm")
    yield url
    server.shutdown()


def fetch(manifest, tmp_path, spec):
    run = subprocess.run(ytdlp.download_args(BASE, manifest, spec, str(tmp_path)), capture_output=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr
    progress = ytdlp.Progress()
    seen = []
    for line in run.stdout.splitlines():
        progress.feed(line)
        seen.append(progress.percent)
    assert seen == sorted(seen) and progress.percent == 99
    text = subprocess.run([FFMPEG, "-hide_banner", "-i", progress.file], capture_output=True, encoding="utf-8").stderr
    return progress.file, dict(re.findall(r"Stream #.*?: (Video|Audio): (.*)", text))


@pytest.mark.parametrize("container", ["mp4", "mkv"])
@pytest.mark.parametrize("quality,height", [(1080, 720), (720, 720), (480, 360)])
def test_video(manifest, tmp_path, container, quality, height):
    file, streams = fetch(manifest, tmp_path, ytdlp.Spec("video", container, quality=quality))
    assert file.endswith("." + container)
    assert f"x{height}" in streams["Video"] and "Audio" in streams


def test_webm(webm_manifest, tmp_path):
    file, streams = fetch(webm_manifest, tmp_path, ytdlp.Spec("video", "webm", quality=720))
    assert file.endswith(".webm")
    assert "x720" in streams["Video"] and streams["Audio"].startswith("opus")


@pytest.mark.parametrize("name,codec", [("mp3", "mp3"), ("m4a", "aac"), ("opus", "opus"), ("wav", "pcm_s16le"), ("flac", "flac")])
def test_audio(manifest, tmp_path, name, codec):
    spec = ytdlp.Spec("audio", name, bitrate=192 if name == "mp3" else None)
    file, streams = fetch(manifest, tmp_path, spec)
    assert file.endswith("." + name)
    assert set(streams) == {"Audio"} and streams["Audio"].startswith(codec)
    if name == "mp3":
        assert "192 kb/s" in streams["Audio"]
