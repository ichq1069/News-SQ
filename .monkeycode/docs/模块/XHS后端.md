# XHS 后端（xhs/backend）

多平台内容中台的 FastAPI 服务，负责账号、采集、内容库、素材云存、AI 改写、发布、任务调度与 Telegram 同步。

## 结构

```
xhs/backend/app/
├── main.py               # FastAPI 入口与 lifespan（启动各 poller）
├── api/                  # HTTP 路由
│   ├── notes.py          # 内容库与素材（核心，含展示分流与云存触发）
│   ├── hub.py            # 素材库/内容库聚合
│   ├── accounts.py       # 平台账号
│   ├── publish.py / drafts.py / tasks.py / auto_tasks.py
│   ├── keyword_collect.py / keyword_groups.py / blogger.py
│   ├── telegram_sync.py / notifications.py / files.py / trash.py / tags.py
│   ├── ai.py / model_configs.py
│   └── platforms/        # xhs / weibo / douyin 平台路由
├── models/               # SQLAlchemy 模型
├── services/             # 采集、下载、云存、调度、通知
├── core/                 # 配置、数据库、依赖、安全、限流
├── storage/media/        # 本地媒体副本
└── storage/exports/      # 导出文件
```

## 关键文件

| 文件 | 目的 |
|------|------|
| `main.py` | 注册所有路由；lifespan 启动发布调度、云存轮询、关键词采集、作者追踪、下载调度 |
| `api/notes.py` | 内容库主接口；`_asset_display_url` 决定素材展示地址；云存/刷新/入库 |
| `api/hub.py` | `GET /hub/assets` 与 `/hub/notes`，素材库聚合与分页 |
| `services/r2_direct.py` | R2 直传 |
| `services/r2down.py` | r2-down 批次提交与查询 |
| `services/cloud_poller.py` | 批次轮询与回写、清理失效本地路径 |
| `services/asset_downloader.py` | 素材下载到本地 |
| `services/keyword_collect_service.py` | 关键词定期采集（含重复入库处理） |
| `services/scheduler_service.py` | 自动发布调度 |
| `services/weibo_normalize.py` | 微博数据规范化与无水印地址改写 |
| `core/deps.py` | OAuth2 Bearer 鉴权 |
| `core/config.py` | YAML + 环境变量配置 |

## 依赖

**本模块依赖**

- `fastapi` / `uvicorn` — HTTP 服务
- `sqlalchemy` / `alembic` — 数据访问与迁移；MySQL 需 `pymysql`
- `httpx` / `requests` — 外部调用；R2 直传需 `boto3`（按需导入，`requirements.txt` 未列，部署环境需自行确认已安装）
- `loguru` — 日志
- 平台接口：小红书 Web/PC、微博 Ajax、抖音 Web
- r2-down、STB、Telegram Bot API

**依赖本模块的**

- `xhs/frontend`（全部 API）
- STB（`xhsClient.js` 调用笔记详情、用户笔记、推送）
- systemd `xhs-all-in-one.service`

## 生命周期任务

```mermaid
flowchart LR
    A[lifespan 启动] --> B[发布调度 scheduler_service]
    A --> C[云存轮询 cloud_poller]
    A --> D[关键词采集 keyword_collect]
    A --> E[作者追踪 author_autotrack]
    A --> F[下载调度 download_scheduler]
    A --> G[API 日志清理 api_log_pruner]
    B & C & D & E & F & G --> H[关闭时逐个 shutdown]
```

## 运行

```bash
cd xhs
./venv/bin/python main.py --host 0.0.0.0 --port 18000
curl -s http://127.0.0.1:18000/api/health
```
