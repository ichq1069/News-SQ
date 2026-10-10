# M4 功能对照清单（24 页）

- 格式：页面 → 操作 → API → 预期
- API 以 `view-next` 新实现为准；后台 11 页 method+URL 集合已与旧版逐页对照（M2.13，唯一差异 images PATCH 模板变量名，语义等价）
- 「验证」列引用已执行的冒烟证据；`e2e` = `view-next/tests/e2e.mjs`（20/20，E2E_EXIT=0）

## 前台 13 页

| # | 页面 | 路由 | 关键操作 | 核心 API | 预期 | 验证 |
|---|------|------|----------|----------|------|------|
| 1 | Login | `/login` | 账号登录、滑块验证、LAST_USER、忘记密码/注册入口、OAuth 按钮（gating）、redirect 回跳 | `POST /api/auth/login`、`GET /api/auth/config`、oauth authUrl | 登录成功按 `?redirect=` 回跳（白名单）；demo 预填不存在 | M3.2（25 项）、e2e A1/A2 |
| 2 | Register | `/register` | 注册、邮箱验证码、邀请码（gating）、SMTP gating | `POST /api/auth/register`、`POST /api/auth/user/send-code` | `site.register=false` → 404；成功后进图床 | M3.2（9 项）、e2e B4 |
| 3 | ResetPassword | `/reset-password` | 三步重置（验证→改密→完成） | `POST /api/auth/user/{send,verify}-code`、`POST /api/auth/reset-password` | SMTP 关闭时提示不可用 | M3.2 |
| 4 | Home | `/home` | 粘贴/拖拽/选择上传（并发 10、4 格式结果面板）、相册选择与创建、标签、链接解析（gating）、游客 gating、存储源切换（admin）、头像上传入口 | `POST /api/upload`（游客 `/api/tourist/upload`）、`POST /api/auth/albums/my`、`POST /api/parse`、`GET /api/parse/config`、`GET /api/public/albums/allow-tourist-upload`、`PATCH /api/admin/config/default-source` | 上传并发限制/大小 45MB 校验、结果面板 URL/HTML/BBCode/Markdown | M3.3（20 项）、e2e C1（E2E 未覆盖，见 M3.3 冒烟） |
| 5 | Gallery | `/gallery` | 瀑布流/网格/列表三布局（localStorage 持久化）、标签搜索、图集卡、关注、sort 筛选 | `POST /api/images`（page/limit/tags）、`POST /api/auth/follow/albums`、`POST /api/auth/albums/:id/follow` | `site.gallery=false` → 404；登录态刷新关注 | M3.4（12 项）、e2e C2（B3 gating 对照） |
| 6 | Feed | `/feed` | 关注相册列表、动态列表、登录态 watch 刷新、空态跳广场 | `POST /api/auth/follow/albums`、`POST /api/auth/follow/feed` | 未登录 → `/login?redirect=/feed`；空态引导 | M3.5（8 项）、e2e C3 |
| 7 | My | `/my` | 相册总览/权限标签、创建/编辑（restricted 密码+白名单+审批）/删除相册、heading 切换、独立图片卡动作、批量工具条、全选清空 | `POST /api/auth/my`、`POST /api/auth/albums`、`PATCH /api/auth/albums/:id`、`DELETE /api/auth/albums/:id`、`PATCH /api/auth/images/{album,public}/batch`、`POST /api/auth/images/delete/batch`、whitelist/access-requests 系列 | 未登录 → `/login?redirect=/my`；改权限/白名单即存即生效 | M3.6（14 项）、e2e A 组 |
| 8 | Settings | `/settings` | 资料（头像上传 2MB 校验）、密码修改、邮箱验证码（60s 倒计时）、OAuth 绑定/解绑（gating） | `POST /api/upload-avatar`、`POST /api/auth/change-password`、`POST /api/auth/user/{send,verify}-code`、`POST /oauth/{bind,unbind}` | 密码 mismatch 表单拦截；SMTP 关闭邮箱发送 toast 提示 | M3.7（14 项） |
| 9 | AlbumManage | `/my/albums/:id/manage` | 基本信息+restricted 密码区、封面选择分页、白名单 add/remove、访问申请/游客上传审核、图片 grid 全选批量、分页 | `GET/PATCH /api/auth/albums/:id`、`GET .../access-requests`、`GET .../tourist-uploads`、`PATCH /api/auth/access-requests/:id`、`POST .../tourist-uploads/:img/:action`、whitelist 系列、batch 删除 | 未登录 → login redirect；封面预览含 coverFallback 读时回填 | M3.10（15 项）、e2e C5 |
| 10 | UserPage | `/user/:userId` | 用户信息、公开相册网格、分页、点相册进分享页 | `POST /api/public/users/:userId`、`POST /api/public/users/:userId/albums` | 不存在用户空态「用户不存在」；自己访问标题「我的公开相册」 | M3.11（7 项）、e2e C4（前一轮） |
| 11 | AlbumDetail 分享页 | `/user/:userId/album/:albumId`、`/a/:code` | 图集浏览、图集卡跳转、Lightbox、FilmFeed、筛选/关注 | 分享页直连公共接口（逐字节复制组件依赖 a-* 全局注册） | 渲染图集元信息（照片/视频/关注/访问计数） | M1（md5 59af81b7）、M3.11、e2e share |
| 12 | Docs | `/docs` | 文档页签分组、接口展开、config 面板 | 页内静态锚点 + config 读取 | `site.api=false` → 404（与旧版守卫一致） | M3.8（5 项）、e2e B3 |
| 13 | Not/404/403/500 | `/404`、`/:pathMatch(*)`、`/403`、`/500` | 返回首页按钮 | 无（ExceptionBase） | 未知路径兜底 404；非 admin `/admin/*` → 404；返回首页 → `/home` front 壳 | M3.9（6 项）、e2e B5 |

