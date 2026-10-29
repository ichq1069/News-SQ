# Requirements Document

## Introduction

壁纸样机生成器（Wallpaper Mockup Studio）让用户把自己的壁纸图片套入手机、平板、电脑等设备样机边框中，配合锁屏元素（日期、时间、小组件、通知等）生成可分享的效果图。功能参考 mjcn.club/app，分三端交付：Web 独立页 → 相册内页入口 → 小程序专属页。

## Glossary

- **样机（Mockup）**: 包含设备边框（屏幕区域 + 中框 + 按键）的画布构图，壁纸绘制在屏幕区域内。
- **模式（Mode）**: 样机构图类型，取值锁屏 / 桌面 / 聊天 / 红包 / 仅样机。
- **壁纸（Wallpaper）**: 用户提供的原始图片，需在屏幕区域内按 cover / contain / fit 适配。
- **锁屏元素（Lock Elements）**: 锁屏模式下叠加的日期、时间、小组件、通知条、运营商、设备名等信息层。
- **前景图（Foreground）**: 用户上传的抠图素材（PNG），用于与时间层叠放产生景深效果。
- **模板（Template）**: 一组已保存的样机配置（设备 + 模式 + 壁纸适配 + 元素参数），可复用与批量套用。
- **渲染引擎（Engine）**: 负责把「配置 + 壁纸图片」绘制到 Canvas 的跨端模块，Web 与小程序共用同一套配置结构。

## Requirements

### Requirement 1 - 设备样机渲染

**User Story:** AS 壁纸创作者, I want 选择多种设备样机并看到真实边框效果, so that 我能预览壁纸在不同机型上的实际观感。

#### Acceptance Criteria

1. WHEN 用户打开样机页, THE 系统 SHALL 展示可选设备列表（iPhone、iPad、Mac、Duo 折叠屏、头像机）。
2. WHEN 用户切换设备, THE 系统 SHALL 在画布上重绘对应设备的中框、圆角屏幕与侧边按键。
3. WHEN 用户选择「仅样机」模式, THE 系统 SHALL 只绘制设备边框与纯色背景, 画面 SHALL 包含壁纸以外的构图元素为零。
4. WHEN 屏幕内区域绘制壁纸, THE 系统 SHALL 裁剪壁纸使其完整覆盖或适配屏幕区域, 裁剪边界 SHALL 位于屏幕圆角路径内。

### Requirement 2 - 模式与壁纸适配

**User Story:** AS 壁纸创作者, I want 在锁屏/桌面/聊天/红包等不同构图模式间切换, so that 同一张壁纸能产出多种用途的效果图。

#### Acceptance Criteria

1. WHEN 用户选择模式, THE 系统 SHALL 按该模式的图层顺序重绘画布（壁纸层 → 屏幕内容层 → 锁屏元素层 → 边框层）。
2. WHEN 用户选择壁纸适配方式（cover / contain / fit 上下留边）, THE 系统 SHALL 按所选方式计算壁纸在屏幕区域内的绘制矩形。
3. WHEN 用户开启背景模糊, THE 系统 SHALL 以模糊后的壁纸填充设备外的画布背景。
4. WHEN 用户开启背景蒙层, THE 系统 SHALL 在壁纸与背景之上叠加指定颜色与不透明度的蒙层。
5. WHEN 用户开启自动取色, THE 系统 SHALL 从当前壁纸采样主色, 并把该颜色用于文字与强调元素（用户手动改色后以手动值为准）。

### Requirement 3 - 锁屏元素

**User Story:** AS 壁纸创作者, I want 自定义锁屏上的日期、时间与小组件, so that 效果图更接近真实截图或更具个性。

#### Acceptance Criteria

