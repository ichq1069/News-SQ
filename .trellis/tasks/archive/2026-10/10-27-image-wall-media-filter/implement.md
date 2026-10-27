# 实施计划：图片墙按图文/视频筛选

## 前置

- 任务状态需为 `in_progress`（`task.py start` 后）再改代码。
- 已读：`prd.md` → `design.md`。

## 步骤

### 1. 后端筛选

- [ ] 1.1 `xhs/backend/app/api/notes.py` `get_asset_wall` 增加 `media: Optional[str] = Query(None, pattern="^(image|video)$")`。
- [ ] 1.2 构造 `video_exists` 子查询，按 `media` 加 `where(video_exists)` / `where(~video_exists)`，保持其他筛选与排序不变。
- [ ] 1.3 确认 `total` 计算使用同一 `statement.subquery()`。

验证：`cd /workspace/xhs && python3 -m py_compile backend/app/api/notes.py`

### 2. 后端测试

- [ ] 2.1 新增 `xhs/tests/backend/test_notes_wall.py`：复用 `TestClient`，SQLite 覆盖 `get_db`，注册用户拿 Bearer token，插入 3 篇笔记与资产。
- [ ] 2.2 断言：`media=video` 只含视频笔记封面；`media=image` 只含纯图文；缺省返回全部；`media=xxx` 返回 422；`total` 与条目数一致。

验证：`cd /workspace/xhs && python3 -m pytest tests/backend/test_notes_wall.py -q`

### 3. App 网络层

- [ ] 3.1 `ApiService.kt` `wallAssets` 增加 `@Query("media") media: String? = null`。
- [ ] 3.2 `QuickSaveRepository.kt` `wallAssets` 增加 `media: String? = null` 并透传。

### 4. App 状态层

- [ ] 4.1 `ImageWallUiState` 增加 `media: String? = null`。
- [ ] 4.2 新增 `setMedia(value: String?)`：相同值返回；否则清空 `selected` 并 `load(reset = true)`。
- [ ] 4.3 `load()` 调用 `repository.wallAssets` 时传入 `media = current.media`。

### 5. App 视图层

- [ ] 5.1 `ImageWallScreen` 参数与 `ImageWallRoute` 接线增加 `onMediaChange: (String?) -> Unit`。
- [ ] 5.2 状态 chips 上方新增一行「全部 / 图文 / 视频」，选中态读取 `state.media`。
- [ ] 5.3 空结果沿用现有空态，不新增分支。

### 6. 构建与自检

- [ ] 6.1 `cd /workspace/xhs/android && ./gradlew :app:assembleDebug -x bumpVersion`（后台终端，带超时）。
- [ ] 6.2 `aapt dump badging app/build/outputs/apk/debug/app-debug.apk | head -1` 确认版本仍为 2.0.12/52。
- [ ] 6.3 人工核对：切换筛选后分页、选择、删除、加私密、推送 STB 均正常。

### 7. 收尾（需用户确认再执行）

- [ ] 7.1 后端同步到 `/opt/xhs/backend/app/` 并重启 `xhs-all-in-one`，按 `guidelines.md` 冒烟。
- [ ] 7.2 spec 更新（若产生新约定）。
- [ ] 7.3 提交（仅用户要求时）。

## 回滚点

- 步骤 1 完成后：仅后端参数，旧 App 不受影响，可直接回退单文件。
- 步骤 5 完成后：App 隐藏筛选行即可恢复原交互。
