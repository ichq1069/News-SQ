from __future__ import annotations

import json as _json
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from loguru import logger
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.api_log_middleware import ApiLogMiddleware, flush_api_logs, start_api_log_pruner
from backend.app.gzip_middleware import SelectiveGZipMiddleware
from backend.app.security_headers import SecurityHeadersMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.api import accounts, ai, app_router, auth, auto_tasks, drafts, files, keyword_collect, keyword_groups, login_sessions, model_configs, notes, notifications, publish, quick_save, r2_browser, tags, tasks
from backend.app.api.platforms import registry
from backend.app.api.platforms.xhs import analytics, crawl, creator, monitoring, pc
from backend.app.api.platforms.douyin import accounts as douyin_accounts
from backend.app.api.platforms.douyin import analytics as douyin_analytics
from backend.app.api.platforms.douyin import crawl as douyin_crawl
from backend.app.api.platforms.douyin import login as douyin_login
from backend.app.api.platforms.douyin import search as douyin_search
from backend.app.api.platforms.weibo import browser_login as weibo_browser_login
from backend.app.api.platforms.weibo import collector as weibo_collector
from backend.app.api.platforms.weibo import publisher as weibo_publisher
from backend.app.api.platforms.ins import router as ins_router
from backend.app.api.platforms.x import router as x_router
from backend.app.api import admin, app_analytics, app_releases, blogger, api_logs, app_logs, client_metrics, hub, matrix, media_proxy, openapi, ops_status, public_admin, public_api, stb_admin, telegram_sync, trash, unified_publish, wechat, yike_sync
from backend.app.qtb.admin import router as qtb_router
from backend.app.qtb.stb.router import router as qtb_stb_router
from backend.app.qtb.stb.fusion_api import router as qtb_stb_fusion_router
from backend.app.api.wechat import album_router, audience_router, broken_router, mini_notice_router, mini_ops_router, mini_router, notify_router, stats_router, title_ab_router
from backend.app.core.config import get_settings
from backend.app.core.database import init_db
from backend.app.core.net import prefer_ipv4
from backend.app.services.scheduler_service import run_due_auto_tasks, shutdown_due_publish_scheduler, start_due_publish_scheduler
from backend.app.services.wechat.drafts import shutdown_draft_schedule_scheduler, start_draft_schedule_scheduler
from backend.app.services.wechat.mini_ops import (
    shutdown_segment_ops_scheduler,
    start_segment_ops_scheduler,
)
from backend.app.services.wechat.broken_images import (
    shutdown_broken_image_scheduler,
    start_broken_image_scheduler,
)
from backend.app.services.wechat.daily_stats import (
    shutdown_wechat_daily_report_scheduler,
    start_wechat_daily_report_scheduler,
)
from backend.app.services.stb_intermediate import shutdown_scheduler as shutdown_stb_intermediate_scheduler
from backend.app.services.stb_intermediate import start_scheduler as start_stb_intermediate_scheduler
from backend.app.services.cloud_poller import shutdown_cloud_poller, start_cloud_poller
from backend.app.services.keyword_collect_service import start_keyword_collect_poller
from backend.app.services.author_autotrack_service import (
    shutdown_author_autotrack_scheduler,
    start_author_autotrack_scheduler,
)
from backend.app.services.download_scheduler import shutdown_download_scheduler, start_download_scheduler
from backend.app.services.unified.sync import shutdown_unified_sync_scheduler, start_unified_sync_scheduler
from backend.app.api.quick_save import shutdown_quick_save_worker, start_quick_save_worker
from backend.app.services.x_crawl_service import shutdown_x_job_watchdog, start_x_job_watchdog
from backend.app.services.ins_crawl_service import shutdown_ins_job_watchdog, start_ins_job_watchdog
from backend.app.services.telegram_sync import shutdown_telegram_backlog_scheduler, start_telegram_backlog_scheduler
from backend.app.services.telegram_ingest import shutdown_telegram_ingest_scheduler, start_telegram_ingest_scheduler
from backend.app.services.yike_sync import shutdown_yike_sweep_scheduler, start_yike_sweep_scheduler


