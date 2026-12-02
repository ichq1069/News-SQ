# 公众号文章小程序码按文章日截止 技术设计

Feature Name: 2026-12-02-wechat-article-scene-day-cutoff
Updated: 2026-12-02

## Description

草稿流程生成的文章小程序码 scene 为 `{bindingId}.{YYYYMMDD}`，业务日已经进入 scene。当前相册可见截止点只由 `binding.date_mode` 与解锁时刻计算，scene 里的业务日仅用于日历与归因，导致旧文章码能看到最新图片。

本次在 SQ 后端新增绑定级配置「按文章日截止」与「旧文章提示文案」。当绑定开启该配置且请求 scene 带业务日 D 时，后端用 D 当日结束时刻作为可见截止点，写入 STB 入口令牌；旧文章请求额外返回提示文案，小程序相册页用现有弹窗能力展示一次。STB 图床沿用既有入口令牌与 cutoff 机制，不做改动。

## Architecture

```mermaid
graph TD
    A["公众号文章小程序码"] --> B["小程序相册页 pages/album/album"]
    B --> C["SQ 后端 /albums/{id}/images?scene=..."]
    C --> D["解析 scene 业务日 D"]
    D --> E["计算 cutoff=set(D,23:59:59.999999) 且 clamp 到当前时刻"]
    E --> F["写入 STB 入口令牌 cutoff/dateMode"]
    F --> G["STB 相册会话与列表过滤"]
    C --> H["返回 stale_notice 与 cutoff_label"]
    H --> B
    B --> I["wx.showModal 展示一次"]
    J["管理端绑定配置"] --> K["scene_cutoff_mode / stale_notice"]
    K --> C
```

关键点：可见范围的权威计算留在 SQ 后端，STB 只执行令牌里的 cutoff；提示文案由后端下发，小程序只负责展示。后续同类规则（例如改为 D-1、按发行时刻）通过新增 `scene_cutoff_mode` 取值并在服务端切换即可生效。

## Components and Interfaces

### 1. 绑定配置（backend/app/models/wechat_album.py）

在 `WechatAlbumBinding` 增加两列：

- `scene_cutoff_mode: str`，`String(16)`，默认 `"off"`。取值：
  - `off`：沿用 `date_mode`。
  - `issue_day`：带场景日时按场景日当日结束截止。
- `stale_notice: str`，`Text`，默认空串。为空时后端使用默认文案。

在 `backend/app/core/database.py` 的启动补列逻辑中加入 `ALTER TABLE ... ADD COLUMN`（沿用现有 `wechat_draft_articles` 补列模式），兼容存量库。

### 2. scene 解析与截止计算（backend/app/services/wechat/album_scenes.py）

新增纯函数：

- `parse_scene_day(scene: str) -> date | None`
  - 匹配 `^\d{1,10}\.(\d{8})$` 与 `^\d{8}$` 与 `^[A-Za-z0-9_-]{1,16}_(\d{8})$`，校验日期合法。
  - 无法解析返回 `None`。
- `issue_day_cutoff(day: date, *, now: datetime) -> tuple[datetime, None, None]`
  - `end = datetime(day.y, day.m, day.d, 23, 59, 59, 999999)`（naive，上海口径）。
  - 返回 `min(end, now)`，`day_start/day_end` 均为 `None`，让 STB 只按 cutoff 过滤。

### 3. 可见范围决策（backend/app/services/wechat/mini.py）

新增内部数据结构与函数：

```python
@dataclass
class AlbumVisibility:
    date_mode: str            # 传给 STB 令牌的日期模式
    cutoff: datetime | None   # 可见截止点
    day_start: datetime | None
    day_end: datetime | None
    scene_day: date | None
    stale_notice: str         # 空串表示不提示
```

`resolve_visibility(binding, scene, *, now=None) -> AlbumVisibility`：

1. `scene_day = parse_scene_day(scene)`。
2. 若 `binding.scene_cutoff_mode == "issue_day"` 且 `scene_day` 存在：
   - `date_mode = "before_issue_keep"`，`cutoff = issue_day_cutoff(scene_day, now)`。
   - `stale_notice = binding.stale_notice or DEFAULT_STALE_NOTICE`，当且仅当 `now.date() > scene_day`。
3. 否则回落到 `link_service.compute_cutoff(binding.date_mode, now=anchor)`，`stale_notice=""`。

改造 `_album_access_token` 接收 `AlbumVisibility`（或显式 cutoff/date_mode/scene_day），缓存键加入 `scene_day` 与 `date_mode`，避免不同文章日复用同一令牌。

在以下入口统一使用 `resolve_visibility`：

- `list_album_images`（`mini.py:1480`）：替换 `_album_access_token` 与 `cutoff_label` 计算，响应新增 `scene_day`、`stale_notice`、`stale_article`。
- `album_daily_counts`（`mini.py:1621`）：同一 cutoff，保证日历与列表一致。
- `list_album_notes`（`mini.py:1721`）：同一 cutoff。
- 失效图片上报（`mini.py:4598` 附近）：可选，沿用同一解析以保证一致性。

