from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from backend.app.services.wechat import drafts
from backend.app.services.wechat.drafts import (
    DEFAULT_FOOTER_CTA_TEXT,
    _fallback_keywords,
    _normalize_exposure_level,
    _strategy_has_cta,
    _title_date_token,
    _valid_article_url,
    attach_generated_extras_to_articles,
    attach_keywords_to_articles,
    build_graded_article_layout,
    find_previous_published_article,
    generate_ai_keywords,
    render_copyright_image,
)


def test_fallback_keywords_fills_six():
    out = _fallback_keywords("男生壁纸", ["型男", "体育生"])
    assert len(out) == 6
    assert out[0] == "男生壁纸"
    assert "型男" in out and "体育生" in out
    assert len(set(out)) == 6


def test_generate_ai_keywords_uses_ai_result(monkeypatch):
    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))
    captured = {}

    def fake_chat(config, api_key, prompt, image_urls, **kwargs):
        captured["prompt"] = prompt
        return '{"keywords":["氛围感壁纸","型男写真","手机壁纸","高清壁纸","男生壁纸"]}'

    monkeypatch.setattr(drafts, "_ai_chat_with_images", fake_chat)
    article = {"title": "男生壁纸｜1224 夏日", "digest": "夏日合集", "image_urls": ["https://img.example/a.jpg"]}
    out = generate_ai_keywords(None, None, article, "2026-12-24", keyword="男生壁纸", tags=["型男"])
    assert out == ["氛围感壁纸", "型男写真", "手机壁纸", "高清壁纸", "男生壁纸"]
    assert "关键词" in captured["prompt"]
    assert "2026-12-24" in captured["prompt"]


def test_generate_ai_keywords_falls_back_when_ai_fails(monkeypatch):
    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))

    def boom(*args, **kwargs):
        raise RuntimeError("network")

    monkeypatch.setattr(drafts, "_ai_chat_with_images", boom)
    out = generate_ai_keywords(None, None, {"title": "t"}, "2026-12-24", keyword="男生壁纸", tags=[])
    assert len(out) == 6
    assert "男生壁纸" in out


def test_attach_generated_extras_adds_cta_previous_and_keywords(monkeypatch):
    monkeypatch.setattr(drafts, "_strategy_for", lambda db, account: {"title_keyword": "男生壁纸", "tags": ["型男", "体育生"]})
    monkeypatch.setattr(
        drafts,
        "generate_ai_keywords",
        lambda db, user, article, day, **kwargs: ["男生壁纸", "型男壁纸", "高清壁纸", "锁屏壁纸", "氛围感壁纸", "体育生壁纸"],
    )
    monkeypatch.setattr(
        drafts,
        "find_previous_published_article",
        lambda db, account: {"url": "https://mp.weixin.qq.com/s/prev?a=1&b=2", "title": "上一篇 <标题>", "source": "test"},
    )
    articles = [{"content_html": "<p>body</p>", "blocks": [{"id": "b1", "type": "text", "text": "body"}]}]
    out = attach_generated_extras_to_articles(None, SimpleNamespace(id=1, user_id=2), SimpleNamespace(id=2), articles, "2026-12-24")
    html = out[0]["content_html"]
    assert DEFAULT_FOOTER_CTA_TEXT in html
    assert "上一篇：" in html
    assert "https://mp.weixin.qq.com/s/prev?a=1&amp;b=2" in html
    assert "上一篇 &lt;标题&gt;" in html
    assert "关键词：" not in html
    assert html.index("body") < html.index(DEFAULT_FOOTER_CTA_TEXT) < html.index("上一篇：")
    types = [block.get("type") for block in out[0]["blocks"]]
    assert types == ["text", "raw_html", "raw_html"]
    assert out[0]["_generated_keywords"][0] == "男生壁纸"

    attach_keywords_to_articles(out)
    html = out[0]["content_html"]
    assert "关键词：" in html
    assert "男生壁纸 · 型男壁纸 · 高清壁纸 · 锁屏壁纸 · 氛围感壁纸 · 体育生壁纸" in html
    assert "background:#f7f8fa" not in html
    assert html.index("上一篇：") < html.index("关键词：")
    assert [block.get("type") for block in out[0]["blocks"]] == ["text", "raw_html", "raw_html", "raw_html"]
    assert "_generated_keywords" not in out[0]


def test_attach_generated_extras_without_previous_omits_link(monkeypatch):
    monkeypatch.setattr(drafts, "_strategy_for", lambda db, account: {})
    monkeypatch.setattr(drafts, "generate_ai_keywords", lambda db, user, article, day, **kwargs: ["男生壁纸"])
    monkeypatch.setattr(drafts, "find_previous_published_article", lambda db, account: None)
    articles = [{"content_html": "", "blocks": []}]
    out = attach_generated_extras_to_articles(None, SimpleNamespace(id=1, user_id=2), SimpleNamespace(id=2), articles, "2026-12-24")
    html = out[0]["content_html"]
    assert DEFAULT_FOOTER_CTA_TEXT in html
    assert "上一篇：" not in html
    assert "关键词：" not in html
    assert len(out[0]["blocks"]) == 1
    attach_keywords_to_articles(out)
    assert "关键词：" in out[0]["content_html"]
    assert "上一篇：" not in out[0]["content_html"]
    assert len(out[0]["blocks"]) == 2


