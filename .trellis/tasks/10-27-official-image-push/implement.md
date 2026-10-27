# 订阅号二维码图片回复实施计划

## 前置

- 读 `.trellis/spec/xhs-backend/backend/index.md` 与 `guidelines.md`。
- 确认 `git status --short` 中本任务相关文件无他人未提交改动。

## 步骤

- [x] 1. `client.py` 为 `_request/get/post/upload` 增加可选 `timeout`，保持默认 60 秒。
- [x] 2. 新增 `services/wechat/image_reply.py`：下载校验、2MB 限制、TTL 缓存、上传临时素材、失败返回空串与 warning。
- [x] 3. `messages.py` 增加 `build_image_reply`，抽出 `_build_reply`，图片优先、客服消息补发文案、失败回退文本。
- [x] 4. `bridge.py` 增加 `BridgeReply`，`handle_bridge_message` 返回结构化结果；绑定分支携带 `qr_url`。
- [x] 5. 更新 `test_wechat_bridge.py` 适配新返回类型。
- [x] 6. 新增 `test_wechat_image_reply.py`：XML、缓存命中、下载异常、超限、上传失败、`handle_inbound` 图片/文本两条路径。
- [x] 7. 运行定向 pytest 与 `py_compile`。
- [x] 8. dispatch `trellis-check` 自查并修复。
- [ ] 9. 线上冒烟：向订阅号发送「绑定」，确认回复为图片消息，客服消息含绑定码。

## 验证命令

```bash
# 语法检查
cd /workspace/xhs && python3 -m py_compile backend/app/services/wechat/client.py backend/app/services/wechat/image_reply.py backend/app/services/wechat/bridge.py backend/app/services/wechat/messages.py

# 定向回归
cd /workspace/xhs && python3 -m pytest tests/backend/test_wechat_bridge.py tests/backend/test_wechat_image_reply.py -q
```

## 审查门

- 缓存 key 必须包含发起回复的账号 id。
- 日志不得输出完整 `qr_url`。
- 图片链路任一步失败都返回文本，不抛 500。
- 未获用户确认不 commit。

## 回滚点

- 回滚新增 `image_reply.py` 与 `bridge/messages/client` 改动即可恢复纯文本；无数据库迁移。
