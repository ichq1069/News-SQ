# STB 前端（view）

STB 的站点与管理后台前端，基于 Vue 3 + Vite + Naive UI + UnoCSS，由 SoybeanAdmin 模板改造，构建产物写入 `server/public` 由后端直接托管。

## 结构

```
view/src/
├── main.ts               # 应用入口
├── App.vue               # 根组件
├── router/               # 路由与守卫（含权限）
├── store/ / stores/      # Pinia 状态
├── service/              # API 封装（service/api/*）
├── views/                # 页面：home / gallery / album / my / admin / docs / login
├── layouts/              # 布局壳
├── components/           # 通用组件（上传、分页、预览等）
├── hooks/                # 组合式函数
├── locales/              # i18n
├── theme/ / styles/      # 主题与样式
├── constants/ / enum/    # 常量与枚举
└── utils/                # 工具
```

## 关键文件

| 文件 | 目的 |
|------|------|
| `src/main.ts` | 挂载 Vue 应用、插件与全局样式 |
| `src/router/` | 路由表、登录守卫、角色控制 |
| `src/service/api/` | 按域封装后端接口 |
| `src/views/` | 页面实现（用户端与管理端） |
| `src/version.js` | 构建版本串，用于线上版本核对 |
| `vite.config.*` | 开发代理 `/api` 到 `:25519`，`allowedHosts` 配置 |

## 依赖

**本模块依赖**

- `vue` / `vue-router` / `pinia` — 运行时与状态
- `naive-ui` / `ant-design-vue` — UI 组件
- `@sa/*` — SoybeanAdmin 提供的 axios、hooks、materials
- `echarts` — 统计图表
- `vue-waterfall-plugin-next` — 瀑布流相册
- `vue-draggable-plus` — 拖拽排序

**依赖本模块的**

- `server` 通过 `public/` 托管构建产物
- `remote-deploy.sh` 在部署前执行构建并打包 `server/public`

## 开发与构建

```bash
cd view
pnpm dev          # 开发服务器，/api 代理到后端
pnpm build        # 生产构建，输出到 server/public
pnpm typecheck    # vue-tsc 类型检查
pnpm lint         # ESLint 修复
```
