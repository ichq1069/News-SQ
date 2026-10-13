# Requirements Document

## Introduction

本功能为 STB 相册管理平台新增小红书内容导入能力。通过在服务器部署 XHS_ALL_IN_ONE（cv-cat/XHS_ALL_IN_ONE，内置 Spider_XHS SDK），STB 后端调用其 FastAPI 接口获取笔记图片 URL，管理员可将小红书笔记或用户主页的图片导入本站相册。支持两种导入模式：选择性导入（管理员挑选图片）与全量导入（先全部入库，后期管理员删除）。主页导入支持分批加载与增量导入。图片默认以直链方式入库，可按后台配置切换备用存储下载到 R2 等存储端。

## Glossary

- **XHS 服务**: 部署在服务器上的 XHS_ALL_IN_ONE 实例（FastAPI，默认端口 8000，内网访问）
- **笔记**: 一篇小红书图文作品，含标题、正文、标签、多张图片
- **主页导入**: 解析小红书用户主页 URL，分批获取该用户发布的笔记列表及图片
- **分批导入**: 主页笔记按页加载，管理员逐页或跨页勾选后导入当前批次
- **增量导入**: 基于上次导入记录的笔记 ID 集合，仅导入新增笔记
- **选择性导入**: 管理员在预览界面勾选部分图片后导入
- **全量导入**: 管理员确认后将当前已加载的全部图片导入相册，后续通过现有相册管理能力删除
- **直链**: 清洗时间戳/签名等权限参数后可直接访问的小红书 CDN 图片 URL，以 URL 形式入库（语义与 cloud-import 一致）
- **备用存储**: 后台配置的存储源（复用 `storage.sources[]`，含 R2 等），直链不可用时可选择下载入库

## Requirements

### Requirement 1: XHS 服务连接配置

**User Story:** AS 管理员, I want 在 STB 环境变量中配置 XHS 服务地址与服务账号, so that STB 后端可调用 XHS 接口。

#### Acceptance Criteria

1. WHEN STB 后端启动且 `XHS_API_BASE` 与 `XHS_SERVICE_TOKEN` 环境变量已配置, THE 系统 SHALL 将 XHS 服务连接标记为可用
2. IF `XHS_API_BASE` 未配置, WHEN 管理员访问小红书导入入口, THE 系统 SHALL 显示"XHS 服务未配置"提示并隐藏导入表单
3. WHEN XHS 服务返回 401/403, THE 系统 SHALL 报告"XHS 服务认证失败，请检查服务账号 Token"
4. WHEN XHS 服务连接超时（>10s）, THE 系统 SHALL 返回可读错误信息，界面显示请求失败

### Requirement 2: 笔记链接解析

**User Story:** AS 管理员, I want 粘贴单篇小红书笔记链接后预览其图片, so that 我可以选择性导入该笔记的图片到相册。

#### Acceptance Criteria

1. WHEN 管理员提交有效的小红书笔记 URL, THE 系统 SHALL 调用 XHS 服务笔记详情接口并返回规范化笔记数据（标题、作者、清洗后图片 URL 列表、标签）
2. WHEN URL 无法解析为有效笔记, THE 系统 SHALL 返回"链接无效或笔记不存在"错误
3. WHEN XHS 服务因 Cookie 过期返回失败, THE 系统 SHALL 返回"XHS Cookie 已过期，请在 XHS 服务端更新"错误
4. WHEN 解析成功, THE 系统 SHALL 展示笔记预览：封面缩略图、标题、作者名、图片数量、图片网格（可勾选）

### Requirement 3: 用户主页解析（分批）

**User Story:** AS 管理员, I want 粘贴小红书用户主页链接后分批获取该用户发布的笔记图片, so that 我可以按批次导入博主内容而无需一次性拉取全部历史。

#### Acceptance Criteria

