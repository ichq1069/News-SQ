# 技术设计：一刻相册 + 版权 + 套壳

Status: Confirmed

## 1. 一刻相册出站同步

### 数据模型（`models/yike_sync.py`）

**YikeSyncSetting** `yike_sync_settings`
- `id`, `user_id`（nullable unique，对标 TelegramSetting）
- `enabled: bool` 默认 False
- `auto_sync: bool` 默认 False
- `sync_stb: bool` 默认 True
- `sync_sq: bool` 默认 True
- `cookie_encrypted: Text` 默认 ""
- `cookie_masked: String(64)` 默认 ""
- `album_id: String(64)` 默认 `3633993379688873735`
- `last_error: Text` 默认 ""
- `last_sync_at: DateTime` nullable
- `updated_at`

**YikeSyncItem** `yike_sync_items`（去重）
- `id`, `setting_id` FK
- `source_type: String(16)` — `note` | `stb`
- `source_key: String(128)` — note asset id 或 stb url/md5
- `status: String(16)` — `pending` | `synced` | `failed`
- `fsid: BigInteger` nullable（成功后回填）
- `error: Text` 默认 ""
- `created_at`, `updated_at`
- UNIQUE(setting_id, source_type, source_key)

### 服务 `services/yike_sync.py`

API（Alist `drivers/baidu_photo`）：
```
BASE = https://photo.baidu.com/youai
GET  {BASE}/user/v1/getuinfo
GET  https://pan.baidu.com/api/gettemplatevariable?fields=["bdstoken","token","uk"]
POST {BASE}/file/v1/precreate          form + bdstoken
POST https://c3.pcs.baidu.com/rest/2.0/pcs/superfile2   分片
POST {BASE}/file/v1/create             form + bdstoken
GET  {BASE}/album/v1/addfile           album_id + list=[{"fsid":n}]
GET  {BASE}/album/v1/listfile          去重可选
```
Cookie 全量放进 `Cookie` 头；`errno!=0` 抛错（50805/50820/50100 映射可读文案）。

分片：DEFAULT=4MiB，Slice=256KiB；content-md5 / slice-md5 / block_list 与 Alist 一致；`EncryptMd5` 仅在需要时使用（precreate 直接用 hex md5，与 driver 一致）。

函数：
- `get_setting_row(db, user_id=None, create=True)`
- `serialize_setting(row)` → cookie_masked、has_cookie、开关、album_id、last_error、last_sync_at
- `save_setting(db, *, user_id, ...)` 部分更新；`cookie` 为空串表示不改；masked 值（`****`）跳过
- `get_cookie(row)` → decrypt_text
- `upload_image_to_album(cookie, album_id, filename, content) -> fsid`
- `run_sync(db, *, user_id, trigger, note_ids=None, force=False) -> stats`
- `maybe_auto_sync(user_id, *, note_ids=None)` — 开关关/无 cookie 则 None；失败仅 log

去重：同步前 insert/lookup `yike_sync_items`；成功标 synced；失败标 failed（可 force 重试）。

### API `api/yike_sync.py`
- `GET  /api/settings/yike` — serialize
- `PUT  /api/settings/yike` — save
- `POST /api/yike-sync/run` — 手动同步 `{force?: bool}`
- `GET  /api/yike-sync/status` — settings 摘要 + 未同步计数

main.py 注册：`app.include_router(yike_sync.settings_router, prefix="/api")` + `app.include_router(yike_sync.router, prefix="/api")`。

### 自动触发
在 `cloud_poller` 与 `quick_save` 已调用 `telegram.maybe_auto_sync` 的位置旁，追加 `yike.maybe_auto_sync`（同 user_id、同 note_ids）。

### 前端 `pages/settings/yike-sync-page.tsx`
对标 telegram-sync-page：Form 读写 Cookie（Password，placeholder=masked）、album_id、enabled/auto_sync/sync_stb/sync_sq；按钮「测试保存」「立即同步」；路由 `/settings/yike-sync`；菜单进 app-shell + menu-prefs。

## 2. 版权说明

