# 项目总览（Agent 启动必读）

> 用途：每次 Agent 重启／新会话，**先读本文件**，再读 `MEMORY.md` 与相关 spec，然后继续任务。
> 本文件只放**稳定事实**（身份、架构、环境、部署、硬约束）。易变的进度与待办放到 `MEMORY.md` 的 Progress 或对应 spec，避免本文件频繁失配。
> 最近校准：2026-11-29，Git HEAD `73207fa`。

---

## 1. 一句话定位

一个 monorepo 同时承载两套系统：
- **STB**：图床 + 多平台内容中台（Node/Express + MongoDB + Vue3）。
- **SQ（社群 SQ）**：小红书/抖音/微信/微博等平台的内容采集、改写、发布与运营工作台（Python FastAPI + React），并配有 Android 双端 APP、微信小程序、公众号能力。

两套系统通过 HTTP 契约协作：STB 调 `XHS_API_BASE`，SQ 回调 STB 导入接口。

---

## 2. 项目唯一名称对照（改动前必须先确认目标）

| 唯一名称 | 含义 | 代码路径 | 运行时标识 |
|---|---|---|---|
| **SQ（总称）** | xhs monorepo，health `sq-hub` | `/workspace/xhs` | `/opt/xhs`，`127.0.0.1:18000`，`xhs-down.wo58.cn`；别名 `sqzh.wo58.cn` |
| **SQ-RED** | 小红书模块 | `xhs/backend/app/api/platforms/xhs/`、`adapters/xhs/`、`frontend/src/pages/platforms/xhs/` | API `/api/xhs/*`、`/api/notes/*`；路由 `/platforms/xhs/*` |
| **SQ-DY** | 抖音模块（与 SQ-RED 同仓库同端口） | `xhs/backend/app/api/platforms/douyin/`、`frontend/src/pages/platforms/douyin/` | 仅靠 `/api/douyin/*`、`/platforms/douyin/*`、`DouyinAppShell` 区分 |
| **STB** | 独立仓库，图床+中台 | `/workspace/server`（Express/Mongo）+ `/workspace/view`（Vite/Vue3，build→`server/public`） | `127.0.0.1:25519`，`stb.wo58.cn` |
| **SQ 后台** | 管理端前端 | `xhs/frontend` | 同 `:18000` 静态资源 |
| **SQ 管理端 APP** | Android | `xhs/android` | `com.shequn.quicksave` |
| **用户端 APP** | Android | `xhs/android` `:user` | `com.shequn.gallery` |
| **小程序** | 微信小程序 | `xhs/miniprogram` | AppID `wx65df39b8ac301dd3` |

自检：路径落在 `server/`、`view/` → STB；落在 `xhs/` → SQ（再按 platform 子目录细分 RED/DY）。共享层（`models/`、`services/`、`api/notes.py`）改动会同时影响 RED/DY。

---

## 3. 架构速览

- **STB**：Express + Mongoose（库 `stb`，容器名 `mongodb`）+ Vue3/Vite。存储源含 Telegram、GitHub、S3/R2/OSS/COS/Kodo、WebDAV、FTP/SFTP；含鉴黄、水印、缩略图、统计。Docker `stb-app-1`，端口 `:25519`。
- **SQ 后端**：FastAPI + SQLAlchemy2，MySQL（库 `spider_xhs`），生产 `/opt/xhs`，venv `/opt/xhs/venv`，systemd `xhs-all-in-one.service`，端口 `18000`。含平台适配层、采集/改写/发布、微信生态（公众号/小程序/素材/草稿）、矩阵与统发、一刻相册同步。
- **SQ 前端**：React19 + Vite + Tailwind，源码在 `xhs/frontend/src`，**以服务器 `npm run build` 产物为准**。
- **微信生态**：公众号发布走 freepublish（cover 永久素材 `add_material`，content 走 `uploadimg`）；小程序登录含 alogin / 公众号 6 位码；站内通知 `/wechat/mini-notices`。
- **统发/矩阵**：开源引擎 `social-auto-upload`（vendor 于 `backend/vendor/social_auto_upload/`），首期平台 公众号/小红书/微博/抖音；矩阵公开页 `/matrix` + 后台 `/matrix/admin`；统发 `/unified-publish`、入口 `/platform-select`。
- **一刻相册**：SQ/STB 新图**出站推送**到百度一刻相册（`yike_sync.py`），默认 `album_id=3633993379688873735`，cookie 后台可更新。
- **云存**：Cloudflare R2（`r2-down.wo58.cn`），Telegram 作为存储源/同步通道。

详细架构见 `.monkeycode/docs/ARCHITECTURE.md`；接口清单见 `.monkeycode/docs/INTERFACES.md`；模块说明见 `.monkeycode/docs/模块/`。

---

## 4. 环境与端点（不含密钥）

- **本机出口公网 IP**：`47.93.229.250`；境外与目标裸 IP 中间设备黑洞，国内站可直连。
- **生产服务器**：`161.97.156.14:22590`（scp 用大写 `-P 22590`）。
- **跳板**：`120.77.79.132:29035`（root）。跳板持有目标私钥 `/root/vm_key_target`。
  - 密钥材料仅保存在本地／跳板，**不写入本仓库、不贴聊天**。
- **通路脚本**：`/tmp/opencode/jump_run.sh`（走 stdin，命令用 heredoc 传入，argv 被忽略）、`/tmp/opencode/jump_only.sh`（仅 `ssh … bash -s`，不能传文件）。
  - 起跳前先 `mkdir -p /tmp/opencode`；`jump_run.sh` 禁止在 heredoc 内嵌套推文件。
- **时区**：北京时间 UTC+8。
- **数据库/密码/Token**：一律从服务器本地配置或密钥文件读取，**禁止写入仓库或在对话中回显**。

