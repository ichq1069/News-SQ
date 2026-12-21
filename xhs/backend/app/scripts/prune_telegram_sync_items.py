from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.core.database import engine as default_engine
from backend.app.core.time import shanghai_now

DEFAULT_RETENTION_DAYS = 14
DEFAULT_BATCH_SIZE = 1000
DEFAULT_SLEEP_SECONDS = 0.1
_ARCHIVE_COLUMNS = (
    "id",
    "batch_id",
    "asset_id",
    "note_id",
    "status",
    "error",
    "message_id",
    "file_id",
    "created_at",
)
_SELECT_COLUMNS = ", ".join(_ARCHIVE_COLUMNS)


def _row_to_dict(row) -> dict[str, Any]:
    out: dict[str, Any] = {}
    mapping = row._mapping
    for key in _ARCHIVE_COLUMNS:
        value = mapping[key]
        if isinstance(value, datetime):
            value = value.isoformat(sep=" ")
        elif value is not None and not isinstance(value, (str, int, float, bool)):
            value = str(value)
        out[key] = value
    return out


def count_failed_before(engine: Engine, cutoff: datetime) -> int:
    with engine.connect() as conn:
        value = conn.execute(
            text(
                "SELECT COUNT(*) FROM telegram_sync_items "
                "WHERE status = 'failed' AND created_at < :cutoff"
            ),
            {"cutoff": cutoff},
        ).scalar()
    return int(value or 0)


def export_failed_rows(
    engine: Engine,
    cutoff: datetime,
    archive_path: Path,
    batch_size: int,
    progress: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    archive_path = Path(archive_path)
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    exported = 0
    last_id = 0
    with gzip.open(archive_path, "wb", compresslevel=6) as gz:
        while True:
            with engine.connect() as conn:
                rows = conn.execute(
                    text(
                        f"SELECT {_SELECT_COLUMNS} FROM telegram_sync_items "
                        "WHERE id > :last_id AND status = 'failed' AND created_at < :cutoff "
                        "ORDER BY id ASC LIMIT :limit"
                    ),
                    {"last_id": last_id, "cutoff": cutoff, "limit": int(batch_size)},
                ).fetchall()
            if not rows:
                break
            for row in rows:
                payload = _row_to_dict(row)
                line = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
                gz.write(line)
                digest.update(line)
                last_id = int(payload["id"])
                exported += 1
            if progress and exported % (batch_size * 50) < batch_size:
                progress(f"archive progress rows={exported} last_id={last_id}")
        gz.flush()
        try:
            gz.fileobj.flush()
            os.fsync(gz.fileobj.fileno())
        except Exception:
            pass
    try:
        os.chmod(archive_path, 0o600)
    except OSError:
        pass
    return {
        "path": str(archive_path),
        "rows": exported,
        "last_id": last_id,
        "sha256_jsonl": digest.hexdigest(),
        "bytes": archive_path.stat().st_size,
    }


def verify_archive(archive_path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    rows = 0
    with gzip.open(archive_path, "rb") as fh:
        for line in fh:
            digest.update(line)
            if line.strip():
                rows += 1
    return rows, digest.hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_meta(meta_path: Path, meta: dict[str, Any]) -> None:
    tmp_path = meta_path.with_name(meta_path.name + ".tmp")
    tmp_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, meta_path)


def delete_failed_rows(
    engine: Engine,
    cutoff: datetime,
    batch_size: int = DEFAULT_BATCH_SIZE,
    sleep_seconds: float = DEFAULT_SLEEP_SECONDS,
    progress: Optional[Callable[[str], None]] = None,
) -> int:
    last_id = 0
    deleted = 0
    batches = 0
    while True:
        with engine.connect() as conn:
            ids = [
                int(row[0])
                for row in conn.execute(
                    text(
                        "SELECT id FROM telegram_sync_items "
                        "WHERE id > :last_id AND status = 'failed' AND created_at < :cutoff "
                        "ORDER BY id ASC LIMIT :limit"
                    ),
                    {"last_id": last_id, "cutoff": cutoff, "limit": int(batch_size)},
                ).fetchall()
            ]
        if not ids:
            break
        last_id = ids[-1]
        params = {f"id{i}": value for i, value in enumerate(ids)}
        params["cutoff"] = cutoff
        placeholders = ", ".join(f":id{i}" for i in range(len(ids)))
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    f"DELETE FROM telegram_sync_items WHERE id IN ({placeholders}) "
                    "AND status = 'failed' AND created_at < :cutoff"
                ),
                params,
            )
            deleted += int(result.rowcount or 0)
        batches += 1
        if progress and batches % 25 == 0:
            progress(f"delete progress batches={batches} deleted={deleted} last_id={last_id}")
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)
    return deleted


