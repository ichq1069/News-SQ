# Requirements Document — Telegram 本地代理随部署

Feature: telegram-local-proxy
Date: 2026-10-04

## Introduction

将本地代理服务纳入应用部署编排，Telegram 存储源的上传与测试流量默认经由该代理出口，管理员可配置代理运行参数与上游节点。

## Glossary

- **本地代理服务**: 随应用容器一同部署、监听内网地址的 HTTP/SOCKS 代理服务
- **上游节点**: 代理服务转发流量所使用的远端出口（订阅地址或节点配置）
- **Telegram 存储源**: 以 Telegram Bot 为后端的存储源

## Requirements

### Requirement 1 — 代理服务随部署编排

**User Story:** AS 部署者, I want 代理服务包含在 compose 部署中, so that 图床开箱即具备 Telegram 代理出口。

#### Acceptance Criteria

1. WHEN 部署者执行应用编排启动, the system SHALL 同时启动本地代理服务容器
2. WHEN 本地代理服务就绪, the system SHALL 仅在内网地址暴露代理端口
3. WHEN 本地代理服务未就绪, the system SHALL 保持应用其他功能可用

### Requirement 2 — Telegram 存储源默认走代理

**User Story:** AS 管理员, I want Telegram 上传默认经由本地代理, so that 无需为每个存储源手工填写代理地址。

#### Acceptance Criteria

1. WHEN Telegram 存储源未显式配置代理地址, the system SHALL 使用本地代理服务地址作为代理
2. WHEN Telegram 存储源显式配置了代理地址, the system SHALL 优先使用该配置
3. WHEN 通过存储测试按钮验证 Telegram 源, the system SHALL 返回经由代理的连通结果与所用代理地址

### Requirement 3 — 代理上游配置

**User Story:** AS 管理员, I want 在管理后台配置代理上游, so that 上游节点变更时无需登录服务器修改文件。

#### Acceptance Criteria

1. WHEN 管理员提交订阅地址或节点配置, the system SHALL 持久化该配置并应用到本地代理服务
2. WHEN 上游配置校验失败, the system SHALL 展示具体错误且保持原配置生效
3. WHEN 本地代理服务加载新上游配置失败, the system SHALL 回滚到上一份可用配置

### Requirement 4 — 代理故障时的行为

**User Story:** AS 用户, I want 代理故障时获得明确反馈, so that 上传失败原因可被快速定位。

#### Acceptance Criteria

1. WHEN Telegram 上传经由代理失败, the system SHALL 返回包含代理地址的错误信息
2. IF 管理员将 Telegram 源代理地址置为空且关闭默认代理, the system SHALL 直连 Telegram API
