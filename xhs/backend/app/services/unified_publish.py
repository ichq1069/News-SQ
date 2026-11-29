from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import MatrixAccount, PlatformAccount, UnifiedPublishJob, UnifiedPublishTarget, User, WechatAccount, WechatDraft


def resolve_native_account_id(db: Session, platform: str, account_ref: str) -> int:
    """Map unified target account_ref (matrix id or native id) to native platform account id."""
    ref = str(account_ref or "").strip()
    if not ref:
        raise RuntimeError(f"{platform} 账号引用为空")
    try:
        numeric = int(ref)
    except ValueError as exc:
        raise RuntimeError(f"{platform} account_id 无效") from exc
    matrix = db.get(MatrixAccount, numeric)
    if matrix is not None:
        external = str(matrix.external_id or "").strip()
        if external.isdigit():
            return int(external)
        if matrix.platform == platform or (platform == "wechat" and matrix.platform == "mini"):
            # extracted env mini may use appid as external_id; wechat publish needs WechatAccount.id
            if platform == "wechat" and external:
                wechat = db.scalar(select(WechatAccount).where(WechatAccount.app_id == external))
                if wechat is not None:
                    return wechat.id
            raise RuntimeError(f"矩阵账户 {matrix.id} 缺少平台侧账号 ID，请先从现有平台提取")
        raise RuntimeError(f"矩阵账户 {matrix.id} 与平台 {platform} 不匹配")
    return numeric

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


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?i)<br\s*/?>", "\n", html or "")
    text = re.sub(r"(?i)</p>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
    )
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _markdown_to_html(body: str) -> str:
    parts = [p.strip() for p in re.split(r"\n{2,}", body or "") if p.strip()]
    if not parts:
        return ""
    return "".join(f"<p>{p.replace(chr(10), '<br/>')}</p>" for p in parts)


def _extract_image_urls(content_html: str) -> list[str]:
    urls: list[str] = []
    for match in re.finditer(r"(?i)<img[^>]+src=[\"']([^\"']+)[\"']", content_html or ""):
        src = match.group(1).strip()
        if src and src not in urls and not src.startswith("data:"):
            urls.append(src)
    return urls


def _publish_wechat(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    """Create WeChat draft, submit to WeChat, then freepublish for the chosen account."""
    account_id = resolve_native_account_id(db, "wechat", target.account_ref)
    account = db.get(WechatAccount, account_id)
    if account is None:
        raise RuntimeError("公众号不存在")
    user = db.get(User, job.user_id)
    if user is None:
        raise RuntimeError("统发任务创建者不存在")

    content_html = (job.body_html or "").strip() or _markdown_to_html(job.body_markdown or "")
    media_sources = [str(item).strip() for item in (job.media_urls or []) if str(item).strip()]
    html_sources = [u for u in _extract_image_urls(content_html) if u not in media_sources]
    sources = media_sources + html_sources
    if not sources:
        raise RuntimeError("公众号统发需要至少一张图片素材")

    from backend.app.services.wechat import drafts as draft_service
    from backend.app.services.wechat.errors import WechatError
    from backend.app.services.wechat.materials import upload_material, upload_material_from_url

    thumb_media_id = ""
    wx_by_source: dict[str, str] = {}
    uploaded_media_ids: list[str] = []
    for index, source in enumerate(sources):
        local = _local_file_for_url(source)
        if local and Path(local).exists():
            content = Path(local).read_bytes()
            filename = Path(local).name or f"unified-{index}.jpg"
            material = upload_material(
                db,
                account,
                user,
                filename=filename,
                content=content,
                usage="cover" if index == 0 else "content",
                media_type="image",
            )
        else:
            material = upload_material_from_url(
                db,
                account,
                user,
                url=source,
                usage="cover" if index == 0 else "content",
            )
        if material.media_id:
            uploaded_media_ids.append(material.media_id)
            if not thumb_media_id:
                thumb_media_id = material.media_id
        if material.wx_url:
            wx_by_source[source] = material.wx_url
            if not thumb_media_id and material.media_id:
                thumb_media_id = material.media_id

    if not thumb_media_id:
        raise RuntimeError("公众号统发封面素材上传失败，未获得 thumb_media_id")

    for source, wx_url in wx_by_source.items():
        if source and wx_url and source in content_html:
            content_html = content_html.replace(source, wx_url)
    extra_imgs = [u for u in wx_by_source.values() if u and u not in content_html]
    if extra_imgs:
        content_html = (content_html or "") + "".join(f'<p><img src="{u}" /></p>' for u in extra_imgs)

    title = (job.title or "").strip() or "统发图文"
    digest = _html_to_text(content_html or job.body_markdown or "")[:120]
    if not content_html:
        raise RuntimeError("公众号统发正文为空")

    article = {
        "title": title[:64],
        "digest": digest,
        "content_html": content_html,
        "thumb_media_id": thumb_media_id,
        "need_open_comment": True,
        "image_urls": list(wx_by_source.values()),
    }
    try:
        draft = draft_service.create_draft(
            db,
            account,
            user,
            article_type="news",
            articles=[article],
            submit=True,
        )
    except WechatError as exc:
        raise RuntimeError(f"公众号草稿提交失败: {exc.message}") from exc

    try:
        record = draft_service.publish_draft(db, account, draft)
    except WechatError as exc:
        raise RuntimeError(f"公众号发布失败: {exc.message}") from exc

    return f"wechat_publish:{record.publish_id or draft.media_id or draft.id}"


def _publish_xhs(db: Session, job: UnifiedPublishJob, target: UnifiedPublishTarget) -> str:
    account_id = resolve_native_account_id(db, "xhs", target.account_ref)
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
    account_id = resolve_native_account_id(db, "weibo", target.account_ref)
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
    account_id = resolve_native_account_id(db, "douyin", target.account_ref)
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
