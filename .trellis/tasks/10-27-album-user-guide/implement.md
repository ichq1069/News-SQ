# 相册访问手册页实施计划

## 步骤

- [x] 1. 后端新增 `/api/wechat/public/guide`，从 `miniprogram/config.js` 读取版本与更新时间。
- [x] 2. `mini.home_url` 生成并缓存小程序首页 URL Link，失败回退空串。
- [x] 3. 新增公开 `WechatGuidePage`，覆盖访问步骤、有效期、微信内、小程序、验证码、隐私与 FAQ。
- [x] 4. 路由注册 `/wechat/guide`，放在登录保护之外。
- [x] 5. 绑定页新增「复制手册链接」入口。
- [x] 6. 后端测试：版本接口、敏感字段、`mini_link` 注入、`home_url` 缓存与失败。
- [x] 7. `npx tsc --noEmit` 与定向 pytest。

## 验证命令

```bash
cd /workspace/xhs && python3 -m pytest tests/backend/test_wechat_album_entry.py tests/backend/test_wechat_mini.py -q
cd /workspace/xhs/frontend && npx tsc --noEmit
```

## 审查门

- 页面源码不得出现 token、OpenID、AppSecret。
- 未登录访问不得被重定向到登录页。
- 版本号只来自 `miniprogram/config.js`。

## 回滚点

- 无数据库变更；回滚前端路由与后端接口即可。