1. WHEN 管理员提交有效的小红书用户主页 URL, THE 系统 SHALL 调用 XHS 服务用户笔记接口返回首批笔记列表及每篇笔记的清洗后图片 URL
2. WHEN 首批解析完成且 XHS 服务报告还有更多笔记, THE 系统 SHALL 提供"加载下一页"操作，界面显示已加载笔记数
3. WHEN 主页 URL 无效或用户不存在, THE 系统 SHALL 返回"主页链接无效或用户不存在"错误
4. WHEN XHS 服务因风控限流返回失败, THE 系统 SHALL 返回"请求过于频繁，请稍后重试"错误
5. WHEN 管理员切换至不同主页 URL, THE 系统 SHALL 清空当前预览列表并重新从第一页加载

### Requirement 4: 增量导入

**User Story:** AS 管理员, I want 对同一用户主页执行增量导入, so that 我只导入上次之后新增的笔记图片。

#### Acceptance Criteria

1. WHEN 管理员对已完成过导入的用户主页选择"增量导入", THE 系统 SHALL 基于该主页上次导入记录的笔记 ID 集合过滤，仅展示/导入新增笔记
2. WHEN 该主页无历史导入记录, THE 系统 SHALL 将"增量导入"降级为全量分批导入并提示"无历史记录，将导入全部笔记"
3. WHEN 增量导入完成, THE 系统 SHALL 更新该主页的导入记录（新增笔记 ID 合并入已导入集合）
4. WHEN 增量过滤后无新增笔记, THE 系统 SHALL 提示"没有新增笔记"

### Requirement 5: 相册归属

**User Story:** AS 管理员, I want 默认一个用户主页对应一个相册，也支持将多个用户的图片导入同一相册, so that 相册组织方式匹配我的管理习惯。

#### Acceptance Criteria

1. WHEN 管理员执行主页导入且未指定相册, THE 系统 SHALL 以博主昵称（或主页标识）自动创建/复用同名相册
2. WHEN 管理员在导入时选择已有相册, THE 系统 SHALL 将本次导入的图片追加到该相册，支持多个不同用户的主页图片导入同一相册
3. WHEN 自动创建相册名与现有相册重名, THE 系统 SHALL 复用现有相册而非创建重复相册
4. WHEN 导入的图片属于多篇笔记, THE 系统 SHALL 以笔记标题（或笔记 ID）为图片打标签，便于相册内按笔记分组浏览

### Requirement 6: 选择性导入模式

**User Story:** AS 管理员, I want 在预览界面勾选部分图片后导入, so that 我可以只保留需要的图片。

#### Acceptance Criteria

1. WHEN 管理员在预览界面勾选任意数量图片并点击导入, THE 系统 SHALL 仅将勾选的图片导入目标相册
2. WHEN 未勾选任何图片时点击导入, THE 系统 SHALL 提示"请至少选择一张图片"且不执行导入
3. WHEN 导入完成, THE 系统 SHALL 显示导入成功数量与失败数量（如部分图片 URL 获取失败）
4. WHEN 目标相册不存在, THE 系统 SHALL 支持导入时新建相册（提供相册名输入）

### Requirement 7: 全量导入模式

**User Story:** AS 管理员, I want 一键将当前已加载的全部图片导入相册, so that 我可以先快速入库，后期再通过相册管理删除不需要的图片。

#### Acceptance Criteria

1. WHEN 管理员在预览界面点击"全部导入", THE 系统 SHALL 将当前已加载的全部图片导入目标相册
2. WHEN 全量导入进行中, THE 系统 SHALL 显示进度（已处理/总数）
3. WHEN 全量导入完成, THE 系统 SHALL 显示成功/失败统计，并提供相册跳转链接
4. WHEN 导入过程中 XHS 服务部分请求失败, THE 系统 SHALL 跳过失败项继续导入其余图片，最终统计中报告失败项

### Requirement 8: 图片存储语义（直链 + 备用存储）

