# 前端 UI 重写（Soybean Admin 底座）

Feature Name: ui-rewrite-soybean
Updated: 2026-10-10

## Description

用 Soybean Admin（Vue 3 + TypeScript + Naive UI + UnoCSS + Vite）重建 `view/` 应用：后台 11 页、前台与个人 13 页全部按统一设计语言重写，分享页 `UserPublicAlbumDetail` 原样保留，后端 170+ API 与数据库零改动，完成后一次性切换上线。

选型依据（2026-10 全网调研）：Soybean Admin（github.com/soybeanjs/soybean-admin，约 14k stars）是 Vue3 生态公认颜值最高的后台模板，Naive UI + UnoCSS + 多主题/暗色模式；工程上与现有 Vite 6 + Pinia 栈同源。

## Architecture

```mermaid
graph TB
    subgraph 新前端["view-next/（新前端，Soybean 底座）"]
        L["layouts 布局壳<br/>侧边导航/顶栏/标签页/暗色切换"]
        R["router 静态路由 + 守卫<br/>token/redirect 语义不变"]
        S["stores（TS 化复用）<br/>axios/user/formatDate/fingerprint..."]
        A["views/admin 11 页<br/>Naive UI 重写"]
        F["views 前台 13 页<br/>Naive UI + UnoCSS"]
        P["share UserPublicAlbumDetail<br/>原样搬入"]
    end
    S -->|"Authorization: Bearer stb token"| API["后端 /api/*（零改动）"]
    A --> S
    F --> S
    P --> S
    L --> R
```

```mermaid
graph LR
    subgraph 切换流程
        D["view-next/ 分批开发"] --> C["功能对照验收 + E2E 冒烟"]
        C --> X["目录交换：view-next 替换 view"]
        X --> B["vite build → server/public"]
        B --> DP["remote-deploy.sh 发布（零改动）"]
    end
```

## Components and Interfaces

### 底座与工程

| 项 | 决策 |
|---|---|
| 底座引入 | 以 Soybean Admin 最新稳定版模板为骨架重建 `view-next/`，迁移既有业务 stores 与路由语义 |
| 开发目录 | `view-next/` 与 `view/` 同仓并存；部署 tar 只打包 `view/`，线上不受开发期影响；验收后目录名交换 |
| 语言 | 新代码 TypeScript（Soybean 原生），既有 JS stores 转 TS 时保持导出签名不变 |
| 主题 | 沿用现有品牌主色，通过 Soybean 主题变量（primaryColor 等）配置，新旧过渡自然 |
| vite 配置 | 沿用现有 `proxy`（/api、/uploads → 25519）、`alias @`、`allowedHosts`、`dev --port 25518`、build 输出 `server/public`、`APP_VERSION` 注入 |
| 依赖 | 增：naive-ui、unocss、soybean 依赖集；删（切换时）：ant-design-vue、element-plus、@ant-design/icons-vue；保留：echarts、markdown-it、clipboard、vue-waterfall-plugin-next、qs、pinia-plugin-persistedstate |
| 鉴权 | 沿用 localStorage `stb` 键结构与 axios 拦截器（401 清理 + 回跳）；路由守卫保持 admin 角色判断与 `redirect` 参数语义 |

### 页面迁移清单（24 页）

**后台（11，Naive UI 重写）**：Dashboard、Users、Images、Albums、StorageGroups、Config、Logs、Links、InviteCodes、Agents、AiChat
**前台与个人（13，统一设计语言）**：Login、Register、ResetPassword、Home、Gallery、Feed、My、Settings、Docs、Not、AlbumManage、UserPage、404/异常页
**保留原样（1）**：UserPublicAlbumDetail（路由 `/a/:code`、`/user/:userId/album/:albumId`），连同其依赖组件（MediaCell、GalleryLightbox、瀑布流）原样搬入

**组件映射**：`a-*`（Ant Design Vue）/ `el-*`（Element Plus）→ Naive UI 对应组件（n-data-table、n-modal、n-form、n-message、n-tag、n-select…）；图标由 `@ant-design/icons-vue` 换 Iconify/naive icons。

### 分期（一次性切换）

1. **M1 骨架**：Soybean 底座落位 `view-next/`、stores TS 化、路由守卫、代理与构建链路、分享页挂载 → `vite build` 产出 `server/public` 可跑
2. **M2 后台**：11 个后台页按 API 对照逐页重写（Logs/Links 含最新时间列与定时计划编辑）
3. **M3 前台**：13 个前台页重写（登录注册回跳、瀑布图库、动态流、我的/设置、文档、相册管理、用户主页）
4. **M4 切换**：功能对照清单全过 → E2E 冒烟 → 目录交换 → build → 部署 → 线上验收

## Data Models

无新数据模型。前端状态沿用现有 stores：

- `stores/axios.js → ts`：axios 实例 + 请求/响应拦截（token 注入、401 清理、`stb` 键）
- `stores/user.ts`：登录态、角色、`user._id`
- 其余 `formatDate/fingerprint/url/breakpoints/imageFallback/getIp` 保持导出签名转换

## Correctness Properties

1. 每个重写页面的网络请求集合与旧页面一致（同端点、同方法、同关键参数）
2. 登录态、401 处理、admin 守卫、`redirect` 回跳语义与迁移前一致
3. 分享页两条路由渲染的 DOM 与迁移前一致（组件与样式文件未改）
4. `vite build` 产出位于 `server/public` 且 bundle 含 `APP_VERSION`；`remote-deploy.sh` 与 tar 清单零改动
5. 后端 `server/` 与数据库在迁移期间零改动；108 条集成测试保持全绿

## Error Handling

| 场景 | 处理 |
|---|---|
| 接口错误 | Naive UI `message.error` 展示后端返回的中文 `error` 字段（沿用现有提示文案） |
| 401/token 失效 | axios 拦截器清理 `stb` 并跳转登录（与旧前端一致） |
| 页面数据为空 | 空状态组件展示，操作按钮保持可用 |
| 迁移期线上故障 | 新前端开发期线上仍跑旧 `view/`，切换以 git 分支 + 目录交换回滚 |

## Test Strategy

1. **API 层回归**：现有 `/tmp/mongo-test/test.mjs` 108 用例（后端契约）保持全绿，无需修改
2. **构建验收**：`view-next` `vite build` 成功、产物路径与版本串校验
3. **功能对照清单**：24 页逐页列出「页面 → 操作 → API → 预期」核对表，开发完一页勾一页
4. **E2E 冒烟**（Playwright）：登录/回跳、后台核心页打开、图片管理操作、链接库收集与计划、分享页渲染对比
5. **切换验收**：一次性切换后按 M4 清单线上冒烟（bundle 特征串、登录、后台、前台、分享页）

## References

[^1]: `/workspace/.monkeycode/specs/ui-rewrite-soybean/requirements.md` - 需求文档
[^2]: https://github.com/soybeanjs/soybean-admin - Soybean Admin 官方模板
[^3]: `/workspace/view/src/router/index.js` - 现有路由与守卫语义
[^4]: `/workspace/view/src/stores/axios.js` - axios 拦截器与 token 键 `stb`
[^5]: `/workspace/view/vite.config.js` - 代理/别名/allowedHosts 配置基线
[^6]: `/workspace/view/src/views/UserPublicAlbumDetail.vue` - 保留的分享页（2107 行）
