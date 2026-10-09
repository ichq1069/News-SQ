# Requirements Document

## Introduction

本需求覆盖 2026-10-09 提出的六项改进：上传格式转换与原图保留、抓取与网页导入去重、网页导入默认私有、批量推送 Notion 的筛选修复、相册默认封面取首图、网页导入后台任务化与进度日志。

## Glossary

- **转换格式（convertFormat）**: 后台上传配置项，决定图片处理后的输出格式
- **原图**: 用户上传或导入的未经格式转换与压缩的原始文件副本
- **处理图**: 经过缩放、转换格式、压缩、水印后的输出文件，即 `Image.url` 指向的文件
- **来源 URL（originUrl）**: 网页导入时单张图片的原始地址
- **来源页（sourcePageUrl）**: 网页导入时提供图片列表的页面地址
- **首张图片**: 与相册列表默认排序（`date` 倒序）一致的相册内第一张 `mediaType=image` 的记录
- **手动封面**: 用户通过相册管理界面显式设置的 `coverImage`
- **导入任务**: 网页导入后台执行时创建的持久化任务记录，含进度与逐项结果

## Requirements

### Requirement 1: 上传格式转换与原图保留

**User Story:** AS 管理员, I want 上传图片默认输出 webp 并保留原图, so that 存储更省空间的同时可随时取回原始文件。

#### Acceptance Criteria

1. WHEN 系统安装且上传转换格式配置未被修改, THE 系统 SHALL 以 `webp` 作为默认转换格式
2. WHEN 管理员在后台修改转换格式, THE 系统 SHALL 按所选格式（jpeg/png/webp/gif）输出处理图
3. WHEN 转换格式与图片压缩同时开启, THE 系统 SHALL 保持输出格式为所配置的转换格式
4. WHEN 保留原图配置开启（默认开启）, THE 系统 SHALL 将原图副本推送到当前存储源并记录原图地址
5. WHEN 图片详情展示, THE 系统 SHALL 提供原图访问入口（存在原图时）
6. WHEN 图片被删除, THE 系统 SHALL 同步删除该图片的原图文件与记录
7. WHEN 保留原图配置关闭, THE 系统 SHALL 按现有行为仅保留处理图

### Requirement 2: 抓取与网页导入去重

**User Story:** AS 管理员, I want 重复的来源与内容在导入前被识别并跳过, so that 避免重复下载与重复入库。

#### Acceptance Criteria

1. WHEN 导入的图片来源 URL 已存在于图片库, THE 系统 SHALL 将该项标记为跳过且跳过原因指明来源 URL 已存在
2. WHEN 来源 URL 预查重命中, THE 系统 SHALL 免去对该 URL 的下载与存储处理
3. WHEN 单次抓取结果包含重复 URL, THE 系统 SHALL 仅保留一条相同 URL 的结果
4. WHEN 同一批导入包含重复 URL, THE 系统 SHALL 对相同 URL 仅处理一次
5. WHEN 来源 URL 未命中但下载内容的 md5 已存在, THE 系统 SHALL 按内容重复跳过并返回对应跳过原因
6. WHEN 跳过发生, THE 系统 SHALL 在结果明细中展示该跳过项的 URL 与跳过原因

### Requirement 3: 网页导入默认私有

**User Story:** AS 管理员, I want 网页导入的图片默认不公开到图片广场, so that 新导入内容的可见范围由我显式决定。

#### Acceptance Criteria

1. WHEN 打开网页导入界面, THE 系统 SHALL 将"公开到图片广场"开关置为关闭
2. WHEN 用户未显式打开公开开关, THE 系统 SHALL 以 `isPublic=false` 入库导入图片
3. WHEN 网页方式创建相册, THE 系统 SHALL 以 `permission=private` 作为相册权限默认值
4. WHEN 用户显式打开公开开关, THE 系统 SHALL 以 `isPublic=true` 入库导入图片

### Requirement 4: 批量推送 Notion 的筛选推进

**User Story:** AS 管理员, I want 批量推送严格按当前筛选并可连续推进未推送集合, so that 筛选结果超出单次上限时也能全部推送完成。

#### Acceptance Criteria

1. WHEN 用户点击批量推送, THE 系统 SHALL 将当前界面全部筛选条件应用于推送查询
2. WHEN 筛选结果超出单次推送上限（500）, THE 系统 SHALL 在排除已同步项之后再应用单次上限
3. WHEN 用户在同筛选条件下连续点击推送, THE 系统 SHALL 每次推进未同步集合的下一批记录
4. WHEN 推送完成, THE 系统 SHALL 返回筛选集内未同步的剩余数量
5. WHEN 界面收到剩余数量大于零, THE 系统 SHALL 提示继续推送的剩余规模
6. WHEN 选择"仅重试失败", THE 系统 SHALL 在筛选集内以失败记录作为推送目标

### Requirement 5: 相册默认封面取首张图片

**User Story:** AS 访问者, I want 未手动设置封面的相册展示首张图片作为封面, so that 相册列表呈现真实内容预览。

#### Acceptance Criteria

1. WHEN 相册未设置手动封面, THE 系统 SHALL 以该相册首张图片作为封面展示
2. WHEN 相册已设置手动封面, THE 系统 SHALL 优先展示手动封面
3. WHEN 相册内首条记录为视频, THE 系统 SHALL 跳过视频并以首张图片作为封面
4. WHEN 用户移除手动封面, THE 系统 SHALL 恢复默认首张图片封面
5. WHEN 相册内无任何图片, THE 系统 SHALL 按现状展示无封面占位

### Requirement 6: 网页导入后台任务化与进度日志

**User Story:** AS 管理员, I want 网页导入转到后台执行并可随时查看进度与逐项日志, so that 长耗时导入期间界面不被阻塞且过程可追溯。

#### Acceptance Criteria

1. WHEN 用户提交网页导入, THE 系统 SHALL 立即返回任务标识并转入后台执行
2. WHEN 后台任务执行, THE 系统 SHALL 持久化每张图片的处理状态（待处理/处理中/成功/跳过/失败）与失败原因
3. WHEN 任务执行中, THE 系统 SHALL 提供进度查询接口返回已完成数与总数
4. WHEN 用户停留在导入界面, THE 系统 SHALL 轮询并展示实时进度与逐项状态
5. WHEN 用户关闭导入界面后再次进入, THE 系统 SHALL 提供入口查看进行中或历史任务的进度与结果日志
6. WHEN 用户取消任务, THE 系统 SHALL 停止后续处理并保留已完成结果
7. IF 单张图片处理失败, THE 系统 SHALL 记录失败原因且继续处理后续图片
