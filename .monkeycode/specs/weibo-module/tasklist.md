# 需求实施计划

- [x] 1. vendor 代码接入
  - [x] 1.1 `backend/vendor/weibo_apis/`：weibo_apis、weibo_creator_apis、weibo_creator_utils、weibo_utils 复制（weibo_mobile_apis m 端已废、剔除）；改为包内相对导入；修复类内全局引用（`weiboCreaterApis`/`weiboApis` → `self`）；删 `searchSome`/`get_user_all_posted` 死代码与 `__main__` 真 Cookie 样本；补请求超时（常规 60s/上传 120s）
  - [x] 1.2 `app/platforms/weibo/loader.py`：`load_apis()` 返回 `(WeiboApis, WeiboCreaterApis)`，`WeiboVendorImportError` 兜底（改为包导入而非 sys.path 注入，规避与 douyin vendor 顶层 `utils` 名冲突）
  - [x] 1.3 requirements.txt 检查：loguru/requests 已在清单，无需改动

- [x] 2. 访客握手与账号适配
  - [x] 2.1 `services/weibo_visitor.py`：genvisitor2 握手（cb+fp）、SUB/SUBP 解析、首页种 XSRF、进程级缓存与过期重握手、`VisitorSessionExpired`（真机验证 retcode=20000000、SUB/SUBP/XSRF/WBPSESS 全种、缓存复用）
  - [x] 2.2 `adapters/weibo/weibo_adapter.py`：`trans_cookies` 解析、`verify_cookies`（SUB/XSRF 前置校验）、`get_self_info`（$CONFIG 优先+现代结构正则兜底）、`check_health` 接 cookie_health 瞬时/认证分类（R2.5），冒烟通过
  - [x] 2.3 accounts.py 接入 weibo 分支：`CookieImportRequest` 放开 platform=weibo、sub_type 可选；import-cookie 缺字段 400 具体提示；check 平台分支 active/expired/transient 三态更新（R2.1-2.4）
  - [ ]* 2.4 单测：访客响应解析（成功/非 retcode 失败）、Cookie 字段校验拒绝、健康检查分类（对应正确性性质 3）

- [x] 3. 归一化与入库
  - [x] 3.1 `services/weibo_normalize.py`：normalize_status（text_raw 优先/去 HTML、user、created_at、互动计数、话题；图片 original→largest→bmiddle 回退；视频 mp4_720p→mp4_hd→stream_url；转发内嵌图文合并；长文 longTextContent）——真实转发9图/构造视频/长文/纯文本/防御空值全过
  - [x] 3.2 `services/weibo_ingest.py`：按 (user_id,platform,note_id) 幂等 upsert、图片 Referer 下载入 NoteAsset、视频记 remote_url（asset_type=video 不下载）、raw_json 精简、author 字段截断（R3.3-3.5、正确性性质 1/4）
  - [ ]* 3.3 单测+属性测试：五形态 fixture（图文/视频/转发/长文/纯文本）字段映射；幂等属性（重复入库 skipped 递增、DB 行数不变）；图片回退链（original 缺失逐级降级）

- [x] 4. 采集后端 API
  - [x] 4.1 `api/platforms/weibo/_common.py`：owned_weibo_account、load_account_cookie、serialize_row、parse_uid/parse_status_id（三形态链接）、fetch_status_json（登录优先→访客兜底分层）、search_statuses（登录搜索+x-xsrf-token+多形态 cards/list 提取+风控空结果 warning）
  - [x] 4.2 `collector.py`：user-posts（since_id 翻页、ok!=1 终止带原因）、search（keyword+page+save_ids 勾选补拉入库）、fetch-detail（三链接/ID 解析、访客兜底、可选入库）、hot-search（访客热搜+联想）；R3.1-3.2/3.7、R4.1/4.4、R5.1/5.5
  - [x] 4.3 main.py 挂载 `/api/platforms/weibo/*`；`core/platforms.py` 微博 enabled=True status=enabled（R1.3）
  - [ ]* 4.4 单测：链接解析三形态+非法输入、采集入库幂等、访客兜底路径、翻页终止条件（正确性性质 6）

- [ ] 5. 检查点 - 后端 pytest 对照 5 失败基线无新增回归，py_compile 全过

- [x] 6. 发布后端 API
  - [x] 6.1 `publisher.py` 图文流：≤15 图逐张上传（vendor 图床+pid 校验）→ 任一失败终止 → `statuses/update`（话题 `#话题#` 拼接、visible 映射 public=0/followers=1/self=3，R7.1-7.4/7.6）；文件名前缀 owner 校验防越权、正则验证 9/9 过
  - [x] 6.2 `publisher.py` 视频四步流：init→upload→check→output 轮询（2s、上限 60 次超时报错）→ update；`user need identity authentication` 翻译为认证失败态、轮询超时态 kind=video_poll_timeout（R8.1-8.5）
  - [x] 6.3 任务中心接入：Task(platform=weibo, task_type=weibo_publish_image/video, 成功记 note_id/失败记 error_type+steps)
  - [ ]* 6.4 单测：图片失败终止不提交 update、认证错误翻译、轮询超时（正确性性质 5）

- [ ] 7. 检查点 - 后端全量测试对照基线

- [x] 8. 前端微博工作区
  - [x] 8.1 `lib/platforms.ts` 微博 enabled；`components/layout/weibo-app-shell.tsx` 专属侧边栏（总览/账号/主页采集/关键词采集/链接采集/微博作品/下载队列/内容库/发布/Telegram 同步）；`app/router.tsx` `/platforms/weibo/*` 路由组+dashboard（R1.4/R1.5 账号引导）
  - [x] 8.2 `lib/api.ts` + `types/index.ts`：weibo 端点函数（import/check 账号、user-posts/search/fetch-detail/hot-search、publish image/video）与 WeiboWorkRow 等类型
  - [x] 8.3 微博账号页：粘贴 Cookie 添加（缺 SUB/XSRF 后端 400 具体提示展示、多账号、连通性测试、过期状态展示，R2）
  - [x] 8.4 主页采集页：uid/链接输入 + since_id 加载更多 + 进度统计（抓取/入库/跳过/资产失败）+ 失败原因展示（R3）
  - [x] 8.5 关键词采集页：搜索 + 空结果风控提示 + 热搜/联想选词辅助 + 勾选入库（rowSelection+save_ids）（R4）
  - [x] 8.6 链接采集页：单链接/ID 输入 → 预览详情（图集/视频直链/互动/原链）→ 入库；错误展示（R5）
  - [x] 8.7 微博作品页：`platform=weibo` 卡片（封面/正文摘要/作者/互动/原链、图集预览、视频直链下载入口，R6）
  - [x] 8.8 发布页：图文表单（图片上传预览≤15、话题 token、可见范围）+ 视频表单（文件选择+转码提示）+ 发布结果（R7/R8）
  - [ ]* 8.9 单测：api.ts 端点函数、链接输入解析展示逻辑

- [ ] 9. 检查点 - 服务器 `npx tsc --noEmit`=0 且 `npm run build`=0

- [ ] 10. 部署与真机验证
  - [ ] 10.1 后端+前端部署（脚本单连接模式）、重启 health 200、`/api/platforms` 微博 enabled、开放平台路由在线
  - [ ] 10.2 访客态真机：链接采集一条带图微博 + 一条带视频微博，图片 Referer 下载成功、视频 GET 记录直链
  - [ ] 10.3 登录态冒烟（需用户提供微博 Cookie）：账号创建校验、搜索一轮、主页翻页入库、图文发布一条到测试账号
