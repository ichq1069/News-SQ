# 第一代 vs 第二代（QTB）内容对比与补全记录

Updated: 2026-12-10

## 1. 系统对照

| 维度 | 第一代 STB | 第一代 SQ | 第二代 QTB（融合） |
|------|-----------|-----------|------------------|
| 技术栈 | Express + Mongo + Vue(`view/`) | FastAPI + React(`frontend/`) | FastAPI 单程序（吸收 STB） |
| 运行形态 | 独立进程 `:25519` | 独立进程 `:18000` | 单进程同时提供两套 API |
| 数据 | MongoDB 库 `stb` | MySQL 库 `spider_xhs` | 直连同两库，表/集合结构不变 |
| 对外入口 | `stb.wo58.cn` | `xhs-down.wo58.cn` | 同一入口、沿用域名路径 |
| 前端 | STB Vue 站点 | SQ React 工作台/后台 | SQ React + 新增「融合视图」页 |
| 状态 | 生产 | 生产 | mode=legacy/shadow/primary |

融合红线：QTB 直接复用两套存量数据，禁止改库表结构或迁数据导致旧数据不可读。

## 2. STB 路由移植覆盖（188 条）

STB Express 共 11 个 route 文件、188 条 endpoint，映射到 `backend/app/qtb/stb/routers/*.py`，路径逐字对齐。

| router | 路由数 | 501 占位 | 状态 |
|--------|-------:|---------:|------|
| admin.py | 74 | 18 | 主体已完成（用户/邀请码/统计/相册/审核/图片/Agent/模型/链接/Telegram 等） |
| album.py | 11 | 0 | 完成 |
| auth.py | 8 | 0 | 完成 |
| media.py | 17 | 0 | 完成 |
| public.py | 5 | 0 | 完成 |
| public_album.py | 10 | 0 | 完成 |
| upload.py | 8 | 5 | 主体完成，云端存储/视频/zip 导入 501 |
| storage_groups.py | 4 | 0 | 完成 |
| unified.py | 3 | 0 | 完成 |
| display.py | 1 | 0 | 完成 |
| logs.py | 4 | 0 | 完成 |
| config.py | 15 | 8 | 主体完成，Notion/Google/水印/代理 501 |
| oauth.py | 4 | 0 | 完成 |
| parse.py | 24 | 18 | 小红书导入链路完成，通用解析/网页/云端导入 501 |
| **合计** | **188** | **49** | **139 已实现（74%），49 为外部依赖占位** |

## 3. 49 个 501 的分类

### A. 外部服务依赖（短期不实现，需第三方凭据/服务）

- `parse.py`：通用分享链接解析、网页图片批量入库/后台任务、云端导入（Google/云盘）、无头浏览器抓取、网页链接收集、Google 相册导入、小红书服务端解析/推送。
- `admin.py`：Notion 推送/画廊、LLM 智能体对话、在线模型拉取/连通性测试、SMTP 即时测试。
- `config.py`：Notion 连接测试/建列、Google 相册三项、代理连通测试。
- `upload.py`：云端对象存储后端、视频入库。

### B. 后续可内部实现（依赖已有集合/模型）

- `admin.py`：小程序渠道码（`WechatQrcode`）、失效图片重新拉取（`refresh-source`）、链接导入任务查询、网页收集任务查询、zip 导入任务查询/批量导入。
- `upload.py`：zip 导入（复用 STB 压缩包解析）。

以上均已在对应端点返回 501 并在 docstring 标注，未静默失败。

## 4. 前端页面覆盖

- 第一代 STB 管理端为独立 Vue 站点（`view/`），QTB 设计为 `StaticFiles` 托管。
- 第一代 SQ 已有「相册管理」页（`pages/admin/stb-albums-page.tsx`），经 `/api/stb-admin/*` 代理第一代 STB。
- 第二代新增「融合视图」页（本次补全）：`pages/admin/stb-fusion-page.tsx`，在**单一程序内**以 SQ 管理员身份直读 STB 相册域，展示总览、相册列表与相册图片。

## 5. 本次补全内容

1. 后端新增融合视图 API：`backend/app/qtb/stb/fusion_api.py`，前缀 `/api/qtb/stb`：
   - `GET /overview`：QTB mode、Mongo 可达性、相册/图片/用户计数、存储占用、站点配置。
   - `GET /albums`：分页 + 关键词（相册名/拥有者）+ 权限过滤，含封面与图片数。
   - `GET /albums/{id}/images`：相册图片分页。
   - 鉴权用 SQ `get_current_admin`，数据直读 STB Mongo，进程内完成，无跨服务 HTTP。
2. 前端「融合视图」页 + 路由 tab + 左侧菜单入口（`admin-shell.tsx` / `admin-page.tsx`）。
3. 回归测试：`tests/backend/test_qtb_stb_fusion_api.py`（7 用例，覆盖鉴权、计数、过滤、图片分页）。

## 6. 已知架构差异（待后续）

- **Host 分流未实现**：QTB 目前将 SQ 与 STB 路由同挂 `/api`，`/api/admin/*` 在两侧同名，按注册顺序 FastAPI 先到先得；STB 侧同名管理端点会被 SQ 管理端遮蔽。生产按 Host 分流（`stb.*` 与 SQ 域名）尚未落地。
- 因此新增融合视图统一走 `/api/qtb/stb/*` 专用命名空间，规避同名冲突。
- `cutover/rollback` 与影子差异视图已具备，生产影子观察（P4.2-P4.4）待环境执行。
