# 需求文档

## Introduction

本批次包含 4 项需求：(1) 修复抖音/小红书模块笔记、作品、图片删除时 R2 云对象与 Telegram 消息残留的问题；(2) 引入全局回收站，各平台删除先入回收站，回收站物理删除时同步清理 R2 与 Telegram 资源；(3) 视频资源自动同步到 Telegram 群组；(4) 项目由 XHS 更名为社群（SQ），新增统管平台入口用于汇总各平台图片/视频资源，社群（SQ）项目与 STB 项目在同级共存。

## Glossary

- **社群（SQ）项目**：原 XHS（Spider_XHS）项目的更名形态；与 STB 项目同级共存，内含小红书模块与抖音模块。
- **统管平台**：SQ 项目内新增的顶层入口，汇总各平台（小红书、抖音）的图片与视频资源。
- **笔记/作品**：内容库实体 Note；小红书侧 UI 称"笔记"，抖音侧 UI 称"作品/博文"，同指 platform 区分的数据库记录。
- **资产**：NoteAsset，笔记关联的图片或视频资源。
- **R2 源**：已云存到 R2 的资产（cloud_marked_at 非空且 asset.url 指向 R2 域名）。
- **全局回收站**：跨平台统一的软删除暂存区；被删除的笔记与资产先进入回收站，可恢复或彻底删除。
- **彻底删除**：从回收站执行的物理清除，同时删除数据库记录、本地文件、R2 对象、Telegram 群组消息。

## Requirements

### Requirement 1：删除资源时同步清理 R2、本地与 Telegram

**User Story:** AS 运营用户，我希望删除笔记、作品或图片时相关云端与本地资源一并清理，以便存储空间准确回收、R2/TG 中不再残留已删内容。

#### Acceptance Criteria

1. WHEN 用户删除一条笔记（xhs 或 douyin），THE 系统 SHALL 删除该笔记的全部关联资产行，并对每项资产按其存储形态执行清理：本地文件（local_path 非空）执行文件删除；R2 源（cloud_marked_at 非空）执行 R2 对象删除。
2. WHEN 用户删除单个资产，THE 系统 SHALL 对该资产执行与需求 1.1 相同的形态化清理。
3. WHERE 多项资产共享同一 R2 对象（md5 相同且仍有其他存活资产引用），THE 系统 SHALL 跳过该 R2 对象删除，仅删除数据库行。
4. WHEN 资产存在 Telegram 同步记录（telegram_sync_items 中该 asset_id 有 success 记录），删除时 THE 系统 SHALL 调用 Telegram deleteMessage 删除对应群组消息，并清理同步记录。
5. IF R2 对象删除或 Telegram deleteMessage 调用失败，THE 系统 SHALL 完成数据库行删除并记录失败日志，删除操作整体保持成功。
6. WHEN 采集重采集或批量保存覆盖旧资产（delete 后重建），THE 系统 SHALL 对被覆盖的旧资产执行与需求 1.1/1.4 相同的清理。

### Requirement 2：全局回收站

**User Story:** AS 运营用户，我希望各平台的删除先进入全局回收站以便误删恢复；对回收站条目执行删除或清空时，系统同步清理 R2 与 Telegram 群组资源，以便最终清除彻底生效。

#### Acceptance Criteria

1. WHEN 用户在任何平台模块（小红书内容库、抖音作品/内容库）删除笔记，THE 系统 SHALL 将该笔记移入全局回收站（软删除），笔记及其资产记录在回收站期间从内容库列表消失。
2. WHEN 用户删除单个资产，THE 系统 SHALL 将该资产移入全局回收站；回收站中的资产记录保留其平台、笔记归属、存储形态信息。
3. WHILE 笔记处于回收站中，THE 系统 SHALL 保留该笔记的全部资产、标签关联与展示元数据，支持恢复。
4. WHEN 用户在回收站对条目执行"恢复"，THE 系统 SHALL 将笔记或资产恢复为回收站前状态并回到内容库列表。
5. WHEN 用户在回收站对条目执行"删除"，THE 系统 SHALL 执行彻底删除：删除数据库记录、本地文件、R2 对象（共享判定同需求 1.3）、Telegram 群组消息。
6. WHEN 用户执行"清空回收站"，THE 系统 SHALL 对全部回收站条目执行需求 2.5 的彻底删除。
7. IF 彻底删除过程中单个资源清理失败，THE 系统 SHALL 跳过该资源并继续清理其余资源，最终报告成功/失败计数。
8. THE 系统 SHALL 提供全局回收站入口页面，展示各平台回收站条目并支持恢复、删除、清空操作。

### Requirement 3：视频资源自动同步 Telegram

**User Story:** AS 运营用户，我希望已云存的视频资源自动同步到 Telegram 群组，以便在群组内直接归档查看视频内容。

#### Acceptance Criteria

1. WHEN Telegram 同步设置启用且自动同步开关开启，且资产为已云存视频（asset_type="video" 且 cloud_marked_at 非空），THE 系统 SHALL 将该视频自动同步到配置的 Telegram 群组。
2. WHEN 同步视频，THE 系统 SHALL 使用 Telegram sendVideo（或视频超出 sendVideo 限制时 sendDocument）发送，并记录 message_id 与 file_id。
3. WHEN 用户手动触发同步（未指定资产范围），THE 系统 SHALL 同时处理符合条件的未同步图片与视频。
4. IF 视频同步失败，THE 系统 SHALL 记录失败状态并支持现有失败重试机制。
5. WHILE 自动同步开关关闭，THE 系统 SHALL 不执行任何自动视频同步。

### Requirement 4：更名社群（SQ）与统管平台

**User Story:** AS 项目使用者，我希望项目更名为社群（SQ）、界面与服务标识同步更新，并新增统管平台入口汇总各平台图片/视频资源，以便与 STB 项目同级识别、跨平台资源一目了然。

#### Acceptance Criteria

1. THE 系统 SHALL 将对外展示名称由 Spider_XHS / Spider XHS 更新为"社群 SQ"（含登录页、侧边栏、页面标题、FastAPI 文档标题、健康检查 service 字段、docker-compose 注释与容器名展示）。
2. WHERE 数据库名、存储目录、代码包名等基础设施标识的变更涉及数据迁移风险，THE 系统 SHALL 保持既有基础设施标识不变，仅更新展示层与服务显示名。
3. THE 系统 SHALL 新增统管平台顶层入口，位于小红书与抖音两个模块壳的导航中均可进入。
4. WHEN 用户进入统管平台，THE 系统 SHALL 展示跨平台（小红书、抖音）的图片与视频资源汇总列表，支持按平台、资源类型（图片/视频）、云存状态筛选与分页。
5. WHEN 用户进入统管平台，THE 系统 SHALL 提供跨平台笔记列表视图，展示各平台笔记并支持平台筛选、云存状态筛选与分页。
6. WHEN 用户在统管平台查看某条资源，THE 系统 SHALL 提供其归属平台与笔记信息展示，并支持跳转至对应平台内容库详情。
7. THE 系统 SHALL 更新项目唯一命名对照为：社群项目主标识 SQ（小红书模块 SQ-RED、抖音模块 SQ-DY），STB 项目保持不变。

## 已确认决策

1. 回收站支持"恢复"功能（Requirement 2.3/2.4 保留）。
2. 回收站范围：仅内容库笔记与图片/视频资产；草稿、发布任务、博主库保持现有硬删。
3. 统管平台形态：跨平台图片/视频资源汇总为主，附跨平台笔记列表视图。
