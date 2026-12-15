# 用户指令与项目记忆

本文件只保留当前有效的精简记忆。历史完整条目（2026-10 至 2026-11，含 STB/EdgeOne/Cloudflare/旧域名/旧部署细节）已归档到 `docs/archive/MEMORY_2026-11-30.md`，需要追溯时再查。

启动顺序：`.monkeycode/PROJECT_OVERVIEW.md` → 本文件 → 相关 `.monkeycode/specs/*/`。

## 行为指令

### 开发与部署
- 直接更新部署：代码改动完成即部署并提交推送，不中途停问。仅大功能、方向变化、不可逆操作或需要用户决策时，先给设计摘要并提问确认。
- 部署目标 `/opt/xhs`，串行执行，禁止并行部署；scp/tar 后必须 md5 比对源与目标。
- 服务器 `/opt/xhs` 禁止 `git pull/reset`，按文件 rsync 覆盖；同名陈旧目录 `/opt/xhs/app/` 不生效，路径必须写全 `/opt/xhs/backend/...`。
- 后端改动：rsync 到 `/opt/xhs/backend/...` → `systemctl restart xhs-all-in-one.service`。
- 前端改动：rsync `frontend/src` → 服务器 `cd /opt/xhs/frontend && npm run build` → 重启同一服务（本地 tsgo 报 TS5108）。
- 小程序改动：先递增 `xhs/miniprogram/config.js` 与 `package.json` 的 version，再 `npm run upload` 提体验版，`MINI_DESC` 写清改动。
- APK：`cd /workspace/xhs/android && ./scripts/publish-apk.sh` 完成构建、版本自增、上传校验并输出北京时间链接。

### Git
- remote `https://gitee.com/tz520/stb.git`，分支 main，仓库根 `/workspace`。
- push 前确认 `credential.helper`；凭证走 `GIT_ASKPASS` 脚本 + `git -c credential.helper=`，令牌只进环境变量，禁止写入仓库或本文件。
- 有效凭据（用户名 `oauth2`）在 `/root/.git-credentials` 与 `/tmp/opencode/gitee-askpass.sh`；平台注入的 agent helper 持已过期令牌（用户名 `tz520`），不清 helper 链会 403 `Oauth: Access token is expired`。
- 不提交 untracked：`data/`、`.agents/`、`.opencode/`、`skills-lock.json`、`.monkeycode-tmp-files/`。
- conventional commits。

### 表述
- 中文回复，代码、命令、路径保持原样。
- 时间统一按北京时间并标 `CST`（UTC+8）；容器默认 UTC，需 +8，可用 `TZ=Asia/Shanghai date`。
- 任务结束追加缓存统计：请求数、未缓存输入、缓存读、缓存写、输出、命中率 `cache_read/(input+cache_read)`、平均每轮上下文；数据读 `/root/.local/share/opencode/opencode.db` 的 `session` 表。

## 当前运维速查

### 服务器与通路
- 目标 `161.97.156.14:22590`，SSH 经跳板 `120.77.79.132:29035`（root）。
- 跳板密钥 `/workspace/.monkeycode-tmp-files/1d2183ca-bt.dhso-1.top_id_ed25519`（chmod 600），跳板持 `/root/vm_key_target`。
- 便捷执行 `/tmp/opencode/jump_run.sh`（stdin 脚本经跳板到目标 `bash -s`）。
- 服务 `xhs-all-in-one`，venv `/opt/xhs/venv`，端口 18000；健康 `/api/health`，openapi `/openapi.json`。
- 线上入口：SQ `https://xhs-down.wo58.cn`，STB `https://stb.wo58.cn`。

### 小程序上传
```bash
cd /workspace/xhs/miniprogram && \
MINI_APPID=wx65df39b8ac301dd3 \
MINI_PRIVATE_KEY_PATH="/workspace/update/private.wx65df39b8ac301dd3 (1).key" \
MINI_VERSION=<version> MINI_DESC="<描述>" MINI_ROBOT=1 npm run upload
```
- 可选链 `?.` / `??` 会被 miniprogram-ci es6 转译拒绝（code 10032），统一用 `&&` / `||`。
- 同步服务器：rsync 排除 `node_modules` 与 `project.private.config.json` 到 `/opt/xhs/miniprogram/`。

## 关键模型与概念
- `WechatAlbumBinding`：`backend/app/models/wechat_album.py`，相册绑定、`date_mode`、scope。
- `WechatQrcode`：`backend/app/models/wechat.py`，渠道/日期码 scene 与 page。
- 相册可见性以 binding `date_mode` 为准；小程序 scene 日期只用于码归因，不作初始筛选。
- 一刻相册 `addfile` 需 `(album_id, tid)`，tid 取自 `/youai/album/v1/detail`；`resolve_album` 顺序 detail → list → create。

## 项目唯一名称对照（避免项目错改）

