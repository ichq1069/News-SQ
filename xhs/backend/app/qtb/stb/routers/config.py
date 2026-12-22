"""移植 server/src/routes/config.js —— 管理端站点配置读写。

已移植：
- POST   /api/admin/config                    读取配置
- PUT    /api/admin/config                    保存配置（含各项校验）
- PATCH  /api/admin/config/default-source     切换默认存储源
- GET    /api/admin/notion-config             Notion 配置（token 脱敏）
- PUT    /api/admin/notion-config             保存 Notion 配置
- GET    /api/admin/proxy-config              读取代理配置
- PUT    /api/admin/proxy-config              保存代理配置
- POST   /api/admin/storage/test              存储源连接测试（仅本地）

未移植（返回 501）：Google 相册接入三项、水印图上传、代理连通测试、
云端存储连通性测试（依赖外部服务 / 代理服务控制器）。
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, Request, UploadFile

from backend.app.qtb.stb.auth import resolve_user_for_request
from backend.app.qtb.stb.crypto import encrypt_secret
from backend.app.qtb.stb.db import get_collection
from backend.app.qtb.stb.domain import normalize_host

router = APIRouter()
logger = logging.getLogger(__name__)

SOURCE_TYPES = ["local", "oss", "cos", "r2", "s3", "qiniu", "upyun", "sftp",
                "ftp", "webdav", "telegram", "github", "b2"]

STORAGE_REQUIRED = {
    "local": [],
    "oss": ["accessKeyId", "accessKeySecret", "bucket"],
    "cos": ["secretId", "secretKey", "bucket", "region"],
    "s3": ["accessKeyId", "secretAccessKey", "bucket"],
    "r2": ["accountId", "accessKeyId", "secretAccessKey", "bucket"],
    "qiniu": ["accessKey", "secretKey", "bucket"],
    "upyun": ["service", "operator", "password"],
    "sftp": ["host", "username"],
    "ftp": ["host", "username"],
    "webdav": ["url"],
    "telegram": ["botToken", "chatId"],
    "github": ["token", "owner", "repo"],
    "b2": ["keyID", "applicationKey", "bucket", "publicBase"],
}

THUMBNAIL_RANGES = {
    "smallWidth": (64, 640),
    "selectWidth": (96, 640),
    "listWidth": (96, 1280),
    "coverWidth": (96, 1600),
    "detailWidth": (160, 1920),
    "largeWidth": (320, 1920),
    "quality": (50, 85),
}

DEFAULT_PARSE_RULES = [{
    "id": "rule_xhs_builtin",
    "name": "小红书（专用接口）",
    "pattern": "xiaohongshu.com,xhslink",
    "type": "jxapi",
    "endpoint": os.getenv("XHS_PARSE_API") or "https://jxapi.wo58.cn/xhs",
    "username": "",
    "password": "",
    "enabled": True,
}]

SITE_FIELDS = ["title", "url", "description", "keywords", "icp", "register",
               "inviteCodeRequired", "gallery", "anonymousUpload", "api",
               "albumDomain", "albumDomains"]


def _now():
    return datetime.now(timezone.utc)


def _admin(request: Request, authorization, service_token) -> dict:
    user = resolve_user_for_request(authorization, service_token, str(request.url.path))
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="无权限")
    return user


def _config_coll():
    return get_collection("configs")


def _plain(doc: dict) -> dict:
    out = {}
    for k, v in doc.items():
        if k in ("_id", "__v"):
            continue
        out[k] = v
    return out


def _default_smtp_templates() -> dict:
    return {}


def _iso(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value


@router.post("/admin/config")
def read_config(request: Request, authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    coll = _config_coll()
    config = coll.find_one()
    if not config:
        config = {}
    data = _plain(config)
    data.pop("googlePhotos", None)
    parse = data.get("parse") or {}
    rules = parse.get("rules")
    if not isinstance(rules, list) or len(rules) == 0:
        parse = {**parse, "rules": [dict(r) for r in DEFAULT_PARSE_RULES]}
    data["parse"] = parse
    data["smtpDefaults"] = _default_smtp_templates()
    return _jsonable(data)


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


_B2_IMAGE_URL_FIELDS = ("url", "thumb", "originalUrl", "filePath", "originalPath")


def _normalize_b2_cdn(storage: dict) -> dict:
    """归一化 B2 源的 CDN 线路，并返回 {sourceId: 生效 publicBase}。"""
    bases_by_id = {}
    sources = storage.get("sources") if isinstance(storage, dict) else None
    if not isinstance(sources, list):
        return bases_by_id
    for source in sources:
        if not isinstance(source, dict) or source.get("type") != "b2":
            continue
        b2 = source.get("b2")
        if not isinstance(b2, dict):
            continue
        cdn_bases = b2.get("cdnBases")
        if isinstance(cdn_bases, dict):
            clean = {}
            for key, value in cdn_bases.items():
                base = str(value or "").strip().rstrip("/")
                if base:
                    clean[str(key)] = base
            b2["cdnBases"] = clean
            provider = str(b2.get("cdnProvider") or "").strip()
            if provider and clean.get(provider):
                b2["publicBase"] = clean[provider]
        b2["publicBase"] = str(b2.get("publicBase") or "").strip().rstrip("/")
        bases_by_id[str(source.get("id") or "")] = b2["publicBase"]
    return bases_by_id


def _rewrite_image_base(old_base: str, new_base: str) -> int:
    old_prefix = str(old_base or "").strip().rstrip("/")
    new_prefix = str(new_base or "").strip().rstrip("/")
    if not old_prefix or not new_prefix or old_prefix == new_prefix:
        return 0
    old_prefix += "/"
    new_prefix += "/"
    from pymongo import UpdateOne
    coll = get_collection("images")
    projection = {"_id": 1, **{field: 1 for field in _B2_IMAGE_URL_FIELDS}}
    ops = []
    for doc in coll.find({}, projection):
        updates = {}
        for field in _B2_IMAGE_URL_FIELDS:
            value = doc.get(field)
            if isinstance(value, str) and value.startswith(old_prefix):
                updates[field] = new_prefix + value[len(old_prefix):]
        if updates:
            ops.append(UpdateOne({"_id": doc["_id"]}, {"$set": updates}))
    modified = 0
    for start in range(0, len(ops), 500):
        result = coll.bulk_write(ops[start:start + 500], ordered=False)
        modified += result.modified_count
    return modified


def _validate_storage_sources(storage: dict) -> Optional[str]:
    sources = storage.get("sources")
    if not isinstance(sources, list) or len(sources) == 0:
        return "至少需要配置一个存储源"
    names = set()
    for source in sources:
        if not source or not source.get("name") or not source.get("type"):
            return "存储源的名称与类型不能为空"
        stype = source["type"]
        if stype != "notion" and stype not in SOURCE_TYPES:
            return f"存储源类型不受支持：{stype}"
        if source["name"] in names:
            return f"存储源名称重复：{source['name']}"
        names.add(source["name"])
        required = STORAGE_REQUIRED.get(stype, [])
        cfg = source.get(stype) or {}
        missing = [k for k in required if cfg.get(k) in (None, "")]
        if missing:
            return f"存储源「{source['name']}」缺少必填项：{'、'.join(missing)}"
    enabled = [s for s in sources if s.get("enabled")]
    if len(enabled) == 0:
        return "至少需要启用一个存储源"
    default_id = storage.get("defaultSourceId")
    default_source = next((s for s in sources if s.get("id") == default_id and s.get("enabled")), None)
    if not default_source:
        return "默认存储源必须指向一个启用中的存储源"
    if default_source.get("type") == "notion":
        return "默认存储源类型已下线，请切换为其他存储源"
    return ""


def _validate_parse_rules(rules) -> Optional[str]:
    if not isinstance(rules, list):
        return "解析规则须为数组"
    ids = set()
    for rule in rules:
        if not rule or not rule.get("name") or not rule.get("pattern") or not rule.get("endpoint"):
            return "解析规则的名称、匹配域名、地址不能为空"
        if rule.get("type") not in ("ichq", "jxapi"):
            return f"解析规则「{rule.get('name')}」类型无效，仅支持 ichq / jxapi"
        ep = str(rule.get("endpoint"))
        if not (ep.startswith("http://") or ep.startswith("https://")):
            return f"解析规则「{rule.get('name')}」地址须为 http:// 或 https:// 链接"
        rid = rule.get("id")
        if rid and rid in ids:
            return f"解析规则 id 重复：{rid}"
        if rid:
            ids.add(rid)
    return ""


@router.put("/admin/config")
def save_config(request: Request, body: dict,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = dict(body or {})
    coll = _config_coll()
    existing = coll.find_one()
    switched_images = 0

    if "storage" in body and body["storage"] is not None:
        new_b2_bases = _normalize_b2_cdn(body["storage"])
        err = _validate_storage_sources(body["storage"])
        if err:
            raise HTTPException(status_code=400, detail=err)
        storage = body["storage"]
        default_source = next((s for s in storage.get("sources", [])
                               if s.get("id") == storage.get("defaultSourceId")), None)
        if default_source:
            storage["type"] = default_source.get("type")
            if default_source.get(default_source.get("type")) is not None:
                storage[default_source["type"]] = default_source[default_source["type"]]
        old_storage = (existing or {}).get("storage") or {}
        old_b2_bases = {}
        if isinstance(old_storage, dict):
            for old_source in old_storage.get("sources") or []:
                if isinstance(old_source, dict) and old_source.get("type") == "b2":
                    old_b2_bases[str(old_source.get("id") or "")] = str(((old_source.get("b2") or {}).get("publicBase")) or "").strip().rstrip("/")
        for source_id, new_base in new_b2_bases.items():
            old_base = old_b2_bases.get(source_id, "")
            if old_base and new_base and old_base != new_base:
                try:
                    switched_images += _rewrite_image_base(old_base, new_base)
                except Exception as exc:
                    logger.warning("切换 B2 CDN 图片 URL 失败(%s): %s", source_id, exc)

    if body.get("parse") and body["parse"].get("rules") is not None:
        err = _validate_parse_rules(body["parse"]["rules"])
        if err:
            raise HTTPException(status_code=400, detail=err)

    site = body.get("site")
    if isinstance(site, dict) and site.get("albumDomain") is not None:
        host = normalize_host(site["albumDomain"])
        if host is None:
            raise HTTPException(status_code=400, detail="相册主域名格式不正确，例如 mpic.dhso.top")
        site["albumDomain"] = host
    if isinstance(site, dict) and site.get("albumDomains") is not None:
        if not isinstance(site["albumDomains"], list):
            raise HTTPException(status_code=400, detail="附加相册域名需为数组")
        domains = []
        for item in site["albumDomains"]:
            host = normalize_host(item)
            if host is None:
                raise HTTPException(status_code=400, detail="附加相册域名格式不正确，例如 stb.wo58.cn")
            if host and host not in domains:
                domains.append(host)
        site["albumDomains"] = domains

    upload = body.get("upload")
    if isinstance(upload, dict):
        if upload.get("phashThreshold") is not None:
            t = upload["phashThreshold"]
            if not isinstance(t, int) or isinstance(t, bool) or t < 0 or t > 64:
                raise HTTPException(status_code=400, detail="判重阈值需为 0-64 的整数")
        if "dedupEnabled" in upload and not isinstance(upload["dedupEnabled"], bool):
            raise HTTPException(status_code=400, detail="感知去重开关取值无效")

    thumbnail = body.get("thumbnail")
    if isinstance(thumbnail, dict):
        for key, (mn, mx) in THUMBNAIL_RANGES.items():
            if thumbnail.get(key) is None:
                continue
            try:
                value = int(thumbnail[key])
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"缩略图 {key} 需为 {mn}-{mx} 的整数")
            if value < mn or value > mx:
                raise HTTPException(status_code=400, detail=f"缩略图 {key} 需为 {mn}-{mx} 的整数")
            thumbnail[key] = value
        if "enabled" in thumbnail and not isinstance(thumbnail["enabled"], bool):
            raise HTTPException(status_code=400, detail="缩略图开关取值无效")

    registration = body.get("registration")
    if isinstance(registration, dict):
        mode = registration.get("mode")
        if mode is not None and mode not in ("direct", "verify_code", "invite_code"):
            raise HTTPException(status_code=400, detail="注册方式仅支持 直接注册 / 邮箱验证码 / 邀请码")
        legacy_register = registration.get("enabled") is not False
        legacy_invite = mode == "invite_code"
        if isinstance(body.get("site"), dict):
            body["site"]["register"] = legacy_register
            body["site"]["inviteCodeRequired"] = legacy_invite
        else:
            body["site.register"] = legacy_register
            body["site.inviteCodeRequired"] = legacy_invite
    elif isinstance(site, dict) and (site.get("register") is not None or site.get("inviteCodeRequired") is not None):
        reg = {**(registration if isinstance(registration, dict) else {})}
        reg["enabled"] = site.get("register") is not False
        if site.get("inviteCodeRequired") is not None:
            reg["mode"] = "invite_code" if site["inviteCodeRequired"] else "verify_code"
        body["registration"] = reg

    set_fields = dict(body)
    if existing:
        coll.update_one({"_id": existing["_id"]}, {"$set": set_fields})
    else:
        set_fields["createdAt"] = _now()
        coll.insert_one(set_fields)
    return {"message": "站点配置保存成功", "switchedImages": switched_images}


@router.patch("/admin/config/default-source")
def set_default_source(request: Request, body: dict | None = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    user = _admin(request, authorization, x_stb_service_token)
    body = body or {}
    source_id = body.get("sourceId")
    apply_to_self = body.get("applyToSelf")
    coll = _config_coll()
    config = coll.find_one()
    sources = (((config or {}).get("storage") or {}).get("sources")) or []
    source = next((s for s in sources if s.get("id") == source_id and s.get("enabled")), None)
    if not source:
        raise HTTPException(status_code=400, detail="目标存储源不存在或未启用")
    if source.get("type") == "notion":
        raise HTTPException(status_code=400, detail="该存储源类型已下线，请切换为其他存储源")
    storage = dict((config or {}).get("storage") or {})
    storage["defaultSourceId"] = source.get("id")
    storage["type"] = source.get("type")
    if isinstance(source.get(source.get("type")), dict):
        storage[source["type"]] = source[source["type"]]
    coll.update_one({"_id": config["_id"]}, {"$set": {"storage": storage}})

    self_detached = False
    if apply_to_self and user.get("storageGroupId"):
        get_collection("users").update_one({"_id": user["_id"]}, {"$set": {"storageGroupId": None}})
        self_detached = True
    return {"message": "默认存储源已切换",
            "source": {"id": source.get("id"), "name": source.get("name"), "type": source.get("type")},
            "selfDetached": self_detached}


def _mask_token(token: str) -> str:
    if not token:
        return ""
    if len(token) <= 8:
        return "****"
    return f"{token[:4]}****{token[-4:]}"


@router.get("/admin/notion-config")
def get_notion_config(request: Request, authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    config = _config_coll().find_one() or {}
    notion = config.get("notion") or {}
    return {
        "enabled": bool(notion.get("enabled")),
        "databaseId": notion.get("databaseId") or "",
        "tokenMasked": _mask_token(notion.get("token") or ""),
        "hasToken": bool(notion.get("token")),
        "lastCheckAt": _iso(notion.get("lastCheckAt")),
        "lastCheckOk": notion.get("lastCheckOk"),
        "lastCheckError": notion.get("lastCheckError") or "",
    }


@router.put("/admin/notion-config")
def save_notion_config(request: Request, body: dict | None = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    set_fields = {}
    if "enabled" in body:
        set_fields["notion.enabled"] = bool(body["enabled"])
    token = body.get("token")
    if token is not None:
        trimmed = str(token).strip()
        if trimmed:
            set_fields["notion.token"] = trimmed
            set_fields["notion.lastCheckOk"] = None
            set_fields["notion.lastCheckError"] = ""
            set_fields["notion.lastCheckAt"] = None
    database_id = body.get("databaseId")
    if database_id is not None:
        trimmed = str(database_id).strip()
        if trimmed:
            set_fields["notion.databaseId"] = trimmed
            set_fields["notion.lastCheckOk"] = None
            set_fields["notion.lastCheckError"] = ""
            set_fields["notion.lastCheckAt"] = None
    if not set_fields:
        raise HTTPException(status_code=400, detail="没有可保存的配置项")
    _upsert_config(set_fields)
    return {"message": "Notion 配置已保存，请测试连接"}


def _upsert_config(set_fields: dict):
    coll = _config_coll()
    existing = coll.find_one()
    if existing:
        coll.update_one({"_id": existing["_id"]}, {"$set": set_fields})
    else:
        coll.insert_one(set_fields)


@router.get("/admin/proxy-config")
def get_proxy_config(request: Request, authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    config = _config_coll().find_one() or {}
    return {"proxy": _jsonable(config.get("proxy"))}


@router.put("/admin/proxy-config")
def save_proxy_config(request: Request, body: dict | None = None,
                      authorization: str | None = Header(None),
                      x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    trimmed_url = str(body.get("subscribeUrl") or "").strip()
    if trimmed_url and not (trimmed_url.startswith("http://") or trimmed_url.startswith("https://")):
        raise HTTPException(status_code=400, detail="订阅地址须为 http:// 或 https:// 链接")
    next_proxy = {
        "enabled": body.get("enabled") is not False,
        "subscribeUrl": trimmed_url,
        "fallbackDirect": bool(body.get("fallbackDirect")),
        "localAddress": body.get("localAddress") or "http://proxy:7890",
    }
    _upsert_config({"proxy": next_proxy})
    return {"message": "代理配置已保存"}


def _test_local_storage(cfg: dict) -> str:
    upload_path = "uploads" + (cfg.get("path") or "/")
    root = Path(os.getenv("QTB_UPLOADS_ROOT", "/workspace"))
    dir_path = root / upload_path.lstrip("/")
    dir_path.mkdir(parents=True, exist_ok=True)
    test_file = dir_path / f"stb-test-{int(datetime.now().timestamp() * 1000)}.txt"
    content = f"stb-test-{int(datetime.now().timestamp() * 1000)}"
    test_file.write_text(content, encoding="utf-8")
    read_back = test_file.read_text(encoding="utf-8")
    test_file.unlink(missing_ok=True)
    if read_back != content:
        raise HTTPException(status_code=500, detail="测试文件读回内容不一致")
    return f"本地目录可读写（{dir_path}）"


@router.post("/admin/storage/test")
def storage_test(request: Request, body: dict | None = None,
                 authorization: str | None = Header(None),
                 x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    source = body.get("source")
    if not source or not source.get("type"):
        raise HTTPException(status_code=400, detail="缺少存储源或类型")
    stype = source["type"]
    required = STORAGE_REQUIRED.get(stype)
    if required is None:
        raise HTTPException(status_code=400, detail=f"不支持测试的存储类型：{stype}")
    cfg = source.get(stype) or {}
    missing = [k for k in required if cfg.get(k) in (None, "")]
    if missing:
        raise HTTPException(status_code=400, detail=f"存储源缺少必填项：{'、'.join(missing)}")
    if stype == "b2":
        from backend.app.qtb.stb.b2storage import native_test_connection, test_connection
        try:
            message = test_connection(cfg)
        except Exception as s3_error:
            try:
                native_test_connection(cfg)
            except Exception as native_error:
                raise HTTPException(
                    status_code=400,
                    detail=f"S3 接口失败：{s3_error}；native 授权也失败：{native_error}",
                )
            raise HTTPException(
                status_code=400,
                detail="密钥有效，但该密钥不支持 S3 兼容接口"
                       "（主应用密钥限制），请在「B2 工具」中用主密钥一键创建桶级密钥",
            )
        return {"success": True, "message": message}
    message = _test_local_storage(cfg)
    return {"success": True, "message": message}


@router.post("/admin/storage/b2/tools")
def storage_b2_tools(request: Request, body: dict | None = None,
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    """B2 管理工具：用主密钥创建桶级密钥 / 设桶公开 / native 授权测试。

    主密钥仅随本次请求使用，不写入任何配置。
    """
    _admin(request, authorization, x_stb_service_token)
    body = body or {}
    action = str(body.get("action") or "").strip()
    master_key_id = str(body.get("masterKeyId") or "").strip()
    master_key = str(body.get("masterKey") or "").strip()
    bucket = str(body.get("bucket") or "").strip()
    if not master_key_id or not master_key or not bucket:
        raise HTTPException(status_code=400, detail="masterKeyId、masterKey、bucket 均不能为空")
    from backend.app.qtb.stb import b2storage
    try:
        if action == "create-key":
            data = b2storage.native_create_bucket_key(
                master_key_id, master_key, bucket,
                str(body.get("keyName") or "qtb-s3").strip() or "qtb-s3")
            return {"success": True, "key": data}
        if action == "set-public":
            return {"success": True, "message": b2storage.native_set_bucket_public(
                master_key_id, master_key, bucket)}
        if action == "test-native":
            return {"success": True, "message": b2storage.native_test_connection(
                {"keyID": master_key_id, "applicationKey": master_key, "bucket": bucket})}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        message = str(error)
        if "unauthorized" in message.lower() or "401" in message:
            detail = "主密钥无效或已被删除（bad_auth_token）"
        elif "signature" in message.lower():
            detail = "主密钥校验失败（SignatureDoesNotMatch），请检查是否复制完整"
        else:
            detail = f"B2 操作失败：{message}"
        raise HTTPException(status_code=400, detail=detail)
    raise HTTPException(status_code=400, detail="不支持的操作，可选 create-key / set-public / test-native")


_NOT_PORTED = "QTB 暂未移植该端点（依赖外部 SDK / 无头浏览器 / 代理控制器）"


@router.post("/admin/notion/test")
def notion_test(request: Request, body: dict | None = None,
                authorization: str | None = Header(None),
                x_stb_service_token: str | None = Header(None)):
    import httpx

    from backend.app.qtb.stb.notion import notion_fetch

    _admin(request, authorization, x_stb_service_token)
    config = _config_coll().find_one() or {}
    notion = config.get("notion") or {}
    b = body or {}
    token = str(b.get("token") or "").strip() or str(notion.get("token") or "")
    database_id = str(b.get("databaseId") or "").strip() or str(notion.get("databaseId") or "")
    if not token or not database_id:
        raise HTTPException(status_code=400, detail="Token 与 Database ID 均不能为空")
    now = datetime.now(timezone.utc)
    try:
        notion_fetch(f"/databases/{database_id}", method="GET", token=token)
    except Exception as error:
        status = getattr(error, "status", 0) or 0
        hint = str(error)
        if status in (401, 403):
            hint = "Token 无效或无权限，请检查 Integration Token"
        elif status == 404:
            hint = "数据库不存在或未授权给该 Integration，请在数据库右上角 … → Connections 中添加集成"
        _upsert_config({"notion.token": token, "notion.databaseId": database_id,
                        "notion.lastCheckAt": now, "notion.lastCheckOk": False,
                        "notion.lastCheckError": hint})
        raise HTTPException(status_code=400, detail=hint)
    _upsert_config({"notion.token": token, "notion.databaseId": database_id,
                    "notion.lastCheckAt": now, "notion.lastCheckOk": True,
                    "notion.lastCheckError": ""})
    return {"message": "Notion 连接成功，自动同步已可用"}


_NOTION_COLUMN_DEFS = [
    {"name": "文件名", "type": "title"},
    {"name": "文件", "type": "files"},
    {"name": "链接", "type": "url"},
    {"name": "标签", "type": "multi_select"},
    {"name": "相册", "type": "select"},
    {"name": "存储类型", "type": "select"},
    {"name": "大小(MB)", "type": "number"},
    {"name": "上传时间", "type": "date"},
    {"name": "上传者", "type": "select"},
    {"name": "备注", "type": "rich_text"},
    {"name": "MD5", "type": "rich_text"},
]


@router.post("/admin/notion/create-columns")
def notion_create_columns(request: Request, body: dict | None = None,
                          authorization: str | None = Header(None),
                          x_stb_service_token: str | None = Header(None)):
    from backend.app.qtb.stb.notion import (fetch_database_schema, get_notion_context,
                                            notion_fetch, _schema_cache)

    _admin(request, authorization, x_stb_service_token)
    config = _config_coll().find_one() or {}
    ctx = get_notion_context(config)
    if not ctx.get("ready"):
        raise HTTPException(status_code=400, detail=ctx.get("error"))
    token, database_id = ctx["token"], ctx["databaseId"]
    try:
        schema = fetch_database_schema(token, database_id, force=True)
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"读取数据库结构失败：{error}")
    properties = {}
    created = []
    renamed = []
    title_def = next(d for d in _NOTION_COLUMN_DEFS if d["type"] == "title")
    title_prop = schema.get("titleProp")
    if title_prop and title_prop != title_def["name"]:
        properties[title_prop] = {"name": title_def["name"], "title": {}}
        renamed.append(f"{title_prop} → {title_def['name']}")
    elif not title_prop:
        properties[title_def["name"]] = {"title": {}}
        created.append(title_def["name"])
    existing = schema.get("all") or set()
    for definition in _NOTION_COLUMN_DEFS:
        if definition["type"] == "title" or definition["name"] in existing:
            continue
        prop = {definition["type"]: {"format": "number"} if definition["type"] == "number" else {}}
        properties[definition["name"]] = prop
        created.append(definition["name"])
    if not properties:
        _schema_cache.pop(str(database_id), None)
        return {"ok": True, "created": created, "renamed": renamed, "message": "属性列已齐全"}
    try:
        notion_fetch(f"/databases/{database_id}", method="PATCH",
                     body={"properties": properties}, token=token)
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"创建属性列失败：{error}")
    _schema_cache.pop(str(database_id), None)
    parts = []
    if created:
        parts.append(f"新建 {len(created)} 列")
    if renamed:
        parts.append(f"重命名 {len(renamed)} 列")
    return {"ok": True, "created": created, "renamed": renamed, "message": "，".join(parts)}


@router.get("/admin/google-photos-config")
def get_google_photos_config(request: Request, authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未移植 Google 相册接入")


@router.put("/admin/google-photos-config")
def put_google_photos_config(request: Request, body: dict | None = None,
                             authorization: str | None = Header(None),
                             x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未移植 Google 相册接入")


@router.post("/admin/google-photos/test")
def google_photos_test(request: Request, body: dict | None = None,
                       authorization: str | None = Header(None),
                       x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未移植 Google 相册接入")


@router.post("/admin/upload-watermark")
def upload_watermark(request: Request, image: UploadFile = File(...),
                     authorization: str | None = Header(None),
                     x_stb_service_token: str | None = Header(None)):
    import io

    from PIL import Image as PILImage

    from backend.app.qtb.stb.routers.upload import _uploads_root

    _admin(request, authorization, x_stb_service_token)
    raw = image.file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="请选择要上传的图片")
    try:
        with PILImage.open(io.BytesIO(raw)) as im:
            im.load()
            width, height = im.size
            if width > 200:
                height = max(1, round(height * 200 / width))
                width = 200
            im = im.convert("RGBA").resize((width, height))
            buffer = io.BytesIO()
            im.save(buffer, format="PNG")
            data = buffer.getvalue()
    except Exception:
        raise HTTPException(status_code=400, detail="无法解析图片")
    watermark_dir = _uploads_root() / "watermarks"
    watermark_dir.mkdir(parents=True, exist_ok=True)
    filename = f"watermark_{int(datetime.now(timezone.utc).timestamp() * 1000)}.png"
    (watermark_dir / filename).write_bytes(data)
    relative_path = f"/uploads/watermarks/{filename}"
    _upsert_config({"watermark.image.path": relative_path})
    return {"path": relative_path}


@router.post("/admin/proxy/test")
def proxy_test(request: Request, body: dict | None = None,
               authorization: str | None = Header(None),
               x_stb_service_token: str | None = Header(None)):
    _admin(request, authorization, x_stb_service_token)
    raise HTTPException(status_code=501, detail="QTB 暂未移植代理连通测试（依赖代理控制器服务）")
