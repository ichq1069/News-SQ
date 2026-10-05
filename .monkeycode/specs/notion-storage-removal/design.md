# Notion 文件存储移除

Feature Name: notion-storage-removal
Updated: 2026-10-05

## Description

删除存储源类型 `notion` 的文件存储能力（Notion File Upload 四步流程、`/api/notion-files` 稳定链接 Resolver、NotionStoredFile 映射、Notion 数据库回填导入），同时完整保留元数据同步能力（autoPush、自动建列、单条/批量同步、NotionSync 记录）。配置中遗留的 notion 存储源按下线态处置：列表标记、禁止设默认、上传回退本地、可删除。

## Architecture

```mermaid
flowchart LR
    subgraph Removed["移除"]
        U[上传 case notion] --> FU[File Upload 四步]
        FU --> NSF[NotionStoredFile 记录]
        R[/api/notion-files Resolver] --> C[临时 URL 缓存]
        BF[回填导入 notin 数据库]
    end
    subgraph Kept["保留"]
        AP[autoPush 元数据推送] --> DB[(Notion Database)]
        AC[ensureDatabaseColumns 自动建列] --> DB
        SM[单条/批量同步与 NotionSync] --> DB
    end
    UP[图片上传] --> LF[local 回退] --> FS[本地磁盘]
```

## Components and Interfaces

### 后端挂载点与处置

| 位置 | 内容 | 处置 |
|------|------|------|
| `server/src/services/notion.js` L317-L538 | `FILE_PROPERTY`、`fileUrlCache`、`invalidateNotionFileCache`、`uploadFileToNotion`、`getNotionFileTarget`、`removeNotionStoredFile` | 删除 |
| `server/src/services/notion.js` 其余导出 | `buildProperties`、`pushImage`、`autoPush`、`ensureDatabaseColumns`、`checkConnection`、`getDatabaseSchema`、`deleteNotionPage`、`queryNotionDatabase`、`queryPageBlocks` | 保留（元数据同步） |
| `server/src/routes/images.js` L84-L94 | `GET /notion-files/:token` Resolver 路由 | 删除（express 自然 404） |
| `server/src/routes/images.js` L318-L328 | 上传分支 `case 'notion'` | 删除，storage 类型判定处将 `notion` 归入本地存储 |
| `server/src/routes/images.js` L700-L702 | `NotionStoredFile.findOneAndUpdate` 写入 | 删除 |
| `server/src/routes/admin.js` | 回填导入接口（`queryNotionDatabase` 扫描创建 `type:'notion'` 图片与 NotionStoredFile） | 删除 |
| `server/src/routes/admin.js` L849 | `SOURCE_TYPES` 含 `notion` | 移除 `notion` |
| `server/src/models/Config.js` L165/L175/L191 | storage type 枚举与 notion 配置 schema | 枚举移除 `notion`；Mixed 配置字段保留（同步仍用 token/databaseId） |
| `server/src/models/NotionStoredFile.js` | 映射模型 | 删除文件（实现阶段经用户确认后执行） |

### 遗留 notion 存储源处置

1. 存储源列表接口与管理页识别 `type === 'notion'`，附加 `deprecated: true` 标记
2. 前端 Config.vue 渲染「已下线」标签，禁止选为默认，表单仅保留删除操作
3. 上传目标解析（`server/src/routes/images.js` 存储选择处）：命中 notion 源时改用 local 路径，并在上传响应中返回 `storageFallback: 'local'` 提示
4. 删除接口对 notion 源执行常规删除，无需特殊分支

### 前端清理

| 位置 | 处置 |
|------|------|
| `view/src/views/admin/Config.vue` L448 附近 | 删除 notion 存储源表单、File Upload 连接测试文案 |
| `view/src/views/admin/Config.vue` notion-guide 自动建列面板 | 保留（属元数据同步） |
| `view/src/views/admin/Images.vue` | 存储类型展示集合移除 `notion` |
| `view/src/stores/formatDate.js` `imageStoreType` | 移除 `notion` 枚举项 |
| `view/src/stores/url.js` | 保留（短链与 resolveImageUrl 与本特性无关） |

## Data Models

- `Image.type` 枚举值 `notion` 的存量记录不再被读取路径特殊处理，按普通记录展示且对外链接失效
- `NotionStoredFile` 模型删除后，映射数据留存于数据库中不再被访问
- `NotionSync`、`Config.storage.sources[].{token,databaseId}` 结构保持不变

## Correctness Properties

1. 移除后全库搜索 `uploadFileToNotion`、`notion-files`、`NotionStoredFile` 仅出现在迁移说明中，运行代码无引用
2. `grep -r "'notion'" server/src` 仅命中元数据同步相关分支（如 Image.type 历史数据兼容判断）与下线处置分支
3. 元数据同步集成测试（既有 25 项）在移除后全部通过
4. 上传接口在默认源为 notion 遗留源时仍返回 200 且 `storageFallback` 提示存在

## Error Handling

- 遗留 notion 源上传回退失败时按 local 存储既有错误路径处理
- 存量 notion 图片访问：resolver 路由已删，返回 404，前端图片卡片按既有失效图逻辑展示
- 同步功能调用 Notion API 失败时保持既有 429 退避与错误上报行为

## Test Strategy

1. 单元/集成：运行既有 notion 同步 25 项测试（`/tmp/opencode/test_notion_storage.sh` 中同步相关项调整后运行）
2. 回归：本地上传 local 源成功、切默认源为遗留 notion 源后上传成功且响应含回退提示
3. 404 验证：`GET /api/notion-files/anything` 返回 404
4. 静态：`pnpm build` 通过；前端配置页不再出现 notion 表单
5. 同步冒烟：上传图片后 NotionSync 产生记录、元数据行推送成功

## References

[^1]: `.monkeycode/specs/notion-storage-source/requirements.md` - 原文件存储设计（对照移除范围）
[^2]: `server/src/services/notion.js` - 共享服务，同步与文件存储混存
[^3]: `.monkeycode/specs/notion-image-sync/` - 元数据同步既有规格（保留基线）
