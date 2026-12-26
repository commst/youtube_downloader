# 유튜브 다운로더

유튜브 주소를 넣으면 영상이나 음원을 내려받는 웹 프로그램입니다. GitHub Codespaces에서 실행합니다.

## 실행하기

1. [Codespace 만들기](https://codespaces.new/commst/youtube-downloader)를 엽니다. 처음에는 설치 때문에 몇 분 걸립니다.
2. 설치가 끝나면 프로그램 화면이 새 탭에 열립니다. 열리지 않으면 아래쪽 **포트** 탭에서 8000번 주소를 여세요. 팝업이 차단되었을 수 있습니다.
3. 다음부터는 [내 Codespaces](https://github.com/codespaces)에서 만들어 둔 것을 다시 여세요.

프로그램이 꺼져 있으면 터미널에서 `bash start.sh`를 실행하세요.

다 쓴 뒤에는 [내 Codespaces](https://github.com/codespaces)에서 **Stop codespace**를 눌러 주세요. 켜져 있는 동안 무료 사용 시간이 줄어듭니다.

## 기능

- **영상:** 화질(360p~4K)과 파일 형식(MP4, WebM, MKV)을 고릅니다. 영상에 없는 화질은 고를 수 없습니다.
- **음원:** MP3, M4A, OPUS, WAV, FLAC으로 저장합니다. MP3는 음질도 고를 수 있습니다. M4A와 OPUS는 되도록 유튜브 원본 음질 그대로 저장합니다.
- **대기열:** 한 번에 2개씩 받고 나머지는 차례를 기다립니다. 순서를 앞당기거나 취소하고, 실패한 항목은 다시 시도할 수 있습니다.

받은 파일은 완료되면 브라우저가 내 컴퓨터로 내려받습니다. 브라우저가 여러 파일의 다운로드를 허용할지 물으면 허용해 주세요. **저장** 버튼으로 다시 받을 수도 있습니다.

프로그램을 껐다 켜면 대기열과 Codespace에 남은 파일은 지워집니다.

## 유튜브 로그인

성인인증이 필요한 영상처럼 로그인해야 볼 수 있는 영상에만 필요합니다. 비밀번호 대신 쿠키 파일을 씁니다.

1. 브라우저의 시크릿 창에서 유튜브에 로그인합니다.
2. 같은 창에서 쿠키를 Netscape 형식의 `cookies.txt`로 내보냅니다. 방법은 [yt-dlp 안내](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies)를 참고하세요.
3. 시크릿 창을 닫습니다. 열어 두면 쿠키가 곧 바뀌어 쓸 수 없게 됩니다.
4. 프로그램에서 **유튜브 로그인**을 누르고 파일을 고릅니다.

주의할 점:

- `cookies.txt`는 비밀번호와 같습니다. 다른 사람에게 주지 말고, 연결한 뒤에는 내 컴퓨터에서 지우세요.
- 프로그램은 유튜브와 구글의 쿠키만 이 Codespace의 `data/cookies.txt`에 저장합니다. 저장소에는 올라가지 않습니다. **연결 해제**를 누르면 지워집니다.
- 유튜브가 이 방식으로 쓰는 계정을 정지할 수 있습니다. 주 계정은 피하세요.
- 8000번 포트의 공개 범위를 **Public**으로 바꾸지 마세요. 누구나 내 계정으로 다운로드할 수 있게 됩니다.

## 문제가 생기면

- **"유튜브가 이 서버의 접속을 막았습니다":** 유튜브는 Codespaces 같은 클라우드 서버를 막기도 합니다. 유튜브 계정을 연결하거나, 이 저장소를 내 컴퓨터에 받아 실행해 보세요.
- **갑자기 다운로드가 안 될 때:** 터미널에서 Ctrl+C로 끄고 `bash start.sh`를 다시 실행하면 yt-dlp가 최신으로 바뀝니다.

내 컴퓨터(macOS, Linux, Windows의 WSL)에서 실행하려면 Python 3.11 이상과 ffmpeg를 설치한 뒤 다음을 실행하세요.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
bash start.sh
```

그다음 브라우저에서 `http://127.0.0.1:8000`을 여세요.

## 사용 범위

유튜브 약관은 허락 없는 다운로드를 제한합니다. 본인의 영상이나 허락받은 영상에만 사용하세요.

## 개발

```bash
pip install -r requirements-dev.txt
python -m pytest
```
