# 小程序分群运营与订阅编排设计

Feature Name: mini-ops-automation
Updated: 2026-12-04

## Description

在现有分群、订阅、通知、成长体系之上新增三个能力：分群自动奖励规则、按钮到订阅模板的绑定、回归快捷订阅。核心设计原则是复用已有原语（分群条件、授权记录、发送管道、奖励发放函数），只新增规则、台账、绑定三类数据与调度入口。

```mermaid
graph TD
    A["小程序登录 login"] --> B["mini_ops.evaluate_login"]
    B --> C["匹配 login 规则"]
    C --> D["发放奖励 grant_reward"]
    E["定时任务 segment scheduler"] --> F["mini_ops.run_schedule"]
    F --> G["匹配 schedule 规则"]
    G --> D
    D --> H["台账 WechatMiniSegmentGrant"]
    G --> I["召回通知 notify_comeback"]
    I --> J["订阅发送 _send_one"]
    K["小程序按钮点击"] --> L["读取 NotifyBinding"]
    L --> M["wx.requestSubscribeMessage"]
    M --> N["POST /mini/subscribe 记录授权"]
    O["回归快捷订阅页"] --> M
    O --> P["服务号授权 H5"]
    P --> Q["record_official_consent"]
```

## Architecture

新增一个服务模块 `mini_ops.py`、一个管理端路由 `mini_ops_router.py`、一个调度线程，以及小程序端一个订阅工具模块和回归订阅页。

- 登录链路：在 `mini.py` 登录完成、`last_login_at/prev_login_at` 已更新后调用 `mini_ops.evaluate_login(db, user)`。该调用在独立 try 中执行，异常不得中断登录。
- 定时链路：新增 `start_segment_ops_scheduler(interval)`，在 `main.py` lifespan 中与现有调度器一起启动和关闭。调度线程每分钟唤醒一次，当北京时间到达 09:00 且 `WechatMiniSegmentRun` 当日无完成记录时执行 `run_schedule`，确保仅跑一次且重启后可补跑。
- 发送链路：召回通知复用 `notifications.send_notification` 的受众解析与发送能力，或对单用户直接调用 `_send_one` 加 `_consume_consent`。
- 管理端：新增前端页「分群运营」与「按钮订阅」，挂在现有微信管理菜单下。
- 小程序端：新增 `utils/notify-bindings.js` 统一请求授权；在 `unlock.js` 等按钮处调用；新增回归订阅页或复用弹层组件。

## Components and Interfaces

### 后端服务 `backend/app/services/wechat/mini_ops.py`

```python
def list_rules(db, *, account_id=0) -> list[dict]
def save_rule(db, payload: dict, *, operator_id: int) -> dict
def delete_rule(db, rule_id: int) -> None
def evaluate_login(db, user) -> list[dict]        # 登录后调用，幂等
def run_schedule(db, *, now=None) -> dict         # 定时任务一次执行
def grant_reward(db, user_id: int, rule) -> dict  # points/unlock/makeup/group/item/group_code/album_code
def list_grants(db, *, rule_id=None, page=1, size=20) -> dict
def list_bindings(db, *, account_id=0) -> list[dict]
def save_binding(db, payload: dict) -> dict
def resolve_binding(db, button_key: str) -> dict | None
def comeback_subscribe_url(db, session) -> dict   # 服务号 web-view 授权链接 + 小程序模板
def notify_comeback(db, rule, user_id: int) -> dict  # 小程序优先，回退服务号
def redeem_album_code(db, session, code: str) -> dict
```

`evaluate_login` 流程：
1. 取启用且 `trigger_mode='login'` 的规则。
2. 对每条规则遍历 `rule.segments`，命中任一 `mini_segments.segment_condition(segment)` 即视为命中。
3. 命中后调用 `_can_grant` 检查有效期、冷却、每日上限与台账幂等。
4. 调用 `grant_reward` 并使用 `WechatMiniSegmentGrant` 唯一键 `(rule_id, user_id, grant_date)` 保证当天一次。

`run_schedule` 流程：
1. 取启用且 `trigger_mode='schedule'` 的规则。
2. 对每条规则合并 `rule.segments` 的 `mini_segments.segment_user_ids` 并去重。
3. 过滤规则冷却窗口、全局 7 天召回冷却与当日上限。
4. 逐用户发放，成功则按需 `notify_comeback`。
5. 写 `WechatMiniSegmentRun` 运行记录。

全局召回冷却查询：对 `WechatMiniSegmentGrant` 按 `user_id` 取最近 `created_at`，并只统计关联规则的 `trigger_mode='schedule'` 且 `notify_enabled=1` 的记录，早于 7 天或不存在时才允许本次召回。该查询按 `(user_id, created_at)` 建复合索引。

`notify_comeback` 先读取用户小程序授权额度，额度大于 0 时调用 `_send_one` 发送并在成功后 `_consume_consent`；额度为 0 时查询服务号授权并发送；两类都不可用则写 `skipped` 记录。

### 后端路由 `backend/app/api/wechat/mini_ops_router.py`

管理端：

