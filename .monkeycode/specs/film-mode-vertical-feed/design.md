# 影片模式：仿抖音竖向全屏流

Feature Name: film-mode-vertical-feed
Updated: 2026-10-08

## Description

分享页「影片」Tab 由「缩略图网格 + 点击进左右翻页灯箱」改为「点击即进全屏竖向影片流」：整屏沉浸播放、上下滑动切换、静音自动播放，适配 H5 移动端与桌面端（滚轮/方向键切换）。数据复用现有分页接口与 `mediaItems` 列表，新增一个全屏覆盖层组件实现流式播放。

## Architecture

```mermaid
graph TD
    A["UserPublicAlbumDetail.vue<br/>影片 Tab (view=video)"] -->|"点击影片 Tab"| B["setTab('videos')<br/>+ filmOpen = true"]
    B --> C["FilmFeed.vue 全屏覆盖层"]
    D["POST /api/public/albums/:id/images<br/>mediaType=video 分页"] --> E["mediaItems (片源列表)"]
    E -->|"items prop"| C
    C -->|"@load-more 越过末条"| F["loadMediaNext()<br/>追加分页"]
    F --> E
    C -->|"@close 恢复列表浏览"| A
```

```mermaid
stateDiagram-v2
    [*] --> idle : 打开影片流
    idle --> loading : items 为空/追加中
    loading --> playing : 首条就绪自动播放
    idle --> dragging : touch/wheel 输入
    dragging --> animating : 释放越过阈值
    dragging --> idle : 未越阈值回弹
    animating --> playing : 过渡完成播放当前条
    playing --> paused : 点击画面
    paused --> playing : 点击画面
    playing --> [*] : 关闭影片流
```

## Components and Interfaces

### FilmFeed.vue（新增，view/src/components/FilmFeed.vue）

全屏竖向影片流覆盖层。

- Props
  - `visible: boolean`（v-model:visible）— 覆盖层显隐
  - `items: Array` — 片源列表（含 `_id/url/thumb/mediaType/duration/remarks`）
  - `loading: boolean` — 列表或分页加载中
  - `hasMore: boolean` — 是否还有下一页
  - `total: number` — 片源总数
- Emits
  - `update:visible(false)` — 关闭
  - `load-more` — 当前条为末条且 hasMore 时请求下一页
- 内部状态
  - `index: ref(0)` — 当前影片下标
  - `dragOffset: ref(0)` — 拖拽跟手位移（px）
  - `animating: boolean` — 过渡动画进行中标记
  - `muted: ref(true)` — 静音开关（初始静音保证自动播放）
  - `videoError: ref(false)` — 当前条加载失败标记
- 渲染窗口：仅挂载 `index-1 / index / index+1` 三条影片（存在时），划走即卸载（进度归零，重新进入从头播放）
- 每条 `transform: translateY((itemIndex - index) * 100% + dragOffset)`；拖拽时无过渡跟手，释放后 300ms 过渡到整屏位置
- 交互
  - 触摸：touchstart 记录起点 → touchmove 计算纵向位移（|dy|>|dx| 才接管，跟手更新 dragOffset）→ touchend |dy|>60px 触发切换，否则回弹
  - 桌面滚轮：deltaY 累计超 60px 触发一次切换，150ms 节流
  - 键盘：ArrowUp 上一条、ArrowDown 下一条、Escape 关闭、Space 播放/暂停
  - 点击画面：播放/暂停切换
- 播放控制
  - 当前条 `autoplay muted playsinline`（`muted` 初始 true，规避移动端自动播放限制）
  - 切换完成 `play().catch(() => {})`，失败保持首帧可点击播放
  - 静音按钮切换 `muted`；`ended` 时自动切换下一条并播放（最后一条且无下一页时停留结尾画面）
- 界面元素
  - 顶部：关闭按钮、`序号 / 总数`、静音按钮
  - 底部：当前影片 `remarks` 备注（有则显示）
  - 空态：无影片时显示「暂无影片」+ 关闭入口
  - 错误态：video `onerror` 显示「加载失败」+ 重试按钮（重新 load 当前条）
- H5 适配
  - `position: fixed; inset: 0; width: 100vw; height: 100dvh`（回退 `100vh`）
  - 打开时锁定 body 滚动（记录并恢复原 scrollY），关闭时解锁
  - 操作元素使用 `env(safe-area-inset-*)` 避开刘海/底部指示条

