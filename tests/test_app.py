import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import system, ytdlp
from app.app import create_app
from app.jobs import unused
from app.theme import THEMES

FAKE = [sys.executable, str(Path(__file__).with_name("fake_ytdlp.py"))]
COOKIES = "\n".join([
    "# Netscape HTTP Cookie File",
    "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t2000000000\tLOGIN_INFO\tsecret",
    ".google.com\tTRUE\t/\tTRUE\t2000000000\tSID\tg",
    ".bank.example\tTRUE\t/\tTRUE\t2000000000\tsession\tprivate",
])


class FakeTools:
    def start(self):
        pass

    async def close(self):
        pass

    async def command(self):
        return FAKE


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path, tmp_path / "output", FakeTools())
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Downloader": "1"}) as c:
        c.data, c.output = tmp_path, tmp_path / "output"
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
    names = {"시험 영상.mp4", "시험 영상 (2).mp4", "시험 영상 (3).mp4"}
    assert {f.name for f in client.output.iterdir()} == names
    assert not any((client.data / "downloads").iterdir())

    client.post("/api/jobs/clear-done")
    assert states(client) == {} and {f.name for f in client.output.iterdir()} == names  # 받은 파일은 남긴다


def test_cancel_kills_process(client):
    job = add(client)
    beat = client.data / "beat"
    until(beat.exists)
    client.delete(f"/api/jobs/{job}")
    time.sleep(0.1)
    before = beat.stat().st_mtime_ns
    time.sleep(0.3)
    assert beat.stat().st_mtime_ns == before


def test_failure_does_not_stop_queue_and_can_retry(client):
    (client.data / "gate").touch()
    bad, good = add(client, "badbadbadba"), add(client)
    until(lambda: states(client) == {bad: "failed", good: "done"})
    job = next(j for j in client.get("/api/jobs").json()["jobs"] if j["id"] == bad)
    assert job["code"] == "blocked"
    assert client.post(f"/api/jobs/{bad}/reveal").json()["code"] == "moved"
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
    assert client.get("/api/jobs").json()["login"] is None

    assert client.put("/api/login", content=COOKIES).status_code == 200
    file = client.data / "cookies.txt"
    assert "secret" in file.read_text() and "private" not in file.read_text()
    if not system.WINDOWS:
        assert file.stat().st_mode & 0o077 == 0
    client.delete("/api/login")
    assert not file.exists() and client.get("/api/jobs").json()["login"] is None


def test_login_with_open_firefox(client, monkeypatch):
    root = client.data / "profiles"
    monkeypatch.setenv("DOWNLOADER_FIREFOX", str(root))

    def connect():
        return client.post("/api/login/firefox")

    assert "찾지 못했습니다" in connect().json()["message"]
    (root / "a.default").mkdir(parents=True)
    browser = sqlite3.connect(root / "a.default" / "cookies.sqlite", isolation_level=None)
    browser.execute("PRAGMA journal_mode = WAL")
    browser.execute("PRAGMA user_version = 16")
    browser.execute("CREATE TABLE moz_cookies (originAttributes, name, value, host, path, expiry, isSecure)")
    assert "로그인이 없습니다" in connect().json()["message"]

    # 파이어폭스를 닫지 않아 -wal 파일에만 있는 로그인도 읽는다.
    add_cookie = "INSERT INTO moz_cookies VALUES (?, ?, ?, ?, '/', 2000000000000, 1)"
    browser.execute(add_cookie, ("", "LOGIN_INFO", "secret", ".youtube.com"))
    browser.execute(add_cookie, ("", "session", "private", ".bank.example"))
    browser.execute(add_cookie, ("^userContextId=2", "LOGIN_INFO", "other", ".youtube.com"))
    assert connect().status_code == 200
    assert client.get("/api/jobs").json()["login"] == "firefox"
    store = client.app.state.queue.cookies
    with store.copy() as jar:
        lines = Path(jar).read_text().splitlines()
    assert lines[1:] == [".youtube.com\tTRUE\t/\tTRUE\t2000000000\tLOGIN_INFO\tsecret"]
    assert not Path(jar).exists()

    browser.execute("DELETE FROM moz_cookies")  # 로그아웃해도 공개 영상은 받을 수 있다
    with store.copy() as jar:
        assert jar is None
    browser.close()
    client.delete("/api/login")
    assert client.get("/api/jobs").json()["login"] is None


def test_login_in_own_window(tmp_path):
    class FakeWindow:
        loaded = True

        def log_in(self, save):
            save(COOKIES)

        def show(self):
            self.shown = True

    window = FakeWindow()
    app = create_app(tmp_path, tmp_path / "output", FakeTools(), window)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Downloader": "1"}) as c:
        assert c.get("/api/app").json()["window"] is True
        assert c.post("/api/login/window").status_code == 200
        assert c.get("/api/jobs").json()["login"] == "file"
        assert c.post("/api/show").json() is True and window.shown