> 判别顺序：先看「运行时标识（端口/域名/路由前缀）」，再看「代码路径」。SQ-RED 与 SQ-DY 同仓库同端口，唯一区分是代码子目录 + 路由前缀。

| 唯一名称 | 含义 | 本地代码路径 | 运行时标识 |
|---------|------|------------|-----------|
| **SQ-RED** | 社群 SQ 项目·小红书模块 | `/workspace/xhs`：`backend/app/api/platforms/xhs/`、`backend/app/adapters/xhs/`、`frontend/src/pages/platforms/xhs/` | `/opt/xhs`，`:18000`，`xhs-down.wo58.cn`；API `/api/xhs/*`、`/api/notes/*`；路由 `/platforms/xhs/*` |
| **SQ-DY** | 社群 SQ 项目·抖音模块 | `/workspace/xhs`：`backend/app/api/platforms/douyin/`、`backend/app/platforms/douyin/`、`frontend/src/pages/platforms/douyin/` | 与 SQ-RED 同仓库、同 `/opt/xhs`、同 `:18000`；靠 `/api/douyin/*`、`/platforms/douyin/*`、`DouyinAppShell` 区分 |
| **STB** | STB 项目（第一代图床系统） | `/workspace/server`（Express/Mongo `server/src/`）+ `/workspace/view`（vite，build→`server/public`） | `:25519`，`stb.wo58.cn`；MongoDB；推送端点 `/api/parse/xhs-import/receive` |
| **NEWSQT（原 SQT/QTB）** | 第二代融合系统（**正式名 NEWSQT**）：把 STB + SQ 融合进同一套 FastAPI 程序 | `/workspace/xhs/backend/app/qtb/` + `.../qtb/fusion/`，复用 SQ 运行时 | 与 SQ 同库同端口；mode=legacy/shadow/primary；子路由 `/api/qtb/*` 与挂载的 STB `/api/*` |

系统代际与兼容红线（2026-12-10）：
- 现网并存两代：**第一代 = STB + SQ**（STB 图床 + SQ 社群，xhs 仓库）；**第二代 = NEWSQT**（原 SQT/QTB，STB+SQ 融合体，2026-12-13 正式更名）。
- 目标：NEWSQT 测试通过后上线，**替换掉第一代 STB+SQ**，此后由 NEWSQT 单程序同时服务两者。
- **第二代必须兼容第一代数据，不能断层**：融合层直接读 STB 的 MongoDB（库 `stb`，集合/字段名不变）与 SQ 的 MySQL（库 `spider_xhs`），沿用现有域名/端口/路径；禁止改库表结构或迁数据导致旧数据不可读。

改动前自检：
- 落在 `.../platforms/douyin`、`douyin-app-shell` → **SQ-DY**；落在 `.../platforms/xhs`、`adapters/xhs` → **SQ-RED**；落在 `server/`、`view/` → **STB**；落在 `backend/app/qtb/`、`qtb/fusion/` → **SQT/QTB**。
- SQ-RED 与 SQ-DY 共用数据库与运行时，改共享层（`models/`、`services/`、`api/notes.py`）会同时影响两模块。
- 对外展示名已统一为「社群 SQ」（`sq-hub`）；基础设施标识（`spider_xhs` 库名、`/opt/xhs`、`spider_xhs_refresh_token`）保持不变。

## 部署与排障补记（2026-12-01）

- tar 部署路径：本地带 `xhs/` 前缀，而服务器 `/opt/xhs` 下直接是 `backend/ frontend/`。打包用相对 `xhs` 的路径，或解压加 `--strip-components=1`；否则文件落到 `/opt/xhs/xhs/` 不生效。部署后 `grep` 关键串确认再 restart。
- 后端测试必须在 `/workspace/xhs` 下运行，在 `/workspace` 会 `ModuleNotFoundError: backend.app.core`。
- 服务 env 不在登录 shell：手动业务脚本读 `/proc/<MainPID>/environ` 注入；`systemctl show --value` 在 ssh 非交互下可能为空，用 `systemctl show ... -p MainPID | cut -d= -f2`。
- STB `images.date` 是 Date 类型：范围查询用 `new Date("...")`，用 `.getTime()` 数值比较恒为 0。
- 中间库 `duplicate` 状态表示 STB 按 `md5(url)` 判定已存在而 `skipped` 的重复图；不可记为 `published`，否则静默吃掉每日 30 条额度导致当天无新图。
- 草稿 `_schedule_items` 的 `source=auto` 依赖 `WechatAlbumBinding`；账号无绑定即报「当日无可用图片」。
- 2026-12-07 检查 STB Mongo 时发现存在 `READ_ME_TO_RECOVER_YOUR_DATA` 数据库（勒索软件遗留特征）；排查/清理前先确认备份与访问控制，勿直接删除。

## STB 运行与作者字段（2026-12-06）

