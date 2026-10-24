# 微信公众号接入需求

## Introduction

在现有 SQ 管理后台内接入微信公众号，覆盖账号凭证、素材库、图文草稿、小多图（图片消息）、预览发布与发布记录。公众号能力与现有内容库打通，支持从已保存笔记与素材直接生成草稿。

## Glossary

- **公众号账号**：一个微信公众号的 AppID、AppSecret、类型与绑定关系。
- **永久素材**：通过 `material/add_material` 上传并取得 `media_id` 的图片、封面、视频或语音。
- **内容图**：通过 `media/uploadimg` 上传并返回微信域名 URL 的正文图片。
- **图文草稿**：`article_type=news` 的图文消息，支持封面、多篇文章、原文链接与留言设置。
- **小多图草稿**：`article_type=newspic` 的图片消息，支持 1 至 20 张图片、标题与说明。
- **草稿 ID**：微信 `draft/add` 返回的 `media_id`。
- **发布**：通过 `freepublish/submit` 将草稿提交为正式群发内容。
- **后台用户**：通过现有 SQ 登录态认证的运营人员。

## Requirements

### Requirement 1

**User Story:** AS 运营人员, I want 绑定并管理公众号账号, so that 后台可以用正确的凭证调用微信接口。

#### Acceptance Criteria

1. WHEN 后台用户提交 AppID 与 AppSecret，系统 SHALL 校验必填项并保存加密后的 AppSecret。
2. WHEN 后台用户查看账号列表，系统 SHALL 展示账号名称、原始 ID、类型、绑定状态与最近一次接口调用结果。
3. WHILE 账号处于启用状态，系统 SHALL 使用该账号凭证获取并缓存 access_token。
4. IF 微信返回凭证无效或 IP 未加白，系统 SHALL 在账号详情中展示可执行的处理提示。
5. WHEN 后台用户删除账号绑定，系统 SHALL 保留该账号的历史草稿与发布记录，并停止后续接口调用。

### Requirement 2

**User Story:** AS 运营人员, I want 上传和管理素材, so that 草稿中的封面、内容图与视频可以直接复用。

#### Acceptance Criteria

1. WHEN 后台用户上传图片，系统 SHALL 按用途区分封面永久素材与正文内容图，并保存微信返回的 `media_id` 或 URL。
2. WHEN 后台用户上传视频或语音，系统 SHALL 要求填写标题与描述，并保存微信返回的 `media_id`。
3. IF 上传文件超过微信规定的大小或格式，系统 SHALL 拒绝上传并说明具体限制。
4. WHEN 后台用户选择已有素材，系统 SHALL 展示素材缩略图、类型、大小、上传时间与可用状态。
5. WHEN 素材被草稿引用，系统 SHALL 记录引用关系，并在素材删除前提示引用数量。

### Requirement 3

**User Story:** AS 运营人员, I want 创建图文草稿, so that 可以完成标题、封面、正文与多篇文章的编辑并提交微信。

#### Acceptance Criteria

1. WHEN 后台用户新建图文草稿，系统 SHALL 提供标题、作者、摘要、封面、正文、原文链接、留言开关与合集设置。
2. WHEN 草稿包含多篇文章，系统 SHALL 支持 1 至 8 篇文章并为每篇独立保存标题、封面与正文。
3. WHEN 后台用户在正文插入图片，系统 SHALL 先上传为内容图，再将正文占位替换为微信返回的图片 URL。
4. IF 封面缺失或标题为空，系统 SHALL 阻止提交并定位到缺失字段。
5. WHEN 草稿保存成功，系统 SHALL 保存草稿 ID、文章快照、微信返回结果与操作人。
6. WHEN 后台用户编辑已提交草稿，系统 SHALL 调用草稿更新接口并保留版本快照。

### Requirement 4

**User Story:** AS 运营人员, I want 创建小多图草稿, so that 可以用多张图片组成图片消息发布。

#### Acceptance Criteria

1. WHEN 后台用户选择小多图模式，系统 SHALL 提供标题、说明、图片列表与留言设置。
2. WHEN 后台用户添加图片，系统 SHALL 支持 1 至 20 张图片，并允许拖动排序与单张移除。
3. WHEN 后台用户提交小多图草稿，系统 SHALL 逐张上传为永久图片素材，并按当前顺序写入 `image_info.image_list`。
4. IF 图片数量为零或超过 20 张，系统 SHALL 阻止提交并显示数量限制。
5. WHEN 小多图草稿创建成功，系统 SHALL 在草稿列表中以“小多图”标识展示，并支持预览与再次编辑。
6. WHEN 后台用户从小多图草稿发起发布，系统 SHALL 使用图片消息发布流程，并在发布记录中标注内容类型。

