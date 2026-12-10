# Requirements Document

## Introduction

现状是两套独立部署：SQ（XHS 内容中台，FastAPI）与 STB（图床/相册，Express），靠多处 HTTP 调用联通，存在双凭据、多套媒体基址、状态不一致、部署与运维成本翻倍等问题。本功能建设新程序 **QTB**：以 SQ 为基座，将 STB Express 能力**移植进 FastAPI**，**运行 QTB 即不再需要分别部署 STB 与 SQ**；对外**沿用现有域名与路径**，相册、小程序、App 客户端零改造。建设期现有 SQ、STB 部署零影响；**全量一次迁移**后验证，经管理员确认切换；切换与替换全程保持相册、小程序、App 既有能力与接口契约不中断。

## 已定决策

| 决策点 | 结论 |
|--------|------|
| 融合形态 | STB Express 路由/服务移植进 SQ 的 FastAPI，最终单一 Python 进程 |
| 访问入口 | 沿用现有域名与路径，客户端（相册/小程序/App）零改造 |
| 首期范围 | SQ + STB 全量一次迁入 QTB，验证后切换 |

## Glossary

- **SQ**: 现有 XHS 内容中台（FastAPI + React），采集、内容库、AI、发布、后台。
- **STB**: 现有独立图床/相册服务（Express + Vue），相册、游客上传、公共分享、站点配置。
- **QTB**: 本功能新建的融合程序，以 SQ 为基座吸收 STB 能力，单一部署单元替代「SQ + STB」双部署。
- **现有双部署**: QTB 切换前的生产形态：SQ 与 STB 各自独立运行，本功能建设期保持原样。
- **单入口**: QTB 对外仅暴露一个服务入口，相册、小程序、App、SQ 后台所需路径均可经该入口访问。
- **契约**: 相册、小程序、App、SQ 后台所依赖的 HTTP 路径、请求/响应字段与行为语义。
- **切换开关**: 管理员可控配置，决定流量指向现有双部署中的服务或 QTB。
- **影子运行**: QTB 对真实流量做等价处理记录但业务副作用仍落在现有服务的并行验证模式。
- **数据基线**: QTB 启动所需的 STB/SQ 存量数据（相册、图片、用户、配置等）迁移结果。

## Requirements

### Requirement 1: QTB 单部署替代双部署

**User Story:** AS 运维, I want 启动一套 QTB 即可提供原 SQ + STB 的全部能力, so that 环境只维护一个部署单元。

#### Acceptance Criteria

1. WHEN QTB 启动完成, THE QTB SHALL 同时提供原 SQ 业务接口与原 STB 相册/图床接口。
2. WHEN QTB 作为唯一入口运行, THE 系统 SHALL 具备原 SQ↔STB 跨服务调用的等价能力，且进程内或进程内网完成。
3. WHEN QTB 部署文档要求的依赖, THE 部署单元 SHALL 仅需 QTB 自身及其规定依赖，SHALL 要求另部署 STB 或另部署 SQ 才能提供完整能力。

### Requirement 2: 建设期不影响现有双部署

**User Story:** AS 运维/开发, I want QTB 开发与验证期间现有 SQ、STB 行为不变, so that 生产零风险。

#### Acceptance Criteria

1. WHILE QTB 处于建设或影子阶段, THE 现有 SQ 与 STB 部署 SHALL 保持既有行为，SHALL 保持既有测试通过。
2. WHEN QTB 代码合入本仓库, THE 现有 SQ 路由与 STB 源码（若同仓）SHALL 保持兼容，QTB 以新增模块/入口存在。
3. WHEN QTB 未被流量切换, THE 对外域名与客户端指向 SHALL 仍命中现有服务。

### Requirement 3: 契约兼容——相册、小程序、App

**User Story:** AS 终端用户, I want 切换到 QTB 后相册、小程序、App 表现与切换前一致, so that 使用无感知。

#### Acceptance Criteria

