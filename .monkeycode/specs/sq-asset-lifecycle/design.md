# SQ 资源生命周期与统管平台

Feature Name: sq-asset-lifecycle
Updated: 2026-10-16

## Description

四个关联需求的技术设计：(1) 删除笔记/作品/资产时同步清理本地文件、R2 对象与 Telegram 消息；(2) 引入全局回收站（软删除 + 恢复 + 彻底删除时同步清理 R2/TG）；(3) 视频资源自动同步 Telegram 群组；(4) 项目展示名更改为社群（SQ）并新增统管平台入口。

调研基线（现状三句话）：删除链路当前是"纯 DB 硬删 + 本地/云/TG 三不管"；Telegram 同步只有 sendPhoto 且四处 image 硬过滤；内容库后端已支持 platform=None 聚合、前端强制单平台。

## Architecture

```mermaid
graph TD
    subgraph 前端
        LIB[内容库 xhs+douyin] -->|DELETE| API
        HUB[统管平台 /hub] -->|GET| HUBAPI
        TRASH[回收站页] -->|GET/POST/DELETE| TRASHAPI
    end

    subgraph 后端
        API[删除端点 notes.py] -->|置 deleted_at| TRASHSVC[TrashService 软删除]
        TRASHAPI[回收站端点 trash.py] -->|恢复| TRASHSVC
        TRASHAPI -->|彻底删除| REAPER[AssetReaper 清理服务]
        TRASHSVC -->|删除笔记/资产| REAPER
        REAPER -->|unlink| LOCAL[(本地 media)]
        REAPER -->|delete_object boto3| R2[(R2 对象)]
        REAPER -->|deleteMessage| TG[(Telegram 群)]
        REAPER -->|md5 兄弟引用判定| REF{共享?}
        POLLER[cloud_poller] -->|auto 触发 放开类型过滤| TGSYNC[telegram_sync 含 sendVideo]
        HUBAPI[hub.py 跨平台聚合] --> DB[(notes/note_assets)]
    end
```

删除状态流：

```mermaid
stateDiagram-v2
    [*] --> 正常: 入库
    正常 --> 回收站: 用户删除(软删 deleted_at)
    回收站 --> 正常: 恢复
    回收站 --> 已清除: 彻底删除/清空
    已清除: DB 行删除 + 本地 unlink + R2 delete_object + TG deleteMessage
```

## Components and Interfaces

### 1. AssetReaper 清理服务（新文件 `backend/app/services/asset_reaper.py`）

R1/R2 共用的核心清理组件，保证"删除"语义只实现一次。

```python
@dataclass
class CleanupResult:
    db_removed: int
    local_removed: int
    r2_removed: int
    r2_skipped_shared: int
    tele_removed: int
    failed: list[str]   # 失败原因，容错不抛出

def reaper_reap_asset(db, asset: NoteAsset, *, remove_row: bool = True) -> CleanupResult
def reaper_reap_note(db, note: Note, *, remove_row: bool = True) -> CleanupResult  # 级联资产
def reaper_is_r2_object_shared(db, asset) -> bool  # md5 相同且有其他存活资产
```

处置规则（按资产形态）：
- **本地**：`local_path` 非空 → `unlink()`，清 `local_path`。
- **R2**：`cloud_marked_at` 非空或 `asset.url` 指向 R2 域名 → 从 URL path 解析 object key → boto3 `delete_object`（复用 `r2_direct.py` 的 client 构造；新增 `delete_object(key)` 封装）。
- **共享判定（R1.3）**：`md5` 非空且存在其他存活（未删除）资产 `md5` 相同 → 跳过 `delete_object`，计入 `r2_skipped_shared`。
- **Telegram（R1.4）**：按 `asset_id` 查 `telegram_sync_items` 中 `status=="success"` 且 `message_id` 非空的最新记录 → `deleteMessage(chat_id, message_id)` → 删除该同步记录行（含 `file_id`）。群 `chat_id` 取当前 Telegram 设置；deleteMessage 失败（消息过期/已删）仅记日志。
- **容错（R1.5/2.7）**：R2/TG 清理失败写入 `failed` 列表与日志，DB 行删除照常完成。

