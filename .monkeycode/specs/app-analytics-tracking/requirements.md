# Requirements Document

## Introduction

在 PC 管理端为两个 Android 应用提供统计信息追踪与埋点：
1. 管理端 APP（`com.shequn.quicksave`，运营工作台）
2. 用户端 APP（`com.shequn.gallery`，社群相册）

用户端 APP 的目标用户是小程序与微信公众号体系内的普通用户；管理员继续使用管理端 APP。PC 侧需要看到两个 APP 的活跃、关键行为与事件明细。

## Glossary

- **管理端 APP**：applicationId `com.shequn.quicksave`，管理员运营工具
- **用户端 APP**：applicationId `com.shequn.gallery`，普通用户浏览相册
- **埋点事件**：客户端上报的结构化行为记录（event_name + 属性）
- **日活 DAU**：上海时区自然日内去重设备或账号数
- **PC 统计页**：SQ 后台中的 APP 统计与事件追踪页面
- **概览**：分应用核心 KPI 卡片（DAU、新增、启动次数、页面浏览、关键事件）
- **趋势**：近 7/30 日按日聚合曲线
- **明细**：事件级分页列表，可按事件名、应用、时间筛选
- **person_key**：跨端身份键；绑定 QQ 的用户必为小程序用户，以小程序 `uid`（openid 关联）为身份

## Requirements

### Requirement 1 双端埋点上报

**User Story:** AS 平台运营，我希望两个 APP 都能上报关键行为，以便在 PC 端追踪使用情况。

#### Acceptance Criteria

1. WHEN 管理端 APP 或用户端 APP 发生已定义事件，客户端 SHALL 将事件上报至后端埋点接口
2. WHEN 上报请求携带 app_id、event_name、occurred_at，服务端 SHALL 按应用与事件落库
3. WHEN 网络失败，客户端 SHALL 本地缓存并在下次启动或网络恢复后重试上报
4. IF 事件名为空或 app_id 非法，服务端 SHALL 拒绝该条上报
5. WHEN 批量上报，服务端 SHALL 返回成功入库条数

### Requirement 2 用户端 APP 登录身份与 person_key

**User Story:** AS 小程序/公众号普通用户，我希望用与微信生态一致的身份使用用户端 APP，以便相册解锁与观看记录可关联。

#### Acceptance Criteria

1. WHEN 用户在用户端 APP 完成 QQ+密码登录，系统 SHALL 识别其为小程序 `WechatMiniUser`
2. WHILE 用户为普通用户，系统 SHALL 仅开放用户端相册能力，管理端能力保持在管理端 APP
3. WHEN 用户端 APP 产生相册浏览/解锁事件，埋点 SHALL 关联 person_key（小程序 uid）
4. WHEN 管理员使用管理端 APP，埋点 app_id SHALL 标记为管理端应用，person_key SHALL 为管理员用户 id
5. IF 用户未登录，客户端 SHALL 使用稳定 device_id 作为 person_key 的回退

### Requirement 3 PC 统计与事件追踪

**User Story:** AS 管理员，我希望在 PC 端查看两个 APP 的统计与埋点明细，以便评估投放与使用效果。

#### Acceptance Criteria

1. WHEN 管理员打开 PC 的 APP 统计页，系统 SHALL 分应用展示 DAU、新增、启动次数、页面浏览与关键事件次数（概览）
2. WHEN 管理员选择日期范围，系统 SHALL 返回按日聚合的趋势序列（趋势）
3. WHEN 管理员打开事件明细，系统 SHALL 支持按 event_name、app_id、时间筛选并分页
4. IF 数据为空，页面 SHALL 展示空态而非报错
5. WHEN 管理员未登录，系统 SHALL 拒绝统计接口访问

### Requirement 4 关键事件字典

**User Story:** AS 平台运营，我希望双端共享清晰的事件字典，以便统计口径一致。

#### Acceptance Criteria

1. WHEN 定义埋点事件，系统 SHALL 为每个事件记录 app 维度、中文名与属性 schema 说明
2. WHEN 客户端上报未登记事件，服务端 SHALL 允许落库并标记为未登记
3. WHEN PC 展示事件时，系统 SHALL 显示事件中文名（已登记）与原始 event_name

### Requirement 5 首期事件范围（已确认）

**User Story:** AS 平台运营，我希望首期覆盖生命周期、相册业务与管理端操作，以便一次看清双端使用全貌。

#### Acceptance Criteria

1. WHEN 客户端启动或前后台切换，系统 SHALL 上报生命周期事件（app_launch / app_foreground / app_background / screen_view）
2. WHEN 用户端发生相册行为，系统 SHALL 上报相册业务事件（album_list_view / album_open / image_view / unlock / login / logout）
3. WHEN 管理端发生关键操作，系统 SHALL 上报管理端操作事件（绑定、审核、发布等关键动作）
4. WHEN PC 展示，系统 SHALL 按生命周期、相册业务、管理端操作分组筛选
