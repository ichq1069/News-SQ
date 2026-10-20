# 抖音平台接入（Douyin Hub）

Feature Name: douyin-hub
Updated: 2026-10-16

## Description

在 XHS All-in-One 后台启用抖音平台，以**独立工作区**形态接入：平台中心页（`/platform-select`）抖音卡片启用后点击进入抖音专属工作区（独立侧边栏 + 页面组，路由前缀 `/platforms/douyin/`），与小红书工作区分离；提供账号管理（Cookie/扫码/验证码三种登录）、作者主页作品采集、关键词作品采集、抖音作品浏览。抖音 API 能力以 vendor 方式集成自 `ichq1069/DouYin_Spider`（纯 Python 签名 + Cookie 鉴权），复用现有 `platform` 抽象与 `Note`/`PlatformAccount` 数据模型，不引入新表。跨平台融合中心另行规划。

## Architecture

```mermaid
graph TD
    subgraph frontend["前端 (React)"]
        pcenter["/platform-select 平台中心<br/>抖音卡片 Active"]
        dyshell["DouyinAppShell 抖音专属侧边栏<br/>账号 / 主页采集 / 关键词采集 / 抖音作品"]
        accPage["/platforms/douyin/accounts 账号页"]
        crawlPage["/platforms/douyin/crawl 采集页"]
        searchPage["/platforms/douyin/search 关键词页"]
        worksPage["/platforms/douyin/works 抖音作品页"]
    end

    subgraph backend["XHS 后端 (FastAPI)"]
        dyapi["app/api/platforms/douyin/*<br/>accounts/login/crawl/search"]
        adapter["app/platforms/douyin/<br/>loader + adapter + normalize + ingest"]
        vendor["backend/vendor/douyin_spider/<br/>dy_apis/ builder/ utils/ static/"]
    end

    subgraph douyin["抖音开放接口"]
        web["www.douyin.com /aweme/v1/web/*<br/>passport 登录接口"]
    end

    pcenter --> dyshell
    dyshell --> accPage & crawlPage & searchPage & worksPage
    accPage & crawlPage & searchPage --> dyapi
    worksPage --> dyapi
    dyapi --> adapter
    adapter --> vendor
    vendor --> web
```

集成决策：**vendor 进后端**。`backend/vendor/douyin_spider/` 保留上游目录结构（顶级包 `dy_apis`/`builder`/`utils`/`static`），由 `loader.py` 在导入前将该目录插入 `sys.path[0]`，上游代码零修改，便于后续按 commit 同步升级。不 vendor：`dy_live/`（直播）、`douyin_recv_msg.py`（私信）、`douyin_creator_api.py`（发布）、`quick_publish.py`、`newsign/`（已废弃的 Node 签名）。

## Components and Interfaces

### 后端

