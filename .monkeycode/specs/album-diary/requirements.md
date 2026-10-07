# Requirements Document

## Introduction

相册手记 Tab 现状是按自然日聚合图片备注，生产链路缺失（前台无写备注入口，存量仅 2/38 条），且"按日聚合"与用户预期的**共享事件时间轴**不符。本特性将手记 Tab 改为共享事件时间轴——条目形如「18:56 共享了 5 张图片」「9月15日 19:35 共享了 7 张图片」，按上传批次聚簇；无备注的事件也有影像缩略带兜底；相册主人可在自己的分享页直接编辑事件手记文本。

## Glossary

- **本人**: 已登录且为该相册所有者的访问者
- **共享事件**: 相邻图片 `createdAt` 间隔不超过 60 秒聚簇出的一次上传动作条目，展示共享时刻与图片数量
- **事件手记**: 共享事件内图片备注的合并文本；事件条目附带展示
- **代表图**: 共享事件执行「编辑/写手记」保存时承载备注文本的该事件内最新上传图片
- **手记 Tab**: 分享页底部第三个 Tab，以垂直时间轴展示共享事件，节点显示共享时刻与图片数量

## Requirements

### Requirement 1：共享事件时间轴展示

**User Story:** AS 相册访客，I want 手记 Tab 以时间轴查看每次共享的时刻与图片数量，so that 我能直观看到相册的分享节奏与每次分享的规模。

#### Acceptance Criteria

1. WHEN 访客打开手记 Tab，THE 系统 SHALL 按上传时间倒序将相册图片聚簇为共享事件（相邻图片 `createdAt` 间隔不超过 60 秒归为同一事件），并以垂直时间轴展示，每个条目 SHALL 显示共享时刻与该事件图片数量。
2. WHEN 共享事件发生于当日，THE 条目时间文案 SHALL 为「HH:mm 共享了 N 张图片」；WHEN 发生于非当日，THE 条目时间文案 SHALL 为「M月D日 HH:mm 共享了 N 张图片」。
3. WHEN 展示共享事件条目，THE 条目 SHALL 显示该事件图片缩略图带，缩略图最多 6 张且超出数量以 +N 角标折叠。
4. WHEN 事件内存在非空图片备注，THE 条目 SHALL 附加展示事件手记（各图片备注按上传序合并的文本）。
5. WHEN 手记 Tab 分页，THE 分页 SHALL 按图片累计加载，跨页的同一共享事件 SHALL 合并为一个条目。
6. WHILE 相册内无任何图片，THE 手记 Tab SHALL 展示空态提示。

### Requirement 2：本人编辑入口

**User Story:** AS 相册主人，I want 在自己的分享页手记 Tab 直接编辑每次共享的手记文本，so that 我无需进入管理后台即可维护手记内容。

#### Acceptance Criteria

1. WHEN 已登录用户打开本人相册的分享页，THE 手记 Tab SHALL 为每个共享事件条目显示「编辑」按钮；WHEN 事件手记为空，THE 按钮文案 SHALL 为「写手记」。
2. WHEN 访问者为非本人（含未登录访客），THE 手记 Tab SHALL 展示不含编辑控件的只读视图。
3. WHEN 本人点击事件条目的编辑按钮，THE 系统 SHALL 弹出文本编辑弹窗并载入事件手记，保存后 SHALL 将合并文本写入代表图、清空该事件内其余图片备注并刷新时间轴。
4. WHEN 保存成功，THE 系统 SHALL 提示保存成功；IF 保存请求失败，THE 系统 SHALL 提示错误原因且保留已输入文本供重试。

### Requirement 3：后端支撑

**User Story:** AS 相册主人，I want 后端提供本人身份判定与事件手记写入接口，so that 分享页编辑具备可靠的权限与存储支撑。

#### Acceptance Criteria

1. WHEN 图片列表接口收到合法 Bearer Token，THE 接口响应 SHALL 包含 `viewerIsOwner` 布尔字段标明访问者是否为相册本人。
2. WHEN 本人请求事件手记保存接口且文本长度不超过 2000 字符，THE 系统 SHALL 将文本写入代表图并清空该事件内其余图片备注。
3. IF 请求者非相册所有者或 `imageIds` 含非本人相册图片，THE 系统 SHALL 以「图片不存在或无权操作」拒绝该保存请求。
4. WHEN 文本为空或仅含空白字符，THE 系统 SHALL 清空该事件内全部图片备注，且该事件在时间轴中归入无手记状态。
5. WHEN 本人请求 `PATCH /api/auth/images/:id/remarks` 且备注长度不超过 2000 字符，THE 系统 SHALL 更新该图片备注并返回成功。
