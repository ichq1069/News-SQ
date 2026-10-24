# 微信公众号相册专属链接设计

Feature Name: 2026-10-24-wechat-album-daily-link
Updated: 2026-10-24

## Description

在现有公众号模块（SQ / FastAPI + MySQL）与 STB 相册（Express + MongoDB）之间增加一层「相册专属链接」能力。运营者在 SQ 后台把公众号账号与一个或多个 STB 相册绑定，配置关键词、菜单事件 key、地址模式、日期模式、有效期和「微信内打开」开关。用户通过关键词或菜单点击获取短链，服务号走微信网页授权绑定 openid，订阅号走一次性验证码。关闭「微信内打开」时，微信内先展示右上角浏览器打开引导，外部浏览器通过一次性浏览器凭证或验证码进入。短链完成校验后跳转 STB 相册，STB 用短期访问会话限制可见内容的 `createdAt` 范围，并把访问事件回传 SQ 形成统计。

设计目标：

- 一个公众号绑定多个相册，关键词和菜单事件 key 均可独立路由。
- 地址模式和日期模式由后台按绑定切换，已有发行记录不回溯修改。
- 专属链接直接放行 `public` / `restricted` / `private` 相册的只读访问。
- 链接、验证码、openid 与访客标识均可撤销、可审计、可统计。
- 认证服务号使用 openid 强绑定；订阅号使用一次性验证码做持有校验。
- 绑定级「微信内打开」开关控制微信内置浏览器直接进入或引导到外部浏览器。

## Architecture

```mermaid
flowchart LR
    U["微信用户"] -->|"关键词或菜单点击"| WX["微信公众号"]
    WX -->|"XML 回调"| SQ["SQ FastAPI"]
    SQ -->|"绑定与发行记录"| MY[("MySQL")]
    U -->|"打开短链"| SHORT["SQ 短链入口"]
    SHORT -->|"服务号网页授权"| WXOAUTH["微信网页授权"]
    SHORT -->|"订阅号验证码页"| CODE["验证码页面"]
    SHORT -->|"302 携带入口令牌"| STB["STB Express"]
    STB -->|"会话与访问计数"| MG[("MongoDB")]
    STB -->|"图片列表与手记"| ALBUM["相册页面"]
    STB -->|"访问事件"| SQEVENT["SQ 内部统计接口"]
    ADMIN["SQ 公众号后台"] -->|"绑定与统计"| SQ
    SQ -->|"相册列表"| STBADMIN["STB 管理接口"]
```

核心边界：

- SQ 负责公众号消息、绑定配置、短链、授权、验证码、发行记录和统计聚合。
- STB 负责相册内容、访问会话、日期截止过滤与访问事件上报。
- 两端通过 `ALBUM_LINK_SECRET` 共享入口令牌签名密钥；SQ 使用 `STB_BASE_URL` 读取相册列表，STB 使用 `SQ_INTERNAL_BASE` 回传事件。
- 相册 ID 与相册公开地址来自绑定记录，跳转目标不接受请求参数覆盖，避免开放重定向。

### 地址与日期模式

| 模式 | 主题组成 | 短链表现 | 适用账号 |
|------|----------|----------|----------|
| `per_user_daily` | account + album + openid HMAC + 日期 | 每人每天一条，同日复用 | 服务号、订阅号 |
| `daily_public` | account + album + 日期 | 每天一条，所有用户共用 | 服务号、订阅号 |
| `per_user_permanent` | account + album + openid HMAC | 每人一条，长期复用 | 服务号、订阅号 |

| 日期模式 | 截止点 | 内容范围 | 短链过期 |
|----------|--------|----------|----------|
| `before_today_keep` | 发行日 00:00 | `createdAt < cutoff` | 发行后 24 小时，可配置 |
| `before_today_expire` | 发行日 00:00 | `createdAt < cutoff` | 次日 00:00 |
| `before_issue_keep` | 发行时刻 | `createdAt < cutoff` | 发行后 24 小时，可配置 |
| `same_day_only` | 当日 00:00 至次日 00:00 | `createdAt >= dayStart AND createdAt < dayEnd` | 次日 00:00 |