| 组件 | 职责 |
|------|------|
| `backend/vendor/douyin_spider/` | 上游代码 vendored：`dy_apis/douyin_api.py`（数据接口）、`dy_apis/login_api.py`（三种登录）、`builder/`、`utils/`（签名与 http）、`static/`（protobuf 生成码） |
| `app/platforms/douyin/loader.py` | 一次性将 vendor 目录插入 `sys.path`；导入前检查 `dy_apis`/`utils`/`builder`/`static` 顶级名冲突并报错；提供 `load_apis()` 返回 `(DouyinAPI, DYLoginApi)` |
| `app/platforms/douyin/adapter.py` | 面向业务的薄封装：`bootstrap_from_cookie(cookie_str)`（含 UIFID 校验）、`get_qr_login()`/`poll_qr(token)`、`send_sms(phone)`/`phone_login(phone, code)`、`fetch_user_works(user_url, max_cursor)`、`fetch_work_detail(url)`、`search_works(query, offset, ...)`；统一将上游异常翻译为 `DouyinAdapterError(message, risk=...)` |
| `app/platforms/douyin/normalize.py` | `work_info_to_row()`：`handle_work_info` 输出 → 入库行（note_id/title/content/author/raw_json）；`search_card_to_row()`：搜索卡片 → 同构行（封面/统计字段对齐） |
| `app/platforms/douyin/ingest.py` | `upsert_works(db, user_id, account_id, rows)`：按 `(user_id, platform='douyin', note_id)` 判重入库；**图片全量入库**：封面与图集图片下载到本地媒体目录并写 `NoteAsset(asset_type="image")`（带 Referer 头下载，单资产失败跳过并计数不阻断入库）；视频不下载，`NoteAsset(asset_type="video")` 仅记录远程 url（`local_path` 留空），供后续按需拉取 |
| `app/api/platforms/douyin/accounts.py` | 账号 CRUD：创建（Cookie 粘贴，走 `bootstrap_auth` 校验后加密存 `AccountCookieVersion`）、列表（脱敏）、删除、连通性测试 |
| `app/api/platforms/douyin/login.py` | 扫码：`POST /qr` 起后台线程跑 `qrcode_login(timeout=300, show_qr=False, on_qrcode=...)`，返回 `{session_id, qr_url}`；`GET /qr/{session_id}/status` 轮询（pending/最新 qr_url/confirmed+新账号 id/expired/error）。验证码：`POST /sms/send {phone}`（bootstrap strict + send_sms_code，返回 `{session_id}`）、`POST /sms/login {phone, code, session_id}`（同一 auth 提交）。会话态存进程内 dict（session_id→auth+状态），TTL 10 分钟，重启丢失由前端重新发起 |
| `app/api/platforms/douyin/crawl.py` | `POST /user-works`：主页链接 + account_id + max_cursor（**分页加载更多**，单页 18 条）+ `save` 开关；响应 `{items, max_cursor, has_more, created, skipped, assets_failed, user}`。`POST /work-detail`：单作品详情预览。`POST /work-media/resolve`：按需重新解析视频播放地址（`get_work_info` 取最新 `play_addr`，过期失效时前端播放走此接口；同时刷新 `raw_json.video_url`） |
| `app/api/platforms/douyin/search.py` | `GET /works`：列已入库抖音作品（复用 `platform=douyin` 的 `Note` 分页查询，供抖音作品页）。`POST /works/search`：关键词 + account_id + offset + 筛选（排序/时长/类型可选透传），响应 `{items, offset, has_more}`。`POST /works/ingest`：勾选作品（原始行列表或 aweme_id 列表）入库 |

路由统一挂 `app.include_router(..., prefix="/api/douyin")`，与 `/api/xhs/*` 并列；全部端点要求 Bearer 认证（复用 `get_current_user`）。

### 前端

| 组件 | 职责 |
|------|------|
| `core/platforms.py` + `lib/platforms.ts` | 抖音 `enabled=True, status="enabled"`（替换 `coming_soon`） |
| `pages/platform-select/platform-select-page.tsx` + `components/layout/platform-selector.tsx` | 平台中心抖音卡片变 Active；`enabled` 分支已自动指向 `/platforms/${id}/dashboard`，抖音工作区首页路由即落此路径 |
| `components/layout/douyin-app-shell.tsx`（新） | 抖音专属侧边栏壳：Logo「Spider Douyin」返回平台中心 + 折叠 + 菜单（账号 UserOutlined、主页采集 HomeOutlined、关键词采集 SearchOutlined、抖音作品 PlaySquareOutlined）+ 底部设置/任务/日志/模型/退出（与 XHS 壳一致的通用项）；菜单项路由前缀 `/platforms/douyin/` |
| `app/router.tsx` | `/platforms/douyin/*` 路由包在 `DouyinAppShell` 内（与 XHS 的 `AppShell` 并列两套壳）；首页路由 `/platforms/douyin/dashboard` → 重定向到 `/platforms/douyin/accounts` |
| `pages/platforms/douyin/douyin-accounts-page.tsx` | 账号列表 + 三种添加方式（Cookie 表单 / 扫码弹层轮询 / 手机验证码两步表单），复用账号矩阵卡片风格 |
| `pages/platforms/douyin/douyin-crawl-page.tsx` | 参考 XHS pickup 视图：账号选择 + 主页链接输入 + 作品列表（封面/标题/类型/统计）+ 分页加载更多 + 判重跳过计数 + 入库 + 跳转抖音作品页 |
| `pages/platforms/douyin/douyin-search-page.tsx` | 关键词搜索 + 分页加载 + 勾选入库，风格对齐 XHS 发现页 |
| `pages/platforms/douyin/douyin-works-page.tsx` | 抖音工作区作品页：仅列 `platform=douyin` 作品卡片（封面/标题/作者/统计/原作品外链）；图集展示本地资产；视频播放走 `/work-media/resolve` 重解析后播放 |
| `lib/api.ts` + `types/index.ts` | `DouyinAccount`、`DouyinWorkRow` 及上述端点函数 |

