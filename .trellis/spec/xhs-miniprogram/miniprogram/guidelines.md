# XHS 小程序开发细则

## 运行与配置

- 原生小程序，入口 `app.js`，页面注册在 `app.json`。
- `config.js` 保存 `apiBase`、`appId`、兜底 `adUnitId` 与版本号。
- `project.config.json` 固定 `es6: false`、`minify: true`，因此不能使用依赖 regenerator 的语法。
- 源码目录不含 `node_modules` 以外的构建产物；上传时忽略 `node_modules/` 与 `scripts/`。

## 网络与登录

- 所有请求通过 `utils/api.js`：
  - 基础地址 `${apiBase}/api/wechat/mini`
  - 登录令牌存 `mini_token`，请求头 `X-Mini-Token`
  - 401 时清除本地令牌
- 页面通过 `getApp().whenReady()` 获取登录结果，失败读 `globalData.loginError`。
- 登录结果包含 `ad_units`、`subscribe_template_ids`、`albums`，新增字段要同时更新后端 `mini.py` 的 login 返回。

## 页面与跳转

- 页面目录：`pages/index`、`mine`、`album`、`search`、`about`、`unlock`、`webview`、`diy`、`note`。
- 相册跳转统一 `/pages/album/album?bindingId=<id>&name=<encoded>`。
- 笔记跳转 `/pages/note/note?id=<noteId>`，由 DIY 链接 `note:<id>` 或分享进入。
- 自定义页面组件配置由 `utils/diy-page.js` 归一化；未知或缺少必填项的块直接丢弃。
- 分享路径必须带完整页面路径与参数，避免外部打开空白页。

## 广告

- 激励视频用 `wx.createRewardedVideoAd`，广告位优先取登录返回 `ad_units`。
- 单个广告位加载失败调用 `rotateAd` 切换到下一个未失败广告位；全部失败再提示稍后重试。
- 广告块由 DIY 页面使用 `<ad unit-id ad-type ad-theme ad-intervals>` 渲染，广告位必须来自后台广告管理。
- 解锁成功后凭 nonce 调 `/unlock`；不要在前端伪造解锁状态。

## 上传与版本

- 版本号同时更新 `config.js` 的 `version` 与 `package.json` 的 `version`。
- 上传依赖本地 `miniprogram-ci` 与 `less@3.13.1`（`package.json` 已用 overrides 固定）；直接运行 `node scripts/upload.js`。
- 上传成功后到微信后台提交审核并发布正式版；开发版只用于真机验证。
- URL Link 无法打开未发布的新页面属于平台限制，代码侧无法绕过。

## 合规

- 不强制关注公众号，不把关注作为解锁前置条件。
- 不绕过微信广告、验证码、风控或频率限制。
- 公开相册允许裸链接，私有相册必须有时效性。
