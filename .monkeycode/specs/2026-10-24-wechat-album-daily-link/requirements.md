# 微信公众号相册专属链接需求文档

## Introduction

为已接入的微信公众号增加「相册专属链接」能力：管理员把一个或多个 STB 相册绑定到公众号，用户通过关键词或菜单点击获取专属访问地址。后台可切换每人每天唯一、每天公共唯一、每人永久唯一三种地址模式，以及四种日期截止规则。认证服务号通过网页授权绑定 openid，订阅号通过一次性验证码完成持有校验。每个绑定可配置是否允许微信内直接打开：关闭时微信内展示右上角浏览器打开引导。系统提供短链跳转、访问统计与明细，用于日常运营和用户增长分析。

## Glossary

- **公众号账号（Account）**：`wechat_accounts` 中的一条记录，包含 AppID、AppSecret、账号类型（服务号/订阅号）与启用状态。
- **相册绑定（Binding）**：公众号账号与一个 STB 相册之间的配置关系，包含关键词、菜单事件 key、地址模式、日期模式与有效期。
- **专属链接（Daily Link）**：由系统签发、指向某个相册的短链，包含相册、发行日期、用户身份或公共标识。
- **日期截止点（Cutoff）**：一次访问允许看到的图片时间上限，按 `Asia/Shanghai` 时区计算。
- **地址模式（Link Mode）**：`per_user_daily`（每人每天唯一）、`daily_public`（每天公共唯一）、`per_user_permanent`（每人永久唯一）。
- **日期模式（Date Mode）**：
  - `before_today_keep`：截止今天 00:00，旧链接在有效期内继续可用。
  - `before_today_expire`：截止今天 00:00，链接在次日 00:00 过期。
  - `before_issue_keep`：截止链接发行时刻，旧链接在有效期内继续可用。
  - `same_day_only`：仅显示发行当天 00:00 至次日 00:00 的内容，链接在次日 00:00 过期。
- **短链（Short Link）**：部署在 SQ 域名下的公开入口，负责校验、授权、统计与跳转。
- **入口令牌（Entry Token）**：SQ 跳转到 STB 时携带的短时签名令牌，STB 用其换取访问会话。
- **访问会话（Album Session）**：STB 签发的短期访问凭证，默认 2 小时，保存在 Mongo 并绑定相册与日期截止点。
- **验证码（Access Code）**：按用户模式随链接发放的一次性数字码，默认 6 位、10 分钟有效、最多尝试 5 次。
- **微信内打开（In-WeChat Browsing）**：绑定级开关；开启时微信内置浏览器直接进入相册，关闭时先展示右上角浏览器打开引导。
- **浏览器凭证（Browser Ticket）**：关闭微信内打开时，由微信内授权步骤签发的一次性凭证，供外部浏览器兑换入口令牌，默认 10 分钟有效。
- **微信 UA**：请求 `User-Agent` 包含 `MicroMessenger` 或 `wxwork` 的浏览器标识。
- **发行记录（Link Record）**：一次专属链接发放的持久化记录，包含用户、日期、截止点、状态与统计字段。
- **访客标识（Viewer Key）**：用于统计独立访客的匿名标识；服务号取 openid 的 HMAC，订阅号取 openid HMAC 或浏览器访客 Cookie 的 HMAC。

## Requirements

### Requirement 1

**User Story:** AS 公众号运营者, I want 在后台把多个 STB 相册绑定到同一个公众号, so that 不同内容可以分别通过不同关键词或菜单入口访问。

#### Acceptance Criteria

1. WHEN 管理员提交包含公众号账号、相册 ID、关键词与地址模式的绑定配置, 系统 SHALL 创建一条启用状态的相册绑定，并在同一公众号内保持相册 ID 唯一。
2. WHEN 管理员打开绑定列表, 系统 SHALL 返回当前用户可见的绑定，包含公众号名称、相册名称、关键词、菜单事件 key、地址模式、日期模式、微信内打开开关、启用状态与最近发行时间。
3. WHEN 管理员修改绑定的关键词、菜单事件 key、地址模式、日期模式、有效期或微信内打开开关, 系统 SHALL 保存新配置，并从下一条新发行记录开始生效。
4. WHEN 管理员停用绑定, 系统 SHALL 拒绝该绑定后续的链接发行与短链访问，并在管理端保留历史发行与统计记录。
5. WHEN 非管理员访问绑定接口, 系统 SHALL 仅返回其本人公众号账号下的绑定。

### Requirement 2

**User Story:** AS 公众号运营者, I want 后台切换三种地址模式, so that 可以根据运营阶段选择个性化或统一分发。

#### Acceptance Criteria

