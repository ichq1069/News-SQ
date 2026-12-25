from __future__ import annotations

from types import SimpleNamespace

from backend.app.services.wechat import drafts
from backend.app.services.wechat.drafts import (
    _compose_per_image_keywords,
    _select_keyword_image_indices,
    generate_ai_keywords,
)


def test_compose_per_image_keywords_viral_round_robin():
    out = _compose_per_image_keywords(
        [["球场男生壁纸", "白衬衫男生"], ["看海少年"], ["泳池少年", "窗边逆光"]],
        title="",
        keyword="",
        tags=[],
        viral=True,
    )
    assert out == ["男生壁纸", "球场男生壁纸", "看海少年", "泳池少年", "iOS锁屏壁纸", "iPhone壁纸"]


def test_compose_per_image_keywords_non_viral_merges_and_fills():
    out = _compose_per_image_keywords(
        [["球场男生", "白衬衫男生"], ["看海少年", "球场男生"], ["泳池少年"]],
        keyword="男生壁纸",
        tags=["型男"],
        viral=False,
    )
    assert out == ["球场男生", "看海少年", "泳池少年", "白衬衫男生", "男生壁纸", "型男"]


def test_select_keyword_image_indices_caps_and_samples():
    assert _select_keyword_image_indices(4) == [0, 1, 2, 3]
    sampled = _select_keyword_image_indices(20)
    assert len(sampled) == drafts.MAX_KEYWORD_IMAGES
    assert sampled[0] == 0 and sampled[-1] == 19
    assert sampled == sorted(set(sampled))


def test_generate_ai_keywords_per_image_batches_and_aggregates(monkeypatch):
    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))
    calls = []

    def fake_chat(config, api_key, prompt, image_urls, **kwargs):
        urls = list(image_urls)
        calls.append((urls, prompt))
        if urls and "a.jpg" in urls[0]:
            return '{"items":[{"index":1,"keywords":["球场男生壁纸","白衬衫男生"]},{"index":2,"keywords":["看海少年"]}]}'
        return '{"items":[{"index":1,"keywords":["泳池少年"]},{"index":2,"keywords":["窗边逆光","球场男生壁纸"]}]}'

    monkeypatch.setattr(drafts, "_ai_chat_with_images", fake_chat)
    article = {
        "title": "男生壁纸｜1224 夏日",
        "digest": "夏日合集",
        "image_urls": [
            "https://img.example/a.jpg",
            "https://img.example/b.jpg",
            "https://img.example/c.jpg",
            "https://img.example/d.jpg",
        ],
        "_image_meta": [
            {"title": "球场少年", "tags": ["体育生"]},
            {"title": "海边", "tags": ["看海"]},
            {"title": "泳池", "tags": []},
            {"title": "窗边", "tags": []},
        ],
    }
    out = generate_ai_keywords(None, None, article, "2026-12-24", keyword="男生壁纸", tags=["型男"], viral=True)
    assert len(calls) == 2
    assert all(len(urls) <= 2 for urls, _ in calls)
    assert all("关键词" in prompt and "2026-12-24" in prompt for _, prompt in calls)
    assert any("球场少年" in prompt for _, prompt in calls)
    assert len(out) == 6 and len(set(out)) == 6
    assert out[0] == "男生壁纸"
    assert out[1:4] == ["球场男生壁纸", "看海少年", "泳池少年"]
    assert out[4:] == ["iOS锁屏壁纸", "iPhone壁纸"]


def test_keyword_prompts_include_attractive_words():
    prompt = drafts._per_image_keywords_prompt(
        [{"title": "白袜少年", "tags": ["肌肉"]}],
        business_day="2026-12-25",
        title="【特控荷尔蒙壁纸】1225 清冷感",
        tags=["白袜", "肌肉", "诱惑"],
    )
    for word in ("雄性", "雄性激素", "白袜", "肌肉", "胸肌", "运动", "野性", "帅哥", "诱惑"):
        assert word in prompt
    scenes = drafts._extract_viral_scene_keywords("白袜胸肌少年", ["雄性激素", "野性"])
    assert "白袜男生" in scenes
    assert "胸肌线条" in scenes
    assert "雄性激素" in scenes
    assert "野性氛围" in scenes
    assert {"雄性激素", "白袜", "肌肉", "胸肌", "运动", "野性", "帅哥", "诱惑"}.issubset(
        set(drafts.ATTRACTIVE_KEYWORD_HINTS)
    )


def test_generate_ai_keywords_per_image_falls_back_when_ai_fails(monkeypatch):
    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))

    def boom(*args, **kwargs):
        raise RuntimeError("network")

    monkeypatch.setattr(drafts, "_ai_chat_with_images", boom)
    article = {
        "title": "男生壁纸｜1224 夏日",
        "image_urls": ["https://img.example/a.jpg", "https://img.example/b.jpg"],
        "_image_meta": [{"title": "球场少年", "tags": ["看海"]}, {"tags": []}],
    }
    out = generate_ai_keywords(None, None, article, "2026-12-24", keyword="男生壁纸", tags=["型男"], viral=True)
    assert len(out) == 6 and len(set(out)) == 6
    assert out[0] == "男生壁纸"
    assert "球场男生壁纸" in out
    assert "看海少年" in out
