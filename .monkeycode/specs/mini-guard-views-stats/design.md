# 小程序防截屏、相册浏览口径与微信实时状态

Feature Name: mini-guard-views-stats
Updated: 2026-11-24

## Description

1. 小程序敏感页（解锁页、相册页）接入截屏检测与金融级示警；微信小程序无法真正阻断截屏时以弹窗示警为主。
2. 相册页「浏览」数改为小程序侧行为统计（小程序用户打开/停留），不再展示 STB 网页游客 `viewCount`。
3. SQ 微信模块后台新增小程序实时状态与今日累计：在线人数、相册浏览人数、广告播放人数、完播率、小程序广告点击率。

## Architecture

```mermaid
graph TD
  subgraph MiniProgram
    SC[secure-capture util]
    AL[album page]
    UN[unlock page]
    HB[heartbeat app onShow]
    SC --> UN
    SC --> AL
    AL -->|POST album-view| API
    HB -->|POST heartbeat| API
  end
  subgraph Backend
    API[mini_router]
    SVC[mini service]
    DB[(MySQL)]
    API --> SVC --> DB
    LIVE[GET mini-admin/live] --> SVC
  end
  subgraph Admin
    MP[mini-page overview live card]
    MP -->|poll 30s| LIVE
  end
  AL -->|stats.mini_view_count| API
```

## Components and Interfaces

### 截屏防护 `miniprogram/utils/secure-capture.js`
- `enable(page)`：注册 `wx.onUserCaptureScreen`，触发时 `wx.showModal` 金融级示警（标题「安全提示」，说明内容受保护、禁止外传）
- `disable()`：`wx.offUserCaptureScreen`，页面 onHide/onUnload 调用
- 挂载页：`pages/unlock`、`pages/album`
- 平台差异：小程序侧无官方「禁止截屏」API，iOS/Android 均走「检测 + 弹窗示警」；示警文案与品牌一致

### 相册浏览（小程序口径）
- 后端 `list_album_images` page=1 时：
  1. 轻量记一次小程序浏览（确保当日 stay 行存在，`visits` 按打开累加或首开置 1）
  2. 返回 `stats.mini_view_count` = `SUM(visits)`（channel=`miniapp`，按 binding）
- 小程序 `album.js` 展示 `stats.mini_view_count`（缺省 0）；加载成功后 fire-and-forget 上报 view
- 新 Payload/路由：复用或扩展 `POST /wechat/mini/album-stay`（seconds=0 时也记 visits）或新增 `POST /wechat/mini/album-view`

### 心跳与实时状态
- `WechatMiniUser.last_seen_at`（nullable DateTime，alembic 迁移）
- `POST /wechat/mini/heartbeat`：更新 `last_seen_at`，幂等轻量
- 小程序 `app.js onShow` + 启动后定时（可选 60s）上报
- `GET /wechat/mini-admin/live` 返回：
  - `online_users`：`last_seen_at >= now-5min` 去重
  - `today_album_view_users`：今日 `WechatMiniAlbumStay` channel=miniapp 去重 user
  - `today_ad_play_users`：今日 `WechatMiniAdView` 有记录的 user 数
  - `today_completion_rate`：今日 nonce `used_at` 非空 / 今日 nonce 创建数 ×100（分母 0 → 0）
  - `today_ad_ctr`：今日 nonce `clicked_at` 非空 / 今日 nonce 创建数 ×100（分母 0 → 0）
  - `refreshed_at`

### 后台 UI
- `mini-page.tsx` overview 增加「实时状态」Card，30s 轮询 `fetchWechatMiniLive`
- 指标：在线人数、今日相册浏览人数、今日广告播放人数、完播率%、广告点击率%

## Data Models

- `WechatMiniUser.last_seen_at: DateTime | null`
- 复用：`WechatMiniAlbumStay(visits, day_key, channel)`、`WechatMiniAdView`、`WechatMiniNonce(clicked_at, used_at, created_at)`

## Correctness Properties

- 截屏监听单页 enable/disable 成对，避免全局回调泄漏
- 浏览计数以小程序 channel 与 binding 为界，与 STB `viewCount` 隔离
- 完播率/CTR 分母为 0 时返回 0，不抛错
- 在线人数窗口固定 5 分钟，与今日累计窗口（上海时区自然日）分离

## Error Handling

- 心跳/浏览上报失败：客户端静默，不影响浏览
- live 查询异常：返回 500，前端展示错误并保留上次数据

## Test Strategy

- 后端单测：live 零值、CTR/完播率分母 0、mini_view_count 聚合、heartbeat 更新 last_seen
- 小程序：本地语法与 scene 断言；真机验证截屏弹窗与浏览数
- 前端：`tsc && vite build`

## References

- `xhs/miniprogram/utils/rewarded-ad.js`
- `xhs/backend/app/services/wechat/mini.py` record_album_stay / list_album_images
- `xhs/backend/app/services/wechat/mini_ads.py`
- `xhs/frontend/src/pages/wechat/mini-page.tsx`