- `GET /wechat/mini-admin/ops/rules`
- `POST /wechat/mini-admin/ops/rules`
- `PUT /wechat/mini-admin/ops/rules/{rule_id}`
- `POST /wechat/mini-admin/ops/rules/{rule_id}/toggle`
- `DELETE /wechat/mini-admin/ops/rules/{rule_id}`
- `GET /wechat/mini-admin/ops/grants`
- `GET /wechat/mini-admin/ops/bindings`
- `POST /wechat/mini-admin/ops/bindings`
- `PUT /wechat/mini-admin/ops/bindings/{binding_id}`
- `POST /wechat/mini-admin/ops/bindings/{binding_id}/toggle`

小程序端：

- `GET /wechat/mini/notify/bindings` 返回启用绑定映射
- `GET /wechat/mini/notify/comeback` 返回小程序模板与服务号授权链接
- 复用 `POST /wechat/mini/subscribe` 记录授权，扩展 `button_key` 字段

### 小程序 `utils/notify-bindings.js`

```javascript
let cache = null
async function load(force) { /* GET /notify/bindings，缓存一次 */ }
async function requestFor(buttonKey) {
  const binding = (await load())[buttonKey]
  if (!binding || !binding.mini_template_id) return
  try {
    const res = await wx.requestSubscribeMessage({ tmplIds: [binding.mini_template_id] })
    if (res[binding.mini_template_id] === 'accept') {
      await post('/mini/subscribe', { items: [{ template_id, status: 'accept' }], button_key: buttonKey })
    }
  } catch (e) { /* 静默，按钮继续 */ }
}
module.exports = { requestFor }
```

按钮接入点：
- `pages/unlock/unlock.js` 的 `watchAd` 在 `show()` 前调用 `requestFor('unlock_ad')`。
- `pages/mine/mine.js` 的 `enableNotify` 调用 `requestFor('mine_notify')`。
- 上传、签到、分享按钮各自调用对应 `button_key`。

### 管理端页面

- `frontend/src/pages/wechat/mini-ops-page.tsx`：规则列表与编辑抽屉（分群、触发模式、奖励类型与参数、冷却、上限、有效期、通知绑定、启停），下方发放台账。
- `frontend/src/pages/wechat/mini-notify-bindings-page.tsx`：按钮绑定表格，模板下拉来自 `fetchWechatSubscribeTemplates({channel:'mini'})` 与 official，支持手工输入模板 id。

## Data Models

### WechatMiniSegmentRule

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| account_id | int | 0 表示全局 |
| name | str(64) | 规则名 |
| segments | JSON | 分群键列表，如 `["silent_7","silent_14"]` |
| trigger_mode | str(16) | login/schedule |
| reward_type | str(16) | points/unlock/makeup/group/item/group_code/album_code |
| reward_payload | JSON | 如 `{"amount":20}` `{"group_id":3,"days":7}` `{"item_id":"unlock"}` `{"binding_id":12,"expires_days":7}` |
| return_days | int | 回流阈值，默认 7 |
| cooldown_days | int | 冷却天数，默认 0 |
| daily_cap | int | 每日上限，0 为不限 |
| notify_enabled | bool | 是否发送召回通知 |
| notify_button_key | str(32) | 关联按钮绑定 |
| start_at / end_at | datetime | 有效期 |
| priority | int | 数值大优先 |
| enabled | bool | |
| created_by | int | |
| created_at / updated_at | datetime | |

索引：`(account_id, trigger_mode, enabled)`。分群多选以 JSON 存储，定时任务启动时一次性加载规则后在内存按分群分桶，避免 JSON 索引限制。

### WechatMiniSegmentGrant

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| rule_id | int | |
| user_id | int | |
| segment | str(16) | 发放时快照 |
| grant_date | str(10) | YYYY-MM-DD 北京时区 |
| reward_type | str(16) | |
| reward_payload | JSON | 实发快照 |
| status | str(16) | granted/skipped/failed |
| note | str(255) | 失败或跳过原因 |
| created_at | datetime | |

唯一约束：`(rule_id, user_id, grant_date)`。

### WechatMiniSegmentRun

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| run_date | str(10) | 当日去重 |
| started_at / finished_at | datetime | |
| scanned / granted / skipped / failed | int | 统计 |
| detail | JSON | 每规则计数 |
| status | str(16) | running/done/failed |

唯一约束：`run_date`。

### WechatMiniNotifyBinding

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| account_id | int | |
| button_key | str(32) | 唯一 |
| label | str(64) | 展示名 |
| channel | str(16) | mini/official/both |
| mini_template_id | str(128) | 可空 |
| official_template_id | str(128) | 可空 |
| page | str(255) | 落地页 |
| title | str(128) | |
| content | str | |
| data_json | JSON | 默认字段值 |
| enabled | bool | |
| sort | int | |
| updated_at | datetime | |

唯一约束：`(account_id, button_key)`。

