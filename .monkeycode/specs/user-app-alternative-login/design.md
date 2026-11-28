# Design Document

Feature: user-app-alternative-login  
Updated: 2026-11-28  
Status: **Confirmed — A+B 小程序码；Q2=A；Q3=C；公众号 6 位直配自动登录**

## 1. 目标与范围

在用户端 APP 增加 **小程序码** 与 **公众号回复验证码** 两种登录，与既有 QQ+密码并列。服务端签发与 `/app/login` 相同的 gallery JWT；不改管理端登录；不改相册图片/解锁主路径。

## 2. 现状锚点

| 层 | 现状 |
|----|------|
| APP 登录 UI | `LoginScreen.kt` 仅 QQ+密码；`GalleryViewModel.login` → `ApiClient.login` |
| 用户端 API | `app_router.py` `POST /app/login`、`/app/refresh`、`gallery_session`、`_token_response` |
| 小程序身份 | `mini_router POST /login` code2session → `WechatMiniUser`；unionid 账号对齐 |
| 小程序码 | `mini_qr.brand_code(scene, page)` `getwxacodeunlimit` |
| 公众号 6 位码 | `album_links` code_hash/code_prev/verify_code；**绑定相册 link**，非登录 |
| Token | access 15min + refresh；`kind=gallery` |

## 3. 总体方案

新增独立 **App Login Challenge**（建议表 `wechat_app_login_challenges`，与相册 `WechatAlbumLink` 分离，避免登录码污染相册码计数）。

```
[APP LoginScreen]
  |-- QQ+密码 --> POST /app/login          (不变)
  |-- 小程序码 --> POST /app/login/qrcode/start --> 展示码图
  |                 轮询 GET /app/login/qrcode/status
  |                    ^ 小程序 scene 确认 POST /wechat/mini/login-qrcode/confirm
  |-- 公众号 --> POST /app/login/oa/start --> 展示 6 位码
  |                 公众号回同 6 位 → confirmed
  |                 轮询 GET /app/login/oa/status → POST /app/login/oa/complete
  v
_token_response(user) 与现网一致
```

### 3.1 Challenge 模型（建议）

| 字段 | 说明 |
|------|------|
| `id` / `token_hash` | 挑战标识；对外仅暴露随机 token |
| `method` | `qrcode` \| `oa_code` |
| `status` | `pending` \| `confirmed` \| `consumed` \| `expired` \| `failed` |
| `code_hash` / `code_expires_at` / `code_attempts` | 仅 oa_code；TTL 默认 300–600s，错次锁定对齐相册 |
| `bound_uid` | confirmed 后写入的 `WechatMiniUser.id` |
| `created_ip` / `ua_hash` / `expires_at` | 风控与超时 |
| `subject_hash` | 确认时的小程序/公众号 subject，便于审计 |

### 3.2 小程序码流程（方向 A+B）

**方向 A：App 出码 → 微信扫进小程序确认**

1. **APP** `POST /app/login/qrcode/start`  
   - 生成 `challenge_token`（高熵）  
   - `scene = f"alogin:{public_id}"`（public_id 短码 ≤32 总长）  
   - `mini_qr.brand_code(scene=...)`  
   - 返回 `{ challenge, public_id, qr_png_base64, expires_in }`
2. **APP** 每 2s `GET /app/login/qrcode/status?challenge=...`  
   - `pending` → 继续  
   - `confirmed` → `POST /app/login/qrcode/complete` → `_token_response`
3. **小程序** 读 scene `alogin:*`，调用 `POST /wechat/mini/login-qrcode/confirm`（需小程序登录 token）  
   - 校验 challenge pending 未过期  
   - 用当前 `WechatMiniUser`（须有 `unionid_hash`，否则返回引导文案）写 `bound_uid`、status=confirmed

**方向 B：小程序出码 → App 扫码**

1. **小程序**（已登录）`POST /wechat/mini/login-qrcode/create`  
   - 创建 **已 confirmed** 的 challenge（bound_uid=当前用户，须有 unionid）  
   - 返回二维码图（内容为 `alogin:{public_id}` 或完整 challenge 短码）
2. **APP** 相机扫码解析 → `POST /app/login/qrcode/complete { challenge|public_id }`  
   - 消费 confirmed → gallery token（与 A 的 complete 同一接口）

**安全**  
- token/public_id 只存 hash 或单独列；complete 原子 UPDATE pending/confirmed→consumed  
- challenge 过期 5 分钟；二次消费失败  
- 无 unionid 的小程序身份：confirm/create 返回「请先在小程序完善登录」类文案（Q3=C）

### 3.3 公众号 6 位码流程（2026-11-28 简化，替换长关键词）

1. **APP** `POST /app/login/oa/start`  
   - 创建 challenge，status=pending，method=oa_code  
   - 生成 6 位码，仅存 `code_hash`，响应一次性返回明文 `code`  
   - 返回 `{ challenge, code, hint: "请在公众号回复：{code}", expires_in, poll_seconds }`
