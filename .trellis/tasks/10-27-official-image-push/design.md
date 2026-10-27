# 订阅号二维码图片回复设计

## 结论

订阅号收到「绑定」关键词时，被动回复改为二维码图片；绑定码与操作提示通过客服消息补发。素材上传失败、超时或格式不符时，整条回复回退为现有文本链接。

线上核对：订阅号 `特控`（id=2）收到「绑定」后，`bridge.bind_qr_url` 生成 `showqrcode?ticket=...` 并以文本发出；相册关键词回复携带访问链接与验证码，保持文本形态。

## 模块与契约

### `services/wechat/image_reply.py`（新增）

```python
QR_CACHE_TTL_SECONDS = 7200
QR_MAX_BYTES = 2 * 1024 * 1024
QR_CACHE_MAX_ITEMS = 256

def download_qrcode(qr_url: str, *, timeout: float = 1.2) -> tuple[bytes, str]
def qrcode_media_id(db: Session, account: WechatAccount, qr_url: str, *, deadline: float = 2.5) -> str
def clear_qr_cache() -> None
```

- `download_qrcode`：`httpx.stream` + `follow_redirects`，只接受 `image/jpeg`、`image/png`；流式累计超过 2MB 立即中止；读取前 32 字节用 `imghdr` 复核真实类型，返回 `(content, content_type)`。
- `qrcode_media_id`：缓存键 `(account.id, sha256(qr_url))`，命中直接返回 `media_id`；未命中先下载再调 `WechatClient.upload("/cgi-bin/media/upload", params={"type": "image"})`。
- 总预算由 `deadline` 控制：下载最多 `deadline * 0.45`，上传最多剩余时间（上限 2s）；超预算抛错后统一捕获，返回 `""`，由调用方降级。
- 失败只记录 `account.id` 与异常类型，日志不写完整 `qr_url`（ticket 不外泄）。

### `services/wechat/client.py`

`_request` / `get` / `post` / `upload` 增加可选 `timeout: float = 60`，仅影响调用方显式传入的请求；`40001/42001` 重试沿用同一 `timeout`。

### `services/wechat/bridge.py`

```python
@dataclass
class BridgeReply:
    text: str = ""
    qr_url: str = ""

def handle_bridge_message(...) -> Optional[BridgeReply]
```

- `handle_bridge_message` 由返回 `str` 改为返回 `BridgeReply`；无回复返回 `None`。
- 订阅号「绑定」分支返回 `BridgeReply(text=绑定码文案, qr_url=bind_qr_url(...))`；`bind_qr_url` 为空时只返回 text。
- 扫码/绑定成功等无二维码分支返回 `BridgeReply(text=...)`。

### `services/wechat/messages.py`

```python
def build_image_reply(to_user: str, from_user: str, media_id: str) -> str
```

- XML 结构：`<MsgType><![CDATA[image]]></MsgType><Image><MediaId><![CDATA[...]]></MediaId></Image>`。
- `handle_inbound` 统一走 `_build_reply(db, account, message, data, text, qr_url="")`：
  1. 有 `qr_url` 时先取 `qrcode_media_id`。
  2. 拿到 `media_id`：先 `send_text_reply(..., timeout=1.0)` 补发业务文案，失败只记 warning；被动回复返回图片 XML。
  3. `media_id` 为空：被动回复返回原文本（包含二维码链接），行为与现状一致。
- `send_text_reply` 增加 `timeout: float = 60` 参数，图片场景传 `1.0`。

## 时序

```text
微信回调 -> record_inbound -> bridge 生成绑定码与 qr_url
        -> image_reply 缓存命中? 是: media_id
                             否: 下载(<=1.1s) + 上传(<=1.4s)
        -> 客服消息补发绑定码文案(<=1s, 失败忽略)
        -> 返回 <MsgType>image</MsgType>
```

最坏路径预算 1.1 + 1.4 + 1.0 = 3.5s，低于 4s；任一步超时不阻塞，直接走文本回退。

## 缓存

- 进程内 `OrderedDict` + `threading.Lock`；TTL 2 小时，容量 256，超限淘汰最旧。
- 缓存按回复账号隔离：临时素材 `media_id` 属于发起回复的订阅号。
- 二维码 ticket 重建后 `qr_url` 变化，缓存自然失效。

## 兼容与回滚

- `handle_bridge_message` 的返回类型变化只影响 `messages.handle_inbound` 与 `test_wechat_bridge.py`，同步修改。
- 二维码创建、绑定码校验、扫码统计、统一观众逻辑不改。
- 回滚 `image_reply.py`、`bridge.py`、`messages.py`、`client.py` 即恢复纯文本回复；无数据库变更。

## 测试

- `build_image_reply`：标签、CDATA、CreateTime 存在。
- 缓存命中：连续两次返回同一 `media_id`，`upload` 只调用一次。
- 降级：下载抛错、超 2MB、类型不符、上传未返回 `media_id`，均返回 `""`。
- `handle_inbound`：绑定关键词返回图片 XML 且调用客服文本；`qrcode_media_id` 为空时返回文本 XML。
