# QTB：SQ + STB 融合程序技术设计

Feature Name: sq-stb-fusion (QTB)
Updated: 2026-12-10

## Description

以现有 monorepo 中的 **SQ（`xhs/` FastAPI）为基座**，将 **STB（`server/` Express）约 188 条路由、24 个 Mongoose 模型**移植进 FastAPI，形成新程序 **QTB**。运行 QTB 后不再分别部署 `server`（STB）与 `xhs` 后端两个应用；对外沿用现有域名与路径（`stb.wo58.cn`、SQ 域名等由同一入口按路径/虚拟主机分流），相册、小程序、App 客户端零改造。

建设期：现有双部署继续跑生产，QTB 在旁路开发与影子验证。验证通过后管理员确认切换，可一键回滚；观察期后下线旧双部署。

**已定决策**：移植进 FastAPI；沿用现有域名路径；全量一次迁移（功能面一次上，数据策略见下）。

## Architecture

### 目标形态

```mermaid
graph TB
    subgraph clients [客户端零改造]
        ALB[相册浏览器]
        MINI[微信小程序]
        APP[App]
        SQUI[SQ 后台/工作台]
        STBUI[STB Vue 管理端/站点]
    end

    subgraph qtb [QTB 单应用 FastAPI]
        ROUTE[统一入口路由分流]
        SQMOD[SQ 业务模块 现有]
        STBPORT[STB 移植模块 新增]
        FUSION[融合层 client/state/shadow]
        ADMIN[切换与验证管理 API]
    end

    subgraph data [数据 随 compose 单栈]
        SQL[(SQLite/MySQL SQ 库)]
        MONGO[(MongoDB 相册域)]
    end

    ALB --> ROUTE
    MINI --> ROUTE
    APP --> ROUTE
    SQUI --> ROUTE
    STBUI --> ROUTE
    ROUTE --> SQMOD
    ROUTE --> STBPORT
    SQMOD --> SQL
    STBPORT --> MONGO
    SQMOD --> FUSION
    STBPORT --> FUSION
    FUSION --> ADMIN
```

### 切换与影子（建设期 → 替换）

```mermaid
stateDiagram-v2
    [*] --> Dual: 现状双部署生产
    Dual --> Shadow: QTB 上线影子模式
    Shadow --> AwaitingConfirm: 差异达标
    AwaitingConfirm --> QTBPrimary: 管理员确认切换
    QTBPrimary --> Dual: 一键回滚
    QTBPrimary --> Observing: 观察期回归通过
    Observing --> Retired: 下线 SQ/STB 旧进程
    Retired --> QTBPrimary: 保留期内可再切回
```

流量切换实现：入口层（Nginx/反代或 QTB 置于原 STB 域名 upstream 切换）由配置决定 `upstream = qtb | legacy-stb`，SQ 域名同理；**路径与域名不变**。

### 数据策略（全量一次迁的落地解释）

| 域 | 策略 | 理由 |
|----|------|------|
| STB 相册/图片/用户等 | **保留 MongoDB**，QTB 用 PyMongo/MongoEngine 直连现有库 | 相册零迁移风险，切换日数据不动 |
| SQ 内容/任务等 | 保留现有 SQL 库 | 已在 QTB 基座内 |
| 双库编排 | 仍由 Docker Compose 提供 `mongodb` + QTB 容器 | 用户痛点是双**应用**部署，不是双库；文档与 compose 收敛为 QTB 单栈 |

> 「全量一次迁」= 188 条路由功能面一次交付切换；存储引擎不换，避免相册数据搬迁引入不可逆风险。若后续要 Mongo→SQL，单独立项。

## Components and Interfaces

### 1. 入口路由分流（新建 `backend/app/qtb/`）

- `backend/app/qtb/router.py`：挂载原 STB 路径前缀（与 `server/src/routes` 11 个文件一一对应）。
- 路径契约表：Express `app.use('/api/xxx')` → FastAPI `APIRouter(prefix=...)`，**路径字符串逐字对齐**（含 `/api/admin/*`、`/api/public/*`）。
- 虚拟主机/前缀：同端口下按 Host 或既有可能的统一前缀区分 SQ API 与 STB API；默认沿用现网 Nginx 划分，QTB 只需同时监听两套路由。

