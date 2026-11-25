# App Wall Swipe Select

Feature Name: app-wall-swipe-select  
Updated: 2026-11-25

## Description

内容库图片墙在既有「点选 + 批量操作条」上增加单指划拉选中：按住格子拖过，沿途未选中项加入 `selected`；已选保持。范围仅 `ImageWallScreen`（3 列网格 + 2 列瀑布流）。滚动走网格空白/页脚、屏幕边缘未命中区、双指。

## Architecture

```mermaid
flowchart TD
    User[用户单指按下格子] --> Slop[移动超过 touchSlop]
    Slop -->|命中格子| Swipe[进入划拉手势]
    Slop -->|空白/未命中| Scroll[不消费事件 允许列表滚动]
    Swipe --> Hit[layoutInfo 命中测试]
    Hit --> VM[ImageWallViewModel.selectDuringSwipe 仅追加]
    VM --> Bar[selectionMode 批量操作条复用 selected]
    Multi[第二指出现] --> Scroll
```

## Components and Interfaces

| 组件 | 职责 |
|------|------|
| `ImageWallViewModel.selectDuringSwipe(id)` | 若 `id` 不在 `selected` 则加入；不 toggle、不发请求 |
| `ImageWallScreen` 网格外层 `Box.pointerInput` | 手势：slop、命中、多指取消、消费 move/up |
| `hitWallAsset(...)` | 用 `LazyGrid`/`LazyStaggeredGrid` 的 `layoutInfo.visibleItemsInfo` + scroll 做内容坐标命中 |
| 既有 `WallTile` / 操作条 | 不改交互契约；划拉共用 `selected` |

### 手势规则

1. `down` 后单指位移 > `viewConfiguration.touchSlop` 才判定手势意图。
2. 起点命中已渲染格子 → `isSwipe=true`，对后续 move 消费并 `selectDuringSwipe`。
3. 起点未命中（间隙、padding、页脚）→ 不消费，列表可滚。
4. `event.changes.size > 1` → 取消划拉意图、不消费，双指滚动。
5. 划拉中抬手 → 消费 up，避免触发 `WallTile` 点击 toggle；非划拉的 tap 仍走既有 click。

### 命中坐标

- `LazyGridState` / `LazyStaggeredGridState` 实现 `ScrollableState`，用 `state.value` 作为主轴 scroll。
- 内容坐标：`content = pointer + Offset(0, scroll)`（网格主轴为 Y）。
- 与 `item.offset`/`item.size` 矩形求交；`item.key` 即 `WallAsset.id`。
- 仅测 `visibleItemsInfo`，不触发 `loadMore`。

## Data Models

无新持久化模型。仅扩展内存态：

```kotlin
// 既有
selected: Set<Long>
// 新增调用
selectDuringSwipe(id: Long) // selected = selected + id（若缺失）
```

## Correctness Properties

1. 划拉不从 `selected` 移除任何 id（语义 A）。
2. 划拉不调用 repository / 不重置分页。
3. `selected` 非空时 `selectionMode` 与操作条行为与点选一致。
4. `clearSelection` 后划拉产物一并清空。
5. 点击未超过 slop → 行为与改前一致。
6. 整理页 `TidyScreen` 行为不变。

## Error Handling

- 命中失败（手指在间隙）：本帧跳过，不报错。
- 多指：放弃本次划拉，事件交给滚动。
- 无异常上抛路径；失败不影响既有批量 API 错误处理。

## Test Strategy

- 单元：`selectDuringSwipe` 只增不减、重复 id 幂等。
- 编译：`xhs/android` assemble 相关 variant 或 compile 任务。
- 真机：网格拖过多张 → 操作条计数上升 → 取消清空；双指可滚；单击仍 toggle；整理页无划拉。

## References

- `.monkeycode/specs/app-wall-swipe-select/requirements.md`
- `xhs/android/.../ui/library/ImageWallScreen.kt`
- `xhs/android/.../ui/library/ImageWallViewModel.kt`
