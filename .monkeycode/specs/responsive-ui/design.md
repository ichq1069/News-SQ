# 全站响应式改造

Feature Name: responsive-ui
Updated: 2026-10-05

## Description

为全站建立 768px / 1200px 两断点体系（手机 / 平板 / 桌面），覆盖前台访客页面与后台管理页面。全局骨架沿用 App.vue 既有 hamburger 抽屉机制，工作重心为各页面内容区在三档视口下的布局适配：工具栏堆叠、网格列数、表格横向滚动、表单单列化、触控目标尺寸。

## Architecture

```mermaid
flowchart TD
    BP[stores/breakpoints.js 断点常量与 useBreakpoint] --> APP[App.vue 全局骨架]
    BP --> P1[前台页面 Gallery/Feed/My/UserPage/Settings/分享页]
    BP --> P2[后台页面 Dashboard/Images/Config/Logs 等]
    APP -->|"≥1200 固定侧栏"| CONTENT[内容区]
    APP -->|"<1200 抽屉收纳"| CONTENT
    P1 --> CSS[页面级 @media 样式与布局调整]
    P2 --> CSS
```

## Components and Interfaces

### 1. 断点基础设施

新增 `view/src/stores/breakpoints.js`：

```js
export const BREAKPOINTS = { MOBILE: 768, TABLET: 1200 }
export const useBreakpoint = () => ({ isMobile, isTablet, isDesktop })
```

- 基于 `window.matchMedia('(max-width: 767.98px)')` 与 `(min-width: 1200px)` 监听，组件卸载时注销
- CSS 断点统一口径：`@media (max-width: 767.98px)` 手机、`@media (min-width: 768px) and (max-width: 1199.98px)` 平板、`@media (min-width: 1200px)` 桌面
- 既有零散断点（768/768px/400px）向该口径靠拢，分享页 400px 细分档保留为手机内微调

### 2. 全局布局（App.vue）

| 档位 | 侧边菜单 | 内容区 |
|------|----------|--------|
| 桌面 ≥1200px | 固定显示（现状） | 保留 200px 左偏移 |
| 平板/手机 <1200px | 默认收起，汉堡按钮呼出抽屉 + 遮罩 | 占满宽度 |

- 修正现有 768px 收起线为 1200px，平板档获得全宽内容
- 抽屉选中路由后关闭（既有 `isMenuActive` 行为补齐路由监听）
- 顶栏高度与分享页吸顶栏 `top:60px` 保持一致

### 3. 前台页面措施清单

| 页面 | 手机 <768 | 平板 768–1199 |
|------|-----------|----------------|
| Gallery | 筛选工具栏纵向堆叠、控件全宽；瀑布流 2 列（既有 breakpoints 500/800 档补 768 微调）；视图切换不换行 | 瀑布流 3 列；工具栏单行两端对齐 |
| Feed | followed/feed 网格 1–2 列单卡全宽；卡片操作区常驻 | 网格 2–3 列 |
| My | 上传拖拽区全宽、点击触发文件选择；图片管理表格首列+操作列固定、横向滚动；相册概览卡 1 列 | 表格完整宽度；概览 2–3 列 |
| UserPage | 用户信息卡纵向排布（头像+文案）、相册网格 1–2 列 | 相册网格 3 列 |
| Settings | 表单单列、账户卡片单列 | 表单双列保持 |
| 分享页（/a/） | 既有适配复查 | 吸顶栏单行不重叠、瀑布流 3 列（补 768–1199 断点） |
| Login/Register/Reset | 既有适配复查 | 卡片居中限宽 |

### 4. 后台页面措施清单

| 页面 | 三档措施 |
|------|----------|
| Dashboard | 统计卡片 `repeat(auto-fill, minmax(220px, 1fr))` 自适应换行 |
| Images | 表格 `scroll.x` 横向滚动、操作列固定；筛选行窄屏纵向堆叠 |
| Config | 表单窄屏单列；存储源列表项卡片化排列 |
| Logs / Users / Albums / StorageGroups / InviteCodes | 表格统一横滚策略、筛选控件堆叠、分页居中 |

### 5. 触控目标

- 手机档主要按钮（工具栏操作、表格行内按钮、上传按钮）`min-height: 40px`
- 仅 hover 显示的操作列在手机档常驻显示（`.actions { opacity: 1 }` 覆盖）

## Data Models

无数据模型变更；`localStorage` 偏好键（`album_share_layout`、`album_share_sort`）保持不变。

## Correctness Properties

1. 在 375px、768px、1024px、1440px 四个采样宽度下，全站核心页面无横向溢出（表格容器内滚动除外）
2. 手机档抽屉菜单可呼出、选择路由后自动关闭、背景不滚动
3. 图片瀑布流列数：手机 ≥2、平板 ≥3、桌面 ≥4（1200–1919 档）与 ≥5（≥1920 档）
4. `pnpm build` 通过且无新增控制台警告

## Error Handling

- `matchMedia` 不可用的环境（SSR/测试）回退为桌面档常量，避免渲染中断
- 图片加载失败沿用既有裂图占位逻辑

## Test Strategy

1. 构建：`pnpm build` 通过
2. 采样视口目检清单：375 / 768 / 1024 / 1440 四档 ×（Gallery、Feed、My、UserPage、分享页、后台 Dashboard、后台 Images、后台 Config）
3. 交互冒烟：抽屉开合与路由关闭、上传区手机端选择文件、表格横滚、灯箱三档切换
4. 回归：分享页既有 768/400 断点行为不回退

## References

[^1]: `view/src/App.vue` - 全局骨架与既有抽屉机制
[^2]: `view/src/views/UserPublicAlbumDetail.vue` - 分享页既有移动端断点
[^3]: `.monkeycode/specs/responsive-ui/requirements.md` - EARS 需求
