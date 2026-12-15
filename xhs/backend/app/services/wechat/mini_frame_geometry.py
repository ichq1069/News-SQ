from __future__ import annotations

import math
import random
import re
import threading
from pathlib import Path
from typing import Any, Optional

from PIL import Image

from backend.app.services.wechat import mini_assets

_ASSET_URL_RE = re.compile(
    r"/api/wechat/mini/assets/(\d+)/([a-f0-9]{32}\.(?:png|webp|jpg|gif))(?:[?#]|$)"
)
_THUMB_SIDE = 192
_CACHE_LIMIT = 64
_CACHE: dict[tuple[str, int, int], Optional[dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()


def frame_image_geometry(image_url: str) -> Optional[dict[str, Any]]:
    """识别头像框图片中间的透明镂空圆，返回圆心与半径（原图像素坐标）。

    识别失败（非透明图、镂空不闭合等）时返回 None，由客户端按居中默认值兜底。
    """
    match = _ASSET_URL_RE.search(str(image_url or ""))
    if not match:
        return None
    try:
        path = mini_assets.asset_path(int(match.group(1)), match.group(2))
    except Exception:
        return None
    return _cached_geometry(path)


def _cached_geometry(path: Path) -> Optional[dict[str, Any]]:
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (str(path), int(stat.st_mtime_ns), int(stat.st_size))
    with _CACHE_LOCK:
        if key in _CACHE:
            cached = _CACHE[key]
            return dict(cached) if cached else None
    value = _compute_geometry(path)
    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_LIMIT:
            _CACHE.clear()
        _CACHE[key] = value
    return dict(value) if value else None


def _solve3(matrix: list[list[float]], vector: list[float]) -> Optional[list[float]]:
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-9:
            return None
        if pivot != col:
            a[col], a[pivot] = a[pivot], a[col]
        divisor = a[col][col]
        for j in range(col, 4):
            a[col][j] /= divisor
        for r in range(3):
            if r == col:
                continue
            factor = a[r][col]
            if abs(factor) < 1e-12:
                continue
            for j in range(col, 4):
                a[r][j] -= factor * a[col][j]
    return [a[0][3], a[1][3], a[2][3]]


def _ring_boundary(alpha: Image.Image) -> list[tuple[int, int]]:
    width, height = alpha.size
    px = alpha.load()
    transparent = [[px[x, y] < 64 for x in range(width)] for y in range(height)]
    visited = [[False] * width for _ in range(height)]
    best: list[tuple[int, int]] = []
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            if not transparent[y][x] or visited[y][x]:
                continue
            stack = [(x, y)]
            visited[y][x] = True
            comp: list[tuple[int, int]] = []
            touches_border = False
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                if cx == 0 or cy == 0 or cx == width - 1 or cy == height - 1:
                    touches_border = True
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < width and 0 <= ny < height and transparent[ny][nx] and not visited[ny][nx]:
                        visited[ny][nx] = True
                        stack.append((nx, ny))
            if not touches_border and len(comp) > len(best):
                best = comp
    if len(best) < 48:
        return []
    comp_set = set(best)
    boundary: list[tuple[int, int]] = []
    for cx, cy in best:
        if (
            (cx + 1, cy) not in comp_set
            or (cx - 1, cy) not in comp_set
            or (cx, cy + 1) not in comp_set
            or (cx, cy - 1) not in comp_set
        ):
            boundary.append((cx, cy))
    return boundary


def _compute_geometry(path: Path) -> Optional[dict[str, Any]]:
    try:
        with Image.open(path) as raw:
            if raw.mode not in ("RGBA", "LA", "PA") and "transparency" not in raw.info:
                return None
            orig_w, orig_h = raw.size
            if orig_w <= 0 or orig_h <= 0:
                return None
            image = raw.convert("RGBA")
    except Exception:
        return None
    max_side = max(orig_w, orig_h)
    factor = (_THUMB_SIDE / max_side) if max_side > _THUMB_SIDE else 1.0
    thumb_w = max(8, int(round(orig_w * factor)))
    thumb_h = max(8, int(round(orig_h * factor)))
    try:
        small = image.resize((thumb_w, thumb_h), Image.BILINEAR)
        pts = _ring_boundary(small.getchannel("A"))
    except Exception:
        return None
    if len(pts) < 12:
        return None
    min_dim = min(thumb_w, thumb_h)
    max_dim = max(thumb_w, thumb_h)
    tol = max(1.6, 0.012 * max_dim)
    rng = random.Random(20261215)
    best: Optional[tuple[int, float, float, float]] = None
    for _ in range(700):
        p1, p2, p3 = rng.sample(pts, 3)
        x1, y1 = p1
        x2, y2 = p2
        x3, y3 = p3
        d = 2.0 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
        if abs(d) < 1e-6:
            continue
        s1 = x1 * x1 + y1 * y1
        s2 = x2 * x2 + y2 * y2
        s3 = x3 * x3 + y3 * y3
        ux = (s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d
        uy = (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d
        r = math.hypot(x1 - ux, y1 - uy)
        if not (0.08 * min_dim <= r <= 0.5 * max_dim):
            continue
        if not (0 <= ux <= thumb_w and 0 <= uy <= thumb_h):
            continue
        inliers = sum(1 for px_, py_ in pts if abs(math.hypot(px_ - ux, py_ - uy) - r) <= tol)
        if best is None or inliers > best[0]:
            best = (inliers, ux, uy, r)
    if best is None:
        return None
    inliers, ux, uy, r = best
    inner = [(px_, py_) for px_, py_ in pts if abs(math.hypot(px_ - ux, py_ - uy) - r) <= tol * 1.6]
    if len(inner) >= 8:
        mat = [[0.0] * 3 for _ in range(3)]
        vec = [0.0] * 3
        for px_, py_ in inner:
            row = (2.0 * px_, 2.0 * py_, 1.0)
            rhs = px_ * px_ + py_ * py_
            for i in range(3):
                vec[i] += row[i] * rhs
                for j in range(3):
                    mat[i][j] += row[i] * row[j]
        sol = _solve3(mat, vec)
        if sol is not None:
            cx_, cy_, c_ = sol
            rr2 = c_ + cx_ * cx_ + cy_ * cy_
            if rr2 > 0:
                rr = math.sqrt(rr2)
                if 0.06 * min_dim <= rr <= 0.55 * max_dim and 0 <= cx_ <= thumb_w and 0 <= cy_ <= thumb_h:
                    ux, uy, r = cx_, cy_, rr
    inlier_count = sum(1 for px_, py_ in pts if abs(math.hypot(px_ - ux, py_ - uy) - r) <= tol * 1.6)
    if inlier_count < max(10, int(len(pts) * 0.12)):
        return None
    scale_x = orig_w / thumb_w
    scale_y = orig_h / thumb_h
    return {
        "width": orig_w,
        "height": orig_h,
        "cx": round(ux * scale_x, 1),
        "cy": round(uy * scale_y, 1),
        "r": round(r * (scale_x + scale_y) / 2.0, 1),
    }
