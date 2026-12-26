"""설치 파일을 만든다. Windows에서는 setup.exe, Mac에서는 zip이 dist/에 생긴다."""

import hashlib
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import deno
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import VERSION  # noqa: E402
from app.system import FOLDER, MAC, NAME, WINDOWS  # noqa: E402

TOOLS, DIST = ROOT / "build" / "tools", ROOT / "dist"
RELEASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"


def fetch(name: str) -> bytes:
    with urllib.request.urlopen(RELEASE + name, timeout=120) as r:
        return r.read()


def collect_tools() -> None:
    shutil.rmtree(TOOLS, ignore_errors=True)
    TOOLS.mkdir(parents=True)
    exe = ".exe" if WINDOWS else ""
    asset = "yt-dlp.exe" if WINDOWS else "yt-dlp_macos"
    body = fetch(asset)
    digest = hashlib.sha256(body).hexdigest()
    if f"{digest}  {asset}" not in fetch("SHA2-256SUMS").decode().splitlines():
        raise SystemExit("yt-dlp 파일의 체크섬이 맞지 않습니다.")
    (TOOLS / f"yt-dlp{exe}").write_bytes(body)
    shutil.copyfile(imageio_ffmpeg.get_ffmpeg_exe(), TOOLS / f"ffmpeg{exe}")
    shutil.copyfile(deno.find_deno_bin(), TOOLS / f"deno{exe}")
    for file in TOOLS.iterdir():
        file.chmod(0o755)
    (TOOLS / "build.txt").write_text(f"{VERSION} {digest}")


def main() -> None:
    if not (WINDOWS or MAC):
        raise SystemExit("Windows나 Mac에서 실행해 주세요.")
    collect_tools()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    str(ROOT / "packaging" / "app.spec")], cwd=ROOT, check=True)
    if WINDOWS:
        subprocess.run(["iscc", f"/DVersion={VERSION}", str(ROOT / "packaging" / "installer.iss")], check=True)
    else:
        arch = "apple-silicon" if platform.machine() == "arm64" else "intel"
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(DIST / f"{NAME}.app"),
                        str(DIST / f"{FOLDER}-mac-{arch}.zip")], check=True)


if __name__ == "__main__":
    main()
