#!/usr/bin/env bash
set -Eeuo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="incremental"
ONLY="all"
SKIP_BUILD="0"
WITH_ALBUM="0"

usage() {
  cat <<'USAGE'
用法:
  ./deploy/one-click.sh [--mode incremental|fresh] [--only stb|sq|all] [--skip-build] [--with-album]

增量发布（默认）环境变量:
  SSH_HOST      目标服务器，如 root@1.2.3.4
  SSH_PORT      SSH 端口，默认 22
  SSH_KEY       SSH 私钥路径
  REMOTE_ROOT   远端根目录，默认 /opt
  STB_CONTAINER STB 容器名，默认 stb-app-1
  SQ_SERVICE    SQ systemd 服务名，默认 xhs-all-in-one
  --with-album  升级时补齐公众号相册链接所需环境变量（幂等）
  SQ_PUBLIC_BASE   SQ 公网地址，如 https://sq.example.com
  SQ_INTERNAL_BASE STB 访问 SQ 的内网地址，如 http://172.19.0.1:18000

全新安装环境变量:
  STB_DOMAIN    STB 访问域名，必须已解析到本机
  SQ_DOMAIN     SQ 访问域名，必须已解析到本机
  ACME_EMAIL    Let's Encrypt 通知邮箱
  STACK_DIR     安装目录，默认 /opt/stb-sq
  ADMIN_USER    管理员用户名，默认 admin
  ADMIN_EMAIL   管理员邮箱，默认 admin@$STB_DOMAIN
  DRY_RUN       设为 1 时只生成配置文件，不启动容器
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:-}"; shift 2 ;;
    --only) ONLY="${2:-}"; shift 2 ;;
    --skip-build) SKIP_BUILD="1"; shift ;;
    --with-album) WITH_ALBUM="1"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage; exit 1 ;;
  esac
done

log() { printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { echo "错误: $*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "缺少命令: $1"; }

ensure_album_env() {
  local remote_env="$REMOTE_ROOT/stb/server/.env"
  local remote_secret remote_internal
  remote_secret=$("${ssh_cmd[@]}" "$SSH_HOST" "grep -m1 '^ALBUM_LINK_SECRET=' '$remote_env' 2>/dev/null | cut -d= -f2-" || true)
  if [[ -n "$remote_secret" ]]; then
    ALBUM_LINK_SECRET="$remote_secret"
  fi
  ALBUM_LINK_SECRET="${ALBUM_LINK_SECRET:-$(openssl rand -hex 32)}"
  remote_internal=$("${ssh_cmd[@]}" "$SSH_HOST" "grep -m1 '^SQ_INTERNAL_TOKEN=' '$remote_env' 2>/dev/null | cut -d= -f2-" || true)
  if [[ -n "$remote_internal" ]]; then
    SQ_INTERNAL_TOKEN="$remote_internal"
  fi
  SQ_INTERNAL_TOKEN="${SQ_INTERNAL_TOKEN:-$(openssl rand -hex 24)}"
  SQ_PUBLIC_BASE="${SQ_PUBLIC_BASE:-${SQ_DOMAIN:+https://$SQ_DOMAIN}}"
  [[ -n "$SQ_PUBLIC_BASE" ]] || die "请设置 SQ_PUBLIC_BASE，例如 https://sq.example.com"
  if [[ -z "${SQ_INTERNAL_BASE:-}" ]]; then
    local gateway
    gateway=$("${ssh_cmd[@]}" "$SSH_HOST" "docker inspect -f '{{range \$k,\$v := .NetworkSettings.Networks}}{{\$v.Gateway}}{{end}}' '$STB_CONTAINER' 2>/dev/null" || true)
    SQ_INTERNAL_BASE="http://${gateway:-172.17.0.1}:18000"
  fi

  log "补齐公众号相册链接环境变量"
  local secret_q base_q internal_base_q token_q service_q env_q stb_q
  secret_q=$(printf '%q' "$ALBUM_LINK_SECRET")
  base_q=$(printf '%q' "$SQ_PUBLIC_BASE")
  internal_base_q=$(printf '%q' "$SQ_INTERNAL_BASE")
  token_q=$(printf '%q' "$SQ_INTERNAL_TOKEN")
  service_q=$(printf '%q' "$SQ_SERVICE")
  env_q=$(printf '%q' "$remote_env")
  stb_q=$(printf '%q' "$STB_CONTAINER")
  "${ssh_cmd[@]}" "$SSH_HOST" bash -s <<REMOTE
set -Eeuo pipefail
STB_ENV=$env_q
touch "\$STB_ENV"
grep -q '^ALBUM_LINK_SECRET=' "\$STB_ENV" || echo "ALBUM_LINK_SECRET=$secret_q" >> "\$STB_ENV"
grep -q '^SQ_INTERNAL_BASE=' "\$STB_ENV" || echo "SQ_INTERNAL_BASE=$internal_base_q" >> "\$STB_ENV"
grep -q '^SQ_INTERNAL_TOKEN=' "\$STB_ENV" || echo "SQ_INTERNAL_TOKEN=$token_q" >> "\$STB_ENV"
chmod 600 "\$STB_ENV"
SERVICE=$service_q
if systemctl cat "\$SERVICE" >/dev/null 2>&1; then
  DIR="/etc/systemd/system/\${SERVICE}.service.d"
  CONF="\$DIR/albumlinks.conf"
  mkdir -p "\$DIR"
  if ! grep -qs 'ALBUM_LINK_SECRET=' "\$CONF"; then
    CHANGED_DIR=0
    if lsattr -d "\$DIR" 2>/dev/null | awk '{print \$1}' | grep -q 'i'; then
      chattr -i "\$DIR"
      CHANGED_DIR=1
    fi
    cat > "\$CONF" <<CONFEOF
[Service]
Environment=ALBUM_LINK_SECRET=$secret_q
Environment=SQ_PUBLIC_BASE=$base_q
Environment=SQ_INTERNAL_TOKEN=$token_q
CONFEOF
    chmod 600 "\$CONF"
    if [[ "\$CHANGED_DIR" == "1" ]]; then chattr +i "\$DIR"; fi
    systemctl daemon-reload
  fi
fi
echo "ALBUM_ENV_OK"
REMOTE
}

incremental() {
  need rsync
  need ssh
  : "${SSH_HOST:?请设置 SSH_HOST，例如 root@1.2.3.4}"
  SSH_PORT="${SSH_PORT:-22}"
  REMOTE_ROOT="${REMOTE_ROOT:-/opt}"
  STB_CONTAINER="${STB_CONTAINER:-stb-app-1}"
  SQ_SERVICE="${SQ_SERVICE:-xhs-all-in-one}"

  local ssh_cmd=(ssh -p "$SSH_PORT" -o ControlPath=none -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=30)
  local rsync_e="ssh -p $SSH_PORT -o ControlPath=none -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=30"
  if [[ -n "${SSH_KEY:-}" ]]; then
    ssh_cmd+=(-i "$SSH_KEY")
    rsync_e+=" -i $SSH_KEY"
  fi

  if [[ "$SKIP_BUILD" != "1" ]]; then
    if [[ "$ONLY" == "all" || "$ONLY" == "stb" ]]; then
      log "构建 STB 前端"
      ( cd "$REPO_DIR/view" && pnpm run build )
    fi
    if [[ "$ONLY" == "all" || "$ONLY" == "sq" ]]; then
      log "构建 SQ 前端"
      ( cd "$REPO_DIR/xhs/frontend" && npm run build )
    fi
  fi

  if [[ "$ONLY" == "all" || "$ONLY" == "stb" ]]; then
    log "同步 STB 代码与静态资源"
    rsync -az --delete -e "$rsync_e" "$REPO_DIR/server/src/" "$SSH_HOST:$REMOTE_ROOT/stb/server/src/"
    rsync -az --delete -e "$rsync_e" "$REPO_DIR/server/public/" "$SSH_HOST:$REMOTE_ROOT/stb/server/public/"
    if [[ "$WITH_ALBUM" == "1" ]]; then
      ensure_album_env
    fi
    log "重启 STB 容器"
    "${ssh_cmd[@]}" "$SSH_HOST" "docker restart $STB_CONTAINER"
  fi

  if [[ "$ONLY" == "all" || "$ONLY" == "sq" ]]; then
    log "同步 SQ 后端与前端"
    rsync -az --delete --exclude storage --exclude __pycache__ -e "$rsync_e" \
      "$REPO_DIR/xhs/backend/app/" "$SSH_HOST:$REMOTE_ROOT/xhs/backend/app/"
    rsync -az --delete -e "$rsync_e" "$REPO_DIR/xhs/frontend/dist/" "$SSH_HOST:$REMOTE_ROOT/xhs/frontend/dist/"
    log "重启 SQ 服务"
    "${ssh_cmd[@]}" "$SSH_HOST" "systemctl restart $SQ_SERVICE"
  fi

  log "健康检查"
  if [[ "$ONLY" == "all" || "$ONLY" == "stb" ]]; then
    "${ssh_cmd[@]}" "$SSH_HOST" 'for i in $(seq 1 20); do curl -fsS -o /dev/null http://127.0.0.1:25519/ && break; sleep 2; done'
  fi
  if [[ "$ONLY" == "all" || "$ONLY" == "sq" ]]; then
    "${ssh_cmd[@]}" "$SSH_HOST" 'for i in $(seq 1 20); do curl -fsS http://127.0.0.1:18000/api/health && break; sleep 2; done; echo'
  fi
  log "完成"
}

fresh() {
  need openssl
  : "${STB_DOMAIN:?请设置 STB_DOMAIN}"
  : "${SQ_DOMAIN:?请设置 SQ_DOMAIN}"
  : "${ACME_EMAIL:?请设置 ACME_EMAIL}"

  STACK_DIR="${STACK_DIR:-/opt/stb-sq}"
  ADMIN_USER="${ADMIN_USER:-admin}"
  ADMIN_EMAIL="${ADMIN_EMAIL:-admin@$STB_DOMAIN}"
  ADMIN_PASSWORD="${ADMIN_PASSWORD:-$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-16)}"
  STB_SERVICE_TOKEN="${STB_SERVICE_TOKEN:-$(openssl rand -hex 32)}"
  JWT_SECRET="${JWT_SECRET:-$(openssl rand -hex 48)}"
  MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-$(openssl rand -hex 24)}"
  MYSQL_PASSWORD="${MYSQL_PASSWORD:-$(openssl rand -hex 24)}"
  SQ_SECRET_KEY="${SQ_SECRET_KEY:-$(openssl rand -hex 48)}"
  SQ_FERNET_KEY="${SQ_FERNET_KEY:-$(openssl rand -base64 32 | tr '+/' '-_')}"
  ALBUM_LINK_SECRET="${ALBUM_LINK_SECRET:-$(openssl rand -hex 32)}"
  SQ_INTERNAL_TOKEN="${SQ_INTERNAL_TOKEN:-$(openssl rand -hex 24)}"

  [[ "$STB_DOMAIN" != "$SQ_DOMAIN" ]] || die "STB_DOMAIN 与 SQ_DOMAIN 不能相同"
  if [[ "${DRY_RUN:-0}" != "1" ]]; then
    need docker
    docker compose version >/dev/null 2>&1 || die "需要 Docker Compose v2"
  fi

  log "准备安装目录 $STACK_DIR"
  mkdir -p "$STACK_DIR/bootstrap"
  cp "$REPO_DIR/deploy/bootstrap/stb-admin.mjs" "$STACK_DIR/bootstrap/"
  cp "$REPO_DIR/deploy/bootstrap/sq-admin.py" "$STACK_DIR/bootstrap/"

  cat > "$STACK_DIR/.env" <<ENV
REPO_DIR=$REPO_DIR
STB_DOMAIN=$STB_DOMAIN
SQ_DOMAIN=$SQ_DOMAIN
ACME_EMAIL=$ACME_EMAIL
ADMIN_USERNAME=$ADMIN_USER
ADMIN_EMAIL=$ADMIN_EMAIL
ADMIN_PASSWORD=$ADMIN_PASSWORD
STB_SERVICE_TOKEN=$STB_SERVICE_TOKEN
JWT_SECRET=$JWT_SECRET
MYSQL_ROOT_PASSWORD=$MYSQL_ROOT_PASSWORD
MYSQL_PASSWORD=$MYSQL_PASSWORD
SQ_SECRET_KEY=$SQ_SECRET_KEY
SQ_FERNET_KEY=$SQ_FERNET_KEY
ALBUM_LINK_SECRET=$ALBUM_LINK_SECRET
SQ_INTERNAL_TOKEN=$SQ_INTERNAL_TOKEN
ENV
  chmod 600 "$STACK_DIR/.env"

  cat > "$STACK_DIR/Caddyfile" <<'CADDY'
{
  email {$ACME_EMAIL}
}

{$STB_DOMAIN} {
  encode gzip
  reverse_proxy stb:25519
}

{$SQ_DOMAIN} {
  encode gzip
  reverse_proxy sq:8000
}
CADDY

  cat > "$STACK_DIR/docker-compose.yml" <<'YAML'
name: stb-sq

services:
  mongodb:
    image: mongo:7
    restart: unless-stopped
    volumes:
      - mongo_data:/data/db
    healthcheck:
      test: ["CMD", "mongosh", "--quiet", "--eval", "db.runCommand({ping:1}).ok"]
      interval: 10s
      timeout: 5s
      retries: 10
      start_period: 30s

  mysql:
    image: mysql:8.0
    restart: unless-stopped
    command: --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
    environment:
      MYSQL_ROOT_PASSWORD: ${MYSQL_ROOT_PASSWORD}
      MYSQL_DATABASE: spider_xhs
      MYSQL_USER: spider_xhs
      MYSQL_PASSWORD: ${MYSQL_PASSWORD}
    volumes:
      - mysql_data:/var/lib/mysql
    healthcheck:
      test: ["CMD-SHELL", "mysqladmin ping -h 127.0.0.1 -uroot -p$${MYSQL_ROOT_PASSWORD} --silent"]
      interval: 10s
      timeout: 5s
      retries: 20
      start_period: 40s

  stb:
    build:
      context: ${REPO_DIR}
      dockerfile: Dockerfile.slim
    restart: unless-stopped
    environment:
      PORT: "25519"
      MONGODB_URI: mongodb://mongodb:27017/stb
      JWT_SECRET: ${JWT_SECRET}
      VITE_APP_TITLE: STB
      STB_BASE_URL: https://${STB_DOMAIN}
      STB_SERVICE_TOKEN: ${STB_SERVICE_TOKEN}
      XHS_API_BASE: http://sq:8000
      XHS_SERVICE_USERNAME: ${ADMIN_USERNAME}
      XHS_SERVICE_PASSWORD: ${ADMIN_PASSWORD}
      ALBUM_LINK_SECRET: ${ALBUM_LINK_SECRET}
      SQ_INTERNAL_BASE: http://sq:8000
      SQ_INTERNAL_TOKEN: ${SQ_INTERNAL_TOKEN}
      STB_PUBLIC_URL: https://${STB_DOMAIN}
    volumes:
      - stb_uploads:/app/server/uploads
      - ./bootstrap/stb-admin.mjs:/app/server/bootstrap-admin.mjs:ro
    depends_on:
      mongodb:
        condition: service_healthy
    expose:
      - "25519"

  sq:
    build:
      context: ${REPO_DIR}/xhs
    restart: unless-stopped
    environment:
      ENVIRONMENT: production
      DATABASE_TYPE: mysql
      DATABASE_MYSQL_HOST: mysql
      DATABASE_MYSQL_PORT: "3306"
      DATABASE_MYSQL_USER: spider_xhs
      DATABASE_MYSQL_PASSWORD: ${MYSQL_PASSWORD}
      DATABASE_MYSQL_DATABASE: spider_xhs
      SECRET_KEY: ${SQ_SECRET_KEY}
      FERNET_KEY: ${SQ_FERNET_KEY}
      ADMIN_USERNAME: ${ADMIN_USERNAME}
      FRONTEND_SERVE_STATIC: "true"
      FRONTEND_BUILD_DIR: ./frontend/dist
      SCHEDULER_ENABLED: "true"
      BACKEND_CORS_ORIGINS: https://${SQ_DOMAIN}
      PUBLIC_MEDIA_BASE: https://${SQ_DOMAIN}
      STB_BASE_URL: http://stb:25519
      STB_SERVICE_TOKEN: ${STB_SERVICE_TOKEN}
      STB_PUBLIC_URL: https://${STB_DOMAIN}
      ALBUM_LINK_SECRET: ${ALBUM_LINK_SECRET}
      SQ_PUBLIC_BASE: https://${SQ_DOMAIN}
      SQ_INTERNAL_TOKEN: ${SQ_INTERNAL_TOKEN}
    volumes:
      - sq_data:/app/data
      - sq_media:/app/backend/app/storage/media
      - sq_exports:/app/backend/app/storage/exports
      - ./bootstrap/sq-admin.py:/app/bootstrap-admin.py:ro
    depends_on:
      mysql:
        condition: service_healthy
    expose:
      - "8000"

  caddy:
    image: caddy:2-alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    environment:
      STB_DOMAIN: ${STB_DOMAIN}
      SQ_DOMAIN: ${SQ_DOMAIN}
      ACME_EMAIL: ${ACME_EMAIL}
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      - stb
      - sq

volumes:
  mongo_data:
  mysql_data:
  stb_uploads:
  sq_data:
  sq_media:
  sq_exports:
  caddy_data:
  caddy_config:
YAML

  if [[ "${DRY_RUN:-0}" == "1" ]]; then
    log "已生成 $STACK_DIR/.env、Caddyfile、docker-compose.yml（DRY_RUN=1，未启动容器）"
    exit 0
  fi

  log "构建并启动服务（首次构建耗时较长）"
  ( cd "$STACK_DIR" && docker compose --env-file .env up -d --build )

  log "等待服务就绪"
  local i
  for i in $(seq 1 60); do
    if ( cd "$STACK_DIR" && docker compose --env-file .env exec -T caddy wget -q -O /dev/null http://stb:25519/ ) 2>/dev/null; then
      break
    fi
    sleep 3
  done
  for i in $(seq 1 60); do
    if ( cd "$STACK_DIR" && docker compose --env-file .env exec -T caddy wget -q -O /dev/null http://sq:8000/api/health ) 2>/dev/null; then
      break
    fi
    sleep 3
  done

  log "初始化管理员"
  ( cd "$STACK_DIR" && docker compose --env-file .env exec -T -w /app/server stb node bootstrap-admin.mjs )
  ( cd "$STACK_DIR" && docker compose --env-file .env exec -T sq python bootstrap-admin.py )

  cat > "$STACK_DIR/credentials.txt" <<CRED
STB: https://$STB_DOMAIN
SQ:  https://$SQ_DOMAIN
管理员: $ADMIN_USER
密码: $ADMIN_PASSWORD
管理员邮箱: $ADMIN_EMAIL
CRED
  chmod 600 "$STACK_DIR/credentials.txt"

  log "完成，凭据见 $STACK_DIR/credentials.txt"
  printf 'STB: https://%s\nSQ:  https://%s\n' "$STB_DOMAIN" "$SQ_DOMAIN"
  printf '若 HTTPS 未生效，检查 DNS 是否指向本机，并查看 docker compose logs caddy\n'
}

case "$MODE" in
  incremental) incremental ;;
  fresh) fresh ;;
  *) die "--mode 仅支持 incremental 或 fresh" ;;
esac
