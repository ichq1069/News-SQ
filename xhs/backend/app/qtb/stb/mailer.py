"""最小化 SMTP 发送，对齐 server/src/utils/mailer.js 的 sendVerificationCode。

仅实现验证码邮件发送（注册/重置/改邮箱）。模板渲染简化为内联 HTML，
线上若需完整模板，可在后续替换 renderTemplate。
"""

from __future__ import annotations

import smtplib
from email.mime.text import MIMEText
from email.utils import formataddr

from backend.app.qtb.stb.db import get_collection


class MailError(RuntimeError):
    pass


def _smtp_config() -> dict:
    conf = get_collection("configs").find_one() or {}
    return conf.get("smtp") or {}


def send_verification_code(email: str, code: str, code_type: str = "reset") -> bool:
    smtp = _smtp_config()
    host = smtp.get("host")
    port = int(smtp.get("port") or 465)
    secure = smtp.get("secure") == "ssl"
    user = smtp.get("user")
    password = smtp.get("pass") or smtp.get("password")
    from_addr = smtp.get("from")
    from_name = smtp.get("fromName") or "STB"
    if not host or not from_addr:
        raise MailError("发送邮件失败")

    labels = {"register": "注册验证码", "reset": "重置密码验证码", "changeEmail": "修改邮箱验证码"}
    subject = labels.get(code_type, "验证码")
    html = f"<p>你的验证码是：<strong>{code}</strong>，5 分钟内有效。</p>"
    msg = MIMEText(html, "html", "utf-8")
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_addr))
    msg["To"] = email

    try:
        if secure:
            server = smtplib.SMTP_SSL(host, port, timeout=10)
        else:
            server = smtplib.SMTP(host, port, timeout=10)
            server.starttls()
        try:
            if user:
                server.login(user, password)
            server.sendmail(from_addr, [email], msg.as_string())
        finally:
            server.quit()
        return True
    except Exception as exc:
        raise MailError("发送邮件失败") from exc
