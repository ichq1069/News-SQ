# 公众号文章小程序码按文章日截止需求文档

## Introduction

公众号每日文章由草稿流程在文末插入日期小程序码，码的 scene 为 `{bindingId}.{YYYYMMDD}`，扫码进入小程序相册页。当前相册可见范围只由绑定上的 `date_mode` 决定，与文章日期无关：用户在 27 号扫码打开 25 号文章时，仍能看到 27 号的最新图片。

本需求让「文章小程序码」携带的业务日成为可见截止点：25 号文章只看 25 号及之前，26 号文章只看 26 号及之前。打开旧文章时，页面弹窗提示用户前往公众号获取最新一期文章的小程序码。规则以绑定级服务端配置表达，后续同类调整只改服务端配置，无需更新小程序。

## Glossary

- **文章小程序码（Article QR）**：草稿文末自动插入的小程序码，scene 形如 `{bindingId}.{YYYYMMDD}`，指向 `pages/album/album`。
- **业务日（Business Day）**：生成文章小程序码时使用的 `YYYY-MM-DD`，代表该期文章对应的自然日。
- **场景日（Scene Day）**：从请求 `scene` 解析出的业务日，按 `Asia/Shanghai` 解释。
- **可见截止点（Cutoff）**：相册列表、统计、手记允许看到的图片/内容创建时间上限，按 `Asia/Shanghai` 计算。
- **按文章日截止（Scene Day Cutoff）**：绑定级开关；开启后，带场景日的请求按场景日计算截止点。
- **旧文章（Stale Article）**：当前上海日期晚于场景日的文章小程序码。
- **旧文章提示（Stale Notice）**：打开旧文章时下发给小程序的弹窗文案，绑定级可配置。
- **相册绑定（Binding）**：`wechat_album_bindings` 记录，公众号账号与 STB 相册的配置关系。

## Requirements

### Requirement 1

**User Story:** AS 公众号读者, I want 打开某一期文章的小程序码时只看该期及以前的图片, so that 每期文章对应稳定的内容范围。

#### Acceptance Criteria

1. WHILE 绑定开启按文章日截止 AND 请求 scene 含有效场景日 D, 系统 SHALL 把可见截止点设为 D 当日 `23:59:59.999999`（`Asia/Shanghai`），并在当前上海时刻早于该值时改用当前时刻。
2. WHILE 绑定开启按文章日截止 AND 请求 scene 含有效场景日 D, 系统 SHALL 对图片列表、视频列表、手记、按日统计与相册封面回退应用同一可见截止点。
3. WHEN 同一用户在同一天重复打开同一场景日的文章小程序码, 系统 SHALL 返回同一可见截止点。
4. WHILE 请求 scene 不含有效场景日, 系统 SHALL 沿用绑定原有 `date_mode` 计算可见截止点。
5. WHILE 绑定未开启按文章日截止, 系统 SHALL 沿用绑定原有 `date_mode` 计算可见截止点。

### Requirement 2

**User Story:** AS 公众号读者, I want 打开旧文章时被告知去看最新一期, so that 我能获取最新图片。

#### Acceptance Criteria

1. WHEN 当前上海日期晚于场景日 D AND 绑定开启按文章日截止 AND 相册请求成功返回, 系统 SHALL 在响应中返回旧文章提示标记与非空提示文案。
2. WHEN 当前上海日期等于场景日 D, 系统 SHALL 返回旧文章提示标记为假。
3. WHEN 小程序相册页收到旧文章提示, 小程序 SHALL 在本次页面打开期间展示一次弹窗，弹窗内容取服务端返回的提示文案。
4. WHEN 提示文案为空, 小程序 SHALL 使用内置默认文案「如需查看最新图片，请前往微信公众号获取最新一期文章的小程序码扫码查看。」
5. WHILE 相册页在同一页面打开期间多次加载列表或切换分类, 小程序 SHALL 最多展示一次旧文章提示弹窗。

### Requirement 3

**User Story:** AS 公众号运营者, I want 在服务端配置截止规则与提示文案, so that 后续同类调整无需更新小程序。

#### Acceptance Criteria

1. WHEN 管理员创建或修改相册绑定, 系统 SHALL 接受「按文章日截止」开关与「旧文章提示」文案两个配置项。
2. WHEN 管理员保存绑定配置, 系统 SHALL 保存这两个配置项，并从下一次相册请求开始生效。
3. WHEN 管理员把按文章日截止设为关闭, 系统 SHALL 让该绑定的文章小程序码恢复原有 `date_mode` 行为。
4. WHEN 管理员修改旧文章提示文案, 系统 SHALL 在下一次相册请求中返回新文案，小程序读取同一字段展示。
5. WHEN 新绑定创建且未显式配置, 系统 SHALL 将按文章日截止默认设为关闭，并保留既有绑定行为。

### Requirement 4

**User Story:** AS 系统, I want 场景日解析与截止计算安全稳定, so that 异常输入不会越权看到内容。

#### Acceptance Criteria

1. WHEN 解析 scene, 系统 SHALL 仅接受 `{1 至 10 位数字}.{YYYYMMDD}` 形式的场景日，并按 `Asia/Shanghai` 解释该日期。
2. IF scene 缺失、格式不符或日期非法, 系统 SHALL 忽略场景日并回落到绑定原有 `date_mode`。
3. WHEN 场景日晚于当前上海日期, 系统 SHALL 以当前时刻作为可见截止点。
4. WHEN 生成 STB 入口令牌, 系统 SHALL 携带本次请求计算出的可见截止点与对应日期模式，使 STB 列表与统计使用同一范围。
5. WHEN 同一用户在同一自然日访问不同场景日, 系统 SHALL 使用不同的入口令牌缓存键，避免复用错误截止点。

## Out of Scope

- 修改 STB 图床的会话校验实现；复用现有入口令牌与可见截止点机制。
- 为历史已发布文章补发旧小程序码；以既有文章码的 scene 为准。
- 改变公众号文章正文与草稿排版逻辑。
- 小程序端的通用弹窗组件改造；仅新增一次轻量弹窗调用。
