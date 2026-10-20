# 开发者指南

## 项目目的

本仓库是 **Stb 图床 + 多平台内容中台** 的 monorepo。STB 提供图片托管站点与管理后台；XHS 提供小红书/微博/抖音的采集、内容库、AI 改写、发布与自动化能力。两者通过 HTTP 契约协作，可由 Docker Compose 在单机部署。

**核心职责**

- 图片上传、相册、外链、存储源与用户体系（STB）
- 内容采集、素材云存、草稿发布、任务调度（XHS）
- 两系统之间的素材推送、导入回传与 Telegram 同步

**相关系统**

- r2-down（`https://r2-down.wo58.cn`）— URL 批量下载入 R2
- parse-video（容器 `parse-video:8080`）— 短视频链接解析
- mihomo（容器 `proxy:7890`）— Telegram / 平台请求出口
- MySQL `spider_xhs`、MongoDB `stb`、Cloudflare R2

## 环境搭建

### 前置条件

- Node.js >= 20、pnpm（monorepo 根目录使用）
- Python 3.10+（推荐 3.11）
- Docker + Docker Compose（生产与容器化调试）
- MongoDB（STB）、MySQL 5.x/8（XHS，可用 SQLite 仅限开发）

### 安装

```bash
# Node 依赖（根目录，workspace 会安装 view/server）
pnpm install

# STB 前端依赖（如 workspace 未覆盖）
cd view && pnpm install

# XHS 后端
cd xhs
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# XHS 前端
cd frontend && npm install
```

### 环境变量

STB（`server`）读取进程环境，生产由容器 `.env` 注入：

| 变量 | 必需 | 描述 | 示例 |
|------|------|------|------|
| `PORT` | 是 | HTTP 端口 | `25519` |
| `MONGODB_URI` | 是 | Mongo 连接串 | `mongodb://mongodb:27017/stb` |
| `JWT_SECRET` | 是 | 登录令牌签名密钥 | `<随机长字符串>` |
| `XHS_API_BASE` | 否 | XHS 服务地址 | `http://127.0.0.1:18000` |
| `XHS_SERVICE_TOKEN` | 否 | XHS 服务账号 JWT（优先） | `<jwt>` |
| `XHS_SERVICE_USER` / `XHS_SERVICE_PASS` | 否 | 无 Token 时用账号登录 | `<user>` / `<pass>` |
| `STB_BASE_URL` | 否 | STB 自身对外地址（推送回调用） | `https://stb.wo58.cn` |
| `STB_PUSH_SECRET` | 否 | XHS 推送签名密钥 | `<secret>` |
| `R2_DOWN_BASE` / `R2_DOWN_SECRET` | 否 | r2-down 地址与签名 | `https://r2-down.wo58.cn` |

XHS 通过 `CONFIG_FILE` 指定 YAML（`config/*.yaml`），敏感项可用环境变量覆盖（`SECRET_KEY`、`DATABASE_*`、`R2_*`）：

| 变量 | 必需 | 描述 | 示例 |
|------|------|------|------|
| `CONFIG_FILE` | 是 | 配置文件路径 | `/opt/xhs/config/config.yaml` |
| `SECRET_KEY` | 是 | JWT 签名密钥 | `<随机长字符串>` |
| `DATABASE_TYPE` | 否 | `sqlite` / `mysql` | `mysql` |
| `DATABASE_MYSQL_HOST` / `_PORT` / `_USER` / `_PASSWORD` / `_DATABASE` | 否 | MySQL 连接 | `127.0.0.1` / `3306` / `spider_xhs` / `<pass>` / `spider_xhs` |
| `STB_BASE_URL` | 否 | STB 地址 | `http://127.0.0.1:25519` |
| `STB_PUSH_SECRET` | 否 | 与 STB 一致的推送密钥 | `<secret>` |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET` / `R2_PUBLIC_URL` | 否 | R2 直传 | `<id>` / `<key>` / `<secret>` / `<bucket>` / `https://stbfile.wo58.cn` |
| `R2_DOWN_BASE` / `R2_DOWN_SECRET` | 否 | r2-down | `https://r2-down.wo58.cn` / `<secret>` |

密钥只放 `.env` 或 systemd drop-in，切勿提交到仓库或写进文档。

### 运行

```bash
# STB 前后端（view:5173 代理 /api 到 25519）
pnpm dev

# 仅 STB 后端
pnpm --filter=./server start

# STB 生产构建（前端产物写入 server/public）
pnpm build

# XHS 后端（development）
cd xhs && ./venv/bin/python main.py --host 0.0.0.0 --port 18000

# XHS 前端
cd xhs/frontend && npm run dev
```

生产：STB 用 `docker compose up -d`（`app`/`mongodb`/`proxy`/`parse-video`）；XHS 以 systemd 服务 `xhs-all-in-one` 常驻。

### 测试

