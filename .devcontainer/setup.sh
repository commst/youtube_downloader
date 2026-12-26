#!/usr/bin/env bash
set -e
# 이미지에 들어 있는 다른 저장소가 고장 나도 ffmpeg는 설치할 수 있게 한다.
sudo apt-get update || true
sudo apt-get install -y --no-install-recommends ffmpeg
pip install -r requirements.txt
