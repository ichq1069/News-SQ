# Implementation Task List

Feature: album-tourist-upload-audit

## Tasks

- [x] **T1 数据模型变更** — Album 加 `allowTouristUpload`；Image 加 `status`/`uploaderEmail`；新增 `TouristUploadAudit` 模型
- [x] **T2 游客上传支持 albumId + email** — `images.js` `POST /api/tourist/upload` 校验开关、邮箱，创建 pending 图片
- [x] **T3 相册设置开关** — `auth.js` `PATCH /albums/:id` 放开 `allowTouristUpload`
- [x] **T4 审核接口** — `auth.js` 新增列表/通过/拒绝，幂等与权限校验
- [x] **T5 邮箱通知** — 复用 mailer，通过/拒绝各发一封邮件
- [x] **T6 身份关联** — 注册/登录后按邮箱关联历史游客图片
- [x] **T7 前端** — 相册设置开关、游客上传表单邮箱、审核队列 UI
- [x] **T8 测试** — 本地 10/10 集成测试通过
- [x] **T8 部署** — commit `1aa3e2d` → `.buildver` → tar → DEPLOY 循环 RD_EXIT=0 → 线上验证通过

## Dependencies

T1 → T2/T3/T4 → T5 → T6 → T7 → T8（T5/T6 可并行于 T4）