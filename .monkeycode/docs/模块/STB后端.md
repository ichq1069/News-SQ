# STB 后端（server）

STB 主站服务，基于 Express + Mongoose，提供图片上传与托管、相册与用户体系、管理后台、链接解析和小红书导入接收。

## 结构

```
server/
├── src/
│   ├── app.js                 # 入口：中间件、路由挂载、静态资源、调度器
│   ├── routes/                # HTTP 路由层
│   │   ├── auth.js            # 登录注册、用户、相册关注、邀请码
│   │   ├── images.js          # 上传、图片 CRUD、批量、导出、统计
│   │   ├── admin.js           # 用户与站点管理
│   │   ├── config.js          # 站点配置（存储/AI/SMTP/注册）
│   │   ├── logs.js            # 日志查询与统计
│   │   ├── oauth.js           # GitHub / Google OAuth
│   │   ├── parse.js           # 链接解析、云导入、小红书导入
│   │   ├── public.js          # 公开主页与相册
│   │   └── storageGroups.js   # 存储组
│   ├── services/              # 业务服务（浏览器、云导入、链接调度、XHS 客户端）
│   ├── models/                # Mongoose 模型
│   ├── middleware/            # 鉴权、角色、限额、IP 白名单、错误处理
│   └── utils/                 # 存储适配、OSS、哈希、EXIF、水印、邮件等
├── public/                    # 前端构建产物（生产静态页）
└── uploads/                   # 本地上传目录
```

## 关键文件

| 文件 | 目的 |
|------|------|
| `src/app.js` | 服务启动、CORS、路由注册、`/uploads` 静态服务、兜底 SPA |
| `src/routes/images.js` | 上传主链路：鉴权、限额、存储源选择、写入 `Image` |
| `src/routes/parse.js` | 分享链接解析、云导入轮询、`/xhs-import/*` 回传 |
| `src/services/xhsClient.js` | 调用 XHS API 的客户端（登录缓存、服务令牌） |
| `src/services/cloudImportScheduler.js` | 云存导入任务推进 |
| `src/services/linkScheduler.js` | 链接定时任务 |
| `src/utils/storage.js` | `resolveStorage` / `resolveStorageForImage` 存储源解析 |
| `src/middleware/auth.js` | `Authorization: Bearer` JWT 校验 |
| `src/models/Image.js` | 图片模型、索引、相册更新时间钩子 |

## 依赖

**本模块依赖**

- `mongodb` / `mongoose` — 数据持久化
- `multer` / `adm-zip` / `archiver` — 上传与打包
- `sharp` / `exif-reader` / `mp4box` / `phash` — 图片处理、元数据与感知哈希
- `playwright` — 需要浏览器的抓取/转存
- 存储 SDK：`@aws-sdk/client-s3`、`ali-oss`、`cos-nodejs-sdk-v5`、`qiniu`、`upyun`、`webdav`、`basic-ftp`、`ssh2-sftp-client`、`@octokit/rest`
- `node-telegram-bot-api` — Telegram 存储源与通知
- `nodemailer` — 邮件验证码与相册通知
- `jsonwebtoken` / `bcryptjs` — 认证
- XHS API（`XHS_API_BASE`）

**依赖本模块的**

- `view/` 前端（静态资源与 API）
- XHS（通过 `/api/parse/xhs-import/*` 回传）
- `remote-deploy.sh` 与 Docker 编排

## 请求处理顺序

```mermaid
flowchart LR
    A[HTTP 请求] --> B[cors / body-parser]
    B --> C[路由匹配]
    C --> D[中间件: auth / checkRole / 限额 / IP 白名单]
    D --> E[路由处理器]
    E --> F[services / utils]
    F --> G[(MongoDB)]
    E --> H[errorHandler]
```
