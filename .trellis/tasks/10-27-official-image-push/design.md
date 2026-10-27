# 订阅号绑定二维码图片回复设计

## 结论

订阅号收到「绑定」关键词时，被动回复立即返回绑定码文本；后台线程生成服务号带参二维码、上传临时素材，再通过客服消息补发图片。素材任何一步失败都只记录日志，用户仍可按文本里的绑定码手动绑定。

线上核对：订阅号 `特控`（id=2）收到「绑定」后，`bridge.bind_qr_url` 生成 `showqrcode?ticket=...` 并以文本发出；线上实测二维码创建约 1.7s、图片下载 1.2-1.9s、素材上传 1.3-2.9s，合计超过被动回复 4-5 秒时限，因此图片必须异步发送。

## 模块与契约

### `services/wechat/image_reply.py`

```python
QR_CACHE_TTL_SECONDS = 7200
QR_MAX_BYTES = 2 * 1024 * 1024
QR_CACHE_MAX_ITEMS = 256

def download_qrcode(qr_url: str, *, timeout: float = 1.2) -> tuple[bytes, str]
def qrcode_media_id(db, account, qr_url, *, deadline: float = 15.0) -> str
def deliver_qrcode_image(db, subscription, openid, code) -> bool
def send_qrcode_message(subscription_id, openid, code, *, runner=None) -> None
def clear_qr_cache() -> None
```

- `download_qrcode`：`httpx.stream` + `follow_redirects`，只接受 `image/jpeg`、`image/jpg`、`image/png`；流式累计超过 2MB 立即中止；用文件头魔数复核真实类型。
- `qrcode_media_id`：缓存键 `(account.id, sha256(qr_url))`；未命中先下载再调 `WechatClient.upload("/cgi-bin/media/upload", params={"type": "image"})`；下载上限 5s、上传上限 10s，总预算 15s。
- `deliver_qrcode_image`：解析服务号 -> `bind_qr_url` -> `qrcode_media_id` -> `WechatClient.post("/cgi-bin/message/custom/send", msgtype=image)`；写入出站 `WechatMessage(msg_type="image")`，成功 `status=sent`，失败 `status=failed` 并返回 `False`。
- `send_qrcode_message`：默认起 daemon 线程，线程内自建 `SessionLocal`；`runner` 参数用于测试同步执行。线程异常只记 warning。

### `services/wechat/bridge.py`

```python
@dataclass
class BridgeReply:
    text: str = ""
    bind_code: str = ""

def bind_qr_url(db, account, code) -> str
```

- 订阅号「绑定」只创建绑定码并返回 `BridgeReply(text=绑定码文案, bind_code=code)`，不调用微信接口。
- 文案说明二维码稍后发送，同时给出关注服务号后发送 6 位数字的手动路径。
- `QR_CREATE_TIMEOUT_SECONDS` 调整为 5 秒，仅供后台 `bind_qr_url` 使用。

### `services/wechat/messages.py`

- `_build_reply(..., bind_code="")`：有 `bind_code` 时调用 `send_qrcode_message(account.id, message.openid, bind_code)`，调度失败只记 warning；始终返回文本 XML。
- `build_image_reply` 保留供图片 XML 单元测试与潜在复用，绑定流程不再走被动图片。
- `send_text_reply` 的 `timeout` 参数保持可选。

## 时序

```text
微信回调 -> record_inbound -> bridge 生成绑定码
        -> 被动回复文本(含绑定码)
        -> send_qrcode_message 起后台线程
               -> bind_qr_url(<=5s)
               -> 下载(<=5s) + 上传(<=10s)
               -> 客服消息发送图片(<=10s)
               -> 写出站 WechatMessage
```

被动回复耗时与微信素材接口无关；后台任务总预算 15 秒，超时或失败不影响已送达的文本。

## 缓存

- 进程内 `OrderedDict` + `threading.Lock`；TTL 2 小时，容量 256，超限淘汰最旧。
- 缓存按回复账号隔离：临时素材 `media_id` 属于发起回复的订阅号。
- 二维码 ticket 重建后 `qr_url` 变化，缓存自然失效。

## 兼容与回滚

- `handle_bridge_message` 返回类型变化只影响 `messages.handle_inbound` 与测试。
- 二维码创建、绑定码校验、扫码统计、统一观众逻辑不改。
- 回滚 `image_reply.py`、`bridge.py`、`messages.py`、`client.py` 即恢复纯文本回复；无数据库变更。

## 测试

- `build_image_reply`：标签、CDATA、CreateTime 存在。
- 缓存命中：连续两次返回同一 `media_id`，`upload` 只调用一次。
- 降级：下载抛错、超 2MB、类型不符、上传未返回 `media_id`，均返回 `""`。
- `deliver_qrcode_image`：客服消息 payload 为 `msgtype=image`，出站记录 `sent`；发送异常记录 `failed`。
- `handle_inbound`：绑定关键词返回文本 XML 并调度后台任务；调度抛错仍返回文本。
