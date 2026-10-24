# 微信公众号管理模块设计

Feature Name: wechat-management-module
Updated: 2026-10-23

## Description

在现有 `/api/wechat` 基础上增加独立前端工作区；复用账号、素材、草稿与发布能力，新增图片源聚合、图库、关键词、消息与回调。草稿选图统一走「来源选择 → 平台/STB 浏览 → 上传微信素材 → 返回 media_id 或 URL」。

## Architecture

```mermaid
graph TD
  A["平台选择页"] --> B["公众号模块 /wechat/*"]
  B --> C["账号绑定"]
  B --> D["公众号草稿"]
  B --> E["公众号图库"]
  B --> F["关键词回复"]
  B --> G["消息中心"]
  D --> H["图片选择器"]
  H --> I["平台图库 API"]
  H --> J["STB 相册 API"]
  H --> K["微信图库 API"]
  I --> L["notes / note_assets"]
  J --> M["STB /api/admin/images"]
  K --> N["wechat_materials"]
  G --> O["微信回调 /callback/{id}"]
```

## Components and Interfaces

- `WechatAppShell`：独立侧边栏与模块切换。
- `pages/wechat/gallery-page.tsx`：素材网格、上传、删除。
- `pages/wechat/keywords-page.tsx`：关键词 CRUD。
- `pages/wechat/messages-page.tsx`：消息列表、筛选、文本回复。
- `components/wechat/image-picker.tsx`：微信图库、平台图库、STB 相册三标签选择器。
- `api/wechat/router.py`：新增图片源、图库、关键词、消息、回调接口。
- `services/wechat/sources.py`：平台素材查询与 STB 代理。
- `services/wechat/messages.py`：回调 XML 解析、关键词匹配、客服消息发送。

## Data Models

- `wechat_callback_configs`：`account_id`、`token`、`enabled`。
- `wechat_keywords`：`account_id`、`keyword`、`match_type`、`reply_content`、`enabled`、`hit_count`、`priority`。
- `wechat_messages`：`account_id`、`openid`、`direction`、`msg_type`、`content`、`event`、`status`、`raw_json`、`reply_keyword_id`。

## Correctness Properties

- 公众号账号与素材仍按用户隔离，管理员可跨用户操作。
- 同一微信素材 `media_id` 在相同用途下复用。
- 关键词精确匹配优先于包含匹配，启用规则按优先级降序。
- 回调签名校验使用账号配置 Token，校验失败不落库。
- 消息回复失败保留出站记录并标记失败。

## Error Handling

- 微信接口错误统一转换为 `WechatError` 并返回 400。
- STB 不可达返回 502，未配置服务令牌返回 503。
- 图片超过微信限制时在服务层拒绝。
- 回调 XML 解析失败返回 400。

## Test Strategy

- 服务层单测：关键词匹配、XML 解析、图片源 URL 标准化。
- 接口冒烟：账号 → 图库 → 草稿选图 → 关键词 → 消息。
- 线上验证：模块入口、五个页面、草稿编辑器三来源选图。