## 后台 11 页

| # | 页面 | 路由 | 关键操作 | 核心 API | 预期 | 验证 |
|---|------|------|----------|----------|------|------|
| 14 | Dashboard | `/admin/dashboard` | 统计总览 | `POST /api/admin/stats` | 未登录/非 admin → 404 | M2.2、e2e |
| 15 | Users | `/admin/users` | 搜索、创建、编辑、删除、角色/存储组分配 | `POST /api/admin/users/create`、`GET /api/admin/storage-groups`、`PATCH/DELETE /api/admin/users/:id` | 删除二次确认 | M2.3、e2e |
| 16 | StorageGroups | `/admin/storagegroups` | CRUD、测试连接、默认源切换 | `GET/POST/PATCH/DELETE /api/admin/storage-groups*`、`POST /api/admin/config` | 连接测试反馈 | M2.6、e2e |
| 17 | Images | `/admin/images` | 双 tab（图片列表/Notion 画廊）、6 维筛选、facets、批量推送、编辑弹窗、AImage 预览 | `POST /api/admin/images`（查询）、`POST /api/admin/images/facets`、`PATCH /api/admin/images/:id`、`DELETE /api/admin/images/:id`、`POST .../push-notion` | Notion 未配置时画廊 tab 400 提示（后端 gating，旧版同） | M2.4、e2e 图片操作 |
| 18 | Albums | `/admin/albums` | CRUD、AlbumWebImport 网页导入、用户搜索挂载 | `POST /api/admin/albums`、`POST /api/admin/albums/new`、`PUT/DELETE /api/admin/albums/:id`、`POST /api/admin/users/search` | 导入组件逐字节复制（md5 80c64051） | M2.5、e2e |
| 19 | Logs | `/admin/logs` | 类型/日期/关键词筛选、任务详情 1.5s 轮询、清空、3 张 echarts | `POST /api/admin/logs`、`POST /api/admin/logs/stats`、`DELETE /api/admin/logs(/:id)`、import-batch 系列 | 清空需确认 dialog | M2.7/2.8（M2.8） |
| 20 | Links | `/admin/links` | 收集卡（earlyStop）、定时计划 CRUD+手动运行、条目筛选、选择相册 | `POST /api/parse/collect-links`、`GET/POST/PATCH/DELETE /api/admin/link-schedules*`、`GET/DELETE /api/admin/link-entries*`、`POST .../run` | 计划相册写 localStorage `linkImportAlbumId` | M2.9、e2e 链接库 |
| 21 | InviteCodes | `/admin/invitecodes` | 批量生成、导出、删除 | `POST /api/admin/invite-codes/generate`、`GET .../export`、`POST/DELETE /api/admin/invite-codes*` | 注册端邀请码 gating 同步 | M2.10、e2e |
| 22 | Agents | `/admin/agents` | 智能体 CRUD、模型配置、10 技能清单 | `GET/POST/PUT/DELETE /api/admin/agents*`、`GET /api/admin/model-configs` | ModelConfigManager 逐字节复制（md5 e7dcaf5e） | M2.11、e2e |
| 23 | AiChat | `/admin/ai-chat` | SSE 流式对话、markdown 渲染、技能快捷指令、历史加载/清空 | `GET/DELETE /api/admin/ai-chat/history`、`GET /api/admin/agents` | 流式中断可恢复、无 pagedown 依赖 | M2.12、e2e |
| 24 | Config | `/admin/config` | 13 面板（NCollapse）、NColorPicker、NUpload、storage sources、默认源、测试类按钮 | `GET/PUT/POST /api/admin/config`、notion/proxy-config、`POST /api/admin/{storage,proxy,notion,test}...`、`upload-watermark`、`backfill-captured-at` | activeKey 持久化 userStore；改密钥仅提示 | M2.7、e2e |

## 守卫对照（旧版 `view/src/router/index.js` beforeEach vs 新版 `src/router/guard/route.ts`）

| 语义 | 旧版 | 新版 | 结论 |
|------|------|------|------|
| Docs gating | `!site.api → /404` | 同 | 一致 |
| Register gating | `!site.register → /404` | 同 | 一致 |
| Gallery gating | `!site.gallery → /404` | 同 | 一致 |
| `/admin` 需登录+admin | 仅 Admin 父页 name 检查 | `to.path.startsWith('/admin')` 全部路径 | 新版拦截面更完整（有意增强） |
| 未登录 auth 路由 | `My` 专项 + `meta.auth` | `meta.auth`（my/feed 已配） | 一致 |
| `/admin` → dashboard | redirect | 同 | 一致 |
| 已登录访问 `/login` | 停留登录页 | 停留登录页 | 一致 |

## 数据与配置基线（冒烟环境）

- dev 库 `stb_dev`：boy/949389（admin+founder）、smokeregycoxh/Pass@12345（普通）、feedowner/Feed@12345
- `site.api=false`、`site.register=true`、`site.gallery=true`、captcha=false、smtp=false、oauth 全 false
- 预期内非 2xx：notion 未配置 400、404 探测（e2e 已豁免）
