# Requirements Document

## Introduction

XHS（Spider_XHS）项目接入 r2-down 云端下载能力（参考 STB 项目的云下载）：笔记保存后，图片与视频 URL 由 XHS 后端服务端提交 r2-down 下载转存 R2，数据库保存链接并在云端完成后更新为 R2 直链，替代 XHS 主机本地磁盘下载存储。同时 STB 项目整体风格对齐 XHS 项目的 UI（主题色板、卡片交互、网格布局）。

已确认决策：
- 提交与轮询在 XHS 后端服务端执行（密钥仅存环境变量）
- 素材先存来源链接，云端完成后异步更新为 R2 链接
- UI 对齐范围为 STB 整体风格

## Glossary

- **XHS**: Spider_XHS 爬虫与内容运营平台（FastAPI + React，服务器 `/opt/xhs`）
- **STB**: 本仓库图床项目（Node.js + Vue，`/workspace`）
- **r2-down**: 云端下载服务 `https://r2-down.wo58.cn`，接收 URL 批次并下载转存 R2
- **云端批次**: r2-down 一次提交产生的批次，以 `batch_id` 标识
- **素材链接**: NoteAsset 记录的图片/视频地址（来源 XHS CDN 地址或 R2 地址）
- **来源链接**: 素材的原始 XHS CDN 地址
- **主题对齐**: STB 视觉 tokens 与交互样式调整至与 XHS 一致

## Requirements

### Requirement 1: 服务端提交云端下载批次

**User Story:** AS XHS 用户，I want 笔记保存后图片与视频由后端自动提交 r2-down 下载，so that 素材集中本地化到 R2 而无需 XHS 主机磁盘存储。

#### Acceptance Criteria

1. WHEN 一篇笔记保存完成，THE XHS 后端 SHALL 将该笔记的图片与视频来源 URL 提交到 r2-down 云端批次
2. WHEN 提交成功，THE XHS 后端 SHALL 记录返回的 `batch_id`、提交时间与批次内 URL 列表
3. IF 环境变量 R2_DOWN_SECRET 缺失，THEN THE XHS 后端 SHALL 沿用现有本地下载路径
4. WHEN r2-down 返回 HTTP 错误或请求超时，THE XHS 后端 SHALL 记录失败原因并保留重新提交能力

### Requirement 2: 素材链接入库与更新

**User Story:** AS XHS 用户，I want 数据库直接保存图片链接，so that 内容库浏览与推送功能立即可用。

#### Acceptance Criteria

1. WHEN 笔记保存时，THE XHS 后端 SHALL 将素材来源 URL 写入 NoteAsset 记录
2. WHEN 云端批次全部任务完成，THE XHS 后端 SHALL 用 r2-down 查询返回的 R2 链接更新对应 NoteAsset 的 URL 字段
3. WHILE 云端批次未完成，THE NoteAsset 记录 SHALL 保留来源 URL
4. WHEN 同一素材 URL 已存在于另一完成批次，THE XHS 后端 SHALL 复用已更新的 R2 链接

### Requirement 3: 云端进度轮询与恢复

**User Story:** AS XHS 管理员，I want 系统自动轮询云端批次进度并跨重启恢复，so that 链接更新无需人工干预。

#### Acceptance Criteria

1. WHEN 存在未完成的云端批次，THE XHS 后端 SHALL 按固定周期查询 r2-down 批次状态
2. WHEN 批次状态显示全部任务完成，THE XHS 后端 SHALL 执行链接更新并将批次标记为完成
3. IF 批次内存在失败任务，THEN THE XHS 后端 SHALL 记录失败 URL 并支持重新提交该批次
4. WHEN 服务重启，THE XHS 后端 SHALL 恢复未完成批次的轮询

### Requirement 4: 下载模式切换

**User Story:** AS XHS 运维，I want 云端与本地下载模式以配置唯一决定，so that 素材处理路径可预期。

#### Acceptance Criteria

1. WHEN 环境变量 R2_DOWN_SECRET 已配置，THE XHS 后端 SHALL 走云端下载路径并停止写入本地媒体目录
2. IF 环境变量 R2_DOWN_SECRET 缺失，THEN THE XHS 后端 SHALL 走现有本地下载路径
3. WHEN 配置变更后服务重启，THE XHS 后端 SHALL 按新配置执行对应路径

### Requirement 5: STB 整体风格对齐 XHS

**User Story:** AS STB 用户，I want STB 后台整体视觉与交互对齐 XHS 项目，so that 两端使用体验一致。

#### Acceptance Criteria

1. WHEN STB 后台处于暗色模式，THE STB 系统 SHALL 使用与 XHS 一致的主色 #1668dc、背景 #141414、容器 #1f1f1f、卡片 #1a1a1a 与边框 #303030
2. WHEN STB 后台处于浅色模式，THE STB 系统 SHALL 使用与 XHS 一致的主色 #1668dc、页面背景 #f5f5f5 与边框 #e8e8e8
3. WHEN 用户悬停 STB 卡片，THE STB 系统 SHALL 展示与 XHS 一致的上浮与主色描边效果
4. WHEN 用户浏览图片素材列表，THE STB 系统 SHALL 以等宽网格卡片展示缩略图并支持单张选择
5. WHEN STB 渲染滚动条，THE STB 系统 SHALL 使用与 XHS 一致的 6px 细滚动条样式
6. WHEN 导入或解析完成，THE STB 系统 SHALL 展示成功、跳过与失败的分项统计
