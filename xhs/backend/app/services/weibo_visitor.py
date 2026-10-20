from __future__ import annotations

import json
import re
import threading
import time

import requests

GENVISITOR_URL = "https://passport.weibo.com/visitor/genvisitor2"
HOME_URL = "https://weibo.com/"
VISITOR_TTL_SECONDS = 30 * 60
REQUEST_TIMEOUT = 30
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class VisitorSessionExpired(RuntimeError):
    """Raised when the guest handshake fails or the guest session is no longer usable."""


def _build_fp() -> str:
    payload = {
        "os": "1",
        "browser": "Chrome 120,120",
        "fonts": "10px:0|11px:1|12px:1|13px:1|14px:1|15px:1|16px:1|17px:1|18px:1|19px:1|20px:1",
        "screenInfo": "1920*1080*24",
        "timezone": "-480",
        "pluginInfo": "pdf|iefix|qt|npdivx|shockwaveFlash|WindowsMedia",
        "metadata": {"cna": "NONE", "new_cna": 0},
    }
    return json.dumps(payload, separators=(",", ":"))


def parse_genvisitor_payload(text: str) -> dict:
    match = re.search(r"\((\{.*\})\)", text, re.S)
    raw = match.group(1) if match else text
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise VisitorSessionExpired(f"genvisitor2 returned non-JSON payload: {raw[:120]}") from exc
    if payload.get("retcode") != 20000000:
        raise VisitorSessionExpired(
            f"genvisitor2 retcode={payload.get('retcode')}: {payload.get('msg') or payload.get('reason') or 'handshake rejected'}"
        )
    data = payload.get("data") or {}
    if not data.get("sub") or not data.get("subp"):
        raise VisitorSessionExpired("genvisitor2 response missing sub/subp fields")
    return data


def _new_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    try:
        response = session.post(
            GENVISITOR_URL,
            data={"cb": "gen_callback", "fp": _build_fp()},
            headers={"Referer": HOME_URL, "Origin": HOME_URL},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = parse_genvisitor_payload(response.text)
    except VisitorSessionExpired:
        raise
    except requests.RequestException as exc:
        raise VisitorSessionExpired(f"genvisitor2 request failed: {exc}") from exc

    session.cookies.set("SUB", data["sub"], domain=".weibo.com", path="/")
    session.cookies.set("SUBP", data["subp"], domain=".weibo.com", path="/")

    try:
        home = session.get(HOME_URL, timeout=REQUEST_TIMEOUT)
        home.raise_for_status()
    except requests.RequestException as exc:
        raise VisitorSessionExpired(f"failed to seed XSRF/WBPSESS cookies: {exc}") from exc

    if session.cookies.get("XSRF-TOKEN") is None:
        raise VisitorSessionExpired("visitor home did not set XSRF-TOKEN cookie")
    return session


class VisitorManager:
    """Process-level guest session cache with TTL-based re-handshake."""

    def __init__(self, ttl_seconds: int = VISITOR_TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._session: requests.Session | None = None
        self._expires_at = 0.0

    def get_session(self) -> requests.Session:
        with self._lock:
            if self._session is not None and time.monotonic() < self._expires_at:
                return self._session
            self._session = _new_session()
            self._expires_at = time.monotonic() + self._ttl
            return self._session

    def invalidate(self) -> None:
        with self._lock:
            self._session = None
            self._expires_at = 0.0


visitor_manager = VisitorManager()
