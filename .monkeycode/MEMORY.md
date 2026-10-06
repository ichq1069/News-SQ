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
  - 远端部署：单连接 `tar czf -`（排除 .git/.github/node_modules/.pnpm-store/server/.env/server/uploads/server/public/.monkeycode/*.log/.env/view/dist）通过 ssh 管道解压到 `/opt/stb`，随后 `docker compose up -d --build`；Dockerfile 为多阶段构建，前端在容器内 `pnpm --filter=./view build`
  - 目标机 161.97.156.14 端口 22，凭据通过执行时环境变量 SSHPASS + sshpass -e 传递，凭据不写入任何文件
  - 部署后验证链：前端 200 → `/api/auth/config` 无 storage 泄漏 → 新增管理端点无 token 返回 401 → `/api/images` 返回数据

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
