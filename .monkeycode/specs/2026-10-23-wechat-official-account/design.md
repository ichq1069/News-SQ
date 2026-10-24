# 微信公众号接入技术设计

Feature Name: wechat-official-account
Updated: 2026-10-23

## Description

在 SQ 的 FastAPI 后端与 React 管理后台中新增微信公众号能力。第一阶段落地账号凭证、素材库、图文草稿、小多图草稿、预览与发布记录，并打通现有内容库；第二阶段补菜单、自动回复、粉丝与回调。设计复用 SQ 现有用户体系、数据库与前端布局，不引入 Supabase 运行时。

## Architecture

```mermaid
graph TD
    Admin["SQ 管理后台 React"] --> API["FastAPI /api/wechat"]
    API --> Auth["get_current_user 鉴权"]
    API --> Draft["DraftService"]
    API --> Material["MaterialService"]
    API --> Publish["PublishService"]
    API --> Callback["CallbackService"]
    Draft --> Token["TokenService"]
    Material --> Token
    Publish --> Token
    Callback --> Token
    Token --> Cache["wechat_accounts 表 + 进程锁"]
    Draft --> DB["MySQL"]
    Material --> DB
    Publish --> DB
    Callback --> DB
    Token --> WX["微信公众平台 API"]
    Draft --> WX
    Material --> WX
    Publish --> WX
    API --> Notes["现有内容库 notes API"]
    Material --> Storage["本地媒资目录"]
```

- 前端位于现有 SQ 管理后台，路由挂在 `/wechat` 下。
- 后端新增 `backend/app/api/wechat/` 与 `backend/app/services/wechat/`。
- 微信 HTTP 调用统一走 `WechatClient`，不在路由层直接发请求。
- 所有接口使用 `Depends(get_current_user)`，账号级权限在服务层二次校验。
- access_token 以账号为维度持久化到数据库，避免多 worker 各自刷新。

## Components and Interfaces

### Backend modules

| 模块 | 职责 |
| --- | --- |
| `api/wechat/accounts.py` | 账号增删改查、连通性测试、凭证脱敏 |
| `api/wechat/materials.py` | 素材上传、列表、删除、引用检查 |
| `api/wechat/drafts.py` | 草稿 CRUD、从内容库导入、预览、发布 |
| `api/wechat/callback.py` | 回调验签、消息解密、去重、自动回复 |
| `api/wechat/menu.py` | 自定义菜单查询、创建、删除 |
| `api/wechat/fans.py` | 粉丝列表、标签、同步 |
| `services/wechat/client.py` | 微信 HTTP 封装、超时、重试、错误映射 |
| `services/wechat/token.py` | stable_token 获取与缓存、单飞刷新 |
| `services/wechat/materials.py` | 封面永久素材、正文内容图、视频、语音 |
| `services/wechat/drafts.py` | news 与 newspic 草稿组装、校验、提交、更新 |
| `services/wechat/publish.py` | freepublish 提交、轮询、发布记录 |
| `services/wechat/content.py` | HTML 清洗、图片占位替换、长度与字段校验 |
| `services/wechat/errors.py` | errcode 到中文建议的映射 |

### Backend interface

```text
GET    /api/wechat/accounts
POST   /api/wechat/accounts
PUT    /api/wechat/accounts/{id}
DELETE /api/wechat/accounts/{id}
POST   /api/wechat/accounts/{id}/test

GET    /api/wechat/materials?type=image&page=1
POST   /api/wechat/materials/upload
DELETE /api/wechat/materials/{id}

GET    /api/wechat/drafts?keyword=&type=&status=&page=1
POST   /api/wechat/drafts
GET    /api/wechat/drafts/{id}
PUT    /api/wechat/drafts/{id}
DELETE /api/wechat/drafts/{id}
POST   /api/wechat/drafts/{id}/preview
POST   /api/wechat/drafts/{id}/publish
POST   /api/wechat/drafts/from-notes
GET    /api/wechat/publish-records?draft_id=

GET    /api/wechat/callback
POST   /api/wechat/callback
GET    /api/wechat/menu
PUT    /api/wechat/menu
```

### Frontend modules

