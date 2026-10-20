# Requirements Document

## Introduction

在现有 XHS All-in-One 后台中启用抖音平台，提供抖音账号管理、作者主页作品采集、关键词作品采集与抖音作品浏览能力。抖音以**独立工作区**形态接入：入口位于现有平台中心页（`/platform-select` 的平台卡片，即侧边栏 Logo 进入的「选择平台工作区」页），点击抖音卡片进入专属工作区（独立侧边栏与页面组，路由前缀 `/platforms/douyin/`），与小红书工作区完全分离；后续跨平台融合中心另行规划。抖音 API 能力以 vendor 方式集成自参考项目 `ichq1069/DouYin_Spider`（`dy_apis/douyin_api.py` 全量封装，纯 Python 签名，Cookie 鉴权），复用现有 `platform` 抽象（`core/platforms.py` 中抖音当前为 `coming_soon`）。首批范围不含评论采集、直播监听、私信与发布。

## Glossary

- **抖音账号**: 平台账号矩阵中 `platform=douyin` 的记录，凭抖音登录 Cookie 鉴权，有效 Cookie 需包含 `UIFID` 字段
- **作品**: 抖音视频或图集（图文/视频作品），映射到现有 `Note` 表（`platform="douyin"`）
- **作者主页采集**: 用户粘贴抖音作者主页链接后抓取该作者作品列表并入库
- **关键词采集**: 用户输入关键词搜索抖音作品，预览后选择性入库
- **内容库**: 现有跨平台笔记存储，通过 `platform` 字段区分抖音作品
- **扫码登录**: 用户用抖音 App 扫描系统展示的二维码完成登录并换取 Cookie
- **验证码登录**: 用户提交手机号获取短信验证码，校验通过后换取登录态
- **DouYin_Spider**: 参考项目 `ichq1069/DouYin_Spider`，其抖音 API 与签名代码被 vendor 进本项目后端

## Requirements

### Requirement 1: 抖音平台启用与平台中心入口

**User Story:** AS 运营者, I want 在平台中心选择抖音进入抖音工作区, so that 我能以独立工作区管理抖音内容

#### Acceptance Criteria

1. WHEN 用户打开平台中心页（`/platform-select`）, THE 抖音平台卡片 SHALL 显示为已启用（Active）状态
2. WHEN 用户点击抖音卡片, THE 系统 SHALL 路由到抖音工作区首页（路由前缀 `/platforms/douyin/`，使用抖音专属侧边栏）
3. WHEN 平台元数据被读取, THE 系统 SHALL 将抖音状态标识为已启用（替换 `coming_soon`）
4. WHEN 用户处于抖音工作区, THE 侧边栏 SHALL 显示抖音专属菜单（账号、主页采集、关键词采集、抖音作品）
5. IF 用户未配置任何抖音账号, THE 抖音采集页面 SHALL 显示账号配置引导

### Requirement 2: 抖音账号管理

**User Story:** AS 运营者, I want 通过 Cookie、扫码或手机验证码三种方式添加抖音账号, so that 采集功能具备有效登录态

#### Acceptance Criteria

1. WHEN 用户提交抖音 Cookie 字符串, THE 系统 SHALL 将其保存为 `platform=douyin` 的平台账号
2. IF 提交的 Cookie 缺少 `UIFID` 字段, THE 系统 SHALL 提示用户重新从已登录的 `www.douyin.com` 请求中复制完整 Cookie
3. WHEN 用户发起扫码登录, THE 系统 SHALL 展示登录二维码并轮询扫码结果，成功后自动保存登录态
4. IF 二维码过期, THE 系统 SHALL 提示并允许用户刷新二维码
5. WHEN 用户发起手机验证码登录, THE 系统 SHALL 支持发送验证码与提交验证码两步操作，成功后保存登录态
6. IF 验证码校验失败或次数超限, THE 系统 SHALL 展示具体错误原因
7. WHILE 采集入口存在多个抖音账号, THE 系统 SHALL 允许用户切换所用账号
8. WHEN 采集请求返回风控拦截或登录态失效错误（如 `Uifid Not Found`）, THE 系统 SHALL 将错误信息展示在任务结果或账号状态中

### Requirement 3: 作者主页作品采集

**User Story:** AS 运营者, I want 粘贴抖音作者主页链接抓取其作品, so that 我能将目标作者的作品批量入库

#### Acceptance Criteria

1. WHEN 用户输入作者主页链接并启动采集, THE 系统 SHALL 按分页拉取该作者作品列表（封面、标题、作者、类型、互动统计、作品链接）并支持加载更多
2. WHEN 作品已在内容库中（按抖音作品 ID 判重）, THE 系统 SHALL 跳过该作品并在结果中计数
3. WHEN 作品入库, THE 系统 SHALL 将封面与图集图片下载为本地媒体资产，视频以远程地址记录待按需拉取
4. IF 单张图片下载失败, THE 系统 SHALL 跳过该资产并计数，作品主记录保持入库
5. WHILE 采集任务执行中, THE 页面 SHALL 显示进度（已抓取数、已入库数、跳过数、资产失败数）
6. IF 采集因 Cookie 失效或风控失败, THE 系统 SHALL 展示失败原因且已完成部分保持入库
7. WHEN 采集完成, THE 系统 SHALL 提供跳转到内容库查看该作者作品的入口

### Requirement 4: 关键词作品采集

**User Story:** AS 运营者, I want 按关键词搜索抖音作品, so that 我能发现目标内容并选择性入库

#### Acceptance Criteria

1. WHEN 用户输入关键词并发起搜索, THE 系统 SHALL 返回抖音作品搜索结果列表（封面、标题、作者、互动统计、作品类型）
2. WHEN 用户在搜索结果中勾选作品并确认入库, THE 系统 SHALL 将所选作品写入内容库（幂等跳过已存在）
3. IF 搜索请求失败, THE 系统 SHALL 展示错误原因并保留用户输入的关键词
4. WHILE 搜索结果分页存在, THE 页面 SHALL 支持加载下一页

### Requirement 5: 抖音工作区作品浏览

**User Story:** AS 运营者, I want 在抖音工作区浏览已入库的抖音作品, so that 我能查看和管理采集到的抖音内容

#### Acceptance Criteria

1. WHEN 用户在抖音工作区打开抖音作品页, THE 页面 SHALL 仅列出 `platform=douyin` 的作品
2. WHEN 抖音作品卡片展示, THE 系统 SHALL 显示封面、标题、作者、互动统计与跳转原作品链接
3. IF 抖音作品为图集类型, THE 卡片 SHALL 展示已入库的本地图片资产
4. IF 抖音作品为视频类型且远程地址失效, THE 系统 SHALL 提供按需重新解析播放地址的能力并可播放
