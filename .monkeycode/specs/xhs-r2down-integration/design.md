# XHS r2-down 云下载接入与 STB 风格对齐

Feature Name: xhs-r2down-integration
Updated: 2026-10-13

## Description

XHS 后端接入 r2-down 云端下载：笔记保存后素材先本地落盘（小红书 CDN 拦截 Cloudflare Worker IP，r2-down 无法直连 CDN），再以 XHS 公网媒体 URL（`https://xhs-down.wo58.cn/api/files/media/...`）提交云端批次转存 R2；轮询完成后用 R2 链接替换 NoteAsset.url 并清理本地文件。R2_DOWN_SECRET 缺失时仅本地下载。STB 侧将主题 tokens、卡片交互与图片网格视图对齐 XHS 视觉基准。

## Architecture

```mermaid
flowchart LR
  subgraph XHS["XHS (FastAPI)"]
    BS["batch-save 元数据保存"]
    JOB["_run_note_jobs 后台队列"]
    DL["本地下载 storage/media"]
    R2C["r2down_client.py"]
    POLL["cloud poller 周期轮询"]
    DB[(cloud_batches 表)]
    NA[(NoteAsset.url)]
    BS --> JOB
    JOB --> DL
    DL -->|"R2_DOWN_SECRET 已配置"| R2C
    R2C -->|"POST /api/submit 公网媒体URL"| R2D
    R2C --> DB
    POLL -->|"GET /api/status / api/query"| R2D
    POLL --> DB
    POLL -->|"url=R2链接 local_path清空 删本地文件"| NA
  end
  subgraph STB["STB (Vue)"]
    THEME["theme preset tokens"]
    IMG["images 页网格视图"]
  end
  R2D["r2-down.wo58.cn"]
```

> 关键约束：小红书 CDN（xhscdn.com）拦截 Cloudflare Worker 出口 IP，r2-down 直连 CDN 返回"未从该网页解析到图片"；经 XHS 公网媒体域（xhs-down.wo58.cn）中转后 r2-down 可正常拉取（已实测 200 + 完成转存）。

## Components and Interfaces

### XHS: r2down_client（`backend/app/services/r2down.py`）

配置来源环境变量：

| 变量 | 默认 | 说明 |
|------|------|------|
| `R2_DOWN_BASE` | `https://r2-down.wo58.cn` | 云端根地址 |
| `R2_DOWN_SECRET` | 空 | 密钥；缺失时云端路径停用 |
| `PUBLIC_MEDIA_BASE` | `https://xhs-down.wo58.cn` | 本地媒体文件公网中转地址 |

接口（与 STB CloudWebImport 使用的 r2-down API 一致，`?secret=` query 鉴权，body 用 `text/plain` Content-Type）：

```python
def r2_enabled() -> bool
def submit_batch(urls: list[str]) -> str          # POST /api/submit → batch_id
def get_status(batch_id: str) -> dict             # GET /api/status → {total, completed, pending, failed}
def query_r2_url(source_url: str) -> str          # GET /api/query → r2_url（去重后对象名不一致，必须按来源地址换取）
```

### XHS: cloud_batches 表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | int PK | |
| batch_id | str unique | r2-down 返回 |
| user_id | int | 提交用户 |
| status | enum pending/completed/partial/failed | |
| urls | JSON | 条目 `{asset_id, source_url, submit_url}` |
| failed_urls | JSON | 失败的 submit_url 列表 |
| created_at / updated_at | datetime | |
| last_polled_at | datetime nullable | |
| error | str nullable | 提交或轮询异常 |

### XHS: 提交点（notes.py `_run_note_jobs`）

1. 扫描 `local_path == ""` 的 NoteAsset
2. 本地下载素材（两模式共用，CDN 直连限制）
3. `r2_enabled()` 为真：收集 `local_path` 的公网 URL（`PUBLIC_MEDIA_BASE/api/files/media/{name}`）→ `submit_batch` → 写 cloud_batches（pending，条目含 asset_id 映射）
4. `r2_enabled()` 为假：仅保留本地文件

