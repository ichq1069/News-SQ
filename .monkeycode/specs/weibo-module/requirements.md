# Requirements Document

## Introduction

在现有 XHS All-in-One 后台中启用微博平台，提供微博账号管理、作者主页作品采集、关键词作品采集、笔记链接采集、微博作品浏览与图文/视频发布能力。微博以**独立工作区**形态接入：入口位于平台中心页（`/platform-select`）的微博卡片，点击进入专属工作区（独立侧边栏与页面组，路由前缀 `/platforms/weibo/`），与小红书、抖音工作区分离。API 能力分两层：vendor 集成自参考项目 `ichq1069/WeiboApis`（发布链路与 PC 端采集封装），并叠加本项目原型验证结论——PC 端 ajax 接口配合**访客握手**（`passport.weibo.com/visitor/genvisitor2`）可在无登录态下完成详情、用户信息与热搜获取；内容搜索、主页翻页与发布必须依赖登录 Cookie。仓库 README 所述移动端匿名路径（`m.weibo.cn`）经实测已失效（432 风控与访客墙），设计以 PC 端 ajax 为唯一请求面。

## Glossary

- **访客态**: 通过 `passport.weibo.com/visitor/genvisitor2` 握手获得的匿名访问态（`SUB`/`SUBP` Cookie，域 `.weibo.com`），仅覆盖详情、用户信息、热搜等只读接口
- **微博账号**: 平台账号矩阵中 `platform=weibo` 的记录，凭微博登录 Cookie 鉴权，有效 Cookie 需包含 `SUB`、`XSRF-TOKEN` 字段
- **作品**: 微博博文（图文/视频），映射到现有 `Note` 表（`platform="weibo"`）
- **作者主页采集**: 用户粘贴微博作者主页链接后，按 `since_id` 翻页抓取该作者博文列表并入库
- **关键词采集**: 用户输入关键词调用 PC 端搜索接口，预览后选择性入库
- **笔记链接采集**: 用户粘贴单条微博链接或 ID，抓取详情入库（访客态可完成）
- **内容库**: 现有跨平台笔记存储，通过 `platform` 字段区分微博作品
- **XSRF-TOKEN**: 微博登录 Cookie 中的防伪令牌，PC 端写接口要求以 `x-xsrf-token` 请求头回传
- **WeiboApis**: 参考项目 `ichq1069/WeiboApis`，其发布链路与 PC 端采集代码被 vendor 进本项目后端

## Requirements

### Requirement 1: 微博平台启用与平台中心入口

**User Story:** AS 运营者, I want 在平台中心选择微博进入微博工作区, so that 我能以独立工作区管理微博内容

#### Acceptance Criteria

1. WHEN 用户打开平台中心页（`/platform-select`）, THE 微博平台卡片 SHALL 显示为已启用（Active）状态
2. WHEN 用户点击微博卡片, THE 系统 SHALL 路由到微博工作区首页（路由前缀 `/platforms/weibo/`，使用微博专属侧边栏）
3. WHEN 平台元数据被读取, THE 系统 SHALL 将微博状态标识为已启用（替换 `coming_soon`）
4. WHEN 用户处于微博工作区, THE 侧边栏 SHALL 显示微博专属菜单（账号、主页采集、关键词采集、链接采集、微博作品、发布）
5. IF 用户未配置任何微博账号, THE 采集页面 SHALL 显示账号配置引导

### Requirement 2: 微博账号管理

**User Story:** AS 运营者, I want 通过粘贴登录 Cookie 添加微博账号, so that 采集与发布功能具备有效登录态

#### Acceptance Criteria

1. WHEN 用户提交微博 Cookie 字符串, THE 系统 SHALL 解析并保存为 `platform=weibo` 的平台账号
2. IF 提交的 Cookie 缺少 `SUB` 或 `XSRF-TOKEN` 字段, THE 系统 SHALL 提示用户从已登录的 `weibo.com` 请求中复制完整 Cookie
3. WHEN 系统保存账号, THE 系统 SHALL 调用自身信息接口校验 Cookie 有效性并记录账号昵称与 uid
4. IF Cookie 校验失败, THE 系统 SHALL 拒绝保存并展示具体错误原因
5. WHILE 账号存在, THE 系统 SHALL 按健康检查计划校验 Cookie 状态，瞬时故障（网络/风控/接口抖动）保留原状态并计数，认证失效才标记过期
6. WHEN 账号被标记过期, THE 系统 SHALL 通知用户并允许用户更新 Cookie
7. WHILE 采集入口存在多个微博账号, THE 系统 SHALL 允许用户切换所用账号

### Requirement 3: 作者主页作品采集

**User Story:** AS 运营者, I want 粘贴微博作者主页链接抓取其作品, so that 我能将目标作者的博文批量入库

#### Acceptance Criteria

1. WHEN 用户输入作者主页链接或 uid 并启动采集, THE 系统 SHALL 按分页拉取该作者博文列表（正文、封面、图集、作者、互动统计、发布时间）并支持加载更多
2. WHEN 翻页存在 `since_id` 游标, THE 系统 SHALL 携带游标请求下一页，游标缺失时终止翻页
3. WHEN 作品已在内容库中（按微博作品 ID 判重）, THE 系统 SHALL 跳过该作品并在结果中计数
4. WHEN 作品入库, THE 系统 SHALL 下载图片为本地媒体资产，视频以远程地址记录待按需拉取
5. IF 单张图片下载失败, THE 系统 SHALL 跳过该资产并计数，作品主记录保持入库
6. WHILE 采集任务执行中, THE 页面 SHALL 显示进度（已抓取数、已入库数、跳过数、资产失败数）
7. IF 采集因 Cookie 失效或风控失败（如接口返回 403）, THE 系统 SHALL 展示失败原因且已完成部分保持入库