**User Story:** AS 管理员, I want 默认以直链方式导入图片，也可在后台配置切换备用存储下载, so that 兼顾导入速度与链接失效时的兜底能力。

#### Acceptance Criteria

1. WHEN 图片导入执行且存储模式为"直链"（默认）, THE 系统 SHALL 清洗图片 URL 中的时间戳/签名等权限参数后，将清洗后的 URL 作为直存链接写入 Image 记录（md5/sha1 由链接派生，width/height 为 0）
2. WHEN 图片 URL 含图片处理后缀（如 `!` 前缀样式参数）, THE 系统 SHALL 保留该后缀，仅剥离查询串中的时间戳/sign/token 类参数
3. WHEN 导入存储模式为"备用存储", THE 系统 SHALL 按后台配置的 `storage.sources[]` 中选定的存储源下载图片并上传入库（写入 `storageSourceId`）
4. WHEN 同一清洗后 URL 已存在于图库（md5 查重命中）, THE 系统 SHALL 跳过该图片并计入"已存在"统计
5. WHEN 直链图片因防盗链无法展示, THE 系统 SHALL 在图片记录标注来源为"小红书"，便于管理员识别并切换备用存储重新导入
6. WHEN 管理员在后台导入设置中切换存储模式, THE 系统 SHALL 对后续导入生效，已有图片记录不受影响

### Requirement 9: 权限与安全

**User Story:** AS 系统, I want 小红书导入仅限管理员使用, so that 防止未授权用户消耗 XHS 服务资源。

#### Acceptance Criteria

1. WHEN 非管理员用户请求小红书导入接口, THE 系统 SHALL 拒绝并返回 401/403
2. WHEN 管理员调用导入接口, THE 系统 SHALL 校验 `XHS_SERVICE_TOKEN` 并携带至 XHS 服务请求
3. WHEN XHS 服务地址为内网地址, THE 系统 SHALL 仅从 STB 后端发起调用，前端不直接访问 XHS 服务

### Requirement 10: 短链解析

**User Story:** AS 管理员, I want 粘贴小红书分享短链（xhslink.cn/xhslink.com）也能导入, so that 我可以直接从 App 分享面板复制链接使用。

#### Acceptance Criteria

1. WHEN 管理员提交 xhslink.cn/xhslink.com 短链, THE 系统 SHALL 先 HTTP 跟随重定向解析出真实笔记/主页 URL 再调用 XHS 服务
2. WHEN 短链解析超时（>8s）, THE 系统 SHALL 返回"短链解析超时，请直接使用完整链接"错误
3. WHEN 短链指向的最终 URL 为笔记页, THE 系统 SHALL 按笔记流程处理；为主页页则按主页流程处理
4. WHEN 短链域名不属于 xhslink.cn/xhslink.com, THE 系统 SHALL 按普通 URL 处理

### Requirement 11: 主动推送到 STB

**User Story:** AS 管理员, I want XHS 服务爬取完成后主动将笔记推送到 STB, so that 我无需手动拉取，内容自动进入 STB 相册。

#### Acceptance Criteria

1. WHEN XHS 服务完成一次笔记爬取, THE XHS 服务 SHALL 将规范化笔记数据 POST 到 STB 的推送接收端点
2. WHEN STB 接收推送, THE 系统 SHALL 验证 `XHS_PUSH_SECRET` 环境变量配置的密钥，未配置则拒绝推送
3. WHEN 推送数据校验通过, THE 系统 SHALL 将笔记图片以直链模式导入指定相册（相册名由推送方指定或默认按作者名）
4. WHEN STB 管理员在导入界面点击"推送导入", THE 系统 SHALL 通过 STB 后端调用 XHS 服务的推送端点，触发爬取+推送流程
5. WHEN XHS 推送端点未配置 STB 地址, THE 系统 SHALL 返回"STB 推送地址未配置"错误
6. WHEN 推送图片 md5 已存在, THE 系统 SHALL 跳过并计入"已存在"统计
