# 需求实施计划

- [x] 1. vendor 代码接入
  - [x] 1.1 `backend/vendor/douyin_spider/`：dy_apis（douyin_api+login_api）、builder/、utils/、static/（Response+Request pb2）已复制；排除 dy_live/creator/recv_msg/quick_publish/newsign
  - [x] 1.2 `app/platforms/douyin/loader.py`：sys.path[0] 注入 + 顶级名冲突检查 + `load_apis()`
  - [x] 1.3 服务器已装 beautifulsoup4、protobuf 7.36.2、blackboxprotobuf(--no-deps)；requirements.txt 已更新

- [x] 2. adapter 与归一化
  - [x] 2.1 `adapter.py`：DouyinAdapterError、短链解析、bundle 序列化/重建、verify_cookie(UIFID 前置)、fetch_user_works/detail、search_works、resolve_work_media、扫码/短信封装、风控翻译
  - [x] 2.2 `normalize.py`：work_info_to_row 防御版 + extract_aweme_from_search_item
  - [x] 2.3 `ingest.py`：upsert_works 幂等入库 + 图片下载(Referer) + 视频记远程地址；asset_downloader 加 extra_headers

- [x] 3. 后端 API
  - [x] 3.1 accounts.py：列表/创建(UIFID 校验)/删除/连通性测试
  - [x] 3.2 login.py：扫码(后台线程+会话 TTL)/短信两步；成功后创建账号
  - [x] 3.3 crawl.py：user-works 分页入库/work-detail/work-media/resolve
  - [x] 3.4 search.py：GET works 列表/works/search/works/ingest
  - [x] 3.5 main.py 挂载 /api/douyin/* 13 路由；platforms.py 抖音 enabled
  - [x] 3.6 test_douyin.py：normalize/创建拒绝缺 UIFFID/创建持久化/采集幂等/跨用户隔离/搜索入库 — 9 passed

- [x] 4. 检查点 - 后端测试通过（5 failed 全为基线预先存在失败，141 passed，无新增回归）

- [x] 5. 前端平台中心与工作区壳
  - [x] 5.1 `lib/platforms.ts`：抖音 enabled
  - [x] 5.2 `components/layout/douyin-app-shell.tsx`：抖音专属侧边栏
  - [x] 5.3 `app/router.tsx`：`/platforms/douyin/*` 路由 + dashboard 重定向

- [x] 6. 抖音前端页面
  - [x] 6.1 `lib/api.ts` + `types/index.ts`：类型与端点函数（14 个端点函数 + DouyinAccount/WorkRow/QrStatus 等类型）
  - [x] 6.2 `douyin-accounts-page.tsx`：三种添加方式（Cookie/扫码 qr_image_data_url 轮询/短信两步）
  - [x] 6.3 `douyin-crawl-page.tsx`：主页采集 + 分页 max_cursor + 入库统计
  - [x] 6.4 `douyin-search-page.tsx`：关键词搜索 + 全选/勾选 + 入库
  - [x] 6.5 `douyin-works-page.tsx`：作品卡片 + 视频 resolve 重解析播放 + 分页

- [x] 7. 检查点 - 服务器 tsc + build 通过（tsc EXIT=0；vite build 38.94s，bundle index--bm9C7fg.js）

- [x] 8. 部署验证
  - [x] 8.1 后端 + vendor 部署重启 health 200（13 条 /api/douyin/* 端点全在线，/api/douyin/accounts 无鉴权返回 401）
  - [x] 8.2 前端 build 部署 + 四页面路由就绪（新 bundle index--bm9C7fg.js 已由 SPA 服务，/api/platforms 抖音 enabled）
  - [x] 8.3 真 Cookie 冒烟（用户含 UIFID Cookie 全链路通过：建号/测连通/work-detail/user-works 入库 21 条/关键词搜索；修复见实施记录）

- [x] 9. 实施记录

## 实施记录（2026-10-16）

douyin-hub 全量实现并上线（除真 Cookie 冒烟 8.3）：

**后端**（已部署重启，health 200，13 条 `/api/douyin/*` 端点在线）
- vendor `backend/vendor/douyin_spider/`（dy_apis/builder/utils/static，排除 dy_live/creator/recv_msg/quick_publish/newsign）
- `app/platforms/douyin/{loader,adapter,normalize,ingest}.py` + `api/platforms/douyin/{_common,accounts,login,crawl,search}.py`
- `login.py` 后台 daemon 线程跑 `from_qrcode_login(on_qrcode=...)`，`_qr_to_data_url()` 用 qrcode+PIL 生成 PNG data URL（复用 XHS qr-login-panel 渲染模式），status 返回 `qr_image_data_url`
- `main.py` 挂载 4 router；`core/platforms.py` 抖音 `True,"enabled"`
- `requirements.txt`：beautifulsoup4 / protobuf>=5.27 / blackboxprotobuf（须 `--no-deps` 保留 protobuf 7.36.2）
- 测试 `tests/backend/{test_douyin,test_platforms,test_api}.py`：9 passed；全量 141 passed / 5 failed 全为基线

**前端**（服务器 tsc EXIT=0，vite build 38.94s，bundle `index--bm9C7fg.js` 已由 SPA 服务）
- `lib/platforms.ts` 抖音 enabled；`app/router.tsx` 加 `/platforms/douyin/*` 路由组（ProtectedRoute+DouyinAppShell，dashboard → accounts；v6 特异性匹配优先于 `:platformId` 兜底）
- `lib/api.ts` 14 个抖音端点函数 + `types/index.ts` DouyinAccount/DouyinWorkRow/DouyinUserWorksResult/DouyinSearchResult/DouyinStoredWork/DouyinQrStart/DouyinQrStatus
- 页面：`douyin-accounts-page`（Cookie/扫码轮询/短信两步）、`douyin-work-card`（共享卡片，视频播放遮罩）、`douyin-crawl-page`（user_url+max_cursor 分页+入库统计+账号缺失告警）、`douyin-search-page`（query+sort/time/type 筛选+全选/勾选+入库）、`douyin-works-page`（stored 分页卡片+解析账号选择+视频 resolve 播放 Modal）

**部署**：tar 同步前端+后端到 `/opt/xhs`，`systemctl restart xhs-all-in-one`；验证 `/api/health`=200、openapi 13 douyin 路径、`/api/douyin/accounts` 无鉴权 401、前端 index 引用新 bundle、`/api/platforms` 抖音 enabled。

**未完成**：8.3 真 Cookie 冒烟（需用户含 UIFID 的真实 Cookie，经账号页添加）。

## 真 Cookie 冒烟与修复（2026-10-16）

用户提供含 UIFID 的真实 Cookie，端到端验证（`/tmp/opencode/douyin_smoke.py`，服务器 venv 跑）：
- login 200 → create account 200（`verify_cookie` 通过 UIFID，昵称「志强」+sec_uid）→ test 200
- work-detail 200（爆炒腰花图文作品，work_type=images）
- **user-works 200**：抓 21 条、has_more=1、**入库 created=21 / skipped=0 / assets_failed=0**（图片 Referer 下载成功）
- search 200（关键词「爆炒腰花」14 条）
- 作品库 GET 返回 21 条

冒烟中发现并修复 4 处（均已同步服务器 + 重启生效）：
1. **work-detail 400**：vendor `/aweme/detail/` 返回键是 `aweme_detail`，适配器误读 `aweme` → `adapter.fetch_work_detail` 改读 `aweme_detail`（回退 `aweme`）。
2. **user-works 400**：`normalize_user_url` 只认 `/user/` URL，UI 提示也接受裸 sec_uid → 增加裸 sec_uid（`[A-Za-z0-9_\-]{10,}`）分支，补成 `/user/<sec_uid>`（web API 需该 referer）。
3. **user-works 500（入库）**：`notes.author_id` 列 String(64) 装不下抖音 sec_uid（~80-120 字符）→ `Data too long`。新增迁移 `c3d8f2a91b04_widen_notes_author_id`（`b1f0a7c92d45`→`c3d8f2a91b04`）把 `author_id` 扩到 String(255)（幂等，down 接真 head）；ingest 同时对 author_id 截断兜底。
4. **raw_json 膨胀**：`ingest` 原把整个 aweme（~44KB/条）存进 `notes.raw_json` → 改存精简 normalized 字段（剔除 `raw` 键），author_name/author_id 也加长度截断。

回归：`test_douyin.py`+`test_platforms.py` 9 passed；全量 `tests/backend` **141 passed / 5 failed（与基线一致，无新增回归）**。
