# 相册手记共享事件时间轴与本人编辑

Feature Name: album-diary
Updated: 2026-10-07

## Description

把分享页手记 Tab 从"按自然日聚合备注"改为**共享事件时间轴**：相邻 `createdAt` ≤60s 的图片聚簇为一次共享动作，条目文案「18:56 共享了 5 张图片」/「9月15日 19:35 共享了 7 张图片」，附缩略带（6 张+超量 `+N`）与事件手记（批内备注合并）。无备注事件也有影像兜底；本人可在分享页条目上「编辑/写手记」，通过日级合并保存接口一次写入。

## Architecture

```mermaid
sequenceDiagram
  participant U as 访客/本人
  participant FE as 分享页手记Tab
  participant P as POST /api/public/albums/:id/images
  participant A as POST /api/auth/albums/:id/notes/merge

  U->>FE: 打开手记 Tab
  FE->>P: 分页请求(createdAt desc, limit=40)
  P-->>FE: images + viewerIsOwner + stats
  FE->>FE: 按 createdAt 排序聚簇(相邻≤60s 同事件)
  FE-->>U: 时间轴条目(时刻+数量+缩略带6+N[+事件手记])
  alt viewerIsOwner=true
    U->>FE: 点击「编辑」/「写手记」
    FE->>A: {imageIds: 该事件图片, text}
    A->>A: 校验相册与图片归属
    A->>A: 代表图(createdAt最大)写 text, 其余图清空
    A-->>FE: 成功
    FE->>P: 重载列表
  else 非本人
    FE-->>U: 只读时间轴
  end
```

## Components and Interfaces

### 1. public.js — images/notes 接口补 `viewerIsOwner`

- 现状：images（约 L233）与 notes（约 L308）均已解析可选 Bearer Token 得到 `req.user`
- 改动：两接口响应增加 `viewerIsOwner: !!req.user && String(album.user._id ?? album.user) === String(req.user._id)`
- notes 接口（按日/按备注聚合版）保留兼容（smoke 点在用），分享页前端不再调用

### 2. auth.js — 事件手记保存接口

`POST /api/auth/albums/:id/notes/merge`（auth 中间件）

- body：`{ imageIds: string[], text: string }`（imageIds=同一共享事件内的全部图片）
- 校验：`id` 为相册且 `album.user === req.user._id`；`imageIds` 非空、每张 `Image.findOne({_id, album: id, user: req.user._id})` 命中，否则 404「图片不存在或无权操作」；`text` 去首尾后 ≤2000 否则 400
- 写入：组内 `createdAt` 最大的一张为**代表图**，`remarks = text.trim()`；其余图 `remarks = ''`（空串=该事件转回无手记状态）
- 事件聚簇只发生在前端，服务端不感知 60s 阈值，避免时区/聚簇逻辑双端不一致

同时新增 `PATCH /api/auth/images/:id/remarks`（归属校验复用 tags 端点模式，`auth.js#L901`），供未来单图编辑使用。

### 3. UserPublicAlbumDetail.vue — 共享事件时间轴

- 数据源：`loadNotesNext` 改调 images 接口（固定 `sortField=createdAt, sort=desc`），`noteItems` 存全量图；`viewerIsOwner` 存 `isOwner` ref
- 聚簇（computed `noteEvents`）：
  1. `noteItems` 已按 `createdAt` 倒序（接口保证，累计 append 保持前缀稳定）
  2. 遍历：与当前事件首图 `createdAt` 差 ≤60_000ms 则并入，否则开新事件
  3. 每事件计算：`time`（条目时间文案）、`count`、`thumbs`（前 6 张）、`overflow = count - 6`、`hasNote`、`noteText`（非空 remarks 按上传序 `\n` 合并）、`imageIds`
