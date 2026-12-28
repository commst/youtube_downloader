import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from app import VERSION
from app.system import FOLDER, NAME

icon = str(ROOT / "build" / ("icon.ico" if sys.platform == "win32" else "icon.png"))
analysis = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "app" / "static"), "app/static"),
           (str(ROOT / "build" / "tools.zip"), "."),
           (str(ROOT / "NOTICE.txt"), ".")],
    hiddenimports=["uvicorn.loops.auto", "uvicorn.protocols.http.auto", "uvicorn.protocols.http.h11_impl",
                   "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on"],
    excludes=["yt_dlp", "imageio_ffmpeg", "deno", "numpy", "PIL", "tkinter"],
)
exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name=FOLDER, console=False, icon=icon)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name=FOLDER)
if sys.platform == "darwin":
    BUNDLE(folder, name=f"{NAME}.app", icon=icon, bundle_identifier="io.github.commst.youtube-downloader",
           version=VERSION, info_plist={"CFBundleDisplayName": NAME})