- STB 仓库源码在 `/workspace/server`，线上运行副本在 `/opt/stb/server/src`（bind mount 到容器 `stb-app-1`，`node src/app.js`）。改完仓库需同步文件到 `/opt/stb/server/src` 再重启容器。
- 容器重启：`cd /opt/stb && docker compose -f docker-compose.yml up -d --force-recreate stb-app-1 proxy`；宿主机重启后普通 `docker start` 可能报 `RWLayer ... unexpectedly nil`，需 force-recreate。
- 图片作者字段：`Image` 模型新增 `authorName`/`authorId`；`storeXhsLink`/`storeXhsBackup`/`storeParseVideo` 均接收并写入，`xhs-import/commit` 与 `xhs-import/receive` 从 `note.author_name` 透传。SQ 侧 `sources._stb_item` 已读 `authorName` 输出 `author_name`。

## Telegram webhook 与 EdgeOne（2026-12-07）

- `xhs-down.wo58.cn`、`stb.wo58.cn` 走腾讯 EdgeOne（`*.eo.dnse5.com`）。Telegram 投递 webhook 会被 EdgeOne 重置（`getWebhookInfo.last_error=Connection reset by peer`），但本机 curl 公网地址正常。
- 原 bot webhook 被 `teleup.wo58.cn/index.php?act=webhook` 占用；SQ 接管后原样转发，转发地址存 `/opt/xhs/backend/app/storage/telegram_webhook_forward.json`。
- 绕过 EdgeOne：`tgdrive.wo58.cn` 直接解析到源站 `161.97.156.14` 且证书有效（2027-02 到期）。在 `/www/server/panel/vhost/nginx/tgdrive.wo58.cn.conf` 加 `location ^~ /api/telegram-sync/ingest-webhook/ { proxy_pass http://127.0.0.1:18000; }`，并让 `TELEGRAM_WEBHOOK_BASE=https://tgdrive.wo58.cn`。
- `xhs-all-in-one.service` 主 unit 与 `*.service.d` 目录均带 immutable 位，无法新建/修改 drop-in；持久 env 写到 `/opt/xhs/.env`（pydantic BaseSettings 读取，CWD 为 `/opt/xhs`），代码用 `Settings.telegram_webhook_base` 读取。
- 修改 nginx 后先 `nginx -t` 再 `systemctl reload nginx`；备份为 `*.bak.<ts>`。

## 小红书原图解析（2026-12-08）

- 同一 token 分属不同 CDN 形态，`ci.xiaohongshu.com` **必须带品类目录**：`/notes_pre_post/<id>`、`/spectrum/<id>`、`/note_pre_post_uhdr/<id>`；只拼裸 `/ <id>` 会 404（2026-12-10 已修，STB 与 SQ 两侧同步）。固定拼 `?imageView2/0/q/100!/format/jpg` 对部分形态可能 404，对部分会返回约 3.5MB 重编码图（真原图约 1.3MB）。
- `/api/media/xhs-original?token=<id>` 会 Range 探测多个 CDN 候选、取最大可用原图并缓存 7 天；后端解析入库用 `media_proxy.fetch_xhs_original(token)` 直接取字节，避免重解析帖子。
- 一刻相册直链接已实测可用并接入：`GET https://photo.baidu.com/youai/file/v2/download?fsid=<fsid>`（带 Cookie + `Referer: https://photo.baidu.com/`）→ JSON `{dlink}`（如 `nd7.baidupcs.com` 签名 URL，直链本身不再回传 Cookie）；`yike_sync.resolve_direct_link/fetch_fsid_bytes` 走此链路，`/api/media/yike-original?asset_id=` 一键回读原图（7 天磁盘缓存），media proxy / xhs-original / asset_downloader 源图失效时按 `source_url`（或 token 模糊匹配）自动从一刻回读。
- 原图下载慢的根因：STB 原图存放在 R2（`stbfile.wo58.cn`），该域名走 Cloudflare 直连时 `cf-cache-status: DYNAMIC`（不缓存），国内客户端拉 9.9MB 大图 TTFB 60s+；且小程序 `probeImageBytes` 用 `wx.getImageInfo` 整包下载只为取体积。
- 修复：`sources._ORIGINAL_PROXY_SUFFIXES` 加入 `stbfile.wo58.cn`，原图统一走 `/api/media/proxy`（EdgeOne 边缘缓存，`eo-cache-status: HIT`，TTFB 1s 级）；新增 `/api/media/size?url=`（服务端 HEAD 只回 `{size}`，带 `Cache-Control: max-age=3600`），小程序 `mediaSize` 先探体积、失败再退回整包下载。
- STB R2 上传（`server/src/utils/oss.js` `uploadToR2`）已写 `ContentType` + `Cache-Control: public, max-age=31536000, immutable`，使 `stbfile.wo58.cn` 直连也能被 Cloudflare 边缘缓存（否则对象无 cache-control 时 `cf-cache-status: DYNAMIC` 不缓存，9.9MB 大图 TTFB 60s+，回填后降到 1s 内）。
- 存量对象回填：脚本 `/tmp/opencode/r2_meta_backfill.cjs`（容内 `/app/server`，用 `CopyObjectCommand` + `MetadataDirective: REPLACE` 自拷贝补元数据，`CONCURRENCY=8`，约 46k 对象）；已确认 LIST 的 46k 对象原均无 cache-control。

