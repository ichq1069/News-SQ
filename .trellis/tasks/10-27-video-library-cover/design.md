# 视频库封面修复设计

## 现状与根因

### 前端

`frontend/src/pages/platforms/xhs/library-page.tsx` 的 `VideoGalleryView`：

- 只遍历 `note.assets` 中 `asset_type === "video"` 的资产。
- 每条视频只保留 `url / noteId / title / assetId / cloud`，丢弃所属笔记的封面。
- 卡片主体渲染 `<video src={v.url} preload="metadata">`，没有 `poster`。
- 视频源需要鉴权、防盗链或解码延迟时，卡片呈现为空白。

### 后端

`backend/app/api/platforms/xhs/crawl.py` 的 `_save_normalized_notes`：

```
if video_url:
    只写 video 资产
else:
    写 image_urls 或 cover_url
```

同一文件中的 `_raw_with_metrics` 只写入 `note_url/tags/互动数`，没有写入归一化后的 `cover_url/image_urls/video_url/type`。批量保存接口 `backend/app/api/notes.py::_batch_save_notes_locked` 已同时写入图片和视频资产，可作为一致性参照。

## 设计

### 1. 前端视频卡片

把 `videos` 元素扩展为：

```ts
type VideoCard = {
  key: string;
  url: string;
  noteId: number;
  title: string;
  assetId?: number;
  cloud: boolean;
  cover: string;
};
```

取封面时复用现有函数：

```ts
const cover = getSavedNoteCoverUrl(note);
```

`getSavedNoteCoverUrl` 的顺序是 `cover_url → asset_urls[0] → raw cover_url/image_url`。若为空，在渲染时使用 `videoThumbMediaUrl(v.url)`；该接口已存在并缓存抽帧结果。

卡片渲染改为：

- 有封面：`<img src={thumbMediaUrl(cover, note.platform, thumbWidth("cover"))} loading="lazy" referrerPolicy="no-referrer">`
- 加载失败：`onError` 切到 `videoThumbMediaUrl(v.url)`，再失败切占位。
- 始终覆盖半透明播放图标，保持视频语义。
- 点击区域、Checkbox、`data-ds-key`、选择逻辑保持不变，避免破坏框选。

选择 `<img>` 而非 `<video poster>` 的原因：

- 避免 24 个视频同时发 metadata 请求与解码。
- 抽帧接口按需触发，且只在没有笔记封面时使用。
- 现有卡片点击只负责选中，没有内嵌播放行为，替换不改变交互契约。

### 2. 类型判定

`getRawNoteType` 增加资产回退：

```ts
const rawType = ...;
if (rawType) return rawType;
return note.assets?.some((a) => a.asset_type === "video") ? "video" : "note";
```

这样跨平台 raw 缺字段时仍能显示正确标签。

### 3. 后端抓取保存

`_save_normalized_notes` 改为：

1. 先写图片资产：`_image_urls(normalized)`。
2. 若有视频，再写视频资产。
3. 图片资产与视频资产都走现有 `_download_asset` 与 AssetReaper 流程。

`_raw_with_metrics` 增加：

```python
"cover_url": normalized.get("cover_url", ""),
"image_urls": normalized.get("image_urls", []),
"video_url": normalized.get("video_url", ""),
"type": normalized.get("type", ""),
```

注意保持 `raw` 原有键优先，新增字段只在缺失时补齐，避免覆盖平台原始字段。实现时用 `setdefault` 或先展开 raw 再补空值。

### 4. 兼容性

- `_serialize_note` 的 `cover_url` 优先取图片资产，新增图片资产后自然有值。
- 视频库筛选仍以 `asset_type === "video"` 为准，不受封面图片影响。
- 图片库可能出现视频封面图；这与批量保存路径的现有行为一致。
- 已存在的笔记不改动；无需数据库迁移。

## 验证

- 构造一条只有视频 + 封面的 normalized 数据，保存后断言存在 image 资产、video 资产，`_serialize_note.cover_url` 非空。
- 前端 `VideoGalleryView` 用真实接口数据手动验证：有封面、无封面、封面 404 三种情况。
- `npx tsc --noEmit`。
- 定向 pytest：笔记保存与序列化相关用例。

## 回滚

- 前端改动集中在 `library-page.tsx`，回滚该文件即可恢复原行为。
- 后端改动集中在 `crawl.py`，回滚后新抓取不再补封面图片资产；已有数据不受影响。
