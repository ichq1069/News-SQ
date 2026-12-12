# DSH 拉取与继续开发本项目指南

DSH（@deepseek-ai/dsh）是 DeepSeek 的 AI 编码工具，dsh-docker 将其容器化部署，内置 Node/Go/Rust/pnpm/Python 完整开发环境。本文档用于在任意 Linux 服务器（或本机）拉取 DSH 并继续 QTB/STB 项目开发。

## 1. 前置要求

- Linux x86_64，Docker 24+ 与 Docker Compose v2
- 2 核 4G 内存以上
- DeepSeek API Key（自行在 platform.deepseek.com 申请，DSH 运行必需）
- 国内网络建议先配 Docker 镜像加速（安装脚本会从 Docker Hub 拉基础镜像）

## 2. 拉取并安装 DSH

```bash
# 通过国内加速拉取安装脚本
curl -fsSL https://ghfast.top/https://raw.githubusercontent.com/reina0721/dsh-docker/main/install.sh -o /tmp/dsh-install.sh

# 非交互安装（目录 /data/dsh-docker，Web 端口 3080，监听全部网卡）
bash /tmp/dsh-install.sh \
    --dir /data/dsh-docker \
    --port 3080 \
    --bind 0.0.0.0 \
    --mirror cn \
    --admin admin \
    --password 'ChangeMe_2026abc' \
    --yes
```

说明：

- `--mirror cn` 走国内加速下载 dshctl 与依赖
- `--variant dev` 为默认完整开发环境（含 Node、Go、Rust、pnpm、Python）；轻量场景可加 `--variant slim`
- 密码最少 12 位，上例仅作占位，请自行替换
- 安装完成后访问 `http://<服务器IP>:3080`，首次登录用上面设置的 admin 账号
- 仅本机使用可去掉 `--bind 0.0.0.0`（默认只监听 127.0.0.1，更安全）

## 3. 配置 DeepSeek API Key

登录 DSH Web 后进入设置页，填入自己的 DeepSeek API Key（`sk-` 开头）。Key 由 DSH 容器自己保存，与本项目仓库无关，不要提交到任何仓库。

## 4. 获取本项目代码

进入 DSH 的终端（Web 内置终端或 `docker exec -it <容器名> bash`），二选一：

### 方式 A：Gitee 克隆（推荐，日常开发）

```bash
git clone https://gitee.com/tz520/stb.git ~/stb
cd ~/stb
```

仓库结构：

- 根目录：STB（Express + MongoDB，`server/src`，前端产物挂 `server/public`）
- `xhs/`：QTB（FastAPI + React，`backend` + `frontend`）
- `view/`：STB 前端源码

### 方式 B：B2 移交包（含完整 git 历史与交接文档）

```bash
# 下载（URL 为 B2 SigV4 预签名，7 天有效，过期需重新生成）
curl -o handoff.tar.gz.enc 'https://s3.us-east-005.backblaze.com/agent-handoff/workspace-handoff-v2.tar.gz.enc?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=0046db669ef99840000000026%2F20261212%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261212T110743Z&X-Amz-Expires=604800&X-Amz-SignedHeaders=host&X-Amz-Signature=d37b672189572418903f372ba6f4efc6dc4fed5334e64808920ef9260aa9587c'

# 解密并解压（密码 mm949389）
openssl enc -d -aes-256-cbc -pbkdf2 -pass pass:mm949389 -in handoff.tar.gz.enc | tar -xz
```

## 5. 恢复项目上下文（重要）

开发前先读两份文档，全部项目知识、部署流程、踩坑记录都在里面：

```bash
cd ~/stb
cat HANDOFF.md
cat .monkeycode/MEMORY.md
```

- `HANDOFF.md`：项目结构、B2/图床配置、161 部署流程、凭证位置
- `.monkeycode/MEMORY.md`：运维知识库（构建、部署、排查、协作规范）

## 6. 本地启动开发环境

### QTB（xhs/）

```bash
cd ~/stb/xhs

# 后端：默认连 MySQL（localhost:3306，库名 spider_xhs），本地开发可切 SQLite
# 编辑 config/default.yaml：database.type 改为 "sqlite"
pip install -r requirements.txt
uvicorn main:app --port 8000

# 前端（新终端）
cd frontend
npm install
npm run dev
```

- 后端 API：`http://localhost:8000`
- 前端 Dev：`http://localhost:5173`（已配 CORS）

### STB（根目录）

```bash
cd ~/stb
# 需要 MongoDB：docker run -d -p 27017:27017 mongo:7
cd server
pnpm install
echo 'MONGODB_URI=mongodb://localhost:27017/stb' > .env
echo 'JWT_SECRET=dev-secret' >> .env
pnpm dev
```

- STB 服务端口：25519

## 7. 开发与提交规范

```bash
# 提交信息格式：type(scope): 中文描述
git add <只add目标文件>
git commit -m "feat(qtb): 新增xxx功能"

# 推送（本仓库约定绕过 credential helper 缓存）
git -c credential.helper= push origin master
```

- 生产部署在 161 服务器，本地开发完成 push 到 Gitee 后再按 HANDOFF.md 流程部署
- 首页必须对外可访问、非 iframe 嵌套
- 二代直读 STB Mongo（库 `stb`）与 SQ MySQL（库 `spider_xhs`），禁止改表结构

## 8. 常见问题

- **Docker Hub 拉取超时**：配置镜像加速或使用 `--mirror cn` 重跑安装脚本
- **端口冲突**：`--port` 换端口，内部端口冲突脚本会自动偏移
- **clone 私有仓失败**：Gitee 账号需有 tz520/stb 权限，或改用方式 B 移交包
