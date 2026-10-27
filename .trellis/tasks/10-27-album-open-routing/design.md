# 相册打开端分流设计

## 结论

入口分流继续由 `album_entry` 与 `album_router` 承担，配置沿用 `WechatAlbumBinding.in_wechat_browsing` 与 `unlock_open_mode`。本次补齐微信内引导页的小程序入口、管理端组合说明，以及配置与票据的自动化验收。

## 配置矩阵

| in_wechat_browsing | unlock_open_mode | 微信内打开短链 | 小程序解锁后 |
| --- | --- | --- | --- |
| true | miniapp | 授权或验证码后直接进相册 | 进入小程序相册页 |
| true | browser | 授权或验证码后直接进相册 | 复制链接并提示到浏览器 |
| false | miniapp | 引导页（右上角浏览器打开、复制链接、小程序解锁） | 进入小程序相册页 |
| false | browser | 引导页（同上） | 复制链接并提示到浏览器 |

## 模块与契约

### `services/wechat/album_entry.py`

- `guide_page(target_url, *, in_wechat, mini_url="")`：`mini_url` 非空时渲染「打开小程序解锁（推荐）」按钮。
- 微信内引导文案固定为「请点击右上角「···」，选择「在浏览器打开」。」；非微信文案为「请复制链接到浏览器打开。」。

### `api/wechat/album_router.py`

- `in_wechat and not binding.in_wechat_browsing` 的三个返回点都传入 `_mini_unlock_url(db, binding)`：带 `bt`、OAuth 回调后的 `guide=1`、以及无 OAuth 的直接引导。
- `guide=1` 且微信内同样补小程序入口。
- 浏览器侧 `bt` 仍只在 `not in_wechat` 时消费；`consume_browser_ticket` 保证一次性，链接不匹配返回 410。
- `BindingPayload` / `BindingUpdatePayload` 保持默认值 `in_wechat_browsing=True`、`unlock_open_mode="miniapp"`，后者用正则限制为 `miniapp|browser`。

### `services/wechat/mini.py`

- `access()` 返回 `open_mode`，直接取 `binding.unlock_open_mode or "miniapp"`；小程序端据此决定跳相册或复制链接。

### `frontend/src/pages/wechat/bindings-page.tsx`

- 两个表单项增加 `extra` 说明组合效果；列表继续用「直接进入 / 引导浏览器」「小程序相册 / 浏览器」标签展示。

## 测试

- 后端：`test_wechat_album_entry.py` 覆盖微信内引导含小程序按钮、配置默认值与非法值、票据一次性与跨链接拒绝。
- 小程序：`test_wechat_mini.py` 参数化校验 `access.open_mode` 与配置一致。
- 回归：`test_wechat_album_links.py`、`test_wechat_mini.py`、`test_wechat_album_entry.py`。

## 回滚

只涉及路由返回参数、页面文案与测试；回滚对应 diff 即可，无数据库变更。
