from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.app.models import WechatMiniFrame
from backend.app.services.wechat import drafts, mini_style


def test_normalize_frame_style_solid_and_clamp():
    style = mini_style._normalize_frame_style({
        "mode": "solid",
        "colors": ["#F6B23F"],
        "width": 99,
        "glow": "#ABC",
        "glow_blur": 200,
        "glow_alpha": -5,
        "dashed": True,
    })
    assert style == {
        "mode": "solid",
        "colors": ["#f6b23f"],
        "angle": 135,
        "width": 20,
        "glow": "#aabbcc",
        "glow_blur": 80,
        "glow_alpha": 0,
        "dashed": True,
        "anim": "none",
        "anim_speed": 6,
        "emblem": "",
        "emblem_pos": "bottom-right",
        "emblem_size": 36,
        "emblem_color": "#ffffff",
        "emblem_bg": "",
    }


def test_normalize_frame_style_anim_and_emblem():
    style = mini_style._normalize_frame_style({
        "colors": ["#111111"],
        "anim": "spin_pulse",
        "anim_speed": 99,
        "emblem": "墨",
        "emblem_pos": "all",
        "emblem_size": 5,
        "emblem_color": "#ABC",
        "emblem_bg": "#123456",
    })
    assert style["anim"] == "spin_pulse"
    assert style["anim_speed"] == 20
    assert style["emblem"] == "墨"
    assert style["emblem_pos"] == "all"
    assert style["emblem_size"] == 20
    assert style["emblem_color"] == "#aabbcc"
    assert style["emblem_bg"] == "#123456"
    fallback = mini_style._normalize_frame_style(
        {"colors": ["#111111"], "anim": "fly", "emblem_pos": "center"}
    )
    assert fallback["anim"] == "none"
    assert fallback["emblem_pos"] == "bottom-right"
    with pytest.raises(ValueError):
        mini_style._normalize_frame_style({"colors": ["#111111"], "emblem_bg": "red"})


def test_normalize_frame_style_gradient_downgrades_single_color():
    style = mini_style._normalize_frame_style({"mode": "gradient", "colors": ["#111111"], "dashed": True})
    assert style["mode"] == "solid"
    assert style["colors"] == ["#111111"]
    assert style["dashed"] is True


def test_normalize_frame_style_gradient_keeps_three_colors():
    style = mini_style._normalize_frame_style({
        "mode": "gradient",
        "colors": ["#ff0000", "#00ff00", "#0000ff"],
        "angle": 45,
        "dashed": True,
    })
    assert style["mode"] == "gradient"
    assert style["colors"] == ["#ff0000", "#00ff00", "#0000ff"]
    assert style["angle"] == 45
    assert style["dashed"] is False


def test_normalize_frame_style_strict_rejects_bad_color():
    with pytest.raises(ValueError):
        mini_style._normalize_frame_style({"colors": ["red"]})
    with pytest.raises(ValueError):
        mini_style._normalize_frame_style({"colors": ["#ff0000"], "glow": "gold"})
    assert mini_style._normalize_frame_style(None) is None


def test_validate_frame_payload_prefers_style_over_css_class():
    data = mini_style._validate_frame_payload(
        None,
        4,
        {
            "kind": "css",
            "css_class": "frame-gold",
            "style": {"mode": "solid", "colors": ["#f6b23f"]},
            "unlock_type": "free",
        },
    )
    assert data["css_class"] == ""
    assert data["style_params"]["colors"] == ["#f6b23f"]


def test_validate_frame_payload_requires_class_or_style():
    with pytest.raises(ValueError):
        mini_style._validate_frame_payload(None, 4, {"kind": "css", "unlock_type": "free"})
    data = mini_style._validate_frame_payload(
        None, 4, {"kind": "css", "css_class": "frame-gold", "unlock_type": "free"}
    )
    assert data["css_class"] == "frame-gold"
    assert data["style_params"] is None


def test_frame_payload_includes_style():
    frame = WechatMiniFrame(
        id=9,
        account_id=4,
        code="aurora",
        name="极光",
        kind="css",
        css_class="",
        image_url="",
        style_params={"mode": "gradient", "colors": ["#22d3ee", "#8b5cf6"]},
        price_points=0,
        unlock_type="free",
        unlock_medal_id=0,
        enabled=True,
        sort_order=0,
    )
    payload = mini_style._frame_payload(frame, True, True)
    assert payload["style"] == {"mode": "gradient", "colors": ["#22d3ee", "#8b5cf6"]}
    assert payload["kind"] == "css"


def test_generate_ai_frame_style_normalizes_model_output(monkeypatch):
    class _DB:
        def get(self, model, key):
            if model.__name__ == "WechatAccount":
                return SimpleNamespace(user_id=1)
            return SimpleNamespace(id=1)

    monkeypatch.setattr(drafts, "_get_default_text_model", lambda db, user: (SimpleNamespace(), "key"))
    monkeypatch.setattr(
        drafts,
        "_ai_chat_raw",
        lambda *a, **k: '{"mode":"gradient","colors":["#f6b23f","#fff1c1"],"angle":120,"width":6,"glow":"#f6b23f","glow_blur":24,"glow_alpha":55}',
    )
    result = mini_style.generate_ai_frame_style(_DB(), 4, name="鎏金流光", hint="金色渐变")
    assert result["style"]["mode"] == "gradient"
    assert result["style"]["colors"] == ["#f6b23f", "#fff1c1"]
    assert result["style"]["angle"] == 120


def test_process_ai_frame_image_removes_magenta_and_keeps_ring():
    import io

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (300, 300), (255, 0, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((30, 30, 270, 270), fill=(255, 200, 50))
    draw.ellipse((90, 90, 210, 210), fill=(255, 0, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    png = mini_style._process_ai_frame_image(buffer.getvalue())
    result = Image.open(io.BytesIO(png)).convert("RGBA")
    width, height = result.size
    assert result.getpixel((2, 2))[3] == 0
    assert result.getpixel((width // 2, height // 2))[3] == 0
    bbox = result.getchannel("A").getbbox()
    assert bbox is not None
    assert result.getpixel((width // 2, bbox[1] + 3))[3] > 200
