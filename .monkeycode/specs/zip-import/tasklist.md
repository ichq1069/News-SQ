# zip-import 实施任务清单

> 验收项带 `*`；检查点需与用户确认

- [ ] 1. 数据模型与指纹工具
  - [x] 1.1 `Image` 增加 `phash` 字段；`Config.upload` 增加 `dedupEnabled`（默认 true）与 `phashThreshold`（默认 4）；`PUT /api/admin/config` 校验阈值 0-64 整数、开关布尔，非法 400 中文提示
  - [x] 1.2 `server/src/utils/phash.js`：`computePhash`（sharp 9×8 灰度 → dHash64 → 16 位 hex）、`hammingDistance`、`findPhashDuplicate`；esbuild 单元断言：同图跨编码/缩放指纹稳定、距离 0/阈值/阈值+1 边界
- [ ] 2. 上传链感知去重
  - [x] 2.1 `uploadImageToStorage` 在 MD5 秒传之后插入感知判重：开关关闭或视频跳过；命中返回既有图片（附 `dedup: 'phash'`，相册回写沿用本人语义）；未命中指纹随记录入库；MD5 秒传与旧上传行为逐项回归
  - [x] 2.2 `home/index.vue` `uploadImage` 成功分支识别 `dedup === 'phash'` 展示「检测到相似图片已存在，已复用」info 提示，其余成功提示不变
- [ ] 3. 后台配置与回填
  - [x] 3.1 配置页上传设置新增：感知去重开关（NSwitch）、判重阈值（NInputNumber 0-64，中文说明）、随既有保存通道提交生效
  - [x] 3.2 `POST /api/admin/images/backfill-phash`：游标遍历缺指纹记录，本地直读 / 云端下载（优先 originalUrl），失败计数继续、可重复执行；配置页「回填历史指纹」按钮与结果提示；* dev 库回填实测 `filled + failed = processed` 且重跑 `filled=0`
- [ ] 4. 异步导入任务
  - [x] 4.{i} `adm-zip` 依赖落位（/tmp 安装 → cp 进 `server/node_modules` → `server/package.json`）；新建 `ZipImportJob` 模型（token 唯一、counts、errors cap 50、expiresAt 24h TTL）
  - [x] 4.{i} 提交接口 `POST /upload/zip` 与 `POST /tourist/upload/zip`：multipart 落盘（2GB 体积上限）、结构/条目数校验（`ZIP_IMPORT_MAX_ENTRIES` 默认 10000、`ZIP_IMPORT_MAX_TOTAL_MB` 默认 2048）、同用户活动任务互斥、入队并返回 `{ token, total }`
  - [x] 4.{i} `services/zipImportQueue.js`：全局串行 FIFO（并发 1）；条目路径清洗与临时目录前缀校验、累计解压容量中止、单条走 `uploadImageToStorage`、每批 10 条持久化进度、终态汇总与临时文件清理；启动清扫 pending 重入队 / processing 标记中断失败
  - [x] 4.{i} `GET /upload/zip/:token`：返回状态、进度与分类计数；登录者访问他人任务 403；游客凭 token 查询
  - [x] 4.{i} 游客审计与每日限额逐条应用；限额耗尽任务中止并带原因；`site.url` 缺失等既有上传前置校验在任务内同样生效
- [ ] 5. 前端入口与进度
  - [x] 5.1 首页上传区「导入压缩包」按钮 + 隐藏 `input[accept=".zip"]`：仅 zip、登录/游客分流（游客开关关闭提示登录）；传输阶段 axios 进度，拿到 token 后转 1.5s 轮询；token 存 sessionStorage 刷新恢复
  - [x] 5.2 进度卡展示已处理/总数与分类计数；终态中文汇总 toast（含失败明细前 50 条）、成功数 >0 刷新链接列表；互斥、无效包、超限错误对应中文提示
- [ ] 6. 验收
  - [x] 6.1 `vue-tsc` 零错误（TSC_EXIT=0）；dev 后端 E2E：夹具包（合法 ×2、MD5 重复、缩放近重、非图片、超限、路径穿越、子目录）轮询至终态 counts 全断言；互斥二次提交、游客开关拦截、阈值 0 与开关关闭行为
  - [ ] 6.2* 功能冒烟：单图近重 info 提示、导入进度与汇总展示、配置保存后即时生效、回填按钮可用、既有单图上传与秒传回归
- [ ] 检查点：导入全流程与感知去重验收通过后与用户确认
