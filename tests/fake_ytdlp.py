"""네트워크 없이 대기열을 시험하기 위한 가짜 yt-dlp."""

import json
import pathlib
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

args = sys.argv[1:]
url = args[-1]
vid = url[-11:]

if vid.startswith("age"):
    sys.exit("ERROR: [youtube] x: Sign in to confirm your age. This video may be inappropriate for some users.")
if vid.startswith("bot"):
    sys.exit("ERROR: [youtube] x: Sign in to confirm you’re not a bot. Use --cookies")
if "--dump-single-json" in args:
    print("[youtube] x: Downloading webpage", flush=True)
    print("[youtube] x: Downloading tv player API JSON", flush=True)
    time.sleep(1.5 if vid.startswith("slow") else 0)
    print(json.dumps({"title": "시험 <b>영상</b>", "channel": "시험 채널", "duration": 754, "thumbnail": "",
                      "playable_in_embed": not vid.startswith("noembed"),
                      "formats": [{"vcodec": "avc1", "width": 1920, "height": 1080}]}))
    sys.exit()

folder = pathlib.Path(args[args.index("-P") + 1])
gate = folder.parent.parent / "gate"  # 이 파일이 생길 때까지 다운로드를 끝내지 않는다
print('FMT|[{"format_id": "v", "filesize": 300}, {"format_id": "a", "filesize": 100}]', flush=True)
print("PROG|v|150|300|NA", flush=True)
(folder / "partial.part").write_text("x")
while not gate.exists():
    (folder.parent.parent / "beat").touch()
    time.sleep(0.02)
if vid.startswith("bad"):
    sys.exit("ERROR: unable to download video data: HTTP Error 403: Forbidden")
print("PROG|v|300|300|NA\nPROG|a|100|100|NA\nPOST|", flush=True)
(folder / "partial.part").unlink()
file = folder / "시험 영상.mp4"
file.write_text("video")
print(f"FILE|{file}", flush=True)
