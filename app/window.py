"""프로그램의 전용 창과 유튜브 로그인 창."""

import logging
import threading
import time
from collections.abc import Callable
from urllib.parse import urlsplit

import webview
from webview.errors import WebViewException

from . import system

LOGIN_URL = ("https://accounts.google.com/ServiceLogin?service=youtube&continue="
             "https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26app%3Ddesktop%26next%3D%252F")
TEXTS = {
    "global.quitConfirmation": "아직 다운로드하고 있습니다. 멈추고 끝낼까요?",
    "global.ok": "확인", "global.quit": "끝내기", "global.cancel": "취소",
}


def available() -> bool:
    """이 PC에서 전용 창을 띄울 수 있는지 본다. 없으면 브라우저로 화면을 연다."""
    try:
        if system.WINDOWS:
            from webview.platforms import winforms
            return winforms.renderer == "edgechromium"  # 구형 Windows에는 WebView2가 없을 수 있다
        if system.MAC:
            from webview.platforms import cocoa  # noqa: F401
            return True
    except Exception:
        logging.exception("전용 창을 쓸 수 없습니다")
    return False


def _cookie_text(window: webview.Window) -> str:
    """창에 있는 쿠키를 cookies.txt 형식으로 돌려준다."""
    lines = []
    for cookie in window.get_cookies():
        for c in cookie.values():
            lines.append("\t".join([c["domain"], "TRUE" if c["domain"].startswith(".") else "FALSE", c["path"] or "/",
                                    "TRUE" if c["secure"] else "FALSE", "0", c.key, c.value]))
    return "\n".join(lines)


class Window:
    def __init__(self):
        self.main: webview.Window | None = None
        self.login: webview.Window | None = None
        self.loaded = self.closed = False

    def run(self, **page) -> None:
        """창을 열고, 닫힐 때까지 기다린다. 메인 스레드에서만 부를 수 있다."""
        self.main = webview.create_window(system.NAME, width=1120, height=860, min_size=(420, 560),
                                          background_color="#BFD6FF", text_select=True, **page)
        self.main.events.loaded += self._on_loaded
        self.main.events.closed += self._on_closed
        try:
            # 로그인 창의 쿠키가 PC에 남지 않도록 시크릿 모드로 연다.
            webview.start(localization=TEXTS, private_mode=True)
        finally:
            self.closed = True

    def _on_loaded(self) -> None:
        self.loaded = True

    def _on_closed(self) -> None:
        self.closed = True
        if self.login:
            self.login.destroy()

    def ask_before_closing(self, ask: bool) -> None:
        if self.main:
            self.main.confirm_close = ask

    def show(self) -> None:
        self.main.restore()
        self.main.show()

    def log_in(self, save: Callable[[str], None]) -> None:
        """로그인 창을 연다. 로그인이 끝나면 쿠키를 save에 넘기고 창을 닫는다."""
        if self.login:
            self.login.show()
            return
        self.login = window = webview.create_window("유튜브 로그인", LOGIN_URL, width=520, height=760)
        window.events.closed += self._on_login_closed
        threading.Thread(target=self._wait_for_login, args=(window, save), daemon=True).start()

    def _on_login_closed(self) -> None:
        self.login = None

    def _wait_for_login(self, window: webview.Window, save: Callable[[str], None]) -> None:
        while self.login is window:
            time.sleep(1)
            try:
                host = urlsplit(window.get_current_url() or "").hostname or ""
                if host != "youtube.com" and not host.endswith(".youtube.com"):
                    continue
                text = _cookie_text(window)
                if "\tLOGIN_INFO\t" not in text:
                    continue
                save(text)
                window.clear_cookies()
                window.destroy()
                return
            except WebViewException:
                continue  # 화면이 바뀌는 중이다
            except Exception:
                logging.exception("로그인 정보를 읽지 못했습니다")


def check(report: str) -> int:
    """설치 파일을 만든 뒤, 로그인 창이 열리고 쿠키를 읽을 수 있는지 적어 남긴다."""
    shell, lines, saved = Window(), [], threading.Event()

    def save(text: str) -> None:
        lines.extend(x for x in text.splitlines() if "LOGIN_INFO" in x)
        saved.set()

    def steps() -> None:
        try:
            shell.main.events.loaded.wait(60)
            shell.log_in(save)
            login = shell.login
            time.sleep(15)
            lines.append(f"로그인 화면: {login.get_current_url()[:60]}")
            lines.append(" ".join((login.evaluate_js("document.body.innerText") or "").split())[:300])
            login.load_url("https://www.youtube.com/")
            time.sleep(10)
            login.evaluate_js("document.cookie = 'LOGIN_INFO=test; domain=.youtube.com; path=/; secure'; 1")
            saved.wait(20)
            time.sleep(3)
            lines.append(f"로그인 창 닫힘: {shell.login is None}")
        except Exception as e:
            lines.append(f"실패: {e!r}")
        finally:
            shell.main.destroy()

    threading.Thread(target=steps, daemon=True).start()
    shell.run(html="<p>시험</p>")
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return 0 if saved.is_set() else 1
