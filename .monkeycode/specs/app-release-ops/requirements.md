# 双端 APP 运维增强 需求

## 确认结论（2026-11-28）

1. 服务器存储：及时清理临时垃圾，避免磁盘膨胀
2. 用户 APP 登录 422：必须修复
3. 用户 APP 自动升级：对齐管理端 AppUpdater 能力
4. SQ 后台：APP 管理 + 统计页面，统一管理用户 APP 与管理 APP
5. 其余未完成事项继续推进

## EARS 需求

- WHEN 管理员打开 SQ 后台「APP 管理」页 THEN 系统 SHALL 同时展示用户端与管理端的当前版本、更新说明、下载链接与强制更新开关
- WHEN 管理员修改任一端的发布元数据并保存 THEN 系统 SHALL 持久化并使客户端检查更新接口立即生效
- WHEN 用户端 APP 启动或手动检查更新且服务端 versionCode 更高 THEN 系统 SHALL 弹出升级框并支持下载安装
- WHEN 用户端 APP 调用 `POST /api/app/login` 且提交 qq+password THEN 系统 SHALL 返回 200 或 401，SHALL NOT 因字段名返回 422
- WHEN 服务器存在明确临时垃圾（journal、/tmp 大文件、docker 构建缓存、apt 缓存）THEN 运维流程 SHALL 可安全回收，SHALL NOT 删除业务发布物与在线依赖

## 质量规则

- 登录接口兼容 `qq` 与 `username` 两种入参
- 自动升级校验包名与 versionCode，拒绝错误安装包
- 后台管理仅管理员可访问
- 旧 APK 直链保留最近版本，清理前先盘点