`cutoff_label` 在 `issue_day` 模式下返回 `仅可查看 YYYY-MM-DD 及之前的内容`，其它模式保持现状。

### 4. 绑定 CRUD 与序列化（backend/app/api/wechat/album_router.py）

- `BindingPayload` / `BindingUpdatePayload` 增加：
  - `scene_cutoff_mode: str = Field(default="off", pattern="^(off|issue_day)$")`
  - `stale_notice: str = Field(default="", max_length=255)`
- `_detail` 返回这两个字段。
- 创建/更新沿用现有 `setattr` 循环，无需额外分支。

### 5. 管理端表单（frontend/src/pages/wechat/bindings-page.tsx）

- `BindingForm` 增加 `scene_cutoff_mode`、`stale_notice`。
- 在绑定表单新增：
  - 「文章二维码截止」下拉：`关闭（沿用日期模式）` / `按文章业务日截止（当日及以前）`。
  - 「旧文章提示」输入框，占位符为默认文案。
- 编辑回填与提交沿用现有字段映射。

### 6. 小程序端最小改动（miniprogram/pages/album/album.js）

在 `applyList` 写入响应数据后调用新增方法：

```js
maybeShowStaleNotice(data) {
  if (!data || !data.stale_article) return
  if (this._staleNoticeShown) return
  this._staleNoticeShown = true
  const content = data.stale_notice || '如需查看最新图片，请前往微信公众号获取最新一期文章的小程序码扫码查看。'
  wx.showModal({ title: '提示', content, showCancel: false, confirmText: '知道了' })
}
```

`onLoad` 初始化 `this._staleNoticeShown = false`。本次仅新增该方法与调用，约 10 行，不改 wxml、不改页面参数。

## Data Models

`wechat_album_bindings` 新增：

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| scene_cutoff_mode | varchar(16) | off | off / issue_day |
| stale_notice | text | 空串 | 旧文章弹窗文案，空串用默认 |

STB 入口令牌沿用现有字段：`dateMode`、`cutoff`、`dayStart`、`dayEnd`、`albumId`、`viewerHash`、`exp`。`issue_day` 模式下 `dateMode=before_issue_keep`、`cutoff=当日结束`、`dayStart/dayEnd=null`。

## Correctness Properties

1. 场景日 D 的请求，列表、统计、手记使用同一 cutoff，互不矛盾。
2. `now` 晚于 D 时 cutoff 恒为 D 当日结束；`now` 在 D 当天时 cutoff 为 `now`，不会出现未来时间。
3. scene 无有效日期或开关关闭时，行为与改动前完全一致。
4. 同一用户不同 scene 日不复用同一 STB 会话令牌。
5. 旧文章提示只在 `now.date() > scene_day` 时下发；同一页面最多弹一次。

## Error Handling

- scene 非法：忽略场景日，回落 `date_mode`，不报错。
- `stale_notice` 超长：创建/更新时按 `max_length=255` 拒绝。
- STB 会话换取失败：保持现有空 token 处理，列表按既有错误路径返回。
- 配置读取异常：`scene_cutoff_mode` 非法值按 `off` 处理。

## Test Strategy

后端（`tests/backend/`）：

- `test_wechat_album_scene_cutoff.py`
  - `parse_scene_day` 合法/非法/未来日期用例。
  - `issue_day_cutoff` 当日结束与 clamp 到 now。
  - `resolve_visibility`：开关开 + 场景日 → cutoff 为当日结束；开关关 / 无场景日 → 回落 date_mode。
  - `list_album_images` 通过 monkeypatch `stb_sources` 捕获入口令牌 payload，断言 `cutoff`、`dateMode` 正确；断言响应 `stale_article/stale_notice`。
  - 缓存键包含场景日：两个不同 scene 命中不同 token。
- `test_wechat_album_links.py` 回归，确认现有 date_mode 行为未变。

前端：

- 手动验证绑定表单保存与回填两个新字段。

小程序：

- 开发者工具模拟 scene=`{bindingId}.{过去日期}`，确认弹窗出现一次；同一天日期不弹；无 scene 不弹。

## References

[^1]: (backend/app/services/wechat/mini.py#L1025) - `_album_access_token` 与 cutoff 计算
[^2]: (backend/app/services/wechat/mini.py#L1480) - `list_album_images`
[^3]: (backend/app/services/wechat/album_links.py#L99) - `compute_cutoff` 与日期模式
[^4]: (backend/app/services/wechat/drafts.py#L1665) - 文章日期小程序码 scene 生成
[^5]: (miniprogram/pages/album/album.js#L409) - 相册页 scene 解析与加载
[^6]: (miniprogram/utils/scene.js#L12) - 小程序 scene 解析
[^7]: (backend/app/api/wechat/album_router.py#L68) - 绑定序列化与 CRUD
