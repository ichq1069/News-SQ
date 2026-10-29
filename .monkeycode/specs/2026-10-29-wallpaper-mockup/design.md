# 壁纸样机生成器 (Wallpaper Mockup Studio)

Feature Name: wallpaper-mockup
Updated: 2026-10-29

## Description

把用户壁纸套入设备样机边框并叠加锁屏元素，导出分享图。参考 mjcn.club/app 的能力清单（机型、模式、壁纸处理、锁屏元素、导出、模板），按三阶段交付：Web 独立页 → 相册大图入口 → 小程序专属页。

设备边框本期用 Canvas 代码绘制（圆角矩形 + 中框 + 灵动岛 + 侧键），配置结构预留 `frameImage` 字段供后续替换实拍底图。

## Architecture

```mermaid
flowchart LR
  subgraph Web
    A["/mockup 页面<br/>views/mockup/index.vue"] --> E["渲染引擎<br/>utils/mockup/engine.js"]
    B["GalleryLightbox<br/>生成样机按钮"] -->|"?wallpaper=<url>"| A
  end
  subgraph MiniApp
    C["pages/mockup/index"] --> F["engine 移植版<br/>utils/mockup-engine.js"]
  end
  E --> G[(Canvas 2D)]
  F --> G2[(wx canvas 2d)]
  E --> H["toBlob 导出 / 批量下载"]
  F --> I["canvasToTempFilePath → 系统相册"]
```

两端共用同一份配置结构（`MockupConfig`），引擎为纯函数：`render(ctx, config, assets, size)`，唯一平台差异点（离屏画布创建、图片解码）通过 `deps` 注入。

## Components and Interfaces

### `view/src/utils/mockup/engine.js`

| 导出 | 说明 |
|---|---|
| `DEVICES` | 机型表：`{ key, label, w, h, radius, bezel, island, buttons, frameImage? }`，坐标全部用相对比例，画布按设备宽高比生成 |
| `MODES` | `lock / home / chat / redpacket / bare` |
| `TIME_STYLES` | `regular / broken / multiline / rainbow / glass` |
| `DATE_STYLES` | `cn / lunar / en` |
| `DEFAULT_CONFIG` | MockupConfig 默认值 |
| `render(ctx, config, assets, size, deps)` | 主渲染：背景 → 壁纸 → 屏幕内容（按 mode）→ 景深前景 → 设备边框 |
| `sampleColor(canvas|ctx, image)` | 主色采样（量化取占比最高色） |

### `MockupConfig`

```js
{
  device: 'iphone', mode: 'lock',
  wallpaper: { fit: 'cover'|'contain', scale: 1, offsetX: 0, offsetY: 0 },
  background: { blur: true, blurRadius: 40, color: '#0b0d12',
                overlay: { enabled: false, color: '#000000', opacity: 0.35 } },
  colors: { auto: false, system: '#ffffff', custom: '#ffffff' },
  lock: {
    showDate: true, dateStyle: 'cn',           // cn / lunar / en
    dateText: '',                               // 非空则覆盖自动日期
    time: { text: '', bold: true, padZero: true, style: 'regular' },
    widgets: [{ text: '今天也要加油' }],        // 0-5 个
    notify: { enabled: false, app: '微信', title: '新消息', body: '在吗' },
    carrier: '中国移动', deviceName: 'iPhone',
    foreground: null                            // 景深前景图 HTMLImageElement
  },
  export: { scale: 1, name: 'mockup' }
}
```

### 页面结构（`views/mockup/index.vue`）

- 左栏：设备选择、模式选择、模板列表（保存/应用/删除/导入/导出 JSON）
- 中栏：Canvas 预览（按容器自适应缩放）+ 导出倍率 + 导出 PNG + 批量（多选相册图逐张下载）
- 右栏（a-tabs）：
  - 壁纸：本地上传 / 从相册选图（`/my` 图片列表复用简版选择器）、fit、缩放与偏移、背景模糊、蒙层、自动取色
  - 锁屏：日期显示与格式、时间文本与字形、小组件（0-5）、通知条、运营商、设备名、景深前景
  - 背景：纯色、模糊开关、蒙层色与不透明度

### 路由与菜单

