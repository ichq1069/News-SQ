# 分享页小程序化改造（含视频与手记后端能力）

Feature Name: share-page-miniapp
Updated: 2026-10-06

## Description

将相册分享页（`/a/:code` 与旧长链）改造为参考图的微信相册小程序风格：整幅封面头图、底部模式/类型/排序筛选抽屉、底部「照片/影片/手记」固定 Tab。后端补齐三类数据能力：mp4/mov 视频上传与元数据、手记（聚合图片备注）接口、EXIF 拍摄时间提取与存量回填。既有授权门槛、短链、灯箱跨页能力保持。

主要决策：

1. 分享页视图模式为「瀑布流/宫格/大图/日期」四模式；广场与我的页面保留瀑布流。
2. 类型筛选语义：全部=照片与视频混合列表，仅看照片/仅看视频=对应 Tab 内容，仅看实况=空态（平台无实况数据）。
3. 手记=按日期聚合的非空图片备注，读接口聚合，写复用既有图片备注编辑入口。
4. 视频卡片由客户端 `<video preload="metadata">` 渲染首帧，服务器不生成视频缩略图，不引入 ffmpeg。
5. `capturedAt` 在上传时写入（EXIF 或回退上传时间），保证字段全量非空，排序直接使用该字段。
6. 视频文件跳过 sharp 图片处理链（缩略图、转格式、水印、内容安全检测），沿用存储源、去重与删除流程。

## Architecture

```mermaid
graph TD
    subgraph Frontend["view/src"]
        HP["Hero 头图区"]
        DR["FilterDrawer 底部筛选抽屉"]
        TB["底部 Tab 照片/影片/手记"]
        CL["内容区 宫格/大图/日期"]
        LB["GalleryLightbox 视频分支"]
        NC["NoteList 手记流"]
        HP --> CL
        DR --> CL
        TB --> CL
        TB --> NC
        CL --> LB
    end
    subgraph Backend["server/src"]
        PU["POST /albums/:id/images 媒体类型与排序扩展"]
        PN["POST /albums/:id/notes 手记聚合"]
        UP["上传路由 视频分支"]
        BF["POST /admin/images/backfill-captured-at"]
        M["Image schema mediaType/capturedAt/duration"]
    end
    EX["exif-reader 解析 EXIF"]
    VD["mp4box 解析视频宽高时长"]
    PU --> M
    PN --> M
    UP --> M
    UP --> EX
    UP --> VD
    BF --> EX
```

## Components and Interfaces

### 后端

#### 1. Image schema 扩展（server/src/models/Image.js）

- `mediaType`: String, enum `['image', 'video']`, default `'image'`, 建索引 `{ album: 1, mediaType: 1 }`
- `capturedAt`: Date, default 缺省 null，上传时写入；旧数据由回填补写
- `duration`: Number, 视频时长秒，图片为空

#### 2. 上传路由视频分支（server/src/routes/images.js）

- 扩展名属 `{mp4, mov}` 走视频链：MD5 去重 → `videoMeta.js` 解析 `{width, height, duration}`（失败回退 1920×1080、duration 空）→ 跳过 sharp 处理、缩略图、水印、转格式与内容安全检测 → `pushFileToStorage` → 入库 `mediaType:'video'`, `capturedAt = date = createdAt`, `thumb: null`
- 图片链：`sharp(file.path).metadata()` 后追加 `exif.js` 解析 `DateTimeOriginal` 写入 `capturedAt`（缺失回退当前时间），`date` 同步赋值
- 格式校验沿用 `upload.allowedFormats` 文件扩展名白名单（fileFilter 已按扩展名校验）

#### 3. 新增工具模块

- `server/src/utils/exif.js`：`getCaptureTime(filePath)` — sharp 读 exif buffer，exif-reader 解析 DateTimeOriginal，异常返回 null
- `server/src/utils/videoMeta.js`：`getVideoMeta(filePath)` — mp4box 解析 moov 得宽高与时长，异常返回 `{width:1920, height:1080, duration:null}`
- 依赖新增：`exif-reader`、`mp4box`

#### 4. Config 默认与迁移（server/src/models/Config.js、view/src/views/admin/Config.vue）

- `upload.allowedFormats` 默认值追加 `mp4`、`mov`；`initialize()` 启动时对存量配置去重追加
- 管理端「允许的图片格式」下拉增加 MP4、MOV 选项，文案改「允许的上传格式」

#### 5. 公开相册接口扩展（server/src/routes/public.js `POST /albums/:albumId/images`）

请求新增：