def test_other_sites_cannot_make_requests(client):
    r = client.post("/api/jobs/clear-done", headers={"X-Downloader": ""})
    assert r.status_code == 403
    assert client.get("/api/jobs", headers={"Host": "evil.example"}).status_code == 403


def test_leaves_after_page_is_closed(client, monkeypatch):
    presence = client.app.state.presence
    now = time.monotonic()
    client.post("/api/leaving")
    monkeypatch.setattr(time, "monotonic", lambda: now + 60)
    assert presence.gone
    client.get("/api/jobs")  # 새로 고침
    assert not presence.gone


def test_unused_name(tmp_path):
    (tmp_path / "a.b.mp4").touch()
    assert unused(tmp_path, "a.b.mp4").name == "a.b (2).mp4"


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


def test_playable():
    playable = lambda **info: ytdlp.summarize(info)["playable"]  # noqa: E731
    assert playable() and playable(playable_in_embed=True, age_limit=0)
    assert not playable(playable_in_embed=False) and not playable(age_limit=18)


def test_theme_is_remembered(client):
    assert 'data-theme="auto"' in client.get("/").text
    assert client.put("/api/theme", json={"theme": "nam"}).status_code == 200
    assert 'data-theme="nam"' in client.get("/").text
    assert client.put("/api/theme", json={"theme": '"><script>'}).json()["code"] == "theme"
    (client.data / "theme").write_bytes(b"\xff")
    assert 'data-theme="auto"' in client.get("/").text


def test_theme_backgrounds_match_screen():
    style = (Path(system.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    for name, color in THEMES.items():
        block = ":root" if name in ("auto", "hanji") else f'[data-theme="{name}"]'
        assert f"--bg: {color.lower()};" in style.split(block + " {", 1)[1].split("}", 1)[0], name


def test_clipboard_gives_only_youtube_links(client, monkeypatch):
    monkeypatch.setattr(system, "clipboard_text", lambda: " https://youtu.be/dQw4w9WgXcQ?si=x\n")
    assert client.post("/api/clipboard").json() == {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    monkeypatch.setattr(system, "clipboard_text", lambda: "비밀번호")
    r = client.post("/api/clipboard")
    assert r.status_code == 422 and "비밀번호" not in r.text


def test_choose_folder(tmp_path):
    class FakeWindow:
        loaded = True
        answer = None

        def choose_folder(self, now):
            return self.answer

    def start():
        app = create_app(tmp_path, tmp_path / "output", FakeTools(), window)
        return TestClient(app, base_url="http://127.0.0.1", headers={"X-Downloader": "1"})

    window, chosen = FakeWindow(), tmp_path / "내 영상"
    chosen.mkdir()
    (tmp_path / "gate").touch()
    with start() as c:
        assert c.post("/api/folder").json() == {"output": str(tmp_path / "output")}  # 취소
        window.answer = tmp_path / "없는 폴더"
        assert c.post("/api/folder").json()["code"] == "folder"
        window.answer = chosen
        assert c.post("/api/folder").json() == {"output": str(chosen)}
        add(c)
        until(lambda: list(states(c).values()) == ["done"])
        assert [f.name for f in chosen.iterdir()] == ["시험 영상.mp4"]
    with start() as c:  # 다시 켜도 그대로다
        assert c.get("/api/app").json()["output"] == str(chosen)


def test_missing_folder_fails_before_download(client):
    (client.data / "file").touch()
    client.app.state.queue.output = client.data / "file" / "x"
    add(client)
    until(lambda: list(states(client).values()) == ["failed"])
    assert client.get("/api/jobs").json()["jobs"][0]["code"] == "folder"


def test_info_progress(client):
    assert client.get("/api/info/a").json() is None
    with ThreadPoolExecutor() as pool:
        answer = pool.submit(client.post, "/api/info", json={"url": "youtu.be/slowslowslo", "key": "a"})
        until(lambda: (client.get("/api/info/a").json() or {}).get("percent") == 60)
        assert answer.result().json()["title"] == "시험 <b>영상</b>"
    assert client.get("/api/info/a").json() is None


def test_info_progress_never_goes_back():
    progress = ytdlp.InfoProgress()
    seen = []
    for line in ["[youtube] x: Downloading webpage", "[youtube] x: Downloading tv client config",
                 "[youtube] x: Downloading player abc-tv", "[youtube] x: Downloading tv player API JSON",
                 "[youtube] x: Downloading webpage", "[youtube] [jsc:deno] Solving JS challenges using deno",
                 "[youtube] x: Downloading m3u8 information"]:
        progress.feed(line)
        seen.append(progress.percent)
    assert seen == [25, 40, 40, 60, 60, 75, 90]
