# Requirements Document

## Introduction

相册分享页的「影片」Tab 目前以宫格/瀑布流缩略图展示，点击后进入左右翻页的全屏灯箱。本功能将影片观看体验改造为仿抖音的全屏竖向滑动影片流：进入影片 Tab 即整屏沉浸播放，上下滑动切换影片，适配 H5 移动端。

## Glossary

- **影片流**: 全屏竖向排列、逐条整屏展示的影片播放界面，一次可见一条影片
- **当前影片**: 影片流中占据视口、处于播放/暂停状态的那一条影片
- **切换动画**: 上滑或下滑时，当前影片整屏移出、相邻影片整屏移入的过渡过程
- **分享页**: 用户公开相册页面 `/user/:userId/album/:albumId`（短链 `/a/:code`），本功能所在页面
- **片源列表**: 影片 Tab 下从 `POST /api/public/albums/:albumId/images`（mediaType=video）分页拉取的影片数据

## Requirements

### Requirement 1: 影片流入口

**User Story:** AS 相册访客, I want 点击影片 Tab 后直接进入全屏影片流, so that 可以像刷短视频一样连续观看相册影片。

#### Acceptance Criteria

1. WHEN 访客点击分享页的「影片」Tab, THE 系统 SHALL 进入全屏影片流并加载片源列表。
2. WHEN 片源列表加载完成, THE 系统 SHALL 自动播放列表首条影片。
3. IF 片源列表为空, THE 系统 SHALL 显示影片空态提示。
4. WHEN 访客在影片流中关闭界面, THE 系统 SHALL 返回分享页并恢复原有列表浏览位置。

### Requirement 2: 上下滑动切换

**User Story:** AS 访客, I want 上下滑动切换影片, so that 单手即可连续浏览全部影片。

#### Acceptance Criteria

1. WHEN 访客在影片流内向上滑动, THE 系统 SHALL 切换至下一条影片并播放。
2. WHEN 访客在影片流内向下滑动, THE 系统 SHALL 切换至上一条影片并播放。
3. WHEN 切换动画进行中, THE 系统 SHALL 以整屏位移的过渡效果呈现新旧影片的交接。
4. WHEN 访客处于片源列表末条且已加载下一页, THE 系统 SHALL 将后续影片接入片源列表尾部并保持影片流可用。
5. WHEN 访客处于第一条影片继续下滑, THE 系统 SHALL 保持在第一条影片。
6. WHEN 访客处于最后一条影片继续上滑, THE 系统 SHALL 保持在最后一条影片。

### Requirement 3: 播放控制

**User Story:** AS 访客, I want 切换时自动播放当前影片、划走时自动暂停, so that 观看过程无需逐条手动操作。

#### Acceptance Criteria

1. WHEN 影片流切换完成且当前影片就绪, THE 系统 SHALL 播放当前影片。
2. WHEN 影片流切换至新影片, THE 系统 SHALL 暂停被切换离开的影片。
3. WHEN 访客点击当前影片画面, THE 系统 SHALL 在播放与暂停状态间切换。
4. IF 浏览器自动播放策略阻止了带声播放, THE 系统 SHALL 以静音方式自动播放当前影片。
5. WHEN 访客点击静音控制, THE 系统 SHALL 在静音与取消静音间切换当前影片的声音。
6. WHEN 当前影片播放至结尾, THE 系统 SHALL 自动切换至下一条影片并播放。
7. IF 当前影片为最后一条且无下一页, THE 系统 SHALL 停留在该影片结尾画面。

### Requirement 4: 界面元素

**User Story:** AS 访客, I want 在影片流上看到基础信息与操作入口, so that 能了解当前播放内容并随时退出。

#### Acceptance Criteria

1. WHILE 影片流可见, THE 系统 SHALL 显示当前影片的序号与总数量。
2. WHILE 影片流可见, THE 系统 SHALL 显示关闭按钮与静音按钮。
3. WHEN 访客点击关闭按钮, THE 系统 SHALL 退出影片流并返回分享页。
4. WHEN 当前影片附有备注信息, THE 系统 SHALL 在影片流底部展示该备注。

### Requirement 5: H5 视口适配

**User Story:** AS 移动端访客, I want 影片流完整贴合手机屏幕, so that 没有浏览器工具栏遮挡和页面滚动干扰。

#### Acceptance Criteria

1. WHILE 影片流可见, THE 系统 SHALL 以视口可视区域的完整宽高渲染影片流。
2. WHILE 影片流可见, THE 系统 SHALL 禁止分享页背景内容滚动。
3. WHILE 影片流在 iOS 安全区域内运行, THE 系统 SHALL 避开刘海与底部指示条区域显示操作元素。
4. WHEN 访客旋转设备, THE 系统 SHALL 重新适配影片流的宽高布局。

### Requirement 6: 加载与容错

**User Story:** AS 访客, I want 影片加载失败时得到明确反馈, so that 可以重试而非停留在黑屏。

#### Acceptance Criteria

1. WHEN 影片视频元素加载失败, THE 系统 SHALL 显示加载失败提示与重试操作。
2. WHEN 片源列表分页请求失败, THE 系统 SHALL 显示错误提示且影片流保持在当前影片。
3. WHEN 访客处于最后一条影片且下一页请求失败, THE 系统 SHALL 提示加载失败并允许重试。

### Requirement 7: 桌面端体验

**User Story:** AS 桌面端访客, I want 影片流在大屏上同样可用, so that 全站交互保持一致。

#### Acceptance Criteria

1. WHEN 访客在桌面端进入影片 Tab, THE 系统 SHALL 进入影片流并支持滚轮或键盘上下切换。
2. WHEN 访客在桌面端使用影片流, THE 系统 SHALL 支持方向键上/下切换与 Esc 退出。