2. **公众号** 收到纯 6 位文本（`handle_inbound` 在相册关键词**之前**分支）  
   - 在 pending `oa_code` challenge 中按 `code_hash` 匹配（无匹配 → 返回 None，不抢相册 6 位码）  
   - **Q2=A+Q3=C**：有 unionid 则匹配/创建用户并 `bound_uid` + status=confirmed；无 unionid 回复引导文案、不确认  
   - 回复「登录已确认，请回到 App」类文案
3. **APP** 每 2s `GET /app/login/oa/status?challenge=...`  
   - `confirmed` → `POST /app/login/oa/complete { challenge }` → `_token_response`（自动登录，无需再输码）  
   - `expired`/`consumed`/`failed` → 提示重新获取
4. **废弃**：`APP登录{public_id}` 关键词与 `POST /app/login/oa/verify` 二次输码路径（可保留 verify 兼容一版，App 不再调用）

### 3.4 身份对齐（已确认 Q2=A / Q3=C）

| 情况 | 行为 |
|------|------|
| unionid 已有 `WechatMiniUser` | **直接复用该行**，签发 token |
| unionid 无行（首次，可无 QQ） | **创建** `WechatMiniUser` + unionid_hash（及可用 openid） |
| **无 unionid** | **拒绝码登录**，提示先在小程序登录/完善身份（不建 openid 裂号、不强制绑 QQ） |
| 小程序码 A/B | 必须小程序已登录且有 unionid 才 confirm/create 成功 |
| QQ 密码账号 | 并存；本能力不改写 password_hash |

### 3.5 API 一览（用户端）

| Method | Path | 说明 |
|--------|------|------|
| POST | `/app/login/qrcode/start` | 方向 A：创建 pending + 小程序码 |
| GET | `/app/login/qrcode/status` | pending/confirmed/expired |
| POST | `/app/login/qrcode/complete` | 消费 confirmed（A 轮询后 / B 扫码后）→ token |
| POST | `/app/login/oa/start` | 创建 oa challenge + 关键词 `APP登录{public_id}` |
| POST | `/app/login/oa/verify` | 验证码 → token |

小程序侧：

| Method | Path | 说明 |
|--------|------|------|
| POST | `/wechat/mini/login-qrcode/confirm` | 方向 A：scene 确认（须 unionid） |
| POST | `/wechat/mini/login-qrcode/create` | 方向 B：已登录创建 confirmed 码给 App 扫 |

### 3.6 Android UI

- `LoginScreen`：Tab 或分段「密码 | 小程序码 | 公众号」
- 小程序码：展示 `qr` 图 + 倒计时 + 刷新；轮询在 ViewModel coroutine，离开页面取消
- 公众号：步骤条「打开公众号 → 回复关键词 → 输入验证码」；验证码 6 格或单框
- 成功路径统一 `session.save` + `loadAlbums` + 埋点 `login_method`
- `versionCode`：本次改码发 **1.0.4 / code=4**

### 3.7 安全与合规

- challenge/code 全哈希存储；一次性消费
- 日志禁止明文 code/token
- 小程序 confirm 必须校验 `kind` 小程序登录，不可匿名
- 不改 scene 相册兼容策略；新 scene 前缀 `alogin:` 与 `pm*`/日期码区分
- 公众号登录关键词与相册关键词隔离

### 3.8 测试

| 层 | 要点 |
|----|------|
| 后端单测 | start/status/complete；confirm 绑定；过期；二次消费 401；oa code TTL/错次/prev；与 QQ login 并存 |
| 桩 | `mini_qr.brand_code`、code2session、公众号 webhook |
| Android | 登录页切换、轮询取消、成功写 SessionStore；无真机不阻塞单测/编译 |
| 回归 | 原 QQ 密码 401 文案；`test_app_login_alias` 仍过 |

## 4. 里程碑（确认后）

1. **M1** 挑战表 + qrcode start/status/complete + 小程序 confirm + 后端测试  
2. **M2** oa start/verify + 公众号关键词分支 + 测试  
3. **M3** `LoginScreen` 三方式 + GalleryViewModel + 1.0.4 编译发布  
4. **M4** 部署后端、上传 1.0.4、灰度验证三种登录

## 5. 风险

- 小程序需发版支持 `alogin:` scene 确认页（若无新页面则首页读 scene）
- 公众号关键词与相册运营关键词抢词
- 公众号无 unionid 时跨端账号分裂（依赖 OQ3）
- 轮询与微信确认时延；需明确超时文案

## 6. 决议记录（2026-11-28）

1. 小程序码：**A+B 都支持**  
2. 公众号身份：**A**（unionid/openid 解析，首次可无 QQ；码绑 challenge）  
3. 账号关系：**C**（unionid 用户直接复用；无 unionid 引导先小程序登录）