`per_user_permanent` 只与 `before_today_keep`、`before_issue_keep` 组合。永久链接在每次打开时重新计算当日截止点：`before_today_keep` 取当日 00:00，`before_issue_keep` 取打开时刻，避免内容冻结在首次发行日。`before_today_expire` 与 `same_day_only` 会和永久链接语义冲突，后台保存时拒绝。

`daily_public` 不签发一次性验证码：同一条链接服务所有用户，验证码会互相覆盖。服务号可继续用网页授权识别访客；订阅号由 SQ 在短链入口设置 `wx_album_viewer` HttpOnly Cookie（30 天）作为访客标识，Cookie 缺失时回退到 `IP + User-Agent` 的 HMAC。

### 微信内打开开关

`in_wechat_browsing=true` 时，微信 UA 直接走授权/验证码并进入 STB。`in_wechat_browsing=false` 时，微信 UA 请求先进入引导页，页面展示右上角「···」菜单说明、复制链接按钮和当前短链，不加载任何相册内容。

引导页分两条路径：

- 认证服务号：先在微信内完成 `snsapi_base` 授权，再由 SQ 签发 10 分钟有效、绑定 `link_id` 与 `openid_hash` 的一次性浏览器凭证，通过 `history.replaceState` 写入当前 URL 的 `bt` 参数。用户点击「在浏览器打开」后，外部浏览器携带 `bt` 回到短链入口，SQ 原子消费凭证并签发入口 JWT。
- 订阅号：引导页直接展示，外部浏览器打开后进入验证码页面；`daily_public` 模式直接进入公共短链。

微信 UA 判定使用 `User-Agent` 包含 `MicroMessenger` 或 `wxwork`，只用于体验分流，不作为身份凭证。外部浏览器直接打开且没有浏览器凭证时，按用户模式回退到验证码校验。

## Components and Interfaces

### SQ 后端

| 组件 | 职责 |
|------|------|
| `models/wechat_album.py` | 绑定、发行记录、事件、待选择状态 |
| `services/wechat/album_links.py` | 模式计算、短链、验证码、OAuth、令牌签发、统计聚合 |
| `services/wechat/album_entry.py` | 微信 UA 分流、浏览器打开引导、浏览器凭证签发与消费 |
| `services/wechat/album_menu.py` | 关键词路由、菜单 `CLICK` 路由、相册列表回复 |
| `api/wechat/album_router.py` | 管理接口、公开短链、OAuth 回调、内部事件接口 |
| `services/wechat/messages.py` | 在普通关键词之前接入相册路由 |

管理接口：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/wechat/album-bindings` | 绑定列表，支持 `account_id`、`enabled` |
| `POST` | `/api/wechat/album-bindings` | 创建绑定 |
| `PUT` | `/api/wechat/album-bindings/{id}` | 修改绑定 |
| `DELETE` | `/api/wechat/album-bindings/{id}` | 停用绑定并保留记录 |
| `POST` | `/api/wechat/album-bindings/{id}/test` | 生成测试短链，不发送公众号消息 |
| `GET` | `/api/wechat/album-bindings/{id}/links` | 发行明细，支持日期、状态、openid 掩码筛选 |
| `GET` | `/api/wechat/album-bindings/stats` | 汇总与按日趋势，支持账号、相册、日期范围 |
| `GET` | `/api/wechat/album-links/{id}` | 单条发行记录与事件明细 |
| `POST` | `/api/wechat/album-links/{id}/revoke` | 撤销单条发行记录 |

公开与内部接口：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/wechat/album-entry/{token}` | 短链入口，按开关与 UA 返回引导页或跳转 OAuth、验证码页或 STB |
| `GET` | `/api/wechat/album-entry/{token}?bt=...` | 外部浏览器兑换一次性浏览器凭证 |
| `POST` | `/api/wechat/album-entry/{token}/code` | 订阅号验证码提交，成功返回跳转地址 |
| `GET` | `/api/wechat/album-oauth/callback` | 服务号网页授权回调 |
| `POST` | `/api/wechat/internal/album-events` | STB 回传会话交换与访问事件，校验 `X-Internal-Token` |