| 字段 | 取值 | 说明 |
|------|------|------|
| mediaType | `all` / `image` / `video` | 缺省 `all`；`image`、`video` 精确过滤 |
| sortField | `capturedAt` / `createdAt` | 缺省 `capturedAt` |
| sort | `asc` / `desc` | 沿用，缺省 `desc` |

响应新增：`select` 增加 `mediaType duration capturedAt name remarks`；第 1 页附带 `stats: { photos, videos, followers }`（两次 countDocuments + followerCount）。

#### 6. 手记接口（server/src/routes/public.js 新增 `POST /albums/:albumId/notes`）

- 复用与 images 相同的可选身份识别与 `authorizeAlbumAccess` 授权
- 过滤 `{ album, remarks: { $exists: true, $ne: '' } }`，按 `sortField`/`sort` 排序，分页返回
- 响应 `{ notes: [{ _id, remarks, capturedAt, createdAt, url, thumb, width, height, mediaType, tags }], total, album }`
- 按日期分组由前端按 `capturedAt ?? createdAt` 的自然日完成

#### 7. 拍摄时间回填（server/src/routes/admin.js 新增 `POST /images/backfill-captured-at`）

- 游标遍历 `capturedAt: null` 的图片：本地文件存在且解析到 EXIF → 写 EXIF 时间；否则写 `createdAt`
- 分批 200 条，响应 `{ processed, fromExif, fromUpload }`
- Config「上传设置」折叠面板增加「回填拍摄时间」按钮与结果提示

### 前端（view/src/views/UserPublicAlbumDetail.vue 及新增子组件）

#### 1. 头图区 Hero

- 背景：候选链 `album.coverImage.url` → `coverImage.thumb` → 首图 `url` → 首条手记 `url`，失败 URL 记入集合逐个降级，全部失败回退深色渐变；`object-fit: cover` + 黑色渐变遮罩（历史数据封面可能是直连失败的远程地址，靠降级链兜底）
- 叠加：相册名（大标题）、`photos 照片 | videos 视频 | followers 关注` 统计行、所有者名、右上角「更多」胶囊按钮（`MoreOutlined` + 文字，`navigator.clipboard` 复制链接 + 提示，`margin-left: auto` 保证无返回按钮时仍靠右）
- 滚动：IntersectionObserver 观测头图哨兵，越过时显示紧凑吸顶栏（复用既有 `album-bar`，其内保留视图切换入口迁移至抽屉后的标题行）、未越过时隐藏
- 响应式：`<768` 头图高 `52vh`、全宽；`>=768` 高 `480px`、限宽 1100px 居中
- 页脚：`UserPublicAlbumDetail`/`PublicAlbumShortLink` 两路由隐藏全局版权页脚（页脚 `fixed z-101` 会压住底部 Tab `z-90`），由页面 `with-tabs` 的 `padding-bottom: 84px` 让位

#### 2. 筛选抽屉 FilterDrawer

- 触发：内容区右上「筛选」按钮；关闭：遮罩点击、向下拖拽手柄、关闭按钮
- 三节：模式（瀑布流/宫格/大图/日期）、类型（全部/仅看照片/仅看视频/仅看实况）、排序（按拍摄时间倒/正序、按上传时间倒/正序）
- 选中态浅蓝高亮 + 对勾（对齐参考图）；选择即生效并即时收起；状态存 `localStorage` 键 `album_share_view_pref`
- 手记 Tab 下仅渲染排序节

#### 3. 内容状态机

- `tab ∈ photos | videos | notes`，初始 `photos`
- `type ∈ all | photo | video | live`：`all` 为混合列表（Tab 高亮态按内容推断：混合时照片、影片均不高亮）；`photo→tab photos`、`video→tab videos`、`live` 展示「暂无实况内容」空态
- Tab 点击同步 type：照片→`photo`、影片→`video`、手记→`notes`
- `mode ∈ waterfall | grid | large | date`；`sortField`、`sortDir` 对应排序四选项

#### 4. 内容渲染

- 瀑布流：JS 按 `index % 列数` 轮流分组到独立 `.wf-col`（`display: flex` + `flex: 1`），新旧图在列间穿插，避免 CSS 多列整列顺序填充导致左新右旧；列数 4/3/2（桌面/平板/手机，`resize` rAF 同步），cell 按 `width/height` 原比例占位
- 宫格：`repeat(auto-fill, minmax(108px, 1fr))`，`aspect-ratio: 1`，手机 3 列
- 大图：单列、原比例、圆角 12px、纵向间距 12px
- 日期：按 `capturedAt ?? createdAt` 自然日分组，组间日期分隔行（`YYYY年M月D日`），组内沿用宫格
- 视频卡片：`<video preload="metadata" muted playsinline>` 首帧 + 播放图标 + `duration` 徽标（`m:ss`）
- 累计加载：列表随滚动/加载更多累计（替换分页器），保持灯箱跨页上下文（`allImages` 机制沿用，`requestPage` 按新参数请求）