1. WHILE 绑定使用 `per_user_daily` 模式, 系统 SHALL 按公众号、相册、openid HMAC 与 `Asia/Shanghai` 日期生成唯一主题，同一用户同一天重复请求返回同一短链并重新签发验证码。
2. WHILE 绑定使用 `daily_public` 模式, 系统 SHALL 按公众号、相册与 `Asia/Shanghai` 日期生成唯一主题，同一天所有用户获得同一短链。
3. WHILE 绑定使用 `per_user_permanent` 模式, 系统 SHALL 按公众号、相册与 openid HMAC 生成唯一主题，同一用户在不同日期获得同一短链。
4. WHEN 日期进入下一个 `Asia/Shanghai` 自然日, 系统 SHALL 为两种按天模式创建新的主题与短链，并保留前一日发行记录。
5. WHEN 同一主题在有效期内被重复请求, 系统 SHALL 复用原短链；按用户模式 SHALL 失效旧验证码并签发新验证码。
6. WHEN 管理员保存 `per_user_permanent` 与 `before_today_expire` 或 `same_day_only` 的组合, 系统 SHALL 拒绝保存并提示该组合会与永久链接语义冲突。

### Requirement 3

**User Story:** AS 公众号运营者, I want 后台切换四种日期规则, so that 可以控制用户每天能看到的内容范围。

#### Acceptance Criteria

1. WHILE 绑定使用 `before_today_keep`, 系统 SHALL 将日期截止点设为发行日 `Asia/Shanghai` 00:00，并允许短链在配置的有效期内重复打开。
2. WHILE 绑定使用 `before_today_expire`, 系统 SHALL 将日期截止点设为发行日 `Asia/Shanghai` 00:00，并将短链过期时间设为次日 `Asia/Shanghai` 00:00。
3. WHILE 绑定使用 `before_issue_keep`, 系统 SHALL 将日期截止点设为发行时刻，并允许短链在配置的有效期内重复打开。
4. WHILE 绑定使用 `same_day_only`, 系统 SHALL 仅返回 `createdAt` 位于发行日 00:00（含）至次日 00:00（不含）的图片，并将短链过期时间设为次日 00:00。
5. WHEN 系统计算日期与截止点, 系统 SHALL 固定使用 `Asia/Shanghai` 时区，并以图片上传到相册的 `createdAt` 作为判断字段。
6. WHILE 绑定使用 `per_user_permanent` 模式, 系统 SHALL 在每次打开短链时按当前上海日期或时刻重新计算截止点，`before_today_keep` 取当日 00:00，`before_issue_keep` 取打开时刻。

### Requirement 4

**User Story:** AS 公众号关注者, I want 发送关键词获取相册链接, so that 不需要寻找历史消息即可每天拿到新地址。

#### Acceptance Criteria

1. WHEN 用户向公众号发送与某个已启用绑定关键词完全匹配或包含匹配的文本, 系统 SHALL 在 5 秒内回复该相册的专属短链；按用户模式 SHALL 同时回复一次性验证码。
2. WHEN 同一公众号存在多个绑定且用户发送默认入口词「相册」, 系统 SHALL 回复按优先级排序的相册编号列表，并记录该 openid 的待选择状态 5 分钟。
3. WHEN 用户在待选择状态内回复有效编号, 系统 SHALL 发行对应相册的专属链接并清除待选择状态。
4. WHEN 用户回复的编号超出范围或待选择状态已过期, 系统 SHALL 回复当前可用的相册列表或重新引导用户发送入口词。
5. WHEN 绑定关键词与普通关键词规则同时匹配, 系统 SHALL 优先处理相册绑定，并记录命中的绑定 ID。

### Requirement 5

**User Story:** AS 公众号运营者, I want 通过菜单点击发放链接, so that 用户可以从固定菜单直接进入当天相册。

#### Acceptance Criteria

1. WHEN 公众号回调收到 `Event=CLICK` 且 `EventKey` 匹配某个已启用绑定的菜单事件 key, 系统 SHALL 按该绑定发行专属链接并回复短链；按用户模式 SHALL 同时回复验证码。
2. WHEN 管理员创建绑定, 系统 SHALL 生成稳定的默认菜单事件 key，并允许管理员修改为公众号后台已配置的 key。
3. WHEN 管理端展示绑定详情, 系统 SHALL 展示菜单事件 key、关键词与公众号后台配置说明。
4. WHEN 同一 `MsgId` 的回调重复到达, 系统 SHALL 复用已记录的入站消息并避免重复发行链接。

### Requirement 6

**User Story:** AS 认证服务号运营者, I want 打开链接时校验 openid, so that 专属链接被转发后其他人无法直接使用。

#### Acceptance Criteria

