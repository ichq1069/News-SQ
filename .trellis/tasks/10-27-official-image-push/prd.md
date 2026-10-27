# 订阅号图片消息发送真实图片

## Goal

订阅号回复二维码时发送微信图片消息，用户直接看到二维码；素材上传失败时降级为可点击文本链接。

## Background

- 用户发送关键词后，订阅号回复内容包含 `https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket=...` 文本。
- 拼接二维码链接的回复是 `backend/app/services/wechat/bridge.py::bind_qr_url`；`qrcodes.py` 只保存二维码记录与 `qr_url`。
- `backend/app/services/wechat/client.py` 已具备 `upload` 能力，`materials.py` 已演示 `media/upload` 与 `material/add_material` 调用。
- 被动回复当前统一使用 `build_text_reply`，位于 `backend/app/services/wechat/messages.py`。

## Requirements

- R1 二维码回复改为微信图片消息：上传临时素材 `POST /cgi-bin/media/upload?type=image`，被动回复 XML 使用 `<MsgType>image</MsgType><Image><MediaId>...</MediaId></Image>`。
- R2 素材内容从 `qr_url` 下载，限制 2MB 与 JPG/PNG 类型；下载或上传失败时回退为文本链接并记录 warning。
- R3 同一账号、同一 ticket 的 `media_id` 做进程内短缓存（建议 2 小时），避免重复上传；缓存失效后自动重传。
- R4 图片回复保留原有业务文案（绑定码、有效期、扫码自动绑定提示），文案与图片分两条回复时仍满足微信被动回复时限。
- R5 被动回复总耗时控制在 4 秒内；素材处理超时直接降级文本。
- R6 不改变二维码创建、绑定码、扫码统计与统一观众记录逻辑。

## Non-Goals

- 不改造群发、模板消息、草稿箱。
- 不把二维码图片持久化到素材库管理页。
- 不新增数据库表；缓存使用现有进程内结构。

## Acceptance Criteria

- [ ] 订阅号发送「绑定」后，回调响应 XML 的 `MsgType` 为 `image`，且包含有效 `MediaId`。
- [ ] 微信客户端收到可识别的二维码图片。
- [ ] 模拟下载失败、上传失败、超时三种情况，均返回文本链接且不抛 500。
- [ ] 同 ticket 连续触发两次，只上传一次素材。
- [ ] 绑定码、扫码统计、验证码回复的现有测试通过。
- [ ] 新增单元测试覆盖图片 XML 构造、缓存命中与降级路径。

## Notes

- 线上唯一拼接二维码链接的回复是订阅号「绑定」流程：`bridge.bind_qr_url` 生成服务号带参二维码，当前以文本链接发出。相册关键词回复携带的是访问链接与验证码，保持文本形态。
- 临时素材 `media_id` 有效期约 3 天，缓存 TTL 取 2 小时以留安全余量。
- 图片消息与文本消息不能在同一次被动回复中同时返回；需要拆分时，图片优先，业务文案通过客服消息或后续文本补发，具体实现见 `design.md`。
