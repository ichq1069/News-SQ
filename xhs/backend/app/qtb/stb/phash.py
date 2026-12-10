"""对齐 server/src/utils/phash.js：dHash64 感知指纹。

72×64 灰度经 8×8 盒式平均得到 9×8 网格，按行做水平差分，输出 16 位十六进制指纹。
盒式平均 + 死区比较（左值需超出右值 2 才置位）：抑制重压缩噪声翻转。
用 Pillow 实现，避免引入 sharp 依赖。
"""

from __future__ import annotations

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

_DEAD_ZONE = 2


def compute_phash(file_path: str) -> str:
    if Image is None:
        raise RuntimeError("Pillow 不可用")
    with Image.open(file_path) as im:
        gray = im.convert("L").resize((72, 64), Image.BILINEAR)
        data = list(gray.getdata())
    grid = [[0.0] * 9 for _ in range(8)]
    for row in range(8):
        for col in range(9):
            total = 0
            for y in range(8):
                for x in range(8):
                    total += data[(row * 8 + y) * 72 + col * 8 + x]
            grid[row][col] = total / 64.0
    bits = 0
    value = 0
    for row in range(8):
        for col in range(8):
            if grid[row][col] > grid[row][col + 1] + _DEAD_ZONE:
                value |= 1 << (63 - bits)
            bits += 1
    return format(value, "016x")
