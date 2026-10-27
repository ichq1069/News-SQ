from __future__ import annotations

import json
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from backend.app.models import WechatAccount
from backend.app.services.wechat.errors import WechatError, raise_for_payload
from backend.app.services.wechat.token import get_access_token

API_BASE = "https://api.weixin.qq.com"


class WechatClient:
    def __init__(self, db: Session, account: WechatAccount):
        self.db = db
        self.account = account

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        files: Optional[dict[str, Any]] = None,
        data: Optional[dict[str, Any]] = None,
        with_token: bool = True,
        force_token: bool = False,
        timeout: float = 60,
    ) -> dict[str, Any]:
        query = dict(params or {})
        if with_token:
            # 令牌刷新与业务请求共用同一个超时预算，避免被动回复被 20 秒的取令牌阻塞。
            query["access_token"] = get_access_token(
                self.db,
                self.account,
                force=force_token,
                timeout=min(float(timeout), 20.0),
            )
        try:
            response = httpx.request(
                method,
                f"{API_BASE}{path}",
                params=query,
                json=json_body,
                files=files,
                data=data,
                timeout=timeout,
            )
            payload = response.json()
        except WechatError:
            raise
        except Exception as exc:
            raise WechatError(-1, f"微信接口请求失败: {exc}", retryable=True) from exc
        if not isinstance(payload, dict):
            raise WechatError(-1, "微信接口返回格式异常")
        code = payload.get("errcode")
        if with_token and code in (40001, 42001) and not force_token:
            return self._request(
                method,
                path,
                params=params,
                json_body=json_body,
                files=files,
                data=data,
                with_token=with_token,
                force_token=True,
                timeout=timeout,
            )
        raise_for_payload(payload)
        return payload

    def get(self, path: str, params: Optional[dict[str, Any]] = None, *, timeout: float = 60) -> dict[str, Any]:
        return self._request("GET", path, params=params, timeout=timeout)

    def post(
        self,
        path: str,
        body: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        *,
        timeout: float = 60,
    ) -> dict[str, Any]:
        return self._request("POST", path, json_body=body, params=params, timeout=timeout)

    def upload(
        self,
        path: str,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        data: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        timeout: float = 60,
    ) -> dict[str, Any]:
        files = {"media": (filename, content, content_type)}
        return self._request("POST", path, files=files, data=data, params=params, timeout=timeout)


def describe_description(description: Optional[dict[str, Any]]) -> str:
    return json.dumps(description or {}, ensure_ascii=False)
