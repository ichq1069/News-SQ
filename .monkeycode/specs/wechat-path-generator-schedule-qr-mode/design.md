# WeChat Path Generator & Schedule QR Mode

Feature Name: wechat-path-generator-schedule-qr-mode
Updated: 2026-11-26

## Description

1. SQ 微信首页新增「路径生成器」独立工具页：选页面 + 参数，实时拼出小程序 path 并复制。
2. 草稿定时任务增加文末小程序码来源：`自动生成`（现行业务日期码）或 `上传替换`（管理员上传到微信素材库的固定图，每账号一张，可覆盖）。

## Architecture

```mermaid
graph TB
  subgraph frontend
    HP[微信首页卡片]
    PG[路径生成器页]
    DS[草稿定时任务面板]
  end
  subgraph backend
    API[wechat router]
    MAT[materials.upload]
    SCH[WechatDraftSchedule]
    DRF[drafts.attach_date_qr]
  end
  HP --> PG
  DS -->|qr_mode / 上传| API
  API --> MAT
  API --> SCH
  SCH -->|auto| DRF
  SCH -->|manual + material_id| DRF
```

## Components and Interfaces

### 路径生成器（纯前端）

- 路由：`/wechat/path-generator`
- 入口：`home-page.tsx` modules 增加卡片
- 组件：`frontend/src/pages/wechat/path-generator-page.tsx`
- 数据源：
  - 相册绑定：`fetchWechatAlbumBindings`
  - 万能页：`fetchWechatMiniPages`（按账号）
  - 笔记：`fetchSavedNotes`（可选）
- 输出：最终 path 字符串 + 复制按钮
- 页面选项：首页 `/pages/index/index`、相册 `/pages/album/album?bindingId=`、解锁 `/pages/unlock/unlock?bindingId=`、网页 `/pages/webview/webview?url=`、万能页 `/pages/diy/diy?pageKey=`、笔记 `/pages/note/note?noteId=`、自定义 path+query

### 定时任务文末码

- 模型 `WechatDraftSchedule` 增列：
  - `qr_mode: str default "auto"` — `auto` | `manual`
  - `qr_material_id: Optional[int]` FK `wechat_materials.id`
- API：`save_schedule` / `schedule_to_dict` 读写上述字段
- 上传：复用 `POST /wechat/materials/upload`（usage=`cover`），前端拿到 `id` 后写入 schedule
- 执行：`run_schedule` → `create_from_image_items(..., qr_mode=, qr_material_id=)` → `attach_date_qr_to_articles`：
  - `auto`：现行 `ensure_dated_channel_qr`
  - `manual`：按 `qr_material_id` 取素材 `wx_url`/`media_id` 插图，跳过日期码生成；素材缺失则任务失败并写日志

## Data Models

| 字段 | 类型 | 说明 |
|------|------|------|
| qr_mode | String(16) default auto | auto/manual |
| qr_material_id | Int nullable FK wechat_materials | manual 时必填 |

MySQL：String/Int 可带 DEFAULT；迁移用启动 `_run_alembic_mappings` 或直接 ALTER（项目惯例）。

## Correctness Properties

1. 存量任务 `qr_mode` 为空/`auto` → 行为与现网一致。
2. `manual` 且无/失效素材 → 本次定时任务 `last_status=failed`，消息含原因。
3. 重传素材覆盖：schedule 只存最新 `qr_material_id`。
4. 路径生成器不落库；仅复制。

## Error Handling

- 上传非图片/超限：素材接口原样报错。
- manual 执行素材不存在：`WechatError(-1, "上传替换图不存在或已删除")`。
- 路径缺参：前端禁用复制并提示。

## Test Strategy

- 后端：`save_schedule` 默认 auto；manual 校验 material 存在；`attach_date_qr` manual 分支不调 `ensure_dated_channel_qr`。
- 前端：tsc；路由与首页卡片存在；定时面板有来源切换与上传控件。

## References

- `xhs/frontend/src/components/wechat/mini-page-link-field.tsx`
- `xhs/backend/app/services/wechat/drafts.py` `attach_date_qr_to_articles` / `run_schedule`
- `xhs/backend/app/services/wechat/materials.py` `upload_material`
- `xhs/frontend/src/lib/api.ts` `uploadWechatMaterial`