存储：扩展 `WechatDraftConfig.strategy` JSON（避免新表）：
```json
{
  "copyright_enabled": true,
  "copyright_ids": [1, 2],
  "copyright_texts": [
    {"id": 1, "text": "本文使用素材均来源于公开社交平台，请谨慎识别。", "enabled": true},
    {"id": 2, "text": "专注分享型男…（全文见预置）", "enabled": true}
  ],
  "mockup_mode": "lock",
  "mockup_enabled": true,
  "delete_local_after_draft": true
}
```

预置（首次 get/save 时若无 copyright_texts 则写入）：
1. `本文使用素材均来源于公开社交平台，请谨慎识别。`
2. `专注分享型男、体育生荷尔蒙壁纸，适配手机与电脑，捕捉充满张力的氛围感画面。所有壁纸素材均来源于网络，仅作壁纸欣赏使用。图中人物并非博主本人，不存在冒用形象、虚构身份情况，版权归原作者所有，请理性看待、谨慎使用，切勿将画面形象与账号主体混淆。`

插入：`attach_copyright_to_articles(articles, texts)` 在 `attach_date_qr_to_articles` 之后调用；HTML：
```html
<p style="text-align:center;margin:12px 0 0;color:#8a8f99;font-size:12px;line-height:1.6;">{text}</p>
```
blocks 若为 list 则追加 `{"type":"text","text":text,"align":"center"}`（或直接进 content_html）。

`get_draft_config` / `save_draft_config` 透传 strategy 原样（已有），补默认版权预置逻辑。

## 3. 套壳 + 删本地 + AI 标题

### `services/wechat/mockup_shell.py`
`render_mockup_shell(content: bytes, mode: str = "lock") -> bytes`

PIL 实现「iPhone 锁屏」简化版：
- 画布 1200×1600（JPEG q88）
- 背景：原图 cover 放大 + 高斯模糊 + 暗色遮罩
- 机身：居中圆角矩形（深灰 #1a1a1a），内屏圆角嵌入原图（cover 裁剪）
- mode=`lock`：顶部状态栏时间「9:41」+ 底部圆角 home indicator
- mode=`bare`：仅机身+屏，无状态栏
- mode=`home`：屏内底部半透明 dock 条
- mode=`chat`：屏内几条半透明气泡占位
- mode=`redpacket`：屏内中央红色圆角卡片占位
- mode 未知 → 按 lock

失败（解码失败等）→ 返回原 content（不阻断上传）。

### 插入点（drafts.py）
`_asset_material` / `_resolve_item_material` 在 `upload_material` 前：
```python
cfg = _mockup_cfg(db, account)  # 读 strategy
if cfg.get("mockup_enabled", True):
    content = render_mockup_shell(content, cfg.get("mockup_mode") or "lock")
```

`create_from_image_items`、`create_auto_from_albums` 在 `db.commit()` 成功后：
```python
if strategy.get("delete_local_after_draft", True):
    _delete_local_assets(recorded_asset_ids)
```
`_delete_local_assets`：对 NoteAsset 按 id 查 `local_path`，unlink 磁盘文件（storage/media 下），`local_path=""`；文件不存在忽略。

### AI 标题 `generate_ai_subtitle`
prompt 替换为：
```
业务日 {day}。根据这些图片，写一个不超过7个字的中文副标题（可含标点）。
可用词：型男、体育生、荷尔蒙等；措辞克制、不引导遐想、不绑定博主本人。
风格二选一：短句清爽款 或 柔和氛围感款。
不得与以下标题模板重复：{templates}
只输出副标题本身，不要引号、解释或换行。
```
`templates` 取该用户 WechatDraftTemplate.title_template + WechatDraftSchedule.title_template 去重非空，截断 200 字。

## 4. 测试

- `test_yike_sync.py`：serialize mask、save cookie、upload 分片 mock（monkeypatch httpx）、去重、maybe_auto_sync 开关
- `test_draft_copyright_mockup.py`：预置版权、attach 居中 HTML、mockup render 非空且 ≠ 原 bytes、delete_local 清路径、AI prompt 含约束关键词（直接读函数源/或 mock requests 断言 payload）

## 5. 部署

1. 后端文件 scp → `/opt/xhs`（从 `/workspace/xhs` 打无前缀 tar）→ md5 → restart
2. `Base.metadata.create_all(checkfirst=True)` 建新表（勿跑 alembic upgrade）
3. 前端：本地 tsc → scp `src`+`config` → 服务器 `npm run build`
4. commit push Gitee