def test_previous_lookup_priority(monkeypatch):
    monkeypatch.setattr(drafts, "_wechat_published_latest", lambda db, account: {"url": "https://mp.weixin.qq.com/s/api", "title": "API"})
    monkeypatch.setattr(drafts, "_local_previous_article", lambda db, account: {"url": "https://mp.weixin.qq.com/s/local", "title": "LOCAL"})
    out = find_previous_published_article(None, SimpleNamespace(id=1))
    assert out["url"].endswith("/api")
    monkeypatch.setattr(drafts, "_wechat_published_latest", lambda db, account: None)
    out = find_previous_published_article(None, SimpleNamespace(id=1))
    assert out["url"].endswith("/local")


def test_article_url_and_date_token():
    assert _valid_article_url("https://mp.weixin.qq.com/s/abc") is True
    assert _valid_article_url("http://mp.weixin.qq.com/s?__biz=x") is True
    assert _valid_article_url("https://example.com/s/abc") is False
    assert _valid_article_url("javascript:alert(1)") is False
    assert _title_date_token("【特控荷尔蒙壁纸】1224 荷尔蒙拉满") == "1224"
    assert _title_date_token("没有日期") == ""


def test_normalize_exposure_level():
    assert _normalize_exposure_level(0) == 0
    assert _normalize_exposure_level("1") == 1
    assert _normalize_exposure_level(2) == 2
    assert _normalize_exposure_level(99) == 2
    assert _normalize_exposure_level("bad") == 1


def test_build_graded_layout_spreads_safe_and_hides_risky(monkeypatch):
    monkeypatch.setattr(drafts, "classify_images_exposure", lambda db, user, urls: [0, 1, 0])
    media_ids = ["m1", "m2", "m3"]
    urls = ["https://img.example/1.jpg", "https://img.example/2.jpg", "https://img.example/3.jpg"]
    result = build_graded_article_layout(None, None, "newspic", media_ids, urls, columns=3, description="desc")
    assert result is not None
    html, blocks = result
    assert "desc" in html
    spread1 = html.index("https://img.example/1.jpg")
    spread3 = html.index("https://img.example/3.jpg")
    risky = html.index("https://img.example/2.jpg")
    assert spread1 < risky and spread3 < risky
    assert "width:100%;max-width:100%" in html
    assert "height:1px" in html
    assert html.index("height:1px") < risky
    assert html.index("height:1px") > spread3
    assert [block.get("type") for block in blocks] == ["image", "image", "raw_html"]
    assert blocks[0]["images"][0]["mediaId"] == "m1"
    assert blocks[1]["images"][0]["mediaId"] == "m3"
    assert "img.example/2.jpg" in blocks[2]["html"]
    assert "img.example/1.jpg" not in blocks[2]["html"]


def test_build_graded_layout_all_safe_no_hidden(monkeypatch):
    monkeypatch.setattr(drafts, "classify_images_exposure", lambda db, user, urls: [0, 0])
    result = build_graded_article_layout(None, None, "big_multi", ["m1", "m2"], ["u1", "u2"])
    assert result is not None
    html, blocks = result
    assert "height:1px" not in html
    assert [block.get("type") for block in blocks] == ["image", "image"]


def test_build_graded_layout_all_risky_falls_back(monkeypatch):
    monkeypatch.setattr(drafts, "classify_images_exposure", lambda db, user, urls: [1, 2])
    result = build_graded_article_layout(None, None, "newspic", ["m1", "m2"], ["u1", "u2"])
    assert result is None


def test_build_graded_layout_skips_visible_layouts(monkeypatch):
    called = []
    monkeypatch.setattr(drafts, "classify_images_exposure", lambda db, user, urls: called.append(1) or [0])
    assert build_graded_article_layout(None, None, "grid", ["m1"], ["u1"]) is None
    assert called == []


def test_strategy_has_cta_detects_copyright_cta():
    strategy = {
        "copyright_enabled": True,
        "copyright_texts": [
            {"id": 1, "text": "本文使用素材均来源于公开社交平台。", "enabled": True, "mode": "image"},
            {"id": 2, "text": "觉得不错请点赞、在看、转发。", "enabled": True, "mode": "image"},
        ],
        "copyright_ids": [1, 2],
    }
    assert _strategy_has_cta(strategy) is True
    strategy["copyright_ids"] = [1]
    assert _strategy_has_cta(strategy) is False
    strategy["copyright_enabled"] = False
    strategy["copyright_ids"] = [1, 2]
    assert _strategy_has_cta(strategy) is False


def test_attach_extras_skips_duplicate_cta(monkeypatch):
    strategy = {
        "copyright_enabled": True,
        "copyright_texts": [{"id": 1, "text": "喜欢请点赞、在看、转发。", "enabled": True, "mode": "text"}],
        "copyright_ids": [1],
    }
    monkeypatch.setattr(drafts, "_strategy_for", lambda db, account: strategy)
    monkeypatch.setattr(drafts, "generate_ai_keywords", lambda db, user, article, day, **kwargs: ["男生壁纸"])
    monkeypatch.setattr(drafts, "find_previous_published_article", lambda db, account: None)
    out = attach_generated_extras_to_articles(None, SimpleNamespace(id=1, user_id=2), SimpleNamespace(id=2), [{"content_html": "<p>body</p>", "blocks": []}], "2026-12-24")
    html = out[0]["content_html"]
    assert DEFAULT_FOOTER_CTA_TEXT not in html
    assert "关键词：" not in html
    assert out[0]["blocks"] == []


def test_copyright_image_is_compact():
    raw = render_copyright_image("本文使用素材均来源于公开社交平台，请谨慎识别。")
    img = Image.open(BytesIO(raw))
    assert img.width == 640
    assert img.height <= 60
