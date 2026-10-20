from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.files import ALLOWED_UPLOAD_EXTENSIONS, _media_dir
from backend.app.api.platforms.weibo._common import load_account_cookie, owned_weibo_account
from backend.app.core.database import get_db
from backend.app.core.deps import get_current_user
from backend.app.core.time import shanghai_now
from backend.app.models import Task, User
from backend.app.platforms.weibo.loader import WeiboVendorImportError, load_apis

router = APIRouter(prefix="/platforms/weibo", tags=["weibo-publish"])

VISIBILITY_MAP = {"public": 0, "followers": 1, "self": 3}
POLL_INTERVAL_SECONDS = 2
MAX_POLL_ROUNDS = 60
IDENTITY_AUTH_ERROR = "user need identity authentication"

_OWNER_FILE_RE_TEMPLATE = r"^(?P<prefix>[a-z0-9]+-asset|xhs-upload)-u{uid}-[0-9a-f]{{8,}}(?P<ext>\.[a-z0-9]+)$"


class PublishImageRequest(BaseModel):
    account_id: int
    content: str = Field(min_length=1)
    image_file_names: list[str] = Field(min_length=1, max_length=15)
    topics: list[str] = Field(default_factory=list)
    visible: str = "public"


class PublishVideoRequest(BaseModel):
    account_id: int
    content: str = Field(min_length=1)
    video_file_name: str = Field(min_length=1)
    topics: list[str] = Field(default_factory=list)
    visible: str = "public"


class PublishError(RuntimeError):
    def __init__(self, message: str, *, kind: str = "publish_failed") -> None:
        super().__init__(message)
        self.kind = kind


def _visible_code(visible: str) -> int:
    if visible not in VISIBILITY_MAP:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的可见范围: {visible}（public/followers/self）",
        )
    return VISIBILITY_MAP[visible]


def _content_with_topics(content: str, topics: list[str]) -> str:
    result = content.strip()
    for topic in topics:
        cleaned = topic.strip().strip("#")
        if cleaned:
            result += f" #{cleaned}#"
    return result


def _resolve_media_bytes(file_name: str, current_user: User) -> bytes:
    pattern = re.compile(_OWNER_FILE_RE_TEMPLATE.format(uid=current_user.id))
    match = pattern.match(file_name or "")
    if not match:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"非法媒体文件名: {file_name}",
        )
    ext = match.group("ext").lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的文件格式: {ext}",
        )
    path = (_media_dir() / file_name).resolve()
    if not str(path).startswith(str(_media_dir().resolve())) or not path.is_file():
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail="媒体文件不存在")
    return path.read_bytes()


def _identity_error(message: str) -> PublishError:
    return PublishError(
        "微博返回需要身份认证（user need identity authentication）：请在微博完成身份认证后重试",
        kind="identity_authentication_required",
    )


def _check_update_result(res_json: dict, *, step: str) -> dict:
    if not isinstance(res_json, dict):
        raise PublishError(f"{step}: 接口返回异常")
    reason = str(res_json.get("reason") or res_json.get("error") or res_json.get("msg") or "")
    if IDENTITY_AUTH_ERROR in reason:
        raise _identity_error(reason)
    if res_json.get("ok") != 1:
        raise PublishError(f"{step} 失败: {reason or '接口拒绝'}")
    return res_json


def _extract_note_id(res_json: dict) -> str:
    data = res_json.get("data")
    if isinstance(data, dict):
        for key in ("idstr", "id", "mid"):
            if data.get(key):
                return str(data[key])
    for key in ("idstr", "id", "mid"):
        if res_json.get(key):
            return str(res_json[key])
    return ""


def _record_publish_task(
    db: Session,
    current_user: User,
    *,
    task_type: str,
    ok: bool,
    payload: dict,
    error_type: Optional[str] = None,
) -> int:
    now = shanghai_now()
    task = Task(
        user_id=current_user.id,
        platform="weibo",
        task_type=task_type,
        status="success" if ok else "failed",
        progress=100 if ok else 0,
        payload=payload,
        error_type=error_type,
        started_at=now,
        finished_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task.id


@router.post("/publish/image")
def publish_image(
    payload: PublishImageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_weibo_account(db, current_user, payload.account_id)
    cookie_str = load_account_cookie(db, account)
    visible = _visible_code(payload.visible)
    content = _content_with_topics(payload.content, payload.topics)

    try:
        WeiboApis, WeiboCreaterApis = load_apis()
    except WeiboVendorImportError as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    apis = WeiboCreaterApis()
    web_apis = WeiboApis()
    try:
        uid, nick = web_apis.get_self_info(cookie_str)
    except Exception as exc:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Cookie 无效或已过期: {exc}",
        ) from exc

    from backend.vendor.weibo_apis.weibo_creator_utils import get_post_image_headers
    from backend.vendor.weibo_apis.weibo_utils import trans_cookies

    cookies = trans_cookies(cookie_str)
    token = cookies.get("XSRF-TOKEN", "")
    pic_ids: list[dict] = []
    for file_name in payload.image_file_names:
        file_bytes = _resolve_media_bytes(file_name, current_user)
        try:
            res_json = apis.upload_image_file(uid, nick, file_bytes, cookie_str)
        except Exception as exc:
            raise PublishError(f"图片上传异常 ({file_name}): {exc}") from exc
        pid = ((res_json or {}).get("pic") or {}).get("pid")
        if not pid:
            message = str((res_json or {}).get("error") or (res_json or {}).get("msg") or res_json)
            if IDENTITY_AUTH_ERROR in message:
                raise _identity_error(message)
            raise PublishError(f"图片上传失败 ({file_name}): {message or '未返回图片标识'}")
        pic_ids.append({"type": "image/jpeg", "pid": pid})

    import requests

    data = {
        "content": content,
        "visible": visible,
        "vote": "",
        "media": "",
        "pic_id": json.dumps(pic_ids, ensure_ascii=False),
    }
    try:
        response = requests.post(
            "https://weibo.com/ajax/statuses/update",
            headers=get_post_image_headers(token),
            cookies=cookies,
            data=data,
            timeout=60,
        )
        res_json = response.json()
        _check_update_result(res_json, step="图文发布提交")
    except PublishError as exc:
        task_id = _record_publish_task(
            db, current_user, task_type="weibo_publish_image", ok=False,
            payload={"account_id": account.id, "content": content[:500], "images": len(pic_ids)},
            error_type=exc.kind,
        )
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"{exc} (task={task_id})") from exc

    note_id = _extract_note_id(res_json)
    task_id = _record_publish_task(
        db, current_user, task_type="weibo_publish_image", ok=True,
        payload={"account_id": account.id, "note_id": note_id, "images": len(pic_ids), "content": content[:500]},
    )
    return {"ok": True, "note_id": note_id, "task_id": task_id}