## 原图下载源与字段（2026-12-09）

原图下载共 4 类来源，管理员模式下据此标注「下载源」：
- **一刻相册（n相册 / yike）**：`GET /api/media/yike-original?asset_id=`（fsid→dlink，7 天缓存）；字段 `assetId`、`n_synced`、`fsid`；仅 xhs 资源库已同步项。
- **Telegram 冷备**：`GET /api/media/telegram-original?album_id=&image_id=`；字段 `telegramOriginalFileId`（STB 元数据，优先）、`telegramFileId`、`telegramUrl`。
- **R2**：字段 `r2Url`（`stbfile.wo58.cn`），原图走 `/api/media/proxy?url=` 由 EdgeOne 缓存。
- **解析地址（小红书 token）**：`GET /api/media/xhs-original?token=`；字段 `sourceImageId`/`originUrl`/`originalUrl`。

`admin_original_from_source` 取源优先级：`telegramOriginalFileId` → xhs token（解析）→ 缓存 `originUrl` → 重新解析帖子。STB image 文档字段：`url`/`thumb`/`r2Url`/`originUrl`/`originalUrl`/`originalPath`/`telegramUrl`/`telegramFileId`/`source`/`platform`/`sourcePageUrl`/`sourceImageId`/`sourceImageCount`/`sourceIndex`/`size`/`width`/`height`。

管理员显示位置：前端 xhs 资源库图卡右上角徽标——Telegram（蓝色纸飞机，`/api/media/telegram-original`）、一刻相册（蓝色图片图标，点击跳 `yike-original`），`source`/`cloud` 标 R2/本地。小程序相册详情面板 `detail_fields` 仅「来源社群/来源链接」，不含下载源；「保存原图」走 `item.original_url`。

## 线上 SQ 部署差异与 refresh-url 524（2026-12-10）

- **生产 `/opt/xhs` 与仓库 HEAD 并不完全一致**：`backend/app/api/notes.py` 生产版缺少 `asset.xhs_token` 逻辑（库中 `note_assets` 也无 `xhs_token` 列），`backend/app/services/url_clean.py` 生产为 65 行旧版（`segs[-1]` 裸 token）。部署这两个文件时**必须以生产版为基础打补丁**，整份覆盖 HEAD 版会因引用不存在的 `xhs_token` 报错。其余 `media_proxy.py`/`yike_sync.py`/`asset_downloader.py`/`pc_api_adapter.py`/`apis/xhs_pc_apis.py` 生产与 HEAD 一致，可直接覆盖。
- **部署 SQ 的稳妥流程**：先 `cp -p` 备份到 `/opt/xhs/_deploy_bak/sqfix_<ts>/` 保留相对路径 → `tar xzf -C /opt/xhs` → `md5sum` 与本地比对 → `systemctl restart xhs-all-in-one.service` → 查 `journalctl` 无 Traceback、`curl` 首页 200。
- **refresh-url 524 根因**：`POST /api/notes/assets/{id}/refresh-url` 同步执行「重拉笔记详情（timeout 15s）+ 浏览器兜底（timeout 45s）」，叠加超过 EdgeOne 网关时限。头像 asset（`sns-avatar-qc.xhscdn.com/avatar/...`，公开不过期）也被走慢路。修复：头像直返、本地候选（webpic→sns-img、raw_json）前置、网络回退加 10s 总预算且浏览器兜底 12s；`get_note_info` 增加可选 `timeout` 形参。未鉴权请求应在 ~0.04s 返回 401，不再 524。

## 两代分库上传约定（2026-12-10）

- **第一代上传** → `https://gitee.com/tz520/stb`（当前 `/workspace` 整仓，origin 即此仓库）。
- **第二代上传** → `https://gitee.com/tz520/news-qtb`（仅 QTB 融合子集，独立新仓库）。
- news-qtb 仓库根结构：`backend/app/qtb/`（QTB 融合程序包）、`tests/backend/test_qtb_*.py`（回归测试）、`docs/sq-stb-fusion/`（融合规格），另加 `README.md`/`.gitignore`；使用说明见其 README。
- 推送用 Gitee 私人令牌经 `/root/.netrc` 鉴权，推送时 `git -c credential.helper= push`（禁用环境内置 helper 以走 .netrc）；令牌仅用于推送，勿回显或写入项目文件。

## 第二代测试栈与 sq.wo58.cn（2026-12-11）

