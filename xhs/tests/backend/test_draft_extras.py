from __future__ import annotations

from types import SimpleNamespace

from backend.app.services.wechat import drafts
from backend.app.services.wechat.drafts import (
    _fallback_keywords,
    _title_date_token,
    _valid_article_url,
    attach_generated_extras_to_articles,
    find_previous_published_article,
    generate_ai_keywords,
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


def test_attach_generated_extras_adds_keywords_and_previous(monkeypatch):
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
    assert "关键词：" in html
    assert "男生壁纸 · 型男壁纸 · 高清壁纸 · 锁屏壁纸 · 氛围感壁纸 · 体育生壁纸" in html
    assert "上一篇：" in html
    assert "https://mp.weixin.qq.com/s/prev?a=1&amp;b=2" in html
    assert "上一篇 &lt;标题&gt;" in html
    assert html.index("body") < html.index("关键词：") < html.index("上一篇：")
    types = [block.get("type") for block in out[0]["blocks"]]
    assert types == ["text", "raw_html", "raw_html"]
    assert "关键词：" in out[0]["blocks"][1]["html"]
    assert "上一篇：" in out[0]["blocks"][2]["html"]


def test_attach_generated_extras_without_previous_omits_link(monkeypatch):
    monkeypatch.setattr(drafts, "_strategy_for", lambda db, account: {})
    monkeypatch.setattr(drafts, "generate_ai_keywords", lambda db, user, article, day, **kwargs: ["男生壁纸"] * 1)
    monkeypatch.setattr(drafts, "find_previous_published_article", lambda db, account: None)
    articles = [{"content_html": "", "blocks": []}]
    out = attach_generated_extras_to_articles(None, SimpleNamespace(id=1, user_id=2), SimpleNamespace(id=2), articles, "2026-12-24")
    html = out[0]["content_html"]
    assert "关键词：" in html
    assert "上一篇：" not in html
    assert len(out[0]["blocks"]) == 1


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
