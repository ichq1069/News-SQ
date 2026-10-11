# 需求实施计划

- [ ] 1. 后台顶栏登录态修复（需求1 / 设计 C1）
  - [ ] 1.1 路由守卫初始化处调用 `authStore.initUserInfo()` 回填 Soybean 侧 token，恢复 `user-avatar.vue` isLogin 判定
  - [ ] 1.2 统一登出清理：同时清除 authStore、userStore 与 `SOY_token`/`stb` 两处本地令牌（正确性6）
  - [ ]* 1.3 Playwright 验证：刷新后顶栏显示用户名、登出后还原为「登录 / 注册」

- [ ] 2. 导入任务条数与明细（需求2 / 设计 C2）
  - [ ] 2.1 `admin.js` 导入任务列表 select 增加 `meta`
  - [ ] 2.2 `logs/index.vue` 增「导入条数」列（成功/失败，进行中显示 processed/total）、操作列改「详情」、详情弹窗增加汇总头
  - [ ]* 2.3 接口验证：列表含 meta、详情含 results（正确性5：列与汇总同源）

- [ ] 3. 相册用户全量列表（需求3 / 设计 C3）
  - [ ] 3.1 新接口 `GET /api/admin/whitelist-members`（无 albumId 全量聚合 + albumId 过滤 + keyword + 分页）
  - [ ] 3.2 相册用户页签默认全量：所属相册列、用户名搜索、选相册切换过滤模式、增删后刷新
  - [ ]* 3.3 接口测试：全量/过滤/分页/搜索与详情接口成员一致

- [ ] 4. 通知模型与产生链路（需求4 AC4/5/8 / 设计 C4）
  - [ ] 4.1 新建 `Notification` 模型；`Config` 增 `notify.reviewEmails` 字段；配置页 SMTP 组增「审核提醒邮箱」输入
  - [ ] 4.2 `createReviewNotification`（游客上传、访问申请创建点接入：先落库后异步邮件，失败记日志，收件人回退为全体管理员邮箱）
  - [ ]* 4.3 单测：未读计数（正确性2）、收件人回退、邮件失败不影响落库（正确性3）

- [ ] 5. 审核汇总接口与角标/铃铛（需求4 AC1-3/6/7 / 设计 C4）
  - [ ] 5.1 新增 `GET /api/admin/review-summary` 与 notifications 列表/单条已读/全部已读三接口
  - [ ] 5.2 `store/modules/review.ts`：30s 轮询，base-layout 挂载/卸载管理，focus 立即刷新
  - [ ] 5.3 `route/shared.ts` 菜单 label 对相册管理包 NBadge（pendingTotal，0 隐藏）
  - [ ] 5.4 顶栏铃铛通知抽屉：未读徽标、点击跳转并已读、全部已读
  - [ ] 5.5 `albums/index.vue` 支持 `?tab=review` 激活页签并反写 query
  - [ ]* 5.6 属性/接口测试：pendingTotal=两审核列表 total 之和（正确性1）、unread 标记后递减

- [ ] 6. 检查点 - 确保所有测试通过
  - 确保所有测试通过,如有疑问请询问用户

- [ ] 7. 相册图片管理后端（需求5 / 设计 C5）
  - [ ] 7.1 新增 `POST /api/admin/images/batch`：move/remove-album/public/private/delete 五 action，目标相册校验，返回 affected
  - [ ] 7.2 确认 `PUT /api/admin/albums/:id` 允许 coverImage；联调 `POST /api/admin/images` 相册过滤参数
  - [ ]* 7.3 批量接口测试：五 action、非法相册 400、无 token 401

- [ ] 8. 相册图片管理前端（需求5 AC1-8 / 设计 C5）
  - [ ] 8.1 第 4 页签「相册图片」：共用 selectedAlbumId，列表列（缩略图/名称备注/公开状态/时间）
  - [ ] 8.2 单图操作：编辑备注标签弹窗、删除二次确认、设封面、移出/移动、公开状态切换
  - [ ] 8.3 多选批量条（删除/移动到/移出/公开/私密）、操作后刷新、空状态
  - [ ]* 8.4 Playwright：单图与批量全流程、列表即时刷新

- [ ] 9. AI db_query 受限查询（需求6 AC1-2 / 设计 C6a）
  - [ ] 9.1 `Agent.js` skills 枚举增 `db_query`；ai-chat 快捷指令增「查询数据库」
  - [ ] 9.2 查询 JSON 校验器纯函数：集合白名单、字段映射、操作符 allowlist、limit≤50、敏感字段投影剔除
  - [ ] 9.3 两阶段协议：阶段1 模型输出 JSON（解析失败重试1次）→校验→只读 count/find→tool_call SSE→阶段2 回答；非法请求固定拒绝文案
  - [ ]* 9.4 校验器单测+属性测试（正确性4：写操作不可达、越权集合拒、敏感字段不返回）

- [ ] 10. AI 设置页入口（需求6 AC3-4 / 设计 C6b）
  - [ ] 10.1 服务端「打开/进入 XX」意图 → SSE `{type:'navigate', path}`（路径白名单）
  - [ ] 10.2 ai-chat 前端 navigate 分支 `router.push`；快捷指令增打开系统配置/模型配置/相册管理/日志
  - [ ] 10.3 `config/index.vue` 支持 `?group=` 定位并展开分组
  - [ ]* 10.4 属性测试：白名单外路径被拒（正确性7）

- [ ] 11. AI 图片视觉解析（需求6 AC5-6 / 设计 C6c）
  - [ ] 11.1 chat 请求体增 `images[]`；服务端三来源归一（相对路径转 base64、外链直传、图库 url）
  - [ ] 11.2 多模态 messages 组装、>10MB 拒绝、失败回退 SSE error
  - [ ] 11.3 前端输入区：附件上传、链接识别、从图库选择弹层
  - [ ]* 11.4 Playwright：三种来源各解析一次、失败提示

- [ ] 12. 检查点 - 确保所有测试通过
  - 确保所有测试通过,如有疑问请询问用户
