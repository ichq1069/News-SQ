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

## Entries

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 部署与本地环境验证
- Category: Operations & Deployment
- Instructions:
  - 远端部署：先 scp `/tmp/opencode/stb-all.tgz` 到 `/tmp/stb-all.tgz`（带重试循环，scp 管道会掩盖退出码，必须直接判 scp 返回值），再 `rm -f /opt/stb/.deploy_state && tar xzf /tmp/stb-all.tgz -C /opt/stb`，最后执行 `bash /opt/stb/remote-deploy.sh`；成功判据 `grep RD_EXIT=0`
  - tar 内容：view server package.json pnpm-lock.yaml docker-compose.yml Dockerfile Dockerfile.slim remote-deploy.sh .buildver，排除 .git/.github/node_modules/.pnpm-store/server/.env/server/uploads/.monkeycode/*.log/.env/view/dist；server/public（预构建前端）必须包含
  - 构建走 Dockerfile.slim（node:20-bookworm-slim，本地预构建跳过容器内 vite build）；`.buildver` 写 `<git短sha>-<yymmddhhmmss>`，先 commit 再写 version.js/.buildver（两者不入 commit），随后必须重建前端
  - 目标机 161.97.156.14 端口 22，用 vm_key 直连（见下），部署后验证链：前端 200 → bundle 版本串 → admin API 带 token → 新端点无 token 返回 401

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 远程部署（含 SSH 限速根因诊断）
- Category: Troubleshooting & Debugging
- Instructions:
  - SSH 频繁连接会触发 `kex_exchange_identification: Connection closed by remote host` 限速断开，失败的重试会延长限速窗口，失败后等 10 分钟冷却再连；限速发生在 KEX 层，密码与密钥一视同仁，服务器侧（ufw/fail2ban/hosts.deny/MaxStartups）均无对应规则，根因在网络路径（云商防护），服务器无可改配置
  - 用户提供的密钥存 `/tmp/opencode/vm_key`（chmod 600，不进仓库不回显），连接参数：`ssh -i /tmp/opencode/vm_key -4 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=30 -p 22 root@161.97.156.14`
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

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 上传与配置冒烟测试
- Category: Testing Methods
- Instructions:
  - 上传接口必须带 `-F ip=127.0.0.1`（req.body.ip 约定），`site.url` 为空会拒绝上传；游客上传需站点开启 anonymousUpload
  - 相同 MD5 触发秒传去重，返回既有图片记录；验证新上传参数需使用不同内容的文件
  - 首个注册用户自动成为 admin/founder

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while diagnosing 线上 /api/auth/config 404
- Category: Troubleshooting & Debugging
- Instructions:
  - 线上访问走 https://stb.wo58.cn（nginx 443 反代到 stb-app 容器），在服务器上 curl localhost:80 只会命中 nginx 默认站点，诊断接口必须直接 curl 域名或带 Host 头
  - 部署容器重建窗口（约 1-3 分钟）内公开接口可能短暂返回 `{"error":null}` 形式的 404（Config 初始化竞态），部署完成后刷新即恢复，无需改代码
  - 验证线上前端是否为最新：grep 本地 `server/public/index.html` 与线上 bundle 的 chunk hash 可能因构建环境漂移不同，以 bundle 内是否含新功能特征串为准

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while performing 线上安全收敛与数据防护
- Category: Operations & Deployment
- Instructions:
  - nginx（宿主机）stb.wo58.cn 443 的 upstream 是 `http://127.0.0.1:25519`，因此 compose 里 app 端口可安全绑定 `127.0.0.1:25519:25519`；mongodb 的 `27017:27017` 宿主机映射已移除（曾全网监听且无认证，疑似删库攻击入口），容器重建不动 named volume
  - 库 `READ_ME_TO_RECOVER_YOUR_DATA`（collection `README`）是删库勒索标记残留，数据已在重建账号时恢复，库保留作取证
  - 每日备份：`/opt/stb/backup-mongo.sh`（mongodump 全库 --archive --gzip 到 /opt/stb/backups，不自动轮转），cron `/etc/cron.d/stb-mongo-backup` 每天 03:30；恢复用 `mongorestore --archive --gzip`
  - zsh 陷阱：`UID`/`GID` 是只读特殊变量，脚本里赋值会报 bad math expression，用 USERID/GROUP_ID 等名字

[Project Knowledge Entry]
- Date: 2026-10-04
- Context: Discovered by Agent while integrating 小红书专用解析接口与修复 Telegram 上传代理
- Category: Troubleshooting & Debugging
- Instructions:
  - `https://jxapi.wo58.cn/xhs` 只识别 `GET ?url=`；POST JSON 与 form 均返回 HTTP 200 + `code:400 "请输入链接"` + `data:{}`，判成功必须检查业务 `code` 字段，`data:{}` 会被误当成功导致 422；短链由服务端自行展开
  - Telegram 上传代理链：`config.proxy.localAddress` 必须是 `http://proxy:7890`（compose 内 mihomo）；`https://stb-proxy.wo58.cn` 是 nginx 网站反代，对 CONNECT 返回 405 且隧道内证书为 stb-proxy 自身（altnames 报错）
  - mihomo `allow-lan` 需为 true 才监听容器网络（false 只听 127.0.0.1，app 容器连不通）；改 `/opt/stb/proxy/config.yaml` 后 `docker compose restart proxy` 生效；`POST /api/admin/proxy/test` 已内置 localAddress CONNECT 探测
  - SSH 部署受 KEX 层限速（约 10 分钟冷却），部署命令一律带重试循环：attempt×5、失败间隔 610s；成功判据必须用整条 ssh 命令的退出码（remote-deploy.sh 脚本本身不打印 DEPLOY_OK，grep 该字符串会导致部署成功后空转重试）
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
  - 版本文件必须先 commit 再写 version.js/.buildver 再启动构建；与构建并行写版本号会污染 bundle，须重建
