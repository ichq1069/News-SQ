# 文档索引

本目录记录 Stb 图床与多平台内容中台的架构、接口、开发约定与核心概念。文档以代码为准，代码变更后请同步更新。

## 总览

| 文档 | 内容 |
|------|------|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 系统组成、技术栈、目录结构、子系统、架构与流程时序图 |
| [INTERFACES.md](./INTERFACES.md) | STB / XHS HTTP API、认证、分页、跨系统契约 |
| [DEVELOPER_GUIDE.md](./DEVELOPER_GUIDE.md) | 环境搭建、运行、测试、部署、常见任务与编码规范 |

## 专有概念

| 概念 | 说明 |
|------|------|
| [内容与素材](./专有概念/内容与素材.md) | `Note` / `NoteAsset` 的数据结构、软删、去重与展示分流 |
| [云存与R2](./专有概念/云存与R2.md) | 直传与 r2-down 两条云存通道、批次轮询与失败处理 |
| [STB相册与存储组](./专有概念/STB相册与存储组.md) | 相册权限、存储组绑定与存储源回落链路 |
| [任务与调度](./专有概念/任务与调度.md) | 任务模型、状态机与各后台轮询器 |
| [微信小程序广告解锁方案](./专有概念/微信小程序广告解锁方案.md) | 激励视频解锁相册的设计、风控与合规（未实施） |

## 模块

| 模块 | 说明 |
|------|------|
| [STB后端](./模块/STB后端.md) | Express 路由、服务、模型、中间件与工具 |
| [STB前端](./模块/STB前端.md) | Vue 3 管理端与站点页面 |
| [XHS后端](./模块/XHS后端.md) | FastAPI 路由、服务、模型与调度 |
| [XHS前端](./模块/XHS前端.md) | React 工作台与平台页面 |
| [平台适配层](./模块/平台适配层.md) | 小红书 / 微博 / 抖音的采集、规范化与发布适配 |
| [部署与运维](./模块/部署与运维.md) | Docker Compose、systemd、r2-down、镜像备份与恢复 |

## 归档

| 文档 | 内容 |
|------|------|
| [MEMORY_2026-11-30](./archive/MEMORY_2026-11-30.md) | 精简前的完整记忆快照（STB/EdgeOne/Cloudflare/旧部署/历史问题排查），仅追溯用 |

## 规格档案

`.monkeycode/specs/` 下按 `YYYY-MM-DD-feature-name/` 存放历史需求与设计（`requirements.md`、`design.md`、`tasklist.md`）。规格是历史留痕，当前事实以代码、`ARCHITECTURE.md`、`INTERFACES.md` 为准。

## QTB 融合

STB 图床能力合并进 XHS FastAPI 单一程序的规格与运维入口（详见 [ARCHITECTURE.md](./ARCHITECTURE.md) 的「QTB 融合程序」小节）：

| 文档 | 内容 |
|------|------|
| [requirements.md](../specs/2026-12-10-sq-stb-fusion/requirements.md) | 融合需求（EARS） |
| [design.md](../specs/2026-12-10-sq-stb-fusion/design.md) | 技术设计、切换模型、门禁 |
| [tasklist.md](../specs/2026-12-10-sq-stb-fusion/tasklist.md) | 实施清单与进度（P0–P4） |
| [stb-endpoints.md](../specs/2026-12-10-sq-stb-fusion/stb-endpoints.md) | 188 端点移植对照 |
| [p4-runbook.md](../specs/2026-12-10-sq-stb-fusion/p4-runbook.md) | 切换演练与上线手册 |

## 外部文档

- `update/API.md` — r2-down 服务接口
- `README.md` — 项目快速开始
- `docs/功能与部署.md` — 功能总览、全新安装、存量升级、验证与回滚
- `xhs/README.md` — XHS_ALL_IN_ONE 功能说明
