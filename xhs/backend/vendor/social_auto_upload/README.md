# social-auto-upload (统发引擎)

本目录用于嵌入 GitHub 开源项目 **social-auto-upload**，作为 SQ「统发模块」的抖音等平台自动上传引擎。

- 上游仓库: https://github.com/ihmily/social-auto-upload
- 许可证: 以上游仓库 LICENSE 为准（部署时必须保留）

## 部署

```bash
# 服务器上
mkdir -p /opt/xhs/backend/vendor
git clone --depth 1 https://github.com/ihmily/social-auto-upload.git \
  /opt/xhs/backend/vendor/social_auto_upload
```

可选独立 venv：

```bash
cd /opt/xhs/backend/vendor/social_auto_upload
python3 -m venv .venv
.venv/bin/pip install -e .
# 安装浏览器驱动（按上游文档）
```

环境变量：

- `UNIFIED_SAU_HOME=/opt/xhs/backend/vendor/social_auto_upload`
- `UNIFIED_SAU_PYTHON=/opt/xhs/backend/vendor/social_auto_upload/.venv/bin/python`
- `UNIFIED_SAU_TIMEOUT=300`

Cookie 由统发服务写入 `cookies/douyin_{alias}.json`。