#### 5. 手记流 NoteList

- 按自然日分组：日期分隔行 + 组内备注卡（文字 + 关联图缩略单列宫格）
- 点击缩略图打开既有灯箱（跨页机制沿用）

#### 6. 灯箱视频分支（view/src/components/GalleryLightbox.vue）

- `mediaType === 'video'` 时渲染 `<video controls :src>` 替代图片层，禁用滚轮缩放与图片拖拽，保留上一张/下一张与缩略图预览

#### 7. 广场与我的页面视频卡片（Gallery.vue / My.vue / Feed.vue）

- 新增共享组件 `view/src/components/MediaCell.vue`：图片走 `<a-image>`，视频走 `<video preload="metadata">` + 播放图标 + 时长徽标；三处视频卡片替换接入

#### 8. 后台图片列表（view/src/views/admin/Images.vue）

- 增加「媒体类型」列（图片/视频标签），筛选下拉复用 `typeOptions` 区分存储类型与媒体类型（新 `filterMedia` 下拉）

## Data Models

```mermaid
erDiagram
    IMAGE {
        string mediaType "image|video, default image"
        date capturedAt "EXIF或上传时间，全量非空"
        number duration "视频秒"
        string remarks "手记数据源"
        string thumb "视频为null"
    }
    ALBUM {
        number followerCount "头图关注数"
        object coverImage "头图背景"
    }
    CONFIG {
        array allowedFormats "默认含mp4/mov"
    }
```

- 分享页偏好持久化：`localStorage.album_share_view_pref = { mode, type, sortField, sortDir }`

## Correctness Properties

1. 含 EXIF DateTimeOriginal 的新上传图片 `capturedAt` 等于 EXIF 时间；无 EXIF 图片与视频的 `capturedAt` 等于上传时间
2. 回填后 `capturedAt: null` 的存量图片数为 0；本地文件缺失的图片 `capturedAt = createdAt`
3. `allowedFormats` 不含某视频格式时该格式上传返回「不支持的图片格式」错误
4. 视频上传入库后可经直链播放，MD5 重复时秒传返回既有记录
5. `mediaType=image` 与 `video` 过滤结果互斥且并集等于 `all`
6. 排序四选项分别等价于 `{capturedAt|createdAt} × {asc|desc}`，同一参数下分页无重复、无遗漏
7. 手记接口在私域未授权时返回与 images 相同的授权错误
8. 灯箱在图片与视频混排列表中翻页正常，视频可用原生控件播放
9. `pnpm build` 与服务端 `node --check` 通过；既有 9 项 notion 移除验证不受影响

## Error Handling

- EXIF 解析异常（损坏、非 JPEG、编码问题）：返回 null，回退上传时间，上传流程不失败
- mp4box 解析异常（moov 缺失、损坏文件）：回退 1920×1080 与 null 时长，上传流程不失败
- 视频超 `maxSize`、扩展名不在白名单：沿用既有 400 与 fileFilter 错误
- notes/images 请求参数 `mediaType`、`sortField` 非法值：400 返回参数错误
- 头图背景加载失败：`onerror` 切换深色渐变占位
- 手记为空、影片为空、实况恒空：统一「暂无内容」空态组件

## Test Strategy

1. **上传链**：本地上传 mp4 → 断言 `mediaType/duration/capturedAt`；jpg 带 EXIF → 断言 `capturedAt`；mp4 加入黑名单 → 400
2. **排序与过滤**：同相册混排图片与视频，遍历 4 种排序与 3 种 mediaType，断言全序与互斥性（分页 2 条逐页拼接无重复）
3. **手记**：3 张图片写入备注、2 张留空 → notes 仅返回 3 张；私域未授权 → 401/403
4. **回填**：置 `capturedAt=null` 批量调用 → 断言计数与非空
5. **前端**：`pnpm build` 退出码 0；375/768/1024/1440 四档人工核查头图、抽屉、Tab、日期分组、视频卡片与灯箱
6. **回归**：既有分享页密码解锁、申请访问、短链、灯箱跨页用例复测

## References

- [^1]: 参考图两张（会话附件）：头图统计叠加 + 筛选抽屉；宫格 + 底部 Tab
- [^2]: 当前工作区 `.monkeycode/specs/share-page-miniapp/requirements.md`
- [^3]: 当前工作区 `server/src/routes/images.js`（上传主流程）
- [^4]: 当前工作区 `server/src/routes/public.js:226`（分享页图片接口）
- [^5]: 当前工作区 `view/src/views/UserPublicAlbumDetail.vue`（分享页现状）
