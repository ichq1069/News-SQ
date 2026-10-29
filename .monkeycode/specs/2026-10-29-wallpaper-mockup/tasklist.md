# Task List - wallpaper-mockup

## 阶段一：Web 独立页

- [x1] 引擎 `view/src/utils/mockup/engine.js`：DEVICES/MODES/默认配置/render/取色
- [x2] 锁屏元素渲染：日期（cn/lunar/en）、时间五种字形、小组件 0-5、通知条、运营商、设备名、景深前景
- [x3] 页面 `views/mockup/index.vue`：左设备模式模板 / 中预览导出 / 右参数 Tabs
- [x4] 路由与菜单：gen-route、FRONT_ROUTE_KEYS、FRONT_MENU_KEYS、front-layout menuItems、menuVisibility
- [x5] 模板本地持久化（保存/应用/删除/导入/导出）
- [x6] typecheck + build 通过，部署 dist，commit + push

## 阶段二：相册内页入口

- [x7] GalleryLightbox 顶栏「生成样机」按钮，带 `?wallpaper=` 跳转
- [x8] mockup 页支持 query 加载壁纸（跨域失败走 display 代理）
- [x9] 部署 + commit + push

## 阶段三：小程序专属页

- [x10] 引擎移植 `miniprogram/utils/mockup-engine.js`（CommonJS）
- [x11] 页面 `pages/mockup/*`：canvas 2d 渲染、参数面板、导出到相册
- [x12] app.json 注册 + 入口（相册页/我的页）
- [x13] 上传小程序 + commit + push

## 验收

- [ ] 三机型 × 五模式构图正确，导出与预览一致
- [ ] 农历/英文日期、五种时间字形、0/5 小组件边界
- [ ] 批量导出、模板导入导出、跨域提示
- [ ] 相册入口直达、小程序真机保存相册
