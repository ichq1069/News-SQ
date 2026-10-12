# Design Document — album-import-ux

## 总览

四组改动分层清晰：D1/D4/D5-前端/D6/D7 为前端修复与交互；D2/D3-D服务端 为 zip 导入链路（`zipImportQueue` + `images.js` + `ZipImportJob`）；D5-服务端 为请求体上限；D6-服务端 为 SMTP 测试端点。全部改动位于既有模块内，无新服务。

| 需求 | 方案 | 涉及层 |
|------|------|--------|
| R1 用户选择 | 字段契约对齐 | view |
| R2 分类反馈 | md5 去向结构化 + 计数拆分 + 显著提示 | view + server |
| R3 条目日志+历史 | `ZipImportJob.logs` + 两个只读端点 + 日志页新 Tab | server + view |
| R4/R5 默认相册/重名 | 提交前前端解析（复用 `/albums/new`），zip 端点不变 | view |
| R6 请求体容量 | `express.json({limit:'4mb'})` + URL 条数上限 | server (+view 错误提示) |
| R7 SMTP 表单+测试 | 解除注册门控 + `POST /api/admin/smtp/test` | view + server |
| R8 导航分组 | 菜单树后处理为可折叠分组，路由不动 | view |

## D1: 新建相册用户选择字段对齐（R1）

**根因**：`admin.js:1256 /users/search` 返回 `{value,label}`（admin.js:1267-1270），前端 `searchUser` 按 `u.username/u._id` 映射（albums/index.vue:1476），选项恒为 `{label:undefined,value:undefined}` → NSelect 渲染「无数据」。全仓该接口仅此一个消费点（grep 实证）。

**改动**（仅 view）：
- `searchUser` 映射改为 `({ label: u.label, value: u.value })`，本地 `AlbumUser` 类型改为 `{ value: string; label: string }`。
- 其余（接口、querystring、NSelect `filterable + @search`）不动。

**验证**：复用 `debug_create_album.mjs`，菜单 `.n-base-select-option` ≥ 1；随后走真实建相册提交。

## D2: 导入分类反馈与秒传去向（R2）

**语义决策**（用户澄清）：秒传图片**保持原归属**：
- 图片归属 ≠ 提交者 → 不关联目标相册，日志与提示注明原因「归属其他用户」；
- 图片归属 = 提交者 → 维持现有关联行为（albumId 覆盖写入，即归入目标相册），日志注明「已关联」；
- phash 命中 → 不入库（现状保留），注明「感知去重」。

**服务端**：
- `images.js` md5 命中分支（498-529）：返回值附加 `dedupInfo: { inTarget: boolean, ownerIsSubmitter: boolean, currentAlbumName: string | null }`（仅 md5 命中时查询一次 Album 名称）；phash 分支附 `dedupReason`。
- `zipImportQueue.js` 处理循环（112-115）：据 `dedupInfo` 拆分计数 `counts.md5Linked / counts.md5Unlinked`（`md5Hits` 保持总量语义）。
- `ZipImportJob` schema counts 增加 `md5Linked/md5Unlinked`（default 0）。

**前端**（albums/index.vue）：
- zip-counts（416-424）：秒传后拆「已关联 X / 未关联 Y」。
- `showZipSummary`（1715-1733）：
  - `done && imported===0 && (md5Hits+phashHits)>0` → `message.warning('目标相册无新增：全部命中查重（秒传 N、去重 M）')`（显著区分）；
  - 正常完成 → 汇总文案带关联/未关联拆分；`failed>0` → `warning` 而非 `success`（部分失败）。

## D3: 条目级日志与持久导入历史（R3）

**服务端**：
- `ZipImportJob` 新增字段 `logs: [{ name, action, reason }]`，`action ∈ imported | md5 | phash | skip | fail`；新增 `pushZipLog(job, ...)` 与 `pushError` 同处，**上限 2000 条**（超限记一条 `skip/截断` 占位）；随既有 BATCH_SIZE 落盘（`markModified('logs')`）。
- 记录点覆盖：入库、md5（含去向 reason）、phash、非图片/超限/不安全跳过、条目失败。
- 新端点（admin.js，auth+checkRole('admin')）：
  - `GET /api/admin/zip-imports?page&limit&status` → 分页列表（不含 logs：`token status total processed counts createdAt user`）；
  - `GET /api/admin/zip-imports/:token` → 详情含 `logs/errors/failureReason`（管理员全权；游客任务不进历史——`user` 为空的 job 过滤掉）。
- 续期：任务到终态时 `expiresAt = now + 30 天`（schema 默认 24h 不变，仅 done/failed 续期），TTL 索引自动清理。
- 进行中任务的日志：`GET /api/upload/zip/:token`（images.js:1102）轮询响应保持轻量，新增可选 `?withLogs=1` 返回 logs（仅导入弹窗终态后按需拉取一次 + 重开弹窗时拉取）。

