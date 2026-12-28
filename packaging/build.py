"""설치 파일을 만든다. Windows에서는 setup.exe, Mac에서는 zip이 dist/에 생긴다."""

import hashlib
import platform
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import deno
import imageio_ffmpeg
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import VERSION  # noqa: E402
from app.system import FOLDER, MAC, NAME, WINDOWS  # noqa: E402

TOOLS, DIST = ROOT / "build" / "tools.zip", ROOT / "dist"
RELEASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"


def fetch(name: str) -> bytes:
    with urllib.request.urlopen(RELEASE + name, timeout=120) as r:
        return r.read()


def collect_tools() -> None:
    TOOLS.parent.mkdir(exist_ok=True)
    exe = ".exe" if WINDOWS else ""
    asset = "yt-dlp.exe" if WINDOWS else "yt-dlp_macos"
    body = fetch(asset)
    digest = hashlib.sha256(body).hexdigest()
    if f"{digest}  {asset}" not in fetch("SHA2-256SUMS").decode().splitlines():
        raise SystemExit("yt-dlp 파일의 체크섬이 맞지 않습니다.")
    # PyInstaller는 Mac 실행 파일을 고쳐 서명하는데, 그러면 yt-dlp가 망가진다. 그래서 zip에 담아 넘긴다.
    with zipfile.ZipFile(TOOLS, "w") as bundle:
        bundle.writestr(f"yt-dlp{exe}", body)
        bundle.write(imageio_ffmpeg.get_ffmpeg_exe(), f"ffmpeg{exe}")
        bundle.write(deno.find_deno_bin(), f"deno{exe}")
        bundle.writestr("build.txt", f"{VERSION} {digest}")


def make_icon() -> None:
    icon = Image.open(ROOT / "app" / "static" / "icon-512.png")
    if WINDOWS:
        sizes = [(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
        icon.save(ROOT / "build" / "icon.ico", sizes=sizes)
    else:  # Mac 아이콘은 둘레를 조금 비워 다른 앱과 크기를 맞춘다
        canvas = Image.new("RGBA", (1024, 1024))
        canvas.paste(icon.resize((840, 840), Image.Resampling.LANCZOS), (92, 92))
        canvas.save(ROOT / "build" / "icon.png")


def main() -> None:
    if not (WINDOWS or MAC):
        raise SystemExit("Windows나 Mac에서 실행해 주세요.")
    collect_tools()
    make_icon()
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