1. WHEN 认证服务号用户打开短链且当前请求缺少有效访客会话, 系统 SHALL 跳转微信网页授权，并使用 `snsapi_base` 获取 openid。
2. WHEN 微信授权回调返回 openid, 系统 SHALL 比较 openid HMAC 与发行记录中的主题身份；匹配时签发入口令牌并跳转相册，不匹配时展示无权访问页面。
3. WHILE 绑定使用 `daily_public` 模式, 系统 SHALL 允许任一 openid 通过授权，并将 openid HMAC 记录为访客标识。
4. WHEN 用户在授权后 2 小时内再次打开同一相册, 系统 SHALL 复用访客会话并跳过重复授权。
5. WHEN 公众号账号类型为订阅号, 系统 SHALL 跳过网页授权并进入验证码校验流程。

### Requirement 7

**User Story:** AS 订阅号关注者或外部浏览器访客, I want 输入消息里的验证码进入相册, so that 链接转发后仍有一次性的持有校验。

#### Acceptance Criteria

1. WHEN 系统为按用户模式发行链接, 系统 SHALL 生成 6 位数字验证码，保存验证码的 HMAC 与过期时间，并将验证码与短链一起回复给用户。
2. WHILE 绑定使用 `daily_public` 模式, 系统 SHALL 允许用户直接通过公共短链完成访问。
3. WHEN 用户在短链页面提交验证码, 系统 SHALL 在验证码未过期、未使用且尝试次数小于 5 时完成校验并跳转入口令牌。
4. WHEN 用户提交错误验证码, 系统 SHALL 增加尝试次数并提示剩余次数；达到 5 次后系统 SHALL 将验证码置为锁定状态。
5. WHEN 验证码校验成功, 系统 SHALL 以原子操作将验证码标记为已使用，并拒绝同一验证码的后续提交。
6. WHEN 验证码过期或已使用, 系统 SHALL 提示用户返回公众号重新发送关键词或点击菜单。

### Requirement 8

**User Story:** AS 相册访客, I want 点开短链后正常进入相册, so that 不需要理解令牌和跳转细节。

#### Acceptance Criteria

1. WHILE 绑定开启「微信内打开」或请求来自非微信 UA, 系统 SHALL 在完成授权后 302 跳转到对应 STB 相册短链，并携带 5 分钟有效的入口令牌。
2. WHEN STB 前端检测到入口令牌, STB SHALL 调用会话交换接口，将令牌换取 2 小时访问会话，并立即从地址栏移除令牌参数。
3. WHEN STB 会话交换成功, 系统 SHALL 返回访问会话、日期截止点、日期模式与会话过期时间。
4. WHEN 用户刷新相册页面, STB SHALL 使用 `sessionStorage` 中的访问会话继续加载，不重复消耗入口令牌。
5. WHEN 入口令牌已使用、过期、相册不匹配或绑定已停用, STB SHALL 拒绝交换并展示对应的过期页面。

### Requirement 9

**User Story:** AS 相册访客, I want 只看到截止日期之前的内容, so that 每日链接的内容范围符合运营规则。

#### Acceptance Criteria

1. WHEN STB 使用访问会话读取图片列表, STB SHALL 在查询条件中加入 `createdAt` 的截止点或当天区间，并对 `total`、照片数、视频数应用同一条件。
2. WHEN STB 使用访问会话读取手记数据, STB SHALL 对 `createdAt` 应用与图片列表相同的截止点或当天区间。
3. WHEN STB 为访问会话生成相册封面回退, STB SHALL 仅选择满足截止条件的最新图片。
4. WHEN 可见范围内没有图片, STB SHALL 返回空列表与可见范围内的统计值，并展示空状态。
5. WHEN 访问会话携带截止点, STB SHALL 在相册页面展示当前可见内容的时间范围提示。

### Requirement 10

**User Story:** AS 相册访客, I want 通过专属链接直接查看私域相册, so that 不需要再次输入相册密码或申请白名单。

#### Acceptance Criteria

1. WHEN 请求携带有效访问会话, STB SHALL 授予对应相册的只读访问权限，无论相册权限为 `public`、`restricted` 或 `private`。
2. WHILE 请求使用访问会话, STB SHALL 仅开放图片列表、手记与统计读取接口，并保持上传、编辑、删除、审批接口原有的权限校验。
3. WHEN 相册主或管理员通过原有登录态访问, STB SHALL 保留其完整管理权限，并忽略访问会话的日期截止限制。
4. WHEN 访问会话的相册 ID 与请求路径中的相册 ID 不一致, STB SHALL 返回 403 并记录拒绝事件。

### Requirement 11

**User Story:** AS 公众号运营者, I want 查看链接发行与访问统计, so that 可以判断每天带来的用户和内容消费情况。

#### Acceptance Criteria