1. WHEN 流量切换至 QTB, THE 相册列表/详情/分享/游客上传等既有路径与响应字段 SHALL 与切换前兼容。
2. WHEN 流量切换至 QTB, THE 小程序既有接口（含审核回调、素材选择、统计、解锁）路径与响应字段 SHALL 与切换前兼容。
3. WHEN 流量切换至 QTB, THE App 既有接口路径与响应字段 SHALL 与切换前兼容。
4. WHEN 契约回归执行, THE 系统 SHALL 覆盖相册、小程序、App、SQ 后台关键路径，全部通过后才允许标记切换完成。

### Requirement 4: 存量数据迁入 QTB

**User Story:** AS 管理员, I want QTB 使用与现有 SQ/STB 一致的存量数据, so that 切换后相册与内容不丢失、不重复。

#### Acceptance Criteria

1. WHEN 执行数据迁移, THE QTB SHALL 导入现有 STB 相册、图片、用户与站点配置，以及现有 SQ 业务数据。
2. WHEN 迁移完成校验, THE 系统 SHALL 输出条数与抽样比对结果，关键实体差异为零。
3. WHEN 迁移后切换, THE 相册数量、图片可见性与权限结果 SHALL 与迁移前一致。

### Requirement 5: 影子运行与差异可观测

**User Story:** AS 管理员, I want 在切换前看到 QTB 与现有服务的处理差异, so that 能确认 QTB 正确性。

#### Acceptance Criteria

1. WHEN 影子模式开启, THE QTB SHALL 对选定流量记录等价处理结果，SHALL 产生面向终端的业务副作用。
2. WHEN QTB 与现有服务结果不一致, THE 系统 SHALL 记录可检索差异（对象标识、预期、实际、时间）。
3. WHEN 管理员打开 QTB 验证视图, THE 系统 SHALL 展示执行数、一致数、差异数与最近差异列表。

### Requirement 6: 确认切换与一键回滚

**User Story:** AS 运维, I want 人工确认后切换、异常时一键回滚, so that 替换过程可控。

#### Acceptance Criteria

1. WHEN 验证达标且管理员点击确认切换, THE 系统 SHALL 将流量切至 QTB。
2. WHEN 管理员触发回滚, THE 系统 SHALL 将流量切回现有双部署，SHALL 无需重建数据。
3. WHEN 切换或回滚执行, THE 系统 SHALL 记录操作者、时间与生效范围。

### Requirement 7: 融合后的内部收口

**User Story:** AS 开发, I want QTB 内部以统一客户端与统一状态服务对接原 STB 能力, so that 调用、重试、判重与推送状态只有一处实现。

#### Acceptance Criteria

1. WHEN QTB 内模块访问原 STB 能力, THE 访问 SHALL 经统一融合层，SHALL 散落多处直连实现。
2. WHEN 一次推送成功或失败, THE 推送状态 SHALL 更新至单一权威记录，各展示位读取一致。
3. WHEN 判重返回已存在, THE 系统 SHALL 将结果用于额度判定，同一对象 SHALL 重复计入当日额度。

### Requirement 8: 媒体基址与去重键统一

**User Story:** AS 开发, I want QTB 内统一媒体基址与去重键, so that 存量 URL 可解析且同一对象不重复处理。

#### Acceptance Criteria

1. WHEN QTB 生成或解析媒体 URL, THE 系统 SHALL 使用统一基址策略，并兼容存量多套基址解析。
2. WHEN QTB 判定同一媒体对象, THE 系统 SHALL 使用稳定去重键（优先内容哈希，缺失时用稳定源标识）。

### Requirement 9: 观察期后收敛

**User Story:** AS 开发, I want 切换稳定后下线双部署路径, so that 系统只保留 QTB 一条运行形态。

#### Acceptance Criteria

1. WHEN 观察期内契约回归持续通过, THE 运维 SHALL 可下线现有 SQ 与 STB 部署。
2. WHEN 观察期内契约回归失败, THE 系统 SHALL 按回滚要求恢复双部署流量。
3. WHILE 回滚开关保留期内, THE 系统 SHALL 支持不重建数据的再切换。
