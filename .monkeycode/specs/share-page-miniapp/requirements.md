# Requirements Document

## Introduction

将相册分享页改造为微信相册小程序风格的沉浸式布局：整幅封面头图叠加大标题与统计、底部模式/类型/排序筛选抽屉、底部「照片/影片/手记」Tab 导航。为支撑该布局，后端补齐三项数据能力：视频上传与播放、手记（聚合图片备注）、EXIF 拍摄时间提取。

## Glossary

- **分享页**: 面向访客的公开相册页面，经短链 `/a/:code` 与旧长链访问
- **头图**: 分享页顶部整幅封面图与渐变遮罩构成的概览区
- **筛选抽屉**: 从页面底部弹出的模式/类型/排序选择面板
- **内容 Tab**: 底部固定的「照片 / 影片 / 手记」导航
- **手记**: 按日期聚合展示的相册内非空图片备注流
- **视频**: 平台允许上传的 mp4 / mov 媒体文件
- **拍摄时间**: 从图片 EXIF DateTimeOriginal 提取的时间，缺失时回退上传时间

## Requirements

### Requirement 1：封面头图

**User Story:** AS 相册访客，I want 打开分享页即看到沉浸式封面概览，so that 我能快速了解相册主题与规模。

#### Acceptance Criteria

1. WHEN 访客打开已授权相册的分享页，THE 分享页 SHALL 在内容区顶部展示整幅头图与渐变遮罩。
2. WHILE 相册配置了封面图，THE 头图 SHALL 以封面图为背景；WHEN 封面大图加载失败，THE 头图 SHALL 依次降级为封面缩略图、相册首张图片、首条手记图片。
3. WHEN 所有候选背景图均加载失败或相册无图片，THE 头图 SHALL 回退为深色渐变背景。
4. WHEN 头图展示，THE 头图 SHALL 叠加显示相册名、图片数、视频数、关注数与所有者名。
5. WHEN 访客点击头图右上角的更多按钮，THE 分享页 SHALL 复制当前分享链接并提示复制成功；WHEN 无历史记录可返回，THE 更多按钮 SHALL 保持位于头图右上角。
6. WHEN 页面滚动越过头图，THE 分享页 SHALL 显示紧凑吸顶栏；WHEN 页面位于头图内，THE 分享页 SHALL 收起紧凑吸顶栏。
7. WHILE 视口宽度小于 768px，THE 头图 SHALL 采用约半屏高度的全宽布局；WHILE 视口宽度不小于 768px，THE 头图 SHALL 与内容列同宽并居中限宽。

### Requirement 2：底部筛选抽屉

**User Story:** AS 相册访客，I want 从底部抽屉切换浏览模式与排序，so that 我能按习惯方式浏览相册内容。

#### Acceptance Criteria

1. WHEN 访客点击筛选按钮，THE 分享页 SHALL 从底部弹出包含「模式」「类型」「排序」三节的抽屉面板；WHILE 视口宽度小于 768px，THE 筛选按钮 SHALL 保留「筛选」文字。
2. WHEN 访客选择瀑布流模式，THE 分享页 SHALL 以多列按原始宽高比流动排列展示图片。
3. WHEN 访客选择宫格模式，THE 分享页 SHALL 以等宽方格宫格展示图片。
4. WHEN 访客选择大图模式，THE 分享页 SHALL 以单列大图流展示图片。
5. WHEN 访客选择日期模式，THE 分享页 SHALL 按日期分组展示图片并为每组显示日期分隔行。
6. WHEN 访客在排序节选择任一选项，THE 分享页 SHALL 按对应字段升序或降序刷新当前列表。
7. WHEN 访客点击遮罩或抽屉关闭按钮，THE 分享页 SHALL 关闭抽屉并保留本次选择。
8. WHILE 处于手记 Tab，THE 抽屉 SHALL 仅展示排序一节。

### Requirement 3：内容 Tab

**User Story:** AS 相册访客，I want 在照片、影片、手记间切换，so that 我能浏览相册内的不同内容形态。

