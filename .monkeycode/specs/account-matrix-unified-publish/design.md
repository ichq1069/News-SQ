# 技术设计：账户矩阵 + 统发模块

Feature Name: account-matrix-unified-publish
Updated: 2026-11-29
Status: Confirmed

## Description

在 SQ 中新增：

1. **账户矩阵**：后台 CRUD + 公开矩阵页 `/matrix` + 后台预览；访问/点击/二维码展示统计；可选扫码统计。
2. **账号互绑**：公众号、小程序、各平台账号之间的绑定关系，服务矩阵跳转与统发聚合。
3. **统发模块（unified_publish）**：嵌入 GitHub [social-auto-upload](https://github.com/ihmily/social-auto-upload) 作为多平台自动上传引擎之一，包装为 SQ「统发」；首期目标：**微信公众号 + 小红书 + 微博 + 抖音**。
4. **屏蔽快手入口**：平台选择页与菜单不展示快手。

已确认选型：

| 决策点 | 结论 |
|--------|------|
| 开源引擎 | social-auto-upload（Python + Playwright） |
| 首期平台 | 公众号、小红书、微博、抖音 |
| 矩阵页 | 公开落地页 + 后台预览与统计 |

## Architecture

```mermaid
flowchart TB
  subgraph public
    M[/matrix 公开矩阵页/]
  end
  subgraph admin
    AM[矩阵管理]
    AS[矩阵统计]
    BD[账号互绑]
    UP[统发控制台]
    WD[微信草稿页同步发布入口]
  end
  subgraph backend
    API_M[api/matrix]
    API_U[api/unified_publish]
    SVC_M[services/matrix]
    SVC_U[services/unified_publish]
    SAU[vendor/social-auto-upload 适配层]
    NAT[原生适配器 xhs/weibo/wechat]
  end
  M -->|浏览/点击/二维码曝光| API_M
  AM --> API_M
  AS --> API_M
  WD --> UP
  UP --> API_U
  API_U --> SVC_U
  SVC_U --> SAU
  SVC_U --> NAT
  SAU -->|Playwright 会话| P1[(抖音等)]
  NAT --> P2[(公众号/小红书/微博)]
```

### 模块边界

| 模块 | 路径建议 | 职责 |
|------|----------|------|
| 矩阵 API | `backend/app/api/matrix.py` | 公开读 + 管理写 + 统计写 |
| 矩阵服务 | `backend/app/services/matrix.py` | CRUD、统计聚合、二维码事件 |
| 统发 API | `backend/app/api/unified_publish.py` | 任务创建/查询/重试 |
| 统发服务 | `backend/app/services/unified_publish/` | 编排、适配器注册、状态机 |
| 原生适配 | `.../unified_publish/adapters/native_*.py` | 复用现有 xhs/weibo/wechat publish |
| SAU 适配 | `.../unified_publish/adapters/sau_*.py` | 调用 vendored social-auto-upload |
| 上游引擎 | `backend/vendor/social_auto_upload/` | 上游裁剪/子模块，保留 LICENSE |
| 前端矩阵 | `frontend/src/pages/matrix/` + 公开路由 | 公开页 |
| 前端统发 | `frontend/src/pages/unified-publish/` | 控制台；草稿页入口按钮 |
| 快手隐藏 | `platform-select-page.tsx` `HIDDEN_PLATFORM_IDS` + menu | 屏蔽入口 |

## Components and Interfaces

### 1. 矩阵账户（Admin CRUD）

- `GET /api/matrix/accounts`（管理，含禁用项）
- `POST /api/matrix/accounts`
- `PUT /api/matrix/accounts/{id}`
- `DELETE /api/matrix/accounts/{id}`
- `GET /api/matrix/public`（公开，仅 enabled，无鉴权）
- `POST /api/matrix/accounts/{id}/qr-expose` 或前端 beacon 打点

### 2. 矩阵统计

- `POST /api/matrix/events`：`page_view` | `card_click` | `qr_expose` | `scan`（scan 可带 `qrcode_id` 关联微信二维码）
- `GET /api/matrix/stats?range=`（管理）：按账户 `views/clicks/qr_exposes/scans`

事件落表 `matrix_events`（见 Data Models），扫码优先挂接已有 `wechat_qrcodes` 扫描计数；矩阵二维码曝光用独立事件。

### 3. 账号互绑

- `GET/POST/DELETE /api/matrix/bindings`：`account_ref_a`（类型+id）↔ `account_ref_b`
- 矩阵公开接口返回 `related: [{platform, name, url, qr_url}]`
- 统发目标选择时按 binding group 聚合（同组账号置顶/分组）

### 4. 统发模块

**任务模型 `unified_publish_jobs` / `unified_publish_targets`**

入口：

- `POST /api/unified-publish/jobs`
  ```json
  {
    "source_type": "wechat_draft" | "sq_draft" | "manual",
    "source_id": 123,
    "title": "...",
    "body_html": "...",
    "body_markdown": "...",
    "media_urls": ["..."],
    "targets": [{"platform": "douyin", "account_id": 1, "adapter": "sau"}]
  }
  ```
- `GET /api/unified-publish/jobs` / `GET .../{id}`
- `POST .../{id}/targets/{tid}/retry`

**适配器注册表**（能力声明，不可用则前端禁用）：

| platform | adapter | 首期 | 来源 |
|----------|---------|------|------|
| wechat | native_wechat | 是 | 现有公众号草稿/发布 |
| xhs | native_xhs | 是 | `api/platforms/xhs/creator` |
| weibo | native_weibo | 是 | `api/platforms/weibo/publisher` |
| douyin | sau_douyin | 是 | social-auto-upload `upload-video/upload-note` |
| kuaishou | — | 否 | 入口屏蔽，适配器不注册 |

**同步语义**：

1. 源草稿「同步发布」→ 打开统发台，预填内容（WeChat 草稿 HTML/图 → Markdown/媒体清单）。
2. 用户勾选目标 → 创建 job + N 条 target（`pending`）。
3. 执行器（进程内队列或 BackgroundTasks + 可重启续跑）逐 target：
   - native：调用既有 service，映射结果
   - sau：venv 内 `python -m social_auto_upload ...` 或 import 其 CLI 入口，cwd=`vendor/social_auto_upload`，cookie 目录与 SQ 账号绑定
4. target 终态：`success | failed | skipped`；job 聚合 `running|partial|success|failed`。

### 5. social-auto-upload 嵌入方式

- 上游：`https://github.com/ihmily/social-auto-upload`
- 放入 `xhs/backend/vendor/social_auto_upload/`（裁剪无关文档可保留 LICENSE/NOTICE）
- 依赖：Playwright/patchright + chromium，装在 **`/opt/xhs` 服务 venv** 或独立 `sau venv`，由配置项 `UNIFIED_SAU_VENV` 指定，避免污染主依赖
- 适配层 `sau_runner.py`：
  - 输入：platform、account_alias、files、title、desc、tags、schedule
  - 输出：结构化 `{ok, error, external_id}`
  - 超时、无头、代理与已有 SQ 浏览器代理配置对齐
- 登录态：优先复用 `platform_accounts` 中抖音等会话/cookie 导出到 SAU `cookies/` 约定路径；首期允许管理员在统发设置页粘贴/上传 cookie

### 6. 快手屏蔽

1. `platform-select-page.tsx`：`HIDDEN_PLATFORM_IDS` 加入 `"kuaishou"`
2. 检查 `app-shell` / `menu-prefs` 是否有快手项（当前无独立入口，以平台选择页为主）
3. `core/platforms.py` 保持 `enabled=False`；可选：`GET /api/platforms` 对隐藏 id 直接过滤（防 API 泄出卡片）

## Data Models

### MatrixAccount `matrix_accounts`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | PK | |
| platform | String(32) | xhs/douyin/weibo/wechat/mini/… |
| name | String(128) | 昵称 |
| bio | Text | 简介 |
| avatar_url | Text | |
| home_url | Text | 主页 |
| qr_url | Text | 二维码图 |
| sort_order | Integer | 展示序 |
| enabled | Boolean | |
| external_id | String(64) | 平台侧 id，可空 |
| bound_ref | JSON | 冗余快捷字段，权威关系在 bindings |
| created_at/updated_at | DateTime | |

### MatrixBinding `matrix_bindings`

| 字段 | 类型 |
|------|------|
| id | PK |
| a_platform / a_ref_id / a_label | 对象 A |
| b_platform / b_ref_id / b_label | 对象 B |
| enabled | Boolean |
| created_at | DateTime |

说明：`ref` 可指向 `wechat_accounts.id`、`wechat_mini_*`、`platform_accounts.id`、`matrix_accounts.id`；删除源对象时失效或级联清理。

### MatrixEvent `matrix_events`

| 字段 | 类型 |
|------|------|
| id | PK |
| account_id | FK matrix_accounts nullable |
| event_type | `page_view\|card_click\|qr_expose\|scan` |
| visitor_key | String(64) | 匿名：ip+ua hash 或已有 device/person key |
| qrcode_id | FK wechat_qrcodes nullable |
| created_at | DateTime index |

统计 API 聚合：`count(*) group by account_id, event_type, date`。

### UnifiedPublishJob / Target

**jobs**：`id, user_id, source_type, source_id, title, body_markdown, body_html, media_urls JSON, status, created_at, updated_at`

**targets**：`id, job_id, platform, adapter, account_id, status, error, external_id, attempts, updated_at`

- UNIQUE(job_id, platform, account_id)

## Correctness Properties

1. 公开矩阵接口只返回 `enabled=true`，且不含内部 secret/cookie。
2. 未注册适配器的平台不得进入 `targets` 创建成功路径（API 400）。
3. 单 target 重试不改变其它 target 状态。
4. 快手：前端入口隐藏；统发注册表无 kuaishou。
5. 矩阵事件写入失败不影响页面渲染（异步/尽力而为）。
6. SAU 子进程超时与失败必须落到 target.error，job 不得永久卡在 running（超时状态机）。
7. 微信草稿同步到公众号时避免「同步给自己造成重复发布」——默认公众号源平台可选「仍同步到其它公众号」或跳过源账号。

## Error Handling

| 场景 | 处理 |
|------|------|
| SAU 未安装/浏览器缺失 | job 创建时 capability 探测失败 → 该 adapter `unavailable`，前端灰显 |
| Cookie 失效 | target failed，提示重新登录/更新 cookie |
| 平台限流 | 429/风控文案写入 error，支持手动 retry |
| 矩阵统计打点失败 | 客户端静默；服务端 log warning |
| 绑定对象删除 | bindings.enabled=false 或删除 |

## Test Strategy

- 单测：matrix CRUD 权限、公开过滤、事件聚合、绑定清理、统发状态机、能力注册表禁用快手
- 单测：native adapter mock 调用；sau_runner mock 子进程
- 集成：微信草稿 → 创建统发 job → 两 target 并行结果聚合
- 前端 tsc；公开 `/matrix` 路由冒烟
- 生产 smoke：openapi 路径、公开页 200、快手卡片不可见

## Implementation Phases

| 阶段 | 内容 |
|------|------|
| P0 | 快手入口隐藏（立即可做） |
| P1 | 矩阵模型/CRUD/公开页/基础统计 |
| P2 | 账号互绑 + 矩阵页关联入口 |
| P3 | 统发模块骨架 + native 三端（公众号/小红书/微博） |
| P4 | vendored social-auto-upload + 抖音适配 + cookie 配置 |
| P5 | 微草稿「同步发布」入口打通 + 统计/扫码增强 |

## References

- social-auto-upload: https://github.com/ihmily/social-auto-upload
- 现有发布：`xhs/backend/app/api/publish.py`、`api/platforms/xhs/creator.py`、`api/platforms/weibo/publisher.py`、`api/wechat/router.py` drafts
- 平台注册：`xhs/backend/app/core/platforms.py`
- 平台选择隐藏：`xhs/frontend/src/pages/platform-select/platform-select-page.tsx`
- 既有 spec 风格：`.monkeycode/specs/yike-album-draft-mockup/design.md`