1. WHEN 管理员打开相册链接统计页, 系统 SHALL 展示所选日期范围内的发行数、短链打开数、授权成功数、独立访客数与访问失败数。
2. WHEN 管理员选择按日查看, 系统 SHALL 展示按 `Asia/Shanghai` 自然日聚合的发行、打开、独立访客趋势。
3. WHEN 管理员打开发行明细, 系统 SHALL 展示发行时间、相册、地址模式、日期截止点、状态、打开次数、首次打开时间、最近打开时间、掩码 openid、IP 与 User-Agent。
4. WHEN 同一访客在同一天多次打开, 系统 SHALL 在独立访客统计中计为 1，并在打开次数中累计每次有效打开。
5. WHEN 统计记录超过 180 天, 系统 SHALL 按保留策略清理明细事件，并保留按日聚合计数。

### Requirement 12

**User Story:** AS 公众号运营者, I want 链接和用户数据受到保护, so that 专属链接不会被猜测、滥用或泄露。

#### Acceptance Criteria

1. WHEN 系统生成短链、入口令牌或访问会话, 系统 SHALL 使用至少 128 位随机量或 HMAC 签名，并将密钥保存在服务端环境变量。
2. WHEN 系统保存验证码、openid 与访客标识, 系统 SHALL 保存 HMAC 或加密后的值，并在管理端仅展示掩码值。
3. WHEN 系统返回短链页面, 系统 SHALL 设置 `Referrer-Policy: no-referrer`，并在跳转后从地址栏移除入口令牌。
4. WHEN 同一 IP 在 10 分钟内提交超过 20 次无效短链或验证码请求, 系统 SHALL 返回 429 并暂停该 IP 的校验请求 10 分钟。
5. WHEN 管理员撤销绑定或单条发行记录, 系统 SHALL 将状态置为 `revoked`，并拒绝后续短链与会话交换。

### Requirement 13

**User Story:** AS 公众号运营者, I want 同时支持订阅号与认证服务号, so that 更换账号类型时不需要重做相册绑定。

#### Acceptance Criteria

1. WHEN 管理员创建或修改公众号账号类型, 系统 SHALL 在绑定详情中展示对应的授权能力：认证服务号使用网页授权，订阅号使用验证码或公共短链。
2. WHEN 同一用户拥有多个公众号账号, 系统 SHALL 按账号隔离绑定、关键词、菜单事件 key 与发行记录。
3. WHEN 账号类型从订阅号改为认证服务号, 系统 SHALL 从下一条新发行记录开始启用网页授权流程。
4. WHEN 公众号账号停用, 系统 SHALL 拒绝该账号下所有绑定的新发行与短链访问。
5. WHEN 管理员在三种地址模式间切换, 系统 SHALL 保留已有发行记录，并从下一条新发行记录开始使用新模式。

### Requirement 14

**User Story:** AS 公众号运营者, I want 控制链接在微信内直接打开还是引导到系统浏览器, so that 可以避开微信内置浏览器的限制并统一访问体验。

#### Acceptance Criteria

1. WHEN 管理员创建或修改绑定, 系统 SHALL 提供「微信内打开」开关，默认开启，并保存为绑定级配置。
2. WHILE 绑定开启「微信内打开」且请求来自微信 UA, 系统 SHALL 直接进入相册访问流程。
3. WHILE 绑定关闭「微信内打开」且请求来自微信 UA, 系统 SHALL 展示浏览器打开引导页，页面包含右上角菜单操作说明、复制链接按钮与当前短链，并省略相册内容。
4. WHILE 绑定关闭「微信内打开」且公众号为认证服务号, 系统 SHALL 在展示引导页前完成网页授权，并签发 10 分钟有效、绑定 openid 与发行记录的一次性浏览器凭证。
5. WHEN 用户在微信内点击右上角「在浏览器打开」或复制引导页链接到外部浏览器, 系统 SHALL 校验浏览器凭证并兑换入口令牌，凭证在首次兑换后失效。
6. WHILE 绑定关闭「微信内打开」且公众号为订阅号, 系统 SHALL 在外部浏览器展示验证码页面，并按用户模式校验验证码。
7. WHEN 请求来自非微信 UA, 系统 SHALL 跳过浏览器打开引导并进入正常访问流程；请求携带有效浏览器凭证时系统 SHALL 优先兑换凭证，没有凭证时系统 SHALL 按用户模式进入验证码页面。
8. WHEN 浏览器凭证过期、已使用、发行记录不匹配或绑定已停用, 系统 SHALL 展示重新从公众号获取链接的提示，并省略相册内容。
9. WHEN 管理员修改「微信内打开」开关, 系统 SHALL 从下一条新打开请求开始应用新配置，已建立的访问会话在过期前继续有效。

## Out of Scope

- 自动创建或覆盖公众号自定义菜单；v1 由运营者在公众号后台手动配置 `click` 事件。
- 控制已经获取到的图片直链；日期截止作用于相册列表、手记、统计与封面回退。
- 订阅号的 openid 强校验；订阅号验证码证明访问者持有消息，不证明打开网页的微信身份。
- 付费、抽奖、强制关注解锁等增长玩法。
