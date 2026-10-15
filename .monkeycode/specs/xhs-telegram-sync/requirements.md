# Requirements Document — XHS Telegram 群同步

Feature: xhs-telegram-sync  
Updated: 2026-10-14

## Introduction

Spider_XHS 参考 STB 项目，将内容库中**已云存成功**的图片同步到指定 Telegram 群。支持「内容库手动批量」与「云存成功后自动同步」两种触发。Telegram 参数在独立后台页配置（含同步历史），首次默认预填 STB 现网 Telegram 配置。

## Glossary

- **Telegram 同步**: 将 XHS 图片资产发送到 Telegram 群聊（bot API `sendPhoto`）的过程
- **Telegram 配置**: enabled、botToken、chatId、proxy、timeout、baseApiUrl、fileProxyUrl
- **云存成功资产**: `cloud_marked_at` 非空的图片资产
- **同步历史**: 每次同步批次的汇总与失败明细记录
- **STB 默认配置**: 与 STB 现网一致的 botToken/chatId/proxy/timeout 种子值

## Requirements

### Requirement 1 — 后台 Telegram 配置（独立页）

**User Story:** AS 平台管理员，I want 在独立「Telegram 同步」页修改配置并测试连接，so that 无需改服务器文件即可切换 bot 或群。

#### Acceptance Criteria

1. THE 系统 SHALL 提供 API `GET/PUT /api/settings/telegram` 读取与保存 Telegram 配置。
2. WHEN 管理员提交 botToken、chatId 时，THE 系统 SHALL 持久化配置并使后续同步立即使用新值。
3. IF botToken 为空或 chatId 为空且 enabled=true，THEN THE 系统 SHALL 拒绝保存启用态并返回明确错误。
4. THE 系统 SHALL 支持配置项：enabled、botToken、chatId、proxy、timeout、baseApiUrl、fileProxyUrl。
5. THE 系统 SHALL 提供「测试连接」：调用 `getMe`（及可选 `getChat`），THEN 返回成功或失败原因。
6. THE 前端 SHALL 在侧边栏提供「Telegram 同步」入口，页面包含配置表单与同步历史两块。

### Requirement 2 — 默认使用 STB 现有 Telegram 配置

**User Story:** AS 平台管理员，I want XHS 首次使用时预填 STB 在用的 Telegram 配置，so that 不必手工重复填写。

#### Acceptance Criteria

1. WHEN 数据库中不存在 Telegram 配置行时，THE 系统 SHALL 以 STB 现网种子值初始化（botToken、chatId、proxy、timeout）。
2. WHEN 管理员已在后台修改配置后，THE 系统 SHALL 使用数据库值覆盖种子默认。
3. THE 系统 SHALL 支持环境变量 `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`、`TELEGRAM_PROXY` 覆盖种子默认。

### Requirement 3 — 同步范围：云存成功图片

**User Story:** AS 内容运营者，I want 只把云存成功的图片同步到 Telegram 群，so that 群内链接是可用的云端地址或本地可读文件。

#### Acceptance Criteria

1. WHEN 执行同步时，THE 系统 SHALL 仅处理 `cloud_marked_at` 非空且 `asset_type=image` 的资产。
2. WHEN 资产已有公网可访问 URL 时，THE 系统 SHALL 优先下载该 URL 后作为 photo 发送；IF 下载失败 THEN 降级为 caption 中附 URL 的消息。
3. WHEN 同步按笔记分组时，THE 系统 SHALL 将同一笔记的多张图片连续发送，首条 caption 包含标题与笔记链接。

### Requirement 4 — 手动批量 + 云存成功自动同步

**User Story:** AS 内容运营者，I want 手动选中资产同步，also 云存成功后自动同步，so that 归档无需每次点按钮。

#### Acceptance Criteria

1. WHEN 管理员在 Telegram 同步页点击「同步未同步的云存图片」时，THE 系统 SHALL 扫描未同步的云存图片并入队执行。
2. WHEN 管理员指定 note_ids 或 asset_ids 时，THE 系统 SHALL 仅同步该集合中的云存图片。
3. WHEN 资产云存标记成功（cloud-mark 或 poller 标记）且配置 `auto_sync=true` 时，THE 系统 SHALL 将该资产加入同步队列。
4. IF 配置 `enabled=false` 或 `auto_sync=false`，THEN THE 系统 SHALL 跳过自动同步并仅允许手动。
5. WHILE 同一 asset 已存在成功同步记录时，THE 系统 SHALL 默认跳过，除非请求 `force=true`。

### Requirement 5 — 限流、代理与分批

**User Story:** AS 系统，I want 同步遵守 Telegram 限流并走代理，so that 长任务不被 429 打断。

#### Acceptance Criteria

1. WHEN Telegram 返回 429 时，THE 系统 SHALL 按 `retry_after` 延迟重试，单资产最多 3 次。
2. WHEN proxy 非空时，THE 系统 SHALL 经该 HTTP 代理访问 Telegram API。
3. WHEN 单批资产数量大于 10 时，THE 系统 SHALL 后台分批执行并异步返回任务 id，或同步接口设置合理超时上限。
4. THE 系统 SHALL 对同一 chatId 维持串行发送，避免并发打爆 bot 限流。

### Requirement 6 — 同步历史与状态

**User Story:** AS 内容运营者，I want 查看同步历史与失败原因，so that 可对失败项重试。

#### Acceptance Criteria

1. WHEN 每次同步批次结束时，THE 系统 SHALL 写入历史：总数、成功数、失败数、触发方式、开始/结束时间。
2. WHEN 单资产失败时，THE 系统 SHALL 记录 asset_id、error 摘要。
3. THE 系统 SHALL 提供 API `GET /api/telegram-sync/history` 分页列出批次。
4. THE 系统 SHALL 在同步成功后将资产标记 `telegram_synced_at`。
5. THE 前端 SHALL 在同步历史卡片展示批次列表，并支持对失败批次「重试失败项」。

### Requirement 7 — 配置安全

**User Story:** AS 系统，I want botToken 不泄露，so that 配置安全可控。

#### Acceptance Criteria

1. THE 系统 SHALL 仅允许已登录平台用户访问 Telegram 配置与同步 API。
2. WHEN 返回配置时，THE 系统 SHALL 返回掩码 botToken 与 `has_bot_token`，不返回完整明文。
3. THE 系统 SHALL 使用与模型 Key 同级加密存储 botToken。

## Out of Scope

- Telegram 收消息指令控制
- 多 bot / 多群矩阵
- STB 侧代码改动
