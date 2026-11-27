# 扫码即绑小程序用户

Feature Name: mini-scan-user-bind
Updated: 2026-11-27

## Description

渠道小程序码扫码当前匿名计数。本设计在 `/scene-scan` 上附带可选登录态，把身份写入扫码事件；当 scene 解析出相册绑定时，同步落 `wechat_mini_unlocks`（方案 3：事件 + 解锁档案）。

## Architecture

```mermaid
sequenceDiagram
  participant MP as Mini Program
  participant API as mini_router
  participant QR as qrcodes.record_mini_scene_scan
  participant DB as MySQL

  MP->>MP: onLaunch scene + ensureAuthLogin
  MP->>API: POST /scene-scan {scene} + X-Mini-Token(optional)
  API->>API: resolve session uid/sh if token valid
  API->>QR: record_mini_scene_scan(db, scene, uid, subject_hash)
  QR->>DB: scan_count++ , insert wechat_qrcode_events(uid, subject_hash)
  alt binding_id > 0 and uid present
    QR->>DB: upsert wechat_mini_unlocks(subject, binding_id, qrcode_id)
  end
  API-->>MP: {ok, matched}
```

## Components and Interfaces

### 1. 小程序端 `app.js`

- `reportEntryScene()`：`request('/scene-scan', { auth: true })`（已有登录时自动带 `X-Mini-Token`；未登录仍可发，后端按无效 token 处理）
- 保持 path-map 分流在 scene-scan 之后/失败后仍执行

### 2. API `POST /api/wechat/mini/scene-scan`

- Payload 增加可选字段无强制；身份来自 Header `X-Mini-Token`
- 使用**可选** token 解析：有效则取 `uid`（session.uid）与 `subject_hash`（session.sh）；无效/缺失则空
- 响应保持 `{ok, matched}`

### 3. Service `record_mini_scene_scan(db, scene, *, uid="", subject_hash="")`

- 匹配逻辑不变：`scene_str` → 回落 `channel`，`qrscene_` 前缀剥离
- `_record_event` 增加写入 `uid`、`subject_hash`
- 匹配成功且 `uid` 与 `binding` 可解析时：调用解锁档案 upsert

### 4. 解锁档案 upsert

- 查 `WechatMiniUnlock`：`subject_hash` + `binding_id`
- 存在：更新 `qrcode_id`、`updated_at`（及既有 source 字段若适用）
- 不存在：插入，字段对齐 `mini.py` unlock 写入路径（`subject_hash`、`unionid_hash`/`mini_openid_hash` 若会话可得、`binding_id`、`qrcode_id`）

## Data Models

### `wechat_qrcode_events` 增列

| 列 | 类型 | 说明 |
|---|---|---|
| `uid` | VARCHAR(64) default '' index | 小程序 uid 字符串，如 GZ40285 |
| `subject_hash` | VARCHAR(64) default '' | session.sh |

MySQL：TEXT/BLOB/JSON 不可 DEFAULT；本表用 VARCHAR 可 DEFAULT ''。  
生产 DDL + `alembic_version` 或依赖 `_ensure_*` create_all 不会自动加列 → **必须手工 ALTER**。

### `wechat_mini_unlocks`

复用现有表，无新列；`qrcode_id` 已存在。

## Correctness Properties

1. 无 token 扫码：计数与事件成功，身份空，不写 unlocks  
2. 有 token 扫码无绑定：事件带 uid，不写 unlocks  
3. 有 token + dated/channel binding：事件带 uid，unlocks 幂等 upsert  
4. 公众号扫码路径不经过本接口，行为不变  
5. 同一 scene 重复上报：`scan_count` 递增；事件每次新增（现状）；unlocks 不重复插行

## Error Handling

| 场景 | 处理 |
|---|---|
| token 无效 | 匿名计数，不 500 |
| scene 过长/空 | `{ok:false, matched:false}` |
| 匹配不到码 | `{ok:true, matched:false}`，不写事件 |
| unlocks 写入失败 | 回滚该步，扫码计数与事件仍提交（或整体 try/except 降级，保证扫码主路径） |

推荐：先 commit 扫码事件；unlocks 失败仅记日志，避免主路径失败。

## Test Strategy

- `tests/backend/test_wechat_qrcodes.py` 或新增 `test_mini_scene_scan_bind.py`：
  1. 匿名 scan → 事件 uid=""，scan_count+1
  2. 带身份 scan → 事件 uid/subject_hash
  3. 带身份 + dated binding scene → unlocks 存在且 qrcode_id 正确
  4. 重复 scan 同 binding → unlocks 仅一行
  5. 无匹配 scene → matched=false
- 前端：`auth:true` 时未登录不抛错（api.js 现有行为）

## Implementation Plan (after confirm)

1. Model + 生产 `ALTER TABLE wechat_qrcode_events ADD uid/subject_hash`
2. `_record_event` / `record_mini_scene_scan` 扩展
3. `mini_router` 可选 token 解析
4. `app.js` scene-scan 改为带登录
5. 统计明细展示 uid（已有 openid 路径旁路）
6. 测试 + 部署后端 + 小程序发包（2.9.40）

## References

- `xhs/backend/app/api/wechat/mini_router.py` L726 scene-scan
- `xhs/backend/app/services/wechat/qrcodes.py` L414 `_record_event`, L445 `record_mini_scene_scan`
- `xhs/backend/app/models/wechat.py` L205 `WechatQrcodeEvent`
- `xhs/miniprogram/app.js` L50 `reportEntryScene`
- `xhs/backend/app/services/wechat/mini.py` unlock 写入路径
