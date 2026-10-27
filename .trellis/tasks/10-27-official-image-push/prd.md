# 订阅号图片消息发送真实图片

## Goal

订阅号回复绑定请求时先返回绑定码文本，再由后台任务补发微信二维码图片；素材处理失败时文本仍可指导用户手动绑定。

## Background

- 用户发送关键词后，订阅号回复内容包含 `https://mp.weixin.qq.com/cgi-bin/showqrcode?ticket=...` 文本。
- 拼接二维码链接的回复是 `backend/app/services/wechat/bridge.py::bind_qr_url`；`qrcodes.py` 只保存二维码记录与 `qr_url`。
- `backend/app/services/wechat/client.py` 已具备 `upload` 能力，`materials.py` 已演示 `media/upload` 与 `material/add_material` 调用。
- 被动回复当前统一使用 `build_text_reply`，位于 `backend/app/services/wechat/messages.py`。

## Requirements

- R1 绑定回复改为「文本 + 图片」两步：被动回复立即返回绑定码文本，后台任务上传临时素材 `POST /cgi-bin/media/upload?type=image`，再通过客服消息 `POST /cgi-bin/message/custom/send` 发送 `<msgtype>image</msgtype>`。
- R2 素材内容从 `qr_url` 下载，限制 2MB 与 JPG/PNG 类型；下载或上传失败时只记录 warning，已发送的文本继续可用。
- R3 同一账号、同一 ticket 的 `media_id` 做进程内短缓存（建议 2 小时），避免重复上传；缓存失效后自动重传。
- R4 文本保留绑定码、有效期与扫码自动绑定提示，并说明二维码稍后发送。
- R5 被动回复只做绑定码入库与文本构造，耗时与微信素材接口无关；素材处理在后台完成，超时或失败只记录日志。
- R6 不改变二维码创建、绑定码、扫码统计与统一观众记录逻辑。

## Non-Goals

- 不改造群发、模板消息、草稿箱。
- 不把二维码图片持久化到素材库管理页。
- 不新增数据库表；缓存使用现有进程内结构。

## Acceptance Criteria

- [ ] 订阅号发送「绑定」后，回调响应 XML 的 `MsgType` 为 `text` 且包含 6 位绑定码。
- [ ] 数秒内微信客户端收到可识别的二维码图片客服消息，出站消息记录 `msg_type=image`、`status=sent`。
- [ ] 模拟下载失败、上传失败、超时三种情况，文本回复均正常返回且不抛 500。
- [ ] 同 ticket 连续触发两次，只上传一次素材。
- [ ] 绑定码、扫码统计、验证码回复的现有测试通过。
- [ ] 新增单元测试覆盖后台图片发送、缓存命中与失败降级路径。

## Notes

- 线上唯一拼接二维码链接的回复是订阅号「绑定」流程：`bridge.bind_qr_url` 生成服务号带参二维码，当前以文本链接发出。相册关键词回复携带的是访问链接与验证码，保持文本形态。
- 临时素材 `media_id` 有效期约 3 天，缓存 TTL 取 2 小时以留安全余量。
- 图片消息与文本消息不能在同一次被动回复中同时返回；线上素材链路实测超过被动回复时限，因此文本走被动回复、图片走后续客服消息，具体实现见 `design.md`。
