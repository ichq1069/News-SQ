from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from backend.app.core.time import SHANGHAI_TZ, shanghai_now
from backend.app.models import WechatAccount
from backend.app.services.wechat.errors import WechatError

_VERSION_RE = re.compile(r"^[0-9A-Za-z._-]{1,32}$")
DEFAULT_KEY_PATH = "/opt/xhs/secrets/miniprogram/private.key"

_JOBS: dict[str, dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()


def _new_job() -> dict[str, Any]:
    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id,
        "status": "running",
        "version": "",
        "output": "",
        "uploaded_at": "",
        "error": "",
    }
    with _JOBS_LOCK:
        _JOBS[job_id] = job
    return job


def get_job(job_id: str) -> Optional[dict[str, Any]]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def upload_async(
    account: WechatAccount,
    *,
    version: str = "",
    desc: str = "",
    robot: int = 1,
) -> dict[str, Any]:
    job = _new_job()

    def worker() -> None:
        try:
            result = upload(account, version=version, desc=desc, robot=robot)
            job.update(
                {
                    "status": "success",
                    "version": result.get("version", ""),
                    "output": result.get("output", ""),
                    "uploaded_at": result.get("uploaded_at", ""),
                }
            )
        except WechatError as exc:
            job.update({"status": "failed", "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            job.update({"status": "failed", "error": f"小程序操作失败：{exc}"})

    threading.Thread(target=worker, daemon=True).start()
    return job


def project_root() -> Path:
    configured = (os.getenv("MINI_PROJECT_ROOT") or "").strip()
    if configured:
        return Path(configured).resolve()
    return Path(__file__).resolve().parents[4] / "miniprogram"


def preview_dir() -> Path:
    configured = (os.getenv("MINI_PREVIEW_DIR") or "").strip()
    path = Path(configured) if configured else project_root().parent / "miniprogram-previews"
    path.mkdir(parents=True, exist_ok=True)
    return path


def key_path(account: WechatAccount) -> Path:
    configured = (account.mini_private_key_path or "").strip()
    if not configured:
        configured = (os.getenv("MINI_PRIVATE_KEY_PATH") or "").strip()
    return Path(configured or DEFAULT_KEY_PATH)


_CONFIG_VERSION_RE = re.compile(r"""version\s*:\s*['"]([0-9A-Za-z._-]{1,32})['"]""")


def package_version() -> str:
    """Prefer config.js (displayed by the mini program) and fall back to package.json."""
    root = project_root()
    try:
        config_text = (root / "config.js").read_text(encoding="utf-8", errors="ignore")
    except Exception:
        config_text = ""
    match = _CONFIG_VERSION_RE.search(config_text)
    if match:
        return match.group(1)
    package = root / "package.json"
    try:
        data = json.loads(package.read_text(encoding="utf-8"))
    except Exception:
        return ""
    return str(data.get("version") or "")


def _validate_version(version: str) -> str:
    value = (version or "").strip() or package_version()
    if not value:
        raise WechatError(-1, "请填写代码版本号")
    if not _VERSION_RE.match(value):
        raise WechatError(-1, "版本号只能包含字母、数字、点、下划线和短横线")
    return value


def _run(script: str, account: WechatAccount, extra: dict[str, str], timeout: int = 240) -> str:
    root = project_root()
    script_path = root / "scripts" / script
    if not script_path.exists():
        raise WechatError(-1, f"小程序脚本不存在：{script_path}")
    node = shutil.which("node")
    if not node:
        raise WechatError(-1, "服务器未安装 Node.js")
    key = key_path(account)
    if not key.exists():
        raise WechatError(-1, f"小程序上传密钥不存在：{key}")
    env = os.environ.copy()
    env.update(
        {
            "MINI_APPID": account.app_id,
            "MINI_PRIVATE_KEY_PATH": str(key),
            "MINI_PROJECT_ROOT": str(root),
        }
    )
    env.update(extra)
    try:
        result = subprocess.run(
            [node, str(script_path)],
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise WechatError(-1, f"小程序操作超时（{timeout} 秒）") from exc
    except Exception as exc:
        raise WechatError(-1, f"小程序操作失败：{exc}") from exc
    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    if result.returncode != 0:
        message = error or output or f"退出码 {result.returncode}"
        raise WechatError(-1, f"小程序操作失败：{message[-800:]}")
    return output


def status(account: WechatAccount) -> dict[str, Any]:
    root = project_root()
    key = key_path(account)
    files = sorted(
        preview_dir().glob(f"{account.app_id}-*.jpg"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    latest: Optional[dict[str, Any]] = None
    if files:
        file = files[0]
        try:
            meta: dict[str, Any] = {}
            meta_file = file.with_suffix(".json")
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            created_at = meta.get("created_at") or datetime.fromtimestamp(
                file.stat().st_mtime, SHANGHAI_TZ
            ).replace(tzinfo=None).isoformat()
            encoded = base64.b64encode(file.read_bytes()).decode("ascii")
            latest = {
                "version": str(meta.get("version") or ""),
                "name": file.name,
                "created_at": created_at,
                "data_url": f"data:image/jpeg;base64,{encoded}",
            }
        except Exception:
            latest = None
    return {
        "configured": key.exists(),
        "key_path": str(key),
        "node_available": bool(shutil.which("node")),
        "project_root": str(root),
        "version": package_version(),
        "latest_preview": latest,
    }


def preview(account: WechatAccount, version: str = "") -> dict[str, Any]:
    value = _validate_version(version)
    output = preview_dir() / f"{account.app_id}-{int(time.time())}.jpg"
    _run(
        "preview.js",
        account,
        {
            "MINI_VERSION": value,
            "MINI_PREVIEW_PATH": str(output),
            "MINI_DESC": f"preview {value}",
        },
    )
    if not output.exists():
        raise WechatError(-1, "预览二维码未生成，请检查小程序配置")
    created_at = shanghai_now().isoformat()
    try:
        output.with_suffix(".json").write_text(
            json.dumps({"version": value, "created_at": created_at}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass
    encoded = base64.b64encode(output.read_bytes()).decode("ascii")
    return {
        "version": value,
        "name": output.name,
        "created_at": created_at,
        "data_url": f"data:image/jpeg;base64,{encoded}",
    }


def upload(
    account: WechatAccount,
    *,
    version: str = "",
    desc: str = "",
    robot: int = 1,
) -> dict[str, Any]:
    value = _validate_version(version)
    output = _run(
        "upload.js",
        account,
        {
            "MINI_VERSION": value,
            "MINI_DESC": (desc or f"管理后台上传 {value}")[:100],
            "MINI_ROBOT": str(max(1, min(int(robot or 1), 30))),
        },
    )
    return {
        "version": value,
        "output": output[-2000:],
        "uploaded_at": shanghai_now().isoformat(),
    }