- 第二代测试栈在 `/opt/qtb-test`：compose 服务 `qtb-app`（8000，镜像 `qtb-test-app`，构建上下文 `./src`）、`qtb-preview`（nginx，映射 `18001:80`，反代 `qtb-app:8000`）、`qtb-stbview`（18003）、`qtb-mysql`、`qtb-mongo`。源码 `/opt/qtb-test/src`（部署时等于 stb 提交 `61ae6bc`；按增量文件覆盖后 `docker compose build qtb-app && docker compose up -d && docker compose restart qtb-preview` 即可；容器重建后 nginx upstream 里的容器 IP 失效，必须 restart preview，否则 502（qtb-app 启动需 15-25s，重启后立即 curl 会 502，先 sleep 20+）。部署文件同步用本地 base64 编码、跳板解码写入（脚本模式 `/tmp/opencode/jump_run.sh < deploy.sh`）。
- 域名 `sq.wo58.cn`（→161.97.156.14）作为第二代入口：宝塔 vhost `/www/server/panel/vhost/nginx/sq.wo58.cn.conf` 将 `/` 与 `/api/` 反代 `127.0.0.1:18001`，含 `well-known/sq.wo58.cn.conf` 与 443 SSL；证书用 `acme.sh --issue -d sq.wo58.cn -w /www/wwwroot/sq.wo58.cn --keylength ec-256` 签发，安装到 `/www/server/panel/vhost/cert/sq.wo58.cn/{fullchain,privkey}.pem`，reload 用 `/www/server/nginx/sbin/nginx -s reload`。
- 融合视图：页面 `/admin?tab=fusion`；API `/api/qtb/stb/{overview,albums,albums/{id}/images}`，需管理员鉴权（未鉴权返回 401）。
- 一代完整站接入（2026-12-11）：一代 Vue 前端用内联环境变量构建 `cd view && VITE_BASE_URL=/stb-app/ VITE_SERVICE_BASE_URL=/api/stb npm run build`（默认输出 `../server/public`，构建前备份、部署后还原，避免污染一代常规构建），产物放 `/www/wwwroot/sq.wo58.cn/stb-app/`；vhost 增 `location /stb-app/`（root + try_files→`/stb-app/index.html`）与 `/stb-app/assets/` 长缓存。后端在 `/api/stb` 再挂一份 `qtb_stb_router`（`include_in_schema=False`），规避 SQ 同名 `/api/auth/login`、`/api/admin/users` 冲突。
- 一代前端适配：`view/src/main.ts` 全局 fetch 将同源 `/api/*` 改写为 `/api/stb/*`；`view/src/stores/axios.ts` 拦截器同样改写；`displayImageUrl` 用 `VITE_SERVICE_BASE_URL` 拼 `/images/display`；401 跳转按 `VITE_BASE_URL` 生成。QTB STB 模块「STB 首页」(`/stb/home`) 以 iframe 内嵌 `/stb-app/`，「打开一代完整站」新窗口指向同源 `/stb-app/`。
- 排障：`/stb-app`（无尾斜杠）在 161 上对该路径做 `return 301`/`rewrite` 会被前置 WAF 返回 444，勿加尾斜杠跳转；保留原状时该路径走 QTB 反代返回 200，规范入口统一用 `/stb-app/`。
- 排查注：本沙箱出口会按域名 Host 拦截直连 161 的 HTTP(S)（表现为 Empty reply 且 nginx 无访问日志）；验证外网改用跳板机 `120.77.79.132` 直接 curl，或看 Let's Encrypt HTTP-01 是否通过。

## QTB 二代移植与部署细节（2026-12-11）