### UserPublicAlbumDetail.vue（修改）

- `setTab('videos')`：现有逻辑外追加 `filmOpen.value = true`
- 模板挂载 `<FilmFeed v-model:visible="filmOpen" :items="mediaItems" :loading="mediaLoading" :has-more="hasMore" :total="mediaTotal" @load-more="loadMediaNext" />`
- 打开时若 `mediaItems` 为空触发 `loadMediaNext(true)`（复用现有 `watch(view)` 重置加载；影片 Tab 已切换则直接复用其结果）
- 关闭：`filmOpen = false`，`view` 保持 `video`，网格列表位置与已加载分页均保留
- 灯箱不再从影片网格点击触达（`MediaCell` 在 `view=video` 时点击仍开灯箱的行为保留用于照片视图；影片流覆盖优先，流内不使用灯箱）

### 分页衔接

- 影片流到末条（index === items.length - 1）且 `hasMore`：emit `load-more` → `loadMediaNext()` 追加；追加期间末条显示加载指示，失败提示「加载失败，点击重试」（重试再次 emit）
- 追加完成后 index 不变（仍在末条），用户继续上滑进入新接入条目
- 到达 `total` 上限后不再请求

## Data Models

复用现有 Image 文档（`server/src/models/Image.js`），影片流只读：

| 字段 | 用途 |
|---|---|
| `url` | 视频源地址（当前条 `preload="auto"`，相邻 `preload="metadata"`） |
| `thumb` | 封面（可为 null，视频首帧兜底 `#t=0.1`） |
| `mediaType` | 恒为 `video`（mediaType=video 过滤） |
| `duration` | 时长徽标（可选展示） |
| `remarks` | 底部备注展示 |
| `_id` | 渲染 key |

无新增后端接口与数据结构。

## Correctness Properties

1. 影片流可见期间页面背景不发生滚动；关闭后滚动位置与列表状态还原。
2. 任意时刻最多一条影片处于播放状态（切换完成即暂停旧条）。
3. `index` 恒在 `[0, items.length-1]`；首条上滑与末条下滑不越界。
4. `items` 追加不改变当前 `index` 指向的影片（按 `_id` 校准）。
5. 静音状态在切换条目间保持。
6. 打开影片流不影响照片/手记视图的状态与分页游标。

## Error Handling

| 场景 | 处理 |
|---|---|
| 视频元素加载失败 | 当前条显示错误占位 + 「重试」按钮，重置 video 元素重新加载 |
| 分页请求失败 | 末条提示「加载失败，点击重试」，点击重新 emit `load-more`；当前影片继续可播 |
| 自动播放被拒 | `play().catch` 后保持首帧，点击画面手动播放 |
| 列表为空 | 空态文案「暂无影片」+ 关闭按钮 |
| 401 访问受限 | 沿用页面既有 `handleDenied`，影片流随页面进入受限态 |

## Test Strategy

- 手动回归（移动端视口 ≤768px 与桌面 ≥768px）：
  1. 点影片 Tab 直接进全屏流，首条静音自动播放
  2. 上滑/下滑/滚轮/方向键切换，动画与播放状态正确，越界不循环
  3. 切换后旧条暂停；点击画面播放/暂停；静音按钮开合声音且跨条保持
  4. 滑到末条自动追加分页，断网时显示可重试错误
  5. 关闭回列表，滚动位置与已加载内容保留；背景滚动已锁定
  6. 空相册影片 Tab 显示空态；视频地址失效显示重试
- 构建验证：`npx vite build` 通过（BUILD_EXIT=0）
- 回归：`node /tmp/mongo-test/test.mjs` 后端 37 项全绿（本功能纯前端，防线回归）

## References

[^1]: 当前工作区/view/src/views/UserPublicAlbumDetail.vue#L310（影片 Tab）、#L523 setTab、#L716 loadMediaNext、#L791 视图重置 watch
[^2]: 当前工作区/view/src/components/GalleryLightbox.vue#L197-L220（现有键盘/触摸交互参考）
[^3]: 当前工作区/.monkeycode/specs/film-mode-vertical-feed/requirements.md