```bash
# Node 侧
pnpm -r test

# STB 前端类型检查（在服务器或本地有效 TypeScript 环境执行）
cd view && pnpm typecheck

# XHS 后端回归
cd /opt/xhs
PYTHONPATH=/opt/xhs CONFIG_FILE=/opt/xhs/config/config.yaml \
  /opt/xhs/venv/bin/python -m pytest tests/backend -q
```

已知基线噪音：`database_init` 的 sqlite 时间相关用例、`batch_save` 的 2 个 comments 用例、`image_utility` 的 2 个用例在无外部依赖时会失败，与业务改动无关。

## 开发工作流

### 代码质量工具

| 工具 | 命令 | 目的 |
|------|------|------|
| vue-tsc | `cd view && pnpm typecheck` | STB 前端类型检查 |
| ESLint | `cd view && pnpm lint` | STB 前端检查与修复 |
| tsc | `cd xhs/frontend && npx tsc --noEmit` | XHS 前端类型检查 |
| pytest | 见上 | XHS 后端回归 |

本地 `npx tsc` 若为 tsgo fork 可能报 TS5108，类型检查以服务器环境为准。

### 部署

```bash
# STB 一键部署（构建 → 起容器 → 冒烟）
bash remote-deploy.sh

# 仅重建并重启
cd /opt/stb && docker compose up -d --build

# XHS 更新后
systemctl restart xhs-all-in-one
curl -s -m 10 http://127.0.0.1:18000/api/health
```

STB 镜像备份与恢复：`/opt/stb/restore-images.sh` 在镜像缺失时从 `/opt/stb/backups/*.tar.gz` 载入。构建遇到 `parent snapshot does not exist` 时先 `docker builder prune -af`。

### 常见任务

**新增 STB 接口**

1. 在 `server/src/routes/<domain>.js` 定义路由与参数校验
2. 业务逻辑放 `server/src/services/`，数据模型放 `server/src/models/`
3. 需要鉴权时挂 `auth` / 角色中间件
4. 前端在 `view/src/service/api/` 增加封装
5. 在本文「接口文档」补登记

**新增 XHS 接口**

1. 在 `xhs/backend/app/api/<domain>.py` 的 `APIRouter(prefix=...)` 下加处理器
2. 参数用 Pydantic 模型或 `Query/ Body` 校验，依赖 `get_db`、`get_current_user`
3. 业务逻辑放 `backend/app/services/`，模型放 `backend/app/models/`
4. 若新增数据表，编写 Alembic 迁移并执行 `alembic upgrade head`
5. 补 pytest 用例 `xhs/tests/backend/`

**新增平台适配**

1. 在 `backend/app/api/platforms/<platform>/` 建路由，并在 `main.py` 以 `/api` 前缀注册
2. 采集/规范化逻辑参考 `services/weibo_normalize.py`、`services/weibo_ingest.py`
3. 如涉及平台选择，更新 `api/platforms/registry.py`

**新增后台任务**

1. 服务实现在 `backend/app/services/`，启动函数形如 `start_*_poller`
2. 在 `main.py` 的 lifespan 中启动，注意异常隔离与幂等
3. 为并发入库场景捕获 `IntegrityError`（参考 `keyword_collect_service.py`）

**修改配置项**

1. 在 `backend/app/core/config.py` 增加字段及 YAML 映射
2. 生产配置位于服务器 `/opt/xhs/config/*.yaml`，部署时不要覆盖
3. 敏感项通过 systemd drop-in 的 `Environment=` 注入

**数据库迁移**

```bash
cd /opt/xhs
/opt/xhs/venv/bin/alembic revision -m "describe change"
/opt/xhs/venv/bin/alembic upgrade head
```

已上线的迁移文件不要修改，追加新迁移。

## 编码规范

### 文件组织

- STB 后端按 `routes` / `services` / `models` / `utils` 分层；XHS 后端按 `api` / `services` / `models` / `core` 分层
- 平台相关代码集中在 `api/platforms/<platform>/` 与 `services/<platform>_*.py`
- React 组件使用 `.tsx`；Vue 组件使用 `.vue`

### 命名

| 类型 | 约定 | 示例 |
|------|------|------|
| Python 模块/函数 | snake_case | `weibo_normalize.py`、`_asset_display_url` |
| Python 类 | PascalCase | `NoteAsset` |
| JS 模块/函数 | camelCase | `xhsClient.js`、`xhsFetch` |
| Mongoose 模型 | PascalCase 文件 | `StorageGroup.js` |
| 前端组件 | PascalCase | `HubPage` |
| 常量 | SCREAMING_SNAKE | `_SINA_SIZE_RE` |

### 错误处理与日志

- XHS 抛 `HTTPException(status_code, detail)`，业务异常记录 `loguru` 日志
- STB 用 `try/catch` 统一走 `errorHandler`，返回 `{error}`
- 不让单个任务的失败影响轮询主循环；重复入库、外部 4xx 应视为可跳过并计数

### 测试

- Python 测试位于 `xhs/tests/backend/`，命名 `test_*.py`
- 新增接口至少覆盖成功路径与鉴权失败路径
- 涉及外部平台/网络时 mock 适配层，不在测试中真实请求平台