| 页面或组件 | 职责 |
| --- | --- |
| `pages/wechat/accounts-page.tsx` | 公众号绑定、状态、连通性测试 |
| `pages/wechat/drafts-page.tsx` | 草稿箱列表、筛选、复制、删除、发布 |
| `pages/wechat/draft-editor-page.tsx` | 草稿编辑器容器与保存状态 |
| `components/wechat/NewsArticleEditor.tsx` | 单篇图文编辑 |
| `components/wechat/ImageMessageEditor.tsx` | 小多图编辑、排序、批量导入 |
| `components/wechat/MaterialPicker.tsx` | 永久素材与内容库素材选择 |
| `components/wechat/PublishPanel.tsx` | 预览、发布、状态轮询 |
| `components/wechat/WechatGate.tsx` | 未绑定账号时的引导 |

## Data Models

### wechat_accounts

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | Integer PK | 主键 |
| user_id | Integer FK | 所属后台用户 |
| name | String(128) | 公众号名称 |
| app_id | String(64) | AppID，唯一 |
| app_secret_enc | Text | Fernet 加密后的 AppSecret |
| account_type | String(16) | subscription 或 service |
| original_id | String(64) | 原始 ID |
| access_token | Text | 当前 token，加密存储 |
| token_expires_at | DateTime | 过期时间 |
| enabled | Boolean | 是否启用 |
| last_error | Text | 最近一次错误摘要 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### wechat_materials

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | Integer PK | 主键 |
| account_id | Integer FK | 公众号账号 |
| user_id | Integer FK | 上传人 |
| media_id | String(128) | 微信永久素材 ID |
| media_type | String(16) | image、thumb、video、voice |
| usage | String(16) | cover、content、newspic |
| source_url | Text | 本地或原始 URL |
| wx_url | Text | uploadimg 返回的微信 URL |
| filename | String(255) | 原始文件名 |
| file_size | Integer | 字节数 |
| width | Integer | 图片宽度 |
| height | Integer | 图片高度 |
| status | String(16) | active、deleted |
| created_at | DateTime | 创建时间 |

### wechat_drafts

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | Integer PK | 本地草稿 ID |
| account_id | Integer FK | 公众号账号 |
| user_id | Integer FK | 创建人 |
| media_id | String(128) | 微信草稿 media_id |
| article_type | String(16) | news 或 newspic |
| title | String(128) | 首篇标题，便于列表展示 |
| digest | String(255) | 摘要 |
| article_count | Integer | 文章数或图片数 |
| status | String(16) | local、submitted、publishing、published、failed |
| payload_json | JSON | 提交微信前的完整快照 |
| source_note_ids | JSON | 来源内容库笔记 |
| wx_error_code | Integer | 微信错误码 |
| wx_error_message | Text | 微信错误信息 |
| published_url | Text | 发布后的文章 URL |
| published_at | DateTime | 发布时间 |
| deleted_at | DateTime | 软删除时间 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### wechat_draft_articles

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | Integer PK | 主键 |
| draft_id | Integer FK | 本地草稿 |
| sort_order | Integer | 文章顺序，从 0 开始 |
| title | String(128) | 标题 |
| author | String(64) | 作者 |
| digest | String(255) | 摘要 |
| content_html | Text | 清洗后正文 |
| thumb_media_id | String(128) | 封面素材 |
| content_source_url | Text | 原文链接 |
| need_open_comment | Boolean | 是否打开留言 |
| only_fans_can_comment | Boolean | 是否仅粉丝可留言 |
| image_media_ids | JSON | 小多图图片顺序 |

### wechat_publish_records

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | Integer PK | 主键 |
| draft_id | Integer FK | 本地草稿 |
| account_id | Integer FK | 公众号账号 |
| publish_id | String(128) | 微信发布任务 ID |
| status | String(16) | submitted、publishing、success、failed |
| article_url | Text | 发布结果 URL |
| wx_error_code | Integer | 错误码 |
| wx_error_message | Text | 错误信息 |
| created_at | DateTime | 创建时间 |
| updated_at | DateTime | 更新时间 |

### 与现有模型的关系

- `wechat_accounts.user_id` 关联 `users.id`，只允许账号所有者或管理员操作。
- `source_note_ids` 引用现有 `notes.id`，不建立外键，避免删除笔记时级联删除草稿。
- 草稿中的素材引用记录在 `payload_json` 与 `wechat_materials`，素材删除前按 `payload_json` 扫描引用。

