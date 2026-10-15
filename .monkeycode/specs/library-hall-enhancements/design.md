# 内容库与作者资产融合增强

Feature Name: library-hall-enhancements
Updated: 2026-10-15

## Description

四项体验优化：内容库三视图统一分页（现状确认，仅回归）、博主库与名人堂融合为单页作者资产中心、名人堂卡片新增头像/昵称/笔记数/已收录数、主页笔记列表勾选式选择性抓取、作者笔记列表 15 秒轮询实时更新。

## Architecture

```mermaid
graph TD
    subgraph frontend
        A[author-hub 融合页] --> A1[作者卡片视图]
        A --> A2[主页笔记快照视图]
        A --> A3[主页笔记勾选抓取视图]
        B[library-page 三视图共用分页]
        C[author-notes-page 15s 轮询]
    end
    subgraph backend
        D[GET /api/notes/user-hall]
        E[GET /api/blogger/notes]
        F[POST /api/xhs/crawl/user-notes-page]
        G[POST /api/xhs/crawl/user-notes/import 新增]
        H[POST /api/blogger/authors/collect]
        I[GET /api/notes/authors/name/notes]
    end
    A1 --> D
    A2 --> E
    A3 --> F
    A3 --> G
    C --> I
    G --> J[_save_normalized_notes 复用]
    J --> K[(notes 表)]
    L[(tracked_users)] -.扩展 home_total.-> D
```

## Components and Interfaces

### 1. 融合页 `author-hub-page.tsx`（新组件，替换两页入口）

- 顶部 Segmented 三视图：`authors`（原 user-hall 卡片墙）/ `snapshots`（原 blogger 笔记快照表）/ `pickup`（主页笔记勾选抓取）
- 路由：`/platforms/xhs/user-hall` → 默认 `authors`；`/platforms/xhs/blogger` → 默认 `snapshots`（`router.tsx:77,80` 改指新组件，query `?tab=` 定位）
- 视图间联动：卡片点「按此作者过滤」→ snapshots 视图带 `author_id` 调 `GET /api/blogger/notes`（`api.ts:1008` 已定义该参数，补 UI 传参）
- 快照表状态标签 `in_content_library` 保留；采集表单（`POST /api/blogger/authors/collect`）与一键抓取（`POST /api/notes/authors/{name}/collect`）迁入对应视图
- 操作成功后刷新两个视图的数据源

### 2. 作者卡片增强

- 后端 `GET /api/notes/user-hall`（`notes.py:479-533`）返回扩展：

```
home_total: int | None      # 主页笔记总数缓存，未知为 null
note_count: int             # 现有字段，语义 = 已收录数
author_avatar / author_name # 已有，前端补渲染
```

- `home_total` 来源：`tracked_users` 新增列缓存；以下时机回写（按 `author_id` 匹配）：
  - `user-notes-page` 抓取成功时读取 `data.user.notes_count`
  - 作者一键抓取 / 博主采集响应中若含该字段同样回写
- 前端卡片：antd `Avatar`（有 `author_avatar` 用图，缺则昵称首字符）+ 昵称 + `home_total ?? "-"` + `note_count`，`note_count < home_total` 时展示 `已收录/总数`

### 3. 主页笔记勾选抓取

- 列表数据：复用 `POST /api/xhs/crawl/user-notes-page`（`crawl.py:323`），响应新增 `home_note_total`（`data.user.notes_count`，可空）
- 批量入库：**新增** `POST /api/xhs/crawl/user-notes/import`

```
请求: { account_id: int, items: list[NormalizedSearchItem] }   # 1 <= len <= 200
处理: 前置统计已存在 note_id 数 -> skipped；其余走 _save_normalized_notes(crawl.py:156)
响应: { created: int, skipped: int, failed: int, errors: [...] }
```

- 前端交互：复选框 + 「全选本页」+ 已选计数 + 「抓取所选」（>200 拦截）；完成后 toast 展示 `created/skipped`
- 归一化 item 由 `user-notes-page` 原样返回，前端不加工直接提交