新增封装位置：
- `backend/app/services/r2_direct.py`：新增 `delete_object(key: str) -> bool`（boto3 `delete_object`，Bucket 同 `put_local_media`）。
- `backend/app/services/telegram_sync.py`：新增 `delete_telegram_messages(db, asset_id) -> int`（deleteMessage + 记录清理）。

### 2. 软删除与回收站（R2）

**列新增（alembic 迁移，down_revision=f7a2c9e41b05）**：
- `notes.deleted_at: DATETIME NULL` + `index`
- `note_assets.deleted_at: DATETIME NULL` + `index`

**语义**：
- 删除笔记（原 `DELETE /api/notes/{id}`，`notes.py:941`）改为：`note.deleted_at=now` + 其全部资产 `deleted_at=now`；**不再**删 `note_tags`/`note_comments` 关联（恢复需要）；`AiDraft.source_note_id` 保持现有置空行为。
- 删除单资产（`DELETE /api/notes/{id}/assets/{asset}`，`notes.py:1020`）改为：仅该资产 `deleted_at=now`。
- 所有 `Note` 主列表查询默认加 `deleted_at IS NULL` 过滤（`get_notes`、douyin `works`、`search` 采集判断、统管平台、统计计数、名人堂等——以 grep `select(Note` 结果逐一处理）。
- `NoteAsset` 展示查询（`/notes/{id}/assets`、下载队列资产聚合）同样过滤。

**新模块 `backend/app/api/trash.py`**（前缀 `/api/trash`）：

| 端点 | 语义 |
|---|---|
| `GET /api/trash?kind=&platform=&page=&page_size=` | 回收站列表：`kind=note\|asset`；返回条目含平台、标题、形态、数量 |
| `POST /api/trash/note/{id}/restore` | 恢复笔记 + 级联恢复其已删资产 |
| `POST /api/trash/asset/{id}/restore` | 恢复单资产（其所属笔记已删时拒绝并提示） |
| `DELETE /api/trash/note/{id}` | 彻底删除：`reaper_reap_note(remove_row=True)` |
| `DELETE /api/trash/asset/{id}` | 彻底删除：`reaper_reap_asset(remove_row=True)` |
| `POST /api/trash/clear` | 清空：遍历全部回收站条目逐个 reap，返回 `{succeeded, failed, reasons}` |

**重采集覆盖（R1.6）**：`crawl.py:196`、`notes.py:1407` 删除旧资产重建处，先调 `reaper_reap_asset(remove_row=True)` 再插入新行。

**前端 `frontend/src/pages/platforms/xhs/trash-page.tsx`**：
- 入口：两个壳 `footerNavItems` 各加"回收站"（DeleteOutlined），路由 `/trash`（顶层，AppShell 块内注册，两壳共享）。
- Tab：笔记 / 资产；行操作：恢复、彻底删除；顶部：清空回收站（Popconfirm 确认文案说明将同步删除 R2 与 Telegram 资源）。
- 新 API：`fetchTrash`、`restoreTrashItem`、`purgeTrashItem`、`clearTrash`（`lib/api.ts`）。

**现有删除调用方适配**：`library-page.tsx` 单删/批量删文案改为"移入回收站"；抖音内容库同页共享逻辑自动生效。

### 3. 视频自动同步 Telegram（R3）

**开关设计（已确认：视频独立开关）**：`TelegramSetting` 新增 `video_auto_sync: bool default True`；图片自动同步仍由现有 `auto_sync` 控制，`maybe_auto_sync` 内部分流——图片看 `auto_sync`、视频看 `video_auto_sync`，手动同步与失败重试不受开关限制。配置端点 `api/telegram_sync.py:42-62` 暴露该字段，前端设置卡提供独立勾选。

改动 5 处过滤 + 新增发送函数：

