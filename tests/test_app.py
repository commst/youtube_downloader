import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import ytdlp
from server.app import create_app

FAKE = [sys.executable, str(Path(__file__).with_name("fake_ytdlp.py"))]
COOKIES = "\n".join([
    "# Netscape HTTP Cookie File",
    "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t2000000000\tLOGIN_INFO\tsecret",
    ".google.com\tTRUE\t/\tTRUE\t2000000000\tSID\tg",
    ".bank.example\tTRUE\t/\tTRUE\t2000000000\tsession\tprivate",
])


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(ytdlp, "YTDLP", FAKE)
    with TestClient(create_app(tmp_path), headers={"X-Downloader": "1"}) as c:
        c.data = tmp_path
        yield c


def add(client, vid="aaaaaaaaaaa", **options):
    body = {"url": f"https://youtu.be/{vid}", "title": vid, "mode": "video", "format": "mp4", "quality": 1080, **options}
    r = client.post("/api/jobs", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def states(client):
    return {j["id"]: j["state"] for j in client.get("/api/jobs").json()["jobs"]}


def until(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.03)
    raise AssertionError("시간 초과")


def test_queue_runs_two_at_once_and_finishes(client):
    ids = [add(client) for _ in range(4)]
    assert list(states(client).values()) == ["active", "active", "waiting", "waiting"]
    until(lambda: client.get("/api/jobs").json()["jobs"][0]["percent"] == 37)  # 300 중 150, 전체 400
    client.post(f"/api/jobs/{ids[3]}/first")
    client.delete(f"/api/jobs/{ids[0]}")
    now = states(client)
    assert ids[0] not in now and now[ids[3]] == "active" and now[ids[2]] == "waiting"
    assert not (client.data / "downloads" / ids[0]).exists()

    (client.data / "gate").touch()
    until(lambda: set(states(client).values()) == {"done"})
    r = client.get(f"/api/jobs/{ids[2]}/file")
    assert r.content == b"video" and "attachment" in r.headers["content-disposition"]

    client.post("/api/jobs/clear-done")
    assert states(client) == {} and not any((client.data / "downloads").iterdir())


def running(vid):
    lines = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout.splitlines()
    return any(FAKE[1] in line and line.endswith(vid) for line in lines)


def test_cancel_kills_process(client):
    job = add(client, "zzzcancel00")
    until(lambda: running("zzzcancel00"))
    client.delete(f"/api/jobs/{job}")
    assert not running("zzzcancel00")


def test_failure_does_not_stop_queue_and_can_retry(client):
    (client.data / "gate").touch()
    bad, good = add(client, "badbadbadba"), add(client)
    until(lambda: states(client) == {bad: "failed", good: "done"})
    job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["id"] == bad)
    assert job["code"] == "blocked"
    assert client.get(f"/api/jobs/{bad}/file").status_code == 404
    client.post(f"/api/jobs/{bad}/retry")
    assert states(client)[bad] == "active"
    until(lambda: states(client)[bad] == "failed")


def test_info(client):
    r = client.post("/api/info", json={"url": "youtu.be/aaaaaaaaaaa"}).json()
    assert r["qualities"] == [1080, 720, 480, 360] and r["url"].endswith("watch?v=aaaaaaaaaaa")
    assert client.post("/api/info", json={"url": "youtu.be/ageageageag"}).json()["code"] == "age"
    assert client.post("/api/info", json={"url": "youtu.be/botbotbotbo"}).json()["code"] == "bot"
    assert client.post("/api/info", json={"url": "https://example.com/"}).json()["code"] == "url"


def test_login_keeps_only_youtube_and_google_cookies(client):
    assert client.put("/api/login", content="hello").status_code == 422
    logged_out = COOKIES.replace("LOGIN_INFO", "PREF")
    assert client.put("/api/login", content=logged_out).status_code == 422
    assert client.get("/api/jobs").json()["connected"] is False

    assert client.put("/api/login", content=COOKIES).status_code == 200
    file = client.data / "cookies.txt"
    assert "secret" in file.read_text() and "private" not in file.read_text()
    assert file.stat().st_mode & 0o077 == 0
    client.delete("/api/login")
    assert not file.exists() and client.get("/api/jobs").json()["connected"] is False


def test_other_sites_cannot_make_requests(client):
    r = client.post("/api/jobs/clear-done", headers={"X-Downloader": ""})
    assert r.status_code == 403


def test_install_files_are_served(client):
    page = client.get("/").text
    manifest = client.get("/manifest.webmanifest").json()
    # Codespaces의 비공개 포트는 쿠키가 없으면 manifest를 주지 않는다.
    assert 'href="manifest.webmanifest" crossorigin="use-credentials"' in page
    for path in ("/sw.js", "/asleep.html", "/icon-180.png", *(f"/{i['src']}" for i in manifest["icons"])):
        assert client.get(path).status_code == 200


def test_bad_options_are_rejected(client):
    for options in ({"quality": 999}, {"format": "exe"}, {"mode": "audio", "format": "mp3", "quality": None},
                    {"mode": "audio", "format": "flac", "quality": None, "bitrate": 320}):
        body = {"url": "youtu.be/aaaaaaaaaaa", "title": "x", "mode": "video", "format": "mp4", "quality": 1080, **options}
        assert client.post("/api/jobs", json=body).json()["code"] == "option"


@pytest.mark.parametrize("text,ok", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1&t=3", True),
    ("youtu.be/dQw4w9WgXcQ?si=x", True),
    ("https://m.youtube.com/shorts/dQw4w9WgXcQ", True),
    ("https://music.youtube.com/watch?v=dQw4w9WgXcQ", True),
    ("https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ", False),
    ("https://www.youtube.com/watch?v=--exec", False),
    ("https://www.youtube.com/playlist?list=PL1", False),
    ("file:///etc/passwd", False),
    ("http://[", False),
    ("", False),
])
def test_video_url(text, ok):
    assert ytdlp.video_url(text) == ("https://www.youtube.com/watch?v=dQw4w9WgXcQ" if ok else None)


def test_qualities_for_tall_and_wide_videos():
    def best(w, h):
        return ytdlp.summarize({"formats": [{"vcodec": "x", "width": w, "height": h}]})["qualities"][0]
    assert best(1080, 1920) == 1080 and best(1920, 804) == 1080 and best(3840, 2160) == 2160