def _raise_threadpool_limit(target: int = 160) -> None:
    try:
        import anyio.to_thread

        limiter = anyio.to_thread.current_default_thread_limiter()
        if limiter.total_tokens < target:
            limiter.total_tokens = target
            logger.info(f"API threadpool limit raised to {target}")
    except Exception as exc:
        logger.warning(f"raise threadpool limit failed: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    prefer_ipv4()
    _raise_threadpool_limit()
    init_db()
    try:
        from backend.app.core.database import SessionLocal
        from backend.app.services.wechat.drafts import recover_stale_drafts

        recovery_db = SessionLocal()
        try:
            recover_stale_drafts(recovery_db)
        finally:
            recovery_db.close()
    except Exception as exc:
        logger.warning(f"recover stale drafts failed: {exc}")
    settings = get_settings()
    background_jobs = bool(getattr(settings, "background_jobs_enabled", True))
    scheduler = None
    if settings.scheduler_enabled:
        scheduler = start_due_publish_scheduler(settings.scheduler_interval_seconds)
    cloud_poller = None
    keyword_poller = None
    autotrack_poller = None
    download_stop = None
    unified_sync_poller = None
    x_watchdog_stop = None
    ins_watchdog_stop = None
    api_log_stop = None
    draft_schedule_stop = None
    stb_intermediate_scheduler = None
    telegram_backlog_scheduler = None
    telegram_ingest_thread = None
    yike_sweep_scheduler = None
    segment_ops_stop = None
    broken_scan_stop = None
    wechat_daily_scheduler = None
    if background_jobs:
        cloud_poller = start_cloud_poller()
        keyword_poller = start_keyword_collect_poller()
        autotrack_poller = start_author_autotrack_scheduler()
        download_stop = start_download_scheduler()
        unified_sync_poller = start_unified_sync_scheduler()
        x_watchdog_stop = start_x_job_watchdog()
        ins_watchdog_stop = start_ins_job_watchdog()
        start_quick_save_worker()
        api_log_stop = start_api_log_pruner()
        draft_schedule_stop = start_draft_schedule_scheduler(60)
        stb_intermediate_scheduler = start_stb_intermediate_scheduler()
        telegram_backlog_scheduler = start_telegram_backlog_scheduler()
        telegram_ingest_thread = start_telegram_ingest_scheduler()
        yike_sweep_scheduler = start_yike_sweep_scheduler()
        segment_ops_stop = start_segment_ops_scheduler(60)
        broken_scan_stop = start_broken_image_scheduler()
        wechat_daily_scheduler = start_wechat_daily_report_scheduler()
    app.state.scheduler = scheduler
    app.state.wechat_daily_scheduler = wechat_daily_scheduler
    app.state.cloud_poller = cloud_poller
    app.state.keyword_poller = keyword_poller
    app.state.autotrack_poller = autotrack_poller
    app.state.download_stop = download_stop
    app.state.unified_sync_poller = unified_sync_poller
    app.state.x_watchdog_stop = x_watchdog_stop
    app.state.ins_watchdog_stop = ins_watchdog_stop
    app.state.api_log_stop = api_log_stop
    app.state.draft_schedule_stop = draft_schedule_stop
    app.state.stb_intermediate_scheduler = stb_intermediate_scheduler
    app.state.telegram_backlog_scheduler = telegram_backlog_scheduler
    app.state.telegram_ingest_thread = telegram_ingest_thread
    app.state.yike_sweep_scheduler = yike_sweep_scheduler
    app.state.segment_ops_stop = segment_ops_stop
    app.state.broken_scan_stop = broken_scan_stop
    try:
        yield
    finally:
        shutdown_due_publish_scheduler(scheduler)
        if background_jobs:
            shutdown_cloud_poller(cloud_poller)
            shutdown_author_autotrack_scheduler(autotrack_poller)
            shutdown_download_scheduler(download_stop)
            shutdown_unified_sync_scheduler(unified_sync_poller)
            shutdown_x_job_watchdog(x_watchdog_stop)
            shutdown_ins_job_watchdog(ins_watchdog_stop)
            shutdown_quick_save_worker()
            shutdown_draft_schedule_scheduler(draft_schedule_stop)
            shutdown_stb_intermediate_scheduler(stb_intermediate_scheduler)
            shutdown_telegram_backlog_scheduler(telegram_backlog_scheduler)
            shutdown_telegram_ingest_scheduler()
            shutdown_yike_sweep_scheduler(yike_sweep_scheduler)
            shutdown_segment_ops_scheduler(segment_ops_stop)
            shutdown_broken_image_scheduler(broken_scan_stop)
            shutdown_wechat_daily_report_scheduler(wechat_daily_scheduler)
        if api_log_stop is not None:
            api_log_stop.set()
        flush_api_logs(2.0)
        if keyword_poller is not None and keyword_poller.running:
            keyword_poller.shutdown(wait=False)


class FormToJSONMiddleware:
    """Rewrite urlencoded form bodies as JSON for dict-body endpoints (legacy STB frontend)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {k: v for k, v in scope.get("headers", [])}
            content_type = headers.get(b"content-type", b"").decode("latin-1")
            if content_type.startswith("application/x-www-form-urlencoded") and scope.get("method") in ("POST", "PUT", "PATCH", "DELETE"):
                body = b""
                more = True
                while more:
                    message = await receive()
                    body += message.get("body", b"")
                    more = message.get("more_body", False)
                try:
                    data = dict(parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True))
                except Exception:
                    data = {}
                new_body = _json.dumps(data, ensure_ascii=False).encode("utf-8")
                scope = dict(scope)
                scope["headers"] = [
                    (k, (b"application/json" if k == b"content-type" else v))
                    for k, v in scope.get("headers", [])
                ]

                async def rewritten_receive():
                    return {"type": "http.request", "body": new_body, "more_body": False}

                receive = rewritten_receive
        await self.app(scope, receive, send)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.api_title,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_api_docs else None,
        redoc_url="/redoc" if settings.enable_api_docs else None,
        openapi_url="/openapi.json" if settings.enable_api_docs else None,
    )

    origins = [origin.strip() for origin in settings.backend_cors_origins.split(",") if origin.strip()]
    app.add_middleware(ApiLogMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=1024)
    app.add_middleware(FormToJSONMiddleware)

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "service": "sq-hub"}

    app.include_router(registry.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(app_router.router, prefix="/api")
    app.include_router(public_api.router, prefix="/api")
    app.include_router(public_admin.router, prefix="/api")
    app.include_router(openapi.router, prefix="/api")
    app.include_router(openapi.admin_router, prefix="/api")
    app.include_router(accounts.router, prefix="/api")
    app.include_router(media_proxy.router, prefix="/api")
    app.include_router(login_sessions.router, prefix="/api")
    app.include_router(notes.router, prefix="/api")
    app.include_router(trash.router, prefix="/api")
    app.include_router(hub.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(stb_admin.router, prefix="/api")
    app.include_router(qtb_router, prefix="/api")
    app.include_router(qtb_stb_router, prefix="/api")
    # 一代 STB 前端整套接入：在 /api/stb 下再挂一份，规避与 SQ 同名的
    # /api/auth/*、/api/admin/users/{id} 等路由冲突；仅运行时可用，不进 OpenAPI。
    app.include_router(qtb_stb_router, prefix="/api/stb", include_in_schema=False)
    app.include_router(qtb_stb_fusion_router, prefix="/api")
    app.include_router(files.router, prefix="/api")
    app.include_router(r2_browser.router, prefix="/api")
    app.include_router(drafts.router, prefix="/api")
    app.include_router(ai.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(model_configs.router, prefix="/api")
    app.include_router(tags.router, prefix="/api")
    app.include_router(notifications.router, prefix="/api")
    app.include_router(keyword_groups.router, prefix="/api")
    app.include_router(publish.router, prefix="/api")
    app.include_router(analytics.router, prefix="/api")
    app.include_router(wechat.router, prefix="/api")
    app.include_router(album_router.router, prefix="/api")
    app.include_router(mini_router.router, prefix="/api")
    app.include_router(mini_notice_router.router, prefix="/api")
    app.include_router(notify_router.router, prefix="/api")
    app.include_router(mini_ops_router.router, prefix="/api")
    app.include_router(broken_router.router, prefix="/api")
    app.include_router(audience_router.router, prefix="/api")
    app.include_router(stats_router.router, prefix="/api")
    app.include_router(title_ab_router.router, prefix="/api")
    app.include_router(pc.router, prefix="/api")
    app.include_router(creator.router, prefix="/api")
    app.include_router(crawl.router, prefix="/api")
    app.include_router(monitoring.router, prefix="/api")
    app.include_router(douyin_accounts.router, prefix="/api")
    app.include_router(douyin_login.router, prefix="/api")
    app.include_router(douyin_crawl.router, prefix="/api")
    app.include_router(douyin_search.router, prefix="/api")
    app.include_router(douyin_analytics.router, prefix="/api")
    app.include_router(weibo_collector.router, prefix="/api")
    app.include_router(weibo_browser_login.router, prefix="/api")
    app.include_router(weibo_publisher.router, prefix="/api")
    app.include_router(ins_router.router, prefix="/api")
    app.include_router(x_router.router, prefix="/api")
    app.include_router(auto_tasks.router, prefix="/api")
    app.include_router(keyword_collect.router, prefix="/api")
    app.include_router(quick_save.router, prefix="/api")
    app.include_router(blogger.router, prefix="/api")
    app.include_router(api_logs.router, prefix="/api")
    app.include_router(app_logs.router, prefix="/api")
    app.include_router(app_analytics.router, prefix="/api")
    app.include_router(app_releases.router, prefix="/api")
    app.include_router(telegram_sync.settings_router, prefix="/api")
    app.include_router(telegram_sync.router, prefix="/api")
    app.include_router(yike_sync.settings_router, prefix="/api")
    app.include_router(yike_sync.router, prefix="/api")
    app.include_router(matrix.router, prefix="/api")
    app.include_router(ops_status.router, prefix="/api")
    app.include_router(client_metrics.router, prefix="/api")
    app.include_router(unified_publish.router, prefix="/api")

    # QTB / STB 上传文件静态托管（与原 Express /uploads 一致：长缓存 immutable）
    uploads_dir = Path(settings.qtb_uploads_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount(
        "/uploads",
        StaticFiles(directory=str(uploads_dir)),
        name="qtb-uploads",
    )

    # Serve pre-built frontend in production / Docker
    if settings.frontend_serve_static:
        frontend_dist = Path(settings.frontend_build_dir)
        if frontend_dist.is_dir():
            from starlette.responses import FileResponse
            from fastapi.responses import HTMLResponse

            def _frontend_version() -> str:
                try:
                    return str((frontend_dist / "index.html").stat().st_mtime_ns)
                except OSError:
                    return ""

            @app.get("/api/frontend-version")
            def frontend_version() -> dict[str, str]:
                return {"version": _frontend_version()}

            _clear_cache_html = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/><title>清除缓存</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0b1220;color:#e5e7eb;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif}.box{width:86%;max-width:420px;padding:28px 24px;border-radius:18px;background:#111827;text-align:center;box-shadow:0 12px 40px rgba(0,0,0,.35)}h1{font-size:20px;margin:0 0 10px}p{font-size:14px;line-height:1.6;color:#9ca3af;margin:0 0 8px}a{color:#60a5fa}</style></head>
<body><div class="box"><h1>正在清除缓存…</h1><p id="status">正在清理浏览器缓存并加载最新版本，请稍候。</p><p><a id="manual" href="/wechat/">如果没有自动跳转，点这里进入</a></p></div>
<script>
(async function(){
  var status = document.getElementById('status');
  try { if (navigator.serviceWorker && navigator.serviceWorker.getRegistrations) { var regs = await navigator.serviceWorker.getRegistrations(); await Promise.all(regs.map(function(r){ return r.unregister(); })); } } catch (e) {}
  try { if (window.caches && caches.keys) { var keys = await caches.keys(); await Promise.all(keys.map(function(k){ return caches.delete(k); })); } } catch (e) {}
  try { var keep = { spider_xhs_refresh_token: 1, spider_xhs_impersonation_token: 1 }; Object.keys(localStorage).forEach(function(k){ if (!keep[k]) localStorage.removeItem(k); }); if (window.sessionStorage) sessionStorage.clear(); } catch (e) {}
  var url = '/wechat/?_v=' + Date.now();
  var manual = document.getElementById('manual'); if (manual) manual.href = url;
  if (status) status.textContent = '缓存已清理，正在打开最新版本…';
  setTimeout(function(){ location.replace(url); }, 500);
})();
</script></body></html>"""

            @app.get("/wechat/clear-cache", response_class=HTMLResponse)
            def frontend_clear_cache() -> HTMLResponse:
                return HTMLResponse(
                    _clear_cache_html,
                    headers={
                        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                        "Pragma": "no-cache",
                    },
                )

            # Serve index.html for SPA client-side routing (non-API, non-file paths)
            @app.middleware("http")
            async def _spa_fallback(request, call_next):
                response = await call_next(request)
                path = request.url.path
                if (
                    response.status_code == 404
                    and not path.startswith("/api")
                    and "." not in path.split("/")[-1]
                ):
                    response = FileResponse(str(frontend_dist / "index.html"))
                # 带内容哈希的静态资源长缓存；HTML 强制不缓存，保证部署后手机浏览器拿到新版本。
                if path.startswith("/assets/"):
                    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                elif response.headers.get("content-type", "").startswith("text/html"):
                    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
                    response.headers["Pragma"] = "no-cache"
                    response.headers["Expires"] = "0"
                return response

            app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    # 最后注册安全头中间件，确保位于 SPA fallback / CORS 等外层，HTML 响应也带安全头。
    app.add_middleware(SecurityHeadersMiddleware)
    return app


app = create_app()
