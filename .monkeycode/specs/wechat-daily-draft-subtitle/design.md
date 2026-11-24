# 微信草稿当日图 + AI 副标题 + 日期小程序码

Feature Name: wechat-daily-draft-subtitle
Updated: 2026-11-24

## Description

草稿生成统一引入「业务日」：定时取执行当日，手动生成可选定日（默认当日）。图片只取该日入库内容；标题在模板渲染后追加 AI 根据该日图片生成的 ≤7 字副标题（允许标点）；所有草稿生成路径文末强制插入携带业务日 scene 的小程序码，扫码按日筛选，渠道列表可见日期。

## Architecture

```mermaid
flowchart TD
  subgraph paths [草稿生成路径]
    S[run_schedule 定时]
    N[from-notes]
    A[auto-from-albums]
    B[batch-generate]
    D[POST /drafts 编辑器]
  end
  BD[业务日 business_day] --> S
  BD --> N
  BD --> A
  BD --> B
  BD --> D
  BD --> IMG[按日抽图 STB day / Note.created_at]
  IMG --> SUB[AI 副标题 ≤7 字]
  SUB --> TITLE[模板渲染 + 空格 + 副标题]
  TITLE --> QR[日期 scene 小程序码强制入稿]
  QR --> C[WechatDraftTaskLog 记录]
```

## Components and Interfaces

### 业务日
- `normalize_business_day(day: str | None) -> str`：校验 `YYYY-MM-DD`，空则东八区当日。
- `render_title_template(..., business_day=...)`：`{date}` 等变数按业务日渲染。

### 按日抽图
- STB：`list_stb_images(..., day=business_day)`（已有 `day` 参数，接线到 `_schedule_items` / `create_auto_from_albums`）。
- 平台：`list_platform_media(..., day=...)` 过滤 `func.date(Note.created_at) == day`。
- 当日无候选 → `WechatError(-1, "当日无可用图片")`，不创建草稿。

### AI 副标题
- `generate_ai_subtitle(db, user, image_urls, business_day) -> str | None`
- 使用用户默认 text `ModelConfig` + 多图 `image_url` content；提示词要求 ≤7 字中文、可含标点。
- 超长截断至 7 字；无模型/失败/超时 → `None` 并记日志。

### 标题终稿
- `f"{rendered} {subtitle}".strip()[:MAX_TITLE]`（`MAX_TITLE=64`）。

### 日期小程序码
- `ensure_dated_channel_qr(db, account, user, business_day, preferred_qrcode_id=None) -> WechatQrcode`
  - 基渠道：`preferred_qrcode_id` 或账号下首个启用的 miniprogram `WechatQrcode`。
  - 日期 channel：`{base}_{YYYYMMDD}` 或带 `binding_id` 时 scene=`{bindingId}.{YYYYMMDD}`，总长 ≤32。
  - upsert 同 channel 行；`qr_url` 指向 `/api/wechat/mini/brandcode?scene=...&page=...`。
  - 无基渠道 → `WechatError(-1, "未配置小程序渠道码，无法生成日期小程序码")`。
- `append_date_qrcode(db, account, user, articles, business_day, preferred_qrcode_id)`：对每篇文章 `content_html` 追加图片块。
- 全部路径接线：`run_schedule`、`create_from_notes`、`create_from_assets`、`create_auto_from_albums`、`create_from_image_items`、`create_draft`（编辑器）。

### 小程序
- `utils/scene.js`：`parseScene(scene) -> { bindingId, day: 'YYYY-MM-DD' | '' }`
  - 支持 `(\d{8})$`、`(\d{4})(\d{2})(\d{2})`、`{bindingId}.{YYYYMMDD}`。
- `album.js onLoad`：从 `query.scene`/`entryScene` 解析 day → `pickDay(day)`；bindingId 缺省时用 scene 中的 id。
- `albums.js`/`app`：scene 含 bindingId+day 时跳转相册并带日。

### API / 前端
- Payload 增加可选 `business_day: str`（`DraftPayload`/`FromNotesPayload`/`AutoDraftPayload`/`BatchGeneratePayload`）。
- 草稿生成 UI 增加日期选择（默认今天）。
- 渠道码列表展示带日期的 channel/scene。

## Data Models

- 无新表。日期体现在 `WechatQrcode.channel` / `scene_str`（每日 upsert 一行）与任务日志 message。
- 可选：`WechatDraft` 若有 JSON 字段则写入 `business_day`；否则仅日志。

## Correctness Properties

1. 同一账号不同业务日的码 scene 不同 → `brand_code` 缓存键不串日。
2. 业务日图片集合与标题 `{date}`、码中日期三者一致。
3. AI 失败不阻断草稿；当日无图必须失败。
4. 任一生成路径成功产出的草稿均含日期码块。

## Error Handling

| 场景 | 行为 |
|------|------|
| 当日无图 | 失败，日志「当日无可用图片」 |
| 无模型/副标题失败 | 仅模板标题，日志降级原因 |
| 无基渠道码 | 生成失败，明确报错 |
| brand_code 请求失败 | 该路径生成失败（强制码） |
| 非法 business_day | 400 / WechatError |

## Test Strategy

- `tests/backend/test_wechat_daily_draft.py`：
  - `normalize_business_day` / 标题拼接与 7 字截断
  - `_schedule_items` 空日失败
  - `ensure_dated_channel_qr` scene 含日期且两日不同
  - `generate_ai_subtitle` mock 成功/失败/超长
  - `create_from_image_items` 产物含日期码块（mock 上传）
- 手动：定时跑一次、批量生成一次、扫码核对日。

## References

- drafts: `xhs/backend/app/services/wechat/drafts.py`
- sources: `xhs/backend/app/services/wechat/sources.py`
- mini_qr: `xhs/backend/app/services/wechat/mini_qr.py`
- album: `xhs/miniprogram/pages/album/album.js`