短链使用不透明随机值，不使用自增 ID 或可猜测的相册 ID。数据库只保存短链的 SHA-256，入口查询按哈希命中。

### STB 后端

| 组件 | 职责 |
|------|------|
| `models/AlbumSession.js` | 入口令牌换取的一次性会话，TTL 索引自动清理 |
| `models/AlbumLinkView.js` | 按链接、访客、自然日聚合访问次数 |
| `services/albumSession.js` | 验证入口 JWT、创建会话、撤销、事件上报 |
| `routes/public.js` | 会话交换接口与相册读取接口的截止过滤 |
| `utils/albumCutoff.js` | 构造 MongoDB `createdAt` 条件 |

接口：

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/public/albums/:albumId/session` | 请求体 `{ token }`，返回 `{ token, cutoff, dateMode, expiresAt }` |
| `POST` | `/api/public/albums/:albumId/images` | 继续使用 `x-album-access-token`，接受会话令牌 |
| `POST` | `/api/public/albums/:albumId/notes` | 同上，按 `createdAt` 应用同一截止条件 |

会话交换成功后，STB 返回 32 字节随机会话令牌，数据库保存其 SHA-256。前端沿用现有 `album_access_{albumId}` 的 `sessionStorage` 键保存会话令牌，因此图片与手记接口不需要新增请求头。

### SQ 前端

| 组件 | 职责 |
|------|------|
| `pages/wechat/bindings-page.tsx` | 绑定列表、创建/编辑弹窗、微信内打开开关、测试链接、启停 |
| `pages/wechat/binding-stats-page.tsx` | 趋势图、汇总卡片、发行明细、事件抽屉 |
| `components/wechat/album-binding-form.tsx` | 相册选择、关键词、菜单 key、模式配置、微信内打开开关 |
| `lib/api.ts` / `types/index.ts` | 绑定、统计、发行记录接口与类型 |

绑定表单的相册下拉复用 `/api/wechat/image-sources/stb-albums`。模式切换时，前端根据 `per_user_permanent` 过滤不可用的日期模式，并在提交前做同样校验。

### STB 前端

`view/src/views/album-detail/index.vue` 增加：

1. 读取 `route.query.t`；存在时调用 `POST /api/public/albums/{id}/session`。
2. 成功后把返回令牌写入 `sessionStorage`，用 `router.replace` 清掉 `t`，设置 `cutoff` 与 `dateMode` 状态。
3. 会话交换失败时展示过期/已使用页面，不加载相册内容。
4. 页面顶部展示「当前可见：截至 YYYY-MM-DD HH:mm」或「仅显示 YYYY-MM-DD 当天内容」。

## Data Models

### MySQL

`wechat_album_bindings`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | Integer PK | |
| `account_id` | FK `wechat_accounts.id` | 公众号账号 |
| `album_id` | String(24) | STB 相册 ObjectId |
| `album_name` | String(128) | 冗余展示名 |
| `album_base_url` | String(255) | 相册公开站点，来自服务端配置 |
| `keyword` | String(64) | 关键词，默认 `相册` |
| `match_type` | String(16) | `exact` / `contains` |
| `menu_key` | String(64) | 菜单 `CLICK` 事件 key |
| `priority` | Integer | 同账号多绑定排序 |
| `link_mode` | String(32) | 三种地址模式 |
| `date_mode` | String(32) | 四种日期模式 |
| `date_field` | String(16) | 固定 `created_at` |
| `link_ttl_seconds` | Integer | 默认 86400 |
| `code_ttl_seconds` | Integer | 默认 600 |
| `session_ttl_seconds` | Integer | 默认 7200 |
| `in_wechat_browsing` | Boolean | 默认 true；false 时微信内展示浏览器打开引导 |
| `code_max_attempts` | Integer | 默认 5 |
| `enabled` | Boolean | |
| `created_at` / `updated_at` | DateTime | |

约束：`UNIQUE(account_id, album_id)`；索引 `(account_id, enabled, priority)`。

`wechat_album_links`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | Integer PK | |
| `binding_id` | FK | |
| `account_id` | Integer | 冗余查询 |
| `album_id` | String(24) | |
| `link_mode` | String(32) | 发行时快照 |
| `date_mode` | String(32) | 发行时快照 |
| `period_key` | String(16) | `YYYY-MM-DD` 或 `permanent` |
| `subject_hash` | String(64) | HMAC 主题 |
| `short_token_hash` | String(64) | 短链 SHA-256 |
| `openid_hash` | String(64) | openid HMAC |
| `openid_masked` | String(32) | 管理端展示 |
| `cutoff_at` | DateTime | 按用户/按天模式的固定截止点；永久模式为空 |
| `code_hash` | String(64) | 验证码 HMAC |
| `code_expires_at` | DateTime | |
| `code_attempts` | Integer | |
| `status` | String(16) | `issued` / `authorized` / `consumed` / `expired` / `locked` / `revoked` |
| `short_expires_at` | DateTime | 永久模式为空 |
| `authorized_at` | DateTime | |
| `consumed_at` | DateTime | |
| `revoked_at` | DateTime | |
| `first_open_at` | DateTime | |
| `last_open_at` | DateTime | |
| `open_count` | Integer | |
| `auth_level` | String(16) | `oauth` / `code` / `public` |
| `viewer_cookie_hash` | String(64) | 公共模式访客 Cookie 的 HMAC |
| `created_at` | DateTime | |

约束：`UNIQUE(binding_id, period_key, subject_hash)`；索引 `(binding_id, created_at)`、`(status, short_expires_at)`。

`wechat_album_browser_tickets`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | Integer PK | |
| `link_id` | FK `wechat_album_links.id` | 发行记录 |
| `ticket_hash` | String(64) | 浏览器凭证 SHA-256，唯一 |
| `openid_hash` | String(64) | 授权用户 |
| `viewer_cookie_hash` | String(64) | 订阅号/公共模式访客标识 |
| `expires_at` | DateTime | 默认 10 分钟 |
| `used_at` | DateTime | 首次兑换时间 |
| `created_at` | DateTime | |

索引 `(link_id, created_at)`、`(expires_at)`。消费使用 `UPDATE ... WHERE used_at IS NULL AND expires_at > NOW()`，受影响行数为 1 时视为成功。

`wechat_album_link_events`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | Integer PK | |
| `link_id` | FK | |
| `event_type` | String(24) | `issue` / `open` / `wechat_guide` / `browser_ticket_issue` / `browser_ticket_use` / `browser_ticket_fail` / `oauth_ok` / `oauth_denied` / `code_ok` / `code_fail` / `session_exchange` / `revoke` |
| `viewer_hash` | String(64) | 访客标识 |
| `ip` | String(64) | 管理端可见 |
| `ip_hash` | String(64) | 聚合用 |
| `user_agent` | String(512) | |
| `detail_json` | JSON | 失败原因、相册、模式等 |
| `created_at` | DateTime | |

索引 `(link_id, created_at)`、`(created_at)`。明细保留 180 天，按日聚合表保留长期数据。

`wechat_album_pending_selections`

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | Integer PK | |
| `account_id` | Integer | |
| `openid_hash` | String(64) | |
| `options_json` | JSON | 绑定的 `id/name/keyword` 列表 |
| `expires_at` | DateTime | 默认 5 分钟 |
| `created_at` | DateTime | |

### MongoDB

`album_sessions`

| 字段 | 类型 | 说明 |
|------|------|------|
| `album` | ObjectId | 相册 |
| `token_hash` | String | 会话令牌 SHA-256，唯一 |
| `entry_jti` | String | 入口令牌 ID，唯一 |
| `link_id` | Number | SQ 发行记录 |
| `viewer_hash` | String | 访客标识 |
| `date_mode` | String | |
| `cutoff` | Date / null | `createdAt < cutoff` |
| `day_start` / `day_end` | Date / null | `same_day_only` 使用 |
| `expires_at` | Date | TTL 索引 |
| `created_at` | Date | |

`album_link_views`

| 字段 | 类型 | 说明 |
|------|------|------|
| `link_id` | Number | |
| `viewer_hash` | String | |
| `date_key` | String | `YYYY-MM-DD`，上海时区 |
| `count` | Number | |
| `first_at` / `last_at` | Date | |
| `ip_hash` / `ua_hash` | String | |

唯一索引 `(link_id, viewer_hash, date_key)`。

## Flows

### 发行链接

```mermaid
sequenceDiagram
    participant U as "微信用户"
    participant WX as "公众号"
    participant SQ as "SQ"
    participant DB as "MySQL"
    U->>WX: "发送关键词或点击菜单"
    WX->>SQ: "XML 回调"
    SQ->>DB: "匹配绑定并计算主题"
    SQ->>DB: "创建或复用发行记录"
    SQ->>DB: "写入一次性验证码哈希"
    SQ-->>WX: "文本回复短链和验证码"
    WX-->>U: "展示消息"
