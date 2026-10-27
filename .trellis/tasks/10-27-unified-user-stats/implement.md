# 实施计划：微信观众档案、统一统计与北京时间

> 状态：待评审。评审通过并执行 `task.py start` 后才进入编码。

## 0. 前置确认（评审门）

- [ ] 确认范围：统一用户仅指微信观众，SQ/STB 平台账号不纳入
- [ ] 确认档案相册 Tab：授权/打开次数来自 SQ，阅读量/浏览量来自 STB `AlbumLinkView`，相册总量来自 STB `Album`
- [ ] 确认统计页 STB 分区只放相册/图片/存储/上传，不放平台账号数
- [ ] 确认管理员可设备注名、合并、解绑
- [ ] 确认本版不做 CSV 导出

## 1. SQ 统一观众基础

- [ ] `backend/app/core/time.py` 增加 `shanghai_day_start`、`shanghai_range`、`to_shanghai_iso`
- [ ] 新增 `backend/app/models/unified.py`（`unified_users`、`unified_user_links`、`unified_user_actions`）并导出
- [ ] 新增 `backend/app/services/unified/uid.py`（生成、校验）
- [ ] 新增 `backend/app/services/unified/links.py`（解析、关联、解绑、合并、备注名）
- [ ] 新增 `backend/app/services/unified/sync.py`（全量回填 + 增量 `sync_audience`）
- [ ] 接入 `record_inbound_subscriber`、扫码事件、小程序登录的 `ensure_identity()`（best-effort）
- [ ] 注册 10 分钟兜底同步任务
- [ ] 新增 `backend/app/scripts/unified_sync.py`（`--once`）
- [ ] 测试 `xhs/tests/backend/test_unified_audience.py`：uid 唯一/格式、UnionID 合并、手动合并/解绑、回填幂等
- [ ] 验证：`cd xhs && python3 -m pytest tests/backend/test_unified_audience.py -q`

## 2. SQ 接口与聚合

- [ ] 新增 `api/wechat/audience_router.py` 并注册（前缀 `/wechat`）
- [ ] 实现 `GET /audience`、`GET /audience/{uid}`、`GET /audience/{uid}/records`
- [ ] 实现 `PATCH /audience/{uid}`、`POST /audience/merge`、`POST/DELETE .../links`、`POST /audience/sync`
- [ ] 实现 `GET /stats/overview`（三端指标 + daily 轴 + 60s 缓存 + `refresh`）
- [ ] 档案相册 Tab：按 `link_id` 分片调 STB 汇总阅读量/浏览量，按 `album_id` 取相册总浏览量/关注数；STB 失败只隐藏这些列
- [ ] STB 统计代理：复用 `stb_admin._call` 的令牌与超时策略，失败降级
- [ ] `GET /wechat/users` 响应补 `uid`；消息/扫码/绑定列表接口补充解析 uid 所需字段
- [ ] 测试 `xhs/tests/backend/test_unified_stats.py`：指标口径、00:00 北京边界、相册阅读量按天去重、STB 降级、权限
- [ ] 验证：`cd xhs && python3 -m pytest tests/backend/test_unified_audience.py tests/backend/test_unified_stats.py -q`

## 3. STB 后端

- [ ] 新增 `server/src/utils/shanghaiTime.js` 与 `server/test/shanghaiTime.test.js`
- [ ] 新增 `server/src/routes/unified.js`（`/api/admin/unified/stats`、`album-views`、`albums`），`app.js` 挂载
- [ ] 统计聚合：相册数、图片数、存储字节、区间上传、按北京日 daily
- [ ] 相册浏览聚合：`linkId` 分片（≤200），`count` 求和、`dateKey` 去重天数、`firstAt/lastAt`
- [ ] 相册总量：`albumId` 分片，返回 `viewCount`、`followerCount`、`imageCount`
- [ ] 改造 `routes/admin.js` 12 处本地日期计算
- [ ] `package.json` 增加 `"test": "node --test test/"`
- [ ] 测试 `server/test/unified.test.js`：分片、去重天数、空结果、令牌校验
- [ ] 验证：`cd server && node --test test/`，服务令牌 curl 冒烟

## 4. SQ 前端

- [ ] 新增 `src/lib/datetime.ts`，替换 33 处展示用格式化（排除日期选择器/提交值）
- [ ] 新增 `src/pages/wechat/stats-page.tsx`（三分区卡片 + recharts 趋势 + 7/30 切换 + 刷新）
- [ ] 新增 `src/pages/wechat/archive-page.tsx`（身份卡 + 7 个 Tabs + 分页 + 管理员操作）
- [ ] 路由与首页入口；用户/消息/扫码/绑定列表增加“档案”操作
- [ ] 补齐 API 客户端与类型
- [ ] 验证：`cd xhs/frontend && pnpm run typecheck && pnpm run build`

## 5. STB 前端

- [ ] 新增 `src/utils/datetime`（dayjs timezone），替换 62 处展示用格式化
- [ ] 验证：`cd view && pnpm run typecheck && pnpm run build`

## 6. 集成校验与交付

- [ ] 全量后端测试：`cd xhs && python3 -m pytest tests/backend -q`
- [ ] STB 测试：`cd server && node --test test/`
- [ ] `trellis-check`：重点查时区边界、权限、降级、回填幂等、N+1
- [ ] 部署冒烟：
  - SQ 后端 + 前端发布，重启 `xhs-all-in-one`
  - STB 源码同步，`docker restart stb-app-1`
  - 校验 `/api/wechat/stats/overview`、`/api/wechat/audience/{uid}`、`/api/admin/unified/stats`
  - 用一条小程序身份 + 一条公众号身份（同 UnionID）验证自动合并与档案聚合
  - 用真实 `linkId` 校对档案相册 Tab 的阅读量/浏览量是否与 STB `AlbumLinkView` 一致
  - 服务器时区 UTC 下验证“今日”不偏移
- [ ] 规范更新：`.trellis/spec/xhs-backend/backend/guidelines.md` 增补统一观众与时区约定

## 回滚点

1. 第 1 步后：新表为空，回退代码即恢复。
2. 第 2 步后：新接口/新页面独立，回退前端产物即隐藏入口。
3. 第 3 步后：STB 只新增接口，回退代码即可。
4. 无破坏性数据写入；新表可整表删除重建。