### 2. STB 移植模块（新建 `backend/app/qtb/stb/`）

| Express 源 | FastAPI 目标 | 说明 |
|------------|--------------|------|
| `routes/admin.js` 等 11 文件 | `qtb/stb/routers/*.py` | 188 个 endpoint 逐条移植 |
| `models/*.js` 24 个 | `qtb/stb/models.py`（MongoEngine/Pydantic+PyMongo） | 字段名与集合名不变 |
| `services/*` | `qtb/stb/services/*.py` | 业务等价迁移 |
| `middleware/*` | `qtb/stb/middleware.py` | 鉴权、`X-STB-Service-Token` 等 |
| `app.js` 挂载与全局中间件 | `qtb/stb/__init__.py` + app 生命周期 | 静态 `server/uploads`、CORS、限流 |

**鉴权兼容**：Session/Cookie 名、JWT 签发校验、邀请码逻辑与 STB 一致；SQ 侧 `stb_admin` 的 Service Token 在融合后变为进程内调用，对外头仍接受。

### 3. 融合层（新建 `backend/app/qtb/fusion/`）

- `client.py`：原「SQ→STB HTTP」全部改为 **进程内 service 调用**（推送、中间库补录、相册读、统计）；消灭 `crawl.py` / `stb_intermediate.py` / `stb_admin.py` / `unified/stb.py` 四处直连。
- `state.py`：推送状态单一权威（扩展 `stb_intermediate_images` 或新集合 `fusion_push_state`），旧三处标记只读兼容。
- `shadow.py`：影子模式记录（切换开关关闭时业务仍走 legacy 或等价进程内实现，差异落 `fusion_shadow_logs`）。
- `media_base.py`：统一媒体基址与去重键（兼容 `SQ_PUBLIC_BASE` / `STB_PUBLIC_BASE` / 旧 URL 解析）。

### 4. 切换与验证管理（新建 `backend/app/qtb/admin/`）

- `GET/POST /api/qtb/mode`：`shadow | primary | legacy`，持久化配置，无需重启生效。
- `GET /api/qtb/shadow/stats`、`GET /api/qtb/shadow/diffs`：验证视图数据。
- `POST /api/qtb/cutover`、`POST /api/qtb/rollback`：记录操作者与时间。
- SQ 后台新增「QTB 验证/切换」页（React），仅管理员可见。

### 5. 前端与静态资源

- STB Vue 站点（`view/`）构建产物由 QTB FastAPI `StaticFiles` 托管（原 Express `express.static` 等价），路径不变。
- SQ React（`frontend/`）托管方式不变。
- 若现网由 Nginx 直接吐静态：切换时仅改 upstream，静态策略可保持 Nginx 不动（设计默认：**Nginx 静态可暂留，只切 API upstream**，进一步降低风险）。

### 6. 融合层收口的既有调用点（替换清单）

| 现有文件 | 行为 | 切换后 |
|----------|------|--------|
| `xhs/backend/app/api/stb_admin.py` | HTTP 代理 STB | 改调 `qtb.stb.services` 或短路 |
| `xhs/backend/app/services/stb_intermediate.py` | HTTP 推送/拉取 | 改调融合 client |
| `xhs/backend/app/api/platforms/xhs/crawl.py` `_push_notes_to_stb` | 同步 POST | 改异步/进程内 + outbox 语义 |
| `xhs/backend/app/services/unified/stb.py` | 统计 HTTP | 进程内查询 |
| `xhs/backend/app/services/wechat/sources.py` 等拉取 | HTTP GET | 进程内查询 |

建设期（shadow）：上述文件 **保持不动**，融合层旁路记录；确认切换后一次性改指向（R7）。

## Data Models

### Mongo 集合（名不变，24 模型）

