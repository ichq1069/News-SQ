# 视频库封面与视频笔记分类

## Goal

内容库「视频库」的每张卡片展示真实封面或明确占位，消除整页空白；视频笔记在卡片与详情中正确标记为视频，并在重新采集后保留封面信息。

## Background

- 线上「内容库 / 视频库」24 条卡片封面全部空白。
- `VideoGalleryView` 直接渲染 `<video preload="metadata">`，没有 `poster`，也不读取所属笔记的 `cover_url`。
- 部分跨平台视频笔记只有视频资产，没有图片资产；原始 JSON 也可能没有顶层 `cover_url`。
- XHS 抓取 `_save_normalized_notes` 在存在 `video_url` 时只写视频资产，丢弃同一笔记的封面图片；批量保存路径则会同时写入图片与视频资产。

## Requirements

- R1 视频库卡片按以下顺序取封面：笔记 `cover_url` → 笔记首个图片资产 → `raw_json.cover_url` → 服务端视频抽帧缩略图 → 占位图。
- R2 封面加载失败时显示占位，不出现纯黑或空白块。
- R3 卡片点击、Shift 区间选择、拖拽框选、全选/清空、删除、云存、Telegram 同步、导出直链保持现有行为。
- R4 内容库卡片类型判定在 `work_type`、`model_type`、`type` 均缺失时，若笔记包含视频资产则标记为视频。
- R5 XHS 抓取保存视频笔记时，同时保存封面图片资产；`raw_json` 顶层持久化 `cover_url`、`image_urls`、`video_url`、`type`，供后续列表与详情使用。
- R6 变更向后兼容：已有图片资产、视频资产、签名 URL、删除与回收站逻辑不变。
- R7 封面图使用现有 `thumbMediaUrl`，带 `loading="lazy"`、`referrerPolicy="no-referrer"`，并与图片库宽度档位一致。

## Non-Goals

- 不改变视频文件存储、云存、Telegram 同步或下载流程。
- 不为每条视频生成并持久化新封面文件。
- 不调整图片库布局与内容库筛选条件。
- 不新增视频播放器交互；本次只修复封面呈现。

## Acceptance Criteria

- [ ] 视频库不存在纯空白卡片；有封面源的卡片显示封面，无封面源的卡片显示占位或抽帧缩略图。
- [ ] 点击卡片仍切换选中状态，Shift 点击、框选、全选、清空、删除、云存、TG 同步、导出直链均可用。
- [ ] 内容库卡片中，raw 无类型字段但含视频资产的笔记显示「视频」标签。
- [ ] 新抓取的 XHS 视频笔记生成图片封面资产，且 `raw_json.cover_url` 非空（源数据含封面时）。
- [ ] 已有笔记的 `cover_url`、`video_url`、`asset_urls` 返回结构不变。
- [ ] `cd /workspace/xhs/frontend && npx tsc --noEmit` 通过。
- [ ] `cd /workspace/xhs && python3 -m pytest tests/backend/test_api.py -q` 中与笔记保存/序列化相关的用例通过。

## Notes

- 线上样本：205 个视频资产，XHS 视频笔记均有图片资产，因此主因在前端未使用封面；后端补齐用于防止后续抓取丢封面。
- 跨平台 41 条视频笔记没有图片资产，依赖抽帧或占位兜底。
