# Design Document

Feature: app-album-viewer  
Updated: 2026-11-27  
Status: **Draft — 依赖 requirements 三问确认**

## Overview

在 Android QuickSave 增加普通用户相册浏览能力；服务端复用/扩展微信相册绑定与解锁；小程序与路径生成器按配置联动。媒体层可按 ZONERAMA 文档做直连→代理与可配置 photo API。

## Current Building Blocks

| 能力 | 现状 | APP 复用候选 |
|------|------|----------------|
| 相册绑定 | `wechat_album_bindings`（`album_name`、`access_mode`、`entry_scenes`、`ad_enabled`、`privilege`） | 权限源 |
| 小程序列表 | `list_albums` 过滤 `access_mode!='qr_only'` | APP 列表同源 |
| 解锁 | `wechat_mini_unlocks` + `_today_unlock` / `privileged_unlock` | 同 subject 联动 |
| 路径码 | `wechat_path_maps`、`GET /path-map`、`pm*` scene | 扫码入口 |
| 渠道/日期码 | `scene-scan`、`binding_id` 回填 | 归因 |
| 后台素材 | `/wechat/materials`、`qrcode` save | 运营配图 |

## Target Architecture（待确认后细化）

```
APP Gallery UI
  → GET /api/albums (app session / token)
  → permission check (binding + unlock / app_only)
  → image list (configured photo_api or local assets CDN)
  → viewer (cache, swipe, download rules)
```

```
Admin / Path Generator
  → binding flags (app_only?)
  → mini QR / path map target (mini page | app deep link)
  → scene-scan stats
```

## Media Loading (from ZONERAMA docs)

1. **Primary**: direct CDN / configured base URL + albumId path
2. **Fallback**: server proxy when direct fails or requires auth headers
3. **Status**: optional `/zonerama-status` style health for ops
4. **Batch**: avoid N+1 per image when API supports list/pagination

## Permission Model (aligned, not full PRD yet)

- Existing: `any` / `qr_only` + `entry_scenes` + daily unlock + `skip_ad` privilege
- Candidate: `app_only` visibility flag on binding (pending Q1)
- PRD extras (permission matrix, daily album password, credits, review): **deferred unless Q3 requires**

## Mini Linkage Options (pending Q2)

| Option | Flow |
|--------|------|
| A | Scan → mini album page (status quo) + APP separate entry |
| B | Scan → open APP via deep link when app_only |
| C | Mini shows「请用 App 打开」+ download/QR to APP |

## Backend Touchpoints (expected)

- `wechat_album_bindings` — optional `app_only` / target config (migration via inspector+ALTER if needed)
- `mini.py` `list_albums` — filter app_only for mini
- New or extended album images API for APP session
- Reuse `record_mini_scene_scan` / unlocks

## Android Touchpoints (expected)

- New Gallery feature package (list/detail/viewer)
- Auth: reuse existing token/login if any; else subject-based binding
- Config for photo API base URL (BuildConfig / remote config)

## Testing

- Unit: permission matrix (app_only × unlock × scene)
- API: list filters, image list auth
- Manual: scan unlock parity mini↔APP; path map target

## Non-Goals

- Full PRD daily password/credits unless confirmed
- STB admin rewrite
- Changing mini 2.9.40 scene compatibility

## Open Questions

See `requirements.md` Open Questions 1–3.
