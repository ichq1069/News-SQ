# SQ 越权修复 · 管理员切换 · 内容库分用户平台

Feature Name: sq-auth-impersonator-user-library
Updated: 2026-11-26

## Description

修复注册用户跨用户读取（操作日志、R2 目录）；新增总管理员「切换进入」目标用户且不改动目标用户 refresh 会话；内容库新增管理员侧分用户聚合信息平台。

## Architecture

```mermaid
flowchart LR
  subgraph FE[Frontend]
    AT[admin access in memory]
    RT[admin refresh localStorage]
    IT[impersonation token separate key]
    AT --> IX[axios interceptor]
    RT --> IX
    IT --> IX
    IX --> API
  end
  subgraph BE[Backend]
    API[FastAPI]
    API --> LOGS[api_logs user filter]
    API --> R2[r2 prefix ACL]
    API --> IMP[auth/impersonate]
    API --> LIB[admin library users]
    API --> NOTES[notes admin user_id filter]
  end
```

## Components and Interfaces

### 越权修复
- `GET /api/logs`：非 admin 追加 `ApiLog.user_id == current_user.id`；admin 全量。
- `GET /api/r2/directory|stats`：非 admin 强制 `prefix` 落在 `xhs-notes-u{id}-` 或该用户其他已知前缀内，否则 403；admin 不限。

### 切换进入（不动目标用户会话）
- `POST /api/auth/impersonate` body `{user_id}`，仅 admin；签发 `token_type=access|refresh`，payload 含 `user_id=target`、`imp=actor_id`。
- `POST /api/auth/impersonate/refresh`：用切换 refresh 换新 access。
- `POST /api/auth/impersonate/exit`：无状态（前端清存储即可），可选。
- `get_current_user`：按 `user_id` 加载目标用户（现有逻辑兼容 `imp` claim）。
- `get_current_admin`：仍看**当前生效身份**的 role → 切换态下目标为普通用户时管理接口 403。
- 目标用户本人 token 签发路径零改动，不写其 localStorage。

前端存储键：
- 管理员：`spider_xhs_refresh_token`（既有）
- 切换态：`spider_xhs_impersonation_token`（refresh）
- 拦截器：有切换 token 时业务请求优先用切换 access；退出仅删切换键。

### 内容库分用户信息平台
- `GET /api/admin/library/users`（admin）：`[{user_id, username, role, note_count, asset_count, last_note_at}]`
- `GET /api/notes?user_id=&admin_view=1`：admin 可按 `user_id` 过滤；非 admin 忽略他人 `user_id`。
- 前端：内容库页 admin 入口「分用户信息」→ 表格 + 点击行过滤笔记列表。

## Data Models

无新表。复用 `User`、`Note`、`NoteAsset`、`ApiLog`。JWT 新增可选字段 `imp: int`。

## Correctness Properties

1. 非 admin 的 `/api/logs` 响应中每条 `user_id == current_user.id`。
2. 非 admin R2 列表 key 前缀 ⊆ 用户隔离前缀。
3. 切换期间 `/auth/me` 返回目标用户；目标用户其他设备 refresh 仍可 `/auth/refresh` 成功。
4. 退出切换后，管理员 refresh 仍可用。
5. 非 admin 调 `/auth/impersonate` → 403。
6. 分用户聚合仅 admin 可拉全站；非 admin 只能拿自己一条。

## Error Handling

- 切换目标不存在 → 404；非 admin → 403。
- R2 非法前缀 → 403 `无权访问该目录`。
- 聚合接口失败 → 前端错误条，不渲染空表假成功。

## Test Strategy

- `tests/backend/test_api_logs_scope.py`（并入现有或新增）：两用户日志互不可见；admin 可见全站。
- impersonate：admin 成功、user 403、目标 refresh 不受影响、切换 me=目标、exit 后 admin refresh 仍通。
- r2 prefix：非 admin 越界 403（可用 mock/跳过无 R2 环境，至少单测 `_allowed_prefix` 纯函数）。
- library users：admin 200 含聚合；user 403。
- notes `user_id`：admin 过滤生效；user 传他人 id 仍只返回自己。

## References

- `xhs/backend/app/api/api_logs.py`
- `xhs/backend/app/api/r2_browser.py`
- `xhs/backend/app/api/auth.py`
- `xhs/backend/app/core/deps.py`
- `xhs/frontend/src/lib/api.ts`
- `xhs/frontend/src/hooks/use-auth.ts`
