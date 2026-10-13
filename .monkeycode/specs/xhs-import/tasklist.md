# Task List: xhs-import

## 已完成

- [x] 1. 需求与设计：`.monkeycode/specs/xhs-import/{requirements,design}.md`（含用户 3 项决策：分批+增量、一用户一相册/多用户同相册、直链+备用存储）
- [x] 2. XHS 侧补丁：`pc_api_adapter.get_user_notes_page` + `crawl.py POST /user-notes-page`（单页 cursor 分页，纯 URL 归一化，不落库不下载）
- [x] 3. STB 后端 `utils/xhsUrl.js`：`sanitizeImageUrl`（剥离 sign/token/timestamp 类参数，保留 x-oss-process/! 后缀）、`extractXhsUserId`、`classifyXhsUrl`
- [x] 4. STB 后端 `services/xhsClient.js`：JWT 登录缓存/401 自动重登、`resolveNote`/`resolveUserPage`（均带 account_id）/`getXhsAccountId`
- [x] 5. STB 后端 `models/XhsImportRecord.js`：userId 唯一 + importedNoteIds 增量集合
- [x] 6. STB 后端 `routes/parse.js`：`GET /xhs-import/config`、`POST /xhs-import/resolve`（含增量过滤）、`POST /xhs-import/commit`（直链/备用存储、backupSourceId、相册 find-or-create、笔记标题打标签）
- [x] 7. STB 前端 `views/admin/xhsimport/index.vue`：URL 自动识别、分页加载、增量开关、相册选择/新建、直链/备用存储切换、选择性/全部导入
- [x] 8. 路由/菜单/文案：elegant-router 自动生成 + `shared.ts` 内容管理组 + locales
- [x] 9. 本地验证：`node --check` 四文件 0；`vue-tsc` TSC_EXIT=0；sanitize 单测 8/8；`e2e_xhs_import.js` **28/28 PASS**（config/note resolve 清洗/502 映射/user 分页/commit 直链/增量过滤/相册复用/md5 查重/鉴权）
- [x] 10. 服务器 XHS_ALL_IN_ONE 部署：`/opt/xhs`（venv + 补丁版），systemd `xhs-all-in-one.service` active，`http://127.0.0.1:18000/api/health` ok
- [x] 11. 服务账号：`stb_service2` 注册成功；凭证在 `/opt/xhs/.service_{token,pass}`
- [x] 12. STB env：`/opt/stb/.env` 写入 `XHS_API_BASE=http://172.19.0.1:18000` + TOKEN/USERNAME/PASSWORD/ACCOUNT_ID；compose environment 已补白名单；stb-app-1 重建后容器内可登录 XHS
- [x] 13. ufw：放行 172.16.0.0/12 → 18000（仅 Docker 网段，不公网暴露）

## 待部署与人工操作

- [ ] 14. 绑定小红书账号 Cookie 到 XHS 服务（`POST /api/accounts/import-cookie` 或 UI 登录）——无 Cookie 时 notes/detail / user-notes-page 返回 502
- [ ] 15. git commit 本地改动（等用户指示）
- [ ] 16. 全量部署 xhs-import 到服务器（pnpm build → upload → remote-deploy）
- [ ] 17. 线上冒烟：真实笔记 URL resolve + 直链导入一轮

