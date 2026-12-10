from __future__ import annotations

from typing import Any

from backend.app.adapters.xhs.request_env import direct_xhs_request_env
from backend.app.services import crawl_guard


class XhsPcApiAdapter:
    def __init__(self, cookies: str) -> None:
        self.cookies = cookies
        self._guard_key = crawl_guard.key_for_cookie("xhs", cookies)

    def _api(self):
        from apis.xhs_pc_apis import XHS_Apis
        from xhs_utils.xhs_pc import XHSPcAuth

        auth = XHSPcAuth.from_cookie(self.cookies)
        return XHS_Apis(auth)

    def search_note(
        self,
        keyword: str,
        page: int = 1,
        sort_type_choice: int = 0,
        note_type: int = 0,
        note_time: int = 0,
        note_range: int = 0,
        pos_distance: int = 0,
        geo: str = "",
    ) -> Any:
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            return self._api().search_note(
                query=keyword,
                page=page,
                sort_type_choice=sort_type_choice,
                note_type=note_type,
                note_time=note_time,
                note_range=note_range,
                pos_distance=pos_distance,
                geo=geo,
            )

    def get_note_info(self, url: str, timeout=None) -> Any:
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            return self._api().get_note_info(url=url, timeout=timeout)

    def get_note_comments(self, note_url: str) -> Any:
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            return self._api().get_note_all_comment(url=note_url)

    def get_user_notes(self, user_url: str) -> Any:
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            return self._api().get_user_all_notes(user_url=user_url)

    def get_user_notes_page(self, user_url: str, cursor: str = "") -> tuple[bool, str, dict[str, Any]]:
        """Fetch a single page of user posted notes (cursor pagination)."""
        import urllib.parse

        parsed = urllib.parse.urlparse(user_url)
        path_parts = [part for part in parsed.path.split("/") if part]
        if not path_parts:
            return False, "Invalid user URL", {}
        user_id = path_parts[-1]
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        xsec_token = (query.get("xsec_token") or [""])[-1]
        xsec_source = (query.get("xsec_source") or ["pc_search"])[-1] or "pc_search"
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            return self._api().get_user_note_info(
                user_id=user_id,
                cursor=cursor,
                xsec_token=xsec_token,
                xsec_source=xsec_source,
            )

    def get_user_total_notes(self, user_url: str) -> int | None:
        """Fetch the author's total posted notes count (data.posted via user/otherinfo)."""
        import urllib.parse

        parsed = urllib.parse.urlparse(user_url)
        path_parts = [part for part in parsed.path.split("/") if part]
        if not path_parts:
            return None
        user_id = path_parts[-1]
        crawl_guard.pace("xhs", self._guard_key)
        with direct_xhs_request_env():
            success, _message, res_json = self._api().get_user_info(user_id)
        if not success or not isinstance(res_json, dict):
            return None
        data = res_json.get("data") if isinstance(res_json.get("data"), dict) else {}
        posted = data.get("posted")
        try:
            return int(posted) if posted is not None else None
        except (TypeError, ValueError):
            return None

    def get_self_info(self) -> Any:
        with direct_xhs_request_env():
            success, message, res_json = self._api().get_user_me()
        payload = (res_json or {}).get("data") if isinstance(res_json, dict) else None
        if not success or not payload:
            raise RuntimeError(message or "XHS self profile refresh failed")
        return payload
