# 广告加载失败码 + 公众号自动解锁 + APP 子页面 DIY 技术设计

## 1. 失败码后端

### 1.1 数据模型（`backend/app/models/wechat_mini.py`）

```python
class WechatMiniAdFailCode(Base):
    __tablename__ = "wechat_mini_ad_fail_codes"
    __table_args__ = (
        Index("ix_wechat_mini_ad_fail_subject_day", "subject_hash", "day_key"),
        Index("ix_wechat_mini_ad_fail_code_hash", "code_hash"),
    )
    id: int
    subject_hash: str(64)            # 主体哈希
    unionid_hash: str(64) default ""
    mini_openid_hash: str(64) default ""
    binding_id: int
    day_key: str(10)
    code_hash: str(64) unique         # hmac_hex(code, "ad_fail_code")
    code_hint: str(8) default ""      # 展示用掩码，如 U••••AB
    status: str(16) default "issued"  # issued / consumed
    ad_unit_id: str(64) default ""
    scene: str(32) default ""
    error: str(200) default ""
    ip_hash: str(64) default ""
    ua_hash: str(64) default ""
    expires_at: datetime
    consumed_at: datetime nullable
    consumed_account_id: int nullable
    consumed_openid_hash: str(64) default ""
    attempts: int default 0
    created_at: datetime default shanghai_now
```

建表沿用项目现有初始化方式（见 `wechat_mini.py` 中其它表；服务启动 `create_all` 或迁移脚本，按现有约定）。

### 1.2 服务（`backend/app/services/wechat/mini.py`）

- `AD_FAIL_CODE_TTL_SECONDS = 600`，`AD_FAIL_CODE_DAILY_LIMIT = 2`（可 env 覆盖）。
- `_gen_ad_fail_code()`：`U` + 6 位无歧义字母数字（去除 0/O/1/I）。
- `issue_ad_fail_code(db, session, binding_id, nonce, *, ad_unit_id, scene, error, ip, ua)`：
  1. 复用 `_binding` / `_check_entry_scene` / `_require_group` / `_check_access_mode`（传入 lt/qid 以保持一致，但失败码接口主要靠 nonce 校验）。
  2. 校验 `WechatMiniNonce`（subject+binding+nonce_hash+未用+未过期）；不合法抛 `WechatError(-1, ...)`。
  3. `_today_unlock` 已存在 → 返回 `{"already": True}`。
  4. 当日已签发数量（`day_key` + `status in (issued, consumed)`）≥ 2 → `WechatError(45009, "今日获取解锁码次数已达上限")`。
  5. 广告/解锁额度预检（`mini_ads.ad_views_remaining`，`_daily_limit`），已满则 `WechatError(45009, "今日广告观看次数已达上限，请到公众号获取访问链接")`。
  6. 原子消费 nonce（`update ... where used_at is null`），失败则报错。
  7. 生成码，写行（仅存 `code_hash` + `code_hint`），commit，返回 `{code, expires_in, binding_id, album_name, instructions}`。
- `handle_official_ad_fail_code(db, account, data) -> Optional[tuple[bool, str]]`：
  - 仅在 `MsgType == text` 且 `Content` 命中 `^U[A-Z0-9]{6}$` 时处理。
  - 解析 `UnionID`（`data["UnionID"]`），缺失 → 返回 `(False, "请先在小程序内登录后再获取解锁码")`。
  - `subject = hmac_hex(unionid, "unionid")`；`code_hash = hmac_hex(code, "ad_fail_code")`。
  - 查 `status="issued" and expires_at > now` 的行（按 code_hash + subject_hash）。未命中 → `(False, "解锁码无效或已过期，请在小程序重新获取")`。
  - 校验额度（uid 通过 `WechatMiniUser.unionid_hash == unionid_hash` 获取）：
    - 已解锁 → 直接 `(True, "")` 并尝试发卡片（幂等）。
    - `record_ad_view` 失败 → `(False, "今日广告观看次数已达上限，请明天再试")`。
    - 当日解锁次数达上限 → `(False, "今日解锁次数已达上限，请明天再试")`。
  - 原子消费码（`update where status='issued'`），失败 → 回滚 + 释放 ad view + `(False, "解锁码已使用")`。
  - 写 `WechatMiniUnlock(ad_unit_id="ad_fail_code", channel="ad_fail_code", unionid_hash, mini_openid_hash)`；`IntegrityError`（当日已有解锁）→ 视为已解锁。
  - 发卡片：`album_reply.send_miniapp_card(db, account, binding, openid, force=True)`；成功 → `(True, "")`；失败 → `(False, "已解锁，请在小程序首页进入相册「<album_name>」")`。
  - 全程 `logger.info` 记录申请/核销。

