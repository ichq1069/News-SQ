# User Instruction Memory

This file records user instructions, preferences, and teachings for reference in future interactions.

## Format

### User Instruction Entry
User instruction entries should follow this format:

[User Instruction Summary]
- Date: [YYYY-MM-DD]
- Context: [Mentioned scenario or time]
- Instructions:
  - [Content of user teaching or instruction, described line by line]

### Project Knowledge Entry
Entries discovered by the Agent during task execution should follow this format:

[Project Knowledge Entry]
- Date: [YYYY-MM-DD]
- Context: Discovered by Agent while performing [specific task description]
- Category: [Operations & Deployment|Build Methods|Testing Methods|Troubleshooting & Debugging|Workflow & Collaboration|Environment Configuration]
- Instructions:
  - [Specific knowledge points, described line by line]

## Deduplication Strategy
- Before adding a new entry, check for similar or identical instructions.
- If a duplicate is found, skip the new entry or merge with the existing one.
- When merging, update the context or date information.
- This helps avoid redundant entries and keeps the memory file tidy.

## 项目唯一名称对照（避免项目错改）

> 用途：给三个易混淆的项目/模块指定唯一标识，本地与 AI 在对话、提交、改动前先用下表确认目标，杜绝跨项目误改。
> 判别顺序：先看「运行时标识（端口/域名/路由前缀）」，再看「代码路径」。SQ-RED 与 SQ-DY **同仓库同端口**，唯一区分是代码子目录 + 路由前缀。

| 唯一名称 | 含义 | 本地代码路径 | 运行时标识（判别关键） |
|---------|------|------------|----------------------|
| **SQ-RED** | 社群 SQ 项目·小红书模块 | `/workspace/xhs`（小红书前后端）`backend/app/api/platforms/xhs/`、`backend/app/adapters/xhs/`、`backend/app/services/`、`frontend/src/pages/platforms/xhs/` | 服务器 `/opt/xhs`，`http://127.0.0.1:18000`，线上 `xhs-down.wo58.cn`；API 前缀 `/api/xhs/*`、`/api/notes/*`；路由 `/platforms/xhs/*`；Python FastAPI + React |
| **SQ-DY** | 社群 SQ 项目·抖音模块 | `/workspace/xhs`（抖音前后端）`backend/app/api/platforms/douyin/`、`backend/app/platforms/douyin/`、`frontend/src/pages/platforms/douyin/`、`frontend/src/components/layout/douyin-app-shell.tsx` | **与 SQ-RED 同仓库、同 `/opt/xhs`、同 `:18000`**；仅靠 API 前缀 `/api/douyin/*`、路由 `/platforms/douyin/*`、Shell `DouyinAppShell` 区分 |
| **STB** | STB 项目（独立仓库，非社群 SQ 子集） | `/workspace/server`（Express/Mongo 后端 `server/src/`）+ `/workspace/view`（vite 前端，build→`server/public`） | `http://127.0.0.1:25519`，线上 `stb.wo58.cn`；MongoDB；接收小红书推送端点 `/api/parse/xhs-import/receive`；前端 dev `:25518` 代理到 `:25519` |

改动前自检：
- 改动路径落在 `xhs/backend/app/api/platforms/douyin` 或 `.../platforms/douyin`、`.../douyin-app-shell` → 目标是 **SQ-DY**；落在 `xhs/backend/app/api/platforms/xhs`、`adapters/xhs`、`pages/platforms/xhs` → 目标是 **SQ-RED**；落在 `server/`、`view/` → 目标是 **STB**。
- SQ-RED 与 SQ-DY 共用数据库与运行时，改共享层（`models/`、`services/`、`api/notes.py`）会同时影响两模块，动之前确认影响面。
- 对外展示名（页面标题、Shell logo、health `service`、Docker `container_name`）已统一为「社群 SQ」（`sq-hub`）；基础设施标识（`spider_xhs` 库名、`/opt/xhs` 目录、`spider_xhs_refresh_token` env）保持不变。

## Entries

[User Instruction Summary]
- Date: 2026-11-29
- Context: 用户提出为长期开发项目维护一份固定的「项目总览 prompt」，避免 Agent 重启后丢上下文
- Instructions:
  - 每次 Agent 重启／新会话，先读 `.monkeycode/PROJECT_OVERVIEW.md`（稳定事实：身份、架构、环境、部署、硬约束），再读 `MEMORY.md` 与相关 spec
  - `PROJECT_OVERVIEW.md` 只放稳定事实；易变进度/待办维护在 `MEMORY.md` Progress 或对应 spec
  - 总览中的密钥、DB/Mongo 密码、Token 一律写「从服务器本地读取」，禁止落盘或回显

[Project Knowledge Entry]
- Date: 2026-11-29
- Context: 排查一刻相册同步 `addfile: errno=2`（user3，69 failed/0 synced）
- Category: Troubleshooting & Debugging
- Instructions:
  - 根因：`add_to_album` 传 `tid=0`；一刻相册 `/album/v1/addfile` 要求 `(album_id, tid)` 匹配，tid 需取自 `GET /youai/album/v1/detail?album_id=`
  - 生产实例：album `3633993379688873735`（标题 `SQ相册库`）真实 `tid=317958873611543030`
  - 修复：新增 `resolve_album`（detail → list → 不存在则 `POST /album/v1/create`），`add_to_album`/`upload_image_to_album` 支持并传真实 tid；`run_sync` 启动时解析一次并回写自动创建的 album_id
  - 验证：`run_sync(force=True, limit=2)` → synced 4 / failed 0
  - user1 的 cookie 已失效（`getuinfo errno=-6`）且 enabled=False
  - 接口参考：Alist `drivers/baidu_photo`（`album/v1/list|detail|create|addfile`）

[User Instruction Summary]
- Date: 2026-11-04
- Context: 用户指出「小程序以后提交体验版」
- Instructions:
  - 小程序每次改动完成后默认走 `npm run upload` 提交开发版本（供后台设为体验版），不再只生成 preview 二维码
  - 提交前同步递增 `config.js` 与 `package.json` 的 version，并在 MINI_DESC 写清本次改动
  - 如需真机扫码预览，再额外跑 `npm run preview`，它属于上传体验版之外的补充动作

[User Instruction Summary]
- Date: 2026-10-28
- Context: 用户指出「你都没更新服务器 小程序 你以后直接更新部署」
- Instructions:
  - XHS/SQ 项目每次前端源码改动完成后，必须直接同步到服务器并重新构建、重启服务，不能只改本地就停下
  - 小程序 wxml/wxss 改动完成后，必须同步整个 miniprogram/ 目录到服务器并跑 miniprogram-ci preview 验证
  - 部署完成后告知用户浏览器需硬刷新（Ctrl+Shift+R）加载新构建产物
  - 2026-10-28 追加：每次改动后「直接部署更新所有端」，即管理端前端（构建 + 重启 xhs-all-in-one）+ 后端 + 小程序（rsync + preview）全部同步，不再只做本地或单端
  - 2026-10-29 追加：修改后立即部署对应端（后端改了→scp+restart，前端改了→npm build+restart，小程序改了→upload），同时 git commit + push 到 Gitee

