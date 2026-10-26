# 公众号相册小程序

与公众号同主体的小程序端，负责微信登录、相册列表、激励视频广告解锁，解锁后在内置 web-view 打开相册页。

## 后端接口

统一前缀 `/api/wechat/mini`，鉴权用请求头 `X-Mini-Token`（登录返回的 token）。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/config` | 是否启用、广告位 ID |
| POST | `/login` | `{ code }`，code2session 换 openid/unionid，返回 token 与相册列表 |
| GET | `/albums` | 当前用户可见相册与今日解锁状态 |
| POST | `/unlock/nonce` | `{ binding_id }`，签发一次性解锁 nonce（10 分钟） |
| POST | `/unlock` | `{ binding_id, nonce, ad_unit_id }`，核销 nonce 并记录当日解锁 |
| GET | `/access/{binding_id}` | 已解锁则返回带入口令牌的相册地址（5 分钟） |

## 服务器环境变量

```env
WECHAT_MINI_APPID=wx...
WECHAT_MINI_SECRET=...
WECHAT_MINI_AD_UNIT_ID=adunit-...
WECHAT_MINI_ENABLED=1
WECHAT_MINI_ACCOUNT_IDS=3
WECHAT_MINI_SESSION_TTL=7200
WECHAT_MINI_DAILY_LIMIT=10
WECHAT_MINI_NONCE_HOURLY=20
```

`WECHAT_MINI_ACCOUNT_IDS` 用于限制小程序只展示指定公众号的相册；unionid 已绑定账号时以绑定关系为准。

## 小程序后台配置

1. 开发管理 → 开发设置 → 小程序代码上传：生成上传密钥，开启 IP 白名单并填 `161.97.156.14`。
2. 开发管理 → 开发设置 → 服务器域名：`request` 合法域名加 `https://xhs-down.wo58.cn`。
3. 开发管理 → 开发设置 → 业务域名：加 `https://mpic.dhso.top` 与 `https://xhs-down.wo58.cn`，按提示上传校验文件。
4. 流量主 → 广告位管理：新建激励视频广告位，把 `adunit-...` 填进服务器环境变量。
5. 开放平台：小程序与公众号绑定同一开放平台账号，`unionid` 才能与公众号身份打通。

## 本地与上传

```bash
npm install
MINI_APPID=wx... MINI_PRIVATE_KEY_PATH=/opt/xhs/secrets/miniprogram/private.key MINI_VERSION=0.1.0 npm run upload
```

上传得到开发版，提审与发布仍在微信公众平台手动完成。

```bash
# 生成体验版二维码，默认输出 preview.jpg
MINI_APPID=wx... MINI_PRIVATE_KEY_PATH=/opt/xhs/secrets/miniprogram/private.key MINI_PREVIEW_PATH=/opt/xhs/miniprogram-previews/preview.jpg npm run preview

# 二维码不要放回小程序目录，否则会被打进上传包；上传/预览已忽略 preview*.jpg 与 preview*.png
```

## less 兼容

`miniprogram-ci` 的代码分析模块按 `less/lib/less` 深路径加载，less 4 的 exports 限制会让上传报 `Cannot find module .../less/lib/less`。服务器上根依赖与 `node_modules/miniprogram-ci/node_modules/less` 都固定为 3.13.1。重建 `node_modules` 后若再次报错，从 3.13.1 的包内容恢复嵌套副本即可。

## 页面

- `pages/index/index`：相册列表，已解锁直接打开，未解锁进入广告页
- `pages/unlock/unlock`：激励视频 + 解锁确认
- `pages/webview/webview`：承载相册页面