- QTB 部署=本地 base64 编码改动文件 → 跳板解码写入 `/opt/qtb-test/src/<相对路径>` → `cd /opt/qtb-test && docker compose build qtb-app && docker compose up -d && docker compose restart qtb-preview`；容器重建后必须 restart preview（nginx upstream IP 失效否则 502），启动需 15-25s。
- 生产验证法（无 QTB 密码）：`docker exec qtb-test-app python -c` 内 `sign_access_token({'userId': str(user['_id']), 'role': user.get('role')})` 签 QTB token 调 `http://127.0.0.1:8000/api/stb/...`；SQ admin 直调法：`from backend.app.services.wechat import mini as mini_service; mini_service.admin_sq_qrcodes(db, {...})`。
- qtb-test-mongo 挂 volume，另有 `qtb-mongo-seed` 容器（mongorestore --drop stb.archive）；compose up 偶发触发 seed 重跑会把测试数据重置回种子态，测试数据用完即清理。
- 调试陷阱：tail/head 截断输出会误判（SSE 事件流、env 列表）；urllib.urlopen 在 status 与 read 各调一次会重发 POST；`urlparse` 属性是 `path` 非 `pathname`；Python 无 `str.trim()`；FastAPI 路由文件内函数引用（如 `_import_tasks_coll`）跨文件复制时易漏 import 导致 500。
- QTB 容器 XHS env：`XHS_API_BASE=http://172.19.0.1:18000`（XHS_ALL_IN_ONE 同宿主机网桥）、`XHS_ACCOUNT_ID=4`、`XHS_SERVICE_USERNAME=boy`、`XHS_SERVICE_PASSWORD`、`XHS_PUSH_SECRET`（均从 stb-app-1 env 取值写入 /opt/qtb-test/docker-compose.yml）。XHS 平台账号 cookies 失效时 QTB 侧报「Account has no cookies」（外部依赖，与一代同状况）。qtb-test-mongo 挂 volume，另有 `qtb-mongo-seed` 容器（mongorestore --drop stb.archive）；compose up 偶发触发 seed 重跑会把测试数据重置回种子态，测试数据用完即清理。
- 调试陷阱：tail/head 截断输出会误判（SSE 事件流、env 列表）；urllib.urlopen 在 status 与 read 各调一次会重发 POST；`urlparse` 属性是 `path` 非 `pathname`；Python 无 `str.trim()`；FastAPI 路由文件内函数引用（如 `_import_tasks_coll`）跨文件复制时易漏 import 导致 500；docker exec 内 heredoc 与外层 bash -s stdin 冲突（python 用 `-c` 单行）。QTB 后台线程调 `_handle_upload` 无 Request 对象：用 `class _XRequest: client = None` shim（同 upload.py `_ZipRequest` 模式）。
- 剩余 501（依赖未具备的底层能力，保留）：google-photos 接入三项、proxy/test（mihomo 控制器）、视频入库、AI 内容审核。cloud-import 五端点与 R2/B2 连通性测试的底层（b2storage 客户端）已具备（2026-12-11），可后续实现。

## Backblaze B2 接入（2026-12-11）

- QTB B2 图床已上线（提交 ba49fc3）：`b2storage.py`（boto3 S3 兼容客户端）+ upload.py b2 分支 + config.py b2 校验/测试 + delete_image.py 远端删除 + stb-storage-page.tsx 存储源管理页。桶 `xhs-down`（bucketId e61dfbf676896e5fa9290814，us-west-004）已设 allPublic，端到端验证通过：上传→url/thumb/originalUrl 落 B2→公网直读 200→删除同步删对象。publicBase 暂用 B2 直连域名，Cloudflare 前置域名 xhs-b2.wo58.cn 就绪后切换（仅 QTB 新上传使用，一代 R2 存量不动）。**（2026-12-12 核实：B2 源当前未在 storage.sources 启用、无图片落 B2，默认源已回 R2 `src_mutwagf0kcce63`；9792 张图全走 stbfile.wo58.cn。B2 直连域名 `https://xhs-down.s3.us-west-004.backblazeb2.com` 有效——403 为 list 被拒，对象可直读。）
- **B2 key 陷阱**：网页控制台显示的 keyID 与真实 applicationKeyId 格式差一位（网页 26 位 vs API 25 位），网页复制的 keyID 全部无效（bad_auth_token/SignatureDoesNotMatch）；必须用 native API `b2_create_key` 创建桶级 key（S3 兼容 API 只认桶级 key，Master Application Key 不支持 S3）。
- **B2 API 细节**：v3 authorize 响应 `apiUrl` 在 `apiInfo.storageApi.apiUrl`、token 在顶层；v2 端点（如 b2_update_bucket）必须请求 apiUrl 主机（用 api.backblazeb2.com 报 Wrong host name for request）且需带 accountId；设桶 public 用 v2 `bucketType: "allPublic"`（v3 无 public 字段，传了报 unknown field）。
- **b2sdk v3 API 坑（2.13.6 实测）**：`authorize_account(application_key_id, application_key)`（realm 是第三参，与 v2 相反，传反会把 key 当主机名报 MissingSchema）；`create_key(capabilities, key_name, bucket_ids=[...])`（列表非单值）；返回的 FullApplicationKey 用 `as_dict()['applicationKeyId'/'applicationKey']` 取值（无 application_key_id 属性）；`get_bucket_by_name` 桶不存在抛 `b2sdk.v3.exception.NonExistentBucket` 非返回 None；设 public 用 `bucket.update(bucket_type='allPublic')`。b2sdk 要求 certifi>=2026.10.19，pinned 的 certifi 已升 2026.11.20；requirements.pinned.txt 只在服务器维护（本地仓只有 requirements.txt）。
- **B2 工具端点**：POST /api/stb/admin/storage/b2/tools {action: test-native|create-key|set-public, masterKeyId, masterKey, bucket}——主密钥仅随请求使用不落库；storage_test 的 b2 分支 S3 失败时会用 native 授权诊断并提示「主密钥不支持 S3，请用工具创建桶级密钥」。前端 B2 表单含主密钥工具区。
- **161 磁盘**：/opt/mag 是用户自己的 B2 图片服务（b2_images.py 常驻，data 102G + tmp_b2img 6.1G），不是垃圾勿清理；磁盘 91% 时 build 会极慢/卡死，清理只动可再生缓存（builder prune）。
- **旧图缩略图丢失事件（2026-12-12）**：R2 默认源配置前（11 月中旬前）上传的 3110 张图 thumb 存相对路径 `/uploads/thumbnails/...`，本地文件在 qtb-app 容器重建时丢失（storage 目录非 volume），全站相册页破图。修复：容器内跑脚本从 R2 原图（filePath 为 key）/ Telegram url 重新生成缩略图（原图 1/2 尺寸、quality 80、格式按原 thumb 扩展）put 回 R2 `uploads/thumbnails/<名>` 并把 thumb 改写为 `https://stbfile.wo58.cn/...`；3057 张成功，53 张 Telegram 源原图已失效（下载非图片）无法恢复。容器内跑脚本要 `PYTHONPATH=/app`（脚本模式 sys.path[0] 是脚本目录）。默认源已切 B2，新上传落 B2 不受容器重建影响。