```

关键词处理顺序：精确匹配绑定 → 包含匹配绑定 → 默认入口词回复相册列表 → 普通 `wechat_keywords`。菜单 `CLICK` 按 `EventKey` 精确匹配绑定；未匹配时交回原有事件处理。

### 认证服务号访问

```mermaid
sequenceDiagram
    participant U as "用户浏览器"
    participant SQ as "SQ 短链"
    participant WX as "微信 OAuth"
    participant STB as "STB"
    participant MG as "MongoDB"
    U->>SQ: "GET /album-entry/{token}"
    SQ->>SQ: "校验短链与绑定"
    SQ-->>U: "302 微信授权"
    U->>WX: "snsapi_base 授权"
    WX-->>SQ: "code + state"
    SQ->>WX: "换取 openid"
    SQ->>SQ: "比较 openid HMAC"
    SQ-->>U: "302 /a/{code}?t=entryJWT"
    U->>STB: "打开相册"
    STB->>MG: "校验 jti 唯一并创建会话"
    STB-->>U: "返回会话令牌"
    U->>STB: "图片与手记请求"
    STB->>MG: "按 cutoff 查询"
    STB-->>U: "截止范围内内容"
```

### 订阅号访问

```mermaid
sequenceDiagram
    participant U as "用户浏览器"
    participant SQ as "SQ 短链"
    participant STB as "STB"
    U->>SQ: "GET /album-entry/{token}"
    SQ-->>U: "验证码输入页"
    U->>SQ: "POST /code 提交 6 位验证码"
    SQ->>SQ: "原子消费验证码"
    SQ-->>U: "302 /a/{code}?t=entryJWT"
    U->>STB: "打开相册并交换会话"
    STB-->>U: "截止范围内内容"
