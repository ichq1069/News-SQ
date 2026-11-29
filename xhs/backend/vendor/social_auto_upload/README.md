# social-auto-upload (统发引擎)

本目录用于嵌入开源项目 **social-auto-upload**，作为 SQ「统发模块」的抖音等平台自动上传引擎。

- 上游仓库（当前可访问）: https://github.com/dreammis/social-auto-upload
- 历史上游 `ihmily/social-auto-upload` 已 404，改用 dreammis 维护的同名仓库（sau CLI 接口一致）
- 许可证: 以上游仓库 LICENSE 为准（部署时必须保留）

## 部署

```bash
# 本地打包后经跳板推送到服务器
# 或在服务器网络可达时：
git clone --depth 1 https://github.com/dreammis/social-auto-upload.git \
  /opt/xhs/backend/vendor/social_auto_upload
```

可选独立 venv：

```bash
cd /opt/xhs/backend/vendor/social_auto_upload
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -e .
cp conf.example.py conf.py
PLAYWRIGHT_DOWNLOAD_HOST="https://npmmirror.com/mirrors/playwright" \
  .venv/bin/python -m patchright install chromium
```

环境变量：

- `UNIFIED_SAU_HOME=/opt/xhs/backend/vendor/social_auto_upload`
- `UNIFIED_SAU_PYTHON=/opt/xhs/backend/vendor/social_auto_upload/.venv/bin/python`
- `UNIFIED_SAU_TIMEOUT=300`

Cookie 由统发服务写入 `cookies/douyin_{alias}.json`。

## CLI 对齐（服务端已按此调用）

```bash
"$UNIFIED_SAU_PYTHON" sau_cli.py douyin upload-video --account <alias> --file <video> --title <t> --desc <d>
"$UNIFIED_SAU_PYTHON" sau_cli.py douyin upload-note --account <alias> --images <img...> --title <t> --note <n>
```