### Requirement 5

**User Story:** AS 运营人员, I want 在编辑器中复用内容库素材, so that 不必重复上传图片与文案。

#### Acceptance Criteria

1. WHEN 后台用户打开草稿编辑器，系统 SHALL 提供从内容库选择笔记与图片的入口。
2. WHEN 后台用户选择一篇笔记，系统 SHALL 预填标题、正文与作者信息，并保留可编辑状态。
3. WHEN 后台用户选择笔记中的多张图片，系统 SHALL 批量加入小多图列表或正文图片队列。
4. IF 素材链接已失效，系统 SHALL 提示重新抓取或跳过该素材，并继续处理其余素材。
5. WHEN 草稿创建完成，系统 SHALL 记录来源笔记 ID 与素材 ID，支持追溯。

### Requirement 6

**User Story:** AS 运营人员, I want 预览与发布草稿, so that 可以在发布前确认效果并追踪发布结果。

#### Acceptance Criteria

1. WHEN 后台用户发起预览，系统 SHALL 将草稿发送给指定微信用户，并展示发送结果。
2. WHEN 后台用户发起发布，系统 SHALL 调用发布接口并保存发布任务 ID。
3. WHILE 发布任务进行中，系统 SHALL 展示发布中状态并按固定间隔刷新结果。
4. IF 发布失败，系统 SHALL 保存微信错误码与错误信息，并提供重试入口。
5. WHEN 发布成功，系统 SHALL 保存微信文章 URL、发布时间与发布状态。
6. WHEN 后台用户对同一草稿重复发布，系统 SHALL 提示已发布并阻止重复提交。

### Requirement 7

**User Story:** AS 运营人员, I want 管理草稿箱, so that 可以检索、复制与清理草稿。

#### Acceptance Criteria

1. WHEN 后台用户打开草稿箱，系统 SHALL 按更新时间倒序展示草稿标题、类型、文章数、状态与更新时间。
2. WHEN 后台用户输入关键词，系统 SHALL 按标题与摘要筛选本地草稿记录。
3. WHEN 后台用户复制草稿，系统 SHALL 生成新的本地草稿并保留文章内容快照。
4. WHEN 后台用户删除草稿，系统 SHALL 先删除微信侧草稿，再标记本地记录为已删除。
5. IF 微信侧草稿已不存在，系统 SHALL 完成本地清理并记录原因。

### Requirement 8

**User Story:** AS 运营人员, I want 配置自定义菜单与自动回复, so that 公众号可以承担基础运营入口。

#### Acceptance Criteria

1. WHEN 后台用户保存自定义菜单，系统 SHALL 校验菜单层级与数量后调用菜单创建接口。
2. WHEN 微信用户发送关键词，系统 SHALL 按关键词规则返回文本、图片或图文素材。
3. WHEN 微信用户关注公众号，系统 SHALL 发送配置的欢迎语并记录关注事件。
4. IF 回调签名校验失败，系统 SHALL 拒绝处理并记录来源 IP 与请求摘要。
5. WHEN 同一消息重复推送，系统 SHALL 按消息 ID 去重并只处理一次。

### Requirement 9

**User Story:** AS 系统管理员, I want 控制公众号能力权限, so that 只有授权人员可以操作账号与发布内容。

#### Acceptance Criteria

1. WHILE 后台用户未登录，系统 SHALL 拒绝所有公众号接口请求。
2. WHEN 后台用户无账号权限，系统 SHALL 拒绝其查看凭证、素材与草稿操作。
3. WHEN 后台用户执行发布或删除，系统 SHALL 记录操作人、时间、账号与对象 ID。
4. IF 接口返回凭证或权限错误，系统 SHALL 隐藏 AppSecret 与 access_token 原文。

### Requirement 10

**User Story:** AS 运营人员, I want 清晰的错误反馈, so that 微信接口失败时可以快速定位并恢复。

#### Acceptance Criteria

1. WHEN 微信返回错误码，系统 SHALL 将错误码映射为中文处理建议并展示在操作结果中。
2. IF access_token 失效，系统 SHALL 自动刷新一次并重放原请求。
3. IF 微信返回频率限制，系统 SHALL 按指数退避重试并在超过次数后停止。
4. WHEN 草稿提交失败，系统 SHALL 保留本地编辑内容与已上传素材，支持继续编辑。
5. WHEN 网络超时，系统 SHALL 标记结果未知并允许用户查询微信侧状态后再决定重试。
