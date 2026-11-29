from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import PlatformAccount, UnifiedPublishJob, UnifiedPublishTarget, User, WechatAccount, WechatDraft

# 首期统发能力注册表：kuaishou 故意不注册
ADAPTERS: dict[str, dict[str, Any]] = {
    "wechat": {"adapter": "native_wechat", "label": "微信公众号", "available": True, "media": ["html", "image"]},
    "xhs": {"adapter": "native_xhs", "label": "小红书", "available": True, "media": ["image", "video"]},
    "weibo": {"adapter": "native_weibo", "label": "微博", "available": True, "media": ["image", "video"]},
    "douyin": {"adapter": "sau_douyin", "label": "抖音", "available": True, "media": ["video", "image"]},
}


def list_capabilities() -> list[dict[str, Any]]:
    items = []
    for platform, meta in ADAPTERS.items():
        available = bool(meta.get("available"))
        if platform == "douyin":
            available = sau_available()
        items.append(
            {
                "platform": platform,
                "adapter": meta["adapter"],
                "label": meta["label"],
                "available": available,
                "media": meta.get("media") or [],
            }
        )
    return items


def sau_home() -> Path:
    import os

    return Path(os.getenv("UNIFIED_SAU_HOME") or "/opt/xhs/backend/vendor/social_auto_upload")


def sau_python() -> str:
    import os

    explicit = os.getenv("UNIFIED_SAU_PYTHON") or ""
    if explicit:
        return explicit
    home = sau_home()
    venv_py = home / ".venv" / "bin" / "python"
    if venv_py.exists():
        return str(venv_py)
    return shutil.which("sau") or ""


def sau_available() -> bool:
    home = sau_home()
    if not home.exists():
        return False
    # either CLI entry or package dir
    if (home / "sau_cli.py").exists() or (home / "uploader").exists() or (home / "sau_commands").exists():
        return True
    return False


def _text_to_markdown(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"(?i)<br\s*/?>", "\n", html)
    text = re.sub(r"(?i)</p>", "\n\n", text)
    text = re.sub(r"(?i)</h[1-6]>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
    )
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def create_job(
    db: Session,
    user: User,
    payload: dict[str, Any],
) -> UnifiedPublishJob:
    targets = payload.get("targets") or []
    if not targets:
        raise ValueError("至少选择一个统发目标")
    caps = {item["platform"]: item for item in list_capabilities()}
    job = UnifiedPublishJob(
        user_id=user.id,
        source_type=str(payload.get("source_type") or "manual"),
        source_id=str(payload.get("source_id") or ""),
        title=str(payload.get("title") or "")[:256],
        body_markdown=str(payload.get("body_markdown") or payload.get("body") or ""),
        body_html=str(payload.get("body_html") or ""),
        media_urls=list(payload.get("media_urls") or []),
        status="pending",
    )
    db.add(job)
    db.flush()
    seen: set[tuple[str, str]] = set()
    for target in targets:
        platform = str(target.get("platform") or "")
        account_ref = str(target.get("account_id") or target.get("account_ref") or "")
        if platform not in caps:
            raise ValueError(f"平台 {platform} 未接入统发")
        if not caps[platform]["available"]:
            raise ValueError(f"平台 {caps[platform]['label']} 统发能力不可用")
        if not account_ref:
            raise ValueError(f"平台 {platform} 必须选择账号")
        key = (platform, account_ref)
        if key in seen:
            continue
        seen.add(key)
        db.add(
            UnifiedPublishTarget(
                job_id=job.id,
                platform=platform,
                adapter=str(caps[platform]["adapter"]),
                account_ref=account_ref,
                status="pending",
            )
        )
    job.status = "running"
    db.commit()
    db.refresh(job)
    return job


