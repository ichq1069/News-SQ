# 短视频链接解析存入设计

Feature: video-parse-intake
Updated: 2026-10-04

## Description

compose 新增 parse-video 服务（Go HTTP 解析，22 视频平台 + 5 图集平台），图床上传区提供「链接解析」入口：粘贴分享链接/文案 → 预览媒体 → 选择目标相册或独立图片 → 下载并复用现有存储链路存入。

parse-video 关键能力（来自其 README）：`GET /video/share/url/parse?url=` 返回 author/title/video_url/music_url/cover_url/images[]；支持 Docker、basic auth（PARSE_VIDEO_USERNAME/PASSWORD）、HTTP 代理（PARSE_VIDEO_PROXY）。采用 ichq1069/parse-video 分支构建（含 serve 子命令与上述环境变量）。

## Architecture

```mermaid
graph LR
    HOME["Home.vue 上传卡片 链接解析入口"] --> MODAL["解析预览弹窗 勾选媒体/目标相册"]
    MODAL --> API["POST /api/parse 解析<br/>POST /api/parse/store 存入"]
    API --> PV["parse-video 容器 :8080 内网"]
    API --> DL["下载媒体（30s 超时）"]
    DL --> STORE["复用 images.js 存储上传链路"]
    STORE --> DB[("MongoDB Image 带 source/platform")]
```

## Components and Interfaces

### 编排

```yaml
  parse-video:
    build: https://github.com/ichq1069/parse-video.git
    # 或 clone 后 ./parse-video/Dockerfile 本地构建
    expose: ["8080"]
    environment:
      - PARSE_VIDEO_USERNAME=${PARSE_VIDEO_USERNAME:-}
      - PARSE_VIDEO_PASSWORD=${PARSE_VIDEO_PASSWORD:-}
      - PARSE_VIDEO_PROXY=${PARSE_VIDEO_PROXY:-}   # 可复用 proxy 容器
    networks: [app-network]
    restart: unless-stopped
```

### 后端接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/parse/config | 公开：解析功能是否配置（baseUrl 缺失返回 enabled=false） |
| POST | /api/parse | 登录；body { url }；转发 parse-video，归一化返回 { platform, title, author, videoUrl, coverUrl, images[] } |
| POST | /api/parse/store | 登录；body { url, items:[{type,index}], albumId?, isPublic }；下载勾选媒体并存入 |

- 转发超时 30s；上游 basic auth 从 Config.parse 读取
- 下载并发上限 4（与 concurrentUploads 解耦）；单文件大小沿用 upload.maxSize 校验（视频上限单独放开到 500MB 可配）

### 存入链路

1. 下载到临时 buffer → 调用现有 `uploadImageToStorage`（images.js 已导出的存储上传逻辑）按用户存储组分源
2. 创建 Image 记录：`source: 'parse'`、`platform: 'douyin|kuaishou|...'`、album/isPublic 按请求
3. 部分失败：返回 { succeeded:[], failed:[{item,error}] }，前端逐项展示

### 前端（Home.vue）

- 上传卡片按钮区新增「链接解析」（登录可见，parse/config enabled 时可点）
- 弹窗：输入框（链接或整段分享文案）→ 解析 → 媒体预览列表（视频 1 条 + 图集多选 + 封面可选）
- 目标：相册下拉（复用 uploadAlbumId 数据源）或「存为独立图片」；公开开关复用 uploadIsPublic
- 确认存入 → 进度 → 结果并入 uploadedImages 结果面板展示链接

## Data Models

```javascript
// Image 扩展
source: { type: String, enum: ['upload','parse'], default: 'upload' }
platform: { type: String, default: null }   // douyin/kuaishou/xhs/...

// Config 扩展
parse: {
  baseUrl: String,       // http://parse-video:8080
  username: String,
  password: String,
  maxVideoSizeMb: Number // 默认 500
}
```

## Correctness Properties

1. 未配置 baseUrl 时入口隐藏且 /api/parse 返回 501 风格错误（enabled=false）
2. 存入的每条媒体走用户存储组解析（与手动上传同源规则，游客/未分组走默认源）
3. 解析结果不落库（仅 store 时落 Image），重复解析幂等安全
4. albumId 校验为本人相册（复用 upload 现有校验）

## Error Handling

| 场景 | 处理 |
|------|------|
| 解析服务无响应/超时 | 30s 后返回「解析服务超时」，可重试 |
| 平台不支持 | 上游错误透传为「该链接暂不支持解析」 |
| 下载单条失败 | 其余条目继续，返回成败明细 |
| 视频超过 maxVideoSizeMb | 该项标记失败，提示大小上限 |
| basic auth 401 | 返回「解析服务凭据错误」，引导管理员检查配置 |

## Test Strategy

- 接口：/api/parse/config 缺配置场景；/api/parse mock 上游成功/超时/4xx；store 部分失败明细
- 集成：compose up 后真实抖音短链解析（依赖上游网络，可配 PARSE_VIDEO_PROXY 经 proxy 容器）
- 前端：入口显隐、预览勾选、目标相册切换、结果面板
- 回归：手动上传与秒传不受影响

## References

- https://github.com/ichq1069/parse-video — 解析服务与 API
- server/src/routes/images.js — uploadImageToStorage 存入链路
- view/src/views/Home.vue — 上传卡片与结果面板
- docker-compose.yml — 编排扩展点
