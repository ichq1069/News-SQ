# AI 接手开发指南：STB / SQ / QTB

你（AI 助手）将在 DSH 开发环境中继续本项目的开发。按顺序完成下面步骤：获取代码、阅读上下文、启动服务，然后等待用户下达具体开发任务。

## 2026-12-14 最新状态（务必先读）

- 命名与代际：第二代系统已由 QTB/SQT 更名 **NEWSQT**。161 上 `/opt/newsqt`，容器 `newsqt-app` / `newsqt-preview`（内部 8000，对外 18001），镜像 `newsqt-app:latest`（旧文档里的 qtb-test 即此栈）。
- 当前在手任务：公众号「码类消息（6 位登录码 / U 失败码）缺 UnionID」修复。已改为**同步回查 user/info（限 3 秒）+ 被动 XML 回复 + 进程启动预热**，热更新上线并 `docker commit` 固化，且已同步进 `gitee.com/tz520/news-qtb`（提交 `6d447ae`）。
- **工作区有未提交改动**：`xhs/backend/app/services/wechat/messages.py`（即上述同步版）。接手前先 review，再提交 `fix(wechat): ...`。
- 共用运行时：`backend/app/services/wechat/` 是线上第二代直接复用的共用运行时，源码在 stb 仓；`news-qtb` 仓只镜像 `backend/app/qtb/`，本次已把聊天运行时一并纳入 news-qtb。
- 已知遗留：账号2「特控」缺 `user/info` 权限(48001)，需在公众号后台开「用户管理/网页授权」权限才能完成公众号登录；account5 图源缺失 + token IP 白名单；Docker 孤儿容器 `c44453d3` 清理待确认。
- 访问与部署：161 通过跳板 SSH 访问，部署走热更新（`docker cp`+`restart`+`docker commit`），完整细节见 `.monkeycode/MEMORY.md`。
- 注意：根目录 `HANDOFF.md` 目前**未被 git 跟踪**，从 Gitee 新克隆不含它。交接前请 `git add HANDOFF.md AI-HANDOFF.md && git commit && git push`。

## 第一步：获取代码

优先 Gitee 克隆（需账号有 tz520/stb 权限）：

```bash
git clone https://gitee.com/tz520/stb.git ~/stb
cd ~/stb
```

Gitee 不可用或需要完整交接历史时，用 B2 移交包（含完整 .git 与全部文档）：

```bash
curl -o handoff.tar.gz.enc 'https://s3.us-east-005.backblaze.com/agent-handoff/workspace-handoff-v2.tar.gz.enc?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=0046db669ef99840000000026%2F20261212%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261212T110743Z&X-Amz-Expires=604800&X-Amz-SignedHeaders=host&X-Amz-Signature=d37b672189572418903f372ba6f4efc6dc4fed5334e64808920ef9260aa9587c'
openssl enc -d -aes-256-cbc -pbkdf2 -pass pass:mm949389 -in handoff.tar.gz.enc | tar -xz
```

## 第二步：阅读上下文（必须，按顺序）

```bash
cd ~/stb
cat HANDOFF.md
cat .monkeycode/MEMORY.md
```

- `HANDOFF.md`：项目总纲——目录结构、B2/图床凭证、161 生产部署流程、各系统关系、踩坑记录
- `.monkeycode/MEMORY.md`：运维知识库——构建命令、部署步骤、故障排查链、协作规范

读完这两份再动手。文档中的凭证（B2 key、服务器密码）仅用于本项目的部署与开发，禁止提交到任何仓库或输出到聊天。

## 项目全貌

一个 Git 仓（`gitee.com/tz520/stb`，main 分支）承载三代系统：

| 系统 | 位置 | 技术栈 | 端口 | 说明 |
|------|------|--------|------|------|
| STB | 仓库根目录（`server/`、`view/`） | Express + MongoDB，前端 view 构建产物挂 server/public | 25519 | 一代：节点管理与内容发布 |
| SQ | `xhs/`（`main.py`、`apis/`、`spider/`、`xhs_utils/`） | Python + MySQL（库 `spider_xhs`） | 8000（生产 18000） | 二代：社群爬虫与素材库 |
| QTB | `xhs/backend/`（FastAPI，核心模块 `app/qtb`）+ `xhs/frontend/`（React + TS） | FastAPI + React，MySQL `spider_xhs`，B2 图床 | 8000 / 5173 | 三代：图文发布、B2 图床、缩略图 |

