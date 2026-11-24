# Requirements Document

## Introduction

微信公众号草稿生成时：图片取自「草稿生成当天」或「运营选定某天」的入库内容；标题在模板渲染后追加由 AI 根据该日图片总结的 ≤7 字副标题（允许标点，形如「每日精选1127 野外吗？」）；**所有草稿生成路径**文末强制附带携带该日期的小程序码，扫码进入该日内容，渠道码中可辨识日期。

## Glossary

- **业务日**: 草稿绑定的内容日期。定时任务取**执行当日**；手动生成由运营**选定某天**（默认执行当日）。时区 `Asia/Shanghai`，存储 `YYYY-MM-DD`，标题展示 `%m%d`（如 `1127`）。
- **当日图片**: 业务日落在所选日 00:00:00–23:59:59 的图片；STB/图集用 `captured_at`/`created_at`，平台素材用入库日（`Note.created_at` 或资源可解析日期）等于业务日。
- **AI 副标题**: 由项目内已配置模型根据该日入稿图片生成的中文短语，**≤7 个字符，允许中文标点**（如 `野外吗？`）。
- **标题终稿**: `render_title_template` 结果 + 单个半角空格 + AI 副标题；AI 失败时降级为仅模板标题。
- **日期小程序码**: scene 携带「渠道标识 + 日期」的小程序码；所有草稿生成路径（定时、手选笔记、图集自动、批量、同源扩展）在文末强制插入该码。
- **渠道码日期**: 管理端渠道列表中 channel/scene 含日期，可区分 1125 与 1127。

## Requirements

### Requirement 1 内容日期与当日图片

**User Story:** AS 运营人员, I want 草稿图片来自生成当天或我选定某天的入库内容, so that 内容不过期且与标题日期一致。

#### Acceptance Criteria

1. WHEN 触发定时草稿生成，THE SYSTEM SHALL 将业务日设为执行当日。
2. WHEN 手动触发草稿生成，THE SYSTEM SHALL 允许运营选定业务日，缺省为执行当日。
3. WHEN 按业务日抽取图片，THE SYSTEM SHALL 仅纳入该日入库/拍摄的图片。
4. WHEN 该日候选为空，THE SYSTEM SHALL 使本次生成失败并写明「当日无可用图片」，且不创建含其他日期图片的草稿。
5. WHEN 来源为平台素材且无法解析出等于业务日的日期，THE SYSTEM SHALL 将该资源排除出候选。

### Requirement 2 标题 AI 副标题

**User Story:** AS 运营人员, I want 标题末尾自动出现根据该日图片总结的 7 字内副标题（可带标点）, so that 标题体现当日画面主题。

#### Acceptance Criteria

1. WHEN 模板标题渲染完成且该日入稿图片非空，THE SYSTEM SHALL 调用已配置模型生成 ≤7 字符的中文副标题。
2. WHEN 模型输出长度超过 7 个字符，THE SYSTEM SHALL 截断或重写至 ≤7 字符后再入题。
3. WHEN 模型输出包含中文标点（如 `？` `。` `！`），THE SYSTEM SHALL 原样保留（计入长度）。
4. WHEN AI 调用失败或超时，THE SYSTEM SHALL 使用仅模板标题继续生成，并在任务日志记录降级原因。
5. WHEN 终稿超过微信 `MAX_TITLE`（64），THE SYSTEM SHALL 优先保证模板主体并按上限截断。

### Requirement 3 全路径日期小程序码

**User Story:** AS 读者, I want 任意入口生成的草稿所附小程序码都进入该草稿业务日的内容, so that 1125 的码打开 1125、1127 的码打开 1127。

#### Acceptance Criteria

1. WHEN 经任一草稿生成路径创建草稿（定时、from-notes、auto-from-albums、batch-generate、同源扩展），THE SYSTEM SHALL 在文末插入携带业务日的小程序码。
2. WHEN 生成日期码，THE SYSTEM SHALL 使 scene 含渠道标识与业务日，且不同业务日 scene 不同。
3. WHEN 扫码进入小程序，THE SYSTEM SHALL 按 scene 中业务日筛选并展示该日内容。
4. WHEN 管理端展示渠道/草稿码，THE SYSTEM SHALL 呈现可辨识的业务日。
5. WHEN 账号未绑定可用小程序渠道，THE SYSTEM SHALL 记录失败原因并按既有错误策略处理（生成失败或跳过码块的策略在 design 中固定一种并保持全路径一致）。

### Requirement 4 可观测

**User Story:** AS 运营人员, I want 任务日志可见业务日、候选数与副标题结果, so that 便于排查。

#### Acceptance Criteria

1. WHEN 一次草稿生成结束，THE SYSTEM SHALL 记录业务日、候选数、入稿数、AI 副标题或降级原因、小程序码 scene/page。
2. WHEN 副标题降级或当日无图失败，THE SYSTEM SHALL 仍写入对应任务日志。
