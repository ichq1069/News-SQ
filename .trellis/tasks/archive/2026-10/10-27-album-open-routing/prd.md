# 相册打开端分流

## Goal

让「微信内直接打开」与「解锁后打开方式」两个配置在公众号链接、小程序解锁、浏览器回跳三条路径上都按预期生效，并给出清晰的用户引导。

## Background

- 绑定模型已有 `in_wechat_browsing` 与 `unlock_open_mode` 字段，管理端弹窗已有两个表单项。
- 小程序 `pages/unlock/unlock.js` 与 `utils/diy-page.js` 已按 `open_mode === "browser"` 复制链接。
- 公众号入口 `backend/app/api/wechat/album_router.py` 已有 `guide=1`、浏览器票据 `bt`、`_mini_unlock_url` 分支。
- 现有实现分支较多，缺少完整矩阵验收，部分文案与端判断不一致。

## Requirements

- R1 管理端两个配置可创建、编辑、持久化，并在列表中以可读文案展示。
- R2 `in_wechat_browsing=true`：微信内打开短链时直接进入授权或验证码流程，不强制跳浏览器。
- R3 `in_wechat_browsing=false`：微信内打开短链时展示引导页，提示右上角「在浏览器打开」，并提供复制链接与小程序解锁入口。
- R4 `unlock_open_mode=miniapp`：小程序解锁成功后进入小程序相册页。
- R5 `unlock_open_mode=browser`：小程序解锁成功后复制访问链接并提示到手机浏览器打开，不跳小程序相册。
- R6 非微信浏览器打开短链：无有效票据或会话时展示验证码页与小程序解锁入口；持有效票据时一次性消费并进入相册。
- R7 浏览器票据一次性使用、TTL 10 分钟；重复使用返回 410 并提示回公众号重新获取。
- R8 配置变更后新签发的链接立即生效；已签发链接保持原有语义直到过期。

## Non-Goals

- 不改变相册可见范围、日期模式与验证码策略。
- 不新增第三种打开方式。
- 不改小程序激励视频广告逻辑。

## Acceptance Criteria

- [ ] 2×2 配置矩阵（微信内开关 × 解锁后方式）逐项手动验证通过。
- [ ] 微信内关闭直开时，引导页文案与按钮在小程序内、Safari、Chrome 均正确。
- [ ] 浏览器票据重复使用、过期、跨链接使用均被拒绝。
- [ ] 小程序解锁后的 `open_mode` 行为与配置一致。
- [ ] 绑定创建/更新接口测试覆盖两个字段的默认值与非法值。
- [ ] 现有 `tests/backend/test_wechat_album_entry.py`、`test_wechat_album_links.py`、`test_wechat_mini.py` 通过。

## Notes

- 默认值保持 `in_wechat_browsing=true`、`unlock_open_mode=miniapp`，与现有行为一致。
- 管理端表单需要补充一句说明，解释两个开关的组合效果。