## QTB 正式接管切流（2026-12-12）

- 宝塔 nginx 改两处 proxy_pass 后 `nginx -s reload`（配置先备份到 161 `/root/nginx-backup-20261212/` 与沙箱 `.monkeycode-tmp-files/nginx-backup-20261212/`，含 stb/xhs-down/sq 三个 conf + nginx -T 全量 dump，回滚=覆盖 conf + reload）：
  - `stb.wo58.cn.conf`（含 mpic.dhso.top、stb.dhso.top）：`location ^~ /` 25519 → **18003**（stbview）
  - `xhs-down.wo58.cn.conf`（含 sqzh.wo58.cn、xhs-down.dhso.top）：`location ^~ /` 18000 → **18001**（qtb-preview）；`/mag/*`→18083、`/aria/`→6800 不动
- 切流后线上验证：stb 首页 200（title「Stb图床」）、`/api/stb/public/albums/allow-tourist-upload` 200；xhs-down tabbar 200、/api/stb 200、/mag 200。sq.wo58.cn 本机 200（沙箱直连其 443 报 SSL_ERROR_SYSCALL 是沙箱网络问题，服务正常）。
- **stbview 502 陷阱**：qtb-app 容器重启换 IP 后，stbview（2 天前启动）nginx 缓存旧 upstream IP → /api/ 502，`docker restart qtb-test-stbview` 即恢复；preview 同理。
- 一代服务保留运行作回滚：`xhs-all-in-one`（18000，systemd，/opt/xhs）、`stb-app-1`（25519 容器，Express）+ `stb-proxy-1`（mihomo 7890/9090）。切流后已无外部流量。
- 图床域名区分：`stbfile.wo58.cn`=R2 桶 stb（默认源，9792 张存量）；`xhs-b2.wo58.cn`=B2 规划前置域名（未生效）；B2 直连 `xhs-down.s3.us-west-004.backblazeb2.com`（有效未启用）。
- 域名→后端速查：sq.wo58.cn→18001（直连无 CDN）；xhs-down.wo58.cn→EdgeOne→161 宝塔 nginx；stb.wo58.cn→EdgeOne→161 宝塔 nginx。

## B2 直链正式启用（2026-12-12）

- **方案定型**：xhs-b2.wo58.cn 的 CF 回源是 B2 native 下载节点（fXXX.backblazeb2.com），URL 必须带 `/file/{桶名}/` 前缀。publicBase 设为 **`https://xhs-b2.wo58.cn/file/xhs-down`**，上传生成 `https://xhs-b2.wo58.cn/file/xhs-down/<key>`，CF→native 节点路径对齐 200。参考样例：`b2.wo58.cn/file/gay-photo/...`（同格式，且 b2.wo58.cn 也能读 xhs-down 桶——native 下载按路径桶名路由与域名无关）。
- B2 源已设为**默认存储源**（`src_b2qtb01`，storage.type=b2），新上传走 B2；R2（stbfile.wo58.cn）保留为可选源，存量图不动。桶级密钥 `qtb-s3`（keyID 已脱敏）继续有效。
- 端到端验证通过：上传→url/thumb 落 xhs-b2.wo58.cn→公网直读 200→删除记录同步删 B2 对象。**注意**：CF 对 200 响应有边缘缓存（Cache-Control immutable 一年），删除对象后 CDN 侧仍可读到缓存直到过期，需立即下架得去 CF purge。
- **修复线上 500**：`POST /api/stb/admin/config` 因 configs 子文档（storage.sources/smtp.templates/parse.rules）残留 mongo 自动生成的 ObjectId，FastAPI jsonable_encoder 序列化崩溃（`'ObjectId' object is not iterable`）。mongosh 读取后 delete 子文档 _id 再 replaceOne 修复。排查法：容器内 `-c` 单行用 FakeRequest 直调路由函数（heredoc 与 jump_run.sh stdin 冲突不可用）；TestClient 复现序列化栈最快。
- 排障链：B2 404 JSON `{"code":"not_found"}` = native 节点路径缺 /file/前缀；S3 XML 404 = 桶/key 错。f004.backblazeb2.com/file/xhs-down/ 与 xhs-down.s3.us-west-004.backblazeb2.com/ 两种直连均可公开读（allPublic）。

