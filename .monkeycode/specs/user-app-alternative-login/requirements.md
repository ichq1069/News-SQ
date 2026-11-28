# Requirements Document

Feature: user-app-alternative-login  
Updated: 2026-11-28  
Status: **Confirmed — A+B 小程序码；Q2=A；Q3=C；公众号改为 6 位直配自动登录**

## Introduction

用户端 APP（`com.shequn.gallery`）目前仅支持 QQ 号+密码登录。用户需要增加两种登录方式：**小程序码登录**、**微信公众号回复验证码登录**。两种方式均以既有 `WechatMiniUser` 身份为中心，与小程序侧登录态、解锁记录互通；登录成功后签发与现有 `/app/login` 相同的 `kind=gallery` access/refresh token。

## Glossary

- **用户端 APP**: Android `:user`，包名 `com.shequn.gallery`，社群相册客户端。
- **小程序码登录**: APP 展示服务端生成的小程序码，用户微信扫码进入小程序确认后，APP 轮询换取 gallery token。
- **公众号验证码登录**: 用户在公众号回复指定关键词/指令获得一次性验证码，在 APP 输入验证码后换取 gallery token。
- **WechatMiniUser**: 小程序用户主表；QQ 密码登录、小程序 code2session、本新能力均落到同一用户行。
- **gallery token**: `create_access_token(uid, {kind: "gallery"})` + refresh；subject 仍为 `unionid_hash || mini_openid_hash`，与小程序解锁互通。

## Reference Borrowings

| 来源 | 可借鉴 |
|------|--------|
| `mini_qr.brand_code` | `getwxacodeunlimit` 生成小程序码；scene≤32；指定 page 失败回退默认页 |
| `mini_service.login` / code2session | 小程序身份建立/合并 `WechatMiniUser`；unionid_hash 账号对齐 |
| `album_links.verify_code` + 公众号关键词回复 | 6 位一次性码、TTL、错次锁定、prev_hash 重发语义 |
| `app_router.gallery_session` / `_token_response` | 登录成功返回结构与 subject 口径 |
| `AppUpdater` / `SessionStore` / `LoginScreen` | 既有 token 落盘与登录 UI 扩展点 |

## Confirmed Decisions

| 议题 | 结论 |
|------|------|
| 用户新点名能力 | **小程序码 + 微信公众号回复验证码等**（用户 2026-11-28 明确） |
| 与 QQ 密码关系 | **并列可选**；`LoginScreen` 增加入口，不移除 QQ+密码 |
| 身份落点 | 登录成功一律签发 **gallery JWT**，用户行为绑定同一 `WechatMiniUser` |
| 解锁互通 | subject 仍用 `unionid_hash || mini_openid_hash`，与小程序一致 |
| 管理端 | 仍仅管理端 `/api/auth/login`；本能力只服务用户端 APP |
| **小程序码方向（2026-11-28）** | **A+B 都支持**：A=App 出码→微信扫进小程序确认；B=小程序出码→App 扫码换 token |
| **公众号验证码身份（Q2=A）** | 按 **unionid/openid** 匹配或创建 `WechatMiniUser`；**首次可无 QQ**；码写在 login challenge 上 |
| **与 QQ/已有用户（Q3=C）** | **已有 unionid 用户直接复用**；**无 unionid 时引导先小程序登录**（不强制绑 QQ、不静默 openid 裂号） |
| **公众号简化（2026-11-28）** | **App 出 6 位码，公众号回同 6 位即匹配确认；App 轮询自动登录，不再二次输码；废弃 `APP登录{public_id}` 长关键词，直接替换** |

## Open Questions

全部关闭。

## Requirements

### Requirement 1: 登录页提供多方式入口

**User Story:** AS 普通用户, I want 在用户端 APP 用小程序码或公众号验证码登录, so that 不记得 QQ 密码也能进入。

#### Acceptance Criteria