### 1.3 接口

- `mini_router.py`：`POST /unlock/ad-failed`，payload `{binding_id, nonce, ad_unit_id?, scene?, lt?, qid?, error?}` → `issue_ad_fail_code`。
- `messages.py handle_inbound`：在 `bridge` 之后、`album_reply` 之前调用 `handle_official_ad_fail_code`；返回 `(True, "")` → 返回空 XML（卡片已通过客服消息发出）；`(False, text)` → `_build_reply`。
- 管理端（可选增强）：`GET /wechat/mini/admin/ad-fail-codes`（`admin_guard`）列出当日码（掩码）、状态、绑定、用户、时间，供排查。

## 2. 小程序端（`miniprogram/pages/unlock/`）

- `unlock.js`：
  - 广告真实失败（`entry.onError` 且 `rotateAd` 已轮完所有 unit，或 `units < 2` 失败）→ `this.requestFailCode()`。
  - `requestFailCode()`：POST `/unlock/ad-failed`，带上 `this.data.nonce`、`this._scene`、`this._lt`、`this._qid`、`this.data.adUnitId`、`error`。成功 `setData({adFailCode, adFailTip})`；失败仅提示。
  - 提供 `copyFailCode()`（`wx.setClipboardData`）与 `retryAd()`。
  - `autoShowAd` 保持手势回退逻辑，不改语义；仅在失败时暴露失败码。
- `unlock.wxml`：新增失败码区块（`wx:if="{{adFailCode}}"`）：展示码、复制按钮、说明「把解锁码发送到公众号，收到卡片后点开即可免广告进入相册」；失败但未取得码时展示「获取解锁码」按钮。

## 3. 公众号自动解锁接入（`messages.py`）

见 1.2/1.3。失败码文本先于相册关键词匹配，避免被关键词抢词。返回结构沿用 `(message, keyword, xml)`。

## 4. APP 子页面 DIY

### 4.1 后端

- `/api/app/page` 已支持任意 `page_key`（内部 `app_{key}`），无需改动；仅确认 `access_mode` 校验与 `components` 返回。
- `mini_pages.py` 的 `PAGE_KEY_PATTERN`/`RESERVED_PAGE_KEYS` 需允许 `app_*` 子页 key；发布接口沿用现有。

### 4.2 前端编辑器（`frontend/src/pages/wechat/mini-page-editor-page.tsx`）

- `appMode` 下：放开页面选择器，页面列表过滤/前缀为 `app_`；新建页面 key 自动加 `app_` 前缀（如 `app_album`）；删除同样仅针对 `app_*`；默认 `app_home`。
- 发布入口保持与小程序分离（`app_home` 及 `app_{key}`）。

### 4.3 Android 原生（`android/user`）

- `DiyPage.kt`：`DiyHomeScreen` 泛化为 `DiyPageScreen(pageKey)`，按 `Api.page(page_key)` 拉取；`MainTabs` 增加按 `page_key` 导航（如子页入口来自配置或原生按钮）。
- 组件不支持或配置为空 → 静默降级回原生页面。
- `data/Api.kt` 已具备 `page(page_key)`/`AppPageResponse`，无需大改。

## 5. 部署与验证

- 后端：scp → 覆盖 → `systemctl restart xhs-all-in-one.service`；建表。
- 前端：服务器 `cd /opt/xhs/frontend && npm run build` → restart。
- 小程序：bump `config.js`/`package.json` version → 体验版上传。
- 验证：广告失败申请码 → 公众号回复 → 收卡片 → 进入相册；重复/过期/超额被拒；子页 DIY 发布后原生渲染。

## 6. 兼容与回滚

- 失败码为新增表/接口，不影响既有解锁；出问题可下线接口与入口。
- APP DIY 子页为增量能力，首页行为不变。
