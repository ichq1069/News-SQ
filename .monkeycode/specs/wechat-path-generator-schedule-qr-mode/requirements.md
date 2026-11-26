# Requirements Document

## Introduction

在 SQ 微信模块中提供两项能力：

1. **小程序路径生成器**：管理员按页面与参数选择，自动生成可用于跳转/分享/二维码的小程序路径字符串。
2. **草稿定时任务的文末小程序码来源可配置**：定时生成草稿时，文末小程序码可选「系统按业务日自动生成」或「管理员上传的固定图替换」。

## Glossary

- **路径生成器**: SQ 管理端工具，根据所选页面类型与参数拼出完整小程序 path（可含 query）。
- **目标页面**: 小程序可打开的页面集合，含首页、相册页、解锁页、网页容器、万能页面（DIY）、笔记页及自定义路径。
- **路径参数**: 拼接到 path query 中的键值，如 `bindingId`、`pageKey`、`url`、`noteId`、`scene`。
- **自动生成（auto）**: 现有 `ensure_dated_channel_qr` 逻辑：按业务日 upsert 日期小程序码并插入草稿文末。
- **上传替换（manual）**: 管理员事先上传的小程序码图片素材；定时生成时用该图替换自动日期码。
- **定时任务**: `WechatDraftSchedule` 驱动的每日草稿生成任务。

## Requirements

### Requirement 1 路径生成器入口与页面选择

**User Story:** AS 运营人员, I want 在 SQ 微信模块用路径生成器选择目标页面, so that 不手写 path 也能得到正确小程序路径。

#### Acceptance Criteria

1. WHEN 管理员打开路径生成器，THE SYSTEM SHALL 提供目标页面下拉，选项至少覆盖首页、相册页、解锁页、网页容器、万能页面、笔记详情、自定义路径。
2. WHEN 管理员选择目标页面，THE SYSTEM SHALL 按该页面所需参数展示对应参数控件。
3. WHEN 管理员选择万能页面，THE SYSTEM SHALL 从当前账号已配置的小程序页面列表中提供 `page_key` 选择。
4. WHEN 管理员选择相册或解锁页，THE SYSTEM SHALL 从当前账号相册绑定列表中提供 `bindingId` 选择。
5. WHEN 管理员选择自定义路径，THE SYSTEM SHALL 允许输入以 `/pages/` 开头的 path 及可选 query。

### Requirement 2 路径拼装与复制

**User Story:** AS 运营人员, I want 选择完成后自动拼出最终路径并可一键复制, so that 可直接粘贴到跳转配置或外部工具。

#### Acceptance Criteria

1. WHEN 页面与必填参数齐备，THE SYSTEM SHALL 实时生成最终路径并展示。
2. WHEN 参数含中文或特殊字符，THE SYSTEM SHALL 对 query 值做 URL 编码。
3. WHEN 管理员点击复制，THE SYSTEM SHALL 将最终路径写入剪贴板并提示成功。
4. IF 必填参数缺失，THE SYSTEM SHALL 不产出可复制路径，并提示缺少的参数。

### Requirement 3 定时任务文末码来源配置

**User Story:** AS 运营人员, I want 在草稿定时任务中选择文末小程序码用自动生成还是上传替换, so that 运营可固定使用某一二维码图。

#### Acceptance Criteria

1. WHEN 管理员编辑草稿定时任务，THE SYSTEM SHALL 提供文末小程序码来源选项：`自动生成`、`上传替换`。
2. WHEN 来源为 `自动生成`，THE SYSTEM SHALL 保持现行行为：按业务日生成日期小程序码并插入文末。
3. WHEN 来源为 `上传替换`，THE SYSTEM SHALL 要求已配置替换图，否则保存或执行时给出明确错误。
4. WHEN 来源为 `上传替换` 且配置有效，THE SYSTEM SHALL 在定时生成草稿文末插入管理员上传的图片，不再调用日期码生成。
5. WHEN 来源为 `上传替换`，THE SYSTEM SHALL 在任务日志中记录所用替换图标识。

### Requirement 4 上传替换图管理

**User Story:** AS 运营人员, I want 上传并预览用于替换的小程序码图片, so that 可确认图后再用于定时任务。

#### Acceptance Criteria

1. WHEN 管理员在定时任务配置中选择 `上传替换`，THE SYSTEM SHALL 提供图片上传入口。
2. WHEN 图片上传成功，THE SYSTEM SHALL 展示预览并保存可访问 URL 或素材引用。
3. WHEN 替换图被后续上传覆盖，THE SYSTEM SHALL 以最新一次成功上传为准。
4. IF 上传文件类型或大小不合法，THE SYSTEM SHALL 拒绝并提示原因。

### Requirement 5 向后兼容

**User Story:** AS 系统, I want 既有定时任务行为保持稳定, so that 未新配置的任务不受影响。

#### Acceptance Criteria

1. WHEN 存量定时任务未配置文末码来源，THE SYSTEM SHALL 视为 `自动生成`。
2. WHEN 存量任务已有 `qrcode_id` 基础渠道码，THE SYSTEM SHALL 在 `自动生成` 模式下继续用其作为日期码基码。
