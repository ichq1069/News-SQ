from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models import WechatAccount, WechatAlbumBinding
from backend.app.services.wechat import album_links as links
from backend.app.services.wechat.errors import WechatError


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("ALBUM_LINK_SECRET", "test-secret-0123456789abcdef")
    engine = create_engine(f"sqlite:///{tmp_path / 'album.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture()
def binding(db):
    account = WechatAccount(user_id=1, name="svc", app_id="wx-test", app_secret_enc="x", account_type="service")
    db.add(account)
    db.commit()
    db.refresh(account)
    row = WechatAlbumBinding(
        account_id=account.id,
        album_id="670f0b6f0f0f0f0f0f0f0f0f",
        album_name="测试相册",
        keyword="相册",
        link_mode="per_user_daily",
        date_mode="before_today_keep",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_validate_modes_rejects_permanent_with_daily_cutoff():
    links.validate_modes("per_user_permanent", "before_issue_keep")
    with pytest.raises(ValueError):
        links.validate_modes("per_user_permanent", "same_day_only")


def test_issue_reuses_subject_and_rotates_code(db, binding):
    first, token1, code1 = links.issue_link(db, binding, openid="openid-1")
    second, token2, code2 = links.issue_link(db, binding, openid="openid-1")
    assert first.id == second.id
    assert token1 == token2
    assert code1 != code2
    assert links.find_short_link(db, token1).id == first.id
    assert first.cutoff_at is not None
    assert first.short_expires_at is not None


def test_daily_public_has_no_code(db, binding):
    binding.link_mode = "daily_public"
    db.commit()
    link, token, code = links.issue_link(db, binding)
    assert code == ""
    assert link.openid_hash == ""
    payload = links.entry_payload(binding, link, "viewer")
    assert payload["dateMode"] == "before_today_keep"
    assert payload["cutoff"]
    assert links.sign_entry_token(payload).count(".") == 2


def test_code_locks_after_max_attempts(db, binding):
    binding.code_max_attempts = 2
    db.commit()
    link, _token, code = links.issue_link(db, binding, openid="openid-1")
    wrong = "000000" if code != "000000" else "111111"
    ok, _message, remaining = links.verify_code(db, link, binding, wrong)
    assert not ok and remaining == 1
    ok, _message, remaining = links.verify_code(db, link, binding, wrong)
    assert not ok and remaining == 0
    db.refresh(link)
    assert link.status == "locked"
    ok, _message, _remaining = links.verify_code(db, link, binding, code)
    assert not ok


def test_same_day_mode_sets_window(db, binding):
    binding.date_mode = "same_day_only"
    db.commit()
    link, _token, _code = links.issue_link(db, binding, openid="openid-1")
    payload = links.entry_payload(binding, link, link.openid_hash)
    assert payload["cutoff"] and payload["dayStart"] and payload["dayEnd"]
    assert datetime.fromisoformat(payload["dayStart"]) < datetime.fromisoformat(payload["dayEnd"])


def test_permanent_recomputes_cutoff_on_open(db, binding):
    binding.link_mode = "per_user_permanent"
    binding.date_mode = "before_today_keep"
    db.commit()
    link, token1, _code = links.issue_link(db, binding, openid="openid-1")
    again, token2, _code = links.issue_link(db, binding, openid="openid-1")
    assert link.id == again.id and token1 == token2
    payload = links.entry_payload(binding, again, again.openid_hash)
    assert payload["cutoff"]
    assert payload["dayStart"] is None and payload["dayEnd"] is None


def test_previous_code_stays_valid_after_reissue(db, binding):
    link, _token, first = links.issue_link(db, binding, openid="openid-1")
    link, _token, second = links.issue_link(db, binding, openid="openid-1")
    assert first != second
    ok, _message, _remaining = links.verify_code(db, link, binding, first)
    assert ok
    db.refresh(link)
    assert link.code_hash == "" and link.code_prev_hash == ""
    ok, message, _remaining = links.verify_code(db, link, binding, second)
    assert not ok
    assert "过期" not in message


def test_reissue_after_entry_resets_consumed_state(db, binding):
    link, token, _code = links.issue_link(db, binding, openid="openid-1")
    links.create_entry(db, binding, link, link.openid_hash)
    db.refresh(link)
    assert link.status == "consumed"
    link, _token, fresh = links.issue_link(db, binding, openid="openid-1")
    ok, _message, _remaining = links.verify_code(db, link, binding, fresh)
    assert ok
    assert token


def test_access_token_roundtrip(db, binding):
    link, _token, _code = links.issue_link(db, binding, openid="openid-1")
    value = links.access_token(link, 3600)
    assert links.verify_access_token(link, value)
    assert not links.verify_access_token(link, "1:1.bad")
    assert not links.verify_access_token(link, "")


def test_binding_stats_by_album_groups_links_and_failures(db, binding):
    from backend.app.models import WechatAlbumLink, WechatAlbumLinkEvent

    links_rows = [
        WechatAlbumLink(
            binding_id=binding.id,
            account_id=binding.account_id,
            album_id=binding.album_id,
            period_key=f"p{index}",
            subject_hash=f"s{index}",
            openid_hash=f"o{index}" if index < 2 else "",
            open_count=index + 1,
        )
        for index in range(3)
    ]
    db.add_all(links_rows)
    db.commit()
    for row in links_rows:
        db.refresh(row)
    db.add(
        WechatAlbumLinkEvent(
            link_id=links_rows[0].id,
            event_type="code_fail",
        )
    )
    db.commit()

    stats = links.binding_stats_by_album(db, [binding.id], None, None)

    item = stats[binding.id]
    assert item["issued"] == 3
    assert item["opened"] == 3
    assert item["unique_viewers"] == 2
    assert item["total_opens"] == 6
    assert item["failed"] == 1
    assert links.binding_stats_by_album(db, [], None, None) == {}


def test_issue_link_qr_only_requires_qrcode(db, binding):
    binding.access_mode = "qr_only"
    db.commit()
    with pytest.raises(WechatError):
        links.issue_link(db, binding, openid="openid-qr")
    link, token, _ = links.issue_link(
        db, binding, openid="openid-qr", qrcode_id=7, channel="chan-a"
    )
    assert link.qrcode_id == 7
    assert link.channel == "chan-a"
    assert links.find_short_link(db, token).qrcode_id == 7
