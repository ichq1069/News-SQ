# 游客访问计数

Feature Name: album-viewcount
Updated: 2026-10-07

## Description

游客浏览相册分享页时累计访问数并展示在头图统计行；同一设备指纹对同一相册只计一次，登录用户与相册所有者不计数。

## Requirements

- R1 (Ubiquitous): 相册分享页首次被游客成功加载后，系统 SHALL 将该次访问计入相册访问数。
- R2 (Ubiquitous): 系统 SHALL 基于设备指纹对同一设备的重复访问去重，一个指纹对一个相册最多累计 1 次。
- R3 (Ubiquitous): 已登录用户浏览相册时，系统 SHALL NOT 计入访问数。
- R4 (Ubiquitous): 相册头图统计行 SHALL 展示当前访问数（照片 · 视频 · 关注 · 访问）。
- R5 (Unwanted): 上报失败 SHALL NOT 阻塞相册内容浏览。

## design 摘要

- 后端：`Album.viewCount` + `AlbumVisit{album, fingerprint}` 唯一索引；`POST /api/public/albums/:albumId/view` upsert 访问记录，`counted=true` 时 `$inc viewCount`；images/notes 首页 stats 附带 `viewCount`。
- 前端：`stores/fingerprint.js`（UA/屏幕/时区/硬件并发/canvas 组合 hash，localStorage 持久）；分享页仅 `!userStore.token` 时上报，sessionStorage 防同会话重复；stats 行显示「N 访问」，上报返回值即时刷新。
- 依赖项：R5→前端 catch 静默；R1→loadMediaNext/loadNotesNext 成功分支触发。