**前端**：
- 导入弹窗进度卡（albums/index.vue:413-431）终态后新增「处理日志」折叠区：每行 `[tag] 文件名 — reason`（tag 用 NTag 色区分：入库/秒传/去重/跳过/失败），日志来源 `?withLogs=1`。
- `views/admin/logs/index.vue` 新增「压缩包导入」列表（复用该页 import-batch 表格与详情抽屉的交互模式，数据源换成 zip-imports 两端点）。

## D4: 默认相册与重名交互（R4/R5）

**前端流程**（zip 上传端点与参数不变，`albumId` 照旧可选）：

1. zip 弹窗（387-438）在相册选择器下新增 `NCheckbox`「作为独立图片导入（不关联相册）」→ `zipAsIndependent`；勾选时禁用相册选择器。placeholder 改为「留空将按压缩包名自动创建相册」。
2. `onZipChange`（1776）拆分：校验通过后暂存 `pendingZipFile` → `resolveZipTarget(file)` 决议 albumId → `submitZipFile(file, albumId)`（现 1785-1810 的 formData 逻辑原样迁移）。
3. 决议规则：
   - 勾选独立图片 → `albumId = null`，直接提交；
   - 显式选了目标相册 → 直接提交（不做重名检查，R5 仅针对默认名）；
   - 目标相册为空 → 生成默认名：`file.name` 去 `.zip`，清洗非法字符 `/\:*?"<>|` 与控制符、折叠空白、截 64 字、空值回退 `压缩包导入-YYYYMMDD-HHmm`；
   - 重名检查：`POST /api/admin/albums {page:1,limit:50,name}` 过滤 `name===默认名 && user._id===当前管理员 id`（复用 handleModalOk:1616 的既有模式；DB 无同名唯一索引，仅 trim）；
   - 重名 → `dialog` 三选项（radio，默认「导入到已有同名相册」）：
     - 导入到已有 → `albumId = dup._id`；
     - 以新名称创建 → 后缀 `name (2)`…`(20)` 客户端循环避让（无唯一索引，无需 409 处理）；
     - 导入为独立图片 → `albumId = null`。
4. 需新建时：`POST /api/admin/albums/new { name, permission: <与手动新建默认一致>, userId: 当前管理员 id }` → 取 `_id` → 提交 zip。
5. 失败与并发：提交失败（含 409 `duplicateActive` 恢复分支）保持既有行为；**已创建的空相册保留**并提示（避免破坏性回滚）。游客/首页 zip 流程不动。

## D5: 网页导入请求体容量（R6）

**服务端**：
- `app.js:36` → `express.json({ limit: '4mb' })`；`app.js:39` `bodyParser.json({ limit: '4mb' })`（双解析器对齐；`urlencoded` 保持默认，现有表单字段很小）。
- `parse.js /web-import`（836+）增加条数守卫：`imageUrls.length > 1000 → 400 '单次最多导入 1000 张图片'`。
- 容量测算：lh3 URL 单条约 2.5KB，500 条 ≈ 1.3MB、1000 条 ≈ 2.5MB 均 < 4mb ✓；条数守卫提供明确中文上限错误，4mb 兜底。
- **前端**：AlbumWebImport 提交失败时若 `status===413` 或 error 文本含 `entity too large` → `message.error('图片列表过大，请减少单次导入数量')`（替换英文裸错误）。

## D6: SMTP 表单解除门控与测试发送（R7）

**前端**（views/admin/config/index.vue）：
- 删除 SMTP 分组（46-79）外层 `<template v-if="formState.site.register">`，整组（含「是否开启邮箱验证」开关、审核提醒收件人）无条件渲染；「开启邀请码注册」等站点项的既有门控不动。
- 「发送测试邮件」按钮：点击先跑 `formRef.validate()`（SMTP 字段 required 校验），弹小型对话框填写**收件邮箱**（默认空），确认后 `POST /api/admin/smtp/test`，携带**当前表单值**（`formState.smtp` 子集：enabled 不参与，from/fromName/host/port/secure/username/password + email），不落库。按钮置于 SMTP 分组底部，禁用态跟随表单未通过校验。

**服务端**：
- `admin.js` 新增 `POST /smtp/test`（auth + checkRole('admin')）：校验 host/port/from/username/email 必填、port 数字、secure 枚举、email 格式；调用 mailer 新导出 `sendTestMail(smtpConfig, toEmail)`。
- `utils/mailer.js` 重构：`createTransporter(smtpConfig?)` 支持显式传入配置（缺省仍读 `Config`，既有验证码发送零改动）；新增 `sendTestMail` 发送模板化测试信（主题「SMTP 测试邮件 - {site.title}」，正文含时间与站点名），失败时原样返回 nodemailer error.message。
- 密码只经请求体传输，不写日志、不落库。

## D7: 后台左侧导航可折叠二级分组（R8）

**机制**：路由树完全不动（`router/elegant/routes.ts` 的 path/permission/meta.order 原样保留），改**菜单生成的展平分支**——naive-ui NMenu 原生支持带 children 的 submenu（可折叠），且 soybean 的 `updateLocaleOfGlobalMenus`/`getSelectedMenuKeyPath`/面包屑工具均按菜单树递归，天然适配二级结构。

