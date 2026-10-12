# 链接库导入云端模式 + SMTP 配置分离与邮件模板 技术设计

Feature Name: link-import-cloud-and-smtp-config
Updated: 2026-10-12
Spec: `.monkeycode/specs/link-import-cloud-and-smtp-config/requirements.md`（6 条需求，已定稿）

## 描述

本设计覆盖 6 项增强：链接库导入复用云端双模式、SMTP 与注册开关分离、SMTP 邮件模板（按类型 + 变量）、相册管理 `/albums/<id>/manage` 跳转入口、`/feed` `/my` `/home` 页面优化、首页顶部导航栏去除滑动。

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│ 前端 view/                                                   │
│  ├─ admin/links/index.vue     需求1：导入按钮 → 双模式对话框  │
│  ├─ admin/albums/index.vue    需求4：每行增加「管理」按钮     │
│  ├─ admin/config/index.vue    需求2/3：SMTP + 注册方式 + 模板 │
│  ├─ layouts/front-layout      需求6：/home 头部改为 fixed     │
│  ├─ home / feed / my          需求5：页面优化                │
│  └─ router/elegant/routes.ts  新增 /albums/:id/manage 路由   │
└──────────────────────┬──────────────────────────────────────┘
                       │ REST
┌──────────────────────▼──────────────────────────────────────┐
│ 后端 server/                                                  │
│  ├─ utils/mailer.js          需求3：模板渲染 + 变量替换       │
│  ├─ routes/auth.js           需求2：注册逻辑按注册方式分支    │
│  ├─ models/Config.js         需求2/3：schema 增加 registration │
│  │                           .mode 与 smtp.templates         │
│  └─ routes/admin.js          相册管理相关（已有）             │
└──────────────────────────────────────────────────────────────┘
```

## 组件与接口

### 需求 1：链接库导入云端双模式

- **入口**：`view/src/views/admin/links/index.vue` 中每行的「导入」按钮（现有 `openImport(row)`）。
- **改造**：将当前直接打开的 `AlbumWebImport` 替换为模式选择对话框，内置「本地 / 云端」单选（默认本地），确认后渲染对应组件：
  - 本地 → `AlbumWebImport`（现有，行为不变）
  - 云端 → `CloudWebImport`（现有组件，与相册网页导入的云端模式完全一致，含密钥本地存储、去重快路径、CORS text/plain 规避）
- **接口**：无需新增后端接口，复用 `POST /api/parse/browser`、`POST /api/parse/web-import`、云端 9 个端点。
- **约束**：云端模式下密钥未配置时，CloudWebImport 自身会阻断导入并提示，无需额外处理。

### 需求 2：SMTP 与注册开关分离

- **数据模型**：`Config` schema 增加 `registration.mode`，取值 `direct | verify_code | invite_code`，默认 `verify_code`。原「是否开启注册」布尔开关保留为 `registration.enabled`。
- **后端**：`routes/auth.js` 注册相关接口按 `registration.mode` 分支：
  - `direct`：无需验证码，直接创建账号
  - `verify_code`：发送并校验邮箱验证码（现有行为）
  - `invite_code`：要求邀请码，校验后才可注册
- **前端**：`admin/config/index.vue` 中 SMTP 区块与注册设置区块视觉分离，各自独立保存；任一区块缺失不阻断另一方。
- **校验**：`registration.enabled === false` 时，无论 SMTP 与 mode 如何，注册请求一律拒绝（现有逻辑保持）。

### 需求 3：SMTP 邮件模板与变量

- **数据模型**：`Config.smtp.templates` 为对象，按类型各存一套模板，结构：
  ```js
  templates: {
    register:     { subject: '注册验证码 - {siteTitle}', body: '<...>{code}...' },
    reset:        { subject: '找回密码 - {siteTitle}', body: '<...>{code}...' },
    changeEmail:  { subject: '修改邮箱 - {siteTitle}', body: '<...>{code}...' },
    albumNotify:  { subject: '{siteTitle} 相册通知', body: '<...>{link}...' }
  }
  ```
- **变量**：系统预定义 `{code}`、`{siteTitle}`、`{link}`、`{date}`。发送时统一替换为实际值。
- **渲染器**：`mailer.js` 新增 `renderTemplate(type, vars)`，返回 `{ subject, html }`：
  - 模板存在 → 渲染并替换变量
  - 模板缺失 → 使用内置默认模板（即现有硬编码内容）
  - 变量缺失/语法异常 → 保留占位符字面量，保存时由配置页给出提示，不静默发送空内容
- **调用方**：`sendVerificationCode(email, code, type)`、专辑通知、`sendTestMail` 全部走 `renderTemplate`。
- **前端**：`admin/config/index.vue` 中 SMTP 区块内为 4 类邮件各提供一个模板编辑器（主题 + 正文，支持预览），保存时校验变量完整性。

### 需求 4：相册管理 `/albums/<id>/manage` 跳转入口

- **路由**：`view/src/router/elegant/routes.ts` 新增（复用现有 `album-manage` 视图与 `layout.base`）：
  ```js
  {
    name: 'album-manage-admin',
    path: '/albums/:id/manage',
    component: 'layout.base?$view.album-manage',
    props: true,
    meta: { title: '相册管理', hideInMenu: true, i18nKey: null }
  }
  ```
- **入口**：`admin/albums/index.vue` 相册列表每行增加「管理」按钮，`@click="router.push('/albums/' + row._id + '/manage')"`。
- **视图**：`album-manage/index.vue` 已有完整管理能力（名称/权限/密码/游客上传/白名单/批量移动/封面），本次不改动；其「返回」按钮保持 `/my`。
- **权限**：路由不额外加 admin 角色校验，沿用 base layout 现有鉴权；无权限/不存在时由 album-manage 内现有 404 逻辑处理。

### 需求 5：优化 `/feed`、`/my`、`/home`

- **`/home`**：与顶部导航栏解耦，仅保留内容区；上传区、文件列表、相册选择等主体功能保持；加载态、空态、错误态齐全。
- **`/my`**：我的相册 / 收藏 / 设置等入口清晰，去除冗余与空白区块；响应式适配。
- **`/feed`**：动态流布局优化，加载性能提升（分页/虚拟滚动按需引入），空态与错误态齐全；响应式适配。
- **通用**：三页统一在 `FrontLayout` 下渲染，移动端与桌面端无内容溢出或遮挡。

### 需求 6：首页顶部导航栏去除滑动

- **当前**：`front-layout/index.vue` 中 `.front-header` 为 `position: sticky; top: 0`，滚动时产生「跟随/滑动」视觉。
- **改造**：仅首页（`route.path === '/home'`）将 `.front-header` 改为 `position: fixed; top: 0; z-index: 100`，内容区 `.front-content` 增加 `padding-top: 56px`（头部高度）以避免内容被遮挡。
- **实现**：在 `FrontLayout` 用 `computed` 判断当前路由，动态绑定类名 `front-header--fixed`；其余页面保持 sticky 不变。
- **验收**：首页滚动时头部固定不滑出、始终覆盖内容上方；`/feed`、`/my`、相册详情等页面行为不受影响。

## 数据模型

```ts
// Config schema 增量
registration: {
  enabled: Boolean,        // 是否开启注册（原开关，保留）
  mode: String             // direct | verify_code | invite_code
}
smtp: {
  host, port, secure, username, password, from, fromName,
  templates: {             // 新增
    register:    { subject: String, body: String },
    reset:       { subject: String, body: String },
    changeEmail: { subject: String, body: String },
    albumNotify: { subject: String, body: String }
  }
}
```

## 正确性属性

- 链接库导入：本地模式行为与改造前逐字一致（仅包裹一层模式选择）；云端模式与相册网页导入云端模式行为一致。
- 注册：`registration.enabled === false` 时拒绝注册，与 mode、SMTP 无关。
- 模板：未配置模板时输出与当前硬编码内容完全一致；变量替换为幂等操作，缺失变量保留字面量。
- 导航栏：仅 `/home` 路由下 header 为 fixed，其余路由 sticky 行为不变。

## 错误处理

- SMTP 发送失败：沿用现有 `try/catch` + `console.error`，不因模板渲染异常中断主流程。
- 模板变量缺失：`renderTemplate` 保留占位符并在配置保存时提示管理员，不静默发送空内容。
- 相册 manage 路由：目标相册不存在/无权限时由 `album-manage` 现有逻辑返回 404 或提示。
- 链接库云端导入：密钥未配置时由 `CloudWebImport` 阻断并提示。

## 测试策略

- 链接库导入：本地模式导入流程回归测试；云端模式密钥未配置时阻断提示。
- 注册分离：`enabled=false` 拒绝注册（三种 mode 均是）；`enabled=true` + `direct` 直接注册；`verify_code` 需验证码；`invite_code` 需邀请码。
- 模板：4 类邮件各测一次渲染与变量替换；未配置模板时输出与默认一致；变量缺失时保留字面量。
- 相册 manage：`/albums/<id>/manage` 可访问，404 相册提示正确。
- 导航栏：`/home` 滚动时 header 固定；`/feed`、`/my` 滚动时 header 保持 sticky。

## 实施计划

1. 后端：`models/Config.js` schema 增加 `registration.mode` 与 `smtp.templates`；`mailer.js` 新增 `renderTemplate` 并接入各发送函数；`routes/auth.js` 按 mode 分支注册逻辑。
2. 前端路由：`elegant/routes.ts` 新增 `/albums/:id/manage`。
3. 前端页面：
   - `admin/links/index.vue` 导入改为双模式对话框
   - `admin/albums/index.vue` 每行增加「管理」按钮
   - `admin/config/index.vue` SMTP/注册分离 + 注册方式选项 + 4 类模板编辑器
   - `layouts/front-layout/index.vue` `/home` header 改 fixed
   - `home` / `feed` / `my` 页面优化
4. 联调与回归测试。

## 参考

[^1]: (File#L194) `view/src/layouts/front-layout/index.vue` — 现有 sticky header 样式
[^2]: (File#L188) `view/src/router/elegant/routes.ts` — 现有 `/my/albums/:id/manage` 路由
[^3]: (Spec) `.monkeycode/specs/cloud-web-import/requirements.md` — 云端导入能力，本设计复用其组件与密钥机制