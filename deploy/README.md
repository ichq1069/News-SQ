# STB + SQ 部署与升级

本目录提供两种部署方式：

- 全新服务器：Docker Compose + Caddy 一键安装。
- 存量服务器：SSH + rsync 增量升级。

完整功能清单、环境变量、验证与回滚说明见 `docs/功能与部署.md`。

## 全新安装

前置条件：

- Docker 24+ 与 Docker Compose v2。
- 80/443 端口空闲。
- STB 域名与 SQ 域名已解析到目标机。
- 安装包已解压，目录内包含预构建的 `server/public`。

```bash
export STB_DOMAIN=stb.example.com
export SQ_DOMAIN=sq.example.com
export ACME_EMAIL=ops@example.com
export ADMIN_USER=admin
./deploy/one-click.sh --mode fresh
```

脚本会：

- 在 `/opt/stb-sq` 生成 `.env`、`Caddyfile`、`docker-compose.yml`。
- 生成数据库、JWT、STB 服务令牌、相册链接密钥与内部回传令牌。
- 构建并启动 MongoDB、MySQL、STB、SQ、Caddy。
- 申请 HTTPS 证书。
- 创建两端管理员，凭据写入 `/opt/stb-sq/credentials.txt`。

仅生成配置、不启动容器：

```bash
DRY_RUN=1 ./deploy/one-click.sh --mode fresh
```

可选变量：`STACK_DIR`、`ADMIN_EMAIL`、`ADMIN_PASSWORD`、`ALBUM_LINK_SECRET`、`SQ_INTERNAL_TOKEN`。

## 存量升级

```bash
export SSH_HOST=root@1.2.3.4
export SSH_PORT=22
export SSH_KEY=/path/to/key
export SQ_PUBLIC_BASE=https://sq.example.com
export SQ_INTERNAL_BASE=http://172.19.0.1:18000
./deploy/one-click.sh --mode incremental --with-album
```

脚本会构建两端前端、同步代码、补齐相册链接环境变量、重启服务并执行健康检查。

只升级一端：

```bash
./deploy/one-click.sh --mode incremental --only stb --with-album
./deploy/one-click.sh --mode incremental --only sq
```

跳过本地构建：

```bash
./deploy/one-click.sh --mode incremental --skip-build
```

默认远端目录为 `/opt/stb` 与 `/opt/xhs`，STB 容器为 `stb-app-1`，SQ systemd 服务为 `xhs-all-in-one`。可用 `REMOTE_ROOT`、`STB_CONTAINER`、`SQ_SERVICE` 覆盖。

### 相册链接首次升级

`--with-album` 会幂等补齐以下配置：

SQ systemd drop-in：

```ini
[Service]
Environment=ALBUM_LINK_SECRET=<64位随机串>
Environment=SQ_PUBLIC_BASE=https://sq.example.com
Environment=SQ_INTERNAL_TOKEN=<48位随机串>
```

STB `/opt/stb/server/.env`：

```dotenv
ALBUM_LINK_SECRET=<与 SQ 相同>
SQ_INTERNAL_BASE=http://172.19.0.1:18000
SQ_INTERNAL_TOKEN=<与 SQ 相同>
```

注意事项：

- 两端 `ALBUM_LINK_SECRET` 必须完全一致。
- `SQ_INTERNAL_BASE` 是 STB 容器访问宿主机的地址；不同网络可用 `docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' stb-app-1` 查询。
- 修改 STB `.env` 后执行 `cd /opt/stb && docker compose up -d app`，容器重建后加载新变量。
- systemd drop-in 目录为 immutable 时，脚本会临时执行 `chattr -i`，写入后恢复 `chattr +i`。

## 构建发布包

```bash
./deploy/package-release.sh v2.1.0
```

脚本会构建两端前端并生成：

```text
dist/releases/stb-sq-v2.1.0-install.tar.gz
dist/releases/stb-sq-v2.1.0-upgrade.tar.gz
dist/releases/SHA256SUMS
```

安装包包含完整源码与预构建前端；升级包只包含可部署代码、构建产物、部署脚本与文档。两个包都不包含数据库、上传文件、`.env` 与密钥。

## 验证

```bash
systemctl is-active xhs-all-in-one
curl -s http://127.0.0.1:18000/api/health

docker ps --filter name=stb-app-1
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:25519/

curl -s -o /dev/null -w '%{http_code}\n' https://sq.example.com/api/wechat/album-bindings
```

预期：SQ 健康响应 `{"status":"ok","service":"sq-hub"}`；未登录访问相册绑定接口返回 401。

全新安装可用 Compose 验证：

```bash
docker compose --env-file /opt/stb-sq/.env -f /opt/stb-sq/docker-compose.yml ps
curl -I https://$STB_DOMAIN/
curl -s https://$SQ_DOMAIN/api/health
```

HTTPS 未生效时先确认域名解析，再查看 `docker compose logs caddy`。

## 备份与回滚

```bash
/opt/stb/backup-mongo.sh
mysqldump -uroot -p --single-transaction spider_xhs > /opt/backups/spider_xhs-$(date +%F).sql
tar czf /opt/backups/uploads-$(date +%F).tar.gz /opt/stb/server/uploads /opt/xhs/backend/app/storage
```

回滚代码时使用上一版本升级包重新执行增量发布，或恢复备份的 `server/src`、`server/public`、`xhs/backend/app`、`xhs/frontend/dist` 后重启服务。

数据回滚：

```bash
mongorestore --archive=/opt/stb/backups/mongo-<date>.archive.gz --gzip
mysql -uroot -p spider_xhs < /opt/backups/spider_xhs-<date>.sql
```
