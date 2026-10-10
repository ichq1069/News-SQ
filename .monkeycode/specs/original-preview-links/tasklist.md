# original-preview-links 实施任务清单

> 验收项带 `*`；检查点需与用户确认

- [x] 1. 读侧单点改造
  - [x] 1.1 `imageFallback.ts` `buildImageChain` 候选序列链首插入 `originalUrl`（保持去重），`vue-tsc` 零错误
  - [x] 1.2 链首生效冒烟：分享页灯箱、后台图片预览、详情弹窗首个大图请求均为原图地址；无 `originalUrl` 旧行为不变；缩略/列表成功路径不发起原图请求
- [x] 2. 后台多副本复制
  - [x] 2.1 `admin/images` 行「复制」改 `NDropdown`：按非空副本动态生成（主文件/原图/R2/Telegram）、绝对 URL、成功失败 toast；My 页与图库保持单链接
- [x] 3. 导出能力
  - [x] 3.1 后端 `POST /api/admin/images/export-links`：admin 权限、复用 `buildImageConditions`、支持 `imageIds` 选中、全量游标遍历、CSV+BOM 九列、相对路径拼 `site.url`
  - [x] 3.2 `archiver` 依赖按规则落位（/tmp 安装 → cp 进 `server/node_modules`，写入 `server/package.json`）
  - [x] 3.3 后端 `POST /api/admin/images/export-zip`：admin 权限、上限 300 张（可用 `ZIP_EXPORT_LIMIT` 调整，超出 400 提示改用清单）、流式 zip、单张失败跳过并 `X-Export-Skipped` 计数、客户端中断销毁流
  - [x] 3.4 `admin/images` 工具条新增「导出链接」「导出文件包」：携带当前筛选条件 + 勾选项，触发浏览器下载，空结果/超限/`site.url` 缺失均有 toast
- [x] 4. 验收
  - [x] 4.1 `vue-tsc` 零错误（TSC_EXIT=0）；既有 E2E 20/20 不回退（E2E_EXIT=0）
  - [x] 4.2* 功能冒烟：灯箱原图与回退、四副本复制、CSV 下载校验（表头/行数/绝对链接/BOM）、zip 上限 400 与 300 内解压、写路径（上传）回归
- [x] 检查点：原图过渡与复制导出全过（用户验收：通过，关闭本特性）

> 进度与验收记录（2026-10-10）：
> - 1.1 附带修复 M4.4 目录交换后 axios 类型解析分歧：`view/package.json` 显式声明 axios 1.20.0（与 `@sa/axios` 对齐），vue-tsc 归零
> - 1.2 冒烟：单元断言链序 `[originalUrl, originUrl, telegramUrl, r2Url, url]`+去重+旧行为；后台预览/详情弹窗/分享页灯箱首个大图请求均命中原图 PNG；网格缩略走 `thumb_*.webp`（缩略形式不回退）
> - 2.1 剪贴板用 `navigator.clipboard` + 失败 toast（下拉选择无触发元素，ClipboardJS 需绑定目标；与 album-detail ClipboardAPI 模式一致）；实测主文件/原图副本绝对地址复制正确，R2/Telegram 副本在 dev 库暂无实例（选项按非空过滤逻辑一致）
> - 3.1 CSV 实测：BOM ✓、九列表头 ✓、筛选 1 行 ✓、绝对链接 ✓、空筛选仅表头
> - 3.3 zip 实测：本地分支（`type=local` 按 `path.join(cwd, filePath)` 解析）、远端回退分支（`filePath` 缺失走 `site.url` 静态源）、`ZIP_EXPORT_LIMIT=1` 时 4 达 400/1 张边界 200、完整性 `testzip` OK、跳过计数经 UI toast 呈现；云端存储 `filePath` 为 key 时不再误判本地直读
> - 3.4 UI 实测 11 项全过：筛选 CSV/zip 下载、勾选子集 CSV 仅 1 行、空筛选两按钮 toast 且无下载
> - naive 2.45 选择列用法：`{ type: 'selection', fixed: 'left' }` 列 + `v-model:checked-row-keys`（无 `row-selection` 对象）
> - archiver@8 为纯 ESM：`import { ZipArchive } from 'archiver'` + `new ZipArchive({zlib})`，方法面与 v7 一致
> - 写路径零修改；网页导入链路未动
