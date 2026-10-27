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

## 订阅号绑定二维码图片回复

- 订阅号「绑定」的被动回复只返回绑定码文本：`bridge.BridgeReply(text, bind_code)`；不得在回调内创建二维码或上传素材。
- `messages._build_reply` 收到 `bind_code` 后调用 `image_reply.send_qrcode_message` 起后台线程；调度失败只记 warning，文本照常返回。
- 后台任务 `deliver_qrcode_image` 依次执行 `bind_qr_url`、`qrcode_media_id`、客服消息 `msgtype=image`，并写出站 `WechatMessage`；成功 `status=sent`，失败 `status=failed`。
- 临时素材走 `/cgi-bin/media/upload?type=image`，缓存键 `(account.id, sha256(qr_url))`，TTL 7200 秒、容量 256。
- 下载只接受 `image/jpeg`、`image/jpg`、`image/png`，流式累计超过 2MB 立即中止；用文件头魔数复核类型，不使用已弃用的 `imghdr`。
- 后台预算 15 秒：二维码创建 5 秒、下载 5 秒、上传 10 秒；新增微信链路必须复用 `WechatClient` 的 `timeout` 参数，禁止回到固定 60 秒。
- 图片失败不回溯修改已发送文本；文本必须始终包含绑定码和手动关注服务号发送绑定码的指引。

## 笔记媒体类型判定

- 图文/视频按资产判定：笔记存在 `asset_type='video'` 且 `deleted_at IS NULL` 的 `NoteAsset` 即为视频笔记，其余为图文笔记；视频资产删除后该笔记回落为图文。
- 图片墙 `/api/notes/assets/wall` 用 `media=image|video` 表达该判定（EXISTS / NOT EXISTS 子查询），不新增笔记类型字段。

## 抓取笔记的媒体落库

- `api/platforms/xhs/crawl.py::_save_normalized_notes` 先写 `image` 资产再写 `video` 资产；视频笔记同时保留封面图片资产。
- 图片地址来自 `image_urls`，为空时回退 `cover_url`；写入前用 `dict.fromkeys` 去重，避免重复资产与重复下载。
- `_raw_with_metrics` 在 `raw_json` 顶层补齐 `cover_url`、`image_urls`、`video_url`、`type`；raw 已有同名键时保留 raw 值。
- 覆盖旧资产继续走 `asset_reaper.reaper_reap_asset(..., remove_row=True)`；不新增数据库列，不需要迁移。
- 回归断言：保存含封面的视频笔记后，`NoteAsset` 同时存在 image 与 video，`_serialize_note.cover_url` 非空。

## 相册打开端分流

- `WechatAlbumBinding.in_wechat_browsing` 控制微信内短链：`true` 直接授权或验证码，`false` 展示「在浏览器打开」引导页。
- 微信内引导页必须同时提供右上角浏览器打开提示、复制链接按钮与 `_mini_unlock_url` 小程序入口；三个返回点（`guide=1`、带 `bt`、无 OAuth）行为保持一致。
- `unlock_open_mode` 只允许 `miniapp|browser`，默认 `miniapp`；小程序 `mini.access()` 原样返回该值，前端据此跳相册或复制链接。
- 浏览器票据 `bt` 只在非微信 UA 消费，`consume_browser_ticket` 一次性使用且校验 `link_id`；过期、复用、跨链接统一 410。
- 配置默认值保持 `in_wechat_browsing=true`、`unlock_open_mode=miniapp`，修改不得改变已签发链接的既有语义。

## 公开手册与小程序版本

- 手册页 `/wechat/guide` 由前端公开路由渲染，后端只提供 `GET /api/wechat/public/guide` 元信息，不要求登录。
- 小程序版本号唯一来源是 `xhs/miniprogram/config.js`；后端按 `Path(__file__).resolve().parents[4] / "miniprogram/config.js"` 读取，并以 mtime 缓存。
- 小程序首页链接通过 `mini.home_url(db)` 生成 `/wxa/generate_urllink`，缓存 1 小时、失败回退 1 小时；未配置小程序时返回空串，前端隐藏入口。
- 公开接口只返回版本、更新时间和 URL Link，不得返回 OpenID、token、AppSecret 或相册私有直链。

## 数据库变更

本项目微信模块不走完整 alembic 迁移链，采用两步：

1. 模型新增表：在 `backend/app/models/` 定义并加入 `backend/app/models/__init__.py`，启动时 `_ensure_wechat_tables` 会 `Base.metadata.create_all`。
2. 存量表新增列：在 `backend/app/core/database.py` 的 `_ensure_optional_columns` 中按表判断并 `ALTER TABLE`，默认值要与模型 `default` 一致。

新增字段后必须核对模型与线上库结构，避免只有模型没有列导致接口 500。

## 统一观众档案

- 统一观众只覆盖微信侧身份（公众号粉丝 + 小程序用户），SQ 平台账号与 STB 账号不纳入 `unified_users`。
- `uid` 由 `services/unified/uid.py` 生成：前缀 `U` + 8 位 Crockford Base32（字符集排除 `I/L/O/U`）。
- 身份键优先级：有 UnionID 用 `unionid:<sha256>`，否则用 `<channel>:<account_id>:<sha256(openid)>`；小程序固定为 `wechat_mini:0:<mini_openid_hash>`。
- UnionID 链接会归并渠道链接，`meta.channels` 记录身份出现过的渠道；渠道身份卡仍由原始订阅者/小程序用户表聚合，不能只依赖链接表展示。
- 合并在目标用户名下保留，源用户标记 `merged` 并写入 `merged_into_id`；末条解绑标记 `archived`，禁止物理删除。
- 新增或调整身份来源时同步更新 `services/unified/sync.py`，并执行 `python -m backend.app.services.unified.sync --once` 回填；回填结果需核对 `subscribers`、`mini_users`、`users`、`links`、`errors`。
- STB 侧只提供只读聚合：`POST /album-views` 与 `POST /albums` 需校验 `STB_SERVICE_TOKEN`，SQ 通过 `services/unified/stb.py` 代理，不向 STB 写入统一身份。
- 相册阅读量按观众 + 相册统计 `dateKeys` 并集去重；浏览量取 `count` 之和，不能把每条链接的阅读天数直接相加。

## 北京时间约定

- 后端统一使用 `backend/app/core/time.py`：日边界与统计区间用 `SHANGHAI_TZ`、`shanghai_now`、`shanghai_day_start`、`shanghai_range`，输出时间用 `to_shanghai_iso`。
- 数据库沿用既有 naive datetime 存储，不迁移历史数据；新增查询按北京时间解释，禁止依赖服务器本地时区。
- 前端展示统一走时间工具：SQ 用 `frontend/src/lib/datetime.ts`，STB 用 `view/src/utils/datetime.ts`（dayjs + utc/timezone）；页面里不要再手写 `toLocaleString` 或直接切片时间字符串。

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
