#!/usr/bin/env bash
set -Eeuo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-}"
SKIP_BUILD="0"

usage() {
  cat <<'USAGE'
用法:
  ./deploy/package-release.sh [版本号] [--skip-build]

示例:
  ./deploy/package-release.sh v2.1.0
  ./deploy/package-release.sh v2.1.0 --skip-build

产物:
  dist/releases/stb-sq-<版本>-install.tar.gz
  dist/releases/stb-sq-<版本>-upgrade.tar.gz
  dist/releases/SHA256SUMS
  dist/releases/RELEASE_NOTES.md
USAGE
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi
if [[ -z "$VERSION" ]]; then
  usage
  exit 1
fi
if [[ "${2:-}" == "--skip-build" ]]; then
  SKIP_BUILD="1"
fi

log() { printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
die() { echo "错误: $*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "缺少命令: $1"; }

need tar
need rsync
need sha256sum

if [[ "$SKIP_BUILD" != "1" ]]; then
  need pnpm
  need npm
  log "构建 STB 前端"
  ( cd "$REPO_DIR/view" && pnpm run build )
  log "构建 SQ 前端"
  ( cd "$REPO_DIR/xhs/frontend" && npm run build )
fi

[[ -f "$REPO_DIR/server/public/index.html" ]] || die "缺少 server/public，请先构建 STB 前端"
[[ -f "$REPO_DIR/xhs/frontend/dist/index.html" ]] || die "缺少 xhs/frontend/dist，请先构建 SQ 前端"

OUT_DIR="$REPO_DIR/dist/releases"
TMP_DIR="$(mktemp -d /tmp/stb-sq-release.XXXXXX)"

COMMON_EXCLUDES=(
  --exclude '.git'
  --exclude '.github'
  --exclude '.monkeycode'
  --exclude '.monkeycode-tmp-files'
  --exclude '*.bak*'
  --exclude '.env*'
  --exclude 'node_modules'
  --exclude '.pnpm-store'
  --exclude '.pytest_cache'
  --exclude '__pycache__'
  --exclude '*.pyc'
  --exclude '*.log'
  --exclude '/dist'
  --exclude 'view/dist'
  --exclude 'view-next'
  --exclude 'view/node-compile-cache'
  --exclude 'server/uploads'
  --exclude 'server/.env'
  --exclude 'xhs/backend/app/storage'
  --exclude 'xhs/config/default.yaml'
  --exclude 'xhs/config/production.yaml'
  --exclude 'xhs/config/*.bak*'
  --exclude 'xhs/android/.gradle'
  --exclude 'xhs/android/build'
  --exclude 'xhs/android/app/build'
  --exclude 'quicksave*.apk'
  --exclude 'quicksave*.zip'
  --exclude 'update/*.zip'
  --exclude 'update/*.har'
  --exclude '*.apk'
  --exclude '*.zip'
)

log "生成安装包"
INSTALL_DIR="$TMP_DIR/install/stb-sq-$VERSION"
mkdir -p "$INSTALL_DIR"
rsync -a "${COMMON_EXCLUDES[@]}" "$REPO_DIR/" "$INSTALL_DIR/"
cp "$REPO_DIR/xhs/config/default.example.yaml" "$INSTALL_DIR/xhs/config/default.yaml"
printf '%s\n' "$VERSION" > "$INSTALL_DIR/VERSION"
cp "$REPO_DIR/docs/功能与部署.md" "$INSTALL_DIR/RELEASE_NOTES.md"

log "生成升级包"
UPGRADE_DIR="$TMP_DIR/upgrade/stb-sq-$VERSION-upgrade"
mkdir -p "$UPGRADE_DIR/server" "$UPGRADE_DIR/xhs/backend" "$UPGRADE_DIR/xhs/frontend" "$UPGRADE_DIR/deploy" "$UPGRADE_DIR/docs"

rsync -a "$REPO_DIR/server/src/" "$UPGRADE_DIR/server/src/"
rsync -a "$REPO_DIR/server/public/" "$UPGRADE_DIR/server/public/"
cp "$REPO_DIR/server/package.json" "$UPGRADE_DIR/server/package.json"
if [[ -f "$REPO_DIR/server/pnpm-lock.yaml" ]]; then
  cp "$REPO_DIR/server/pnpm-lock.yaml" "$UPGRADE_DIR/server/pnpm-lock.yaml"
fi

rsync -a --exclude storage --exclude __pycache__ --exclude '*.pyc' --exclude '*.bak*' \
  "$REPO_DIR/xhs/backend/app/" "$UPGRADE_DIR/xhs/backend/app/"
rsync -a "$REPO_DIR/xhs/frontend/dist/" "$UPGRADE_DIR/xhs/frontend/dist/"
cp "$REPO_DIR/xhs/requirements.txt" "$UPGRADE_DIR/xhs/requirements.txt"
cp "$REPO_DIR/xhs/package.json" "$UPGRADE_DIR/xhs/package.json"
cp "$REPO_DIR/xhs/frontend/package.json" "$UPGRADE_DIR/xhs/frontend/package.json"
cp "$REPO_DIR/xhs/frontend/package-lock.json" "$UPGRADE_DIR/xhs/frontend/package-lock.json"
mkdir -p "$UPGRADE_DIR/xhs/config"
cp "$REPO_DIR/xhs/config/default.example.yaml" "$UPGRADE_DIR/xhs/config/default.example.yaml"
cp "$REPO_DIR/xhs/config/production.example.yaml" "$UPGRADE_DIR/xhs/config/production.example.yaml"

rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude '*.bak*' \
  "$REPO_DIR/deploy/" "$UPGRADE_DIR/deploy/"
cp "$REPO_DIR/docs/功能与部署.md" "$UPGRADE_DIR/docs/功能与部署.md"
cp "$REPO_DIR/docs/功能与部署.md" "$UPGRADE_DIR/RELEASE_NOTES.md"
cp "$REPO_DIR/docker-compose.yml" "$UPGRADE_DIR/docker-compose.yml"
cp "$REPO_DIR/Dockerfile.slim" "$UPGRADE_DIR/Dockerfile.slim"
cp "$REPO_DIR/docker-entrypoint.sh" "$UPGRADE_DIR/docker-entrypoint.sh"
cp "$REPO_DIR/package.json" "$UPGRADE_DIR/package.json"
cp "$REPO_DIR/pnpm-lock.yaml" "$UPGRADE_DIR/pnpm-lock.yaml"
cp "$REPO_DIR/pnpm-workspace.yaml" "$UPGRADE_DIR/pnpm-workspace.yaml"
printf '%s\n' "$VERSION" > "$UPGRADE_DIR/VERSION"

mkdir -p "$OUT_DIR"
INSTALL_TAR="$OUT_DIR/stb-sq-$VERSION-install.tar.gz"
UPGRADE_TAR="$OUT_DIR/stb-sq-$VERSION-upgrade.tar.gz"
tar -C "$TMP_DIR/install" --owner=0 --group=0 -czf "$INSTALL_TAR" "stb-sq-$VERSION"
tar -C "$TMP_DIR/upgrade" --owner=0 --group=0 -czf "$UPGRADE_TAR" "stb-sq-$VERSION-upgrade"

cp "$REPO_DIR/docs/功能与部署.md" "$OUT_DIR/RELEASE_NOTES.md"
( cd "$OUT_DIR" && sha256sum "$(basename "$INSTALL_TAR")" "$(basename "$UPGRADE_TAR")" > SHA256SUMS )

log "完成"
ls -lh "$INSTALL_TAR" "$UPGRADE_TAR" "$OUT_DIR/SHA256SUMS" "$OUT_DIR/RELEASE_NOTES.md"