### XHS: 轮询器（`backend/app/services/cloud_poller.py`）

- FastAPI startup 启动 APScheduler 周期任务（30s），扫描 pending/partial 批次
- `get_status` 全部完成 → 对每个 submit_url `query_r2_url` → `NoteAsset.url = r2_url, local_path=""` → 删除本地媒体文件 → 批次 completed
- 存在失败 → failed_urls 记录、状态 partial
- 重启恢复：startup 扫描未完成批次继续轮询
- 重新提交：管理端点 `POST /xhs/crawl/cloud-batch/{batch_id}/retry`（重交 failed_urls）

### STB: 主题对齐

1. `view/src/theme/preset/{dark,default,azir,compact}.json`：`themeColor` → `#1668dc`；dark tokens 对齐 XHS：container `rgb(31,31,31)`、layout `rgb(20,20,20)`、base-text `rgb(220,220,220)`
2. `view/src/theme/settings.ts` 默认 `themeColor` → `#1668dc`
3. 全局样式：滚动条 6px（thumb `#434343`）；卡片 hover `translateY(-2px)` + 主色描边 + 蓝色阴影
4. `view/src/views/admin/images/index.vue`：新增网格视图切换（表格 ⇄ 网格），网格卡片缩略图 + 单张勾选，批量操作沿用现有 ID 选择

## Data Models

```python
class CloudAssetBatch(Base):
    __tablename__ = "cloud_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[str] = mapped_column(unique=True, index=True)
    user_id: Mapped[Optional[int]]
    status: Mapped[str] = mapped_column(default="pending")  # pending|completed|partial|failed
    urls: Mapped[list] = mapped_column(JSON, default=list)
    failed_urls: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[Optional[str]]
    created_at / updated_at / last_polled_at: Mapped[datetime]
```

NoteAsset 保持现有结构；`url` 字段承载"来源链接 → R2 链接"的两阶段值。

## Correctness Properties

1. R2_DOWN_SECRET 配置时，已完成云端批次的 NoteAsset 不保留本地媒体文件（local_path 清空且文件删除）
2. 批次 completed 时，条目对应 asset 的 url 等于 query 返回的 r2_url
3. 轮询器幂等：重复处理同一 completed 批次不重复更新
4. `query_r2_url` 失败时保留本地文件与原 url，不将 NoteAsset 更新为空值
5. 主题切换（暗色/浅色）与 STB 现有 store 持久化行为保持兼容

## Error Handling

| 场景 | 处理 |
|------|------|
| submit 失败/超时 | 批次记 failed + error；素材保留来源链接；可 retry |
| status 查询失败 | 保留 pending，下周期重试；连续失败 10 次标记 failed 并告警日志 |
| query 单条失败 | 该 URL 保留下周期重试，不阻塞批次内其他 URL |
| 密钥中途移除 | 轮询继续完成已提交批次；新保存笔记走本地下载 |
| NoteAsset 已被删除 | UPDATE 影响 0 行视为正常 |

## Test Strategy

1. 单元：r2down_client 参数拼装（secret query、text/plain body、超时）；轮询状态机（pending→completed/partial）
2. 集成（本地 mock r2-down）：batch-save → 提交记录 → mock status 完成 → NoteAsset.url 更新
3. 模式切换：无密钥时走本地下载回归现有 `e2e_xhs_import.js` 28 条
4. UI：`vue-tsc --noEmit` 通过；暗色/浅色下主色与背景色抽样比对 XHS token 表
5. 部署验证：真实 r2-down 提交 1-2 张图 → 轮询完成 → 链接替换为 R2 域名

## References

[^1]: `view/src/components/CloudWebImport.vue` — STB 云下载浏览器侧实现（r2-down API 用法基准）
[^2]: `server/src/services/cloudApi.js` — STB 服务端云端查询封装
[^3]: `/opt/xhs/frontend/src/app/providers.tsx` — XHS 主题 tokens 基准
[^4]: `/opt/xhs/backend/app/api/notes.py` `_run_note_jobs` — XHS 素材处理队列
