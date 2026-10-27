# 视频库封面修复实施计划

## 前置

- 读取 `.trellis/spec/xhs-frontend/frontend/guidelines.md` 与 `.trellis/spec/xhs-backend/backend/guidelines.md`。
- 确认工作区没有与本任务冲突的未提交改动：`git status --short xhs/frontend/src/pages/platforms/xhs/library-page.tsx xhs/backend/app/api/platforms/xhs/crawl.py`。

## 步骤

- [x] 1. 前端视频卡片数据结构增加 `cover` 字段，取 `getSavedNoteCoverUrl(note)`。
- [x] 2. 前端卡片渲染改为封面 `<img>` + 播放角标；增加 `onError` 两级回退（抽帧 → 占位）。
- [x] 3. `getRawNoteType` 增加视频资产回退，raw 无类型时返回 `video`。
- [x] 4. 后端 `_raw_with_metrics` 补齐 `cover_url`、`image_urls`、`video_url`、`type`，保留 raw 原值优先。
- [x] 5. 后端 `_save_normalized_notes` 改为先写图片资产，再写视频资产。
- [x] 6. 增加后端用例：视频 + 封面归一化数据保存后同时存在 image/video 资产，序列化 `cover_url` 非空。
- [x] 7. 运行前端类型检查与后端定向测试。
- [ ] 8. 人工打开内容库视频库，验证有封面、无封面、封面失败三种卡片。
- [x] 9. 运行 `trellis-check` 自查并修复发现的问题。

## 验证命令

```bash
# 前端类型检查（受管后台终端）
cd /workspace/xhs/frontend && npx tsc --noEmit
```

```bash
# 后端定向测试
cd /workspace/xhs && python3 -m pytest tests/backend/test_api.py -q -k "note and (save or asset or serialize)"
```

```bash
# 小程序无关，跳过
```

## 审查门

- 前端改动后先自查一次选择逻辑与框选是否仍绑定在卡片根节点。
- 后端改动后确认没有删除或重建既有资产。
- 全部验证通过后交给 `trellis-check`；未获用户确认不提交、不推送。

## 回滚点

- 前端异常：只回滚 `library-page.tsx`。
- 后端异常：只回滚 `crawl.py` 与新增测试。
- 无数据库迁移，无数据回滚需求。
