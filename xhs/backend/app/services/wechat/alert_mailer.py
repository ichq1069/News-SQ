from __future__ import annotations

import os
import smtplib
import threading
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any

from loguru import logger

# 后台任务（定时草稿等）失败/自动停用时的报警收件人；可用 ALERT_EMAIL 覆盖
DEFAULT_ALERT_EMAIL = "23144229716@qq.com"


def alert_recipient() -> str:
    return (os.getenv("ALERT_EMAIL") or DEFAULT_ALERT_EMAIL).strip()


def _smtp_settings() -> dict[str, Any]:
    """优先环境变量 SMTP_*，未配置时复用 STB 后台的 configs.smtp 配置。"""
    host = (os.getenv("SMTP_HOST") or "").strip()
    if host:
        secure_raw = (os.getenv("SMTP_SECURE") or "ssl").strip().lower()
        return {
            "host": host,
            "port": int(os.getenv("SMTP_PORT") or 465),
            "ssl": secure_raw in ("ssl", "true", "1"),
            "user": (os.getenv("SMTP_USER") or "").strip(),
            "password": os.getenv("SMTP_PASSWORD") or "",
            "from": (os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "").strip(),
            "from_name": (os.getenv("SMTP_FROM_NAME") or "SQ 报警").strip(),
        }
    smtp: dict[str, Any] = {}
    try:
        from backend.app.qtb.stb.db import get_collection

        conf = get_collection("configs").find_one() or {}
        raw = conf.get("smtp") or {}
        if isinstance(raw, dict) and raw.get("enabled") is not False:
            smtp = raw
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"alert smtp config load failed: {exc}")
    secure_raw = str(smtp.get("secure") or "ssl").strip().lower()
    return {
        "host": str(smtp.get("host") or "").strip(),
        "port": int(smtp.get("port") or 465),
        "ssl": secure_raw in ("ssl", "true", "1"),
        "user": str(smtp.get("username") or smtp.get("user") or "").strip(),
        "password": str(smtp.get("password") or smtp.get("pass") or ""),
        "from": str(smtp.get("from") or "").strip(),
        "from_name": str(smtp.get("fromName") or "SQ 报警").strip(),
    }


def send_alert(subject: str, body: str, to: str = "") -> bool:
    recipient = (to or alert_recipient()).strip()
    if not recipient:
        return False
    settings = _smtp_settings()
    host = settings.get("host") or ""
    from_addr = settings.get("from") or ""
    if not host or not from_addr:
        logger.warning("alert mail skipped: SMTP not configured")
        return False
    msg = MIMEText(body or "", "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.get("from_name") or "SQ 报警", from_addr))
    msg["To"] = recipient
    server = None
    try:
        if settings.get("ssl"):
            server = smtplib.SMTP_SSL(host, int(settings.get("port") or 465), timeout=12)
        else:
            server = smtplib.SMTP(host, int(settings.get("port") or 465), timeout=12)
            try:
                server.starttls()
            except Exception:  # noqa: BLE001
                pass
        if settings.get("user"):
            server.login(settings["user"], settings.get("password") or "")
        server.sendmail(from_addr, [recipient], msg.as_string())
        logger.info(f"alert mail sent to {recipient}: {subject}")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"alert mail failed: {exc}")
        return False
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:  # noqa: BLE001
                pass


def send_alert_async(subject: str, body: str, to: str = "") -> None:
    threading.Thread(
        target=send_alert, args=(subject, body, to), name="alert-mail", daemon=True
    ).start()