## Draft Creation

### 图文草稿 news

提交流程：

1. 前端提交结构化草稿，不直接提交 HTML。
2. 服务端校验标题、封面、正文长度与文章数量。
3. 正文中的占位图片逐张上传为内容图，替换为微信 URL。
4. 封面图上传为永久素材，取得 `thumb_media_id`。
5. 组装 `draft/add` 请求并保存微信返回的 `media_id`。
6. 保存 `payload_json` 与文章快照，返回本地草稿详情。

请求结构：

```json
{
  "account_id": 1,
  "article_type": "news",
  "articles": [
    {
      "title": "标题",
      "author": "作者",
      "digest": "摘要",
      "content_html": "<p>正文</p><p><img src=\"{{image:0}}\" /></p>",
      "thumb_media_id": "cover_media_id",
      "content_source_url": "https://example.com",
      "need_open_comment": true,
      "only_fans_can_comment": false
    }
  ]
}
```

微信 payload：

```json
{
  "articles": [
    {
      "article_type": "news",
      "title": "标题",
      "author": "作者",
      "digest": "摘要",
      "content": "<p>正文</p><p><img src=\"https://mmbiz.qpic.cn/...\" /></p>",
      "content_source_url": "https://example.com",
      "thumb_media_id": "cover_media_id",
      "need_open_comment": 1,
      "only_fans_can_comment": 0
    }
  ]
}
```

设计要点：

- `content_html` 进入服务端后先经白名单清洗，移除 script、iframe、事件属性与外部样式。
- 图片占位使用 `{{image:N}}`，避免前端直接持有微信 URL。
- 已上传内容图按 `source_url` 哈希缓存，重复提交不重复上传。
- 多篇文章按 `sort_order` 排序，单次草稿限制 1 至 8 篇。
- 封面缺失时拒绝提交，避免微信返回难以定位的错误。

### 小多图草稿 newspic

小多图对应微信图片消息，核心字段为 `article_type=newspic` 与 `image_info.image_list`。

提交流程：

1. 前端提交标题、说明、图片顺序与本地素材 ID。
2. 服务端逐张上传为永久图片素材，取得 `media_id`。
3. 按顺序组装 `image_list`，数量限制 1 至 20。
4. 调用 `draft/add`，保存返回的草稿 `media_id`。
5. 列表与详情展示图片数量与缩略图顺序。

微信 payload：

```json
{
  "articles": [
    {
      "article_type": "newspic",
      "title": "标题",
      "content": "说明文字",
      "need_open_comment": 1,
      "only_fans_can_comment": 0,
      "image_info": {
        "image_list": [
          { "image_media_id": "media_id_1" },
          { "image_media_id": "media_id_2" }
        ]
      }
    }
  ]
}
```

设计要点：

- 图片列表使用稳定的前端 key 与 `sort_order`，拖动排序后重新提交完整顺序。
- 单张图片上传失败时保留其余成功结果，返回失败索引，前端只重试失败项。
- 同一素材重复使用直接复用 `wechat_materials.media_id`。
- 小多图与图文草稿分开创建，不在同一草稿中混排，避免微信侧类型限制。
- 发布小多图使用同一 `freepublish/submit` 入口，发布记录通过 `article_type` 区分。

### 从内容库导入

- 前端调用 `POST /api/wechat/drafts/from-notes`，传入 `note_ids`、`account_id`、目标类型与图片选择。
- 服务端读取笔记标题、正文与 `NoteAsset`，生成本地草稿快照。
- 图文模式默认使用第一张图片作为封面候选，正文图片进入内容图队列。
- 小多图模式按素材顺序填充图片列表，超过 20 张时截断并返回提示。
- 图片链接失效时返回 `skipped_assets`，前端提示后允许继续。

## Token Management

