# XHS 小程序规范入口

适用路径：`xhs/miniprogram/`。原生微信小程序，无构建框架，上传由 `scripts/upload.js` 调用 miniprogram-ci。

## Pre-Development Checklist

1. 新页面先在 `app.json` 的 `pages` 注册，再创建同名 `.js/.json/.wxml/.wxss` 四件套。
2. 网络请求统一走 `utils/api.js` 的 `request`，登录态由 `getApp().whenReady()` 提供。
3. 小程序禁止写 `async/await`（`project.config.json` 中 `es6: false`，会缺 `regeneratorRuntime`），统一 Promise `.then/.catch`。
4. 广告位来自登录返回的 `ad_units`，失败时用 `config.adUnitId` 兜底并按 `rotateAd` 轮换。
5. 新增页面或跳转后，需要重新上传开发版；URL Link 跳新页面还要求审核并发布正式版。

## Quality Check

```bash
# 语法与异步关键字检查
cd /workspace/xhs/miniprogram && grep -RIn "async \|await " --include='*.js' .
```

```bash
# 上传开发版（需要私钥路径）
cd /workspace/xhs/miniprogram && \
MINI_APPID=wx65df39b8ac301dd3 \
MINI_PRIVATE_KEY_PATH="/workspace/update/private.wx65df39b8ac301dd3 (1).key" \
MINI_VERSION=2.3.0 \
node scripts/upload.js
```

## 细则

- [guidelines.md](./guidelines.md)