def run_prune(
    engine: Engine,
    *,
    days: int = DEFAULT_RETENTION_DAYS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    sleep_seconds: float = DEFAULT_SLEEP_SECONDS,
    archive_path: Optional[Path] = None,
    execute: bool = False,
    now: Optional[datetime] = None,
    progress: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    if days < 1:
        raise ValueError("days must be >= 1")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    cutoff = (now or shanghai_now()) - timedelta(days=days)
    candidates = count_failed_before(engine, cutoff)
    summary: dict[str, Any] = {
        "cutoff": cutoff.isoformat(sep=" "),
        "retention_days": days,
        "candidates": candidates,
        "execute": execute,
        "deleted": 0,
    }
    if not execute:
        return summary
    if archive_path is None:
        raise ValueError("execute requires archive_path")
    if candidates == 0:
        summary["archive"] = None
        summary["remaining_old_failed"] = 0
        return summary

    archive_path = Path(archive_path)
    archive = export_failed_rows(engine, cutoff, archive_path, batch_size, progress)
    remaining_after_export = count_failed_before(engine, cutoff)
    if archive["rows"] < remaining_after_export:
        raise RuntimeError(
            f"archive rows {archive['rows']} < remaining candidates {remaining_after_export}"
        )
    verified_rows, verified_sha = verify_archive(archive_path)
    if verified_rows != archive["rows"] or verified_sha != archive["sha256_jsonl"]:
        raise RuntimeError("archive verification failed")
    meta = {
        "created_at": shanghai_now().isoformat(sep=" "),
        "cutoff": cutoff.isoformat(sep=" "),
        "retention_days": days,
        "rows": archive["rows"],
        "last_id": archive["last_id"],
        "sha256_jsonl": archive["sha256_jsonl"],
        "sha256_gzip": _sha256_file(archive_path),
        "bytes": archive["bytes"],
    }
    meta_path = Path(str(archive_path) + ".meta.json")
    _write_meta(meta_path, meta)
    if progress:
        progress(
            f"archive verified rows={archive['rows']} bytes={archive['bytes']} path={archive_path}"
        )

    deleted = delete_failed_rows(engine, cutoff, batch_size, sleep_seconds, progress)
    remaining = count_failed_before(engine, cutoff)
    summary.update(
        {
            "archive": {
                "path": str(archive_path),
                "meta_path": str(meta_path),
                "rows": archive["rows"],
                "bytes": archive["bytes"],
                "sha256_jsonl": archive["sha256_jsonl"],
                "sha256_gzip": meta["sha256_gzip"],
            },
            "deleted": deleted,
            "remaining_old_failed": remaining,
        }
    )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="归档并清理历史失败的 Telegram 同步明细")
    parser.add_argument("--days", type=int, default=DEFAULT_RETENTION_DAYS, help="保留最近多少天")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE, help="归档/删除每批行数")
    parser.add_argument("--sleep", type=float, default=DEFAULT_SLEEP_SECONDS, help="每批删除后休眠秒数")
    parser.add_argument("--archive", default="", help="归档 JSONL gzip 路径（--execute 必填）")
    parser.add_argument("--execute", action="store_true", help="真正执行归档并删除；默认仅统计")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    archive_path = Path(args.archive) if args.archive else None
    if args.execute and archive_path is None:
        print("--execute 需要同时指定 --archive", file=sys.stderr)
        return 2

    def progress(message: str) -> None:
        stamp = shanghai_now().isoformat(sep=" ", timespec="seconds")
        print(f"[{stamp}] {message}", flush=True)

    try:
        summary = run_prune(
            default_engine,
            days=args.days,
            batch_size=args.batch_size,
            sleep_seconds=args.sleep,
            archive_path=archive_path,
            execute=args.execute,
            progress=progress,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