- 使用 `POST /cgi-bin/stable_token`，参数为 `grant_type=client_credential`、`appid`、`secret`。
- 数据库保存加密后的 token 与过期时间，默认提前 300 秒刷新。
- 刷新使用进程内 `threading.Lock` 与数据库行级更新，避免并发重复刷新。
- 微信返回 `40001` 或 `42001` 时强制刷新一次并重放原请求，最多重放一次。
- 失败时保留旧 token 到过期时间，避免短暂故障导致全部请求失败。
- 日志只记录 AppID 后四位，不记录 AppSecret 与完整 token。

## Publishing

```mermaid
sequenceDiagram
    participant UI as "管理后台"
    participant API as "FastAPI"
    participant WX as "微信 API"
    participant DB as "MySQL"
    UI->>API: POST /drafts/{id}/publish
    API->>DB: 校验草稿状态与重复发布
    API->>WX: freepublish/submit
    WX-->>API: publish_id
    API->>DB: 写入 publish_record
    API-->>UI: publish_id + status
    loop 轮询
        UI->>API: GET /publish-records?draft_id=
        API->>WX: freepublish/get
        WX-->>API: status + article_url
        API->>DB: 更新状态
    end
```

- 发布前要求草稿已提交微信并存在 `media_id`。
- 已存在成功发布记录的草稿拒绝重复提交。
- 发布状态 `publishing` 时不允许删除草稿。
- 失败记录保留原始错误码与错误信息，允许对同草稿重新发起发布。
- 发布轮询由前端按 3 秒间隔发起，后端带 5 秒缓存，避免频繁请求微信。

## Preview

- 预览需要目标微信用户的 `openid`，来源为粉丝列表或手动输入。
- 使用 `message/mass/preview` 发送 `mpnews` 预览，预览失败不改变草稿状态。
- 预览结果记录操作人、目标 openid 后四位与微信返回码。
- 未认证服务号或接口权限不足时，前端展示权限说明并隐藏预览入口。

## Content Pipeline

1. 前端使用结构化字段与图片占位，提交 JSON。
2. 服务端执行 HTML 清洗，只保留微信支持且安全的标签与内联样式。
3. 内容图通过 `media/uploadimg` 上传，返回微信 URL。
4. 占位替换完成后再次校验图片域名与数量。
5. 封面通过 `material/add_material` 上传，取得 `media_id`。
6. 提交草稿前执行字段长度与枚举校验。
7. 草稿快照保存到 `payload_json`，用于审计与重试。

## Error Handling

| 微信错误 | 场景 | 处理 |
| --- | --- | --- |
| 40001 | access_token 无效 | 刷新一次并重放 |
| 40007 | media_id 无效 | 提示重新上传素材 |
| 40164 | IP 未加白 | 提示配置公众号 IP 白名单 |
| 42001 | access_token 过期 | 同 40001 |
| 45009 | 接口频率限制 | 指数退避，最多 3 次 |
| 48001 | 接口未授权 | 提示账号类型或权限不足 |
| 45002 | 内容长度超限 | 定位字段并提示上限 |
| 45003 | 标题长度超限 | 定位文章并提示上限 |
| 45004 | 摘要长度超限 | 定位文章并提示上限 |
| 45005 | 原文链接非法 | 校验 URL 后重试 |
| 45028 | 素材数量超限 | 提示清理素材库 |
| 系统错误 | -1 | 记录请求摘要，允许重试 |

- 所有错误响应包含 `code`、`message`、`action` 与 `retryable`。
- 请求日志记录接口名、账号 ID、耗时、错误码与请求 ID，敏感字段脱敏。
- 发布与删除操作写入审计日志，保留操作人与对象 ID。

## Security

- AppSecret 与 access_token 使用现有 `FERNET_KEY` 加密后入库。
- 接口响应永不返回 AppSecret 与完整 token。
- 回调接口校验 `signature` 与 `msg_signature`，安全模式使用 EncodingAESKey 解密。
- 回调消息按 `MsgId` 去重，处理幂等。
- 上传文件校验扩展名、MIME、大小与图片实际解码结果。
- HTML 清洗移除脚本、事件属性与不受信任的 iframe。
- 账号操作校验 `user_id` 与管理员角色，禁止跨账号访问。

## Correctness Properties