### WechatMiniAlbumUnlockCode

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| code | str(32) | 唯一兑换码 |
| user_id | int | 归属用户 |
| rule_id | int | 来源规则，可空 |
| binding_id | int | 目标相册绑定 |
| expires_at | datetime | 可空 |
| used_at | datetime | 可空 |
| used_subject_hash | str(64) | 核销主体哈希 |
| created_at | datetime | |

唯一约束：`(code)`；索引：`(user_id, used_at)`。

`album_code` 发放时生成 1 个仅归属该用户的码；小程序输入码后，系统校验 `user_id` 与有效期，随后为 `used_subject_hash + binding_id + 当日 day_key` 写入或复用 `WechatMiniUnlock` 记录，实现免广告解锁当天相册。核销入口新增 `POST /wechat/mini/album-unlock/redeem`。

### 授权记录扩展

`WechatSubscribeConsent` 新增 `button_key VARCHAR(32) NOT NULL DEFAULT ''`，通过 `database._ensure_optional_columns` 补列。小程序授权仍用 `quota` 累加，服务号授权仍为一次性。

## Correctness Properties

1. 幂等性：同一 `(rule_id, user_id, grant_date)` 最多一条成功发放记录。
2. 原子性：奖励发放与台账写入在同一事务内提交或回滚。
3. 分群一致：登录判定调用 `mini_segments.segment_condition`，与后台统计口径同源。
4. 触发模式隔离：`silent_*` 与 `never_login` 只走定时，`new/returning/active/dau` 只走登录。
5. 多分群命中：规则内任一选定分群条件成立即触发，同一规则当日只发放一次。
6. 全局召回冷却：同一用户 7 天内最多获得一次召回奖励，跨规则生效。
7. 授权扣减：小程序订阅消息发送成功后才扣减 `quota`，失败不扣减。
8. 渠道优先级：召回通知先发小程序，小程序额度为零时回退服务号。
9. 配置热生效：绑定模板 id 每次点击读取最新配置，小程序端缓存按会话或短 TTL 刷新。

## Error Handling

- 登录判定异常：记录 warning，回滚本轮事务，登录照常返回。
- 定时任务单用户异常：写 `failed` 台账，继续下一个用户。
- 定时任务整体异常：写 `WechatMiniSegmentRun.status=failed`，下次 tick 重试当日未完成部分。
- 规则参数非法：接口返回 400，中文错误信息。
- 绑定模板为空：小程序跳过订阅，不改按钮行为。
- 通知发送失败：记录跳过原因，保留已发奖励，不回滚奖励。
- 服务号授权链接生成失败：快捷订阅页仅展示小程序订阅并提示服务号暂不可用。
- 相册解锁码核销失败：归属不符、已核销、已过期分别返回 400 中文提示，未核销前不写解锁记录。
- 兑换码生成失败：整条规则发放回滚并记录失败台账。

## Test Strategy

- 单元测试：`segment_condition` 与多分群匹配、`_can_grant` 冷却与全局 7 天频控、`grant_reward` 七种奖励类型、台账唯一键冲突。
- 幂等测试：同一用户同日重复登录、定时任务重复执行、相册解锁码重复核销。
- 接口测试：规则 CRUD 校验、绑定 CRUD 校验、`/notify/bindings` 只返回启用项。
- 集成测试：登录触发回流奖励并写积分流水；定时任务扫描沉默用户并生成召回通知。
- 前端测试：规则表单必填与非法组合提示、模板下拉加载、手工 id 覆盖。
- 小程序手测：按钮接受/拒绝授权、模板为空降级、回归订阅小程序与服务号两条路径。

## Rollout

1. 后端建表与补列，部署后 `systemctl restart xhs-all-in-one.service`，验证 `/api/health`。
2. 前端新增菜单与页面，`npm run build`。
3. 小程序接入订阅工具与回归订阅页，`config.js` 与 `package.json` 版本同步后上传。
4. 先在测试规则上验证幂等与通知扣减，再开放给运营。

## References

[^1]: (backend/app/services/wechat/mini.py#L430) - 小程序登录与 last/prev_login 滚动
[^2]: (backend/app/services/wechat/mini_segments.py#L32) - 分群 SQL 条件
[^3]: (backend/app/services/wechat/notifications.py#L769) - 订阅消息发送 `_send_one`
[^4]: (backend/app/services/wechat/notifications.py#L435) - 服务号授权记录
[^5]: (backend/app/services/wechat/notifications.py#L471) - 小程序授权记录
[^6]: (backend/app/services/wechat/mini_growth.py#L613) - 解锁次数发放
[^7]: (backend/app/services/wechat/mini_growth.py#L726) - 积分发放
[^8]: (backend/app/core/database.py#L98) - 存量库补列机制
[^9]: (backend/app/models/wechat_notify.py#L1) - 订阅者/模板/授权模型
[^10]: (backend/app/services/wechat/mini_segments.py#L198) - 现有分群发放（积分/商品/兑换码）
[^11]: (backend/app/services/wechat/mini_growth.py#L1206) - 用户组兑换码生成
[^12]: (backend/app/services/wechat/mini_growth.py#L1254) - 兑换码核销
[^13]: (backend/app/models/wechat_mini.py#L104) - 相册解锁记录模型
