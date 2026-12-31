from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from backend.app.models import WechatAccount, WechatDraftSchedule
from backend.app.services.wechat import alert_mailer, drafts
from backend.app.services.wechat.errors import WechatError


def _account(**overrides):
    data = dict(
        id=5,
        user_id=3,
        name="特控荷尔蒙",
        app_id="wx39cc67487d34b37e",
        app_secret_enc="enc",
        account_type="subscription",
        enabled=True,
    )
    data.update(overrides)
    return WechatAccount(**data)


def test_schedule_account_issue_detects_missing_or_invalid_account(monkeypatch):
    assert drafts._schedule_account_issue(MagicMock(), None) == "未设置对应公众号"
    assert "不是公众号" in drafts._schedule_account_issue(MagicMock(), _account(account_type="mini"))
    assert "已停用" in drafts._schedule_account_issue(MagicMock(), _account(enabled=False))
    assert "未配置 AppID/AppSecret" in drafts._schedule_account_issue(MagicMock(), _account(app_secret_enc=""))


def test_schedule_account_issue_reports_token_failure(monkeypatch):
    from backend.app.services.wechat import token as token_service

    def fail(db, account, **kwargs):
        raise WechatError(-1, "invalid ip 161.97.156.14, not in whitelist")

    monkeypatch.setattr(token_service, "get_access_token", fail)
    issue = drafts._schedule_account_issue(MagicMock(), _account())
    assert "凭证不可用" in issue
    assert "invalid ip" in issue


def test_schedule_account_issue_ok(monkeypatch):
    from backend.app.services.wechat import token as token_service

    monkeypatch.setattr(token_service, "get_access_token", lambda db, account, **kwargs: "token")
    assert drafts._schedule_account_issue(MagicMock(), _account()) == ""


def test_run_schedule_skips_and_disables_when_account_unavailable(monkeypatch):
    account = _account()
    user = SimpleNamespace(id=3, role="admin")
    row = WechatDraftSchedule(
        id=2, account_id=5, user_id=3, enabled=True, generate_time="09:00", title_template="T {date}"
    )
    db = MagicMock()
    db.get.side_effect = lambda model, key: account if model is WechatAccount else user
    monkeypatch.setattr(drafts, "_schedule_account_issue", lambda db_, acc: "对应公众号凭证不可用：invalid ip")
    alerts = []
    monkeypatch.setattr(drafts, "_notify_schedule_alert", lambda db_, r, a, m: alerts.append((r.id, m)))

    result = drafts.run_schedule(db, row, task_name="scheduled_draft")

    assert result["status"] == "skipped"
    assert "跳过定时生成" in result["message"]
    assert row.enabled is False
    assert row.last_status == "skipped"
    assert alerts and alerts[0][0] == 2
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_run_schedule_transient_issue_keeps_enabled(monkeypatch):
    account = _account()
    user = SimpleNamespace(id=3, role="admin")
    row = WechatDraftSchedule(
        id=2, account_id=5, user_id=3, enabled=True, generate_time="09:00", title_template="T {date}"
    )
    db = MagicMock()
    db.get.side_effect = lambda model, key: account if model is WechatAccount else user
    monkeypatch.setattr(drafts, "_schedule_account_issue", lambda db_, acc: "对应公众号凭证不可用：获取 access_token 失败: timeout")
    monkeypatch.setattr(drafts, "_notify_schedule_alert", lambda *a, **k: None)

    result = drafts.run_schedule(db, row, task_name="scheduled_draft")

    assert result["status"] == "skipped"
    assert row.enabled is True


def test_run_schedule_failure_alerts_for_scheduled_task(monkeypatch):
    account = _account()
    user = SimpleNamespace(id=3, role="admin")
    row = WechatDraftSchedule(
        id=1, account_id=5, user_id=3, enabled=True, generate_time="09:00", title_template="T {date}"
    )
    db = MagicMock()
    db.get.side_effect = lambda model, key: account if model is WechatAccount else user
    monkeypatch.setattr(drafts, "_schedule_account_issue", lambda db_, acc: "")
    monkeypatch.setattr(drafts, "_schedule_items", lambda *a, **k: (_ for _ in ()).throw(WechatError(-1, "当日无可用图片")))
    alerts = []
    monkeypatch.setattr(drafts, "_notify_schedule_alert", lambda db_, r, a, m: alerts.append(m))

    result = drafts.run_schedule(db, row, task_name="scheduled_draft")

    assert result["status"] == "failed"
    assert "当日无可用图片" in result["message"]
    assert row.enabled is True
    assert alerts == ["当日无可用图片"]


def test_notify_schedule_alert_builds_mail(monkeypatch):
    sent = []
    monkeypatch.setattr(alert_mailer, "send_alert_async", lambda subject, body, to="": sent.append((subject, body)))
    row = WechatDraftSchedule(
        id=2, account_id=5, user_id=3, enabled=False, generate_time="09:00"
    )
    db = MagicMock()
    drafts._notify_schedule_alert(db, row, _account(), "对应公众号已停用")
    assert sent and "特控荷尔蒙" in sent[0][0] and "已自动停用" in sent[0][0]
    assert "对应公众号已停用" in sent[0][1]

    row.enabled = True
    drafts._notify_schedule_alert(db, row, _account(), "当日无可用图片")
    assert len(sent) == 2
    assert "执行失败" in sent[1][0]


def test_alert_mailer_send_alert_uses_smtp(monkeypatch):
    captured = {}

    class _FakeSMTP:
        def __init__(self, host, port, timeout=0):
            captured["host"] = host
            captured["port"] = port

        def starttls(self):
            pass

        def login(self, user, password):
            captured["login"] = (user, password)

        def sendmail(self, from_addr, to_addrs, msg):
            captured["mail"] = (from_addr, to_addrs, msg)

        def quit(self):
            pass

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_SECURE", "ssl")
    monkeypatch.setenv("SMTP_USER", "kf@itk.ac.cn")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("SMTP_FROM", "kf@itk.ac.cn")
    monkeypatch.setattr(alert_mailer.smtplib, "SMTP_SSL", _FakeSMTP)
    assert alert_mailer.send_alert("标题", "正文") is True
    assert captured["host"] == "smtp.example.com"
    assert captured["login"] == ("kf@itk.ac.cn", "secret")
    assert captured["mail"][1] == [alert_mailer.DEFAULT_ALERT_EMAIL]
    assert alert_mailer.DEFAULT_ALERT_EMAIL == "23144229716@qq.com"