```

订阅号验证码只证明访问者持有消息中的验证码，不证明打开浏览器的微信 openid。设计把这一限制写入页面提示与运营说明，避免误认为强身份校验。

### 关闭微信内打开

```mermaid
sequenceDiagram
    participant U as "微信内用户"
    participant SQ as "SQ 短链"
    participant WX as "微信 OAuth"
    participant B as "外部浏览器"
    participant STB as "STB"
    U->>SQ: "打开短链"
    SQ->>SQ: "检测微信 UA 与开关"
    alt 认证服务号
        SQ-->>U: "302 微信授权"
        U->>WX: "snsapi_base"
        WX-->>SQ: "openid"
        SQ->>SQ: "签发浏览器凭证"
        SQ-->>U: "浏览器打开引导页"
        U->>B: "右上角在浏览器打开"
        B->>SQ: "GET 短链?bt=凭证"
        SQ->>SQ: "原子消费凭证"
        SQ-->>B: "302 相册入口令牌"
        B->>STB: "交换会话并加载内容"
    else 订阅号
        SQ-->>U: "浏览器打开引导页"
        U->>B: "在浏览器打开"
        B->>SQ: "验证码页面"
        B->>SQ: "提交验证码"
        SQ-->>B: "302 相册入口令牌"
        B->>STB: "交换会话并加载内容"
    end
