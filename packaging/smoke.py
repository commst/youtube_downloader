"""만든 프로그램을 실제로 켜서 확인한다. Windows에서는 설치 파일로 설치한 것을 켠다."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.system import FOLDER, MAC, NAME, desktop_folder  # noqa: E402

URL = "http://127.0.0.1:47820/"


def call(path: str, body: dict | None = None) -> tuple[int, dict | None]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, {"X-Downloader": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=150) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def main() -> None:
    temp = Path(tempfile.mkdtemp())
    if MAC:
        program = ROOT / "dist" / f"{NAME}.app" / "Contents" / "MacOS" / FOLDER
    else:
        subprocess.run([ROOT / "dist" / f"{FOLDER}-windows-setup.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
        program = Path(os.environ["LOCALAPPDATA"]) / "Programs" / FOLDER / f"{FOLDER}.exe"
    env = {**os.environ, "DOWNLOADER_DATA": str(temp / "data"), "DOWNLOADER_OUTPUT": str(temp / "out"),
           "DOWNLOADER_NO_BROWSER": "1"}

    report = temp / "check.txt"
    code = subprocess.run([program, "--check", report], env=env, timeout=240).returncode
    lines = report.read_text(encoding="utf-8").splitlines() if report.exists() else ["보고서 없음"]
    print(*[x for x in lines if "version" in x or "runtimes" in x or "없음" in x], sep="\n")
    assert code == 0, "\n".join(lines)

    app = subprocess.Popen([program], env=env)
    try:
        for _ in range(60):
            try:
                status, about = call("api/app")
                break
            except OSError:
                time.sleep(1)
        else:
            raise AssertionError("프로그램이 켜지지 않았습니다.")
        print(about)
        assert about["shortcut"]
        with urllib.request.urlopen(URL) as r:
            assert "주소만 붙여넣으세요" in r.read().decode()

        status, answer = call("api/shortcut", {})
        assert status == 200, answer
        names = [f.name for f in desktop_folder().iterdir()]
        print("바탕 화면:", names)
        assert any(FOLDER in n or "다운로더" in n for n in map(normal, names))

        # 유튜브가 이 시험용 서버를 막을 수 있으므로 결과는 기록만 한다.
        print("유튜브:", call("api/info", {"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}))

        call("api/leaving", {})
        app.wait(40)
        print("화면을 닫은 뒤 끝남")
    finally:
        app.kill()
        log = temp / "data" / "log.txt"
        if log.exists():
            print(log.read_text(encoding="utf-8"))


def normal(name: str) -> str:
    return unicodedata.normalize("NFC", name)


if __name__ == "__main__":
    main()
