# 设计：图片墙按图文/视频筛选

## 1. 边界与职责

| 层 | 位置 | 职责 |
|---|---|---|
| 后端查询 | `xhs/backend/app/api/notes.py` `get_asset_wall` | 解析 `media`，构造 EXISTS / NOT EXISTS 过滤 |
| 后端测试 | `xhs/tests/backend/test_notes_wall.py`（新增） | 用 SQLite 覆盖筛选与计数 |
| App 网络层 | `xhs/android/.../data/ApiService.kt`、`QuickSaveRepository.kt` | 透传 `media` 查询参数 |
| App 状态层 | `xhs/android/.../ui/library/ImageWallViewModel.kt` | 持有 `media`，切换时重置分页与选择 |
| App 视图层 | `xhs/android/.../ui/library/ImageWallScreen.kt` | 三态筛选 chips 与回调接线 |

## 2. 接口契约

```
GET /api/notes/assets/wall?media=image|video&...existing
```

- `media` 可选，枚举 `image` / `video`，其他值 422（FastAPI `Query(pattern=...)`）。
- 语义：
  - `video`：`EXISTS (SELECT 1 FROM note_assets v WHERE v.note_id = notes.id AND v.asset_type='video' AND v.deleted_at IS NULL)`
  - `image`：`NOT EXISTS (...)` 同上
- 响应结构不变：`{total, page, page_size, items[]}`。
- `total` 由同一 `statement.subquery()` 计算，天然与筛选一致。
- 叠加规则：`media` 与 `platform/platforms/q/cloud_marked/telegram_synced/stb_pushed` 全部 AND 叠加。

## 3. 查询实现要点

```python
video_exists = (
    select(NoteAsset.id)
    .where(
        NoteAsset.note_id == Note.id,
        NoteAsset.asset_type == "video",
        NoteAsset.deleted_at.is_(None),
    )
    .exists()
)
if media == "video":
    statement = statement.where(video_exists)
elif media == "image":
    statement = statement.where(~video_exists)
```

- 复用 `select`（已导入），无需新增 `exists` 导入。
- `note_assets.note_id` 已有索引，单笔记 EXISTS 走索引；保持现有排序与分页不变。
- 视频资产被删除后，该笔记回落为「图文」，符合按当前可见资产判定的直觉。

## 4. App 侧设计

- `ImageWallUiState` 增加 `media: String?`（`null|"image"|"video"`）。
- `ImageWallViewModel.setMedia(value)`：值相同时直接返回；变化时 `selected = emptySet()` 并 `load(reset = true)`。
- `load()` 将 `media` 透传给 `repository.wallAssets(...)`，与平台/状态筛选并列。
- `ImageWallScreen` 在状态 chips 上方新增独立一行（横向滚动）：
  - 「全部」`selected = state.media == null`
  - 「图文」`selected = state.media == "image"`
  - 「视频」`selected = state.media == "video"`
  - 点击「全部」传 `null`，其余传对应值。
- `ImageWallRoute` 增加 `onMediaChange = viewModel::setMedia`。
- 标题计数「共 N 张」直接使用筛选后的 `total`，无需改动。

## 5. 兼容与回滚

- 旧版 App 不带 `media`，行为不变；后端可单独上线。
- 回滚后端：移除 `media` 分支即可，无需数据回滚。
- 回滚 App：隐藏筛选行，其余逻辑不依赖 `media` 必填。

## 6. 验证策略

1. 后端：`py_compile` + 新增 pytest（注册用户 → 建 3 篇笔记：纯图文 2 图、视频笔记 1 封面 + 1 视频、纯图文 1 图 → 断言 `image/video/缺省/非法值` 四种请求）。
2. App：`./gradlew :app:assembleDebug -x bumpVersion` 构建通过，`aapt dump badging` 确认版本未变（2.0.12/52）。
3. 线上冒烟（部署后）：带 token 请求三种 `media`，核对 `total` 与首屏条目所属笔记类型。

## 7. 风险

- 大账号下 EXISTS 子查询对全表扫描的影响：`note_assets(note_id)` 索引可覆盖，分页 60 条内无实质影响。
- 视频笔记同时含图片资产（封面）属预期，`video` 视图会展示这些封面图。
