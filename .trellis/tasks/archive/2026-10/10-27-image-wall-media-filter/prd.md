# 图片墙按图文/视频筛选

## Goal

App 图片墙支持在「全部 / 图文 / 视频」之间切换，只展示对应来源笔记的图片；后端图片墙接口提供等价筛选，分页与总数同步生效。

## Requirements

- R1 后端 `GET /api/notes/assets/wall` 新增可选参数 `media`，取值 `image` 或 `video`。
- R2 `media=video` 仅返回「含未删除视频资产」的笔记下的图片资产（视频笔记，多为封面图）。
- R3 `media=image` 仅返回「不含未删除视频资产」的笔记下的图片资产（纯图文笔记）。
- R4 不传 `media` 时行为与现状一致；传入非法值返回 422。
- R5 `total`、分页、排序与筛选后的结果集一致；既有筛选（平台、云存、TG、STB、关键词）可与 `media` 叠加。
- R6 App 图片墙顶部新增「全部 / 图文 / 视频」筛选项，切换后回到第 1 页、清空已选，并保留其他筛选条件。
- R7 筛选状态下，勾选、删除、加入私密库、推送 STB 等操作仍作用于当前结果集。

## Constraints

- 视频笔记判定以资产为准：笔记存在 `asset_type='video'` 且 `deleted_at IS NULL` 的资产即为视频笔记。
- 保持旧版 App 兼容：不带 `media` 的请求不受影响。
- 不改动现有接口的响应字段结构。
- 后端改动遵循 `.trellis/spec/xhs-backend/backend/` 的分层与部署约定。

## Acceptance Criteria

- [x] AC1 `media=video` 返回的每条图片资产，其所属笔记都有未删除视频资产。
- [x] AC2 `media=image` 返回的每条图片资产，其所属笔记都没有未删除视频资产。
- [x] AC3 不传 `media` 时结果与改动前一致；`media=xxx` 返回 422。
- [x] AC4 带 `media` 时 `total` 等于筛选后的图片资产总数，翻页不重复、不遗漏。
- [x] AC5 App 图片墙出现「全部 / 图文 / 视频」，切换生效并重置分页与选择。
- [ ] AC6 App 在筛选状态下可完成选择、删除、加私密、推送 STB（代码核对通过，待真机验证）。
- [x] AC7 `python3 -m py_compile` 与新增后端测试通过；App `assembleDebug` 构建通过。

## Out of Scope

- 网页端与小程序的图片墙筛选。
- 视频资产本身的浏览入口（现有图片墙只返回图片资产）。
- 新增数据库字段或迁移。
