# 相册访问手册页设计

## 结论

手册页作为 xhs 前端公开路由 `/wechat/guide`，不经过登录保护；版本号与更新时间由后端 `GET /api/wechat/public/guide` 从 `xhs/miniprogram/config.js` 读取，避免前后端各写一份。

## 模块与契约

### `api/wechat/album_router.py`

```python
GET /api/wechat/public/guide
-> {"mini_version": "2.3.0", "updated_at": "2026-...+08:00", "mini_link": "https://wxaurl.cn/..."}
```

- `_mini_guide_meta()` 读取 `Path(__file__).resolve().parents[4] / "miniprogram/config.js"`，正则取 `version`，`updated_at` 用文件 mtime 转 `Asia/Shanghai`。
- 以 mtime 做进程内缓存；文件更新后自动重新读取。
- `mini_link` 取 `mini_service.home_url(db)`；未配置小程序或生成失败返回 `""`，前端隐藏按钮。

### `services/wechat/mini.py`

```python
def home_url(db: Session) -> str
```

- `enabled(db)` 为假直接返回空串。
- 调 `/wxa/generate_urllink` 生成 `pages/index/index` 永久链接，缓存 1 小时；失败回退 1 小时，避免公开接口被反复触发。
- 日志只记录 `app_id` 与异常结果，不输出 secret。

### `pages/wechat-guide-page.tsx`（新增）

- 公开路由，移动端优先，`max-width: 720px`，长链接 `word-break: break-word`，避免横向滚动。
- 根据 UA 是否含 `MicroMessenger` 切换步骤文案。
- 内容分区：访问步骤、链接有效期、微信内打开、小程序解锁、验证码、隐私与转发、FAQ（`details/summary`）。
- 版本区展示 `小程序版本 x.y.z · 更新于 ...`；`mini_link` 非空时渲染「打开小程序」。
- 提供「复制手册链接」，复制 `origin + /wechat/guide`。
- 使用 `prefers-color-scheme: dark` 深色适配，不引入新的主题依赖。
- 页面不读取、不渲染任何 token、OpenID、AppSecret 或相册直链。

### `pages/wechat/bindings-page.tsx`

- 标题区新增「复制手册链接」按钮，复制 `origin + /wechat/guide` 并提示成功。

## 测试

- 后端：手册接口返回三段式版本号、`+08:00` 时间、无敏感字段；`mini_link` 可注入。
- 小程序：`home_url` 命中缓存只调用一次；失败后短时间返回空串。
- 前端：`npx tsc --noEmit`。

## 回滚

回滚公开路由、页面组件、手册接口与 `home_url` 即可；无数据库变更。
