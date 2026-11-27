# Path Generator Mini QR + Channel Save

Feature Name: path-generator-mini-qr-channel
Updated: 2026-11-27

## Description

路径生成器在输出 path 字符串之外，支持：

1. 后端 **path↔scene 映射库**，用短 `scene_key` 生成微信小程序码（绕过 scene≤32 无法塞完整 query 的限制）。
2. 一键将该码 **新建/更新为渠道二维码**，接入既有 `scene-scan` 扫码统计。
3. `album`/`unlock` 写入 `binding_id`；其它类型 binding 为空。

已确认决策：

- scene 方案：**后端生成映射库**（非把完整 query 压进 scene）。
- 保存方式：**一键新建渠道码**（同 `scene_key` 幂等更新）。
- binding：**相册/解锁写入 binding**，其它不写。

## Architecture

```mermaid
flowchart LR
  subgraph Admin SQ Frontend
    PG[PathGeneratorPage]
    PG -->|finalPath| API1[POST /wechat/path-maps]
    API1 -->|scene_key + qr image| PG
    PG -->|save| API2[POST /wechat/path-maps/{id}/save-qrcode]
  end

  subgraph Backend
    PM[wechat_path_maps]
    QR[wechat_qrcodes]
    WX[getwxacodeunlimit]
    API1 --> PM
    API1 --> WX
    API2 --> QR
    API2 -. scene_str=scene_key .-> QR
  end

  subgraph MiniProgram
    SC[扫码入口页]
    SC -->|scene=scene_key| RES[GET path-map resolve]
    RES -->|path| NAV[redirectTo path]
    SC --> SS[POST scene-scan]
  end

  SS --> QR
```

## Components and Interfaces

### 后端

| 组件 | 职责 |
|------|------|
| `wechat_path_maps` 表 | 存 `scene_key`、`path`、`account_id`、`user_id`、`qrcode_id`、时间戳 |
| `POST /api/wechat/path-maps` | 按 path upsert 映射；调 `brand_code`/`_request_code` 返回图片 |
| `GET /api/wechat/path-maps/resolve?scene=` | 小程序解析 scene → path |
| `POST /api/wechat/path-maps/{id}/save-qrcode` | 一键写入/更新 `wechat_qrcodes` |
| 复用 `qrcode_service.create_qrcode` / update | 保证渠道码字段与统计一致 |

### 前端

| 组件 | 职责 |
|------|------|
| `path-generator-page.tsx` | 增加「生成小程序码」「保存到渠道二维码」；展示码图与保存结果 |

### 小程序

| 组件 | 职责 |
|------|------|
| 入口跳转（首页 onLoad 或 app 分流） | `scene` 命中映射 → resolve → `redirectTo`；同时 `scene-scan` |

### 微信码参数约定

- `page`：入口页，建议 `pages/index/index`（或已发布的固定页；未发布页微信会拒，需回退空 page 策略与 `mini_qr.brand_code` 一致）。
- `scene`：`scene_key`，≤32。
- 与 dated 码 `{bindingId}.{yyyymmdd}` 区分：映射 `scene_key` 使用可识别前缀（如 `pm` + 随机），避免与 dated/渠道旧 scene 冲突。

## Data Models

```text
wechat_path_maps
  id            PK
  scene_key     UNIQUE  varchar(32)
  path          varchar(512)   -- 完整 path 含 query
  account_id    int
  user_id       int
  qrcode_id     nullable int   -- 关联渠道码
  created_at / updated_at

wechat_qrcodes (既有)
  scene_str     = scene_key
  channel       唯一渠道号
  binding_id    album/unlock 时写入
  action_config.code_type = miniprogram
  action_config.page / path_map_id 等
  scan_count    由 scene-scan 递增
```

## Correctness Properties

1. 同一 `path` → 稳定复用同一 `scene_key`。
2. 不同 `path` → 不同 `scene_key`。
3. 保存渠道码后 `qrcodes.scene_str == path_maps.scene_key`。
4. `album`/`unlock` 保存时 `binding_id` 非空；其它类型为空。
5. 仅复制路径不产生映射与渠道码。
6. 映射解析不依赖渠道码是否存在（渠道删除后已投码仍可跳，见 R5 策略）。

## Error Handling

| 场景 | 处理 |
|------|------|
| path 非法/缺参 | 前端禁用生成与保存 |
| 微信码生成失败 | 返回错误，不落半截渠道码 |
| 保存无账号权限 | 403/业务错误提示 |
| resolve 未命中 | 小程序回首页 |
| scene 冲突 | `scene_key` UNIQUE + 重试生成 |

**渠道删除策略（选定）**：删除渠道码时 **保留** `wechat_path_maps`，已投放码继续可跳；渠道列表不再显示该码统计。若后续要“删渠道即失效”，另开需求改删除钩子。

## Test Strategy

- 后端单测：upsert 幂等、scene 长度与前缀、save-qrcode 对 album/unlock/其它的 binding 写入、scene_str 对齐、无权限拒绝。
- 接口测：resolve 命中/未命中；scene-scan 仍递增。
- 前端：tsc + build；按钮禁用态与结果区展示。
- 小程序：真机扫样码跳转正确 path；未命中 scene 回首页。
- 回归：dated 码、草稿文末 auto/manual 不受影响。

## Implementation Sketch

1. 迁移建表 `wechat_path_maps`（生产 MySQL DDL + alembic stamp 按仓库惯例）。
2. `path_map` service + 3 个 API。
3. 前端生成/保存 UI + `lib/api.ts`。
4. 小程序入口 scene 分流 + resolve。
5. 测试通过后 scp/前端 build/restart；小程序 upload。

## References

- 路径生成器既有 spec：`.monkeycode/specs/wechat-path-generator-schedule-qr-mode/`
- 微信码：`xhs/backend/app/services/wechat/mini_qr.py`（scene≤32）
- 渠道统计：`qrcodes.record_mini_scene_scan` / `mini_router` `POST /scene-scan`
- 前端页：`xhs/frontend/src/pages/wechat/path-generator-page.tsx`
