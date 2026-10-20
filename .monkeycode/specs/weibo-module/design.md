# Weibo Module

Feature Name: weibo-module
Updated: 2026-10-17

## Description

在 XHS All-in-One 后台启用微博平台独立工作区，实现账号管理、主页/关键词/链接三类采集、作品浏览与图文/视频发布。API 层 vendor 集成 `ichq1069/WeiboApis` 的发布链路，采集层基于本项目原型验证的 PC 端 ajax 接口 + 访客握手方案。核心约束（2026-10-17 实测）：

| 能力 | 接口 | 认证 |
|---|---|---|
| 详情 | `weibo.com/ajax/statuses/show?id=` | 访客态可用 |
| 搜索 | `weibo.com/ajax/statuses/search?keyword=&page=` | 需登录 Cookie（访客返回空） |
| 主页翻页 | `weibo.com/ajax/statuses/mymblog?uid=&page=&since_id=` | 需登录 Cookie（访客 403） |
| 用户信息 | `weibo.com/ajax/profile/info?uid=` | 访客态可用 |
| 热搜/联想 | `weibo.com/ajax/side/hotSearch`、`side/search` | 访客态可用 |
| 发布 | `weibo.com/ajax/statuses/update` + 图床/文件平台 | 需登录 Cookie + `x-xsrf-token` |
| 移动端全系 | `m.weibo.cn/*` | 已失效（432/访客墙），弃用 |

访客握手：`POST passport.weibo.com/visitor/genvisitor2`（`cb`+`fp`）→ 响应内嵌 `SUB`/`SUBP`（域 `.weibo.com`）→ 访问 `weibo.com/` 种 `XSRF-TOKEN`/`WBPSESS`。媒体直链：图片 `pic_infos.{pid}.original`（`wx*.sinaimg.cn/orj1080/...`，HEAD 200）；视频 `page_info.media_info.mp4_720p_mp4/mp4_hd_url`（`f.video.weibocdn.com`，GET 206 可下、HEAD 403——下载只用 GET）；均需 Referer 头。

## Architecture

```mermaid
graph TD
    subgraph Frontend["前端 /platforms/weibo/*"]
        WS[微博工作区壳 WeiboShell]
        P1[账号页]
        P2[主页采集页]
        P3[关键词采集页]
        P4[链接采集页]
        P5[微博作品页]
        P6[发布页]
    end

    subgraph Backend["后端 backend/app"]
        API_ACCOUNTS[api/accounts.py platform=weibo 分支]
        API_COLLECT[api/platforms/weibo/collector.py 采集端点]
        API_PUBLISH[api/platforms/weibo/publisher.py 发布端点]
        ADAPTER[adapters/weibo/weibo_adapter.py 账号校验与健康检查]
        VENDOR[vendor/weibo_apis/ 发布链路 vendor]
        VISITOR[services/weibo_visitor.py 访客握手与会话]
        NORM[services/weibo_normalize.py 响应归一化]
        ASSET[现有资产链路 下载/云存/STB/回收站]
    end

    DB[(MySQL Note platform=weibo / NoteAsset / PlatformAccount)]

    WS --> P1 & P2 & P3 & P4 & P5 & P6
    P1 --> API_ACCOUNTS
    P2 & P3 --> API_COLLECT
    P4 --> API_COLLECT
    P5 --> API_COLLECT
    P6 --> API_PUBLISH
    API_ACCOUNTS --> ADAPTER
    API_COLLECT --> VISITOR
    API_COLLECT --> ADAPTER
    API_COLLECT --> NORM
    API_PUBLISH --> VENDOR
    NORM --> ASSET
    ASSET --> DB
    VENDOR --> DB
    ADAPTER --> DB
```

```mermaid
sequenceDiagram
    participant C as 采集/详情请求
    participant V as weibo_visitor
    participant W as weibo.com ajax
    C->>V: 获取会话（登录 Cookie 或访客态）
    alt 已登录账号
        V-->>C: Cookie + x-xsrf-token 头
    else 访客态
        V->>W: POST passport genvisitor2
        W-->>V: SUB/SUBP（内嵌响应）
        V->>W: GET weibo.com/ 种 XSRF-TOKEN
        V-->>C: 访客会话
    end
    C->>W: GET ajax/statuses/show 等
    W-->>C: JSON
    C->>V: normalize → Note/NoteAsset 入库
```

