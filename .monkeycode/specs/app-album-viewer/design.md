# Design Document

Feature: app-album-viewer  
Updated: 2026-11-27  
Status: **已确认三问，进入实现拆分**

## Confirmed Decisions

1. **仅 APP 与解锁**：由后台管理配置定义（`app_only` 可见性 + 可配置解锁方式，优先复用 `wechat_mini_unlocks` 同 subject）
2. **联动**：小程序为主 + APP 入口；扫码进小程序；仅 APP 相册在小程序提示「请用 App 打开」
3. **范围**：完整 PRD 运营模型（权限点、等级、每日图集密码、下载积分、审核态）+ 媒体层直连/代理/配置化 API

## Overview

分层实现：**L1 数据与后台配置 → L2 服务端权限/相册 API → L3 小程序引导 → L4 APP 浏览端 → L5 PRD 运营能力与媒体代理**。

## Data Model（预期）

| 对象 | 变更 |
|------|------|
| `wechat_album_bindings` | 可选 `app_only` bool；可选 `photo_api_base` / `photo_api_mode`；权限/积分/审核相关列按 PRD 最小集 |
| 解锁 | 优先复用 `wechat_mini_unlocks`（subject + day_key） |
| 每日密码 | 相册绑定级配置 + 当日校验表或 meta |
| 积分 | 用户积分账户 + 下载流水（最小表） |
| 审核态 | 绑定/相册 `review_status`（pending/approved/rejected） |
| path-map / qrcode | 不改 scene 兼容；目标仍小程序 page |

## API（预期）

### 服务端

- `GET /api/albums`（APP session）— 含 `app_only`；小程序 `list_albums` 过滤 `app_only`
- `GET /api/albums/{id}/images` — 权限矩阵 + 可配置 photo API
- `POST /api/albums/{id}/unlock` — 广告/扫码/特权（复用）
- `POST /api/albums/{id}/daily-password` — 每日密码
- `POST /api/downloads/{asset}` — 积分校验/扣减
- 管理端 binding 配置 CRUD 扩展 `app_only` / photo API / PRD 字段

### 小程序

- 仅 APP 相册：列表隐藏或显示「请用 App 打开」
- 扫码 scene 流程不变

### Android

- Gallery：相册列表 → 详情 → 查看器
- 解锁引导：扫码进小程序 / 广告 / 密码 / 积分
- 图片源：直连 base+albumId，失败代理

## Media Loading (ZONERAMA)

1. Primary direct CDN / configured base + albumId
2. Fallback server proxy
3. Optional status probe
4. Batch list/pagination when API supports

## Permission Matrix (PRD aligned)

- 权限点 × 图集等级 × 审核态 × 是否 `app_only` × 解锁态（当日 unlock / password / credit）
- 管理员豁免审核过滤（与既有 review_version 思路一致）

## Implementation Phases

1. **P1 绑定配置与过滤**：`app_only` 列 + admin UI + `list_albums` 过滤 + 小程序「请用 App 打开」
2. **P2 APP 骨架**：登录态、相册列表/详情、复用 unlock API
3. **P3 图片源**：photo_api 配置、直连/代理、查看器
4. **P4 PRD 运营**：权限点/等级、每日密码、下载积分、审核态
5. **P5 联调**：扫码归因、path-map、真机

## Testing

- Unit：权限矩阵、app_only 过滤、password/credit、review
- API：list filter、images auth、unlock parity
- Manual：扫码仍进小程序；仅 APP 提示；APP 浏览与解锁

## Non-Goals

- 不改 2.9.40 scene 兼容语义
- 不重写 STB 相册管理主流程（只扩展配置）
- 不在本设计强制 APP 独立解锁表（默认复用 unlocks，管理员可配）

## Open Questions

无（三问已确认）。实现顺序按 P1→P5，若工期紧可先交付 P1–P3 再迭代 P4。