1. `telegram_sync.py:304` `_needs_sync`：`asset_type != "image"` → `asset_type not in ("image", "video")`，且视频类需求校验 `video_auto_sync`（图片类维持 `auto_sync` 由触发侧决定）。
2. `telegram_sync.py:334` / `:501` 查询：`asset_type == "image"` → `asset_type.in_(("image", "video"))`。
3. `cloud_poller.py:320-326` 自动触发筛选：去掉 image 限定，图片与视频笔记都收；`maybe_auto_sync` 按各自开关决定入队范围。
4. **新增 `_send_video(row, *, chat_id, video, caption, filename)`**：`POST /sendVideo`（URL 或 multipart；`supports_streaming=true`）；视频超出 sendVideo 限制（>50MB）或发送失败 fallback `sendDocument`；沿用 `_send_photo` 的 429 退避与 `_scrub_with_token`。返回结构同 `_send_photo`（`message_id`+`file_id`，`_extract_file_id` 已兼容 video/document）。
5. `_execute_batch`（`:437-443`）按 `asset.asset_type` 分支调 `_send_photo` / `_send_video`，文件名 `asset-{id}.mp4`。

**前端** `telegram-sync-page.tsx`：文案「同步仅处理已云存成功的图片」→「已云存的图片与视频」；设置卡新增"视频自动同步"开关；统计卡区分 image/video 计数（后端 overview 若存在硬过滤一并处理）。

### 4. 更名社群（SQ）与统管平台（R4）

**4a. 展示名与项目标识替换（目标：提到"SQ 项目"即明确指本项目）**：

命名原则已确认：改名服务于项目识别——所有对外可见标识（人读的文案与机器读的字段）统一指向"社群 SQ"，使对话中说"SQ 项目"即可明确对应本代码库，与 STB 项目同级共存。

| 位置 | 现值 → 新值 |
|---|---|
| `frontend/index.html:8` | `Spider_XHS Operations` → `社群 SQ Operations` |
| `app-shell.tsx:170` | `Spider XHS` → `社群 SQ` |
| `douyin-app-shell.tsx:78` | `Spider Douyin` → `社群 SQ · 抖音` |
| `login-page.tsx:145,148,161,325` | `Spider_XHS`→`社群 SQ`；副文案去"小红书专属"表述 |
| `settings-page.tsx:36` | 项目名更新 |
| `platform-select-page.tsx:60` / `coming-soon.tsx:56` | 项目名与"首版小红书链路"表述更新 |
| `core/config.py:82-83` | `app_name="社群 SQ"`、`api_title="社群 SQ Operations Platform"` |
| `main.py:79` health `"service": "sq-hub"` | **同步改** `tests/backend/test_api.py:17` 断言为 `sq-hub` |
| `docker-compose.yml` / `Dockerfile` | `container_name: sq-hub`、镜像与注释同步更新 |
| `config/*.yaml` 文件头注释 | `# 社群 SQ Configuration` |
| `README.md` 标题与项目名 | 同步更新 |
| `.monkeycode/MEMORY.md` 唯一命名对照 | XHS-RED→SQ-RED、XHS-DY→SQ-DY，标注与 STB 同级（用户明确要求） |

**不动**：`spider_xhs` DB/用户、`/opt/xhs` 运行目录、`spider_xhs_refresh_token` localStorage key、package.json name、`build_dir` 等涉及数据迁移与登录态的基础设施标识。

**4b. 统管平台**：

- **后端 `backend/app/api/hub.py`**（前缀 `/api/hub`）：
  - `GET /api/hub/assets?platform=&asset_type=&cloud_marked=&page=&page_size=`：`select(NoteAsset, Note)` join，过滤父子双 `deleted_at IS NULL`，返回资产 + 归属笔记（标题、平台、note_id）。
  - `GET /api/hub/notes?platform=&cloud_marked=&page=&page_size=`：复用 `get_notes` 的聚合逻辑（platform 不传即全部）。
- **前端 `pages/platforms/hub/hub-page.tsx`**（新目录）：Tab 1 媒体汇总（平台/类型/云存筛选 + 图片视频网格 + 点击跳转原平台内容库）；Tab 2 笔记列表（跨平台表格）。
- **路由与入口**：
  - `router.tsx` 新增顶层 `/hub` 路由（独立于两平台块，`ProtectedRoute` 包裹，独立精简 `HubShell`：顶栏"社群 SQ · 统管平台"+ 返回小红书/抖音模块切换按钮）。
  - `app-shell.tsx:73-79`、`douyin-app-shell.tsx:44-49` footerNav 各加 `{key:"/hub", label:"统管平台", icon: AppstoreOutlined}`。
  - `platform-select-page.tsx` 加常驻"统管平台"卡片（直达 `/hub`）。
