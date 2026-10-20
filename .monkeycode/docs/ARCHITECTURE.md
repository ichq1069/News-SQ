# Stb 图床与多平台内容中台 - 架构文档

## 概述

本仓库是一个以 **Stb 图床**（setube/stb）为底座、叠加 **多平台内容中台** 能力的 monorepo。它同时承担两类职责：

1. **图片托管站点**：面向个人与团队提供图片上传、相册管理、图床外链、广场展示、游客上传审核、邀请码注册、多存储源（Telegram、GitHub、S3/R2/OSS/COS/Kodo、WebDAV、FTP/SFTP 等）、图片鉴黄、水印、缩略图、统计与日志等能力。
2. **内容采集中台**：以 `xhs/` 子项目为主体，采集、整理、改写、发布小红书/微博/抖音内容，统一沉淀到内容库，并支持把素材推送到图床（STB）相册、同步到 Telegram、云存到 Cloudflare R2。

两个系统通过 HTTP 契约协作：STB 作为主站（Node/Express + MongoDB），通过 `XHS_API_BASE` 调用 `xhs/` 提供的 FastAPI 服务；XHS 侧通过 `STB_BASE_URL` 回调 STB 的导入接口，形成双向链路。

目标用户是内容运营者与独立部署者：他们可以用一个域名同时获得"图床 + 内容采集/发布工作台"，并通过 Docker Compose 在单机完成部署。

## 技术栈

**语言与运行时**

- Node.js 20（STB 后端）
- TypeScript / Vue 3（STB 前端 view）
- Python 3.11（XHS 后端）
- TypeScript / React 19（XHS 前端）

**框架**

- Express 4（STB HTTP 服务）
- Mongoose 7（MongoDB ODM）
- Vue 3 + Vite + Naive UI + UnoCSS（STB 管理端，基于 SoybeanAdmin 模板改造）
- FastAPI + SQLAlchemy 2（XHS 后端）
- React 19 + Vite + Tailwind（XHS 前端）
- pnpm workspace（Node 侧包管理）

**数据存储**

- MongoDB（STB 主库，库名 `stb`）
- MySQL 5.x（XHS 主库，库名 `spider_xhs`）
- 本地文件系统（`server/uploads`、XHS `backend/app/storage/media`）
- Cloudflare R2（云存目标，支持直传与 r2-down 拉取两条通道）
- Telegram（作为存储源与同步通道）

**基础设施**

- Docker Compose（`app` + `mongodb` + `proxy` + `parse-video`）
- Debian slim 运行镜像（Playwright Chromium 依赖）
- systemd（生产侧 XHS 以 `xhs-all-in-one.service` 常驻）
- Nginx 反向代理（域名 `stb.wo58.cn`、`xhs-down.wo58.cn`）

**外部服务**

- r2-down（`https://r2-down.wo58.cn`，URL 批量下载入 R2）
- parse-video（短视频链接解析，Go 服务，端口 8080）
- mihomo（本地代理，端口 7890/9090）
- 平台开放接口：小红书 Web/PC、微博 Ajax、抖音 Web

## 项目结构

```
/workspace/
├── server/                 # STB 后端（Express + Mongoose）
│   ├── src/
│   │   ├── app.js          # 服务入口与路由挂载
│   │   ├── routes/         # HTTP 路由层
│   │   ├── models/         # Mongoose 数据模型
│   │   ├── services/       # 业务服务（XHS 客户端、云导入调度、链接调度等）
│   │   ├── middleware/     # 鉴权、角色、限流、错误处理
│   │   └── utils/          # 存储、OSS、哈希、EXIF、水印等工具
│   ├── public/             # 前端构建产物（app 镜像内提供静态页）
│   └── uploads/            # 本地上传目录
├── view/                   # STB 前端（Vue3 + Vite + NaiveUI）
│   └── src/
│       ├── views/          # 页面（home/gallery/my/admin/docs/...）
│       ├── router/         # 路由与守卫
│       ├── service/api/    # 后端 API 封装
│       └── store/          # Pinia 状态
├── xhs/                    # 多平台内容中台
│   ├── backend/app/        # FastAPI 后端
│   │   ├── api/            # 路由（notes/accounts/publish/hub/tasks/...）
│   │   ├── api/platforms/  # 平台适配（xhs/weibo/douyin）
│   │   ├── models/         # SQLAlchemy 模型
│   │   ├── services/       # 采集、下载、云存、TG 同步、调度
│   │   └── core/           # 配置、数据库、安全、限流
│   ├── frontend/src/       # React 前端（pages/platforms/...）
│   ├── spider/             # 平台抓取脚本与适配
│   ├── tests/backend/      # pytest 回归
│   └── docker-compose.yml  # 中台独立部署编排
├── backend/app/services/   # STB 侧调 r2-down 的轻量服务（host 内运行）
├── proxy/config.yaml       # mihomo 代理配置
├── update/                 # r2-down worker 与 API 文档
├── Dockerfile / Dockerfile.slim
├── docker-compose.yml      # STB 生产编排
└── remote-deploy.sh        # 一键部署与冒烟脚本
```

**入口点**

- `server/src/app.js` - STB HTTP 服务启动、路由注册、静态资源与调度器启动
- `xhs/backend/app/main.py` - XHS FastAPI 启动、生命周期任务（发布调度、云存轮询、关键词采集、作者自动追踪、下载调度）
- `view/src/main.ts` - STB 前端入口
- `xhs/frontend/src/main.tsx` - XHS 前端入口
- `remote-deploy.sh` - 生产部署流水线（构建 → 起容器 → 冒烟）
- `docker-compose.yml` - `app`、`mongodb`、`proxy`、`parse-video` 四服务编排