关系：STB 与 SQ 的数据被 QTB 直接读取（STB Mongo 库 `stb`、SQ MySQL 库 `spider_xhs`）。QTB 是当前主力开发对象，SQ 仓同服务承载。

生产部署（161.97.156.14，宝塔 nginx + EdgeOne CDN，2026-12-12 已完成 QTB 接管）：

| 域名 | 回源 | 说明 |
|------|------|------|
| sq.wo58.cn | 127.0.0.1:18001（qtb-test-preview） | QTB 二代站，直连无 CDN |
| xhs-down.wo58.cn / sqzh.wo58.cn / xhs-down.dhso.top | `/`→18001（QTB）、`/mag/*`→18083（独立图床）、`/aria/`→aria2 | 小程序 apiBase，已切 QTB |
| stb.wo58.cn / mpic.dhso.top / stb.dhso.top | 127.0.0.1:18003（qtb-test-stbview） | STB 图床站，已切 QTB（/api/stb 前缀） |

- 图片存储：R2 桶 `stb`，公开域名 `https://stbfile.wo58.cn`（存储源配置在 Mongo `stb.configs` 的 storage.sources）
- 一代服务（xhs-all-in-one 18000、stb-app-1 25519）保留运行但已无外部流量，仅作回滚备份；nginx 配置备份在 161 `/root/nginx-backup-20261212/`
- qtb-test 容器栈在 161 `/opt/qtb-test/`（compose：app/mongo/mysql/preview/stbview）；注意 qtb-app 重启换 IP 后需 `docker restart qtb-test-stbview qtb-test-preview` 刷新 nginx 对 upstream 的 DNS 缓存

另有独立子仓 `gitee.com/tz520/news-qtb`（QTB 子集镜像，按需同步）。

## 第三步：启动开发环境

### QTB / SQ（xhs/）

```bash
cd ~/stb/xhs

# 数据库：默认 MySQL（localhost:3306，用户 spider_xhs，库 spider_xhs）
# 本地无 MySQL 时编辑 config/default.yaml 将 database.type 改为 "sqlite"
pip install -r requirements.txt
uvicorn main:app --port 8000

# 前端（新终端）
cd frontend
npm install
npm run dev
```

- 后端 API `http://localhost:8000`，前端 Dev `http://localhost:5173`（CORS 已配）
- 配置文件：`config/default.yaml`（本地）/ `config/production.yaml`（生产）

### STB（仓库根）

```bash
cd ~/stb
docker run -d -p 27017:27017 --name stb-mongo mongo:7
cd server
pnpm install
printf 'MONGODB_URI=mongodb://localhost:27017/stb\nJWT_SECRET=dev-secret\n' > .env
pnpm dev
```

- 服务端口 25519；前端构建：根目录 `pnpm build`（产物进 `server/public`）

## 开发规范（必须遵守）

- 提交信息格式：`type(scope): 中文描述`（如 `feat(qtb): 新增缩略图重建`）
- 只 `git add` 目标文件，禁止 `git add .` 后整仓提交
- 推送：`git -c credential.helper= push origin main`
- 禁止修改 STB Mongo 与 SQ MySQL 的表结构（二代只读直连）
- 首页必须对外可访问、非 iframe 嵌套
- 前端构建统一放 GitHub Actions（如项目配了 CI），本地只做开发验证
- 不执行任何安全攻击类操作（扫描、利用、隧道、代理转发等）

## 部署（生产在 161 服务器）

本地开发完成并 push 到 Gitee 后，按 `HANDOFF.md` 中的流程部署到 161（base64 同步源码 → `docker compose build qtb-app` → `up -d` → `restart qtb-preview`，重建后必须 restart preview，启动需 15-25 秒）。

## B2 图床（QTB 专用）

- 桶 `xhs-down`（public，图床）、`agent-handoff`（私有，移交包）
- 下载 key 与 SigV4 签名方法见 `HANDOFF.md`
- 预签名 URL 必须用 SigV4（boto3 `Config(signature_version='s3v4')`），SigV2 会 401

## 验证清单

完成环境恢复后自检：

1. `git log --oneline -5` 能看到最近提交（仓库完整）
2. `uvicorn` 启动无报错，`curl http://localhost:8000/docs` 返回 200
3. `npm run dev` 启动，浏览器访问 5173 正常渲染
4. 三个问题能从文档中直接回答：QTB 图床用哪个 B2 桶？161 部署用什么命令？SQ 的 MySQL 库名？
