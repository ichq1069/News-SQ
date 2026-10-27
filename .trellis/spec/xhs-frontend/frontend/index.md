# XHS 前端规范入口

适用路径：`xhs/frontend/`。React + TypeScript + Vite，管理端与小程序配置页共用一套 API 层。

## Pre-Development Checklist

1. 页面放 `src/pages/`，可复用组件放 `src/components/`，请求放 `src/lib/api.ts`，类型放 `src/types/index.ts`。
2. 新增接口先加类型，再加 API 函数，最后接页面；不要页面内直接拼 axios。
3. 微信相关页面在 `src/pages/wechat/`，小程序 DIY 编辑器在 `src/pages/wechat/mini-page-editor-page.tsx`。
4. 图片/视频缩略图统一走 `src/lib/media.ts` 的 `thumbMediaUrl` / `videoThumbMediaUrl`。
5. 涉及上传、广告位、通知来源时，同时核对后端返回字段是否已在 `types/index.ts` 声明。

## Quality Check

```bash
cd /workspace/xhs/frontend && npx tsc --noEmit
```

生产构建在服务器执行，见 `guidelines.md`。

## 细则

- [guidelines.md](./guidelines.md)