def serialize_job(db: Session, job: UnifiedPublishJob) -> dict[str, Any]:
    targets = db.scalars(
        select(UnifiedPublishTarget).where(UnifiedPublishTarget.job_id == job.id).order_by(UnifiedPublishTarget.id.asc())
    ).all()
    return {
        "id": job.id,
        "source_type": job.source_type,
        "source_id": job.source_id,
        "title": job.title,
        "status": job.status,
        "media_urls": job.media_urls or [],
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
        "targets": [
            {
                "id": t.id,
                "platform": t.platform,
                "adapter": t.adapter,
                "account_ref": t.account_ref,
                "status": t.status,
                "error": t.error,
                "external_id": t.external_id,
                "attempts": t.attempts,
            }
            for t in targets
        ],
    }


def _refresh_job_status(db: Session, job: UnifiedPublishJob) -> None:
    targets = db.scalars(select(UnifiedPublishTarget).where(UnifiedPublishTarget.job_id == job.id)).all()
    if not targets:
        job.status = "failed"
    statuses = {t.status for t in targets}
    if statuses <= {"success"}:
        job.status = "success"
    elif statuses <= {"success", "skipped"}:
        job.status = "success"
    elif statuses & {"pending", "running"}:
        job.status = "running"
    elif statuses == {"failed"}:
        job.status = "failed"
    elif "success" in statuses and "failed" in statuses:
        job.status = "partial"
    else:
        job.status = "failed"
    db.commit()


def run_target(db: Session, target: UnifiedPublishTarget, job: UnifiedPublishJob) -> None:
    target.status = "running"
    target.attempts = int(target.attempts or 0) + 1
    target.error = ""
    db.commit()
    try:
        if target.adapter == "native_wechat":
            external = _publish_wechat(db, job, target)
        elif target.adapter == "native_xhs":
            external = _publish_xhs(db, job, target)
        elif target.adapter == "native_weibo":
            external = _publish_weibo(db, job, target)
        elif target.adapter == "sau_douyin":
            external = _publish_douyin_sau(db, job, target)
        else:
            raise RuntimeError(f"未知适配器 {target.adapter}")
        target.status = "success"
        target.external_id = str(external or "")
    except Exception as exc:  # noqa: BLE001
        target.status = "failed"
        target.error = str(exc)[:2000]
        logger.warning(f"unified publish failed platform={target.platform} err={exc}")
    db.commit()
    db.refresh(target)
    job = db.get(UnifiedPublishJob, target.job_id)
    if job is not None:
        _refresh_job_status(db, job)


def run_job(db: Session, job_id: int) -> None:
    job = db.get(UnifiedPublishJob, job_id)
    if job is None:
        return
    targets = db.scalars(
        select(UnifiedPublishTarget).where(
            UnifiedPublishTarget.job_id == job.id,
            UnifiedPublishTarget.status.in_(("pending", "failed")),
        )
    ).all()
    for target in targets:
        # re-read job each time for status updates
        current = db.get(UnifiedPublishJob, job_id)
        if current is None:
            return
        run_target(db, target, current)


def retry_target(db: Session, target: UnifiedPublishTarget) -> None:
    job = db.get(UnifiedPublishJob, target.job_id)
    if job is None:
        raise ValueError("任务不存在")
    run_target(db, target, job)


def _local_file_for_url(url: str) -> str:
    """Map http(s) media URL to server local path when possible."""
    if not url:
        return ""
    if url.startswith("/") or re.match(r"^[A-Za-z]:\\", url):
        return url
    # common static paths under storage
    from backend.app.core.config import get_settings
    from pathlib import Path as P

    storage = P(get_settings().storage_dir)
    name = url.split("?", 1)[0].rstrip("/").split("/")[-1]
    for candidate in (storage / "media" / name, storage / name, P("/opt/xhs/data/media") / name):
        if candidate.exists():
            return str(candidate)
    return url


