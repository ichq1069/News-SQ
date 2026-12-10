"""QTB 数据校验命令行（P3.1 落地入口）。

用法::

    python -m backend.app.qtb.fusion validate --sample 20
    python -m backend.app.qtb.fusion validate --collections users,albums --sample 50
    python -m backend.app.qtb.fusion validate --save /tmp/before.json
    python -m backend.app.qtb.fusion compare /tmp/before.json /tmp/after.json

``validate`` 打印当前 Mongo 集合计数与抽样主键快照；``--save`` 落盘便于
迁移/切换前后用 ``compare`` 比对。退出码：一致 0，存在差异 1，连接失败 2。
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Optional

from backend.app.qtb.fusion import validate


def _parse_collections(raw: Optional[str]) -> tuple[str, ...]:
    if not raw:
        return validate.DEFAULT_COLLECTIONS
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _cmd_validate(args: argparse.Namespace) -> int:
    collections = _parse_collections(args.collections)
    snap = validate.snapshot(collections, sample=args.sample)
    text = json.dumps(snap, ensure_ascii=False, indent=2)
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"saved snapshot to {args.save}", file=sys.stderr)
    print(text)
    if any(item["count"] < 0 for item in snap.values()):
        print("error: 部分集合不可读（Mongo 连接失败？）", file=sys.stderr)
        return 2
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    try:
        with open(args.before, "r", encoding="utf-8") as fh:
            before = json.load(fh)
        with open(args.after, "r", encoding="utf-8") as fh:
            after = json.load(fh)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = validate.compare(before, after)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="qtb-fusion", description="QTB 校验工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="打印集合计数+抽样主键快照")
    p_validate.add_argument("--collections", help="逗号分隔集合名，缺省用默认集合集")
    p_validate.add_argument("--sample", type=int, default=20, help="每集合抽样主键数")
    p_validate.add_argument("--save", help="把快照写入文件")
    p_validate.set_defaults(func=_cmd_validate)

    p_compare = sub.add_parser("compare", help="比对两份快照")
    p_compare.add_argument("before")
    p_compare.add_argument("after")
    p_compare.set_defaults(func=_cmd_compare)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())