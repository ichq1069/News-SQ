# XHS 后端开发细则

## 技术栈与分层

- Web：FastAPI，路由集中在 `backend/app/api/`，应用入口 `backend/app/main.py`。
- ORM：SQLAlchemy 2.0 声明式模型，`Mapped[...]` + `mapped_column`，模型在 `backend/app/models/`。
- 服务：可复用业务放 `backend/app/services/`；微信相关放 `backend/app/services/wechat/`。
- 配置：`backend/app/core/config.py` 与环境变量，禁止把密钥写进代码或日志。
- 数据库：线上 MySQL，测试常用 SQLite；不要假设两者行为完全一致。

## 微信模块约定

- 服务号、订阅号、小程序逻辑分别位于 `services/wechat/bridge.py`、`qrcodes.py`、`mini.py`、`mini_ads.py`、`mini_pages.py`。
- 路由位于 `api/wechat/`：`router.py`、`mini_router.py`、`notify_router.py`。
- 小程序令牌通过 `X-Mini-Token` 头传递；管理端令牌通过 `Authorization: Bearer`。
- openid、unionid、IP、UA 只存哈希：使用 `link_service.hmac_hex`，不要落明文。
- 微信错误统一转成 `WechatError`，再由路由转成 HTTP 响应；不要吞掉可诊断的错误。
- 激励广告解锁必须校验 nonce、广告位白名单和每日限额，见 `mini.py` 的 `unlock`。

## 笔记媒体类型判定

- 图文/视频按资产判定：笔记存在 `asset_type='video'` 且 `deleted_at IS NULL` 的 `NoteAsset` 即为视频笔记，其余为图文笔记；视频资产删除后该笔记回落为图文。
- 图片墙 `/api/notes/assets/wall` 用 `media=image|video` 表达该判定（EXISTS / NOT EXISTS 子查询），不新增笔记类型字段。

## 数据库变更

本项目微信模块不走完整 alembic 迁移链，采用两步：

1. 模型新增表：在 `backend/app/models/` 定义并加入 `backend/app/models/__init__.py`，启动时 `_ensure_wechat_tables` 会 `Base.metadata.create_all`。
2. 存量表新增列：在 `backend/app/core/database.py` 的 `_ensure_optional_columns` 中按表判断并 `ALTER TABLE`，默认值要与模型 `default` 一致。

新增字段后必须核对模型与线上库结构，避免只有模型没有列导致接口 500。

## 测试

- 测试目录：`xhs/tests/backend/`，使用 pytest。
- 微信相关优先跑 `test_wechat_mini.py`、`test_wechat_notify.py`、`test_wechat_mini_pages.py`。
- 单元测试使用测试数据库与会话，不访问真实微信接口；外部调用要注入或 mock。
- 修 bug 先补能复现的测试，再改实现。

## 部署与冒烟

```bash
# 同步后端代码
rsync -az -e "/usr/bin/ssh -i /tmp/opencode/vm_key -4 -p 22590 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o IdentitiesOnly=yes -o BatchMode=yes" \
  /workspace/xhs/backend/app/ root@161.97.156.14:/opt/xhs/backend/app/

# 重启并检查
ssh -i /tmp/opencode/vm_key -4 -p 22590 root@161.97.156.14 \
  "systemctl restart xhs-all-in-one && sleep 5 && systemctl is-active xhs-all-in-one"
```

冒烟判据：

```bash
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:18000/health
curl -sS "http://127.0.0.1:18000/api/wechat/mini/config?app_id=<appid>"
```

接口报错时先看 `journalctl -u xhs-all-in-one -n 100 --no-pager`，再比对模型与库结构。

## 禁止事项

- 不在日志、异常或接口响应中输出 AppSecret、私钥、access_token 明文。
- 不绕过验证码、风控、频率限制或平台授权。
- 不把私有相册资源改成无时效的公开裸链接。
- 不直接执行删除生产数据的命令；需要时先备份并让用户确认。