### Requirement 4: 关键词作品采集

**User Story:** AS 运营者, I want 按关键词搜索微博作品, so that 我能发现目标内容并选择性入库

#### Acceptance Criteria

1. WHEN 用户输入关键词并发起搜索, THE 系统 SHALL 返回微博作品搜索结果列表（正文摘要、封面、作者、互动统计）
2. WHEN 搜索结果分页存在, THE 页面 SHALL 支持加载下一页
3. WHEN 用户在搜索结果中勾选作品并确认入库, THE 系统 SHALL 将所选作品写入内容库（幂等跳过已存在）
4. IF 搜索接口返回空结果且账号为登录态, THE 系统 SHALL 提示可能触发风控并建议稍后重试或更换账号
5. IF 搜索请求失败, THE 系统 SHALL 展示错误原因并保留用户输入的关键词

### Requirement 5: 笔记链接采集

**User Story:** AS 运营者, I want 粘贴单条微博链接抓取详情入库, so that 我能快速收藏指定微博

#### Acceptance Criteria

1. WHEN 用户粘贴微博链接（`weibo.com/{uid}/{mblogid}` 或 `m.weibo.cn/detail/{id}` 形态）或纯数字 ID, THE 系统 SHALL 解析出作品 ID 并抓取详情
2. WHEN 账号未登录或 Cookie 失效, THE 系统 SHALL 以访客态完成详情抓取
3. WHEN 详情包含图片, THE 系统 SHALL 采集各尺寸直链中最高清可用的版本下载为本地资产
4. WHEN 详情包含视频, THE 系统 SHALL 记录视频直链并支持按需下载（下载请求携带微博 Referer）
5. IF 作品 ID 无法解析或接口返回不存在, THE 系统 SHALL 展示错误原因

### Requirement 6: 微博作品浏览

**User Story:** AS 运营者, I want 在微博工作区浏览已入库的微博作品, so that 我能查看和管理采集到的微博内容

#### Acceptance Criteria

1. WHEN 用户在微博工作区打开微博作品页, THE 页面 SHALL 仅列出 `platform=weibo` 的作品
2. WHEN 作品卡片展示, THE 系统 SHALL 显示封面、正文摘要、作者、互动统计与跳转原作品链接
3. IF 作品为图集类型, THE 卡片 SHALL 展示已入库的本地图片资产
4. WHEN 作品为视频, THE 卡片 SHALL 提供视频播放或按需下载入口

### Requirement 7: 图文发布

**User Story:** AS 运营者, I want 通过系统发布图文微博, so that 我能统一管理多平台内容分发

#### Acceptance Criteria

1. WHEN 用户创建图文发布任务（正文、最多 15 张图片、话题、可见范围）, THE 系统 SHALL 逐张上传图片至微博图床并获取图片标识后提交发布
2. WHEN 用户配置话题, THE 系统 SHALL 将话题追加为 `#话题#` 形态拼入正文
3. WHEN 用户配置可见范围（公开/仅自己/粉丝可见）, THE 系统 SHALL 按对应参数提交
4. IF 任一图片上传失败, THE 系统 SHALL 终止发布并展示失败原因
5. WHEN 发布成功, THE 系统 SHALL 记录任务结果与返回的作品 ID
6. IF Cookie 失效或 XSRF 校验失败, THE 系统 SHALL 展示认证错误并提示更新账号 Cookie

### Requirement 8: 视频发布

**User Story:** AS 运营者, I want 通过系统发布视频微博, so that 我能完成视频内容分发

#### Acceptance Criteria

1. WHEN 用户创建视频发布任务（正文、视频文件、可见范围）, THE 系统 SHALL 依次执行初始化、上传、校验、转码轮询四步后提交发布
2. WHILE 转码轮询进行中, THE 任务状态 SHALL 显示处理中，轮询间隔 2 秒且存在轮询上限
3. IF 微博返回需要身份认证（`user need identity authentication`）, THE 系统 SHALL 将任务标记为失败并提示用户在微博完成认证后重试
4. IF 轮询超时, THE 系统 SHALL 将任务标记为超时失败并保留已完成的上传步骤信息
5. WHEN 发布成功, THE 系统 SHALL 记录任务结果与返回的作品 ID

### Requirement 9: 媒体资产与防盗链处理

**User Story:** AS 运营者, I want 采集的微博媒体可稳定下载与复用, so that 资产进入统一云存与推送链路

#### Acceptance Criteria

1. WHEN 下载微博图片或视频直链, THE 系统 SHALL 携带微博站点 Referer 请求头
2. WHEN 采集图片直链, THE 系统 SHALL 优先取 `pic_infos` 中 `original`/`largest` 尺寸，缺失时逐级回退
3. WHEN 资产完成下载, THE 系统 SHALL 接入现有云存标记、STB 推送与回收站链路
4. IF 直链返回 403, THE 系统 SHALL 记录失败并支持通过刷新详情重取新链接
