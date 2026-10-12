# 云端网页导入 需求文档

Feature: cloud-web-import
日期: 2026-10-11
Status: 已定稿（D-1 已确认为方案 B：本地仅存云端返回的链接）

## 引言

后台相册「网页导入」现有流程由本地无头浏览器抓取网页图片（`POST /api/parse/browser`）后选图转存（`POST /api/parse/web-import`）。部分网页存在反爬或直链保护，本地抓取失败率高。本功能引入云端解析通道：浏览器直连云端服务 `r2-down.wo58.cn`（Cloudflare Worker，R2 存储 + D1 元数据）完成解析与处理，由管理员在导入对话框中选择「本地 / 云端」两种模式。

## 术语

- **云端服务**: 部署于 `r2-down.wo58.cn` 的 Cloudflare Worker，提供 parse/submit/status/batches/query/hash/health/process/process-pending 共 9 个端点（既有 API 规格，本功能不改变其语义）
- **密钥**: 云端服务的访问凭证，通过 `?secret=` 查询参数随请求发送，由管理员自行配置
- **本地模式**: 现有 AlbumWebImport 流程（本地无头浏览器抓取 + 既有转存管线）
- **云端模式**: 浏览器直连云端服务的解析与处理流程
- **CORS 预检**: 浏览器对跨域非简单请求发出的 OPTIONS 探测；`Content-Type: application/json` 属非简单请求会触发预检（云端 OPTIONS 404 不通过），本功能请求体改用 `text/plain` 简单请求头规避；全 query 鉴权的 GET 无需预检

## 前置条件（外部依赖）

- **P-1 云端服务 CORS**: 已解决（2026-10-11/12）。用户在 Cloudflare 规则对 `r2-down.wo58.cn` 所有响应注入 `Access-Control-Allow-Origin: *`（含 `https://stb.wo58.cn` 与本地开发源）；`OPTIONS` 仍返回 404，故前端以 `text/plain` 简单请求彻底规避预检，真实云端浏览器直连（parse/submit/status）实测通过。

## 需求

### 需求 1：导入模式选择

**用户故事:** AS 管理员, I want 在网页导入对话框中选择本地或云端模式, so that 我能按网页的可抓取性选择成功率更高的通道。

#### 验收标准

1. WHEN 管理员打开某相册的「网页导入」对话框，THEN 对话框 SHALL 提供「本地 / 云端」模式选择（默认本地模式）。
2. WHEN 管理员切换模式，THEN 系统 SHALL 渲染所选模式对应的导入流程。
3. WHEN 处于本地模式，THEN 系统 SHALL 保持现有本地导入行为与交互完全一致。
4. WHEN 处于云端模式，THEN 系统 SHALL 使用独立的云端导入组件，本地导入逻辑文件的既有代码路径 SHALL 保持原样。

### 需求 2：密钥配置与保管

**用户故事:** AS 管理员, I want 在浏览器中一次性配置云端密钥, so that 后续云端导入无需重复输入且密钥不离开可信链路。

#### 验收标准

1. WHEN 管理员首次进入云端模式且密钥未配置，THEN 系统 SHALL 提示输入密钥。
2. WHEN 管理员保存密钥，THEN 系统 SHALL 仅将密钥写入浏览器 localStorage。
3. WHEN 系统发起任何云端服务请求，THEN 密钥 SHALL 通过 `?secret=` 查询参数仅发送至 `r2-down.wo58.cn`。
4. WHEN 系统调用自有后端接口，THEN 请求 SHALL 不包含云端密钥。
5. IF 密钥为空，THEN 系统 SHALL 阻止发起云端请求并提示配置密钥。

### 需求 3：云端解析

**用户故事:** AS 管理员, I want 用云端通道解析网页图片列表, so that 本地抓取失败的网页也能完成选图。

#### 验收标准