### 4. 内容库统一分页

- 现状已满足共享 `page/pageSize`（`library-page.tsx:506-507`）与一致选项（12/24/48/100，`855-928`），本次仅回归验证，无代码改动
- 回归点：三视图切换后页码/数量一致；筛选变化重置第 1 页（`550,598-603`）

### 5. 作者笔记列表实时更新 `author-notes-page.tsx`

- `setInterval` 15s 调现有 `load()`；`document.visibilitychange` 隐藏暂停、可见立即拉取并重置计时；`useEffect` 卸载清理
- 刷新携带当前 `page/pageSize/筛选`（`load` 已读 state，保持不变）
- 失败静默：`load` 内 catch 保持旧数据（现有实现弹 message 的分支仅手动触发时保留）

## Data Models

| 变更 | 位置 | 说明 |
|---|---|---|
| `tracked_users.home_total` | `models/job.py:80-90` | `Mapped[Optional[int]]`，主页笔记总数缓存 |
| `tracked_users.home_total_at` | 同上 | `Mapped[Optional[datetime]]`，缓存时间 |
| alembic 迁移 | `backend/alembic/versions/` | `down_revision` 接当前 head，`Base.metadata.create_all` 后生成 |

`blogger_notes`、`notes`、`TrackedUser` 其余字段不变。

## Correctness Properties

1. 作者卡片 `home_total` 缺失时展示 `-`，接口不因缺失报错
2. `user-notes/import` 拒绝 `len(items)=0` 或 `>200`（422）
3. 同一 `note_id` 重复提交只产生一条 `notes` 记录（`_save_normalized_notes` 按 `(user_id, note_id)` 去重）
4. 路由迁移后原 `/blogger`、`/user-hall` URL 均可达融合页
5. 轮询计时器在组件卸载与页面隐藏时不再发起请求（无悬挂请求累积）

## Error Handling

| 场景 | 处理 |
|---|---|
| `user-notes-page` 502 | 页面保留已加载列表，顶部 message 提示重试 |
| `import` 单条保存异常 | 该条计入 `failed` 并收集 error 文本，其余继续 |
| `home_total` 回写失败 | 静默日志，不影响抓取主流程 |
| 轮询请求失败 | 保持当前列表数据，等待下一周期 |
| `home_total` 回写需匹配 `author_id` | 作者无 `author_id` 时跳过缓存，卡片显示 `-` |

## Test Strategy

- 后端：`tests/backend/` 补 `user-notes/import` 用例（空、超 200、重复 note_id 去重、混合 created/skipped）；`user-hall` 返回含 `home_total` 可空断言
- 前端 `tsc --noEmit` + `npm run build`（background terminal 执行）
- 手工冒烟：融合页三视图切换与互跳；卡片头像占位/进度显示；勾选 3 篇入库后内容库与已收录数同步；作者页 15s 内出现新笔记；三视图分页一致性回归
- 部署：补丁脚本 scp 方式（MYSQL 迁移先行），重启 `xhs-all-in-one` 后验证

## References

[^1]: 内容库分页现状：当前工作区 `xhs/frontend/src/pages/platforms/xhs/library-page.tsx#L505-L928`
[^2]: 名人堂聚合：当前工作区 `xhs/backend/app/api/notes.py#L479-L533`
[^3]: 博主库采集与批量入库：当前工作区 `xhs/backend/app/api/blogger.py#L70-L251`
[^4]: 主页笔记分页：当前工作区 `xhs/backend/app/api/platforms/xhs/crawl.py#L323-L355`
[^5]: 归一化保存：当前工作区 `xhs/backend/app/api/platforms/xhs/crawl.py#L156-L200`
[^6]: 作者笔记列表：当前工作区 `xhs/frontend/src/pages/platforms/xhs/author-notes-page.tsx`