```

引导页不返回相册标题、图片、统计或成员信息。外部浏览器没有浏览器凭证时，按用户模式进入验证码页面；`daily_public` 直接进入公共短链。

### 会话交换与截止过滤

入口 JWT 载荷：

```json
{
  "sub": "album-entry",
  "aud": "stb-album",
  "albumId": "670f0b6f0f0f0f0f0f0f0f0f",
  "bindingId": 12,
  "linkId": 345,
  "viewerHash": "hmac-sha256-value",
  "dateMode": "before_today_keep",
  "cutoff": "2026-10-24T00:00:00+08:00",
  "dayStart": null,
  "dayEnd": null,
  "jti": "random-32-byte-id",
  "iat": 1770000000,
  "exp": 1770000300
}
```

1. STB 验证入口 JWT：`sub=album-entry`、`aud=stb-album`、`albumId` 匹配、`exp` 未过期、`jti` 首次出现；SQ 每次跳转生成新的 `jti`。
2. STB 在 `album_sessions` 插入会话；`entry_jti` 唯一索引保证入口令牌只交换一次。
3. STB 返回会话令牌、`cutoff`、`day_start/day_end`、`expires_at`。
4. 后续请求携带会话令牌，`authorizeAlbumAccess` 识别会话并返回 `{ cutoff, dayStart, dayEnd, linkId }`。
5. `images`、`notes`、统计与封面回退统一追加时间条件。

时间条件：

```text
before_today_keep / before_today_expire / before_issue_keep:
  createdAt < cutoff

same_day_only:
  createdAt >= dayStart AND createdAt < dayEnd