def _publish_wechat(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    """Create/submit a WeChat draft from unified content for a chosen account."""
    try:
        account_id = int(target.account_ref)
    except ValueError as exc:
        raise RuntimeError("公众号 account_id 无效") from exc
    account = db.get(WechatAccount, account_id)
    if account is None:
        raise RuntimeError("公众号不存在")
    # lightweight local draft record; full submit path can be wired later
    from backend.app.services.wechat import drafts as draft_service

    # Prefer existing create_from_image_items when media present; else store html draft
    content_html = job.body_html or f"<p>{job.body_markdown}</p>"
    draft = WechatDraft(
        account_id=account.id,
        user_id=job.user_id,
        article_type="news",
        title=job.title or "统发草稿",
        digest=(job.body_markdown or "")[:120],
        article_count=1,
        status="local",
        payload_json={
            "unified_job_id": job.id,
            "body_html": content_html,
            "media_urls": job.media_urls or [],
            "source": "unified_publish",
        },
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return f"local_draft:{draft.id}"


def _publish_xhs(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    try:
        account_id = int(target.account_ref)
    except ValueError as exc:
        raise RuntimeError("小红书 account_id 无效") from exc
    account = db.get(PlatformAccount, account_id)
    if account is None or account.platform != "xhs":
        raise RuntimeError("小红书账号不存在")
    cookies = _account_cookies(db, account)
    if not cookies:
        raise RuntimeError("小红书账号缺少 Cookie，请先在账号管理登录")
    media = [m for m in (job.media_urls or []) if m]
    local = [p for p in (_local_file_for_url(m) for m in media) if p and Path(p).exists()]
    if not local:
        raise RuntimeError("小红书统发需要可下载的本地图片素材")
    from backend.app.adapters.xhs.creator_api_adapter import XhsCreatorApiAdapter

    adapter = XhsCreatorApiAdapter(cookies)
    uploaded: list[dict[str, Any]] = []
    for path in local:
        payload = adapter.upload_media(path, "image")
        uploaded.append(payload)
    note_info: dict[str, Any] = {
        "title": job.title or "统发笔记",
        "desc": job.body_markdown or "",
        "type": 1,
        "image_file_infos": uploaded,
    }
    result = adapter.post_note(note_info)
    if isinstance(result, dict):
        data = result.get("data") or {}
        note_id = data.get("id") or data.get("note_id") or result.get("id") or ""
        return str(note_id or "xhs_ok")
    return str(result)


def _publish_weibo(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    try:
        account_id = int(target.account_ref)
    except ValueError as exc:
        raise RuntimeError("微博 account_id 无效") from exc
    # Weibo publisher uses platform account cookie + local file names under media dir
    media = [m for m in (job.media_urls or []) if m]
    local = [p for p in (_local_file_for_url(m) for m in media) if p and Path(p).exists()]
    if not local:
        raise RuntimeError("微博统发需要本地图片/视频素材")
    # Store a pending PublishJob for the existing publish pipeline
    from backend.app.models import PublishJob

    pj = PublishJob(
        user_id=job.user_id,
        platform_account_id=account_id,
        platform="weibo",
        title=job.title,
        body=job.body_markdown,
        publish_mode="immediate",
        status="pending",
        publish_options="{}",
    )
    db.add(pj)
    db.commit()
    db.refresh(pj)
    # Best-effort direct call via vendor loader is environment-specific; mark queued
    return f"publish_job:{pj.id}"


def _publish_douyin_sau(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    if not sau_available():
        raise RuntimeError("抖音统发引擎 social-auto-upload 未就绪")
    try:
        account_id = int(target.account_ref)
    except ValueError as exc:
        raise RuntimeError("抖音 account_id 无效") from exc
    account = db.get(PlatformAccount, account_id)
    if account is None or account.platform != "douyin":
        raise RuntimeError("抖音账号不存在")
    alias = account.external_user_id or f"acc{account.id}"
    media = [m for m in (job.media_urls or []) if m]
    local = [p for p in (_local_file_for_url(m) for m in media) if p and Path(p).exists()]
    if not local:
        raise RuntimeError("抖音统发需要本地视频或图片素材")

    home = sau_home()
    python = os_env_python()
    # Export cookies for SAU if present in AccountCookieVersion
    cookies_path = _export_douyin_cookies(db, account, home, alias)

    file_arg = local[0]
    is_video = Path(file_arg).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}
    if is_video:
        cmd = [
            python,
            "sau_cli.py" if (home / "sau_cli.py").exists() else "-m",
        ]
        if (home / "sau_cli.py").exists():
            cmd = [python, str(home / "sau_cli.py"), "douyin", "upload-video", "--account", alias, "--file", file_arg, "--title", job.title or "统发视频", "--desc", (job.body_markdown or "")[:500]]
        else:
            cmd = [python, "-m", "social_auto_upload", "douyin", "upload-video", "--account", alias, "--file", file_arg, "--title", job.title or "统发视频", "--desc", (job.body_markdown or "")[:500]]
    else:
        if (home / "sau_cli.py").exists():
            cmd = [python, str(home / "sau_cli.py"), "douyin", "upload-note", "--account", alias, "--images", *local, "--title", job.title or "统发图文", "--note", (job.body_markdown or "")[:800]]
        else:
            cmd = [python, "-m", "social_auto_upload", "douyin", "upload-note", "--account", alias, "--images", *local, "--title", job.title or "统发图文", "--note", (job.body_markdown or "")[:800]]

    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home)}
    if cookies_path:
        env["SAU_COOKIES_DIR"] = str(Path(cookies_path).parent)
    logger.info(f"unified sau cmd platform=douyin account={alias}")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(home),
            env={**env, **{k: v for k, v in __import__("os").environ.items() if k in ("LANG", "LC_ALL", "PLAYWRIGHT_DOWNLOAD_HOST")}},
            capture_output=True,
            text=True,
            timeout=int(__import__("os").getenv("UNIFIED_SAU_TIMEOUT", "300")),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("抖音统发超时") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-800:]
        raise RuntimeError(f"抖音统发失败: {tail}")
    return f"sau:{alias}"


def os_env_python() -> str:
    return sau_python() or shutil.which("python3") or "python3"


def _account_cookies(db: Session, account: PlatformAccount) -> str:
    from backend.app.core.security import decrypt_text
    from backend.app.models import AccountCookieVersion

    row = db.scalars(
        select(AccountCookieVersion)
        .where(AccountCookieVersion.platform_account_id == account.id)
        .order_by(AccountCookieVersion.id.desc())
    ).first()
    if row is None:
        return ""
    try:
        return decrypt_text(row.encrypted_cookies) or ""
    except Exception:
        return ""


def _export_douyin_cookies(db: Session, account: PlatformAccount, home: Path, alias: str) -> str:
    raw = _account_cookies(db, account)
    if not raw:
        return ""
    cookie_dir = home / "cookies"
    cookie_dir.mkdir(parents=True, exist_ok=True)
    path = cookie_dir / f"douyin_{alias}.json"
    path.write_text(raw, encoding="utf-8")
    return str(path)


def seed_wechat_draft_source(db: Session, draft_id: int, user: User) -> dict[str, Any]:
    """Prefill payload from an existing WeChat draft for the unified console."""
    draft = db.get(WechatDraft, draft_id)
    if draft is None:
        raise ValueError("草稿不存在")
    articles = []
    try:
        from backend.app.models import WechatDraftArticle

        articles = list(
            db.scalars(select(WechatDraftArticle).where(WechatDraftArticle.draft_id == draft.id).order_by(WechatDraftArticle.sort_order)).all()
        )
    except Exception:
        articles = []
    title = draft.title
    html = ""
    images: list[str] = []
    if articles:
        title = title or articles[0].title
        html = articles[0].content_html or ""
        images = list(articles[0].image_urls or [])
    payload = draft.payload_json or {}
    if not html:
        html = str(payload.get("body_html") or "")
    if not images:
        images = list(payload.get("media_urls") or [])
    return {
        "source_type": "wechat_draft",
        "source_id": str(draft.id),
        "title": title or "",
        "body_html": html,
        "body_markdown": _text_to_markdown(html),
        "media_urls": images,
        "account_id": draft.account_id,
    }
