#!/usr/bin/env bash
set -euo pipefail

ANDROID_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION_FILE="$ANDROID_DIR/version.properties"
APK_PATH="$ANDROID_DIR/app/build/outputs/apk/debug/app-debug.apk"
AAPT="${AAPT:-/opt/android-sdk/build-tools/35.0.0/aapt2}"

SSH_HOST="${SSH_HOST:-root@161.97.156.14}"
SSH_PORT="${SSH_PORT:-22590}"
SSH_KEY="${SSH_KEY:-/tmp/opencode/vm_key}"
REMOTE_DIR="${REMOTE_DIR:-/www/wwwroot/xhs-down.wo58.cn/dl}"
PUBLIC_BASE="${PUBLIC_BASE:-https://xhs-down.wo58.cn/dl}"
FORCE="${FORCE:-0}"

read_prop() {
  grep -E "^$1=" "$VERSION_FILE" | tail -1 | cut -d= -f2
}

expected_version="$(read_prop versionName)"
expected_code="$(read_prop versionCode)"
echo "计划构建版本：$expected_version (code $expected_code)，构建后自动递增"

cd "$ANDROID_DIR"
./gradlew :app:assembleDebug --no-daemon --console=plain

apk_version="$("$AAPT" dump badging "$APK_PATH" | sed -n "s/.*versionName='\([^']*\)'.*/\1/p" | head -1)"
apk_code="$("$AAPT" dump badging "$APK_PATH" | sed -n "s/.*versionCode='\([^']*\)'.*/\1/p" | head -1)"

if [ "$apk_version" != "$expected_version" ]; then
  echo "警告：APK 实际版本 $apk_version 与构建前版本文件 $expected_version 不一致，以 APK 为准" >&2
fi

file_name="quicksave-${apk_version}.apk"
remote_path="$REMOTE_DIR/$file_name"
next_version="$(read_prop versionName)"
next_code="$(read_prop versionCode)"
local_md5="$(md5sum "$APK_PATH" | cut -d' ' -f1)"

ssh_cmd=(ssh -i "$SSH_KEY" -p "$SSH_PORT" -o StrictHostKeyChecking=no -o ConnectTimeout=15 "$SSH_HOST")

if "${ssh_cmd[@]}" "test -f '$remote_path'" && [ "$FORCE" != "1" ]; then
  echo "远端已存在 $file_name，未覆盖。确认要覆盖请用 FORCE=1 重新执行。" >&2
  exit 2
fi

"${ssh_cmd[@]}" "mkdir -p '$REMOTE_DIR'"
scp -i "$SSH_KEY" -P "$SSH_PORT" -o StrictHostKeyChecking=no "$APK_PATH" "$SSH_HOST:$remote_path"
"${ssh_cmd[@]}" "chmod 644 '$remote_path'"

notes="${APK_NOTES:-稳定性修复与体验优化}"
version_json="$ANDROID_DIR/build/version.json"
mkdir -p "$ANDROID_DIR/build"
python3 - "$version_json" "$apk_version" "$apk_code" "$PUBLIC_BASE/$file_name" "$notes" <<'PYJSON'
import json
import sys
from datetime import datetime, timedelta, timezone

path, name, code, url, notes = sys.argv[1:6]
payload = {
    "versionCode": int(code),
    "versionName": name,
    "url": url,
    "notes": notes,
    "publishedAt": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S"),
}
with open(path, "w", encoding="utf-8") as handle:
    json.dump(payload, handle, ensure_ascii=False, indent=2)
PYJSON
scp -i "$SSH_KEY" -P "$SSH_PORT" -o StrictHostKeyChecking=no "$version_json" "$SSH_HOST:$REMOTE_DIR/version.json"
"${ssh_cmd[@]}" "chmod 644 '$REMOTE_DIR/version.json'"

remote_md5="$("${ssh_cmd[@]}" "md5sum '$remote_path'" | cut -d' ' -f1)"
if [ "$local_md5" != "$remote_md5" ]; then
  echo "校验失败：本地 $local_md5，远端 $remote_md5" >&2
  exit 3
fi

url="$PUBLIC_BASE/$file_name"
http_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 30 "$url")"
if [ "$http_code" != "200" ]; then
  echo "下载链接校验失败：HTTP $http_code" >&2
  exit 4
fi

echo "发布完成 $(TZ=Asia/Shanghai date '+%F %T') CST"
echo "  版本：$apk_version (code $apk_code)"
echo "  文件：$remote_path"
echo "  MD5：$local_md5"
echo "  链接：$url"
echo "  下次构建版本：$next_version (code $next_code)"