1. WHEN 用户打开登录页，THE system SHALL 展示「QQ 号+密码」「小程序码」「公众号验证码」三种方式（默认可仍是密码表单）
2. WHEN 用户切换方式，THE system SHALL 保留可编辑的表单状态与错误展示
3. WHEN 某方式后端未配置或生成失败，THE system SHALL 显示可读错误并允许回退密码登录
4. WHEN 登录成功，THE system SHALL 与现网一致写入 `SessionStore` access/refresh/username 并进入相册列表

### Requirement 2: 小程序码登录

**User Story:** AS 普通用户, I want 扫小程序码在微信里确认后自动登录 APP, so that 免记密码。

#### Acceptance Criteria

1. WHEN 用户选择小程序码登录，THE system SHALL 调用后端创建一次性 login challenge 并获取小程序码图（base64 或 URL）
2. WHEN challenge 创建成功，THE system SHALL 轮询状态；超时（建议 3–5 分钟）提示重新获取
3. WHEN 用户微信扫码并在小程序完成确认（携带 challenge scene/token，且小程序侧已有登录态），THE system SHALL 将 challenge 标记为 confirmed 并绑定对应 `WechatMiniUser` 身份
4. WHEN APP 轮询到 confirmed，THE system SHALL 立即换取 gallery access/refresh 并结束轮询
5. WHEN challenge 被消费、过期或小程序未登录就确认，THE system SHALL 拒绝并返回明确文案
6. WHEN 同一 challenge 被二次消费，THE system SHALL 仅允许第一次成功

### Requirement 3: 公众号 6 位码匹配登录

**User Story:** AS 普通用户, I want 在 App 看到 6 位码后到公众号原样回复即可自动登录, so that 操作步骤最少。

#### Acceptance Criteria

1. WHEN 用户选择公众号登录，THE system SHALL 创建 login challenge 并直接返回一次性 6 位数字码与提示文案
2. WHEN 公众号收到与待确认 challenge 匹配的 6 位文本，THE system SHALL 用该微信 unionid 定位或创建 `WechatMiniUser` 并将 challenge 标记为 confirmed
3. WHEN 公众号收到无法匹配任何 pending challenge 的 6 位文本，THE system SHALL 不拦截，交由既有相册关键词/码流程处理
4. WHEN 公众号匹配成功但身份无 unionid，THE system SHALL 返回引导先小程序登录的文案且 challenge 保持未确认
5. WHEN App 轮询到 confirmed，THE system SHALL 自动调用 complete 换取 gallery token，THE system SHALL 不要求用户再在 App 输入验证码
6. WHEN challenge 过期或已被消费，THE system SHALL 拒绝并返回明确文案
7. WHEN 旧式 `APP登录{public_id}` 关键词被回复，THE system SHALL 按非登录文本处理（长关键词已废弃）

### Requirement 4: 身份对齐与账号安全

**User Story:** AS 系统, I want 多登录方式落到同一用户与同一解锁 subject, so that 相册权益跨端一致。

#### Acceptance Criteria

1. WHEN 任一方式登录成功，THE system SHALL 复用 `gallery_session` subject 规则（unionid 优先）
2. WHEN 同一 unionid 已存在用户，THE system SHALL 合并/复用该行，禁止重复主号
3. WHEN 新用户有 unionid 且库中无行，THE system SHALL 创建 `WechatMiniUser`（可无 QQ）；THE system SHALL 在无 unionid 时拒绝码登录并引导先小程序登录
4. WHEN 登录方式变化，THE system SHALL 不改写已有 QQ 密码；资料页仍可设置/修改密码
5. WHEN challenge/验证码落库，THE system SHALL 存哈希、一次性消费，避免明文长期保存

### Requirement 5: 可观测与降级

**User Story:** AS 运营, I want 知道新登录是否可用, so that 出问题能定位。

#### Acceptance Criteria

1. WHEN challenge 创建/确认/消费失败，THE system SHALL 记录结构化日志（type、结果、原因码，不含明文码）
2. WHEN 小程序码生成 API 失败，THE system SHALL 返回 4xx/5xx 且 APP 可重试
3. WHEN 埋点需要，THE system SHALL 可上报 `login_method`（password|qrcode|oa_code）便于统计
