# Requirements Document

## Introduction

小程序渠道码扫码目前只做匿名计数：`POST /scene-scan` 免登录，`wechat_qrcode_events.openid_hash` 恒为空，扫码明细无法挂到小程序用户档案。本需求在扫码上报时附带登录态，把 `uid`/`subject_hash` 写入扫码事件；当 scene 能解析出相册绑定时，同步写入 `wechat_mini_unlocks`，形成「谁扫了哪个渠道码 / 进了哪个相册」的档案关联。

## Glossary

- **System**: XHS 微信后端与小程序端
- **Mini User**: 已登录的小程序用户（`wechat_mini_users`，含 `uid`）
- **Subject Hash**: 会话中的身份哈希 `unionid_hash or mini_openid_hash`（`session.sh`）
- **Channel Scene**: 渠道码 `scene_str` 或 `channel`（含路径码 `pm*` 落成的渠道码）
- **Album Binding**: `wechat_album_bindings` 中的相册绑定配置（`binding_id`）
- **Scan Event**: `wechat_qrcode_events` 中 `event_type=scan` 的记录
- **Unlock Record**: `wechat_mini_unlocks` 解锁档案行

## Requirements

### Requirement 1: 扫码上报携带登录态

**User Story:** AS 小程序用户, I want 扫码进入小程序时系统记录我的身份, so that 渠道码扫码明细能关联我的档案。

#### Acceptance Criteria

1. WHEN 小程序启动且已存在 `X-Mini-Token`，THE system SHALL 在调用 `POST /wechat/mini/scene-scan` 时附带该 token
2. WHEN token 有效，THE system SHALL 从会话解析 `uid` 与 `subject_hash`
3. WHEN token 缺失或无效，THE system SHALL 仍完成 scene 计数与事件写入，并保持身份字段为空
4. WHEN 登录发生在扫码上报之后，THE system SHALL 允许后续业务动作（解锁等）继续写入身份，扫码事件保持当时快照

### Requirement 2: 扫码事件写入用户身份

**User Story:** AS 后台运营, I want 扫码事件带 uid/subject, so that 渠道码扫码明细可展示并跳转观众档案。

#### Acceptance Criteria

1. WHEN `record_mini_scene_scan` 匹配到渠道码且请求携带有效身份，THE system SHALL 在 `wechat_qrcode_events` 写入 `uid` 与 `subject_hash`
2. WHEN 请求无有效身份，THE system SHALL 写入空 `uid` 与空 `subject_hash`
3. WHEN 渠道码统计返回扫码明细，THE system SHALL 优先使用事件行上的 `uid` 展示档案标识
4. WHEN 事件行 `uid` 为空且 `openid_hash` 非空，THE system SHALL 维持既有 openid→档案 反查逻辑

### Requirement 3: 可解析相册绑定时写入解锁档案

**User Story:** AS 后台运营, I want 扫码进入相册时在解锁档案留下来源, so that 可统计渠道码带来的相册进入。

#### Acceptance Criteria

1. WHEN scene 能解析出 `binding_id > 0` 且请求携带有效身份，THE system SHALL 在 `wechat_mini_unlocks` 写入或更新该用户与该绑定的记录，并写入 `qrcode_id`
2. WHEN 同一用户对同一 `binding_id` 在同一业务日已存在解锁记录，THE system SHALL 更新来源字段为本次 `qrcode_id`，并保持幂等
3. WHEN scene 无法解析出绑定（如纯 page/路径跳转），THE system SHALL 跳过解锁档案写入
4. WHEN 身份缺失，THE system SHALL 跳过解锁档案写入

### Requirement 4: 兼容既有匿名与公众号扫码

**User Story:** AS 系统, I want 旧包与公众号扫码行为保持稳定, so that 存量统计与归因不受影响。

#### Acceptance Criteria

1. WHEN 小程序未登录或旧包未带 token，THE system SHALL 保持 `scan_count` 递增与匿名事件写入
2. WHEN 公众号带参码回调写入事件，THE system SHALL 继续使用 openid_hash 路径，行为不变
3. WHEN path-map resolve 被调用，THE system SHALL 保持免登录，不强制登录

### Requirement 5: 后台可见扫码档案

**User Story:** AS 后台运营, I want 渠道码统计能看到扫码用户档案, so that 可跟进转化。

#### Acceptance Criteria

1. WHEN 渠道码详情/统计接口返回扫码事件列表，THE system SHALL 包含 `uid` 字段
2. WHEN `uid` 非空，THE system SHALL 允许前端跳转对应观众档案页
