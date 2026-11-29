from __future__ import annotations

from io import BytesIO

from PIL import Image

from backend.app.services.wechat.drafts import (
    DEFAULT_COPYRIGHT_TEXTS,
    _collect_title_templates,
    _ensure_strategy_defaults,
    attach_copyright_to_articles,
)
from backend.app.services.wechat.mockup_shell import MOCKUP_MODES, render_mockup_shell


def _tiny_jpeg() -> bytes:
    image = Image.new("RGB", (64, 96), (30, 120, 200))
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def test_default_copyright_texts():
    assert len(DEFAULT_COPYRIGHT_TEXTS) == 2
    assert "公开社交平台" in DEFAULT_COPYRIGHT_TEXTS[0]["text"]
    assert "型男" in DEFAULT_COPYRIGHT_TEXTS[1]["text"]
    assert "博主本人" in DEFAULT_COPYRIGHT_TEXTS[1]["text"]


def test_strategy_defaults_preserve_custom():
    custom = {
        "copyright_enabled": True,
        "copyright_texts": [{"id": 9, "text": "自定义版权", "enabled": True}],
        "copyright_ids": [9],
        "mockup_mode": "chat",
        "mockup_enabled": False,
        "delete_local_after_draft": False,
    }
    out = _ensure_strategy_defaults(custom)
    assert out["copyright_texts"][0]["id"] == 9
    assert out["mockup_mode"] == "chat"
    assert out["mockup_enabled"] is False
    assert out["delete_local_after_draft"] is False


def test_strategy_defaults_seed_copyright():
    out = _ensure_strategy_defaults({})
    assert len(out["copyright_texts"]) == 2
    assert out["mockup_mode"] == "lock"
    assert out["mockup_enabled"] is True
    assert out["delete_local_after_draft"] is True


def test_attach_copyright_centered():
    strategy = _ensure_strategy_defaults({})
    articles = [{"content_html": "<p>body</p>", "blocks": []}]
    out = attach_copyright_to_articles(articles, strategy)
    html = out[0]["content_html"]
    assert "body" in html
    assert "text-align:center" in html
    assert "公开社交平台" in html
    assert "博主本人" in html
    assert html.index("body") < html.index("公开社交平台")
    assert any(b.get("type") == "text" for b in out[0]["blocks"])


def test_attach_copyright_disabled():
    strategy = _ensure_strategy_defaults({"copyright_enabled": False})
    articles = [{"content_html": "<p>body</p>"}]
    out = attach_copyright_to_articles(articles, strategy)
    assert "公开社交平台" not in out[0]["content_html"]


def test_attach_copyright_ids_filter():
    strategy = _ensure_strategy_defaults({"copyright_ids": [2]})
    articles = [{"content_html": ""}]
    out = attach_copyright_to_articles(articles, strategy)
    html = out[0]["content_html"]
    assert "公开社交平台" not in html
    assert "博主本人" in html


def test_mockup_renders_all_modes():
    raw = _tiny_jpeg()
    for mode in MOCKUP_MODES:
        out = render_mockup_shell(raw, mode)
        assert out != b""
        assert out[:2] == b"\xff\xd8"
        assert len(out) > len(raw)


def test_mockup_fallback_on_garbage():
    garbage = b"not-an-image-at-all"
    out = render_mockup_shell(garbage, "lock")
    assert out == garbage


def test_mockup_unknown_mode_uses_lock():
    raw = _tiny_jpeg()
    out = render_mockup_shell(raw, "nope")
    lock = render_mockup_shell(raw, "lock")
    assert out == lock


def test_collect_title_templates_empty_db():
    # 不依赖真实 DB：无模板时返回空串
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.app.core.database import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        assert _collect_title_templates(session, 99999) == ""
    finally:
        session.close()
