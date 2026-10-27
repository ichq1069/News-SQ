# 相册打开端分流实施计划

## 步骤

- [x] 1. 微信内引导页补 `_mini_unlock_url`，覆盖 `guide=1`、带票据、无 OAuth 三条路径。
- [x] 2. 管理端两个配置项补充组合说明文案。
- [x] 3. 新增绑定创建/更新测试：默认值与 `unlock_open_mode` 非法值。
- [x] 4. 新增微信内引导页测试：包含小程序按钮与浏览器打开提示。
- [x] 5. 新增浏览器票据一次性与跨链接测试。
- [x] 6. 新增小程序 `access.open_mode` 参数化测试。
- [x] 7. 运行定向测试与前端类型检查。

## 验证命令

```bash
cd /workspace/xhs && python3 -m pytest tests/backend/test_wechat_album_entry.py tests/backend/test_wechat_album_links.py tests/backend/test_wechat_mini.py -q
cd /workspace/xhs/frontend && npx tsc --noEmit
```

## 审查门

- 微信内引导页三个返回点行为一致。
- 票据只在浏览器侧消费，且一次有效。
- 配置默认值保持 `true` / `miniapp`。

## 回滚点

- 无数据库变更；回滚相关源码与测试即可。
