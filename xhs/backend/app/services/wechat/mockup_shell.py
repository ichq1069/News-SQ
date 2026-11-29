from __future__ import annotations

from io import BytesIO
from typing import Optional

from loguru import logger

# 模式：lock / home / chat / redpacket / bare；未知按 lock
MOCKUP_MODES = ("lock", "home", "chat", "redpacket", "bare")


def _load_image(content: bytes):
    from PIL import Image

    image = Image.open(BytesIO(content))
    image.load()
    if image.mode in ("RGBA", "LA", "P"):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (18, 18, 20))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return image.convert("RGB")


def _cover_crop(image, box_w: int, box_h: int):
    from PIL import Image

    w, h = image.size
    scale = max(box_w / w, box_h / h)
    nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
    resized = image.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - box_w) // 2
    top = (nh - box_h) // 2
    return resized.crop((left, top, left + box_w, top + box_h))


def _round_rect(draw, xy, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def render_mockup_shell(content: bytes, mode: str = "lock") -> bytes:
    """将原图渲染为样机壳 JPEG；失败返回原 bytes。"""
    mode = (mode or "lock").strip().lower()
    if mode not in MOCKUP_MODES:
        mode = "lock"
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont

        source = _load_image(content)
        canvas_w, canvas_h = 1200, 1600
        bg = _cover_crop(source, canvas_w, canvas_h)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=28))
        overlay = Image.new("RGB", (canvas_w, canvas_h), (10, 12, 16))
        bg = Image.blend(bg, overlay, 0.55)

        # 机身
        body_w, body_h = 720, 1460
        body_x = (canvas_w - body_w) // 2
        body_y = (canvas_h - body_h) // 2
        body_radius = 64
        bezel = 18
        screen_x = body_x + bezel
        screen_y = body_y + bezel
        screen_w = body_w - bezel * 2
        screen_h = body_h - bezel * 2
        screen_radius = 48

        canvas = bg.copy()
        draw = ImageDraw.Draw(canvas)
        _round_rect(
            draw,
            (body_x, body_y, body_x + body_w, body_y + body_h),
            body_radius,
            fill=(22, 22, 24),
            outline=(60, 60, 64),
            width=3,
        )

        screen = _cover_crop(source, screen_w, screen_h)
        # 屏幕圆角遮罩
        mask = Image.new("L", (screen_w, screen_h), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.rounded_rectangle(
            (0, 0, screen_w, screen_h), radius=screen_radius, fill=255
        )
        canvas.paste(screen, (screen_x, screen_y), mask)

        # 灵动岛
        if mode in ("lock", "home", "chat", "redpacket"):
            island_w, island_h = 200, 44
            island_x = screen_x + (screen_w - island_w) // 2
            island_y = screen_y + 18
            _round_rect(
                draw,
                (island_x, island_y, island_x + island_w, island_y + island_h),
                22,
                fill=(8, 8, 8),
            )

        font = ImageFont.load_default()

        if mode == "lock":
            # 时间
            time_text = "9:41"
            try:
                font_big = ImageFont.truetype(
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72
                )
            except OSError:
                font_big = font
            bbox = draw.textbbox((0, 0), time_text, font=font_big)
            tw = bbox[2] - bbox[0]
            tx = screen_x + (screen_w - tw) // 2
            ty = screen_y + 110
            draw.text((tx, ty), time_text, fill=(255, 255, 255), font=font_big)
            date_text = "Monday, June 9"
            try:
                font_sm = ImageFont.truetype(
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28
                )
            except OSError:
                font_sm = font
            bbox2 = draw.textbbox((0, 0), date_text, font=font_sm)
            tw2 = bbox2[2] - bbox2[0]
            draw.text(
                (screen_x + (screen_w - tw2) // 2, ty + 84),
                date_text,
                fill=(230, 230, 235),
                font=font_sm,
            )

        if mode == "home":
            dock_h = 120
            dock_margin = 28
            dock_y = screen_y + screen_h - dock_h - dock_margin
            _round_rect(
                draw,
                (
                    screen_x + dock_margin,
                    dock_y,
                    screen_x + screen_w - dock_margin,
                    dock_y + dock_h,
                ),
                36,
                fill=(255, 255, 255, 40) if False else (40, 40, 44),
            )

        if mode == "chat":
            bubble_w, bubble_h = 320, 72
            for i, right in enumerate((False, True, False, True)):
                y = screen_y + 220 + i * 110
                if right:
                    x = screen_x + screen_w - bubble_w - 36
                    fill = (52, 120, 246)
                else:
                    x = screen_x + 36
                    fill = (48, 48, 52)
                _round_rect(
                    draw,
                    (x, y, x + bubble_w, y + bubble_h),
                    28,
                    fill=fill,
                )

        if mode == "redpacket":
            card_w, card_h = 420, 560
            cx = screen_x + (screen_w - card_w) // 2
            cy = screen_y + (screen_h - card_h) // 2
            _round_rect(
                draw,
                (cx, cy, cx + card_w, cy + card_h),
                36,
                fill=(200, 36, 40),
            )
            _round_rect(
                draw,
                (cx + 40, cy + 80, cx + card_w - 40, cy + 200),
                20,
                fill=(230, 70, 70),
            )

        # home indicator
        if mode in ("lock", "home", "chat", "redpacket", "bare"):
            ind_w, ind_h = 220, 10
            ind_x = screen_x + (screen_w - ind_w) // 2
            ind_y = screen_y + screen_h - 28
            _round_rect(
                draw,
                (ind_x, ind_y, ind_x + ind_w, ind_y + ind_h),
                5,
                fill=(255, 255, 255),
            )

        out = BytesIO()
        canvas.save(out, format="JPEG", quality=88, optimize=True)
        return out.getvalue()
    except Exception as exc:  # noqa: BLE001
        logger.warning("mockup shell failed, fallback original: {}", exc)
        return content
