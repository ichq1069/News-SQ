# 链接库导入云端模式 + SMTP 配置分离与邮件模板 实施任务列表

Feature: link-import-cloud-and-smtp-config
日期: 2026-10-12
依据: `.monkeycode/specs/link-import-cloud-and-smtp-config/design.md`

## 任务

### 1. 后端：Config schema 扩展（registration.mode + smtp.templates）

- [x] 1.1 读取 `server/src/models/Config.js`，确认 smtp 与 site 字段结构
- [x] 1.2 增加 `registration` 子文档字段：`enabled`（布尔，原注册开关）、`mode`（枚举 direct|verify_code|invite_code，默认 verify_code）
- [x] 1.3 增加 `smtp.templates` 字段：对象，含 register/reset/changeEmail/albumNotify 四套 { subject, body }
- [x] 1.4 确保新增字段有默认值，不影响现有 Config 读取
- [x] 1.5 验证：mongoose 连接后 `Config.findOne()` 返回新字段且默认值正确

### 2. 后端：mailer.js 邮件模板渲染

- [x] 2.1 读取 `server/src/utils/mailer.js`，理解现有 sendVerificationCode / sendTestMail / 专辑通知的硬编码内容
- [x] 2.2 新增 `renderTemplate(type, vars)`：返回 { subject, html }
  - 模板存在 → 渲染并替换变量（{code} {siteTitle} {link} {date}）
  - 模板缺失 → 使用内置默认模板（即现有硬编码内容）
  - 变量缺失 → 保留占位符字面量
- [x] 2.3 `sendVerificationCode` 改为走 renderTemplate
- [x] 2.4 `sendTestMail` 改为走 renderTemplate（若已配置模板）
- [x] 2.5 专辑通知邮件改为走 renderTemplate（albumNotify 类型）
- [x] 2.6 验证：未配置模板时输出与现有硬编码内容完全一致

### 3. 后端：注册逻辑按 registration.mode 分支

- [x] 3.1 读取 `server/src/routes/auth.js` 现有注册接口（发送验证码 / 校验验证码 / 创建账号）
- [x] 3.2 读取 `server/src/routes/auth.js` 中 `site.inviteCodeRequired` 与 `InviteCode` 模型的现有邀请码逻辑
- [x] 3.3 注册接口按 `registration.mode` 分支：
  - direct → 无需验证码、无需邀请码，直接创建账号
  - verify_code → 发送并校验邮箱验证码（现有行为）
  - invite_code → 要求邀请码，校验后才可注册
- [x] 3.4 保留 `registration.enabled === false` 时拒绝注册的总开关行为
- [x] 3.5 验证：三种 mode 注册流程正确；enabled=false 拒绝注册

### 4. 前端路由：新增 /albums/:id/manage

- [x] 4.1 读取 `view/src/router/elegant/routes.ts` 现有 album-manage 路由定义
- [x] 4.2 新增路由 `album-manage-admin`：path `/albums/:id/manage`，component `layout.base?$view.album-manage`，props true，hideInMenu true
- [x] 4.3 验证：路由表刷新后 `/albums/<id>/manage` 可访问，复用现有 album-manage 视图

### 5. 前端：链接库导入双模式

- [x] 5.1 读取 `view/src/views/admin/links/index.vue` 现有 openImport 逻辑与 AlbumWebImport 组件用法
- [x] 5.2 导入按钮改为模式选择对话框（本地 / 云端单选，默认本地）
  - 说明：AlbumWebImport 组件已内建「本地模式/云端模式」radio（默认 local，cloud 渲染 CloudWebImport），链接库页复用该组件，本任务无需额外改动
- [x] 5.3 本地模式 → 渲染 AlbumWebImport（现有行为不变）
- [x] 5.4 云端模式 → 渲染 CloudWebImport（复用现有组件）
- [x] 5.5 验证：两种模式交互正确；本地模式行为与改造前一致

### 6. 前端：相册列表「管理」入口

- [x] 6.1 读取 `view/src/views/admin/albums/index.vue` 相册列表行结构
- [x] 6.2 每行增加「管理」按钮，点击 `router.push('/albums/' + row._id + '/manage')`
- [x] 6.3 验证：点击跳转路径格式正确

### 7. 前端：admin/config 配置页改造

- [x] 7.1 读取 `view/src/views/admin/config/index.vue` 现有 SMTP 与注册设置区块
- [x] 7.2 SMTP 区块与注册设置区块视觉分离，各自独立保存
- [x] 7.3 注册设置新增「注册方式」选项：直接注册 / 邮箱验证码注册 / 邀请码注册
- [x] 7.4 SMTP 区块新增 4 类邮件模板编辑器（register/reset/changeEmail/albumNotify），每类含主题 + 正文，支持预览
- [x] 7.5 模板保存时校验变量完整性，缺失时给出提示
- [x] 7.6 验证：配置保存后 Config 中 registration.mode 与 smtp.templates 正确落库

### 8. 前端：首页导航栏去滑动 + 三页优化

- [x] 8.1 读取 `view/src/layouts/front-layout/index.vue` 现有 sticky header 样式
- [x] 8.2 `/home` 路由下 `.front-header` 改为 `position: fixed`，内容区加 `padding-top: 56px`
- [x] 8.3 其余路由保持 sticky 不变
- [x] 8.4 读取 `home` / `feed` / `my` 页面，补齐加载态、空态、错误态与响应式
- [x] 8.5 验证：首页滚动时 header 固定；/feed /my 行为不受影响

### 9. 联调与回归测试

- [x] 9.1 后端重启，验证 Config schema 变更无报错
- [x] 9.2 链接库导入双模式端到端验证
- [x] 9.3 注册三种 mode 端到端验证
- [x] 9.4 邮件模板渲染验证（配置模板 + 未配置默认）
- [x] 9.5 相册 manage 入口与路由验证
- [x] 9.6 首页导航栏 fixed 验证
- [x] 9.7 回归：现有导入/注册/相册/邮件功能未被破坏

联调结论（2026-10-12）：
- 类型检查 `npx vue-tsc --noEmit --skipLibCheck` EXIT=0
- API：registration PUT 校验/双向镜像、三模式注册门控（direct 201 / 关闭 403 / invite_code 缺码与错码 400 / verify_code+SMTP关按直接注册）、模板 PUT 往返均通过
- renderTemplate：默认回退、自定义覆盖、缺失变量保留字面量、albumNotify 变量注入通过
- Playwright E2E 15 项全过：首页 header fixed+56px 让出、gallery sticky 保留、375px 无横向溢出、注册页三模式输入显隐、SMTP 分组模板 5 页签、空模板预览=内置默认+样例变量、UI 保存模板落库、注册方式显示、/albums/:id/manage 非 404、/feed 渲染、全程无 JS 错误
- 修复项：Config.initialize 迁移改查原始集合（mongoose hydration 默认值导致 registration 永不落库）；admin config 响应带出 smtpDefaults 供预览回退；预览主题补样例变量替换