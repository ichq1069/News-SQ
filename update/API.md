# R2 Downloader API 文档

## 通用说明

- **Base URL**: `https://r2-down.wo58.cn`
- **认证方式**: 两种任选其一
  - Header: `X-Secret-Key: 你的密钥`
  - Query: `?secret=你的密钥`
- **响应格式**: 所有接口统一返回

```json
{
  "success": true,
  "data": { ... }
}
```

错误时：

```json
{
  "success": false,
  "error": "错误描述",
  "code": "ERROR_CODE"
}
```

---

## 1. 提交下载

```
POST /api/submit
Content-Type: application/json
```

### 请求体

```json
{
  "urls": [
    "https://example.com/image1.jpg",
    "https://photos.google.com/share/xxxx",
    "https://example.com/webpage/"
  ],
  "path": "photos/vacation",
  "albumPath": "title"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| urls | string[] | 是 | 下载链接数组，最多 200 个。支持：直接图片/视频链接、Google 相册分享链接、普通网页链接 |
| path | string | 否 | R2 存储路径前缀，默认 `r2down` |
| albumPath | string | 否 | Google 相册文件夹模式：`title`（相册标题）或 `google`（固定 google 文件夹），默认 `title` |

### 响应

```json
{
  "success": true,
  "data": {
    "batch_id": "10141127-84ee",
    "total": 10,
    "pending": 10,
    "items": [
      {
        "original_url": "https://example.com/1.jpg",
        "r2_url": "https://pub-xxx.r2.dev/r2down/title/001-a1b2c3.jpg",
        "status": "pending",
        "note": "已加入下载队列"
      }
    ],
    "message": "提交成功，后台自动消化积压"
  }
}
```

---

## 2. 查询单链接

```
GET /api/query?url=你的链接
```

### 响应

```json
{
  "success": true,
  "data": {
    "url": "https://example.com/1.jpg",
    "stored": true,
    "status": "completed",
    "r2_url": "https://pub-xxx.r2.dev/r2down/title/001-a1b2c3.jpg",
    "file_size": 123456,
    "md5": "d41d8cd98f00b204e9800998ecf8427e",
    "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "error": null,
    "completed_at": 1697300000000
  }
}
```

`status` 可能值：`pending`、`completed`、`failed`

---

## 3. 批次列表

```
GET /api/batches?limit=50&offset=0
```

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| limit | int | 否 | 每页数量，默认 50，最大 100 |
| offset | int | 否 | 偏移量，默认 0 |

### 响应

```json
{
  "success": true,
  "data": {
    "total": 3,
    "limit": 50,
    "offset": 0,
    "items": [
      {
        "batch_id": "10141127-84ee",
        "total": 10,
        "completed": 9,
        "pending": 0,
        "failed": 1,
        "progress": 90,
        "status": "partial",
        "created_at": 1697300000000
      }
    ]
  }
}
```

`status` 可能值：
- `completed` — 全部完成
- `pending` — 有待处理
- `partial` — 部分失败
- `failed` — 全部失败

---

## 4. 批次详情

```
GET /api/status?batch_id=10141127-84ee
```

### 响应

```json
{
  "success": true,
  "data": {
    "batch_id": "10141127-84ee",
    "total": 10,
    "completed": 9,
    "pending": 0,
    "failed": 1,
    "progress": 90,
    "status": "partial",
    "items": [
      {
        "index": 1,
        "original_url": "https://example.com/1.jpg",
        "r2_url": "https://pub-xxx.r2.dev/r2down/title/001-a1b2c3.jpg",
        "status": "completed",
        "file_size": 123456,
        "md5": "d41d8cd98f00b204e9800998ecf8427e",
        "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
        "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "image_name": "001-a1b2c3.jpg",
        "error": null,
        "created_at": 1697300000000,
        "completed_at": 1697300010000
      }
    ]
  }
}
```

---

## 5. 重试失败任务

```
POST /api/retry
Content-Type: application/json
```

### 请求体

```json
{
  "batch_id": "10141127-84ee"
}
```

### 响应

```json
{
  "success": true,
  "data": {
    "batch_id": "10141127-84ee",
    "retried": 1
  }
}
```

---

## 6. 手动处理积压

```
POST /api/process
```

### 响应

```json
{
  "success": true,
  "data": {
    "processed": 8,
    "remaining": 12,
    "results": [
      {
        "id": "uuid",
        "status": "completed",
        "md5": "...",
        "sha1": "...",
        "sha256": "..."
      }
    ]
  }
}
```

---

## 7. 定时推进

```
GET /api/process-pending
```

参数同 `/api/process`，每次最多处理 48 条。适合外部定时任务调用。

---

## 8. Hash 查重

### 8.1 按单个 hash 查重

```
GET /api/hash?md5=xxx
GET /api/hash?sha1=xxx
GET /api/hash?sha256=xxx
```

三种 hash 参数任选其一。

### 8.2 按批次查询所有 hash

```
GET /api/batch-hashes?batch_id=10141127-84ee
```

一次返回该批次所有文件的 MD5/SHA1/SHA256，避免逐个查询。

### 响应

```json
{
  "success": true,
  "data": {
    "exists": true,
    "r2_url": "https://pub-xxx.r2.dev/r2down/title/001-a1b2c3.jpg",
    "file_size": 123456,
    "md5": "d41d8cd98f00b204e9800998ecf8427e",
    "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "image_name": "001-a1b2c3.jpg",
    "source_url": "https://photos.google.com/share/xxx",
    "original_url": "https://example.com/1.jpg",
    "completed_at": 1697300000000
  }
}
```

未找到时 `exists` 为 `false`。

### batch-hashes 响应

```json
{
  "success": true,
  "data": {
    "batch_id": "10141127-84ee",
    "count": 10,
    "items": [
      {
        "original_url": "https://example.com/1.jpg",
        "r2_url": "https://pub-xxx.r2.dev/r2down/title/001-a1b2c3.jpg",
        "status": "completed",
        "file_size": 123456,
        "md5": "d41d8cd98f00b204e9800998ecf8427e",
        "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
        "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "image_name": "001-a1b2c3.jpg"
      }
    ]
  }
}
```

---

## 9. 解析链接

```
POST /api/parse
Content-Type: application/json
```

### 请求体

```json
{
  "url": "https://photos.google.com/share/xxx"
}
```

### 响应

```json
{
  "success": true,
  "data": {
    "url": "https://photos.google.com/share/xxx",
    "title": "Vacation-Photos",
    "count": 25,
    "urls": [
      "https://lh3.googleusercontent.com/pw/xxx=d",
      "https://lh3.googleusercontent.com/pw/yyy=d"
    ],
    "type": "google_photos"
  }
}
```

`type` 可能值：`google_photos`、`webpage`

---

## 10. 健康检查

```
GET /api/health
```

无需认证。

### 响应

```json
{
  "success": true,
  "data": {
    "status": "ok",
    "db": true,
    "r2": true,
    "timestamp": 1697300000000
  }
}
```

---

## 错误码

| code | HTTP | 说明 |
|------|------|------|
| UNAUTHORIZED | 401 | 密钥无效 |
| BAD_REQUEST | 400 | 参数错误 |
| LIMIT_EXCEEDED | 400 | 超出数量限制 |
| PARSE_ERROR | 400 | 解析失败 |
| NO_URLS | 400 | 未解析到链接 |
| UNSUPPORTED_URL | 400 | 不支持的链接类型 |
| NOT_FOUND | 404 | 接口不存在 |
| INTERNAL_ERROR | 500 | 服务器内部错误 |

---

## 状态枚举

| 值 | 说明 |
|----|------|
| pending | 待处理 |
| completed | 已完成 |
| failed | 失败 |
| duplicate | 重复（去重命中） |
| partial | 部分失败 |
| not_found | 未找到 |
