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
- Date: 2026-10-13
- Context: Discovered by Agent while 实现 XHS 接入 r2-down 并部署 STB 前端
- Category: Troubleshooting & Debugging / Build Methods
- Instructions:
  - r2-down（Cloudflare Worker）无法直连小红书 CDN：xhscdn 拦截 CF 出口 IP，submit 返回「未从该网页解析到图片」；解法是 XHS 先本地落盘，再以 `PUBLIC_MEDIA_BASE/api/files/media/{file}`（默认 https://xhs-down.wo58.cn）公网 URL 提交 r2-down，实测可转存并 query 回真实 R2 链接
  - r2-down API：全端点 `?secret=` query 鉴权；路径已含 `?` 时拼接密钥必须用 `&`，否则 401 被误判为密钥无效；`/api/query` 按来源 URL 换真实 R2 链接（submit 返回的 r2_url 对已存储对象名不一致）
  - XHS systemd 环境：`xhs-all-in-one` drop-in 目录 `/etc/systemd/system/xhs-all-in-one.service.d/`（不存在需 mkdir -p）；CLOUD_IMPORT_SECRET 取自 /opt/stb/.env（与 STB 云下载共用）
  - STB 生产镜像 Dockerfile.slim 使用「本地预构建前端」：`pnpm build` 产物在 `server/public`，镜像只 COPY `server/`（不含 view 构建）；只 scp view/src 改动会导致镜像内前端还是旧版
  - 正确部署包 = `view/src` 改动 + `/workspace/server/public`（`tar -C server public`）一起 scp 到 /opt/stb，再 `rm -f .deploy_state && bash remote-deploy.sh && docker compose up -d --force-recreate app`
  - remote-deploy 的 playwright chromium 层在 COPY server 变更后会缓存失效（重新下载 191MB，约 8 分钟）；compose up 后立刻 curl 可能 000（容器未就绪），需 sleep 数秒复验

[Project Knowledge Entry]
- Date: 2026-10-14
- Context: Discovered by Agent while 完成 P0 收口（STB 正规重建、XHS 云扫尾、SQLite 写锁）
- Category: Troubleshooting & Debugging / Build Methods
- Instructions:
  - SQLite 写锁根因：后台任务若在长 HTTP 前 `db.flush()`（如 `_run_note_jobs` 曾在下载前标 running 即 flush），整个事务期间占用写锁，poller/API 的 commit 全部 `database is locked` 并回滚；修复模式 = 先短事务 `db.commit()` 释放锁，HTTP 全部做完后再写库提交；诊断用 `BEGIN IMMEDIATE` 连续探测 + `lsof` 看 PID 持有 db-wal
  - XHS cloud_poller：select 仅 `status=="pending"`（partial/failed 为终态，停无限轮询）；兜底 `query_asset` 必须在模块级 import（曾在函数外 NameError 被 debug 吞掉导致空批次 completed 但资产未标）；commit 用 `_commit_with_retry` 防锁
  - r2-down 单次 submit 上限 200 条，超限 HTTP 400「每次最多 200 个链接」；补投脚本须分批，且运行时要从 `/proc/<pid>/environ` 按 NUL 导出 `R2_DOWN_BASE/SECRET`（ssh 直跑缺 env 会 `r2_enabled=False` 静默不提交）
  - STB `pnpm build` 失败根因：`src/**` 下旧模板 `.js` 与 soybean `.ts` 成对影子文件（Vite resolve 优先 `.js`），已全部改名 `*.js.legacy`；双 config 时移走 `vite.config.js` → `vite.config.js.legacy` 用 `vite.config.ts`；`emptyOutDir:true` 会先清空 `server/public`，构建前必须备份
  - STB `server/public` 烘焙在镜像内（compose 未挂载），宿主机改产物后 `docker cp` 到 `stb-app-1:/app/server/public/` 才生效；旧 hash chunk 残留无害，index.html 指向新 chunk 即可
  - xhscdn 直链过期返回 403，无 Cookie 时无法补下；残余未标记资产需绑定真实 Cookie 刷新 URL（P1）

[Project Knowledge Entry]
- Date: 2026-10-14
- Context: Discovered by Agent while 实施 xhs-content-workflow T2/T6/T7（博主库 + ApiLog + 发现页合并）
- Category: Build Methods / Environment Configuration / Troubleshooting & Debugging
- Instructions:
  - XHS alembic 双库陷阱：`backend/alembic.ini` 的 `sqlalchemy.url` 默认是 `sqlite:///./backend/app/storage/spider_xhs.db`，运行时应用 DB 是 `settings.database_url` → `sqlite:///./data/spider_xhs.db`；`alembic upgrade` 写错库会 stamp 不一致。新表优先用 `Base.metadata.create_all(..., tables=[Model.__table__])` 后把 **data DB** 的 `alembic_version` stamp 到 head
  - 单一 head 校验：多文件 revision 相同时用 `ScriptDirectory.get_heads()`；`down_revision` 必须接到当前真 head（如 `b8c1e7a2f9d4`），否则 `Multiple head revisions`
  - 前端 `npm run build` 产物由 FastAPI `StaticFiles` 挂载（`settings.frontend_serve_static`）；改完 build + `systemctl restart xhs-all-in-one` 即生效，无需 nginx 单独部署前端
  - antd Table `rowSelection.onChange` 参数类型是 `Key[]`（含 bigint），写 `(string|number)[]` 会 tsc 报错，应写 `Key[]` 并 `Number(k)` 转换
  - 新路由注册在 `/opt/xhs/frontend/src/app/router.tsx`；菜单在 `components/layout/app-shell.tsx` 的 `mainNavItems`；旧「关键词采集」菜单已删，路由 `Navigate` 到 `/platforms/xhs/discovery?tab=collect`