### DouYin_Spider 集成细节（实施参考）

vendor 源已 clone 到 `/tmp/opencode/DouYin_Spider`。关键调用约定：

- **构造 Auth**：`builder.auth.DouyinAuth.from_cookie(cookie_str, ticket=, ts_sign=, client_cert=, private_key=, dtrait_blob=, session_dtrait=, bootstrap_creator=False)`；序列化用属性 `auth.cookie_str`（property，自动同步）
- **扫码登录**：`DYLoginApi.bootstrap_auth(cookie_str="")` → `get_qrcode(auth)` 返回 `{data:{token, qrcode_index_url}}` → 轮询 `check_qrcode(auth, token)` 返回 `{data:{status: new|scanned|confirmed|expired, redirect_url}}` → confirmed 后 `DYLoginApi._follow_login_redirect(auth, redirect_url)`；完整阻塞式流程 `auth.qrcode_login(timeout=300, show_qr=False, on_qrcode=cb)`（含换码/限频退避，适合后台线程 + 回调推码给前端）
- **验证码登录**：两步同一 auth——`DYLoginApi.bootstrap_auth(cookie_str="", strict=True)` → `send_sms_code(auth, phone)` → `phone_login(auth, phone, code)`；高层入口 `DouyinAuth.open(login_type="phone", phone=, code=None, auth=)` 返回 `(auth, response)`，提交验证码用 `DouyinAuth.from_phone_login(phone, code, auth=auth)`
- **数据接口**（均为 `@staticmethod`，auth 作首参）：`DouyinAPI.get_user_work_info(auth, user_url, max_cursor)` 返回 raw dict（`aweme_list`/`max_cursor`/`has_more:1|0`）；`get_user_all_work_info` 内部循环分页；`get_work_info(auth, url)`；`get_user_info(auth, user_url)`；`search_general_work(auth, query, sort_type, publish_time, offset, ...)`；`search_some_general_work`；`search_user`
- **归一化**：`utils.data_util.handle_work_info(aweme_item)` 输出 `{work_id, work_url, work_type: "图集"|"视频", title, desc, digg_count, comment_count, collect_count, share_count, video_addr, images[], topics[], create_time, video_cover, user_url, user_id, nickname, author_avatar, user_desc, follower_count, ...}`；本项目 `normalize.py` 自写防御版（`images`/`statistics`/`text_extra` 缺键不抛）
- **登录态持久化**（无新表）：扫码/验证码成功后序列化 JSON bundle 写 `AccountCookieVersion.encrypted_cookies`（经 `encrypt_text`）：`{cookie: auth.cookie_str, ticket, ts_sign, client_cert, private_key, dtrait_blob, session_dtrait}`；加载时 `from_cookie` 按 bundle 重建 auth
- **进程内登录会话**：扫码/验证码中间态 auth 存模块级 dict（token/session_id → auth + 状态），TTL 10 分钟清理；QR 用后台线程跑 `qrcode_login` + `on_qrcode` 回调更新最新码 URL
- **风控**：`check_risk_response(resp)` 在各数据接口内部调用，拦截时抛异常，adapter 捕获翻译为 `DouyinAdapterError`
- **媒体下载**：抖音 CDN 需带 `Referer: https://www.douyin.com/`；封面/图集下载到现有媒体目录写 `NoteAsset(asset_type="image")`，单资产失败跳过计数

## Data Models

无新表。字段映射：

| 数据 | 落点 |
|------|------|
| 抖音账号 | `PlatformAccount`：`platform="douyin"`、`sub_type="web"`、`nickname`/`avatar_url`/`external_user_id`(sec_uid) 来自 `get_user_info`（本人主页）验证、`status`（active/expired/risk）+ `status_message`；登录态存 `AccountCookieVersion.encrypted_cookies`（`encrypt_text`），内容为 JSON bundle `{cookie, ticket, ts_sign, client_cert, private_key, dtrait_blob, session_dtrait}` |
| 作品 | `Note`：`platform="douyin"`、`platform_account_id`=来源账号、`note_id`=aweme_id、`title`=desc 截断 512、`content`=desc、`author_name`=nickname、`author_id`=sec_uid、`raw_json`=归一化作品结构 |
| 媒体资产 | `NoteAsset`：封面与图集图片 `asset_type="image"`（`url` + `local_path` + 排序），视频 `asset_type="video"`（仅 `url`，无本地文件）；视频过期由 `/work-media/resolve` 重解析后更新 url |
| `raw_json` 约定 | `{work_type: "video"/"images", work_url, video_url, cover_url, image_urls[], digg_count, comment_count, collect_count, share_count, create_time, topics[], author_avatar, user_url, ...}`（`normalize.py` 唯一定义点） |