- 文案：当日 → `HH:mm`；非当日 → `M月D日 HH:mm`；后接「共享了 N 张图片」（数量徽标独立样式时文案可拆分，语义等价）
- 渲染：左侧竖线+圆点节点（时间文案+数量徽标），右侧卡片=缩略带（6 MediaCell+`+N` 折叠角标）[+事件手记段落]
- 编辑（`isOwner`）：节点「编辑」（有手记）/「写手记」（无手记）→ `a-modal` textarea 预填 `noteText` → `notes/merge` 提交 `{imageIds, text}` → 成功提示+重载、失败保留草稿
- 灯箱：`noteItems` 平铺 index 不变，`openLightbox('notes', index)` 与跨页追加沿用；事件缩略图点击进灯箱该事件首图位置
- 抽屉：手记 Tab 下隐藏筛选按钮（事件时间轴固定按共享时间倒序，模式/类型/排序均不适用）
- 空态：`noteItems.length === 0` 沿用现空态

### 4. 时间轴样式

- `.tl-item`：`position: relative`，容器 `::before` 左侧 2px 竖线；`.tl-dot` 圆点 10px 强调色，时间文案+数量徽标同排
- `.tl-card`：圆角 8px、深色底、距节点 12px；`.tl-thumbs` 网格 6 列（`>=768`）/3 列（`<768`），第 7 格为 `+N` 蒙层角标
- 事件手记 `.tl-note`：卡片内次级文本块，弱化字色

## Data Models

- 无 schema 变更：复用 `Image.remarks`、`Image.createdAt`；保存为多文档顺序写
- 新请求体：`{ imageIds: ObjectIdString[], text: string(≤2000) }`
- 聚簇参数：`EVENT_GAP_MS = 60_000`（前端常量）

## Correctness Properties

1. 时间轴条目按 `createdAt` 倒序且互不重叠：每张图片恰属于一个事件（相邻差 >60s 必开新事件）
2. 同一事件跨分页页边界时，累计重算聚簇后合并为一个条目
3. 非本人响应与操作路径无编辑控件；`notes/merge` 与 `images/:id/remarks` 对他人请求一律 404「图片不存在或无权操作」
4. 保存成功后该事件恰有一张图保留输入文本（代表图=组内 `createdAt` 最大），`hasNote` 与 `text` 是否为空一致
5. `text` 超 2000 或 `imageIds` 含跨相册/他人图片时整体拒绝，无部分写入
6. 无手记事件仅出现在组内 `remarks` 全空时；编辑保存后下次加载该事件转为有手记状态

## Error Handling

| 场景 | 处理 |
|------|------|
| 保存 4xx/5xx | message 提示原因，弹窗保留输入重试 |
| 保存成功 | 提示、关弹窗、重载列表 |
| 代表图判定失败（imageIds 空） | 400「没有可写入的图片」 |
| token 非法/过期 | 游客路径，`viewerIsOwner=false`，只读 |
| 分页拆断事件 | 累计列表重算聚簇，同事件合并 |

## Test Strategy

- 后端（curl + 本地 dev）：
  - images 响应 `viewerIsOwner`：本人 token=true、游客=false、他人 token=false
  - `notes/merge`：本人成功（代表图正确、其余清空）、空 text 全清、他人相册 404、超长 400、含他人 imageId 404
  - `PATCH /images/:id/remarks` 归属与长度
- 前端（build + 线上）：`pnpm build` 通过；聚簇逻辑以样例序列单测式手测（60s 边界、跨页合并）；线上 bundle 关键字（共享了/写手记）与 images 接口 `viewerIsOwner` 验证
- 回归：媒体 Tab 三模式、灯箱跨页、短链、类型筛选

## References

- [^1]: `.monkeycode/specs/album-diary/requirements.md` — EARS 需求
- [^2]: `.monkeycode/specs/share-page-miniapp/` — 分享页既有结构与手记初版
- [^3]: `server/src/routes/public.js#L233,L308` — images/notes 已有可选 JWT 解析
- [^4]: `server/src/routes/auth.js#L901` — tags 端点归属校验模式
- [^5]: `server/src/routes/images.js#L776` — 上传为单张 `upload.single`，同批上传 `createdAt` 相差秒级
