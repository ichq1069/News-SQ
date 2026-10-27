# XHS 后端规范入口

适用路径：`xhs/backend/`。后端为 FastAPI + SQLAlchemy 2.0，运行时与 STB 完全独立。

## Pre-Development Checklist

先读对应代码，再动手：

1. 路由在 `backend/app/api/`，业务在 `backend/app/services/`，模型在 `backend/app/models/`。
2. 微信相关能力统一看 `backend/app/services/wechat/` 与 `backend/app/api/wechat/`。
3. 新增模型字段前，检查 `.trellis/spec/xhs-backend/backend/guidelines.md` 的存量库补列约定。
4. 改动小程序接口时，同时检查 `xhs/miniprogram/utils/api.js` 的请求路径与错误处理。
5. 涉及公众号/小程序合规时，先确认不会引入强制关注、绕过风控或永久公开私有资源。

## Quality Check

```bash
# 后端语法检查
cd /workspace/xhs && python3 -m py_compile backend/app/**/*.py

# 微信模块回归
cd /workspace/xhs && python3 -m pytest tests/backend/test_wechat_mini.py tests/backend/test_wechat_notify.py tests/backend/test_wechat_mini_pages.py -q
```

部署目标与冒烟方式见 `guidelines.md`。

## 细则

- [guidelines.md](./guidelines.md)