```

所有时间使用 `Asia/Shanghai` 计算，Mongo 中以 UTC `Date` 存储。前端展示时转换回上海时区。

## Correctness Properties

1. **截止不变式**：任何携带 `cutoff` 的响应，返回的每条图片与手记都满足 `createdAt < cutoff`；`same_day_only` 会话返回的每条记录都满足 `dayStart <= createdAt < dayEnd`。
2. **计数一致**：`total`、照片数、视频数与同一次查询的过滤条件一致，不包含截止点之后的数据。
3. **主题唯一**：同一 `(binding_id, period_key, subject_hash)` 只存在一条发行记录；并发发行由数据库唯一约束收敛。
4. **一次性交换**：同一入口令牌的 `jti` 只允许创建一条 STB 会话；并发交换最多一个成功。
5. **一次性验证码**：同一验证码最多成功消费一次；尝试次数在事务内递增，失败次数达到上限后状态为 `locked`。
6. **相册绑定不可变**：短链、入口令牌与会话都绑定发行记录中的 `album_id`，请求参数无法改变目标相册。
7. **权限最小化**：有效会话只增加相册读取能力，不增加上传、编辑、删除、审批能力。
8. **时间可复现**：同一发行记录在任意服务器上计算出的截止点一致，不依赖本地时区。
9. **撤销即时生效**：绑定停用或发行记录撤销后，新的短链请求与新的入口令牌交换被拒绝；已建立的会话按会话过期时间结束。
10. **错误页无内容**：过期、已使用、无权限、绑定停用页面不返回相册图片、标题、统计或成员信息。
11. **开关一致**：`in_wechat_browsing=false` 时，微信 UA 请求不会直接进入 STB；外部浏览器请求不会再次展示微信引导。
12. **凭证一次性**：浏览器凭证最多成功兑换一次，且只对签发时的 `link_id` 与身份有效。

## Error Handling

| 场景 | 处理 |
|------|------|
| 短链不存在或哈希未命中 | 返回 404 通用页面，不区分不存在与已删除 |
| 短链过期 | 返回 410 页面，提示回公众号重新获取 |
| 绑定停用、账号停用 | 返回 410 页面，记录 `open` 失败事件 |
| 服务号 OAuth 拒绝 | 返回 403 页面，记录 `oauth_denied` |
| OAuth openid 不匹配 | 返回 403 页面，不签发入口令牌 |
| 订阅号验证码错误 | 返回剩余尝试次数；达到 5 次后返回 429 并锁定 |
| 验证码过期或已使用 | 返回 410 页面，提示重新获取 |
| 入口令牌过期、已交换、相册不匹配 | STB 返回 401/403，前端展示重新获取提示 |
| 关闭微信内打开且请求来自微信 UA | 返回引导页，不加载相册内容 |
| 浏览器凭证过期、已使用、不匹配 | 返回引导页，提示从公众号重新获取链接 |
| 相册被删除 | STB 返回 404，短链页面展示相册不可用 |
| STB 会话交换失败 | 前端展示重试按钮，不加载相册内容 |
| 事件回传失败 | STB 记录日志并继续服务，SQ 统计以短链打开事件兜底 |
| 并发重复回调 | 按 `MsgId` 去重，复用已发行记录 |
| 数据库唯一冲突 | 捕获后重查发行记录，返回已有短链并轮换验证码 |

## Security and Privacy

- 短链令牌使用 32 字节随机量，数据库保存 SHA-256；入口 JWT 使用 HS256 与 `ALBUM_LINK_SECRET`，密钥长度至少 32 字节。
- 验证码使用 HMAC-SHA256，绑定 `link_id + code + 随机盐`，比较使用常量时间函数；验证码只通过公众号消息发送。
- openid 使用 HMAC 后入库，管理端展示前 4 位与后 4 位；原始 openid 只存在于回调处理内存与微信 API 请求。
- 入口令牌放在查询参数中，STB 前端交换成功后立即 `history.replaceState` 清理，并设置 `Referrer-Policy: no-referrer`。
- Nginx 对 `/api/wechat/album-entry/` 关闭访问日志中的原始路径，或使用脱敏日志格式，避免短链令牌进入日志。
- 短链入口、验证码提交、OAuth 回调按 IP 与短链维度限流；10 分钟内 20 次无效请求触发 10 分钟封禁。
- 跳转目标只来自绑定记录的 `album_base_url` 与 `album_id`，并对协议与 host 做白名单校验。
- 浏览器凭证使用 32 字节随机量，数据库保存 SHA-256，绑定 `link_id` 与身份，10 分钟有效且只消费一次；引导页同样设置 `no-referrer`。
- 统计事件保留 180 天；按日聚合计数长期保留。管理员可按绑定撤销单条链接。
- 专属链接放行私域相册属于显式授权行为，绑定创建、修改、撤销写入操作日志。

## Deployment

新增环境变量：

| 变量 | 服务 | 说明 |
|------|------|------|
| `ALBUM_LINK_SECRET` | SQ、STB | 入口 JWT 共享密钥，至少 32 字节 |
| `SQ_PUBLIC_BASE` | SQ | 短链与 OAuth 回调的公网基地址 |
| `SQ_INTERNAL_BASE` | STB | STB 回传事件使用，默认 `http://172.19.0.1:18000` |
| `SQ_INTERNAL_TOKEN` | SQ、STB | 内部事件接口令牌 |
| `STB_PUBLIC_URL` | SQ | 相册公开站点，默认 `https://stb.wo58.cn` |
| `WECHAT_OAUTH_ENABLED` | SQ | 认证服务号网页授权开关 |

部署步骤：