- 新增 `views/mockup/index.vue` → `pnpm gen-route` 生成 `elegant/routes.ts` 条目（`layout.base$view.mockup`）
- `router/routes/index.ts`：`FRONT_ROUTE_KEYS` 加 `mockup`（切到 front 布局），customRoutes 不需要（默认 `/mockup`）
- `store/modules/route/index.ts`：`FRONT_MENU_KEYS` 加 `mockup`（后台侧栏隐藏）
- `layouts/front-layout/index.vue`：`menuItems` 加 `{ name: 'mockup', title: '样机工坊', url: '/mockup', icon: 'mdi:cellphone' }`
- `stores/user.ts`：`menuVisibility` 加 `mockup: true`
- `GalleryLightbox.vue` 顶栏加「生成样机」按钮 → `router.push('/mockup?wallpaper=' + encodeURIComponent(currentSrc))`；页面 `onMounted` 读 query 加载壁纸

### 小程序页（阶段三）

- `miniprogram/pages/mockup/index.{js,json,wxml,wxss}`，app.json 注册
- 引擎移植为 CommonJS `miniprogram/utils/mockup-engine.js`（复制 engine.js 并改导出方式）
- 入口：相册页（albums）功能区按钮 + 「我的」页服务入口
- 图片来源：`wx.chooseMedia` 本地上传 / 相册图片 `wx.getImageInfo`；导出 `wx.canvasToTempFilePath` → `wx.saveImageToPhotosAlbum`

## Data Models

- **模板（本地）**：`localStorage['mockup.templates']` → `Array<{ id, name, createdAt, config: MockupConfig }>`；导入导出为同结构 JSON 文件。
- **引擎资产**：`assets = { wallpaper?: HTMLImageElement, foreground?: HTMLImageElement }`，加载失败不进入渲染，由页面提示。

## Correctness Properties

1. 画布尺寸 = 设备宽高比（`DEVICES[d].w/h`），导出分辨率 = 预览尺寸 × `export.scale`，构图一致。
2. 壁纸绘制严格裁剪在屏幕圆角路径内；背景模糊/蒙层只影响屏幕外区域与整体氛围，通过图层顺序保证：背景 → 壁纸 → 屏幕内容 → 景深前景 → 边框。
3. 景深前景绘制在时间层之上、边框之下，保证壁纸遮挡时间。
4. 自动取色关闭时颜色取 `colors.system`，手动改色取 `colors.custom`，开启自动取色后覆盖两者为采样值。
5. 农历日期经 `Intl` chinese calendar 计算，环境不支持时回退国历格式并提示。

## Error Handling

| 场景 | 处理 |
|---|---|
| 壁纸加载失败（CORS/404） | 先试 `crossOrigin='anonymous'`，失败回退 `/api/images/display?url=` 同源代理，仍失败则提示并保留当前画布 |
| 画布被污染无法导出 | `toBlob` 抛异常时提示「图片跨域限制，请改用本地上传」 |
| 批量下载中单张失败 | 记录失败序号，继续后续张，结束时汇总提示 |
| 模板 JSON 结构非法 | 校验 `device/mode` 存在，否则拒绝导入并提示 |
| 本地存储不可用 | try/catch，退化为内存数组，页面提示一次性 warning |
| 小程序相册授权拒绝 | `wx.openSetting` 引导重新授权 |

## Test Strategy

- 手工验收：三机型 × 五模式切换构图正确；导出 1x/2x 与预览一致；农历/英文日期正确；小组件数量 0/5 边界；批量 3 张顺序下载；模板保存-刷新-应用还原；`?wallpaper=` 直达与相册入口；跨域图导出提示。
- `npm run typecheck && npm run build` 通过后部署；小程序用开发者工具预览真机导出。

## References

[^1]: https://mjcn.club/app 参考实现（主包 `app/assets/main-d5942364.js`，功能清单来源）
[^2]: `view/src/router/routes/index.ts#L127` FRONT_ROUTE_KEYS
[^3]: `view/src/store/modules/route/index.ts#L86` FRONT_MENU_KEYS
[^4]: `view/src/components/GalleryLightbox.vue#L11` 相册大图顶栏入口位置