## Correctness Properties

1. **幂等入库**：同一 `(user_id, platform='douyin', note_id)` 重复入库只计 `skipped`，主数据与资产不重复下载
2. **UIFID 前置校验**：Cookie 粘贴保存前检查含 `UIFID`，缺失即拒绝并提示来源要求；`bootstrap_auth` 失败同样拒绝
3. **风控透传**：`check_risk_response` 抛出的拦截信息原样进入 API 错误响应与账号 `status_message`
4. **登录态归属**：扫码/验证码成功产出的 Cookie 仅写入当前用户的账号记录；账号操作校验 `user_id` 归属
5. **媒体下载容错**：抖音 CDN 下载必须带 Referer；单张图片失败计入 `assets_failed` 并继续，作品主记录保持入库；视频外链过期属预期，经 `/work-media/resolve` 重解析恢复，作为后期融合中心的统一媒体刷新入口
6. **vendor 隔离**：`loader` 只在 `sys.path` 无同名顶级包冲突时注入；vendor 目录升级以整目录替换 + 冒烟测试为单位
7. **XHS 回归不破坏**：抖音路由与模型改动不触碰 `/api/xhs/*` 行为；全量 pytest 保持既有基线（5 个已知预先存在失败）

## Error Handling

| 场景 | 处理 |
|------|------|
| Cookie 缺 UIFID / bootstrap 失败 | 400 + 指引文案（从已登录 www.douyin.com 完整复制） |
| 二维码过期 | 轮询返回 `expired`，前端提示刷新；token 10 分钟 TTL 清理 |
| 验证码错误/超限 | 透传 passport 错误码文案 |
| 采集中风控（Uifid Not Found 等） | 207 风格：已入库部分保留，响应带 `error` 字段，前端 Alert 展示 |
| vendor 导入失败（依赖缺失） | 模块导入时抛明确错误；/api/douyin/* 返回 503 + 安装指引 |
| 上游 API 结构变化 | normalize 层 KeyError → 502「抖音接口结构变化」，raw_json 保留原始数据便于排查 |

## Test Strategy

- **后端 pytest**（追加至 `tests/backend/test_api.py` 或独立 `tests/backend/test_douyin.py`）：
  - Fake `DouyinAPI`/`DYLoginApi`（monkeypatch `adapter` 模块属性）：Cookie 创建校验（缺 UIFID 拒绝）、扫码状态机、验证码登录、主页采集入库幂等（created/skipped 计数）、搜索入库、风控错误透传、跨用户账号隔离
  - normalize 单测：`work_info_to_row`/`search_card_to_row` 字段完整性
- **部署冒烟**：重启后 health 200；`/api/douyin/accounts` 401→登录 200；真 Cookie 走通主页采集入库并在内容库以 platform=douyin 筛出；XHS 既有 4 个新测试保持通过
- **前端**：服务器 `npx tsc --noEmit && npm run build`；三页面路由 200

## References

[^1]: https://github.com/ichq1069/DouYin_Spider - 抖音 API vendor 源（dy_apis/douyin_api.py 全量接口、login_api.py 三种登录、纯 Python 签名）
[^2]: /tmp/opencode/DouYin_Spider/utils/data_util.py#L28 - `handle_work_info` 作品归一化结构
[^3]: 当前工作区 /workspace/xhs/backend/app/models/note.py#L21 - Note 模型（platform 字段与 raw_json）
[^4]: 当前工作区 /workspace/xhs/backend/app/api/accounts.py#L162 - 账号 Cookie 加密存储链路（AccountCookieVersion + encrypt_text）
[^5]: 当前工作区 /workspace/xhs/backend/app/core/platforms.py#L35 - 平台元数据（抖音 coming_soon 待启用）