1. SQ 新增模型后由 `_ensure_wechat_tables` 自动建表；MongoDB 新增 `album_sessions` 的 TTL 索引与 `entry_jti` 唯一索引。
2. STB 重启后加载 `AlbumSession` 与 `AlbumLinkView` 模型，确认索引创建成功。
3. Nginx 将 `SQ_PUBLIC_BASE` 的 `/api/wechat/album-entry/` 与 `/api/wechat/album-oauth/` 反代到 SQ，禁用缓存并配置脱敏日志；日志脱敏覆盖 `bt` 浏览器凭证参数。
4. 公众号后台配置：消息回调沿用现有地址；认证服务号把 `SQ_PUBLIC_BASE` 的域名加入网页授权域名；菜单使用 `click` 类型并填写绑定页给出的 `menu_key`。
5. 管理端先创建绑定并生成测试短链，用服务号与订阅号各跑一次完整访问。
6. 观察 `wechat_album_link_events` 与 STB 会话集合，确认统计与截止过滤生效。

## Test Strategy

### 单元测试

- 三种地址模式的 `period_key`、`subject_hash` 计算与同日复用。
- 四种日期模式的截止点、次日过期、永久模式兼容校验。
- `Asia/Shanghai` 跨日边界：23:59:59 与 00:00:00。
- 验证码 HMAC、常量时间比较、5 次锁定、过期与一次性消费。
- 入口 JWT 的签名、过期、`albumId` 不匹配、`jti` 重放。
- 短链随机性、哈希存储、撤销状态。

### 集成测试

- 关键词精确/包含匹配、默认入口词列表、编号选择、5 分钟过期。
- 菜单 `CLICK` 事件与 `MsgId` 重复回调。
- 服务号 OAuth mock：openid 匹配、openid 不匹配、授权拒绝。
- 订阅号验证码页：正确、错误、锁定、过期、重复提交。
- STB 会话交换：成功、重放、过期、相册不匹配。
- STB 图片/手记/统计/封面回退的截止过滤，包含空结果。
- 私域相册通过会话只读访问，上传与编辑接口仍拒绝。
- 统计聚合：发行数、打开数、独立访客、失败数、180 天清理。
- 微信 UA 检测、开关开启/关闭、服务号授权后引导、订阅号引导、外部浏览器凭证兑换、凭证过期/重放。

### 端到端测试

- 管理端创建多相册绑定、切换模式、生成测试链接。
- 认证服务号 mock OAuth 打开链接，验证只显示截止点之前的内容。
- 订阅号验证码打开链接，刷新后会话保持，换浏览器后需重新获取。
- 旧链接在 `before_today_expire` 模式次日失效，在 `before_today_keep` 模式有效期内继续可用。
- 关闭微信内打开后，微信 UA 只看到引导页；在外部浏览器打开后正常进入相册。
- 统计页趋势与明细和实际访问一致。

### 回归范围

- 现有公开相册 `/a/:code`、域名相册 `/:slug`、密码解锁、访问申请与白名单。
- 现有公众号关键词、消息、渠道二维码与回调验签。
- 现有 `x-album-access-token` 密码解锁会话。

## Limitations

- 订阅号验证码是持有校验，无法阻止拿到链接和验证码的人在首次使用前转发；需要严格 openid 校验时使用认证服务号。
- 日期截止作用于相册列表、手记、统计与封面回退；用户已经拿到的图片直链不受本功能控制。
- 公众号自定义菜单由运营者手动配置，系统不自动创建或覆盖菜单。
- 一个微信开发者平台账号只能绑定一个公众号不限制本系统管理多个公众号账号；每个账号需要独立 AppID/AppSecret。

## References

- [requirements.md](./requirements.md)
- [STB 相册公开接口](../../../server/src/routes/public.js)
- [STB 相册模型](../../../server/src/models/Album.js)
- [STB 相册详情页](../../../view/src/views/album-detail/index.vue)
- [STB 相册短链](../../../view/src/stores/url.ts)
- [公众号消息处理](../../../xhs/backend/app/services/wechat/messages.py)
- [公众号 HTTP 路由](../../../xhs/backend/app/api/wechat/router.py)
- [公众号数据模型](../../../xhs/backend/app/models/wechat.py)
- [公众号前端 Shell](../../../xhs/frontend/src/components/layout/wechat-app-shell.tsx)
- [公众号前端 API](../../../xhs/frontend/src/lib/api.ts)
- [架构文档](../../../.monkeycode/docs/ARCHITECTURE.md)