1. 同一账号在任意时刻只有一个有效的 token 刷新流程。
2. 同一草稿的重复提交不会产生多条成功发布记录。
3. 图片顺序在保存、提交、重新编辑后保持一致。
4. 小多图图片数量始终在 1 至 20 之间。
5. 图文草稿的封面始终存在且为有效 `media_id`。
6. 草稿快照与提交到微信的 payload 一致。
7. 回调消息按 `MsgId` 只处理一次。
8. 删除素材前能够列出引用该素材的草稿数量。

## Test Strategy

### Unit tests

- `WechatClient` 使用 mock transport，覆盖超时、5xx、errcode 与重试。
- `TokenService` 覆盖并发刷新、提前过期、40001 重放。
- `DraftService` 覆盖 news 与 newspic 的字段校验、图片顺序、数量边界。
- `content.py` 覆盖 HTML 清洗与占位替换。
- `errors.py` 覆盖错误码映射与 `retryable`。

### Contract tests

- 使用录制的微信响应样本验证请求结构与解析逻辑。
- 验证 `draft/add`、`draft/update`、`draft/get`、`freepublish/submit` 的 payload。
- 验证小多图 `image_info.image_list` 顺序。

### Integration tests

- 使用测试公众号完成素材上传、草稿创建、预览、删除。
- 验证内容图上传后正文 URL 可访问。
- 验证发布状态从 `publishing` 到 `success` 的轮询。
- 验证回调签名、AES 解密与重复消息去重。

### Frontend tests

- 小多图添加、删除、拖动排序与数量限制。
- 图文草稿多文章切换与字段校验。
- 发布状态轮询与失败重试。
- 素材选择器与内容库导入。

## Implementation Plan

1. 数据模型与迁移：账号、素材、草稿、文章、发布记录。
2. `WechatClient`、`TokenService`、错误映射。
3. 账号管理接口与前端页面。
4. 素材上传与素材库。
5. 图文草稿创建、更新、列表、删除。
6. 小多图草稿创建与排序。
7. 内容库导入与图片管线。
8. 预览、发布、发布记录。
9. 回调、菜单、自动回复、粉丝同步。
10. 审计、权限、错误提示与端到端验证。

## Implementation Status (2026-10-23)

已完成：

- `wechat_accounts`、`wechat_materials`、`wechat_drafts`、`wechat_draft_articles`、`wechat_publish_records` 五张表，启动时 `create_all(checkfirst=True)` 补建。
- `WechatClient`、stable_token 缓存与强制刷新、错误码映射、素材上传（封面/正文/小多图）、图文与小多图草稿、预览、发布、发布记录刷新。
- 内容库导入：按笔记读取 `NoteAsset`，封面走永久素材，正文图走 `media/uploadimg`，小多图逐张上传并保持顺序；素材按 `source_url + usage` 复用。
- 后端路由 `/api/wechat/*`：账号、素材、草稿、从内容库生成、预览、发布、发布记录。
- 前端页面 `/wechat/accounts`、`/wechat/drafts`、`/wechat/drafts/:draftId`，菜单入口与账号/草稿/编辑器/素材选择/上传/预览/发布操作。

待补：

- Requirement 7.3 草稿复制、Requirement 3.1 合集设置。
- Requirement 8 自定义菜单、回调、自动回复、粉丝事件（表与路由均未建）。
- Requirement 9.3 发布/删除审计字段与操作日志联动。
- Requirement 10.3 频率限制指数退避、10.5 超时后的“结果未知”状态。

## References

- [微信公众平台草稿接口文档](https://developers.weixin.qq.com/doc/offiaccount/Draft_Box/Add_draft.html)
- [微信公众平台发布接口文档](https://developers.weixin.qq.com/doc/offiaccount/Publish/Publish.html)
- [微信公众平台素材接口文档](https://developers.weixin.qq.com/doc/offiaccount/Asset_Management/New_temporary_materials.html)
- `xhs/backend/app/api/notes.py` - 现有内容库与素材接口
- `xhs/backend/app/models/note.py` - Note 与 NoteAsset 模型
- `xhs/backend/app/core/security.py` - 密码与加密工具
- `xhs/backend/app/main.py#L141` - 前端静态资源托管
- `xhs/frontend/src/pages/platforms/xhs/library-page.tsx` - 内容库素材选择来源
- `/tmp/opencode/wxapp/app-b5vwlh6eky69` - 参考实现，仅用于接口与交互对照