## Components and Interfaces

### 1. 平台启用（改造 `core/platforms.py`）
- `PlatformId.WEIBO` 置 `enabled=True, status="enabled"`（accent `#e6162d` 已有）

### 2. 访客握手服务 `services/weibo_visitor.py`
- `get_visitor_session() -> requests.Session`：genvisitor2 + 首页种 cookie，带进程级缓存与过期刷新（SUB 失效自动重握手）
- `VisitorSessionExpired` 异常供上层重试

### 3. 适配器 `adapters/weibo/weibo_adapter.py`（镜像 XHS adapter 形态）
- `verify_cookies(cookies_str)`：`trans_cookies` 解析 → 校验 `SUB`/`XSRF-TOKEN` → `get_self_info` 取 uid/昵称
- `get_user_info(cookies_str)`：`ajax/profile/info` 健康检查
- 供 `api/accounts.py` 导入与 `services/cookie_health.py` 分类复用（瞬时/认证判定与 XHS 同规则）

### 4. Vendor `vendor/weibo_apis/`（源 `ichq1069/WeiboApis`）
- `weibo_creator_apis.py`：图床上传（cs=CRC32+raw_md5 签名参数）、视频 init/upload/check/output 四步流、`ajax/statuses/update` 发布
- `weibo_creator_utils.py`：CRC32 表、session_id、全部请求头构造
- vendor 改造点：类内全局引用（`weiboCreaterApis`/`weiboApis`）改为实例方法自引用；请求统一走注入的 cookie 与超时

### 5. 采集端点 `api/platforms/weibo/collector.py`
- `POST /api/platforms/weibo/user-posts`：主页翻页（登录 Cookie，`since_id` 游标，`feature=0`）
- `POST /api/platforms/weibo/search`：关键词搜索（登录 Cookie，`keyword`+`page`）
- `POST /api/platforms/weibo/fetch-detail`：链接/ID 采集（解析 `weibo.com/{uid}/{mblogid}`、`m.weibo.cn/detail/{id}`、纯 ID → `ajax/statuses/show`，访客态兜底）
- `POST /api/platforms/weibo/hot-search`：热搜榜与联想（访客态，辅助关键词发现，可选）
- 所有采集响应走 `weibo_normalize` 归一后入 `Note`/`NoteAsset`，`source` 取值 `user_crawl`/`search`/`note_url`

### 6. 归一化 `services/weibo_normalize.py`
- `normalize_status(detail: dict) -> NoteFields`：id/mblogid、`text_raw`（优先）或去 HTML 的 `text`、`user.screen_name/id`、`created_at`、互动计数、`visible`、话题 `topic_struct`
- 图片：遍历 `pic_infos`，取 `original` → 回退 `largest` → `bmiddle`；处理转发（`retweeted_status` 内嵌图文并入）
- 视频：`page_info.media_info` 取 `mp4_720p_mp4` → `mp4_hd_url` → `stream_url`
- 长文：`isLongText` 时优先 `longText.longTextContent`

### 7. 发布端点 `api/platforms/weibo/publisher.py`
- `POST /api/platforms/weibo/publish/image`：正文+≤15 图+话题+可见范围 → vendor 图床逐张 → `statuses/update`
- `POST /api/platforms/weibo/publish/video`：四步流 + 转码轮询（2s 间隔、上限 60 次）→ `statuses/update`
- 任务状态入现有任务中心（`api/tasks.py` 平台维度扩展 weibo）

### 8. 前端 `/platforms/weibo/*`
- `WeiboShell`：专属侧边栏（账号/主页采集/关键词采集/链接采集/微博作品/发布），复用 douyin 工作区壳结构
- 账号页：复用 `accounts` 通用账号管理组件（platform 参数化）
- 采集三页：镜像 douyin 主页采集/关键词采集交互（预览→勾选→入库→进度）
- 微博作品页：镜像抖音作品页（过滤 `platform=weibo`）
- 发布页：图文表单（上传预览/话题 token/可见范围单选）与视频表单（上传+进度）

