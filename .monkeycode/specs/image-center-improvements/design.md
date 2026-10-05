# 图片中心改进技术设计

Feature Name: image-center-improvements
Updated: 2026-10-04

## Description

四项改进：广场单图三模式布局（瀑布流/网格/列表，默认瀑布流，localStorage 记忆）；标签补全（上传时打标、管理端编辑与展示，上传者本人+管理员权限，词表复用）；全站时间统一北京时间（UTC+8 固定偏移，含版本号生成）；图片管理六维多级筛选（存储类型/标签/相册/上传者/日期范围/关键词 AND 组合）。

## Architecture

```mermaid
graph TD
    U[上传表单 tags 输入] --> B[uploadImageToStorage]
    B --> S[Image.tags 字段已有]
    M[管理端筛选 UI] --> R[POST /api/admin/images conditions AND]
    R --> S
    F[POST /api/admin/images/facets] --> M
    T[formatDate 固定+8h] --> V[全站时间显示]
    G[Gallery layoutMode 三模式] --> V2[Waterfall / Grid / List]
```

## Components and Interfaces

| 文件 | 改动 |
|------|------|
| server/src/utils/tags.js | 新建：sanitizeTags（trim/去重/≤20个/单个≤30字符） |
| server/src/routes/images.js | 上传入库解析 req.body.tags；sanitizeTags 接入 |
| server/src/routes/auth.js | PATCH /images/:id/tags 接入 sanitizeTags |
| server/src/routes/admin.js | PATCH allowedUpdates 加 tags；POST /images 六维筛选；新增 POST /images/facets |
| server/src/routes/parse.js | xhs 三连失败保留首个 GET 语义错误 |
| view/src/views/Gallery.vue | 去 a-list 包裹；layoutMode 三模式 + localStorage；formatTime 日期回落北京时间 |
| view/src/views/Home.vue | 上传区标签输入，formData.append('tags', JSON) |
| view/src/views/admin/Images.vue | 六维筛选工具栏；标签列；编辑弹窗标签控件 |
| view/src/stores/formatDate.js | formatDate 固定 UTC+8 |
| view/src/views/admin/Config.vue | 两处 toLocaleString 改北京时间 |
| remote-deploy.sh | BUILD_VERSION 用 TZ=Asia/Shanghai |

## Data Models

Image.tags（string[]）字段与索引已存在，无迁移。facets 接口返回 `{tags, albums, types}`。

## Correctness Properties

- 时间：timestamp + 8h 后按 UTC 取值，无夏令时，浏览器时区无关
- 筛选：conditions 数组 $and，searchQuery 作为附加条件
- 标签：入库前统一 sanitizeTags，超限 400 拒绝
- 无标签时管理端筛选值为空即不传该参数

## Error Handling

- facets 失败：筛选下拉降级为仅手输/固定类型词表
- username 不存在：返回空列表而非 500
- 相册下拉数据量：管理端相册数取 limit 1000

## Test Strategy

- 本地 API：上传带 tags → 库内断言；admin 六维逐项与组合断言；facets 返回结构断言
- 时间：formatDate(ts) 与 TZ=Asia/Shanghai date 一致
- 布局：三模式切换渲染与 localStorage 持久
- 部署后线上冒烟：上传带标签、管理端筛选、footer 版本号北京时间
