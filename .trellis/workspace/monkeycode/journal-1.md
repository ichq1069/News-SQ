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

## 2026-10-27 订阅号二维码图片、相册分流与访问手册

- 任务：`.trellis/tasks/10-27-official-image-push`、`10-27-album-open-routing`、`10-27-album-user-guide`（父任务 `10-27-wechat-content-album-ux`）。
- 二维码：线上实测二维码创建约 1.7s、下载 1.2-1.9s、素材上传 1.3-2.9s，同步被动回复必然超时，因此改为「文本立即回复 + 后台客服图片」。`bridge.BridgeReply(text, bind_code)` 不再在回调内调用微信接口；`image_reply.deliver_qrcode_image` 在后台完成二维码生成、素材上传、客服图片发送并写出站 `WechatMessage`。
- 分流：微信内引导页三个返回点统一补 `mini_url`；绑定创建/更新测试覆盖 `true`/`miniapp` 默认值与 `unlock_open_mode` 非法值；浏览器票据补充一次性与跨链接 410 测试；小程序 `access.open_mode` 参数化验证。
- 手册：新增公开 `/wechat/guide` 与 `GET /api/wechat/public/guide`，版本来自 `miniprogram/config.js` 的 mtime 缓存，小程序入口用 `mini.home_url` 生成的 URL Link（缓存 1 小时），绑定页提供复制入口。
- 验证：微信后端 71 passed；相册相关 31 passed；手册相关 25 passed；前端 `tsc --noEmit` 与 `npm run build` 通过。
- 提交：`2ed6cbf`、`a8a62cb`、`a2ede34`、`d678048`、`027ca0a`、`222002c`。
- 线上：后端已 rsync 并重启，`/health` 200；`/api/wechat/public/guide` 返回版本 2.3.0 与可用 URL Link；`/wechat/guide` 返回 200 且构建产物含手册文案。
- 未完成：`official-image-push` 步骤 9 需要真实微信用户发送「绑定」后目视确认图片到达；后台链路已验证，向无效 openid 发送会按预期记录 `failed`。
- 后续：`10-27-mini-ui-reference` → `10-27-mini-diy-mine-page` → `10-27-mini-album-upload`，再做父任务集成验收。