- 新 API：`fetchHubAssets`、`fetchHubNotes`（`lib/api.ts`）。

## Data Models

```text
notes.deleted_at             DATETIME NULL  index    -- NULL=正常, 非NULL=回收站
note_assets.deleted_at       DATETIME NULL  index    -- 同上
telegram_settings.video_auto_sync  BOOL default 1    -- 视频自动同步独立开关
-- 复用现有: NoteAsset.md5/sha1/sha256 (共享判定), cloud_marked_at (R2形态),
--           TelegramSyncItem.message_id/file_id (deleteMessage), auto_sync (图片开关)
```

迁移：单个新迁移 `revision=<new>`，`down_revision="f7a2c9e41b05"`，幂等加列（inspector.has_table + 列检查，参照 f7a2c9e41b05 风格）。

## Correctness Properties

1. **删除最终一致**：回收站彻底删除后，本地文件、R2 对象、TG 消息三者要么被清理、要么有明确失败日志；DB 行必删。
2. **共享对象安全**：md5 相同的存活资产共享同一 R2 对象时，删其一不删对象（R1.3）。
3. **列表无泄漏**：所有内容库/统计/统管平台列表不展示 `deleted_at IS NULL` 之外的记录。
4. **恢复幂等**：恢复后的笔记/资产与删除前一致（标签、评论、元数据保留——软删不触碰关联表）。
5. **视频同步开关隔离**：自动同步关闭时零自动发送；手动同步范围=图片+视频。
6. **命名一致性**：展示名改动后 health 断言测试同步通过；基础设施标识保持不变。

## Error Handling

| 场景 | 处理 |
|---|---|
| R2 delete_object 失败（凭据/网络/key 解析失败） | 记日志进 `CleanupResult.failed`，继续其余清理 |
| TG deleteMessage 失败（消息过期/无权限） | 同上，容错不阻断 |
| 彻底删除时资产行已不存在 | 跳过计数，不报错 |
| 清空回收站部分失败 | 返回成功/失败计数与原因列表（R2.7） |
| 恢复的资产其笔记仍在回收站 | 拒绝并返回明确错误信息 |
| sendVideo 超限/失败 | fallback sendDocument，仍失败才记 failed 状态 |
| 双端并发删除同一条目 | 软删幂等（重复置 deleted_at 无害）；彻底删除以行存在性判断 |

## Test Strategy

- **单测（tests/backend）**：
  - `test_asset_reaper.py`：mock r2/telegram，覆盖本地 unlink、R2 删/共享跳过、TG deleteMessage、失败容错。
  - 回收站端点：软删（列表消失）、恢复（列表回归+关联保留）、彻底删（reaper 被调）、清空计数、资产恢复被拒场景。
  - 视频同步：`_needs_sync` 对 video 放开、查询含 video、`_execute_batch` 分支调用 `_send_video`（mock）。
  - hub 端点：跨平台聚合、deleted 过滤、分页。
  - 迁移幂等：`has_table` 防御（SQLite 链上 notes/note_assets 存在，直接加列成功）。
  - **同步更新**：`test_api.py:17` health `service` 断言改 `sq-hub`。
- **回归**：全量 `tests/backend` 对照 5 failed 基线。
- **手动冒烟**：服务器删一条含 R2 资产的笔记→回收站出现→恢复→再删→彻底删除→查 R2 对象与 TG 消息消失；投递一个视频任务→TG 群收到视频；访问 `/hub` 聚合两平台。

## References

[^1]: `backend/app/api/notes.py:941-954` — 现有笔记硬删端点
[^2]: `backend/app/api/notes.py:1020-1035` — 现有单资产硬删端点
[^3]: `backend/app/services/r2_direct.py:22-72` — S3 client 与 put（缺 delete_object）
[^4]: `backend/app/services/telegram_sync.py:246-300,437-443` — sendPhoto 与批次执行
[^5]: `backend/app/services/cloud_poller.py:311-330` — auto 同步触发与 image 过滤
[^6]: `frontend/src/app/router.tsx` / 两 AppShell footerNav — 入口挂载点
[^7]: `.monkeycode/specs/sq-asset-lifecycle/requirements.md` — 本设计对应需求
