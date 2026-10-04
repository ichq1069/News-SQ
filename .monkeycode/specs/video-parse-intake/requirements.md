# Requirements Document — 短视频链接解析存入

Feature: video-parse-intake
Date: 2026-10-04

## Introduction

接入 parse-video 解析服务：用户粘贴短视频分享链接或分享文案，系统解析出无水印视频、图集与封面，下载后经现有存储链路存入图床。

## Glossary

- **解析服务**: 部署于本编排内的 parse-video HTTP 服务，输入分享链接输出媒体地址
- **分享文案**: 包含短链的平台分享文本（如「7.87 复制打开抖音 https://…」）
- **解析存入**: 从提交链接到媒体文件进入图床存储的完整流程

## Requirements

### Requirement 1 — 解析服务随部署

**User Story:** AS 部署者, I want 解析服务包含在 compose 部署中, so that 解析功能开箱可用。

#### Acceptance Criteria

1. WHEN 部署者执行应用编排启动, the system SHALL 同时启动解析服务容器
2. WHEN 解析服务就绪, the system SHALL 仅在内网地址暴露解析服务端口
3. WHEN 解析服务不可用, the system SHALL 保持图床其他功能可用

### Requirement 2 — 链接解析入口

**User Story:** AS 用户, I want 在上传区粘贴分享链接一键解析, so that 我能把平台内容直接收进图床。

#### Acceptance Criteria

1. WHEN 用户在上传区提交分享链接或分享文案, the system SHALL 调用解析服务并返回标题、作者、媒体地址
2. WHEN 解析服务在 30 秒内未响应, the system SHALL 返回超时错误
3. IF 链接指向的平台为解析服务不支持的平台, the system SHALL 返回明确的不支持提示

### Requirement 3 — 解析结果存入

**User Story:** AS 用户, I want 解析出的视频与图集下载后存入图床, so that 媒体内容进入我的存储与相册。

#### Acceptance Criteria

1. WHEN 用户确认存入且选择目标相册, the system SHALL 下载解析出的视频、图集与封面并存入所选相册
2. WHEN 用户确认存入且选择存为独立图片, the system SHALL 将媒体存为相册外图片
3. WHEN 下载或存储失败, the system SHALL 展示失败项并保留已成功存入项
4. WHEN 存入完成, the system SHALL 在图片列表展示新条目并显示来源平台标记

### Requirement 4 — 解析配置

**User Story:** AS 管理员, I want 配置解析服务地址与访问凭据, so that 解析服务可独立升级与加固。

#### Acceptance Criteria

1. WHEN 管理员配置解析服务地址, the system SHALL 使用该地址调用解析服务
2. WHEN 解析服务启用基本认证, the system SHALL 在调用时携带所配置的凭据
3. WHEN 解析服务地址缺失, the system SHALL 展示解析入口未配置提示