---

## 5. 构建 / 部署 / 发布（硬流程）

- **直接更新部署**：改完立即部署 → `git commit` push Gitee（`https://gitee.com/tz520/stb.git`，main，仓库根 `/workspace`）→ conventional commits。
- **禁并行 deploy，串行执行**。
- **后端打包**：从 `/workspace/xhs` 打 `backend/…` 前缀 tar，解到 `/opt/xhs`。
- **前端打包**：从 `/workspace/xhs/frontend` 打 `src/…` tar，解到 `/opt/xhs/frontend`（保留 `node_modules`）；**TS 构建以服务器 `/opt/xhs/frontend npm run build` 为准**。
- **服务器 `/opt/xhs` git 停旧提交且含本地改动**：**不要** `git pull/reset`；按文件覆盖后 restart。
- **scp/tar 后必须 md5 比对**；空 tar（45 字节）= 路径错。
- **重启后 5–10s 应用才起**，health 可能短暂 000 再 200。
- **部署前断言 marker 再 restart**；响应式验证 health + openapi（正确路径 `/openapi.json`，`/api/openapi.json` 为 404）。
- **迁移**：生产用服务启动时 `_run_alembic_migrations()`；**生产禁止全量 `alembic upgrade head`**（旧链会断），新表用 `Base.metadata.create_all(checkfirst=True)`；加列用 inspector + 幂等 ALTER；MySQL 的 TEXT/BLOB/JSON **不能有 DEFAULT**（`server_default=""` 也会炸 DDL）。
- **STB 部署**：Docker Compose（`app` + `mongodb` + `proxy` + `parse-video`）。
- **Android 发布**：`:app preBuild` dependsOn `bumpVersion`；发布前用 aapt 读实际 versionCode；`FORCE=1 bash scripts/publish-apk.sh`；编译 background 限内存约 45–50%。
- **APK/CDN**：同名 URL 缓存约 1h，新包用 `-r1`/`-r2` 或新文件名；`gallery-version.json` / `version.json` 须 cache-bust 验证；EdgeOne 超时 524。
- **小程序上传**：`cd xhs/miniprogram && MINI_APPID=… MINI_PRIVATE_KEY_PATH=… MINI_VERSION=… MINI_DESC=… MINI_ROBOT=1 npm run upload`；miniprogram-ci 拒 `?.`/`??`。
- **磁盘清理口径**：可清 journal、`/tmp` 大垃圾、docker builder cache、apt cache、`dl/` 旧 APK（保留最新 quicksave×3 + gallery×2 + 两份 version json）；业务发布物与在线依赖不删。
- **85% 内存规则**按 `free` 的 Total Mem（约 7965MB）计算；编译/Java 走 background terminal 并先 `background_terminal_list`。

---

## 6. 硬约束（Do / Don't）

**Do**
- 新增需求先走 feature-design：出 spec + ≤3 问确认后再改码；方向性/大功能先给设计摘要+提问确认。
- 用户端 APP 升级必须递增 versionCode（现网 1.0.5/code=5，下次 1.0.6/code=6）。
- 发布元数据直接写盘：`dl/version.json`、`gallery-version.json`（chmod 644）。
- 小程序每次改动默认走 `npm run upload` 提交体验版，并递增 `config.js` 与 `package.json` 版本。
- 小范围验证优先分文件跑 `pytest`（全量 `xhs/tests/backend` 会超时）。

**Don't**
- 不提交 untracked：`data/`、`.agents/`、`.opencode/`、`skills-lock.json`、`.monkeycode-tmp-files/`；`.monkeycode/specs/` 部分需显式 add。
- 不在服务器 `/opt/xhs` 做 `git pull/reset`。
- 不并行 deploy。
- 不执行删除类命令；不跑长时间驻留命令（用 background terminal）；不装第三方 Agent／保活工具／网站面板；不建网络隧道或流量转发。
- 不把 DB/Mongo 密码、`XHS_PUSH_SECRET`、`.env`、LLM Key 写入仓库或回显。

---

## 7. 当前阶段（易变，详见 MEMORY.md Progress）

已上线主干：账户矩阵 + 账号互绑 + 统发（公众号/小红书/微博/抖音，屏蔽快手）P0–P5；一刻相册/版权/套壳/定时任务；双 APP 埋点；用户端 APP 1.0.5；小程序 2.9.42。

进行中（2026-11-29）：
1. 统发微信 `invalid media_id` + IP 白名单（`invalid ip 161.97.156.14 … not in whitelist`）。
2. 统发前端与矩阵无关联展示。
3. 统发发送模板（新需求，先 spec）。
4. 统发新增 X / Instagram。
5. SQ→一刻相册同步失败：`addfile: errno=2`（百度 ENOENT，fsid 实体不存在）+ 上传 `c3.pcs.baidu.com` 超时 + media/proxy 对 `ci.xiaohongshu.com` 403。
6. 草稿标题日期后不自动生成副标题/内容（user3 已有默认模型，查调用链）。

---

## 8. 详细文档索引

- `.monkeycode/MEMORY.md`：行为指令 + 项目知识 + 命名对照 + Progress/待办（最权威、更新最频繁）。
- `.monkeycode/docs/ARCHITECTURE.md`、`INTERFACES.md`、`DEVELOPER_GUIDE.md`、`INDEX.md`。
- `.monkeycode/docs/模块/`：STB 前后端、XHS 前后端、平台适配层、部署运维。
- `.monkeycode/docs/专有概念/`：STB 相册与存储组、云存与 R2、任务与调度、内容与素材、小程序广告解锁。
- `.monkeycode/specs/<feature>/`：`requirements.md` + `design.md` + `tasklist.md`。
