# XHS 前端（xhs/frontend）

内容中台的 React 工作台，覆盖小红书、微博、抖音三个平台页面，以及内容库、素材库、草稿、发布、任务、设置等通用页面。

## 结构

```
xhs/frontend/src/
├── main.tsx            # 入口
├── app/
│   ├── router.tsx      # 路由表
│   └── providers.tsx   # 全局 Provider
├── pages/
│   ├── login/
│   ├── platforms/
│   │   ├── xhs/        # 小红书工作台（采集/内容库/草稿/发布/监控等）
│   │   ├── weibo/      # 微博采集与发布
│   │   ├── douyin/     # 抖音账号/采集/分析
│   │   └── hub/        # 素材库聚合
│   ├── tasks/ logs/ models/ settings/ platform-select/
├── components/         # 通用组件
├── hooks/              # 组合式逻辑
├── lib/api.ts          # API 客户端封装
├── types/              # 类型定义
└── global.css
```

## 关键文件

| 文件 | 目的 |
|------|------|
| `src/lib/api.ts` | 统一请求封装与鉴权头 |
| `src/lib/platforms.ts` | 平台元数据与路由映射 |
| `src/app/router.tsx` | 页面路由 |
| `src/pages/platforms/xhs/library-page.tsx` | 内容库 |
| `src/pages/platforms/xhs/crawler-page.tsx` | 搜索/采集 |
| `src/pages/platforms/xhs/drafts-page.tsx` | 草稿工坊 |
| `src/pages/platforms/xhs/publish-page.tsx` | 发布中心 |
| `src/pages/platforms/hub/hub-page.tsx` | 素材库 |

## 依赖

**本模块依赖**

- `react` / `react-dom` / `react-router-dom` — 运行时与路由
- `antd` / `lucide-react` — UI 与图标
- `axios` — HTTP
- `recharts` — 图表
- `@dnd-kit/*` — 拖拽排序
- `zod` — 参数校验
- `keepalive-for-react` — 页面缓存

**依赖本模块的**

- XHS 后端全部业务接口

## 开发与构建

```bash
cd xhs/frontend
npm run dev       # Vite 开发服务器，/api 代理到 :8000（仓库默认配置）
npm run build     # tsc + vite build，产物 dist/
npm run preview
```

生产环境由 Nginx 托管 `dist/`，API 反代到 `127.0.0.1:18000`。本地若后端跑在 18000，需同步修改 `vite.config.ts` 的代理目标。