- 现状：`store/modules/route/shared.ts:117` `FLATTEN_MENU_PARENTS = new Set(['admin'])`，`getGlobalMenusByAuthRoutes`（121-141）将 admin 子级全部摊到顶层（丢弃 admin 父节点）。
- 改动：展平分支改为**分组分支**——仍不渲染 `admin` 本身，但把其子菜单经 `groupAdminMenus(childMenus)` 包装为 4 个分组父节点后再 push：
  - `store/modules/route/shared.ts` 新增纯函数 `groupAdminMenus(menus: App.Global.Menu[])`：
    - 常量 `ADMIN_MENU_GROUPS`：`内容管理[admin_albums, admin_images, admin_links]`、`用户权限[admin_users, admin_invitecodes]`、`AI 能力[admin_agents, admin_ai-chat]`、`系统[admin_logs, admin_storagegroups, admin_config]`（各组含标题、图标如 `mdi:folder-outline`/`mdi:account-multiple-outline`/`mdi:robot-outline`/`mdi:cog-outline`，组内按既有 order 排）；`admin_dashboard` 保持一级平铺在最前。
    - 入组节点 `key` 使用非路由键（`admin_grp_content` 等，不在 RouteMap 中），children 挂原菜单项（key/label/icon/order 不变）；`admin_grp_*` 前缀天然兼容 `global-menu/context` 的 founder 门控 `key.startsWith('admin_')`（admin-album-parity 已有）。
- 交互与既有逻辑对齐：
  - `updateExpandedKeys`（vertical-menu.vue:36）经 `getSelectedMenuKeyPath(selectedKey)` 自动展开当前路由所属分组（初始仅展开所在组，其余收起；用户可手动多开，`expanded-keys` 为 v-model 多值）。
  - 点击分组标题仅折叠/展开：naive NMenu 对带 children 的节点不触发 `update:value`（E2E 验证；若实测触发，`routerPushByKeyWithMetaQuery` 前加未知 key 守卫）。
  - 父级菜单模式（horizontal/mix 各变体）共用 `routeStore.menus`，分组同步生效；`transformMenuToSearchMenus` 与面包屑若为平铺假设则改为递归（实现时核对源码，必要时补递归）。
- 侧栏收起（collapsed）形态由 NMenu 原生处理（组头显示分组图标、悬停出子项），无需额外代码。

## 测试与验收

1. `cd view && pnpm typecheck`（TSC_EXIT=0）；新增/改动 .vue 按 AGENTS.md 要求先读 `vue-sfc-structure` 与 `typescript-functional-style` skill。
2. Playwright E2E（新脚本 `debug_album_import_ux.mjs`，复用既有登录/导航/fixture 模式）：
   - R1：新建相册弹窗搜 `boy` → 选项 ≥1 → 选中提交成功；
   - R2/R3：提交小 zip → 终态计数与日志行渲染；同一 zip 再次导入 → `imported=0` 触发 warning 文案；日志页出现该任务且详情含 logs；
   - R4：不选相册提交 → 列表出现以压缩包名命名的新相册；
   - R5：同名再次提交 → 三选项弹窗 → 分别走「已有/新名/独立」路径（至少覆盖默认路径 + 一条改道）;
   - R6：mock 目标下 POST 500 条 lh3 URL → 非 413；超上限构造 → 中文错误；
   - R7：配置页关闭注册 → SMTP 分组表单可见；填测试邮箱点发送 → 服务端返回成功/失败原因（本地无真实 SMTP 时断言失败原因可读）；
   - R8：后台任意页 → 分组结构渲染、当前组自动展开、点组标题折叠、点子项导航到正确 URL、点分组标题不发生路由跳转、侧栏收起形态正常。
3. 回归：既有 `ui_albumparity_smoke.mjs` 18 项保持全绿（用户选择修复会影响其相册创建路径，按需同步期望值；导航分组会影响其菜单点击选择器，同步限定到叶子项）。

## 风险与取舍

- 日志上限 2000 条：超大包截断显示（占位条目提示已截断），避免任务文档膨胀。
- `ZipImportJob` 续期 30 天：仅 counts/logs 元数据，无文件引用（zipPath 任务结束即清理），存储可控。
- 全局 JSON limit 4mb：所有 JSON 端点放宽，内部后台场景可接受；条数守卫防滥用。
- 自动建相册归属=提交者（当前管理员），权限沿用手动新建默认值；导入目标为他人相册的场景仍需显式选择，语义直观。
- 提交失败时保留已建空相册（可手工删除），换取无破坏性回滚。
- 菜单分组为生成后处理：`elegant/routes.ts` 不改，elegant-router 重新生成不受影响；未知分组 key 若被 NMenu 误触发选中，以守卫兜底（E2E 实测确认）。
- SMTP 测试请求携带明文密码（与保存配置同通道 HTTPS），服务端即时使用不落盘、不记录。
