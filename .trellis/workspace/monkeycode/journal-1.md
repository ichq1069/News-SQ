# Journal - monkeycode (Part 1)

> AI development session journal
> Started: 2026-10-27

---


## 2026-10-27 视频库封面与视频笔记分类

- 任务：`.trellis/tasks/10-27-video-library-cover`（父任务 `10-27-wechat-content-album-ux`）。
- 改动：视频库卡片改为封面图 + 播放角标，取图顺序为笔记封面、图片资产、raw 封面、服务端抽帧、占位；`getRawNoteType` 在 raw 无类型时按视频资产回退；XHS 抓取保存改为图片资产在前、视频资产在后，并在 `raw_json` 顶层补齐 `cover_url/image_urls/video_url/type`。
- 决策：卡片用 `<img>` 替代 `<video preload="metadata">`，避免整页并发拉取视频元数据；抽帧只在没有笔记封面时触发；封面失败按候选数组回退，每个地址最多一次。
- 验证：`npx tsc --noEmit` 退出 0；`test_crawl_save_normalized_video_note_keeps_cover_image_asset` 与 `test_crawl_raw_with_metrics_prefers_platform_raw_fields` 通过；2 个批量保存评论用例在未改动的 HEAD 上也失败，属于既有后台线程数据库隔离问题。
- 提交：`ffdef15 feat(xhs): 修复视频库封面与视频笔记分类`；归档 `cadc316`。
- 后续：人工目视确认线上视频库有封面、无封面、封面失败三种卡片；继续 `10-27-official-image-push`。