@router.post("/publish/video")
def publish_video(
    payload: PublishVideoRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = owned_weibo_account(db, current_user, payload.account_id)
    cookie_str = load_account_cookie(db, account)
    visible = _visible_code(payload.visible)
    content = _content_with_topics(payload.content, payload.topics)
    video_bytes = _resolve_media_bytes(payload.video_file_name, current_user)

    try:
        _WeiboApis, WeiboCreaterApis = load_apis()
    except WeiboVendorImportError as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    apis = WeiboCreaterApis()

    import requests
    from backend.vendor.weibo_apis.weibo_creator_utils import get_post_video_headers
    from backend.vendor.weibo_apis.weibo_utils import trans_cookies

    cookies = trans_cookies(cookie_str)
    steps: dict = {}
    try:
        init_json = apis.video_init(video_bytes, cookie_str)
        steps["init"] = {k: v for k, v in (init_json or {}).items() if k in ("upload_id", "media_id", "code", "error")}
        reason = str((init_json or {}).get("error") or (init_json or {}).get("reason") or "")
        if IDENTITY_AUTH_ERROR in reason:
            raise _identity_error(reason)
        upload_id = (init_json or {}).get("upload_id")
        media_id = (init_json or {}).get("media_id")
        auth = (init_json or {}).get("auth")
        if not upload_id or not media_id or not auth:
            raise PublishError(f"视频初始化失败: {reason or init_json}")

        upload_json = apis.upload_video_file(upload_id, media_id, video_bytes, auth, cookie_str)
        steps["upload"] = {k: v for k, v in (upload_json or {}).items() if k in ("code", "error", "retcode")}

        check_json = apis.video_check(upload_id, media_id, len(video_bytes), auth, cookie_str)
        steps["check"] = {k: v for k, v in (check_json or {}).items() if k in ("code", "error", "retcode", "status")}

        output_json: dict = {}
        for _round in range(MAX_POLL_ROUNDS):
            output_json = apis.video_output(media_id, cookie_str) or {}
            data = output_json.get("data") or {}
            if isinstance(data, dict) and data:
                break
            time.sleep(POLL_INTERVAL_SECONDS)
        else:
            raise PublishError(
                f"视频转码轮询超时（{MAX_POLL_ROUNDS} 次 × {POLL_INTERVAL_SECONDS}s）",
                kind="video_poll_timeout",
            )
        steps["output"] = {"ready": True, "keys": list((output_json.get("data") or {}).keys())[:5]}

        media = {
            "titles": [{"title": "", "default": "true"}],
            "covers": [{"url": ""}],
            "free_duration": {"start": 0, "end": 30},
            "type": "video",
            "media_id": media_id,
            "resource": {"video_down": 1},
            "homemade": {"channel_ids": [""], "type": 0},
            "approval_reprint": "1",
        }
        data = {
            "content": content,
            "visible": visible,
            "vote": "",
            "media": json.dumps(media, ensure_ascii=False),
        }
        response = requests.post(
            "https://weibo.com/ajax/statuses/update",
            headers=get_post_video_headers(len(video_bytes)),
            cookies=cookies,
            data=data,
            timeout=60,
        )
        res_json = response.json()
        _check_update_result(res_json, step="视频发布提交")
    except PublishError as exc:
        task_id = _record_publish_task(
            db, current_user, task_type="weibo_publish_video", ok=False,
            payload={"account_id": account.id, "content": content[:500], "steps": steps},
            error_type=exc.kind,
        )
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=f"{exc} (task={task_id})") from exc

    note_id = _extract_note_id(res_json)
    task_id = _record_publish_task(
        db, current_user, task_type="weibo_publish_video", ok=True,
        payload={"account_id": account.id, "note_id": note_id, "content": content[:500], "steps": steps},
    )
    return {"ok": True, "note_id": note_id, "task_id": task_id}
