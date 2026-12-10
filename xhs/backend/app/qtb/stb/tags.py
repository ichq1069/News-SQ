"""对齐 server/src/utils/tags.js：标签统一清洗。"""

from __future__ import annotations

import json
import re

TAGS_MAX_COUNT = 20
TAG_MAX_LENGTH = 30


def sanitize_tags(value) -> list:
    if isinstance(value, list):
        items = value
    elif isinstance(value, str) and value.strip():
        raw = value.strip()
        try:
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else raw.split(",")
        except Exception:
            items = raw.split(",")
    else:
        return []
    seen = set()
    result = []
    for item in items:
        if not isinstance(item, str):
            continue
        tag = re.sub(r"\s+", " ", item.strip())
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(tag[:TAG_MAX_LENGTH])
        if len(result) >= TAGS_MAX_COUNT:
            break
    return result