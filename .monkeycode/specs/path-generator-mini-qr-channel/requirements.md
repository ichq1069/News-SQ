# Requirements Document

## Introduction

在既有「小程序路径生成器」上扩展两项能力：

1. **由 path 生成小程序码**：路径不仅可复制，还可换成可扫的小程序码；因微信 `getwxacodeunlimit` 仅支持 `page + scene(≤32)`，由后端维护 **path↔scene 映射库** 承载完整路径。
2. **一键保存为渠道二维码**：生成的码可写入 `wechat_qrcodes`，扫码进入 `scan_count` 等既有渠道统计。

## Glossary

- **路径生成器**: SQ 管理端已有工具页 `/wechat/path-generator`，按页面类型与参数拼出小程序 path。
- **映射库**: 后端表存储短 `scene_key` 与完整 `path` 的一一对应；小程序码 scene 只带 `scene_key`。
- **scene_key**: 映射库主键场景串，长度 ≤32，供小程序码与渠道码 `scene_str` 共用。
- **入口页**: 小程序接收扫码 scene 并按映射库跳转的页面（实现可落在首页或专用跳转页）。
- **渠道二维码**: `wechat_qrcodes` 行；扫码计数走既有 `POST /scene-scan` → `record_mini_scene_scan`。
- **相册/解锁类型**: 路径生成器 `kind ∈ {album, unlock}`，保存渠道码时写入对应 `binding_id`。

## Requirements

### Requirement 1 path 转小程序码（映射库）

**User Story:** AS 运营人员, I want 在路径生成器里把当前 path 生成小程序码, so that 可下载/预览二维码并在线下或素材中投放。

#### Acceptance Criteria

1. WHEN 路径生成器已有合法 `finalPath`，THE SYSTEM SHALL 提供「生成小程序码」操作。
2. WHEN 管理员触发生成，THE SYSTEM SHALL 在后端创建或复用映射记录，得到唯一 `scene_key`（≤32 字节）。
3. WHEN 映射已存在且 `path` 相同，THE SYSTEM SHALL 复用同一 `scene_key`，避免重复膨胀。
4. WHEN `path` 与已有映射不同，THE SYSTEM SHALL 生成新的 `scene_key` 与新映射。
5. WHEN 映射就绪，THE SYSTEM SHALL 调用微信 `getwxacodeunlimit`，`page` 为约定入口页，`scene` 为 `scene_key`，返回码图。
6. WHEN 微信返回码图，THE SYSTEM SHALL 在生成结果区展示图片，并提供下载或复制图片能力。
7. IF 生成小程序码失败，THE SYSTEM SHALL 展示明确错误，且 `finalPath` 复制能力保持可用。

### Requirement 2 扫码按映射跳转

**User Story:** AS 小程序用户, I want 扫路径生成器产出的码后进入对应页面, so that 线下二维码与后台 path 一致。

#### Acceptance Criteria

1. WHEN 用户扫码进入入口页且 `scene` 命中映射库，THE SYSTEM SHALL 请求解析接口获得完整 `path`。
2. WHEN 解析成功，THE SYSTEM SHALL 跳转到该 `path`（含 query）。
3. WHEN `scene` 未命中映射，THE SYSTEM SHALL 落到安全默认页（首页），并避免死循环跳转。
4. WHEN 解析接口失败，THE SYSTEM SHALL 提示失败并停留在安全默认页。
5. WHEN 命中映射，THE SYSTEM SHALL 仍上报既有 `scene-scan`，以便渠道统计。

### Requirement 3 一键保存渠道二维码

**User Story:** AS 运营人员, I want 生成小程序码后一键保存为渠道二维码, so that 该码进入渠道列表并累计扫码统计。

#### Acceptance Criteria

1. WHEN 小程序码生成成功，THE SYSTEM SHALL 提供「保存到渠道二维码」操作。
2. WHEN 管理员触发保存，THE SYSTEM SHALL 新建 `wechat_qrcodes` 记录（覆盖同 `scene_key` 已存在时更新，而非重复插入）。
3. WHEN 保存成功，THE SYSTEM SHALL 写入与码一致的 `scene_str = scene_key`、`channel`、`name`、`qr_url` 或可重建的 `action_config`。
4. WHEN 路径类型为 `album` 或 `unlock`，THE SYSTEM SHALL 写入所选 `binding_id`。
5. WHEN 路径类型为其他（首页/网页/万能页/笔记/自定义），THE SYSTEM SHALL 将 `binding_id` 置空。
6. WHEN 保存成功，THE SYSTEM SHALL 提示成功，并给出可跳转渠道详情或列表的反馈。
7. IF 当前账号无权限或参数不合法，THE SYSTEM SHALL 拒绝保存并提示原因。

### Requirement 4 与既有路径能力共存

**User Story:** AS 运营人员, I want 复制路径与生成码/保存渠道码并行, so that 不影响原有工作流。

#### Acceptance Criteria

1. WHEN `finalPath` 非法，THE SYSTEM SHALL 禁用生成小程序码与保存渠道码。
2. WHEN 仅复制路径，THE SYSTEM SHALL 不创建映射、不创建渠道码。
3. WHEN 存量 dated 码、草稿文末码逻辑未被本需求改写，THE SYSTEM SHALL 保持其行为不变。

### Requirement 5 数据与统计口径

**User Story:** AS 管理员, I want 路径码与渠道码统计口径一致, so that 投放效果可对比。

#### Acceptance Criteria

1. WHEN 用户扫路径映射码，THE SYSTEM SHALL 按 `scene_key` 匹配渠道码并递增 `scan_count`（与既有渠道码一致）。
2. WHEN 映射库记录关联了渠道码 id，THE SYSTEM SHALL 保证 `scene_str` 与 `scene_key` 一致。
3. WHEN 渠道码被删除，THE SYSTEM SHALL 保留映射库记录使已投放码仍可跳转，或同步失效策略在设计中明确（实现按设计文档执行其一，禁止静默双状态）。
