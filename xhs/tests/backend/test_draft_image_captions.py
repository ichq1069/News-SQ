from __future__ import annotations

from types import SimpleNamespace

from backend.app.services.wechat import drafts
from backend.app.services.wechat.drafts import (
    _blocks_to_html,
    _ensure_strategy_defaults,
    _spread_image_html,
    attach_image_captions_to_articles,
    generate_ai_keywords,
)


def test_strategy_defaults_image_caption_flag():
    assert _ensure_strategy_defaults({})["image_caption_enabled"] is False
    assert _ensure_strategy_defaults({"image_caption_enabled": True})["image_caption_enabled"] is True
    assert _ensure_strategy_defaults({"image_caption_enabled": "yes"})["image_caption_enabled"] is False


def test_attach_image_captions_inserts_gray_scrolling_caption():
    urls = ["https://cdn.example/a.jpg", "https://cdn.example/b.jpg"]
    content = "".join(_spread_image_html(u) for u in urls)
    articles = [
        {
            "title": "窗边男生壁纸｜1225 清冷感拉满",
            "content_html": content,
            "blocks": [
                {"id": "block_spread_1_0", "type": "image", "images": [{"mediaId": "m1", "url": urls[0], "caption": ""}]},
                {"id": "block_spread_1_1", "type": "image", "images": [{"mediaId": "m2", "url": urls[1], "caption": ""}]},
                {"id": "block_qr_1", "type": "image", "images": [{"mediaId": "qr", "url": "https://cdn.example/qr.png", "caption": "扫码看 1225 内容"}]},
            ],
            "_image_descriptions": {
                urls[0]: "这是第一张图的描述词，画面清冷干净，光影柔和自然。",
                urls[1]: "这是第二张图的描述词，窗边逆光氛围感拉满很好看。",
            },
        }
    ]
    out = attach_image_captions_to_articles(
        articles, {"image_caption_enabled": True, "title_keyword": "男生壁纸", "tags": ["窗边"]}
    )
    html = out[0]["content_html"]
    assert "_image_descriptions" not in out[0]
    assert out[0]["blocks"][0]["images"][0]["caption"].startswith("这是第一张图的描述词")
    assert out[0]["blocks"][1]["images"][0]["caption"].startswith("这是第二张图的描述词")
    assert out[0]["blocks"][2]["images"][0]["caption"] == "扫码看 1225 内容"
    assert html.count("color:#9aa0a6") == 2
    assert html.count("white-space:nowrap") == 2
    assert html.index(urls[0]) < html.index("这是第一张图的描述词") < html.index(urls[1]) < html.index("这是第二张图的描述词")


def test_attach_image_captions_disabled_leaves_content_untouched():
    urls = ["https://cdn.example/a.jpg"]
    content = _spread_image_html(urls[0])
    articles = [
        {
            "content_html": content,
            "blocks": [{"id": "block_spread_1_0", "type": "image", "images": [{"mediaId": "m1", "url": urls[0], "caption": ""}]}],
            "_image_descriptions": {urls[0]: "描述"},
        }
    ]
    out = attach_image_captions_to_articles(articles, {"image_caption_enabled": False})
    assert out[0]["content_html"] == content
    assert out[0]["blocks"][0]["images"][0]["caption"] == ""
    assert "_image_descriptions" not in out[0]


def test_attach_image_captions_fallback_reaches_over_600_chars():
    urls = [f"https://cdn.example/{index}.jpg" for index in range(9)]
    content = "".join(_spread_image_html(url) for url in urls)
    articles = [
        {
            "title": "窗边男生壁纸｜1225 清冷感拉满",
            "content_html": content,
            "blocks": [
                {"id": f"block_spread_1_{index}", "type": "image", "images": [{"mediaId": f"m{index}", "url": url, "caption": ""}]}
                for index, url in enumerate(urls)
            ],
        }
    ]
    out = attach_image_captions_to_articles(
        articles, {"image_caption_enabled": True, "title_keyword": "男生壁纸", "tags": ["型男", "氛围感"]}
    )
    captions = [block["images"][0]["caption"] for block in out[0]["blocks"]]
    assert all(len(caption) >= 70 for caption in captions)
    assert sum(len(caption) for caption in captions) > 600
    assert out[0]["content_html"].count("color:#9aa0a6") == 9


def test_blocks_to_html_renders_image_caption():
    html = _blocks_to_html(
        [{"type": "image", "images": [{"url": "https://cdn.example/a.jpg", "caption": "灰色小字描述词"}]}]
    )
    assert "灰色小字描述词" in html
    assert "color:#9aa0a6" in html


def test_generate_ai_keywords_returns_per_image_descriptions(monkeypatch):
    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))

    def fake_chat(config, api_key, prompt, image_urls, **kwargs):
        assert "desc" in prompt
        return (
            '{"items":['
            '{"index":1,"keywords":["球场男生壁纸"],"desc":"画面中少年站在球场边，白衬衫随光显得干净清爽，整体氛围松弛自然，适合设为手机锁屏壁纸，日常换新也很耐看，喜欢可以直接保存。"},'
            '{"index":2,"keywords":["看海少年"],"desc":"海边逆光下少年侧脸轮廓清晰，背景层次干净，冷色调与暖阳自然融合，作为锁屏壁纸不遮挡时间显示，氛围感很舒服。"}'
            "]}"
        )

    monkeypatch.setattr(drafts, "_ai_chat_with_images", fake_chat)
    urls = ["https://img.example/a.jpg", "https://img.example/b.jpg"]
    article = {"title": "球场男生壁纸｜1225", "image_urls": urls}
    out = generate_ai_keywords(
        None, None, article, "2026-12-25", keyword="男生壁纸", tags=["型男"], viral=True, include_descriptions=True
    )
    assert len(out) == 6 and len(set(out)) == 6
    descs = article.get("_image_descriptions") or {}
    assert set(descs) == set(urls)
    assert len(descs[urls[0]]) >= 60 and "球场" in descs[urls[0]]