#### Acceptance Criteria

1. WHEN 分享页完成加载且相册授权通过，THE 分享页 SHALL 在底部固定展示「照片」「影片」「手记」三个 Tab，初始选中「照片」。
2. WHEN 访客选择影片 Tab，THE 分享页 SHALL 展示相册内视频列表并为视频卡片叠加时长标识。
3. WHILE 当前 Tab 对应内容为空，THE 分享页 SHALL 展示「暂无内容」空态。
4. WHEN 访客选择手记 Tab，THE 分享页 SHALL 按日期分组展示相册内非空图片备注，每组包含日期、备注文字与关联图片。
5. WHEN 访客在类型节选择「仅看照片」或「仅看视频」，THE 分享页 SHALL 切换到对应 Tab 并应用该类型过滤。
6. WHEN 访客在类型节选择「仅看实况」，THE 分享页 SHALL 展示实况内容空态。
7. WHEN 私域相册授权未通过，THE 分享页 SHALL 展示既有授权面板并拒绝返回影片与手记数据。

### Requirement 4：视频上传与播放

**User Story:** AS 图床用户，I want 上传 mp4/mov 视频并获得可直接访问的直链，so that 我能在相册中分享视频内容。

#### Acceptance Criteria

1. WHEN 存量部署升级到本版本，THE 系统 SHALL 在上传允许格式中包含 mp4 与 mov。
2. WHEN 管理员移除某视频格式后用户上传该格式文件，THE 系统 SHALL 拒绝上传并返回格式不支持错误。
3. WHEN 用户上传视频文件，THE 系统 SHALL 解析视频宽高与时长并写入媒体元数据。
4. WHEN 视频宽高解析失败，THE 系统 SHALL 以 1920×1080 作为宽高回退值。
5. WHEN 视频文件完成入库，THE 系统 SHALL 沿用与图片一致的存储源选择、MD5 去重、直链访问与删除流程。
6. WHEN 视频文件入库，THE 系统 SHALL 记录媒体类型为 video，图片记录媒体类型为 image。
7. WHEN 访客在分享页灯箱中打开视频，THE 灯箱 SHALL 播放该视频并提供播放控制。

### Requirement 5：拍摄时间

**User Story:** AS 相册访客，I want 按拍摄时间排序浏览图片，so that 我能按拍摄先后顺序回顾照片。

#### Acceptance Criteria

1. WHEN 图片上传完成且 EXIF 含 DateTimeOriginal，THE 系统 SHALL 提取该时间写入拍摄时间字段。
2. WHILE 图片缺少 EXIF DateTimeOriginal 或文件为视频，THE 系统 SHALL 以上传时间充当拍摄时间的排序回退值。
3. WHEN 访客选择「按拍摄时间倒序/正序」，THE 分享页 SHALL 按拍摄时间（含回退值）降序或升序排序。
4. WHEN 访客选择「按上传时间倒序/正序」，THE 分享页 SHALL 按上传时间降序或升序排序。
5. WHEN 管理员触发拍摄时间回填，THE 系统 SHALL 为缺少拍摄时间的存量图片批量补写 EXIF 拍摄时间并报告处理数量。

### Requirement 6：兼容与回归

**User Story:** AS 相册访客与相册创建者，I want 新布局保持既有权限、链接与图片浏览能力，so that 改版过程放松权限或破坏既有用法。

#### Acceptance Criteria

1. WHEN 访客经旧长链或短链访问同一相册，THE 分享页 SHALL 展示一致的新布局。
2. WHILE 私域相册授权未通过，THE 分享页 SHALL 继续展示密码解锁、申请访问与登录入口。
3. WHEN 访客点击任意图片，THE 灯箱 SHALL 展示该图片并保持跨页翻页与缩略图预览能力。
4. WHEN 平台收到不匹配 /api 路径的请求，THE 系统 SHALL 返回 404 响应。
5. WHEN pnpm build 执行完成，THE 构建 SHALL 以退出码 0 结束。