## 子系统

### STB 主站（server + view）

**目的**: 提供图床站点与管理后台，处理上传、相册、外链、用户与存储配置。
**位置**: `server/`、`view/`
**关键文件**: `server/src/app.js`、`server/src/routes/{auth,images,admin,parse,public}.js`、`server/src/models/Image.js`、`server/src/services/xhsClient.js`
**依赖**: MongoDB、存储源 SDK、Playwright、XHS API
**被依赖**: 前端 `view/`、XHS 导入回调

### XHS 内容中台（xhs/backend）

**目的**: 账号/内容采集、内容库、素材云存、草稿与发布、任务调度、平台适配。
**位置**: `xhs/backend/app/`
**关键文件**: `main.py`、`api/notes.py`、`api/hub.py`、`api/platforms/xhs/crawl.py`、`services/weibo_ingest.py`、`services/cloud_poller.py`
**依赖**: MySQL、平台接口、R2、r2-down、STB
**被依赖**: `xhs/frontend`

### XHS 前端（xhs/frontend）

**目的**: 平台选择、账号管理、采集/内容库/发布/任务/日志等工作台界面。
**位置**: `xhs/frontend/src/`
**关键文件**: `pages/platforms/xhs/library-page.tsx`、`pages/platforms/hub/hub-page.tsx`、`pages/platforms/weibo/*`
**依赖**: XHS API

### 云存与下载链路（R2 / r2-down）

**目的**: 把采集素材持久化到 Cloudflare R2，两种通道：本地文件直传（`r2_direct`）与 URL 提交（`r2down`）。
**位置**: `xhs/backend/app/services/r2_direct.py`、`r2down.py`、`cloud_poller.py`、`backend/app/services/`
**依赖**: R2 凭证、r2-down 服务
**被依赖**: XHS 素材展示/推送/TG 同步

### 链接解析与代理（parse-video / proxy）

**目的**: 解析短视频分享链接，`proxy` 为 Telegram/平台请求提供本地出口。
**位置**: `server/src/services/`、`proxy/config.yaml`
**关键文件**: `server/src/routes/parse.js`、`proxy/config.yaml`

### 部署与运维（Docker / systemd）

**目的**: 单机编排 STB 四服务，XHS 以 systemd 常驻；`remote-deploy.sh` 负责可续跑部署与冒烟。
**位置**: `docker-compose.yml`、`Dockerfile.slim`、`remote-deploy.sh`、`xhs/docker-compose.yml`

## 图表

### 系统组成

```mermaid
flowchart LR
    subgraph Browser
        V[view 管理端]
        X[ XHS 前端]
    end

    subgraph STB
        APP[server Express 25519]
        DB[(MongoDB)]
        U[uploads 本地卷]
    end

    subgraph XHS
        API[FastAPI 18000]
        MYSQL[(MySQL spider_xhs)]
        MEDIA[storage/media]
    end

    subgraph External
        R2[(Cloudflare R2)]
        R2D[r2-down]
        PV[parse-video 8080]
        PX[mihomo proxy]
        TG[(Telegram)]
        PLAT[小红书/微博/抖音]
    end

    V --> APP
    X --> API
    APP --> DB
    APP --> U
    APP --> PV
    APP --> PX
    APP --> API
    API --> MYSQL
    API --> MEDIA
    API --> R2
    API --> R2D
    API --> PLAT
    API --> TG
    R2D --> R2
    APP --> R2D
```

### 图片上传流程

```mermaid
sequenceDiagram
    participant U as 用户浏览器(view)
    participant A as server/routes/images
    participant S as services/storage
    participant M as models/Image
    participant D as MongoDB

    U->>A: POST /api/upload (multipart)
    A->>A: 校验登录/游客/日限额/IP 白名单
    A->>S: 按用户存储组选择存储源
    S-->>A: 上传结果 url/thumb
    A->>M: 写入 Image(md5/sha1/size 等)
    M->>D: insertOne
    A-->>U: 200 + 图片信息与直链
```

### 素材云存流程（XHS）

```mermaid
sequenceDiagram
    participant UI as XHS 前端
    participant N as api/notes
    participant DL as asset_downloader
    participant R2 as r2_direct
    participant RD as r2-down
    participant CP as cloud_poller

    UI->>N: POST /api/notes/assets/cloud-mark
    N->>DL: 下载素材到 storage/media
    N->>R2: put_local_media(local_path)
    alt R2 直传成功
        R2-->>N: stbfile 直链
        N->>N: asset.url=r2_url, 清 local_path, 标记 cloud_marked_at
    else 直传不可用
        N->>RD: submit_batch(signed local url)
        RD-->>N: batch_id
        CP->>RD: 轮询批次结果
        CP->>N: 回写 r2_url 与标记
    end
    N-->>UI: 提交结果
```

### 采集入库与展示

```mermaid
flowchart TD
    A[平台账号/关键词/链接] --> B[collector / ingest]
    B --> C[normalize 标准化]
    C --> D[(Note + NoteAsset)]
    D --> E[内容库/图片库]
    E --> F[_asset_display_url 分流]
    F --> G[stbfile 直链]
    F --> H[签名代理 URL]
    E --> I[推送 STB 相册]
    E --> J[Telegram 同步]
```