## 一刻同步 cookie 修复（2026-12-12）

- 现象：yike 同步每 5 分钟报 `errno=-6`（认证失败）。根因：yike_sync_settings 表 id=2 的 cookie_encrypted 是**其他服务用不同密钥加密的 Fernet token**（gAAAAAB 前缀），xhs/QTB 的 decrypt_text 解不开 → get_cookie 异常返回空 cookie → errno=-6。用户口中的「在 mag 设置 cookie」与一刻同步无关（/opt/mag 代码无 yike）。
- 修复：用一代 `backend.app.core.security.encrypt_text`（SECRET_KEY 派生 Fernet）加密用户新 cookie 写入系统 MySQL 与 qtb-mysql 的 yike_sync_settings（id=2，enabled=1），roundtrip 验证通过；get_album_detail 实测有效（「SQ相册库」album_id 3633993379688873735，list_albums 100 个相册）。
- 修复后同步恢复，剩余告警为业务级：部分小红书源图 `ci.xiaohongshu.com/note_pre_post_uhdr/...` 404（素材本身失效，3 次重试后跳过），非机制问题。
- cookie 等敏感值经 base64 包裹传输，不落代码仓/聊天输出。

## 第二代正式更名 NEWSQT（2026-12-13）

- 代际定义（用户确认）：**第一代 = STB + SQ**（两者共同组成一代）；**第二代 = 原 QTB/SQT → 正式名 NEWSQT**。
- 部署栈已整体更名，旧 `/opt/qtb-test` 目录已不存在，下文旧路径按映射替换：
  - 目录 `/opt/qtb-test` → `/opt/newsqt`；compose 顶层 `name: newsqt`。
  - 服务/容器 `qtb-app|qtb-mysql|qtb-mongo|qtb-preview|qtb-stbview` → `newsqt-app|newsqt-mysql|newsqt-mongo|newsqt-preview|newsqt-stbview`；镜像 `qtb-test-app` → `newsqt-app`。
  - 配置 `qtb-override.yaml` → `newsqt-override.yaml`；`qtb-stbview.conf` → `newsqt-stbview.conf`；`CONFIG_FILE=/app/config/newsqt-override.yaml`。
  - nginx 上游 `qtb-app:8000` → `newsqt-app:8000`（nginx.conf、newsqt-stbview.conf）；env `XHS_MEDIA_BASE`/`STB_BASE_URL` → `http://newsqt-app:8000`。
  - 数据卷保留：compose 显式 `name: qtb-test_qtb_*` 复用原卷（uploads 17 文件等在）；`docker volume ls` 里仍是 `qtb-test_*` 名字属正常，勿重建。
- 端口不变：preview 18001、stbview 18003；newsqt-app 连系统库 `172.20.0.1`、系统 mongo `mongodb:27017/stb`。
- 域名与代际：`xhs-down.wo58.cn` 经 EdgeOne→161 反代 18001 = **NEWSQT（二代）**，页面构建 index-C4PDxmZY.js；`login.dhso.top` 已于 2026-12-13 由 18000 切到 **18001（NEWSQT）**，构建对齐 index-C4PDxmZY.js（备份 login.dhso.top.conf.bak.*，nginx -t 通过后 reload）。一代旧入口 18000（/opt/xhs，index-DMaAhTSR.js）仅留作回滚。
- 小程序「AppSecret 解密失败」根因与修复（2026-12-13）：系统库 `wechat_accounts.app_secret_enc` 全部是用**默认密钥 `dev-only-change-me`** 加密的（5 条只能用该 key 解，NEWSQT 现用 override 的 `security.secret_key` 另一把解不开→InvalidToken→小程序 `/api/wechat/mini/login` 400）。已用「默认 key 解→NEWSQT 当前 key 重加密」修复 5 条并往返校验；旧密文备份在表 `wechat_accounts_secret_bak_20261213`。回验 `mini._config(db)` 返回 app_id wx65df39b8ac301dd3 / secret len 32。**加密密钥需统一**：get_fernet 取 `security.fernet_key` 或由 `security.secret_key` 派生（xhs/backend/app/core/security.py:138），换 key 会导致旧密文全 InvalidToken，改 key 前必须重加密受影响字段。
- 内容库偶发「请求失败，请稍后重试」：前端全局拦截器 `frontend/src/lib/api.ts:265` 在错误体无字符串 detail 时回退此提示；触发源是缩略图 `/api/notes/assets/thumb`（`notes.py:1361` 远端抓图失败/超时→502）与「已推STB」`/api/xhs/crawl/stb-albums`（`crawl.py:1197` 自调用 STB 超时→502），经 EdgeOne 的 xhs-down 慢请求还会被边缘超时回 502。属上游偶发超时，重试可恢复。
