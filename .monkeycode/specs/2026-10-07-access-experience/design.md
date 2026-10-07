# 技术设计：账号与相册访问体验优化（access-experience）

> 日期：2026-10-07
> 对应需求：`.monkeycode/specs/2026-10-07-access-experience/requirements.md`

## 1. 总览

| 特性 | 层 | 改动面 |
|------|-----|--------|
| FR-1 登录回跳 | 前端 | router 守卫、Login.vue、stores/axios.js |
| FR-2 登录注册页优化 | 前端 | Login.vue、Register.vue（样式+局部逻辑） |
| FR-3 审批立即显示 | 前端 | AlbumManage.vue |
| FR-4 邮件通知 | 后端 | utils/mailer.js、routes/auth.js |
| FR-5 审批自动计关注 | 后端 | routes/auth.js（审批接口） |

无数据库 schema 变更：`AlbumFollow`、`Album.followerCount`、`User.email`、`Config.smtp` 均已存在。

## 2. 详细设计

### 2.1 FR-1 登录回跳

**携带 redirect（3 个入口）**

1. `view/src/router/index.js` 守卫：
   ```js
   if (to.meta?.auth && !token) {
     return next({ path: '/login', query: { redirect: to.fullPath } })
   }
   ```
   `My` 分支同样处理。
2. `view/src/stores/axios.js` 401 拦截：跳转时拼 `?redirect=${encodeURIComponent(location.pathname + location.search)}`。
3. `Login.vue` OAuth `handleBind` 不改（范围外，落地页保持现状）。

**消费 redirect（Login.vue handleSubmit 成功分支）**

```js
const raw = route.query.redirect
const target = typeof raw === 'string' && raw.startsWith('/') && !raw.startsWith('//')
  ? raw : '/'
router.push(target)
```
同时清除 localStorage 中的 redirect 残留（如有）。

**安全**：`startsWith('/') && !startsWith('//')` 双条件挡 `//evil.com` 与 `https://` 绝对地址；反斜杠变体 `/\evil.com` 一并排除（`raw.includes('\\')` 时回退首页）。

### 2.2 FR-2 登录注册页优化

**结构（Login/Register 共用布局思路，各自内联实现以避免过度抽象）**

```
.auth-page                      深色渐变底（品牌色系 #0f172a→#1e293b + 品牌色光斑）
├── .auth-brand (≥1024px 左栏)  站点标题 / 标语 / 三条特性要点
└── .auth-card                  毛玻璃卡片
    ├── 卡片头（窄屏显示品牌标题）
    └── 表单（现有 a-form 逻辑保留）
```

- 视觉：`background: linear-gradient(...)` + 固定品牌色 `#6366f1` 系；卡片 `backdrop-filter: blur`、圆角 16px、轻阴影。
- 布局：CSS Grid `grid-template-columns: 1.1fr 0.9fr`（≥1024px）；以下单栏，卡片 `width:min(420px, 92vw)` 居中。
- 交互新增：
  - 登录页 `localStorage['stb_last_username']`：登录成功写入；表单初始化读入；用户名输入框 `allow-clear`，清除时移除。
  - Register.vue 密码强度：长度/大小写/数字/符号四因子计分 → 弱(0-1)/中(2-3)/强(4)，进度条+文案。
- 保留不动：`handleSubmit`、滑块 Captcha、OAuth 按钮区、找回密码/注册互链、守卫逻辑。

### 2.3 FR-3 审批立即显示

`AlbumManage.vue decideRequest` 成功分支：

```js
message.success(...)
fetchPendingRequests()
loadAlbum()          // 新增：刷新 whitelist、密码区、基本信息
```

`loadAlbum` 若含图片列表副作用则仅刷新相册元信息（现有函数职责核对：它拉 album 详情，图片由 `fetchImages` 独立拉取，直接复用）。

### 2.4 FR-4 邮件通知

**mailer.js 新增通用函数**（保留 `sendVerificationCode` 不动）：