## Data Models

- `PlatformAccount`：`platform="weibo"`，`sub_type="pc"`；`AccountCookieVersion` 复用（`encrypted_cookies` 存完整 Cookie 串）
- `Note`：`platform="weibo"`，`note_id` 存数字 ID（`idstr`），`source ∈ {user_crawl, search, note_url}`，`author_id` 存 uid，`raw_json` 存原始 detail 摘要
- `NoteAsset`：图片下载入库；视频先存 `remote_url`（`video_url`）按需拉取；`stb_pushed_at`/云存字段复用
- `DownloadJob`：链接采集与批量下载入队复用
- 任务记录：发布任务扩展 `platform=weibo` 类型与状态字段（成功返回作品 ID/失败原因）

## Correctness Properties

1. 幂等：按 `(user_id, platform, note_id)` 唯一索引判重，重复入库跳过并计数
2. 认证分层：写操作与搜索/主页必须带登录 Cookie + `x-xsrf-token`；详情仅在 Cookie 失败时回落访客态，回落结果与登录态字段一致
3. 健康检查：仅认证类错误标过期；瞬时故障走 `cookie_health` 连续失败计数（阈值 3）
4. 媒体链路：图片下载 URL 恒带 Referer；视频只用 GET（不发 HEAD）；直链 403 走刷新重取
5. 发布原子性：图片任一上传失败即终止，不提交 `statuses/update`；四步流中断保留步骤日志
6. 翻页终止：`since_id` 缺失或接口 403 时终止，已完成分页保持入库

## Error Handling

| 场景 | 信号 | 处理 |
|---|---|---|
| 登录态失效 | 接口 401/未登录语义、写接口 XSRF 失败 | 任务失败 + 账号状态提示更新 Cookie |
| 风控拦截 | 搜索空结果（`ok=1,total=0`）连续出现、403 | 任务提示风控，建议稍后/换账号 |
| 访客握手失败 | genvisitor2 非 `retcode=20000000` | 重试 1 次后报错，详情类任务提示检查网络 |
| 视频认证门槛 | `user need identity authentication` | 任务失败态 + 引导微博认证 |
| 转码超时 | 轮询 60 次 data 仍空 | 任务超时失败，保留 upload_id/media_id |
| 图片 403 | CDN 拒绝 | 计失败，提示刷新详情重取链接 |
| 接口改版 | 正则/字段解析失败 | 报错保留原始响应片段，便于定位 |

## Test Strategy

- **单元测试**：`weibo_normalize` 字段映射（图文/视频/转发/长文/纯文本五形态 fixture）；访客握手响应解析（成功/失败）；链接解析（三种 URL 形态 + 非法输入）
- **集成测试**：collector 端点用本地 fixture JSON 断言入库幂等；publisher 图片流用 mock 图床断言失败终止；健康检查瞬时/认证分类断言
- **真机验证**（部署后）：访客态链接采集一条真实微博（图+视频各一）；登录 Cookie 搜索与主页翻页一轮；图文发布一条到测试账号；回归既有 5 失败基线不变
- **构建门禁**：服务器 `npx tsc --noEmit` + `npm run build` 均为 0；后端 `py_compile` + `pytest tests/backend` 对照基线

## References

[^1]: WeiboApis vendor 源：https://github.com/ichq1069/WeiboApis （本地 /tmp/opencode/WeiboApis）
[^2]: apis/weibo_apis.py#L53 getUserPosted since_id 翻页
[^3]: apis/weibo_creator_apis.py#L90 post_weibo 图文/视频发布主流程
[^4]: utils/weibo_creator_utils.py#L6 CRC32(cs) 签名与 session_id 生成
[^5]: 原型验证记录（2026-10-17）：genvisitor2 握手、ajax/statuses/show 详情、pic_infos 直链 HEAD 200、视频 GET 206、m 端 432/访客墙、搜索访客空结果