`User, Album, Image, AlbumAccessRequest, AlbumFollow, AlbumLinkView, AlbumSession, Config, StorageGroup, TouristUploadAudit, UploadLog, InviteCode, LinkEntry, LinkSchedule, DuplicateUpload, ImportTask, ZipImportJob, Notification, NotionSync, VerificationCode, XhsImportRecord, XhsReceiveRecord, ModelConfig, ChatHistory, Agent`（以 `server/src/models` 实为准）。

### SQL 新增（QTB 管理与影子）

```text
qtb_mode_config(id, mode, updated_by, updated_at, note)
qtb_cutover_log(id, action, actor, detail, created_at)
fusion_shadow_logs(id, kind, object_key, expected, actual, ok, created_at)  -- 可 Mongo 也可 SQL，建议 SQL 便于聚合
```

Mongo 模型字段与 Express schema **零改名**，保证切换日数据原样可用。

## Correctness Properties

1. **路径不变**：对任一现网调用方，切换前后 OpenAPI/抓包路径与 JSON 字段一致（R3 回归集锁定）。
2. **开关默认 legacy**：QTB 部署后默认不承接生产流量。
3. **回滚不迁数据**：primary ↔ legacy 仅切 upstream/开关，无数据反向迁移。
4. **进程内融合等价**：切换后 `fusion` 写路径的 STB 侧持久化结果与旧 HTTP 推送结果同构（同一 Mongo 文档状态）。
5. **单写者**：观察期内旧进程下线前，禁止双应用同时写同一 Mongo 集合（切换即独占）。

## Error Handling

| 场景 | 处理 |
|------|------|
| 影子执行异常 | 记 `fusion_shadow_logs`，不阻断 legacy 业务 |
| 切换后关键路径 5xx | 监控阈值触发告警，管理员 `rollback` |
| Mongo 不可达 | QTB 启动失败快速退出，upstream 保持 legacy |
| 迁移校验差异 | 阻断进入 `AwaitingConfirm` |
| 回归测试失败 | 禁止 `cutover` API 返回 409 |

## Test Strategy

1. **契约回归套件**（切换门禁）：从现网/测试环境录制相册、小程序、App、SQ 后台关键请求，对 QTB 回放断言状态码与关键字段；覆盖 `admin-album-parity`、`intermediate-7day-plan` 等既有规格相关路径。
2. **移植单测**：每个 Express route 文件对应 pytest 模块，对照 `server/test/` 既有用例翻译。
3. **影子双跑**：shadow 模式下抽样流量，差异率 = 0 才允许 `AwaitingConfirm`。
4. **数据校验脚本**：Mongo 集合计数 + 主键抽样比对（迁移前后）。
5. **全量既有 SQ 测试**：`tests/backend` 保持绿；新增 `tests/backend/test_qtb_*`。
6. **切换演练**：staging 环境完成 Shadow → Primary → Rollback → Primary 全流程一次。

## Implementation Phases（全量一次迁的内序）

功能面一次交付，实现仍按序合入主干（均不切生产流量）：

1. **P0 骨架**：`qtb/` 目录、mode 配置、admin API、静态托管验证。
2. **P1 移植**：11 个 route 文件按「public/auth → images/albums → admin/unified → 其余」顺序移植 + 模型/中间件。
3. **P2 融合层**：client/state/shadow/media_base；legacy 调用点不动，旁路接好。
4. **P3 数据与门禁**：校验脚本、契约回归套件、影子指标达标。
5. **P4 切换**：staging 演练 → 生产影子 → 确认 primary → 观察期 → 下线旧进程。

## References

[^1]: 当前工作区/.monkeycode/docs/ARCHITECTURE.md — monorepo 双系统协作总览
[^2]: 当前工作区/.monkeycode/docs/INTERFACES.md — STB/XHS HTTP 契约
[^3]: 当前工作区/server/src — STB Express 源（11 路由文件 / 24 模型 / 188 endpoint）
[^4]: 当前工作区/xhs/backend — SQ FastAPI 源
[^5]: 当前工作区/.monkeycode/specs/2026-12-10-sq-stb-fusion/requirements.md — 需求（9 条）
