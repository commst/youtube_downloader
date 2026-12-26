#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if python -c 'import socket; socket.create_connection(("127.0.0.1", 8000), 1)' 2>/dev/null; then
  echo "이미 실행 중입니다. 아래쪽 '포트' 탭에서 8000번 주소를 여세요."
  exit 0
fi

# 유튜브가 자주 바뀌므로 시작할 때마다 yt-dlp를 최신으로 맞춘다.
echo "yt-dlp를 업데이트합니다."
pip install --quiet --upgrade "yt-dlp[default,deno]" || echo "업데이트하지 못해 설치된 버전으로 실행합니다."

echo "실행 중입니다. 끝내려면 Ctrl+C를 누르세요."
exec python -m uvicorn server.app:app --host 127.0.0.1 --port 8000 --log-level warning