1. WHEN 用户配置日期, THE 系统 SHALL 支持国历、农历与英文三种日期格式, 农历转换范围 SHALL 覆盖 1900-2100 年。
2. WHEN 用户配置时间, THE 系统 SHALL 支持加粗、补零与自定义文本, 并提供常规、断线、多线、彩虹、玻璃质感五种字形样式。
3. WHEN 用户配置文字颜色, THE 系统 SHALL 支持系统色板、个性化取色与自动取色三种来源。
4. WHEN 用户添加小组件, THE 系统 SHALL 支持 0-5 个自定义文案组件, 位置按锁屏布局规则排列。
5. WHEN 用户填写运营商与设备名, THE 系统 SHALL 在锁屏顶部对应位置渲染该文本。
6. WHEN 用户开启通知条, THE 系统 SHALL 绘制应用名、标题与内容三层文本的通知卡片。
7. WHEN 用户上传前景图, THE 系统 SHALL 把前景图绘制在时间层之上, 产生壁纸遮挡时间的景深效果。

### Requirement 4 - 画布导出

**User Story:** AS 壁纸创作者, I want 把生成结果导出为图片, so that 我能保存或分享样机图。

#### Acceptance Criteria

1. WHEN 用户点击导出, THE 系统 SHALL 输出 PNG 图片, 保存文件名使用用户填写的名称。
2. WHEN 用户选择导出倍率, THE 系统 SHALL 按 1x/2x 输出对应分辨率, 像素尺寸 SHALL 与预览构图一致。
3. WHEN 用户进入批量模式, THE 系统 SHALL 允许多选相册图片并按同一模板逐张套用后依次导出。
4. IF 图片加载失败, THE 系统 SHALL 提示失败原因并保持当前画布状态。

### Requirement 5 - 模板管理

**User Story:** AS 壁纸创作者, I want 保存常用样机配置为模板, so that 下次生成时无需重新配置。

#### Acceptance Criteria

1. WHEN 用户保存模板, THE 系统 SHALL 把当前配置（设备、模式、壁纸适配、锁屏元素参数）持久化到本地存储。
2. WHEN 用户应用模板, THE 系统 SHALL 恢复模板保存的全部配置项。
3. WHEN 用户导出模板, THE 系统 SHALL 输出可移植的 JSON 文件；WHEN 用户导入模板文件, THE 系统 SHALL 校验结构后应用。
4. IF 本地存储不可用, THE 系统 SHALL 提示用户并维持内存中的配置不丢失。

### Requirement 6 - Web 独立页与相册入口

**User Story:** AS 站点用户, I want 在图床前台直接访问样机页并从相册内页唤起, so that 我能用自己上传的图片快速生成样机。

#### Acceptance Criteria

1. WHEN 用户访问 `/mockup`, THE 系统 SHALL 渲染前台布局下的样机工作台页面。
2. WHEN 用户打开相册图片大图, THE 系统 SHALL 提供「生成样机」入口, 点击后以该图片为壁纸进入样机工作台。
3. WHEN 系统加载图片失败, THE 页面 SHALL 提供本地文件上传作为替代输入方式。

### Requirement 7 - 小程序专属页

**User Story:** AS 小程序用户, I want 在小程序内生成并保存样机图, so that 无需打开网页即可产出效果图。

#### Acceptance Criteria

1. WHEN 用户从小程序入口进入样机页, THE 页面 SHALL 提供设备、模式与壁纸选择控件。
2. WHEN 用户选择壁纸, THE 系统 SHALL 支持从相册选择与从当前相册图片两种来源。
3. WHEN 用户点击生成并保存, THE 系统 SHALL 将画布结果写入系统相册；IF 用户拒绝相册权限, THE 系统 SHALL 引导用户开启权限。
4. WHILE 渲染进行中, THE 页面 SHALL 展示加载态, 完成后 SHALL 恢复可操作状态。

### Requirement 8 - 分阶段交付

**User Story:** AS 项目维护者, I want 按 Web 独立页 → 相册内页 → 小程序页的顺序交付, so that 每一阶段都能独立验收。

#### Acceptance Criteria

1. WHEN 完成阶段一, THE 系统 SHALL 提供可用的 Web 样机独立页且渲染引擎可被其他端复用。
2. WHEN 完成阶段二, THE 系统 SHALL 在相册大图内提供样机入口。
3. WHEN 完成阶段三, THE 系统 SHALL 提供小程序样机页并注册到 app.json。
4. WHEN 设备边框使用代码绘制, THE 配置结构 SHALL 预留底图模板字段, 后续可替换为实拍素材。
