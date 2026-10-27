# 技术设计：微信观众档案、统一统计与北京时间

## 1. 总体架构

```mermaid
graph LR
  FE["微信模块前端 React"] --> API["SQ FastAPI /api/wechat/*"]
  API --> DB["MySQL 统一观众表 + 微信表 + 相册链接"]
  API --> STB["STB Admin API /api/admin/unified/stats"]
  STB --> MDB["MongoDB 相册/图片"]
```

- 统一观众与档案完全在 SQ（FastAPI + MySQL）内完成。
- STB 只提供聚合统计数字，不参与身份识别，也不引入 `unifiedId` 字段。
- 微信观众身份来自 `wechat_subscribers`（公众号/小程序关注记录）与 `wechat_mini_users`（小程序登录记录）。

## 2. 数据模型（新增 `backend/app/models/unified.py`）

`unified_users`
- `id` PK
- `uid` VARCHAR(16) UNIQUE（`U` + 8 位 Crockford Base32）
- `display_name` VARCHAR(128) DEFAULT ''（管理员备注名）
- `last_seen_at` DATETIME NULL（冗余，用于列表排序与搜索）
- `status` VARCHAR(16) DEFAULT 'active'（`active` / `merged`）
- `merged_into_id` INT NULL
- `created_at`、`updated_at`

`unified_user_links`
- `id` PK、`unified_id` FK（索引）
- `source` VARCHAR(16)：`wechat_official` / `wechat_mini`
- `external_id` VARCHAR(191)：`unionid:<sha256>` 或 `<channel>:<account_id>:<openid_hash>`
- `username` VARCHAR(128)（昵称快照，用于搜索）
- `meta` JSON：`account_id`、`openid_masked`、`unionid_masked`、`channels`
- `created_at`、`updated_at`
- UNIQUE(`source`, `external_id`)，INDEX(`unified_id`)

`unified_user_actions`（审计）
- `id`、`actor_user_id`、`action`（`link`/`unlink`/`merge`/`rename`/`sync`）、`source_uid`、`target_uid`、`payload` JSON、`created_at`

新表随启动时 `Base.metadata.create_all` 创建，与微信模块建表方式一致。

## 3. 身份解析与合并

身份键：
- 有 UnionID：`unionid:<sha256(unionid)>`（跨渠道共享）
- 无 UnionID：`<channel>:<account_id>:<sha256(openid)>`（渠道内唯一）

解析顺序：
1. 有 UnionID 时先查 `unionid:` 链接，命中即复用其 `uid`。
2. 未命中则查渠道键；命中即复用。
3. 都未命中则新建 `unified_users` 与链接。

UnionID 补全时（绑定码流程、OAuth 返回）：把已有的渠道键链接归并到 `unionid:` 链接的 `uid` 下；若该 `uid` 尚不存在则新建，并迁移渠道链接。

手动操作（仅 admin）：
- 合并：目标 uid 保留，源 uid 标记 `merged` 并记录 `merged_into_id`；链接改挂目标；冲突链接去重；写审计；查询源 uid 时返回目标档案并带 `merged_from`。
- 解绑单条链接后，若该 uid 已无链接则标记为归档（`status='merged'` 不适用，新增 `archived` 状态）。
- 备注名写入 `display_name`，不覆盖昵称快照。

## 4. 回填与增量同步

- 回填脚本 `backend/app/scripts/unified_sync.py --once`：
  - 读取全部 `wechat_subscribers` 与 `wechat_mini_users`，按 UnionID 分组。
  - 有 UnionID 组 → 一条 `unionid:` 链接；无 UnionID 记录 → 各自渠道链接。
  - 更新 `last_seen_at`（取 `subscriber.last_seen_at`、`mini_user.last_login_at` 的最大值）。
  - `display_name` 仅在为空时写入最新昵称；备注名不覆盖。
  - 幂等：以 UNIQUE(`source`,`external_id`) 判重，重复执行零新增。
- 增量：
  - 订阅入库 `record_inbound_subscriber`、扫码事件、小程序登录写入后调用 `ensure_identity()`（best-effort，异常只记日志）。
  - APScheduler 每 10 分钟执行一次 `sync_audience()` 兜底，单次上限 1000 条。
- 启动时不自动全量回填，避免拖慢启动；首次上线手动执行一次脚本。

## 5. SQ 接口（新增 `api/wechat/audience_router.py`，前缀 `/wechat`）

- `GET /stats/overview?days=7|30&refresh=0`
  - `{range:{start,end,days,timezone}, audience:{...}, sq:{...}, stb:{available,...}, daily:[{day, messages, scans, unlocks, album_opens, sq_notes, stb_uploads}]}`
- `GET /audience?q=&page=&page_size=`
  - 返回 `{uid, display_name, nickname, channels, subscribed, last_seen_at, unlock_count}`；`q` 匹配 uid、备注名、昵称、脱敏 OpenID。
- `GET /audience/{uid}`
  - 概览：身份卡（渠道、账号、脱敏 OpenID、UnionID 是否已合并、关注状态、首次/最近活跃、登录次数、解锁次数、绑定状态）。
- `GET /audience/{uid}/records?type=messages|scans|consents|unlocks|bindcodes|albums&page=&page_size=`
  - `messages`：`account_id + openid`（由 subscribers 还原原始 OpenID）查 `wechat_messages`
  - `scans`：`openid_hash` 查 `wechat_qrcode_events`，联表渠道名
  - `consents`：`subscriber_id` 查 `wechat_subscribe_consents`
  - `unlocks`：`subject_hash`（UnionID 或 OpenID 哈希）查 `wechat_mini_unlocks`
  - `bindcodes`：`openid_hash` 查 `wechat_bind_codes`
  - `albums`：先按 `subject_hash` 查 `wechat_album_links`（授权/打开次数/最近打开），再联表 `wechat_album_bindings` 取相册名；随后按这批 `link_id` 调用 STB 汇总接口补齐阅读量、浏览量，并按 `album_id` 取相册总浏览量/关注数。STB 不可用时只隐藏这两组列。
