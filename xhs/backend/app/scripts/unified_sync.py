from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.core.database import Base, SessionLocal, engine
import backend.app.models  # noqa: F401  确保全部模型注册到 metadata
from backend.app.services.unified import sync as unified_sync


def _ensure_tables() -> None:
    # 幂等建表，兼容首次部署时服务尚未重启、新表还不存在的场景。
    Base.metadata.create_all(bind=engine, checkfirst=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="回填/同步微信统一观众身份")
    parser.add_argument("--once", action="store_true", help="执行一次全量回填（幂等）")
    parser.add_argument("--limit", type=int, default=0, help="增量同步上限，0 表示全量")
    args = parser.parse_args(argv)

    _ensure_tables()
    session = SessionLocal()
    try:
        if args.once or args.limit <= 0:
            stats = unified_sync.backfill_audience(session)
        else:
            stats = unified_sync.sync_audience(session, limit=args.limit)
        print(json.dumps(stats, ensure_ascii=False))
        return 0 if not stats.get("errors") else 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