1. WHEN 管理员在云端模式输入网页地址并点击解析，THEN 系统 SHALL 使用原生 fetch 直连云端服务解析端点获取图片列表。
2. WHEN 解析成功，THEN 系统 SHALL 展示图片列表供管理员勾选。
3. IF 云端服务返回 401，THEN 系统 SHALL 提示「云端密钥无效或未配置」并保留已输入的网页地址。
4. IF 云端服务返回 400/422 或空列表，THEN 系统 SHALL 先按第 7 条降级本地解析；IF 本地解析同样失败，THEN 系统 SHALL 展示失败错误说明。
5. IF 浏览器拦截跨域请求或网络不可达，THEN 系统 SHALL 先按第 7 条降级本地解析；IF 本地解析同样失败，THEN 系统 SHALL 提示「无法连接云端服务（检查网络或云端跨域配置）」。
6. WHILE 解析进行中，THEN 系统 SHALL 展示加载状态并禁用重复提交。
7. IF 云端解析因非鉴权原因失败（如目标站反爬导致 403、云端返回空列表），THEN 系统 SHALL 自动降级调用自有后端 `POST /api/parse/browser`（本地无头浏览器）解析并提示「云端解析受限，改用本地浏览器解析」；IF 失败原因为 401 鉴权错误，THEN 系统 SHALL 提示密钥问题且不触发降级。

### 需求 4：选图与提交处理

**用户故事:** AS 管理员, I want 勾选云端解析出的图片并提交处理, so that 图片经云端下载转存后进入我的相册。

#### 验收标准

1. WHEN 解析返回图片列表，THEN 系统 SHALL 显示缩略图、原始尺寸与来源地址供勾选。
2. WHEN 管理员提交勾选结果，THEN 系统 SHALL 调用云端服务提交端点创建处理任务并获得任务标识。
3. IF 未勾选任何图片，THEN 系统 SHALL 提示至少选择一张图片。
4. WHEN 任务创建成功，THEN 系统 SHALL 进入状态轮询阶段。
5. WHEN 云端处理完成，THEN 系统 SHALL 将每个成功项的云端链接（r2_url）与来源地址（original_url）写入本地图片库并关联目标相册，图片文件字节 SHALL 保留在云端存储。

### 需求 5：状态轮询

**用户故事:** AS 管理员, I want 提交后看到处理进度, so that 我能确认任务完成或失败并获知原因。

#### 验收标准

1. WHEN 提交云端任务成功，THEN 系统 SHALL 以 2 秒为间隔轮询任务状态。
2. WHEN 任务进入终态（完成或失败），THEN 系统 SHALL 停止轮询并展示结果。
3. WHEN 轮询连续达到 150 次（约 5 分钟）仍未进入终态，THEN 系统 SHALL 停止轮询并提示「云端处理超时，稍后可在云端查询任务」。
4. IF 轮询请求返回 401，THEN 系统 SHALL 停止轮询并提示密钥错误。
5. WHILE 轮询进行中，THEN 系统 SHALL 展示进度状态并阻止重复提交同一任务。

### 需求 6：错误提示与可恢复性

**用户故事:** AS 管理员, I want 失败时看到明确可操作的中文提示, so that 我能判断是密钥、网络、跨域还是云端处理本身的问题。

#### 验收标准

1. IF 任一云端请求失败，THEN 系统 SHALL 展示中文错误提示并保留已填写的网页地址与勾选状态。
2. WHEN 错误为密钥类（401），THEN 系统 SHALL 提供重新输入密钥的入口。
3. WHEN 错误为网络/跨域类（fetch TypeError），THEN 系统 SHALL 提示检查网络与云端跨域配置。
4. IF 云端处理任务失败，THEN 系统 SHALL 展示云端返回的失败原因并允许重新提交。
5. WHEN 管理员关闭导入对话框，THEN 未完成的轮询 SHALL 停止。

### 需求 7：请求链路约束

**用户故事:** AS 系统, I want 云端密钥与浏览器请求走受控链路, so that 密钥泄露面与超时误报被消除。

#### 验收标准

1. WHEN 云端模式发起任何请求，THEN 系统 SHALL 使用原生 fetch 直连云端服务，请求实现 SHALL 独立于自有后端的 axios 封装（其 Bearer 令牌与 10 秒超时策略作用域仅限自有后端）。
2. WHEN 云端请求携带凭证，THEN 凭证 SHALL 仅发往 `r2-down.wo58.cn`。
3. WHEN 云端服务域名与自有后端域名不同，THEN 系统 SHALL 不通过自有后端代理云端请求。

## 决策记录

### D-1 云端处理结果的入库方式（2026-10-11 已确认：方案 B）

- **已定方案 B**：云端 submit/process 将文件字节存入其 R2，本地仅写入图片记录并引用云端链接（url = r2_url，originUrl = 原始直链），自有存储零副本。
- 云端 CORS：ACAO 由用户在 Cloudflare 规则配置（已完成）；预检由前端 `text/plain` 简单请求策略规避，云端侧 OPTIONS 204 为可选优化、非阻塞。