- `PATCH /audience/{uid}`（admin）`{display_name}`
- `POST /audience/merge`（admin）`{source_uid, target_uid}`
- `POST /audience/{uid}/links`（admin）/ `DELETE /audience/{uid}/links/{link_id}`（admin）
- `POST /audience/sync`（admin）触发一次增量同步

现有 `GET /wechat/users` 响应增加 `uid` 字段（懒补齐），前端用户列表据此跳转档案；消息、扫码、绑定列表按各自 openid_hash 解析 uid 后提供“档案”入口。

## 6. STB 接口与时间

新增 `server/src/routes/unified.js`，挂载 `/api/admin/unified`，走现有服务令牌：

- `GET /api/admin/unified/stats?days=7|30`
  - `{albums, images, storageBytes, uploads, daily:[{day, images}], timezone:"Asia/Shanghai"}`
- `POST /api/admin/unified/album-views`
  - 入参 `{linkIds:[number]}`（分片 ≤ 200）
  - 出参 `{items:[{linkId, count, days, firstAt, lastAt}]}`，数据源 `AlbumLinkView`：`count` 求和、`days` 为 `dateKey` 去重数
- `POST /api/admin/unified/albums`
  - 入参 `{albumIds:[string]}`（分片 ≤ 200）
  - 出参 `{items:[{albumId, viewCount, followerCount, imageCount}]}`

时间工具 `server/src/utils/shanghaiTime.js`：
- `startOfShanghaiDay`、`startOfShanghaiWeek`（周一起始）、`startOfShanghaiMonth`、`shanghaiDayKey`、`formatShanghai`
- 内部用 `Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai'})` 求日期键，再回推 UTC 边界，避免手算时差。

改造 `routes/admin.js` 中 12 处本地日期计算（今日/本周/本月等）改用该工具。

## 7. 统计口径与性能

- 微信指标按 `created_at` 在 `[start, end)` 内计数，边界由 `Asia/Shanghai` 生成。
- 每日序列：微信表按 `created_at` 的北京日期分组；SQ 表同理；STB 由 STB 侧按 `images.date` 聚合后回传。
- SQ 每日轴由后端生成完整日期列表（含 0），避免前端补洞。
- 相册访问计数：阅读量 = 该观众全部链接下 `AlbumLinkView.dateKey` 的去重数（按天去重）；浏览量 = `AlbumLinkView.count` 求和；打开次数继续取 SQ `open_count`。三者并列展示，不做换算。
- 相册总览：`Album.viewCount` 与 `followerCount` 作为该相册的参考列，与观众个人计数分列显示。
- STB 调用超时 5 秒，失败返回 `stb.available=false` 并附错误摘要，页面其余部分正常。
- 缓存：进程内 `{(days): (expires_at, payload)}`，TTL 60 秒；`refresh=1` 跳过并回填。
- 查询只走已有索引：`wechat_messages(created_at)`、`wechat_qrcode_events(created_at)`、`wechat_mini_unlocks(created_at)`、`wechat_album_links(binding_id, created_at)`、`notes(created_at)`、`download_jobs(status)`。

## 8. 北京时间（SQ 侧）

- `app/core/time.py` 增加 `shanghai_day_start`、`shanghai_range(days)`、`to_shanghai_iso`；已有 `shanghai_now()` 保持不变。
- SQ 前端新增 `src/lib/datetime.ts`（`Intl.DateTimeFormat` + `timeZone:'Asia/Shanghai'`），替换 33 处展示格式化，日期选择器与提交值不动。
- STB 前端新增 `src/utils/datetime`（dayjs timezone），替换 62 处展示格式化。

## 9. 前端结构

- `/wechat/stats`：`pages/wechat/stats-page.tsx`，AntD 卡片 + recharts 折线；微信/SQ/STB 三个分区，STB 不可用显示 Alert；7/30 天切换与刷新按钮。
- `/wechat/archive/{uid}`：`pages/wechat/archive-page.tsx`，头部身份卡 + Tabs（概览/消息/扫码/订阅/解锁/绑定/相册），表格分页；管理员显示备注、合并、解绑操作。
- 微信首页加入两张入口卡片；用户/消息/扫码/绑定列表增加“档案”操作。
- STB 前端只做时间格式化改造，不改用户列表结构。

## 10. 兼容、降级与回滚

- 仅新增表、新增路由、新增页面；现有接口字段只增不改。
- 微信表结构与 STB 数据模型不变。
- STB 不可达、未配置服务令牌时档案的“相册访问”仍可用（数据在 SQ），统计页 STB 分区降级。
- 回滚：回退代码即可；新表可保留或整表删除，不影响既有功能。

## 11. 验证策略

- pytest：uid 格式与唯一、UnionID 合并、手动合并/解绑、回填幂等、档案分区查询、统计口径与日界线（构造 2026-10-27 00:00 CST 前后数据）、STB 降级、权限。
- STB：`node --test` 覆盖 `shanghaiTime` 边界与统计聚合纯函数。
- 前端：`pnpm run typecheck && pnpm run build`（xhs-frontend、view）。
- 线上冒烟：同步后抽查两条档案，核对消息/扫码/解锁/相册访问数量；服务器时区 UTC 下重跑统计接口确认“今日”不偏移。
