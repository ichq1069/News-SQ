# Telegram 与一刻相册独立模块

Feature Name: telegram-yike-modules
Updated: 2026-12-08

## Description

将 Telegram 与一刻相册从 xhs 模块拆出为两个独立前端模块：Telegram 模块新增内容库（群入库媒体 + TG 链接解析视图），一刻模块新增同步条目清单；配置与同步历史页面迁入对应模块；旧菜单移除、旧 URL 重定向。

已确认决策：
- Telegram 内容库含「链接解析」视图（`source="telegram_link"` 标记 TG 群解析入库的笔记）
- 一刻条目操作 = 浏览 + 回读原图 + 批量重试失败（不做一刻端删除）
- 旧入口 = 移除菜单 + 旧 URL 重定向

## Architecture

```mermaid
graph TD
  PS[平台选择页] --> TL["/telegram 模块"]
  PS --> YK["/yike 模块"]
  TL --> TLib["/telegram/library 内容库"]
  TL --> TSyn["/telegram/sync 配置+手动+历史"]
  YK --> YItems["/yike/items 条目清单"]
  YK --> YSet["/yike/settings 配置"]
  OLD1["/platforms/xhs/telegram-sync"] -->|redirect| TSyn
  OLD2["/settings/yike-sync"] -->|redirect| YSet
  OLD3["/platforms/{douyin,ins,x,weibo}/telegram-sync"] -->|redirect| TSyn
```

后端新增/调整：

```mermaid
graph LR
  TGI[telegram_ingest.enqueue_links] -->|source=telegram_link| QS[quick_save Task payload]
  QS --> NS[Note.source 标记]
  NG["GET /api/notes?source="] --> NS
  YI["GET /api/yike-sync/items"] --> YIKE[(yike_sync_items)]
  YR["POST /api/yike-sync/retry-failed"] --> RUN[run_sync trigger=retry]
```

## Components and Interfaces

### Backend

1. `backend/app/api/quick_save.py`
   - `_create_quick_task(..., source: str = "quick_save")`：写入 `task.payload["source"]`
   - `_process_quick_task`：读取 payload source，透传给 `_xhs_save / _douyin_save / _weibo_save / _wx_save`
   - 上述 save 函数新增 `source: str = "quick_save"` 参数，替换内部硬编码
   - `_queued_save`（x/ins 抓取任务）不透传，x/ins 链接暂不标记
2. `backend/app/services/telegram_ingest.py::enqueue_links_for_user`：`_create_quick_task(..., source="telegram_link")`
3. `backend/app/api/notes.py::GET /api/notes`：新增可选参数 `source`，精确匹配 `Note.source`
4. `backend/app/api/yike_sync.py` 新增：
   - `GET /yike-sync/items?status=&page=&page_size=`：按当前用户 setting 过滤，返回分页条目（id/source_type/source_key/status/fsid/source_url/attempts/error/updated_at/original_url/title）
     - `original_url`：note 条目 = `/api/media/yike-original?asset_id=`；stb 条目 = `source_url`
     - `title`：asset 条目 LEFT JOIN notes 取标题与平台
   - `POST /yike-sync/retry-failed`：调用 `run_sync(trigger="retry", force=False)`（run_sync 内置失败项优先重试），返回执行结果

### Frontend

1. `components/layout/telegram-app-shell.tsx`：独立侧边栏，菜单 = 内容库(`library`)、配置与同步(`sync`)
2. `components/layout/yike-app-shell.tsx`：菜单 = 条目清单(`items`)、配置(`settings`)
3. 页面迁移：
   - `pages/platforms/xhs/telegram-sync-page.tsx` → `pages/telegram/telegram-sync-page.tsx`
   - `pages/settings/yike-sync-page.tsx` → `pages/yike/yike-sync-page.tsx`
4. 新页面 `pages/telegram/telegram-library-page.tsx`：
   - Segmented 切换「群入库媒体」(`platform=telegram`) /「链接解析」(`source=telegram_link`)
   - 关键词过滤、分页、网格缩略图（复用 `thumbMediaUrl`）、复选多选
   - 批量：删除、导出直链 TXT（复用现有导出端点）
   - 链接解析视图每卡展示平台标签
5. 新页面 `pages/yike/yike-items-page.tsx`：
   - 顶部概览：已同步/待同步/失败计数 + 上次同步时间 + [立即同步] + [批量重试失败]
   - 状态筛选（Segmented）、分页表格、已同步行「取原图」打开 `original_url`
6. `app/router.tsx`：新增 `/telegram`、`/yike` 路由组；旧路径 `<Navigate>` 重定向（含各平台 telegram-sync）
7. `platform-select-page.tsx`：Telegram 卡改指 `/telegram/library`，新增一刻相册卡指 `/yike/items`
8. `components/layout/app-shell.tsx`：footer 移除「Telegram 同步」「一刻相册」两项
9. `lib/menu-prefs.ts`：`MODULE_MENUS` 各平台模块移除 `telegram-sync`，xhs 移除 `yike-sync`
10. `pages/platforms/hub/hub-page.tsx`：`PLATFORM_LABELS` 增加 `telegram` 标签
11. `lib/api.ts`：新增 `fetchYikeItems`、`retryYikeFailed`；`fetchSavedNotes` 增加 `source` 参数

## Data Models

- 无表结构迁移。
- `notes.source` 新增取值 `"telegram_link"`（列已存在，String）。
- `tasks.payload`（JSON）新增键 `"source"`。
- `yike_sync_items`：只读消费，不新增字段。

## Correctness Properties

- TG 链接去重键 `platform:note_id_hint` 不变，重复链接仍只入库一次；先入库的旧笔记 source 保持 `quick_save`，新入库为 `telegram_link`。
- 普通网页端 quick_save 行为不变（source 默认 `quick_save`）。
- 旧 URL 重定向使用 `replace`，浏览器后退不回到失效地址。
- `GET /yike-sync/items` 与 `run`/`status` 使用同一 `get_setting_row(current_user.id)` 口径，权限一致。

## Error Handling

- `retry-failed` 复用 `run_sync` 的结果结构（ok/error/counts），前端按现有 toast 模式回显。
- 内容库删除/导出复用现有 notes 批量端点的错误处理。
- 条目清单接口在无 setting/无 cookie 时返回空列表与配置状态，页面提示去配置页。

## Test Strategy

- 后端：`source` 参数过滤单测（构造 telegram_link 笔记验证过滤）；`GET /yike-sync/items` 分页/状态过滤单测；`_create_quick_task` payload source 透传断言。
- 前端：`tsc --noEmit`；构建通过；手工验证路由跳转与旧 URL 重定向。
- 部署后冒烟：`/telegram/library`、`/yike/items` 页面 200，items 接口返回真实数据。

## References

- `.monkeycode/specs/telegram-yike-modules/requirements.md`
- `backend/app/api/quick_save.py#L1190`（_create_quick_task）
- `backend/app/api/yike_sync.py#L67`（现有 run 端点）
- `frontend/src/app/router.tsx#L170`（xhs 路由组）
- `frontend/src/components/layout/app-shell.tsx#L85`（footer 菜单）
