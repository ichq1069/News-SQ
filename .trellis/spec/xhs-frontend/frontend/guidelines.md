# XHS 前端开发细则

## 技术栈

- React + TypeScript + Vite。
- UI 以 Ant Design 为主，页面内复用现有布局与表单模式。
- 请求集中在 `src/lib/api.ts`，基于统一 http 客户端；不要在新页面里另建 axios 实例。
- 路由集中在 `src/app/router.tsx`。
- 类型集中在 `src/types/index.ts`，接口返回值必须有明确类型。

## 目录约定

- `src/pages/wechat/`：公众号、小程序、通知、草稿、二维码等管理页。
- `src/pages/platforms/xhs/`：小红书内容库、采集、对标等页面。
- `src/components/wechat/`：小程序页面编辑器块、媒体选择器、链接选择器。
- `src/lib/media.ts`：图片/视频缩略图 URL 生成，宽度统一在这里控制。

## 微信小程序编辑器

- 块类型与默认 props 在 `src/components/wechat/mini-page-blocks.ts`，新增块必须同时更新类型、默认值、编辑器面板和渲染模板。
- 广告块只选非 rewarded 广告位；激励视频广告位由解锁流程使用。
- 跳转链接支持 `album:` 与 `note:` 前缀，解析/构建逻辑在 `mini-page-link-field.tsx`，小程序端对应 `xhs/miniprogram/utils/diy-page.js`。
- 编辑器保存的配置必须能被小程序端 `normalizeComponent` 安全降级，缺少必填项时返回 null。

## 内容库媒体封面

- 视频库卡片用 `<img>` 展示封面，卡片内不放 `<video>`；封面顺序为笔记 `cover_url` → 首个图片资产 → `raw_json.cover_url` → `/api/notes/assets/video-thumb` 抽帧 → 「暂无封面」占位。
- 图片与抽帧地址统一走 `src/lib/media.ts` 的 `thumbMediaUrl` / `videoThumbMediaUrl`，宽度取 `thumbWidth("cover")`，并带 `loading="lazy"`、`referrerPolicy="no-referrer"`。
- `asset_urls[0]` 可能是视频地址；命中 `.mp4/.m3u8/.mov/.webm/.flv/.mkv` 时跳过图片缩略图直接抽帧，避免服务端拉取整个视频。
- 回退用候选数组加失败计数，每个地址最多尝试一次；抽帧也失败后渲染占位，不再重试同一地址。
- 卡片根节点保留 `data-ds-key` 与点击/Shift 区间选/框选逻辑；封面 `<img>` 设 `draggable={false}`，防止原生拖拽吞掉 `mousemove`。

## 时间展示

- 所有用户可见时间统一走 `src/lib/datetime.ts`，默认展示北京时间（`Asia/Shanghai`）。
- 后端常见的无时区标记 `datetime` 按北京时间解释；带 `Z` 或偏移的时间先转北京时间再格式化。
- 日维度分组、今日判断、日期筛选统一用工具函数，不在页面里手写 `toLocaleString`、`toISOString().slice` 或本地时区推算。

## 请求与错误

- 新接口先加 `types/index.ts` 类型，再在 `lib/api.ts` 增加函数。
- 列表页要处理空数据、加载态和接口失败；失败提示用现有消息组件。
- 不在前端硬编码后端域名；开发环境由 Vite 代理 `/api`。

## 验证与构建

```bash
# 本地类型检查，必须在 frontend 目录内执行
cd /workspace/xhs/frontend && npx tsc --noEmit
```

```bash
# 服务器构建
ssh -i /tmp/opencode/vm_key -4 -p 22590 root@161.97.156.14 \
  "cd /opt/xhs/frontend && npm run build"
```

构建后重启 `xhs-all-in-one`，确认首页与 `/health` 均正常。

## 禁止事项

- 不提交 `dist/`、`node_modules/` 或本地环境文件。
- 不在组件里写死生产密钥、AppSecret 或私有 token。
- 不绕过类型检查用 `any` 掩盖接口字段缺失；先补类型。

## 公开页面

- 无需登录的页面放在 `ProtectedRoute` 之外，典型例子是 `/wechat/guide`；页面内使用原生 `fetch` 调公开接口，避免带登录态。
- 移动端优先页面用 `max-width` 居中与 `word-break: break-word` 防止横向滚动，并用 `prefers-color-scheme` 适配深色模式。

