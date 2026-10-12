# Album Import UX — 任务清单

Feature: album-import-ux
需求: requirements.md（R1-R8） | 设计: design.md（D1-D7）
更新: 2026-10-11

## 服务端

- [x] D2 `routes/images.js`：`uploadImageToStorage` md5 命中返回 `dedupInfo {inTarget, ownerIsSubmitter, currentAlbumName}`、phash 返回 `dedupReason`（同归属关联行为保持，异归属不关联）
- [x] D2/D3 `services/zipImportQueue.js`：`pushZipLog(job, name, action, reason)`（上限 2000 条+截断占位）；入库/md5/phash/跳过/失败全记录；据 dedupInfo 拆 `counts.md5Linked/md5Unlinked`
- [x] D3 `models/ZipImportJob.js`：`logs: [{name, action, reason}]`、counts 增 `md5Linked/md5Unlinked`（default 0）；终态（done/failed）时 `expiresAt = now + 30d`
- [x] D3 `routes/images.js`：`GET /upload/zip/:token?withLogs=1` 返回 logs（轮询默认不带）
- [x] D3 `routes/admin.js`：`GET /zip-imports`（分页、user 非空过滤，不含 logs）、`GET /zip-imports/:token`（详情含 logs/errors）
- [x] D5 `app.js`：`express.json({limit:'4mb'})` + `bodyParser.json({limit:'4mb'})`
- [x] D5 `routes/parse.js`：`imageUrls.length > 1000 → 400 '单次最多导入 1000 张图片'`
- [x] D6 `utils/mailer.js`：`createTransporter(smtpConfig?)` 显式配置参数（缺省读 Config，验证码发送零改动）+ `sendTestMail(smtpConfig, toEmail)`
- [x] D6 `routes/admin.js`：`POST /smtp/test`（校验 host/port/from/username/email，即时发送不落库不记日志）

## 前端 — 导入链路（albums/index.vue）

- [x] D1 `searchUser` 映射改 `{label: u.label, value: u.value}`，`AlbumUser` 类型对齐 `{value,label}`
- [x] D4 zip 弹窗加「作为独立图片导入」NCheckbox（勾选禁用相册选择器），placeholder 改「留空将按压缩包名自动创建相册」
- [x] D4 `onZipChange` 拆分：暂存文件 → `resolveZipTarget`（文件名清洗/64 字截断/空值回退 → `/admin/albums` 重名检查 → 三选项 dialog：已有/新名 `(2)..(20)`/独立 → 必要时 `/admin/albums/new`）→ `submitZipFile`（原 formData 逻辑迁移，409 恢复分支保持）
- [x] D2 zip-counts 拆「秒传 已关联 X / 未关联 Y」；`showZipSummary`：`imported=0 && (md5+phash)>0` → warning 显著提示，部分失败 → warning，文案带拆分
- [x] D3 终态后按需拉 `?withLogs=1`，进度卡增「处理日志」折叠区（NTag 色分五类，行：`[tag] 文件名 — reason`）
- [x] D5 `AlbumWebImport.vue`：413/`entity too large` → `message.error('图片列表过大，请减少单次导入数量')`

## 前端 — 导入历史与配置

- [x] D3 `views/admin/logs/index.vue`：新增「压缩包导入」列表（GET /zip-imports）+ 详情抽屉（汇总+logs），复用 import-batch 表格交互
- [x] D6 `views/admin/config/index.vue`：删除 SMTP 分组外层 `v-if="formState.site.register"`；加「发送测试邮件」按钮（先 validate → 收件邮箱对话框 → POST /smtp/test，携当前表单值）

## 前端 — 导航分组（D7）

- [x] `store/modules/route/shared.ts`：`getGlobalMenusByAuthRoutes` admin 展平分支改为 `groupAdminMenus(childMenus)`（`admin_dashboard` 平铺在前 + 4 分组父节点 `admin_grp_*`，children 原样保留）
- [x] 核对并按需修复：`transformMenuToSearchMenus`、面包屑 `getBreadcrumbsByRoute` 对二级结构递归；horizontal/mix 菜单模式渲染；`global-menu/context` founder 门控对 `admin_grp_*` 生效

## 验证

- [x] `cd view && pnpm typecheck`（TSC_EXIT=0）；改动文件 eslint 无新增错误
- [x] 写码前按 view/AGENTS.md 读 `vue-sfc-structure` 与 `typescript-functional-style` skill
- [x] E2E `debug_album_import_ux.mjs`：R1 用户选择 ≥1 项并可提交；R2/R3 二次导入 `imported=0` warning + 日志行 + 历史页记录；R4 默认建相册；R5 三选项路径；R6 500 条非 413 + 超限中文错误；R7 关注册后表单可见 + 测试发送返回可读结果；R8 分组渲染/自动展开/折叠/叶子导航/组头不跳转（36 项全绿；期间修复 `applyZipJob` 状态缺失导致的「导入失败」闪烁）
- [x] 回归 `ui_albumparity_smoke.mjs` 20 项全绿（菜单改为限定叶子项选择器；分享按钮断言先筛非私有相册）
- [ ] 提交：docs(spec) 与 feat(projects) 分离（排除 version.js/.buildver/view-next/node-compile-cache）

## 备注

- 依赖 admin-album-parity 已有基础：zip 弹窗/进度/409 恢复、`FLATTEN_MENU_PARENTS` 展平、founder 门控 `key.startsWith('admin_')`、分享 copyText
- zip 上传端点与参数不变（R4/R5 纯前端决议）；`router/elegant/routes.ts` 生成文件不改
- 首页/游客 zip 流程、手动上传 md5 命中语义均不动（范围限定压缩包导入）
- 本地验证栈：dev_env（mongo 27099 + server 25519 + mock 25520）+ vite 25518，账号 `boy/949389`
