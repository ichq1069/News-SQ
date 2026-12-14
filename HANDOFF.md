# Agent 移交总纲（HANDOFF）

> 本文件是 Monkeycode Agent 会话的完整移交文档。新 AI 程序接手前先通读本文，
> 再读 `当前工作区/.monkeycode/MEMORY.md`（156+ 行运维/调试知识）与 git log。

## 1. 项目全景

三个系统，两代架构：

| 系统 | 说明 | 代码位置 | 仓库 |
|---|---|---|---|
| **STB** | 一代图床（Express + MongoDB + Vue3） | `/workspace/server`（后端）、`/workspace/view`（前端） | gitee.com/tz520/stb（整仓即 `/workspace`，git 根在此） |
| **SQ** | 一代社群（FastAPI + MySQL + 小程序） | `/workspace/xhs` | gitee.com/tz520/stb 同仓 `xhs/` 前缀 |
| **QTB/SQT** | 二代融合（STB+SQ 原生化重写） | `/workspace/xhs/backend/app/qtb`、`/workspace/xhs/frontend` | gitee.com/tz520/news-qtb（独立仓库，仅 QTB 子集） |

- 生产入口：`https://sq.wo58.cn`（QTB 二代站，含 `/stb-app/` 一代完整站）
- 一代图床老站、一代 SQ 小程序（`/workspace/xhs/miniprogram`）

## 2. 服务器与凭据

### 服务器
- **161 生产/测试机**：`161.97.156.14`，SSH 端口 `22590`，用户 `root`，密钥登录
- **SSH 跳板**：`120.77.79.132:29035` → 再跳 161:22590（两层 ssh）
- **SSH 私钥**：打包内 `.monkeycode-tmp-files/1d2183ca-bt.dhso-1.top_id_ed25519`
- 161 上服务：`/opt/qtb-test`（二代测试栈 docker compose）、`/opt/xhs`（一代 SQ 生产 systemd）、`/opt/mag`（用户的 B2 图片服务，**勿动**）

### 凭据清单（均为用户自有，非平台资产）
- **Gitee 推送令牌**：沙箱 `/root/.netrc`（已打包在 `root-files/` 内），push 用 `git -c credential.helper= push`
- **Backblaze B2**：
  - 主密钥：keyID `6db669ef9984` / applicationKey `00462c10a7d0bb5daff4add45006b0676005eb2424`（仅管理 API 用）
  - QTB 在用桶级 key：keyID `0046db669ef99840000000021` / applicationKey `K004n0yLw8OZ6NO5UmWXakqOWjqWzKo`（桶 `xhs-down`，S3 兼容）
  - S3 端点：`https://s3.us-west-004.backblazeb2.com`，桶 `xhs-down` 已 allPublic
- **Cloudflare R2（一代图床）**：accountId `77fc93b832a9f816ee841c3a321b57b5`，bucket `stb`，域名 `stbfile.wo58.cn`（凭据在 QTB configs.storage.sources 的 r2 源里）
- **XHS 解析服务**：`jxapi.wo58.cn/xhs`（161 可达，QTB env `XHS_API_BASE`）

### 平台边界
原 Monkeycode 沙箱内的 `MCAI_LLM_*` 等 LLM API Key 属平台资产，**未打包**。新 AI 程序需自行配置 LLM Key。

## 3. 部署流程（QTB 二代测试栈）

```bash
# 1. 本地改文件后 base64 同步到 161（双层 ssh）
ssh -i <跳板密钥> -p 29035 root@120.77.79.132 \
  "ssh -i /root/vm_key_target -p 22590 root@161.97.156.14 ..."
# 同步目标：/opt/qtb-test/src/<相对 xhs 仓路径>

# 2. 服务器上构建部署
cd /opt/qtb-test && docker compose build qtb-app && docker compose up -d && docker compose restart qtb-preview
# 注意：qtb-app 重建后必须 restart qtb-preview（nginx upstream IP 失效否则 502），启动需 15-25s

# 3. Python 依赖改动的注意点：镜像用 /opt/qtb-test/src/requirements.pinned.txt（服务器维护，本地仓只有 requirements.txt）
```

## 4. 当前进度与待办

### 已完成（详见 git log）
- QTB 全部一代功能原生移植（公开站、图床、相册、上传中心、链接解析、zip 导入、agents chat、Notion、web-import、xhs-import、水印等）
- B2 云存储接入（提交 ba49fc3）：b2storage.py（boto3 S3）+ b2sdk 2.13.6（native 管理）+ 存储管理前端
- B2 工具端点：主密钥一键创建桶级密钥 / 设桶公开 / native 授权测试（4f7b79d）
- 旧图缩略图批量重建（9f82bee）：3057 张成功

### 待办
1. **Cloudflare `xhs-b2.wo58.cn` 404 未修**：CF 代理已生效，但 Transform Rule 改写 Host 未生效。需在 CF 面板：规则→转换规则→修改请求头，匹配主机名 `xhs-b2.wo58.cn`，设置请求头 `Host` = `xhs-down.s3.us-west-004.backblazeb2.com`，部署。修好后把 QTB configs.storage 里 b2 源 publicBase 切到 `https://xhs-b2.wo58.cn`
2. **cloud-import 五端点**可做（b2storage 底层已具备：预签名 put/get、rename）
3. 53 张 Telegram 源旧图原图失效（破图），删留待用户决定
4. 161 磁盘 91%（`/opt/mag` 占 108G 是用户业务数据，勿清）

## 5. 关键陷阱（完整版见 MEMORY.md）

- B2 网页复制的 keyID 与真实 applicationKeyId 差一位，全部无效；必须 API 创建
- b2sdk v3：`authorize_account(key_id, app_key)`（与 v2 相反）、`create_key(..., bucket_ids=[...])`、返回值用 `as_dict()`、`get_bucket_by_name` 抛 NonExistentBucket
- 161 磁盘 91% 时 docker build 会卡死；清理只动 builder prune
- 容器重建会丢非 volume 的本地文件（旧图缩略图事件）
- `qtb-mongo-seed` 容器 compose up 偶发重跑会重置测试数据
- 本沙箱出口按域名 Host 拦截直连 161 的 HTTP(S)，外网验证用跳板机 curl
- FastAPI 双层 ssh heredoc 调试：python 用 `-c` 单行，docker exec 内 heredoc 与外层 stdin 冲突

## 6. 新环境恢复步骤

```bash
# 1. 从 B2 私有桶下载加密包（桶 agent-handoff，凭据见移交说明）
# 2. 解密（密码由用户私下提供）
openssl enc -d -aes-256-cbc -pbkdf2 -pass pass:<密码> -in workspace-handoff.tar.gz.enc -out workspace.tar.gz
# 3. 解压
tar xzf workspace.tar.gz -C <目标目录>
# 4. 读 .monkeycode/MEMORY.md + git log 了解全部上下文
# 5. 前端依赖已打包在 node_modules（linux x64），可直接用；如环境不同则重装：
#    cd xhs/frontend && npm install
```

---
*生成于 2026-12-12，由 Monkeycode Agent 会话沉淀。*
