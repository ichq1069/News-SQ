# Requirements Document

## Introduction

全站响应式改造：为前台访客页面与后台管理页面建立统一的三档断点体系（手机 <768px、平板 768–1199px、桌面 ≥1200px），使图库、上传、Feed、个人主页、分享页与后台管理在三档视口下均可完成核心操作。全局导航沿用既有 hamburger 抽屉机制，重点补齐各页面内容区的适配。

## Glossary

- **Mobile Breakpoint**: 视口宽度小于 768px 的档位
- **Tablet Breakpoint**: 视口宽度在 768px 至 1199px 之间的档位
- **Desktop Breakpoint**: 视口宽度大于等于 1200px 的档位
- **Global Layout**: App.vue 提供的顶栏、侧边菜单与内容区骨架
- **Core Operation**: 每个页面的主任务（浏览图片、上传、筛选、编辑配置、分页查看）

## Requirements

### Requirement 1: 断点体系

**User Story:** AS 用户, I want 全站按统一断点组织布局, so that 手机、平板、桌面下的界面结构可预期。

#### Acceptance Criteria

1. WHEN 页面渲染与视口尺寸变化, the System SHALL 依据 768px 与 1200px 两个断点划分手机、平板、桌面三档
2. WHERE 组件需要响应式列数, the System SHALL 复用统一的断点常量而非各自定义阈值
3. WHEN 图片瀑布流计算列数, the System SHALL 在三档下分别呈现至少 2 列、3 列、4 列

### Requirement 2: 全局导航适配

**User Story:** AS 用户, I want 导航在窄屏可收纳、桌面固定展示, so that 内容区始终获得足够宽度。

#### Acceptance Criteria

1. WHEN 视口处于 Mobile 或 Tablet 档, the System SHALL 默认收起侧边菜单并提供顶栏汉堡按钮呼出
2. WHEN 视口处于 Desktop 档, the System SHALL 固定显示侧边菜单并为内容区保留对应左偏移
3. WHEN 用户打开抽屉菜单并选择任意路由, the System SHALL 自动关闭抽屉且遮罩消失
4. WHILE 抽屉打开, the System SHALL 阻止背景内容滚动

### Requirement 3: 图库与内容页适配

**User Story:** AS 访客, I want 图库、Feed、用户主页在手机上单手可浏览, so that 移动场景下能完成查看与筛选。

#### Acceptance Criteria

1. WHEN 视口处于 Mobile 档, the System SHALL 将筛选工具栏纵向堆叠且控件宽度自适应
2. WHEN 视口处于 Mobile 档, the System SHALL 使图片卡片网格以至少 2 列铺满内容区
3. WHEN 用户点击图片卡片, the System SHALL 在三档下均进入可用的详情或灯箱视图
4. WHEN 页面存在分页或加载更多控件, the System SHALL 保证其在 Mobile 档可见且可点击

### Requirement 4: 上传与个人中心适配

**User Story:** AS 登录用户, I want 在手机上完成上传与图片管理, so that 不依赖桌面即可维护图床。

#### Acceptance Criteria

1. WHEN 视口处于 Mobile 档, the System SHALL 将上传拖拽区收缩为全宽且点击可触发文件选择
2. WHEN 视口处于 Mobile 档, the System SHALL 使图片管理列表的关键列可见并允许横向滚动浏览次要列
3. WHEN 用户在列表执行复制、删除、移动相册操作, the System SHALL 保证操作入口在三档下均可达
4. WHEN 上传进度与结果提示出现, the System SHALL 在三档下均完整展示提示内容

### Requirement 5: 后台管理适配

**User Story:** AS 管理员, I want 后台页面在平板与手机上可查看关键数据并执行紧急操作, so that 离开工位时仍具备管理能力。

#### Acceptance Criteria

1. WHEN 视口处于 Tablet 或 Mobile 档, the System SHALL 将后台仪表盘统计卡片改为多行自适应排列
2. WHEN 视口处于 Mobile 档, the System SHALL 使后台数据表格横向滚动且首列与操作列可固定
3. WHEN 视口处于 Mobile 档, the System SHALL 将后台表单（站点配置、存储源编辑）改为单列纵向排布
4. WHEN 管理员在三档下执行搜索、筛选、分页, the System SHALL 保持控件可用且互不遮挡

### Requirement 6: 分享页补充适配

**User Story:** AS 分享链接访问者, I want 分享页在平板档同样协调, so that 任意设备打开观感一致。

#### Acceptance Criteria

1. WHEN 视口处于 Tablet 档, the System SHALL 保持吸顶信息栏单行布局且标题与操作不重叠
2. WHEN 视口处于 Tablet 档, the System SHALL 将瀑布流列数调整为该档位对应的行内列数
3. WHEN 灯箱打开, the System SHALL 在三档下均呈现可用的左右切换按钮与底部缩略图条

### Requirement 7: 触控目标

**User Story:** AS 触控设备用户, I want 主要操作目标足够大, so that 点按不误触。

#### Acceptance Criteria

1. WHEN 视口处于 Mobile 档, the System SHALL 使主要按钮与菜单项的可点区域高度不低于 40px
2. WHEN 页面存在仅悬停才显示的操作, the System SHALL 在 Mobile 档以常驻或点击呼出方式提供该操作
