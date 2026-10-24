from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from loguru import logger
from playwright.sync_api import sync_playwright

SESSION_TTL_SECONDS = 900
VIEWPORT_WIDTH = 1000
VIEWPORT_HEIGHT = 720

_COMMON_HOST_SUFFIXES = (
    "google.com",
    "gstatic.com",
    "googleapis.com",
    "recaptcha.net",
    "cloudflare.com",
    "cloudflareinsights.com",
)

UserLoader = Callable[[Any, str, str], dict[str, Any]]


@dataclass(frozen=True)
class BrowserLoginConfig:
    key: str
    login_url: str
    home_url: str
    home_host: str
    allowed_hosts: tuple[str, ...]
    cookie_domains: tuple[str, ...]
    required_cookie: str
    user_loader: UserLoader
    dismiss_button: str = ""
    proxy_required: bool = False
    extra_allowed_hosts: tuple[str, ...] = field(default_factory=tuple)

    def allowed_suffixes(self) -> tuple[str, ...]:
        return tuple(self.allowed_hosts) + self.extra_allowed_hosts + _COMMON_HOST_SUFFIXES


def normalize_proxy(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if "://" not in text:
        return f"http://{text}"
    return text


def ensure_display() -> None:
    if os.environ.get("DISPLAY"):
        return
    socket_path = "/tmp/.X11-unix/X99"
    if not os.path.exists(socket_path):
        subprocess.Popen(
            ["Xvfb", ":99", "-screen", "0", "1280x900x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        for _ in range(30):
            if os.path.exists(socket_path):
                break
            time.sleep(0.1)
    os.environ["DISPLAY"] = ":99"


def collect_cookie_string(context, domains: tuple[str, ...]) -> str:
    cookies = context.cookies()
    selected = [
        cookie
        for cookie in cookies
        if any(
            str(cookie.get("domain") or "").lstrip(".") == domain.lstrip(".")
            or str(cookie.get("domain") or "").endswith(f".{domain.lstrip('.')}")
            for domain in domains
        )
    ]
    return "; ".join(
        f"{cookie.get('name')}={cookie.get('value')}" for cookie in selected
    )


class BrowserLoginSession:
    def __init__(self, user_id: int, proxy: str, config: BrowserLoginConfig):
        self.id = uuid.uuid4().hex
        self.user_id = user_id
        self.config = config
        self.proxy = normalize_proxy(proxy)
        self.created_at = time.time()
        self.last_active = time.time()
        self.seq = 0
        self.closed = False
        self.error = ""
        self.ready = False
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._latest: Optional[dict[str, Any]] = None
        self._commands: queue.Queue = queue.Queue()
        self._pending_acks: list[int] = []
        self._aborted_hosts: set[str] = set()
        self._thread = threading.Thread(
            target=self._run, name=f"{config.key}-login-{self.id[:8]}", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def enqueue(self, payload: dict[str, Any]) -> None:
        self.last_active = time.time()
        self._commands.put(("input", payload))

    def finish(self, timeout: float = 90.0) -> dict[str, Any]:
        self.last_active = time.time()
        result_queue: queue.Queue = queue.Queue(maxsize=1)
        self._commands.put(("finish", result_queue))
        try:
            status, value = result_queue.get(timeout=timeout)
        except queue.Empty as exc:
            raise RuntimeError("登录窗口响应超时，请重试") from exc
        if status == "error":
            raise RuntimeError(str(value))
        return dict(value)

    def close(self) -> None:
        with self._cond:
            self.closed = True
            self._cond.notify_all()

    def wait_frame(self, after: int, timeout: float = 20.0) -> dict[str, Any]:
        deadline = time.time() + timeout
        with self._cond:
            while True:
                if self._latest is not None and self._latest.get("seq", 0) > after:
                    return dict(self._latest)
                if self.closed:
                    return {"seq": self.seq, "closed": True, "error": self.error}
                remaining = deadline - time.time()
                if remaining <= 0:
                    return {"seq": self.seq, "closed": self.closed, "error": self.error}
                self._cond.wait(timeout=min(remaining, 1.0))

    def _fail(self, message: str) -> None:
        with self._cond:
            self.error = message
            self.closed = True
            self._cond.notify_all()

    def _on_frame(self, event: dict[str, Any]) -> None:
        data = event.get("data") or ""
        if not data:
            return
        with self._cond:
            self.seq += 1
            self._latest = {
                "seq": self.seq,
                "w": VIEWPORT_WIDTH,
                "h": VIEWPORT_HEIGHT,
                "img": data,
            }
            self._cond.notify_all()
        session_id = event.get("sessionId")
        if session_id is not None:
            self._pending_acks.append(int(session_id))

    def _dismiss_cookie_banner(self, page) -> None:
        if not self.config.dismiss_button:
            return
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                button = page.get_by_role("button", name=self.config.dismiss_button)
                if button.count() and button.first.is_visible():
                    button.first.click(timeout=3000)
                    return
            except Exception:
                pass
            try:
                page.wait_for_timeout(500)
            except Exception:
                return

    def _route(self, route) -> None:
        url = route.request.url or ""
        if url.startswith(("data:", "blob:", "about:")):
            route.continue_()
            return
        host = (urlparse(url).hostname or "").lower()
        if any(
            host == suffix or host.endswith(f".{suffix}")
            for suffix in self.config.allowed_suffixes()
        ):
            route.continue_()
            return
        if host not in self._aborted_hosts:
            self._aborted_hosts.add(host)
            logger.warning(
                f"{self.config.key} login blocked non-whitelisted host {host}: {url[:200]}"
            )
        route.abort()

    def _log_failed_request(self, request) -> None:
        url = request.url or ""
        if not any(
            token in url
            for token in ("instagram.com", "fbsbx.com", "facebook", "recaptcha", "gstatic.com")
        ):
            return
        failure = request.failure or ""
        logger.warning(
            f"{self.config.key} login request failed: {url[:200]} ({failure})"
        )

    def _log_login_response(self, response) -> None:
        url = response.url or ""
        if "login/ajax" not in url:
            return
        try:
            payload = response.json()
        except Exception:
            payload = None
        if not isinstance(payload, dict):
            return
        logger.warning(
            f"{self.config.key} login response status={response.status} "
            f"authenticated={payload.get('authenticated')} "
            f"user_id={payload.get('userId')} "
            f"message={str(payload.get('message') or '')[:200]} "
            f"state={str(payload.get('status') or '')[:120]}"
        )

    def _handle_input(self, page, payload: dict[str, Any]) -> None:
        kind = str(payload.get("type") or "")
        x = float(payload.get("x") or 0)
        y = float(payload.get("y") or 0)
        button = str(payload.get("button") or "left")
        if button not in ("left", "right", "middle"):
            button = "left"
        if kind == "mouse_move":
            page.mouse.move(x, y)
        elif kind == "mouse_down":
            page.mouse.move(x, y)
            page.mouse.down(button=button)
        elif kind == "mouse_up":
            page.mouse.move(x, y)
            page.mouse.up(button=button)
        elif kind == "wheel":
            page.mouse.wheel(0, float(payload.get("delta_y") or 0))
        elif kind == "text":
            text = str(payload.get("text") or "")[:200]
            if text:
                page.keyboard.insert_text(text)
        elif kind == "key":
            key = str(payload.get("key") or "")[:32]
            if key:
                page.keyboard.press(key)
        elif kind == "navigate":
            target = str(payload.get("url") or "").strip()[:2048]
            if target and not target.startswith(("http://", "https://")):
                target = f"https://{target}"
            if not target.startswith(("http://", "https://")):
                return
            try:
                page.goto(target, wait_until="domcontentloaded", timeout=60000)
            except Exception as exc:
                logger.warning(f"{self.config.key} login navigate failed: {exc}")

    def _collect(self, context, page) -> dict[str, Any]:
        current = page.url or ""
        if self.config.home_host not in current:
            page.goto(self.config.home_url, wait_until="domcontentloaded", timeout=60000)
        cookie_string = collect_cookie_string(context, self.config.cookie_domains)
        user_info = self.config.user_loader(page, cookie_string, self.proxy)
        if not isinstance(user_info, dict) or not user_info.get("external_user_id"):
            raise RuntimeError("未检测到有效登录态，请确认已完成登录")
        required = self.config.required_cookie
        if required and f"{required}=" not in cookie_string:
            raise RuntimeError(f"未检测到 {required}，请确认已完成登录")
        return {"user_info": user_info, "cookie_string": cookie_string}

    def _run(self) -> None:
        try:
            ensure_display()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=False,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                        "--window-size=1280,900",
                    ],
                    ignore_default_args=["--enable-automation"],
                    proxy={"server": self.proxy} if self.proxy else None,
                )
                try:
                    context = browser.new_context(
                        viewport={"width": VIEWPORT_WIDTH, "height": VIEWPORT_HEIGHT},
                        locale="en-US",
                        device_scale_factor=1,
                    )
                    context.route("**/*", self._route)
                    page = context.new_page()
                    page.on("requestfailed", self._log_failed_request)
                    page.on("response", self._log_login_response)
                    page.goto(self.config.login_url, wait_until="domcontentloaded", timeout=90000)
                    cdp = context.new_cdp_session(page)
                    cdp.on("Page.screencastFrame", self._on_frame)
                    cdp.send(
                        "Page.startScreencast",
                        {
                            "format": "jpeg",
                            "quality": 45,
                            "maxWidth": VIEWPORT_WIDTH,
                            "maxHeight": VIEWPORT_HEIGHT,
                            "everyNthFrame": 2,
                        },
                    )
                    self._dismiss_cookie_banner(page)
                    self.ready = True
                    self.last_active = time.time()
                    while True:
                        with self._cond:
                            if self.closed:
                                break
                        finished = False
                        while True:
                            try:
                                kind, payload = self._commands.get_nowait()
                            except queue.Empty:
                                break
                            if kind == "input":
                                self._handle_input(page, payload)
                            elif kind == "finish":
                                try:
                                    payload.put(("ok", self._collect(context, page)))
                                except Exception as exc:
                                    payload.put(("error", str(exc)))
                                else:
                                    finished = True
                                    break
                        if finished:
                            self.close()
                            break
                        page.wait_for_timeout(120)
                        for session_id in self._pending_acks:
                            try:
                                cdp.send("Page.screencastFrameAck", {"sessionId": session_id})
                            except Exception:
                                pass
                        self._pending_acks.clear()
                        if time.time() - self.last_active > SESSION_TTL_SECONDS:
                            self._fail("登录窗口已超时，请重新打开")
                            break
                finally:
                    try:
                        browser.close()
                    except Exception:
                        pass
        except Exception as exc:
            logger.warning(f"{self.config.key} browser login failed: {exc}")
            self._fail(f"浏览器启动失败: {exc}")
        finally:
            with self._cond:
                self.closed = True
                self._cond.notify_all()


class BrowserLoginManager:
    def __init__(self, config: BrowserLoginConfig):
        self.config = config
        self._lock = threading.Lock()
        self._sessions: dict[str, BrowserLoginSession] = {}

    def start(self, user_id: int, proxy: str) -> BrowserLoginSession:
        with self._lock:
            stale = [
                session for session in self._sessions.values() if session.user_id == user_id
            ]
        for session in stale:
            session.close()
        session = BrowserLoginSession(user_id=user_id, proxy=proxy, config=self.config)
        with self._lock:
            self._sessions[session.id] = session
        session.start()
        return session

    def get(self, session_id: str, user_id: int) -> Optional[BrowserLoginSession]:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None or session.user_id != user_id:
            return None
        return session

    def remove(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def cleanup(self) -> None:
        now = time.time()
        with self._lock:
            expired = [
                session_id
                for session_id, session in self._sessions.items()
                if session.closed and now - session.last_active > 30
            ]
        for session_id in expired:
            self.remove(session_id)