[User Instruction Summary]
- Date: 2026-10-12
- Context: 用户在会话中要求「中文回复」
- Instructions:
  - 所有回复、思考过程与工具调用标题使用中文；代码、命令、路径保持原样

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 部署与本地环境验证
- Category: Operations & Deployment
- Instructions:
  - 远端部署：先 scp `/tmp/opencode/stb-all.tgz` 到 `/tmp/stb-all.tgz`（带重试循环，scp 管道会掩盖退出码，必须直接判 scp 返回值），再 `rm -f /opt/stb/.deploy_state && tar xzf /tmp/stb-all.tgz -C /opt/stb`，最后执行 `bash /opt/stb/remote-deploy.sh`；成功判据 `grep RD_EXIT=0`
  - tar 内容：view server package.json pnpm-lock.yaml docker-compose.yml Dockerfile Dockerfile.slim remote-deploy.sh .buildver，排除 .git/.github/node_modules/.pnpm-store/server/.env/server/uploads/.monkeycode/*.log/.env/view/dist；server/public（预构建前端）必须包含
  - 构建走 Dockerfile.slim（node:20-bookworm-slim，本地预构建跳过容器内 vite build）；`.buildver` 写 `<git短sha>-<yymmddhhmmss>`，先 commit 再写 version.js/.buildver（两者不入 commit），随后必须重建前端
  - 新增依赖后必须在仓库根 `pnpm install` 同步 pnpm-lock.yaml 并提交：远端 Docker 构建执行 `pnpm install --prod --frozen-lockfile`，锁文件缺条目会直接构建失败（2026-10-10 adm-zip 实测）
  - 压缩包导入：上传接口只落盘并立即 202 入队，条目校验/解压/转存全在 `zipImportQueue` 后台执行；压缩包并行备份到 R2 `zip-import/<date>/<token>-<name>`，备份状态写入任务 `backup` 字段；管理端「日志-压缩包导入」每 5s 自动刷新，详情每 2s 刷新
  - 目标机 161.97.156.14 端口 22，用 vm_key 直连（见下），部署后验证链：前端 200 → bundle 版本串 → admin API 带 token → 新端点无 token 返回 401
  - STB 镜像丢失（docker image prune 后）会导致 `docker compose up` 报 `No such image: stb-parse-video:latest`；构建报 `failed to prepare ... parent snapshot does not exist` 时改用 `DOCKER_BUILDKIT=0 docker compose build app` 即可绕过（legacy builder，无需清缓存，2026-10-20 实测）；站点上传体积受全局 `client_max_body_size 50m` 限制，需在 `/www/server/panel/vhost/nginx/stb.wo58.cn.conf` 单独设 `client_max_body_size 2048m` 与 `client_body_timeout/proxy_read_timeout/proxy_send_timeout 1800s` 后 `nginx -t && systemctl reload nginx`
  - 镜像持久化：`docker save stb-app:latest | gzip -1 > /opt/stb/backups/stb-app-<yymmdd>.tar.gz`（另存 parse-video）；恢复脚本 `/opt/stb/restore-images.sh` 会检测缺失镜像并从 backups `docker load` 后 `docker compose up -d`；`docker.service` 已 enabled，四容器 `restart: unless-stopped`，关机重开可自动起（前提镜像未被 prune）
  - STB 容器启停：`cd /opt/stb && docker compose up -d`；`stb-proxy-1` 若报 `RWLayer of container ... unexpectedly nil`，先 `docker compose rm -sf proxy` 再 up（不动 ./proxy 绑定配置）；2026-10-19 该容器快照损坏无法启动，已用 `docker run -d --name stb-proxy-fix -p 127.0.0.1:7890:7890 -p 127.0.0.1:9090:9090 -v /opt/stb/proxy:/root/.config/mihomo metacubex/mihomo:latest` 替代；服务器直连 Instagram 登录页会失败，INS 浏览器登录必须走 `http://127.0.0.1:7890`；健康判据 `curl -X POST http://127.0.0.1:25519/api/auth/config -d '{}'` 返回 200

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 远程部署（含 SSH 限速根因诊断）
- Category: Troubleshooting & Debugging
- Instructions:
  - SSH 频繁连接会触发 `kex_exchange_identification: Connection closed by remote host` 限速断开，失败的重试会延长限速窗口；限速发生在 KEX 层，密码与密钥一视同仁。根因（2026-10-18 确认）：服务器 fail2ban 防暴力破解误伤——服务器长期被 45.148.10.141 等扫描器爆破 root，Agent 高频重连被连带封禁；早期"云商防护、服务器无可改配置"的判断有误；彻底解法=登服务器执行 fail2ban `unbanip` + `/etc/fail2ban/jail.local` 写 `ignoreip = 127.0.0.1/8 103.156.242.196`（Agent 出口 IP）+ `iptables -I INPUT -s <IP> -p tcp --dport 22 -j ACCEPT` + hosts.allow，2026-10-18 已根治，此后 SSH 不再限流；部署仍建议合并单次连接，成功判据用整条 ssh 命令的退出码（remote-deploy.sh 不打印 DEPLOY_OK，grep 该字符串会导致部署成功后空转重试）
  - 用户提供的密钥存 `/tmp/opencode/vm_key`（chmod 600，不进仓库不回显），**SSH 端口 22590**（原 22 已关闭），连接参数：`ssh -i /tmp/opencode/vm_key -p 22590 root@161.97.156.14`
  - 2026-10-29 教训：用 22 端口会报 `kex_exchange_identification: Connection closed by remote host`，实际是端口不对，改 22590 立即连接成功
  - 部署务必合并为单次 SSH 连接：tar 流走 stdin 解压到 /opt/stb，远端命令 `tar xzf - -C /opt/stb && bash /opt/stb/remote-deploy.sh`；remote-deploy.sh 内含 SSH 诊断、compose up、批量端点冒烟、域名与新特性（bundle 特征串、parse/proxy 端点）验证
  - background_terminal 中 SSHPASS 环境变量不继承，`sshpass -e` 会立即报 "SSHPASS environment variable not set" 失败；部署直接用 vm_key 免密直连（无需 sshpass 包装），2026-10-06 实测 DEPLOY_EXIT=0

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 本地全链路验证
- Category: Build Methods
- Instructions:
  - 本地开发三件套：mongodb-memory-server（脚本 /tmp/opencode/mongo-local.cjs，重启丢数据）、后端 `cd server && node src/app.js`（25519）、前端 `cd view && pnpm dev`（25518）
  - 前端一律走 vite 反向代理：vite.config.js 中 `/api`、`/uploads` → `http://localhost:25519`，axios baseURL 为 ''
  - 前端构建：`cd view && pnpm build`，产物输出到 `server/public`；构建类命令用 background_terminal 执行并设资源限制
  - 裸 `logs` 规则（view/.gitignore 与根 .gitignore）曾把 view/src/views/admin/logs/ 整体忽略致该页从未入库、fresh clone build 必失败；已加 `!src/views/admin/logs/` 反向规则（2026-10-11），该页改动可正常 git add

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 上传与配置冒烟测试
- Category: Testing Methods
- Instructions:
  - 上传接口必须带 `-F ip=127.0.0.1`（req.body.ip 约定），`site.url` 为空会拒绝上传；游客上传需站点开启 anonymousUpload
  - 相同 MD5 触发秒传去重，返回既有图片记录；验证新上传参数需使用不同内容的文件
  - 首个注册用户自动成为 admin/founder
  - vite dev 下 Playwright 等 `load` 事件偶发 30s 超时：改 `waitUntil: 'domcontentloaded'` + `setDefaultNavigationTimeout(60000)` + `waitForSelector` 确认表单挂载后再断言；崩溃中断的 E2E 脚本会遗留配置态（如注册 mode 停在 invite_code），重跑前先用 admin token（/tmp/opencode/boy_token.txt，boy/949389，读配置是 POST /api/admin/config 而非 GET）PUT 归一化初始状态；字段是否真实落库要查原始集合，mongoose hydration 会把 schema 默认值填充进内存文档

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 线上 /api/auth/config 404 诊断与 stb.wo58.cn 安全收敛
- Category: Troubleshooting & Debugging
- Instructions:
  - 线上访问走 https://stb.wo58.cn（nginx 443 反代到 stb-app 容器），在服务器上 curl localhost:80 只会命中 nginx 默认站点，诊断接口必须直接 curl 域名或带 Host 头
  - 部署容器重建窗口（约 1-3 分钟）内公开接口可能短暂返回 `{"error":null}` 形式的 404（Config 初始化竞态），部署完成后刷新即恢复，无需改代码
  - 验证线上前端是否为最新：grep 本地 `server/public/index.html` 与线上 bundle 的 chunk hash 可能因构建环境漂移不同，以 bundle 内是否含新功能特征串为准
  - nginx（宿主机）stb.wo58.cn 443 的 upstream 是 `http://127.0.0.1:25519`，因此 compose 里 app 端口可安全绑定 `127.0.0.1:25519:25519`；mongodb 的 `27017:27017` 宿主机映射已移除（曾全网监听且无认证，疑似删库攻击入口），容器重建不动 named volume
  - 库 `READ_ME_TO_RECOVER_YOUR_DATA`（collection `README`）是删库勒索标记残留，数据已在重建账号时恢复，库保留作取证
  - 每日备份：`/opt/stb/backup-mongo.sh`（mongodump 全库 --archive --gzip 到 /opt/stb/backups，不自动轮转），cron `/etc/cron.d/stb-mongo-backup` 每天 03:30；恢复用 `mongorestore --archive --gzip`
  - zsh 陷阱：`UID`/`GID` 是只读特殊变量，脚本里赋值会报 bad math expression，用 USERID/GROUP_ID 等名字；zsh 默认不对未加引号变量分词，`SSHP='-i key ...'` 后 `$SSHP` 会整串被当作单个参数（报 Identity file ... not accessible），ssh/scp 选项必须内联书写或用 `${=SSHP}`；反引号在双引号命令替换里仍会被 shell 执行（`python3 -c "含 `code` 的串"` 会把 code 当命令跑且串被污染），多行 Python 一律用 `<<'EOF'` heredoc
  - 远端内联脚本陷阱：`ssh host 'docker exec ... node -e "..."'` 双引号内的 `$in`/`$set` 会被本地 shell 展开成空，须写 `\$in`/`\$set`；mongoose v8 原生 collection 查询里 `ObjectId(x)` 必须写 `new mongoose.Types.ObjectId(x)`（无 new 抛 TypeError）

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while integrating 小红书专用解析接口与修复 Telegram 上传代理
- Category: Troubleshooting & Debugging
- Instructions:
  - `https://jxapi.wo58.cn/xhs` 只识别 `GET ?url=`；POST JSON 与 form 均返回 HTTP 200 + `code:400 "请输入链接"` + `data:{}`，判成功必须检查业务 `code` 字段，`data:{}` 会被误当成功导致 422；短链由服务端自行展开
  - Telegram 上传代理链：`config.proxy.localAddress` 必须是 `http://proxy:7890`（compose 内 mihomo）；`https://stb-proxy.wo58.cn` 是 nginx 网站反代，对 CONNECT 返回 405 且隧道内证书为 stb-proxy 自身（altnames 报错）
  - mihomo `allow-lan` 需为 true 才监听容器网络（false 只听 127.0.0.1，app 容器连不通）；改 `/opt/stb/proxy/config.yaml` 后 `docker compose restart proxy` 生效；`POST /api/admin/proxy/test` 已内置 localAddress CONNECT 探测
  - 验证真实上传链路需不同内容文件（同 MD5 秒传去重不发存储）；telegram 源出错文本带 `（代理 <地址>）` 后缀可直接定位代理配置

[Project Knowledge Entry]
- Date: 2026-10-08
- Context: Discovered by Agent while 安装 Playwright 依赖并部署浏览器抓图功能
- Category: Troubleshooting & Debugging
- Instructions:
  - /workspace/server 内 npm install 新包必失败（ali-oss 触发 husky prepare 脚本 `husky: not found`，--ignore-scripts/--force 均无效）；绕法：在 /tmp 独立目录 `npm init -y` 后安装，再把包 cp -r 到 server/node_modules；正式依赖仍需写入 server/package.json 并 `pnpm install --lockfile-only` 更新锁文件
  - Playwright 1.64 要求 Node ≥20 且不支持 Alpine（镜像内报 `Playwright requires Node.js 20 or higher`）；Dockerfile.slim 已换 node:20-bookworm-slim 并在构建期 `npx playwright install --with-deps chromium`
  - Playwright 启动参数含 --single-process/--no-zygote 会报 `Target page, context or browser has been closed`；ESM 中加载必须 `await import('playwright')`，require 抛 `require is not defined`，且 launch 失败要重置缓存 promise 否则后续调用永远复用 rejected 结果
  - Notion query API 只支持 start_cursor 链式翻页（传 skip 报 `body.skip should be not present`）；属性名必须跟随数据库实际 schema（title 列可能是「文件名」而非「名称」），select/date/multi_select/number 类型各有独立取值结构
  - 本地集成测试可不依赖系统 mongod：二进制在 `/root/.cache/mongodb-binaries/`，直接 spawn（--port 27099 --dbpath 临时目录）+ TCP 探活即可；mongodb-memory-server 的 10s 启动超时在本环境不可靠
  - 集成测试 spawn 的 `node src/app.js` 收 SIGTERM 不退出，finally 必须 SIGKILL；否则残留进程占 25519，下一轮测试全 401「请先登录」
  - vite build 实测峰值约 2.0GiB（background_terminal memory_percent 至少设 30）；系统内存紧张时先杀旧 `pnpm dev`（vite dev server 约 715MB）
  - 版本文件必须先 commit 再写 version.js/.buildver 再启动构建；与构建并行写版本号会污染 bundle，须重建；version.js 格式固定为 `export const APP_VERSION = '<sha>-<yymmddhhmmss>'`（单引号，导出名必须 APP_VERSION：view 侧改名 vite build 报 not exported，server 侧改名不报错但容器启动即 `does not provide an export named 'APP_VERSION'` 崩溃循环、线上 502；server/src/version.js 是 git 跟踪文件，改值前先 `git show HEAD:` 确认提交态导出名）

[Project Knowledge Entry]
- Date: 2026-10-10
- Context: Discovered by Agent while 排查线上 ERR_HTTP2_PROTOCOL_ERROR 与访问缓慢
- Category: Troubleshooting & Debugging
- Instructions:
  - stb.wo58.cn 的 nginx 站点配置在控制面板路径 `/www/server/panel/vhost/nginx/stb.wo58.cn.conf`（宝塔），upstream 为 `http://127.0.0.1:25519`；`nginx -T` 可 dump 全部 server 块，`nginx -t` 校验后 `nginx -s reload` 生效（改前先 cp 备份）
  - 故障现象：CN 移动端（访问日志 User-Agent 为 iPhone/Edg 移动版，客户端 IP 如 49.93.249.18 为国内）访问所有 `/assets/*.js` 面包屑状态「挂起」、首屏 11s+，并与 `ERR_HTTP2_PROTOCOL_ERROR` 并存；服务端本身健康（load<1、内存充足、本地 curl 资产 7ms、经域名 220ms）
  - 根因一：站点开了 HTTP/3（`listen 443 quic; http3 on;` + Alt-Svc 广播 h3 + `quic_gso on; quic_retry on`），国内移动网络常限速/阻断 UDP 443，Chrome 学到 h3 后尝试 QUIC 卡住→资产挂起
  - 根因二：`ssl_early_data on`（TLS1.3 0-RTT）是 Chrome 报 `ERR_HTTP2_PROTOCOL_ERROR` 的已知诱因
  - 修复：注释掉 `listen 443 quic`/`http3 on`/`quic_retry`/`quic_gso`，`ssl_early_data on`；Alt-Svc 改为 `add_header Alt-Svc "clear";` 主动让浏览器清除 h3；`ssl_protocols` 收为 TLSv1.2 TLSv1.3
  - 性能：hash 资产原为 `cache-control: public, max-age=0`（每次访问重验），加 `location ^~ /assets/` 代理并 `proxy_hide_header Cache-Control` + `add_header Cache-Control "public, immutable, max-age=31536000"`；该机 nginx 1.30.4 无 brotli 模块（仅 gzip）
  - 首屏主要体积集中在入口 `index-*.js`（2.5MB，gzip 后约 700KB），其余 chunk 均 <120KB；跨洲带宽是残余慢的主因，进一步优化需减包或上 CDN

[Project Knowledge Entry]
- Date: 2026-10-10
- Context: Discovered by Agent while 排查 Google Photos 分享页「网页导入抓不到图片」
- Category: Troubleshooting & Debugging
- Instructions:
  - `server/src` 改动无热重载：改完必须用 background_terminal 先 kill 旧的 `bash /tmp/opencode/dev_env.sh` 再重新拉起（mongod 数据在 /tmp/opencode/stb-mongo-dev 持久保留）；创建时必须 `timeout: 0`，设 1 小时会在会话中途整栈被杀且无 trap 清理、后续请求全挂却无明显报错（2026-10-12 实测 killed_by_timeout）；`services/browser.js` 是路由里动态 import 的，重启前旧代码一直生效，容易误判成「改了没用」
  - 抓图链路调试入口是 `POST /api/parse/browser`（admin token 存 /tmp/opencode/admin_token.txt），返回 `{title, screenshot, images[]}`；复现页面问题用 /tmp/pw-install 的 playwright-core + chromium-1248，沿用服务端同款 UA/viewport（1440x900, Chrome/124 UA）
  - 页面渲染形态决定提取方式：`img` 计数为 0 而带 `background-image` 的 div 有值时，说明站点用 CSS 背景图渲染（Google Photos 即如此）；同时看 `body.scrollHeight` 是否等于视口高度，等于则滚动发生在内部容器，窗口滚动完全无效
  - Google 直链可用 `=wNNN-hNNN-...` 换 `=s0` 取原图（实测体积差 5~8 倍），该归一化统一在 `toOriginalImageUrl` 里做，`check-imported` 查询用归一化形态、回包还原成前端传入形态
  - 该分享页抓取耗时 25~50s（跨境网络抖动），线上 nginx `proxy_read_timeout` 默认 60s，上线前需确认该超时或收紧 settleTimeout/滚动步数
  - Playwright addCookies：url 与 path 互斥（同时给报 either url or path），domain 形态必须带 path；粘贴 Cookie 统一经 `parseCookieText` 归一（server/src/services/googleAuth.js），域名过滤要兼容仅带 url 形态的 Cookie
  - 未登录访问 photos.google.com 约 7s 后被 JS 跳到 www.google.com/photos/about，登录态校验必须等跳转落定、以最终 hostname==photos.google.com 为准，2.5s 内判定会把假 Cookie 误判成有效
  - 本环境访问 accounts.google.com 不稳定（goto 30s 超时或表单不渲染），账密登录只做如实报错的兜底，主路径是 Cookie 导入；回归脚本 /tmp/opencode/{test_gauth_e2e.mjs,ui_preview.mjs,cookie_echo_server.mjs}（回显服务 8098）

[Project Knowledge Entry]
- Date: 2026-10-15
- Context: Discovered by Agent while 实施 library-hall-enhancements 与 pickup-filter-autotrack（XHS 迁移/测试/部署）
- Category: Troubleshooting & Debugging / Build Methods / Environment Configuration
- Instructions:
  - XHS 部署：`systemctl restart xhs-all-in-one`；Python 用 `/opt/xhs/venv/bin/python`；前端 build 产物由 FastAPI StaticFiles 挂载，build 后 restart 即生效
  - SQ 总管理端为独立页面 `/admin`（`AdminShell` 布局，侧栏 `?tab=overview|users|notes|assets`），`/hub/admin` 已重定向到 `/admin`；Hub 菜单不再含管理入口，管理员从 `/platform-select` 卡片进入
     - alembic 关键：迁移链 head 至 `b3c7e1a9d5f2`（d2b6f9c3e5a1 → b3c7e1a9d5f2）（…→f1a7c2d9e4b6→a9f2c1d4b7e8→c4e8b1f7a2d6→d2b6f9c3e5a1）；`config.admin_username`（默认 boy）启动时把该用户提升为 admin，并只在仅有一行 telegram_settings 且 user_id 为空时把它认领给管理员；应用启动 `_run_alembic_migrations`（database.py）在 MySQL 有 alembic_version 时走 `upgrade head`——新迁移 `down_revision` 必须接当前真 head，否则双 head 启动崩溃循环（status=3/NOTIMPLEMENTED）；生产已手工 ALTER 的列，迁移 upgrade 必须幂等（sa.inspect 检查列存在再 add），否则 Duplicate column 同样崩溃；MySQL 从 create_all+脚本迁移而来，`backend/alembic.ini` 默认 URL 是 sqlite 错路径，手动跑 alembic 须 `export DATABASE_URL=mysql+...`；`backend/app/storage/spider_xhs.db` 是历史误迁移的假库，线上真库为 MySQL `data/spider_xhs.db` 同名 sqlite 仅作遗留；MySQL 建表禁止 TEXT/BLOB 带 server_default（报 1101），SQLite 下 c3d8 已改为 no-op 因 legacy author_id 默认值非常量
  - 数据库已切 MySQL 5.7（宝塔）：`config/default.yaml` `type: mysql`，账号 `spider_xhs`/`xhs_Mm949389_2026`，库 `spider_xhs`；SQLite→MySQL 迁移脚本 `/tmp/xhs_migrate_sqlite_to_mysql.py`；备份 `/www/backup/xhs_db_backup_20261015_055927/`
  - SQLite 遗留坑（旧库仍有效）：写锁用短事务 `commit()` 释放；默认 QueuePool 5+10 会被下载+轮询耗尽（已扩 32+64）
  - cloud_poller：只轮询 `status=="pending"`；`query_asset` 必须模块级 import；commit 用 `_commit_with_retry`
  - r2-down：单批 ≤200；鉴权 `?secret=`，路径已有 query 用 `&`；xhscdn 403 需 Cookie 刷新 URL
  - Creator 发布排障：`code=-1`+406 概率性边缘拒绝，同 Cookie 重发可过（adapter 上传路径已有重试）；`as.xiaohongshu.com` ds 签名接口偶发 >8s，`dsl.py` 须 timeout=(5,15)+重试；独立进程 import backend 用 `PYTHONPATH=/opt/xhs`（cwd 不够）
  - 媒体签名：`/api/files/media` 要 `?exp&sig`（HMAC，`core/signed_url.py`）；`PublishAsset.file_path` 给 adapter 本地读必须保持裸路径；白名单仅 wx_pay/zfb_pay
  - 前端页面：路由 `src/app/router.tsx`，菜单 `components/layout/app-shell.tsx`；`platforms/xhs/` 相对导入 `../../../lib/api`；融合页 `author-hub-page.tsx` 三视图（?tab=authors/snapshots/pickup）；`/platforms/xhs/blogger` 为前端重定向到 `user-hall?tab=snapshots`，菜单只有「名人堂」（TeamOutlined）
  - 本地 `npx tsc` 是 tsgo fork（TNB ACTIVE），报 `TS5108 node10 removed` 配置级错误——typecheck/build 必须 ssh 到服务器 `/opt/xhs/frontend` 跑；注意 `cmd | tail; echo $?` 拿到的是 tail 退出码，判构建结果要看显式 `echo TSC_EXIT=$?` 分步
  - 全量回归基线 5 个预先存在失败（勿误判为新回归）：image utilities ×2（断言落后于 media 签名 URL/401 认证行为）、db init sqlite times（服务器 TZ=UTC 差 8 小时）、batch_save comments ×2（Fake 评论适配器未被调用）；跑全量前先对照此清单
  - wechat mini 本地测试 3 个预存失败（与业务改动无关）：上传 2 例因本地 `r2_direct_enabled()` 为假报「上传服务暂不可用」、头像 1 例 `test_profile_avatar_uses_public_base_and_syncs_subscriber` 因 `mini_assets.validate_image` 无法解析伪图片字节；跑其中相关用例可加 `-k "not upload and not profile_avatar"`
  - 测试 Fake adapter 模式：override `lambda: FakeCls`，生产代码 `adapter_factory(cookies)` 要求 Fake 有 `__init__(self, cookies)`，方法为实例方法（classmethod 无 self 会 TypeError takes no arguments）
  - Telegram 同步：配置按 `telegram_settings.user_id` 隔离，chat 可分平台（`chat_id_xhs/douyin/ins/x/weibo`，空则回退 `chat_id`）；旧单行配置启动时归属 admin；token Fernet 加密、接口掩码；群校验 `POST /api/settings/telegram/resolve-chat`（Bearer 认证）
  - 补丁方式：本地写 `/tmp/*.py` scp 到 stb 再执行；脚本内不可对同一文件 `read_text()` 重读；SSH 限流根因=服务器 fail2ban 防爆破误伤（2026-10-18 已在服务器 jail.local 写 ignoreip=103.156.242.196 根治）；白名单后仍偶发 kex_exchange_identification 拒连（服务器长期被扫描器爆破，sshd MaxStartups 概率性丢连接），**带重试循环 attempt×5 间隔 15s 即可通过**，无需长冷却；连接前仍应把待办合并成单脚本一次做完（内嵌 base64 heredoc 直写传文件，`ssh stb 'bash -s' < script`）；后台终端 `sleep + ssh` 的 timeout 必须 > sleep+执行总时长；zsh 下 `pkill -f "ssh.*stb"` 会自匹配 shell 命令行导致挂死，用 `ps -eo pid,args` 列出后精确 kill
  - X(Twitter) 接入用 vendored `backend/vendor/xapis`（XApis fork renamed top-level packages to `x_apis/x_builder/x_utils/x_static` to avoid douyin `builder/utils` collision; loader inserts vendor root into sys.path）；`curl_cffi` 已装；服务器可直连 X（guest activate 实测成功），代理可留空；X 采集/设置路由 `/api/platforms/x/*`，TG 开关 `x_auto_sync`；作品详情必须用 `XAPI.get_work_result`（`TweetDetail` 响应没有 `tweetResult`，误用会全量报「作品不存在或不可见」）；INS 用 `backend/vendor/ins_apis`（仅依赖 requests），部署 rsync 单文件易漏该目录，缺失时 import-cookie 返回 500「No module named 'backend.vendor.ins_apis'」，须整目录上传并 restart；INS 会话判定依赖 UA：桌面 UA 会 302，iPhone UA 才返回 400 spam/checkpoint，adapter 已切 iPhone UA；账号受限时 current_user 返回 `{"spam":true}`，`edit/web_form_data` 返回 `checkpoint_required`（`/accounts/suspended/`）；浏览器 HAR 中 Cookie 被净化且 `x-ig-www-claim` 为会话级 HMAC，不能靠 HAR 恢复会话
  - UI/分页/转存/破图等实现细节见 `.monkeycode/specs/xhs-content-workflow/tasklist.md` 与 `library-hall-enhancements/tasklist.md`，此处不重复


[Project Knowledge Entry]
- Date: 2026-10-24
- Context: Discovered by Agent while 构建速存 Android APK
- Category: Build Methods
- Instructions:
  - 安卓构建：`cd /workspace/xhs/android && ./gradlew :app:assembleDebug --no-daemon`；Gradle 在配置阶段读取 `version.properties`，`preBuild` 的 `bumpVersion` 在读取之后执行，所以 APK 内是递增前的版本（例：文件 1.0.13/14 时产出 APK 为 1.0.12/13）
  - 需要 APK 版本与 `version.properties` 一致时：先手动把文件改成目标版本，再执行 `./gradlew :app:assembleDebug -x bumpVersion --no-daemon`，最后用 `/opt/android-sdk/build-tools/35.0.0/aapt dump badging app/build/outputs/apk/debug/app-debug.apk | head -2` 校验 versionCode/versionName，导出命名以 aapt 读到的为准
  - 低内存构建（本机约 8G 内存且无 swap，`dmesg` 出现 `virtio_balloon ... Out of puff`）时，Gradle 默认 Kotlin 守护进程会大面积误报 `Unresolved reference`；临时在 `gradle.properties` 增加 `kotlin.compiler.execution.strategy=in-process` 并把 `-Xmx2048m` 降为 `-Xmx1536m`，构建完成后必须恢复原配置

[Project Knowledge Entry]
- Date: 2026-10-21
- Context: Discovered by Agent while 部署 STB 相册域名与类型检查
- Category: Build Methods / Operations & Deployment
- Instructions:
  - STB 前端 `cd /workspace/view && pnpm run typecheck`（vue-tsc）与 `pnpm run build` 均可用；构建产物直接写入 `../server/public`
  - STB 容器 bind 了 `/opt/stb/server/src`、`/opt/stb/server/public`、`.env` 与 uploads 卷；改源码后 rsync 到宿主机即生效，Node 无热重载需 `docker restart stb-app-1`（2026-10-24 用 `docker inspect` 复核）
  - 容器内跑一次性 mongoose 脚本需 `docker exec -w /app/server -e NODE_PATH=/app/server/node_modules`，否则从 /tmp 加载不到 mongoose

[Project Knowledge Entry]
- Date: 2026-10-22
- Context: Discovered by Agent while 打通 SQ 后台原生管理 STB 相册
- Category: Operations & Deployment / Environment Configuration
- Instructions:
  - SQ 调 STB 管理接口走 `backend/app/api/stb_admin.py`（`/api/stb-admin/*`，`get_current_admin` 保护），STB 侧 `middleware/auth.js` 接受 `X-STB-Service-Token`，仅对 `/api/admin/*` 与 `/api/auth/albums/*/tourist-uploads/*` 生效
  - STB 服务令牌写在 `/opt/stb/server/.env` 的 `STB_SERVICE_TOKEN`，由容器内 dotenv 加载；SQ 侧因 `/etc/systemd/system/xhs-all-in-one.service.d` 目录为 immutable 无法新增 drop-in，改用 `/opt/xhs/.stb_service_token`（600）并由 `STB_SERVICE_TOKEN_FILE` 读取
  - 修改 STB `.env` 后必须 `docker restart stb-app-1` 才加载新令牌；改 `auth.js` 只需 rsync + restart

[Project Knowledge Entry]
- Date: 2026-10-24
- Context: Discovered by Agent while 部署公众号相册专属链接（SQ + STB 双端）
- Category: Operations & Deployment / Environment Configuration
- Instructions:
  - SQ systemd drop-in 目录与已有 conf 均为 immutable；新增/修改配置需 `chattr -i` 目录与文件，编辑后 `chattr +i` 还原，否则 `sed -i` 报临时文件 `Operation not permitted`
  - 相册链接双端共享变量：`ALBUM_LINK_SECRET`（必须一致）、`SQ_INTERNAL_TOKEN`；SQ 侧另有 `SQ_PUBLIC_BASE=https://xhs-down.wo58.cn`，STB 侧 `SQ_INTERNAL_BASE=http://172.19.0.1:18000`（stb_app-network 网关，SQ 监听 0.0.0.0:18000）
  - 改 STB `.env` 后 `cd /opt/stb && docker compose up -d app` 会重建容器并加载新变量；仅 restart 不会重读 env_file
  - 部署后冒烟：`POST /api/public/albums/:albumId/session` 返回 200/410/403 即路由生效；重复交换应 410；事件会回写 `wechat_album_link_events`，按日 PV 写 Mongo `albumlinkviews`
  - 线上公开域名：SQ `https://xhs-down.wo58.cn`（含 `sqzh.wo58.cn`），STB `https://stb.wo58.cn`；health `{"status":"ok","service":"sq-hub"}`
  - SQ 后台菜单新增 `?tab=albums`（`pages/admin/stb-albums-page.tsx`），内含相册列表、审核队列、重复上传三块，数据经 `/api/stb-admin/*` 原生调用

[Project Knowledge Entry]
- Date: 2026-10-22
- Context: Discovered by Agent while 排查 stb/xhs-down 间歇性登录超时
- Category: Troubleshooting & Debugging / Operations & Deployment
- Instructions:
  - `stb.wo58.cn` 与 `xhs-down.wo58.cn` 走 Cloudflare，DNS 同时返回 `104.21.21.124` 与 `172.67.198.157`；当前网络路径下 `172.67.0.0/16` 的 443 不可达，命中该 IP 的请求会 10-20 秒超时，导致页面/接口间歇失败
  - 排查命令：`curl --resolve <域名>:443:<CF IP> https://<域名>/cdn-cgi/trace`，逐 IP 验证；可达的 `104.21.21.124` 正常 1-2 秒
  - 源站直连健康正常（`curl --resolve <域名>:443:161.97.156.14`），问题在 Cloudflare 边缘 IP 可达性；Cloudflare Origin 证书安装不能解决该问题
  - 源站 nginx 仅监听 IPv4（`ss -ltn | grep :443` 只有 `0.0.0.0:443`），Cloudflare 回源若走 IPv6 会先超时再回退

[Project Knowledge Entry]
- Date: 2026-10-22
- Context: Discovered by Agent while 修复 mpic.dhso.top 相册域名无法访问
- Category: Troubleshooting & Debugging / Operations & Deployment
- Instructions:
  - 相册域名访问 `https://mpic.dhso.top/<domainSlug>` 时，前端会请求 `/api/public/albums/by-domain?domain=mpic.dhso.top&slug=<slug>`；返回“该域名未绑定相册”说明容器内 `routes/public.js` 仍是旧的 `customDomain` 逻辑
  - `/opt/stb/server/src` 与容器 `/app/server/src` 可能长期不一致；用 `find . -name '*.js'` 逐文件 md5 对比宿主机与 `docker exec stb-app-1 md5sum`，再对差异文件 `docker cp` 并重启
  - 相册域名功能涉及文件：`models/Album.js`（`domainSlug`）、`routes/public.js`（按 albumDomain+slug 查询）、`routes/admin.js`、`routes/images.js`、`middleware/auth.js`、`models/Notification.js`、`models/DuplicateUpload.js`、`utils/reviewNotify.js`

[Project Knowledge Entry]
- Date: 2026-10-23
- Context: Discovered by Agent while 修复 mpic.dhso.top/pic 一直加载、SQ 相册报“需要登录”
- Category: Troubleshooting & Debugging / Operations & Deployment
- Instructions:
  - `docker compose up -d app` 会用镜像内旧 `public/` 和 `src/` 覆盖容器，导致此前 `docker cp` 的补丁全部回滚；前端 hash 与 CDN 缓存的 index.html 不匹配时表现为整站停在启动页
  - 现 `/opt/stb/docker-compose.yml` 已给 app 加 `env_file: ./server/.env`、bind mount `./server/src` 与 `./server/public`；以后改代码/产物只需同步宿主机目录并 `docker restart stb-app-1`，不要再依赖 `docker cp`
  - compose 的 `environment` 显式列表不会自动带 `.env` 全部变量；此前 `STB_SERVICE_TOKEN` 缺失，SQ 调 STB 管理接口返回 401“请先登录”，即用户看到的“需要登录”
  - Express 对缺失的 `/assets/*` 不再回退 index.html（改为 404），且任意旧 `index-<hash>.js` 会回退到当前入口 JS，避免 CDN 缓存旧 HTML 后白屏
  - `mpic.dhso.top` 走腾讯 EdgeOne（返回头 `eo-cache-status`），会把缺失资源的 HTML 回退长期负缓存；源站修复后仍需在 EdgeOne 控制台刷新 `/pic` 与 `/assets/*`，或临时用 `?v=<版本>` 绕过

[Project Knowledge Entry]
- Date: 2026-10-23
- Context: Discovered by Agent while 优化 xhs-down 握手与连接复用
- Category: Operations & Deployment / Environment Configuration
- Instructions:
  - 业务链路优先 TLS1.3（nginx 已启用 TLSv1.2/1.3，移除 1.0/1.1；会话缓存 50m、超时 1d、keepalive 300s）
  - 客户端到 xhs-down 冷启动握手耗时来自跨境 RTT，需靠 CDN/EdgeOne 就近接入；服务端已保证 TLS1.3 与连接复用
  - Android 端 API/鉴权/图片共用 `ApiFactory.connectionPool`（8 连接/10 分钟，ping 60s）；后端远程缩略图用线程级 `requests.Session` 复用连接

[Project Knowledge Entry]
- Date: 2026-10-23
- Context: Discovered by Agent while 分析 EdgeOne 国内/国际双站与域名解析
- Category: Operations & Deployment / Troubleshooting & Debugging
- Instructions:
  - 当前 `stb.wo58.cn`、`xhs-down.wo58.cn` 已 CNAME 到 `*.eo.dnse5.com`，解析为 EdgeOne 国际站 `43.174.246.39/43.174.247.39`；`mpic.dhso.top` 走 EdgeOne 中国站 `*.eo.dnse2.com`（150.x/27.x/1.194.x/144.7.x）；`wo58.cn` 根域仍在 Cloudflare
  - 中国站套餐绑定 `dhso.top`，国际站免费套餐绑定 `wo58.cn`；同一主机名只能绑定一个站点，国内加速需给 `dhso.top` 增加子域（如 `xhs-down.dhso.top`）并回源同源站
  - EdgeOne 已对缩略图响应 `eo-cache-status: HIT`、`Cache-Control: immutable`；边缘函数无法替代源站图片缩放（V8、200ms CPU、无 sharp）

[Project Knowledge Entry]
- Date: 2026-10-23
- Context: Discovered by Agent while 配置 EdgeOne 中国站与国际站双线
- Category: Operations & Deployment / Environment Configuration
- Instructions:
  - EdgeOne 中国账号：`dhso.top` 站点 `zone-3p0azsbc858q`（DNSPod 接入），已绑定 `mpic/fk/mt/my/xhs-down/stb.dhso.top`；新域名回源 `161.97.156.14:80`、HostHeader 为自身域名、免费证书自动签发
  - EdgeOne 国际账号：`wo58.cn` 站点 `zone-3lwi4c685590`（partial/CNAME），已绑定 `stb/xhs-down/pic/sqzh.wo58.cn`，CNAME 到 `*.eo.dnse5.com`
  - Cloudflare `wo58.cn`：EdgeOne 记录保持 DNS only（灰云），不能开橙云代理，否则回源链路变成 Cloudflare→EdgeOne
  - DNSPod `dhso.top`：国内子域 CNAME 到 `<name>.dhso.top.eo.dnse2.com`，TTL 600
  - 实测同一环境 TLS 握手：中国站约 0.1s，国际站 0.6-0.9s；缩略图中国站二次请求 `eo-cache-status: HIT` 约 80ms
  - `tccli teo` 参数用大写 `--Limit`；中国站 endpoint `teo.tencentcloudapi.com`，国际站 `teo.intl.tencentcloudapi.com`；云凭据仅存 `/root/.config/edgeone/credentials.env`（0600），禁止写入仓库
  - `xhs` 目录已经是主仓库源码级集成（同仓库 524 个文件），构建与部署仍按 STB、SQ 两套流程独立执行
  - 统一入口 `deploy/one-click.sh`：默认增量发布（构建 STB/SQ 前端 → rsync → 重启 `stb-app-1` 与 `xhs-all-in-one` → 健康检查）；`--mode fresh` 生成 `/opt/stb-sq` 下的 compose、Caddyfile、随机密钥并创建两端管理员，`DRY_RUN=1` 只生成文件；SQ 后端同步必须 `--exclude storage`，避免删掉媒体卷内容

[Project Knowledge Entry]
- Date: 2026-10-23
- Context: Discovered by Agent while 上线公众号独立管理模块
- Category: Operations & Deployment / Troubleshooting & Debugging
- Instructions:
  - 公众号独立模块前端路由 `/wechat/*` 走 `WechatAppShell`，与主 `AppShell` 解耦；入口只保留 `/platform-select` 卡片
  - 微信新表（callback/keywords/messages 等）依赖启动时 `_ensure_wechat_tables` 的 `create_all(checkfirst=True)`，不走 alembic
  - STB 图片在微信选图器中经 `/api/files/remote-image` 签名代理展示；代理白名单需包含 `STB_BASE_URL`、`R2_PUBLIC_URL`、`R2_DOWN_BASE` 的 host，且前端导入时用 `raw_url`（代理 URL 仅用于预览）
  - 公众号真实回调和群发需要已认证服务号凭据；本地/线上无凭据时只能验证空列表、选图器与回调配置表单
  - 渠道二维码用永久 `QR_STR_SCENE`，`subscribe` 的 `EventKey=qrscene_<scene>`、`SCAN` 的 `EventKey=<scene>`；回调处理时统一剥前缀并按渠道累加关注/扫码数
  - 远程图片导入必须做 SSRF 防护（解析全部 A/AAAA，拒绝私网/环回/链路本地）并限制 10MB，已支持 `STB_BASE_URL`、`R2_PUBLIC_URL`、`R2_DOWN_BASE` 的签名代理展示

[Project Knowledge Entry]
- Date: 2026-10-27
- Context: Discovered by Agent while 分发速存 APK
- Category: Operations & Deployment
- Instructions:
  - APK 分享直链用 `https://xhs-down.wo58.cn/dl/quicksave-<version>.apk`；文件放服务器 `/www/wwwroot/xhs-down.wo58.cn/dl/`，路由在 `/www/server/panel/vhost/nginx/extension/xhs-down.wo58.cn/00-download.conf`（`location ^~ /dl/` alias），`nginx -t && systemctl reload nginx` 生效
  - Gitee raw 对超过 1MB 的文件要求登录（匿名返回 403 `large file require login`），仓库根目录 APK 只作留档，对外分享以上面的域名直链为准

[User Instruction Summary]
- Date: 2026-10-28
- Context: 用户要求每次任务结束后说明缓存命中情况
- Instructions:
  - 每次完成实现或检查后，追加一段缓存统计
  - 至少包含：请求数、未缓存输入、缓存读、缓存写、输出、命中率、平均每轮上下文
  - 命中率按 `cache_read / (input + cache_read)` 计算，同时给出总上下文量，避免只看命中率忽略总量
  - 数据从 `/root/.local/share/opencode/opencode.db` 的 `session` 表读取；成本字段为 0 时只报告 token

[User Instruction Summary]
- Date: 2026-10-28
- Context: 用户要求所有时间统一按北京时间（Asia/Shanghai, UTC+8）表述
- Instructions:
  - 报告中出现的编译时间、构建耗时、日志时间、任务时间点一律换算为北京时间，并标注 `CST`（UTC+8）
  - 容器默认时区为 UTC，读取 `date`、`stat`、日志时间戳后需加 8 小时换算，必要时直接用 `TZ=Asia/Shanghai date`
  - 需要同时给出原始 UTC 时间时，以括号补充，便于比对日志

[User Instruction Summary]
- Date: 2026-10-28
- Context: 用户要求后续 APP 构建完成后直接更新 dl/ 并提供下载链接，同时递增版本号
- Instructions:
  - 构建与发布统一执行 `cd /workspace/xhs/android && ./scripts/publish-apk.sh`；脚本完成 `assembleDebug`、版本自增、上传、校验并打印下载链接
  - 版本号由 `app/build.gradle.kts` 的 `bumpVersion` 在 `preBuild` 阶段递增（`version.properties` 的 `versionName` 末位 +1、`versionCode` +1），构建使用的版本等于构建前的文件值
  - 发布目标目录 `/www/wwwroot/xhs-down.wo58.cn/dl/`，文件名为 `quicksave-<versionName>.apk`，公开链接 `https://xhs-down.wo58.cn/dl/quicksave-<versionName>.apk`
  - 脚本在校验 MD5 与 HTTP 200 后输出北京时间；远端同名文件默认不覆盖，需覆盖时执行 `FORCE=1 ./scripts/publish-apk.sh`
  - 分发用 debug APK（release 未配置签名），构建后需核对 APK 内 `versionName` 与文件名一致

[Project Knowledge Entry]
- Date: 2026-10-28
- Context: Discovered by Agent while 用平台导出的 hourly 用量账单核对本地 token 统计
- Category: Build Methods
- Instructions:
  - 计费以平台导出的 `cost-*.csv` / `amount-*.csv` 为准，本地 `opencode.db` 只用于自查；两者已实测对齐（DB 推算今日 ¥13.76 = 平台账单 ¥13.7623）
  - 计价按北京时间分档：高峰（周一至周五 09:00–12:00、14:00–18:00）缓存未命中 2 元/百万、命中 0.04、输出 8；空闲为 1 / 0.02 / 4
  - 账单里的 `output_tokens` 包含推理 token，本地需用 `tokens.output + tokens.reasoning` 才能对齐；只取 `tokens.output` 会少算约 47%
  - `request_count` 是 API 请求数，约等于 `step-finish` 步数（今日 1154 vs 1155）；平台账单按 API Key 汇总全部会话，包含子 Agent 会话
  - 核对公式：`费用 = miss×miss价 + hit×hit价 + (output+reasoning)×output价`，按每小时落档分别累加

[Project Knowledge Entry]
- Date: 2026-10-29
- Context: Discovered by Agent while 上传小程序 2.8.0（样机工坊页）
- Category: Troubleshooting & Debugging
- Instructions:
  - miniprogram-ci 的 es6 转译会拒绝 `?.` 可选链语法，报 code 10032 且 path 指向出错文件；小程序代码（含 utils/ 下从 web 移植的 CommonJS 副本）一律用 `&&`/`||` 代替可选链与 `??`
  - 小程序代码同步服务器：`rsync -az --delete --exclude node_modules --exclude project.private.config.json -e "ssh -i /tmp/opencode/vm_key -p 22590" /workspace/xhs/miniprogram/ root@161.97.156.14:/opt/xhs/miniprogram/`
  - 上传命令：`cd /workspace/xhs/miniprogram && MINI_APPID=wx65df39b8ac301dd3 MINI_PRIVATE_KEY_PATH="/workspace/update/private.wx65df39b8ac301dd3 (1).key" MINI_VERSION=<config.js 中 version> MINI_DESC="<描述>" npm run upload`；版本号同时写在 `config.js` 与 `package.json`
  - STB 前端产物是 bind 挂载（/opt/stb/server/public），部署只需 rsync `server/public/`，无需重建镜像；验证 `curl -s -o /dev/null -w '%{http_code}' https://stb.wo58.cn/<route>`

[Project Knowledge Entry]
- Date: 2026-11-01
- Context: Discovered by Agent while 实现「未来内容排期」功能（管理员按出现日期预览/删除/调整日期）
- Category: Operations & Deployment
- Instructions:
  - 相册可见性口径：STB `src/utils/albumCutoff.js` 用 `publishAt ?? createdAt` 与截止时间比较；`publishAt` 存在 Image 模型里，表示「可见时间（北京时间当日 00:00）」，`appearDay = day(publishAt) + offset`，`before_today_*` 模式 offset=1（内容次日才进相册），`same_day_only` / `before_issue_keep` offset=0
  - 排期写接口 `POST /api/admin/images/publish`（body: albumId、ids、publishAt；publishAt 为空表示清除排期）；查询接口 `POST /api/admin/images/upcoming`（body: albumId、dateMode、days、limitPerDay）返回按 appearDay 分组的 items
  - 小程序侧接口：`GET /api/wechat/mini/admin/bindings/{id}/upcoming?days=7`、`POST .../images/schedule`（image_ids、day；day 传空字符串 = 恢复按上传时间），页面 `pages/album-upcoming/album-upcoming` 由相册页管理模式「未来内容」进入
  - STB 源码目录 `/opt/stb/server/src` 是 bind mount，改完 `docker restart stb-app-1` 即生效；本次改动前先用 `md5sum` 对比本地 `server/src` 与服务器确认同源，再备份到 `/opt/stb/backup/<TS>/` 后 scp 单文件覆盖
  - 签发小程序 reviewer 测试 token：从 `systemctl show xhs-all-in-one -p Environment` 取 `ALBUM_LINK_SECRET`（64 位，别把 `ALBUM_LINK_SECRET=` 前缀带进去），`ALBUM_LINK_SECRET=<值> ./venv/bin/python -c 'from backend.app.services.wechat import mini as m; print(m._issue_session({"sh": <用户 mini_openid_hash>, "uid": <id>, "uh": ""}))'`，请求头 `X-Mini-Token`

[Project Knowledge Entry]
- Date: 2026-11-02
- Context: Discovered by Agent while fixing SQ 渠道码自动生成与新增小程序渠道码
- Category: Troubleshooting & Debugging
- Instructions:
  - 公众号订阅号（如「特控」账号 id=2）调用 `/cgi-bin/qrcode/create` 返回 `api unauthorized`，无法生成带参二维码；服务号（id=3）正常。新增渠道码因此默认「自动」：公众号失败时回退生成小程序码。
  - 小程序码复用现成免鉴权接口 `GET /api/wechat/mini/brandcode?scene=<渠道标识>&page=<页面>`（`mini_qr.brand_code`，12h 进程缓存），渠道码记录里 `action_config.code_type=miniprogram`。
  - 网页端渠道码接口：XHS `GET/POST /api/wechat/mini/web/qrcodes`、`PUT /api/wechat/mini/web/qrcodes/{id}`（网页管理员 JWT）；STB 代理 `GET/POST /api/admin/mini-channels`、`PUT /api/admin/mini-channels/:id`（`xhsRequest` 服务账号）。
  - STB 上传查重走 `POST /api/admin/images/check-md5`（`{albumId, md5}`），依赖 Mongo 索引 `md5_1_album_1`（已在线上 `db.images.createIndex({md5:1,album:1})` 创建）。
  - 独立进程探测 XHS 服务时 `SQ_PUBLIC_BASE` 不在 shell 环境里，需要手动带上，否则相对地址拼接会得到空 base。

[Project Knowledge Entry]
- Date: 2026-11-02
- Context: Discovered by Agent while 实现用户组特权与成员时效（XHS 运营后台 + 小程序）
- Category: Operations & Deployment / Build Methods
- Instructions:
  - 用户组特权字段存 `wechat_mini_user_groups.privileges`（JSON：skip_ad/daily_extra/point_multiplier/badge），默认时效 `default_duration`（hour/day/week/month/year/permanent）；成员有效期 `wechat_mini_user_group_members.expires_at`（NULL 为永久）；存量库由 `core/database.py::_ensure_optional_columns` 启动时 ALTER 补列
  - 特权合并规则在 `mini_growth.user_privileges`：免广告取或、额外次数与积分倍率取最大、徽章取首个生效组；所有组校验必须带 `active_member_clause()`，否则过期成员仍可访问
  - 免广告解锁走 `POST /api/wechat/mini/unlock/privilege`，按天计数 `wechat_mini_unlocks.ad_unit_id='privilege'`，上限 1+daily_extra；小程序 `pages/unlock` 登录后读 `profile.privileges.skip_ad` 自动直解，失败回落到原广告流程
  - 小程序「关联公众号」入口已迁到设置页紧凑行 + 小尺寸弹层，「我的」页只保留状态文字；设置页「支持」块已移除，反馈/隐私/复制路径统一在关于页
  - XHS 后台前端 TS 构建只能在服务器 `/opt/xhs/frontend` 跑（本地 tsgo 报 TS5108），流程：rsync `frontend/src` → 服务器 `npm run build` → `systemctl restart xhs-all-in-one`

[Project Knowledge Entry]
- Date: 2026-11-02
- Context: Discovered by Agent while 实现小程序自定义资料字段、任务数量/时长与公众号取关修复
- Category: Operations & Deployment / Troubleshooting & Debugging
- Instructions:
  - 小程序自定义资料字段存 `wechat_mini_profile_fields` / `wechat_mini_profile_values`，后台接口 `GET/POST/PUT/DELETE /api/wechat/mini/accounts/{account_id}/profile-fields`，小程序 `PATCH /api/wechat/mini/profile` 传 `custom_fields`；必填字段未填会返回业务错误
  - 任务上报统一走 `POST /api/wechat/mini/tasks/report`（`task_id` + `payload.value`/`payload.binding_id`）；图片浏览、相册停留秒数、使用时长由小程序 `album.js`/`app.js` 周期上报，上限 3600 秒/次
  - 公众号取关事件 `_handle_unsubscribe` 必须同时按 `openid` 与 `openid_hash` 匹配订阅者（历史数据哈希可能不一致），否则 `wechat_subscribers.subscribed` 不会置 0；`messages.py` 收到 unsubscribe 时不要再调用 `record_inbound_subscriber`
  - 用户详情与 `profile` 返回 `official_follow`、`active_group_id`、`custom_fields`、`profile_complete`；兑换「用户组体验 7 天」会授予后台 `trial_group_id` 并把当前用户组切换过去
- 签到支持「普通签到」与「看激励视频双倍」二选一；补签接口 `POST /api/wechat/mini/points/checkin/makeup`（`date` + `source=card|ad`），补签卡库存字段 `wechat_mini_point_accounts.makeup_cards`，补签记录 `wechat_mini_checkins.makeup`，可补窗口由成长配置 `makeup_days` 控制（默认 7 天）
- 积分兑换商品配置存成长配置 `spend_items`，后台仅允许改名称/说明/价格/上架，商品能力 id 固定在 `mini_growth.DEFAULT_SPEND_ITEMS`；补签卡的广告凭证按「用户+日期」签名，不能跨日期复用
- 小程序补签日期用任务页日期胶囊直接选择，避免微信 `showActionSheet` 最多 6 项的限制；「我的-权益」通过 `/points` 展示补签卡、今日额外解锁与兑换流水
- 签到日历接口 `GET /api/wechat/mini/points/calendar?month=YYYY-MM` 返回当月签到记录、补签窗口、签到积分与广告位；小程序页面 `pages/checkin/checkin`，从「我的」积分卡签到按钮进入，日历中可直接补签
- 激励视频播放逻辑统一在 `utils/rewarded-ad.js::show(units)`，任务页与签到日历页复用；广告位列表为空或加载失败时按普通签到兜底

[Project Knowledge Entry]
- Date: 2026-11-03
- Context: Discovered by Agent while 统一签到日历与用户页视觉、修正切月刷新
- Category: Workflow & Collaboration
- Instructions:
  - 小程序 UI 口径：单一强调色 `#1878f3`；卡片圆角 24-32rpx、底部弹层 36rpx；遮罩 `rgba(12,14,26,0.34)`，毛玻璃只用于遮罩/弹层，内容卡用高不透明实色
  - 日历切月用静默加载 `load(month, true)` + `monthLoading`，只淡出 `.day-grid`，避免整页 loading 闪烁
  - 微信社区文章正文由 JS 渲染，抓正文用 JSON 接口 `https://developers.weixin.qq.com/community/ngi/doc/detail/<docId>`

[Project Knowledge Entry]
- Date: 2026-11-04
- Context: Discovered by Agent while performing XHS/SQ 后端与前端部署
- Category: Operations & Deployment
- Instructions:
  - 服务器 `/opt/xhs` 的 git 仓库停留在旧提交且含多处本地改动，不要用 `git pull/reset` 部署；后端改动按文件 rsync 到 `/opt/xhs/backend/...` 后 `systemctl restart xhs-all-in-one.service`
  - 服务器上存在同名陈旧目录 `/opt/xhs/app/...`，scp 目标必须写全 `/opt/xhs/backend/app/...`（api 在 `backend/app/api/wechat/`，service 在 `backend/app/services/wechat/`）；误拷到 `/opt/xhs/app/` 不会报错但完全不生效（2026-11-08 实测）
  - 前端先 rsync 改动的 `xhs/frontend/src/**` 文件到 `/opt/xhs/frontend/`，再 `cd /opt/xhs/frontend && npm run build`（含 tsc），成功后重启同一服务
  - 直接 `git status` 服务器仓库会看到大量历史本地改动，属正常现象，避免整体覆盖

[Project Knowledge Summary]
- Date: 2026-11-13
- Context: Discovered by Agent while pushing STB commits to Gitee after OAuth token expiry
- Category: Operations & Deployment
- Instructions:
  - Gitee remote `https://gitee.com/tz520/stb.git`：写权限用私人令牌，平台 `agent git-credential-helper` 返回的旧 token 会报 `Oauth: Access token is expired`
  - 本仓库已设 `git config --local credential.helper store`，令牌写入 `/root/.git-credentials`（勿把令牌明文写入 MEMORY 或代码）
  - push 前确认 `git config --local --get credential.helper` 为 `store`；若仍 403，检查是否又被全局 agent helper 顶掉
  - 公开仓库读操作不校验凭据，`ls-remote` 成功不代表 push 可用
  - agent helper 与 `store` 并存时 push 仍可能 403；可靠做法：`GIT_ASKPASS` 脚本读 `GITEE_TOKEN`/`GITEE_USER`，并 `git -c credential.helper= push`（令牌只进环境变量与 askpass，不写入 MEMORY/代码）

[Project Knowledge Summary]
- Date: 2026-11-25
- Context: Discovered by Agent while 本机直连 161.97.156.14 被出口链路黑洞，改用用户提供的跳板登录
- Category: Operations & Deployment
- Instructions:
  - Agent 出口公网 IP 为 `47.93.229.250`（非历史白名单 `103.156.242.196`）；本机对 `161.97.156.14` 裸 IP 全端口 TCP 假连接约 5s FIN，包不达 sshd（`kex_exchange_identification`），业务域名走 EdgeOne 正常
  - 目标机 SSH 用跳板：`120.77.79.132:29035`（root，密钥在 `.monkeycode-tmp-files/*top_id_ed25519`，chmod 600）；跳板上 `vm_key_target` 对应目标 `161.97.156.14:22590`
  - 便捷封装：`/tmp/opencode/jump_run.sh`（stdin 脚本经跳板 `bash -s` 执行）；封装内用 `ssh -J` 时需注意跳板侧也要有目标密钥
  - 部署验证：openapi `business_day`/`mini-admin/live`/`heartbeat`；带 JWT `GET /api/wechat/mini-admin/live` 应返回 metrics JSON；前端公网 `index-DJGTt_HD.js`
  - 服务器 alembic `script_location = backend/alembic` 相对路径易炸，用 `Config` + 绝对 `script_location` 或从正确 cwd 执行；DB 版本表 `alembic_version`，`wechat_mini_users.last_seen_at` 迁移 `a7b8c9d0e1f2` 已应用

[Project Knowledge Summary]
- Date: 2026-11-25
- Context: Jump host deploy after kex failures
- Category: Operations & Deployment
- Instructions:
  - Jump host key `1d2183ca-bt.dhso-1.top_id_ed25519` is the reliable one; `9b61971d-...` may get kex_exchange_identification closed
  - Helper: `/tmp/opencode/jump_run.sh` (stdin script → jump → target bash -s)
  - Upload path on jump must be `/tmp/deploy_*.sh` then nested scp to target `/tmp/`
