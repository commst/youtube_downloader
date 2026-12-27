# 유튜브 다운로더

유튜브 주소를 붙여넣어 영상이나 음원으로 저장하는 Windows, Mac용 프로그램입니다.

**받기와 설치 방법: https://commst.github.io/youtube_downloader/**

## 쓰는 방법

1. 프로그램을 실행하면 전용 창이 열립니다. WebView2가 없는 오래된 Windows에서는 브라우저에 열립니다.
2. 유튜브 주소를 붙여넣고 **불러오기**를 누릅니다.
3. 영상이나 음원, 화질과 형식을 고르고 다운로드합니다. 파일은 PC의 **다운로드** 폴더에 저장됩니다.

- **대기열:** 한 번에 2개씩 받습니다. 순서를 앞당기거나 취소하고, 실패한 항목은 다시 시도할 수 있습니다.
- **바로가기 아이콘 만들기:** 화면 오른쪽 위 버튼을 누르면 바탕 화면에 앱 아이콘이 생깁니다.
- **끝내기:** 창을 닫으면 프로그램도 끝납니다. 받는 중인 항목이 있으면 먼저 물어봅니다.

## 유튜브 로그인

성인인증이 필요한 영상처럼 로그인해야 볼 수 있는 영상에만 필요합니다. 비밀번호는 구글의 로그인 화면에만 입력합니다.

1. **유튜브 로그인**을 누르고 **로그인 창 열기**를 누릅니다.
2. 새로 열린 창에서 구글 계정으로 로그인합니다. 끝나면 창이 저절로 닫히고 연결됩니다.

로그인 상태(유튜브와 구글의 쿠키)만 이 PC에 저장하고, **연결 해제**를 누르면 지웁니다. 유튜브가 이 방식으로 쓰는 계정을 정지할 수 있으니 주 계정은 피하세요.

구글이 로그인 창을 막으면 **로그인 창에서 막힌다면**을 펼쳐 다른 방법을 고르세요.

- **파이어폭스와 연결:** 파이어폭스에서 유튜브에 로그인해 두면, 영상을 받을 때마다 그 로그인 상태를 읽습니다. 따로 저장하지 않습니다.
- **쿠키 파일:** Netscape 형식의 `cookies.txt`를 고릅니다. 내보내는 방법은 [yt-dlp 안내](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies)를 참고하세요. 이 파일은 비밀번호와 같으니 다른 사람에게 주지 말고, 연결한 뒤에는 지우세요.

## 문제가 생기면

- **갑자기 다운로드가 안 될 때:** 프로그램을 끝냈다가 다시 실행하세요. 실행할 때 yt-dlp를 최신으로 맞춥니다(12시간에 한 번).
- **오류 기록:** Windows는 `%LOCALAPPDATA%\YoutubeDownloader\log.txt`, Mac은 `~/Library/Application Support/YoutubeDownloader/log.txt`에 있습니다.

## 사용 범위

유튜브 약관은 허락 없는 다운로드를 제한합니다. 본인의 영상이나 허락받은 영상에만 사용하세요. YouTube 및 Google과 관계없는 개인 제작 프로그램입니다. 함께 들어 있는 프로그램은 [NOTICE.txt](NOTICE.txt)에 적었습니다.

## 개발

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app        # 실행
python -m pytest     # 테스트
```

- `dev`에 올리면 GitHub Actions가 Windows와 Mac에서 테스트하고 설치 파일을 만들어 봅니다.
- 새 버전을 내려면 `app/__init__.py`의 `VERSION`을 바꾸고 같은 번호의 태그(예: `v0.1.0`)를 올립니다. 설치 파일이 Releases에 올라갑니다.
- `site/`는 안내 페이지입니다.