```js
export const sendAlbumNotify = async ({ to, subject, html }) => {
  if (!to) return false
  try {
    const { smtp, site } = await Config.findOne()
    if (!smtp.enabled) return false
    const transporter = await createTransporter()
    await transporter.sendMail({
      from: `"${smtp.fromName}" <${smtp.from}>`,
      to, subject, html
    })
    return true
  } catch (error) {
    console.error('相册通知邮件发送失败:', error.message)
    return false
  }
}

export const albumRequestMail = ({ kind, albumName, applicant, message, siteUrl }) => // 返回 {subject, html}
```

模板三种 `kind`：`request`（给相册主）、`approved` / `rejected`（给申请人），沿用 `sendVerificationCode` 的页脚风格。

**接线（routes/auth.js）**

1. `POST /access-request`：创建申请成功后
   ```js
   const owner = await User.findById(album.user).select('email')
   sendAlbumNotify({ to: owner?.email, ...albumRequestMail({ kind:'request', ... }) }) // 不 await，.catch 已内含
   ```
2. `PATCH /access-requests/:id`（审批）：
   - 先执行既有白名单+状态变更；
   - `approve` 分支内联 FR-5 关注逻辑（2.5）；
   - 然后查申请人 `email` 发 `approved/rejected` 通知（fire-and-forget）。

**失败语义**：`sendAlbumNotify` 全 catch 返回 false，调用点不检查返回值，主流程响应不受影响（NFR-1）。

### 2.5 FR-5 审批自动计关注

审批 `approve` 分支，白名单 upsert 之后：

```js
if (action === 'approve') {
  request.status = 'approved'
  // ...既有白名单逻辑...
  // 自动关注（幂等）
  const owner = String(album.user)
  if (owner !== String(request.user._id ?? request.user)) {
    const follow = await AlbumFollow.findOneAndUpdate(
      { user: request.user, album: album._id },
      { $setOnInsert: { user: request.user, album: album._id } },
      { upsert: true, new: false, rawResult: true }
    )
    if (!follow.value) { // 本次新建
      await Album.updateOne({ _id: album._id }, $inc followerCount +1)
    }
  }
}
```

- `new:false` + `rawResult`：`value=null` 表示本次插入 → 才 `+1`；已存在则不动（NFR-3）。
- `AlbumFollow` 已有 `{user, album}` 唯一索引（模型核对：`unique`），upsert 并发下依赖该索引兜底；若无唯一索引则在模型补齐。
- import：`AlbumFollow` 从 `../models/AlbumFollow.js`。

**读侧**：`followerCount` 已被分享页 stats、Gallery 卡片、Feed 列表读取，无需改动。

## 3. 时序（审批通过）

```
相册主点击通过
  → PATCH /access-requests/:id
      ├ 校验 pending/归属
      ├ status=approved + 白名单 upsert
      ├ AlbumFollow upsert（新建则 followerCount+1）
      └ fire-and-forget: 申请人邮件（approved）
  → 200 {message, request}
前端 decideRequest 成功
  ├ fetchPendingRequests()   ← 列表移除
  └ loadAlbum()              ← 白名单立即出现、关注数等元信息刷新
```

## 4. 测试计划（环境无浏览器，接口+构建验证）

1. **接口回归** `/tmp/opencode/access_exp_test.js`：
   - 提交申请 → 200；SMTP 本地关闭时不报错；
   - 审批通过 → 白名单含申请人；再次查询 `AlbumFollow` 存在；`followerCount` +1；
   - 重复审批（已非 pending）→ 400 且计数不重复；
   - 审批驳回 → 状态 rejected、无关注记录。
   - （SMTP 真发信依赖线上后台配置，本地用未启用分支验证静默跳过。）
2. **前端构建** `pnpm build` 通过（无类型/语法错误）。
3. **线上验证**：部署后人工三项——回跳、管理页即时刷新、（若 SMTP 已配置）邮件实收。

## 5. 风险与回滚

| 风险 | 缓解 |
|------|------|
| open redirect | 双前缀白名单 + 反斜杠排除 |
| 邮件拖慢审批 | 全程不 await 主链；函数内部 catch |
| 关注重复计数 | upsert `rawResult` 判新 + 唯一索引 |
| UI 改版破坏既有流程 | 仅改模板结构与样式，`handleSubmit`/校验/OAuth 逻辑原样保留 |
| 部署中断（近期 SSH 抖动） | 复用「传包确认 → 循环重试部署」流程 |
