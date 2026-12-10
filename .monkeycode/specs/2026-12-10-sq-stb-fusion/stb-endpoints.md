# STB endpoint 移植总表（P1.0）

共 188 条。状态：`[ ]` 未移植 / `[x]` 已移植。

| 状态 | 源文件:行 | 方法 | 现网完整路径 | FastAPI path |
|------|-----------|------|--------------|--------------|
| [x] | admin.js:205 | POST | `/api/admin/users` | `/api/admin/users` |
| [x] | admin.js:227 | DELETE | `/api/admin/users/:id` | `/api/admin/users/{id}` |
| [x] | admin.js:247 | PATCH | `/api/admin/users/:id` | `/api/admin/users/{id}` |
| [ ] | admin.js:325 | POST | `/api/admin/images` | `/api/admin/images` |
| [ ] | admin.js:349 | POST | `/api/admin/images/check-md5` | `/api/admin/images/check-md5` |
| [ ] | admin.js:372 | POST | `/api/admin/images/facets` | `/api/admin/images/facets` |
| [ ] | admin.js:413 | POST | `/api/admin/images/export-links` | `/api/admin/images/export-links` |
| [ ] | admin.js:453 | POST | `/api/admin/images/export-zip` | `/api/admin/images/export-zip` |
| [ ] | admin.js:573 | POST | `/api/admin/images/backfill-captured-at` | `/api/admin/images/backfill-captured-at` |
| [ ] | admin.js:603 | POST | `/api/admin/images/backfill-phash` | `/api/admin/images/backfill-phash` |
| [ ] | admin.js:679 | POST | `/api/admin/images/:id/push-notion` | `/api/admin/images/{id}/push-notion` |
| [ ] | admin.js:709 | POST | `/api/admin/images/push-notion-batch` | `/api/admin/images/push-notion-batch` |
| [ ] | admin.js:771 | PATCH | `/api/admin/images/:id` | `/api/admin/images/{id}` |
| [ ] | admin.js:825 | POST | `/api/admin/images/upcoming` | `/api/admin/images/upcoming` |
| [ ] | admin.js:890 | POST | `/api/admin/images/publish` | `/api/admin/images/publish` |
| [ ] | admin.js:920 | DELETE | `/api/admin/images/:id` | `/api/admin/images/{id}` |
| [ ] | admin.js:940 | POST | `/api/admin/images/album-check` | `/api/admin/images/album-check` |
| [ ] | admin.js:956 | POST | `/api/admin/images/batch` | `/api/admin/images/batch` |
| [x] | admin.js:1016 | POST | `/api/admin/stats` | `/api/admin/stats` |
| [x] | admin.js:1144 | POST | `/api/admin/users/create` | `/api/admin/users/create` |
| [x] | admin.js:1194 | POST | `/api/admin/invite-codes/generate` | `/api/admin/invite-codes/generate` |
| [x] | admin.js:1213 | POST | `/api/admin/invite-codes` | `/api/admin/invite-codes` |
| [x] | admin.js:1232 | GET | `/api/admin/invite-codes/export` | `/api/admin/invite-codes/export` |
| [x] | admin.js:1260 | DELETE | `/api/admin/invite-codes/:id` | `/api/admin/invite-codes/{id}` |
| [ ] | admin.js:1277 | POST | `/api/admin/albums` | `/api/admin/albums` |
| [ ] | admin.js:1323 | GET | `/api/admin/whitelist-members` | `/api/admin/whitelist-members` |
| [ ] | admin.js:1356 | GET | `/api/admin/review-summary` | `/api/admin/review-summary` |
| [x] | admin.js:1376 | GET | `/api/admin/notifications` | `/api/admin/notifications` |
| [x] | admin.js:1396 | PATCH | `/api/admin/notifications/:id/read` | `/api/admin/notifications/{id}/read` |
| [x] | admin.js:1413 | POST | `/api/admin/notifications/read-all` | `/api/admin/notifications/read-all` |
| [x] | admin.js:1426 | POST | `/api/admin/users/search` | `/api/admin/users/search` |
| [ ] | admin.js:1460 | POST | `/api/admin/albums/new` | `/api/admin/albums/new` |
| [ ] | admin.js:1511 | PUT | `/api/admin/albums/:id` | `/api/admin/albums/{id}` |
| [ ] | admin.js:1584 | DELETE | `/api/admin/albums/:id` | `/api/admin/albums/{id}` |
| [ ] | admin.js:1607 | GET | `/api/admin/tourist-uploads` | `/api/admin/tourist-uploads` |
| [ ] | admin.js:1644 | GET | `/api/admin/duplicate-uploads` | `/api/admin/duplicate-uploads` |
| [ ] | admin.js:1682 | POST | `/api/admin/duplicate-uploads/:id/decision` | `/api/admin/duplicate-uploads/{id}/decision` |
| [ ] | admin.js:1716 | GET | `/api/admin/mini-channels` | `/api/admin/mini-channels` |
| [ ] | admin.js:1725 | POST | `/api/admin/mini-channels` | `/api/admin/mini-channels` |
| [ ] | admin.js:1747 | PUT | `/api/admin/mini-channels/:id` | `/api/admin/mini-channels/{id}` |
| [ ] | admin.js:1764 | GET | `/api/admin/access-requests` | `/api/admin/access-requests` |
| [ ] | admin.js:1791 | GET | `/api/admin/agents` | `/api/admin/agents` |
| [ ] | admin.js:1817 | GET | `/api/admin/agents/:id` | `/api/admin/agents/{id}` |
| [ ] | admin.js:1838 | POST | `/api/admin/agents` | `/api/admin/agents` |
| [ ] | admin.js:1890 | PUT | `/api/admin/agents/:id` | `/api/admin/agents/{id}` |
| [ ] | admin.js:1944 | DELETE | `/api/admin/agents/:id` | `/api/admin/agents/{id}` |
| [ ] | admin.js:2100 | POST | `/api/admin/agents/:id/chat` | `/api/admin/agents/{id}/chat` |
| [ ] | admin.js:2338 | GET | `/api/admin/ai-chat/history` | `/api/admin/ai-chat/history` |
| [ ] | admin.js:2351 | DELETE | `/api/admin/ai-chat/history` | `/api/admin/ai-chat/history` |
| [ ] | admin.js:2365 | GET | `/api/admin/model-configs` | `/api/admin/model-configs` |
| [ ] | admin.js:2374 | POST | `/api/admin/model-configs` | `/api/admin/model-configs` |
| [ ] | admin.js:2410 | PUT | `/api/admin/model-configs/:id` | `/api/admin/model-configs/{id}` |
| [ ] | admin.js:2445 | DELETE | `/api/admin/model-configs/:id` | `/api/admin/model-configs/{id}` |
| [ ] | admin.js:2457 | POST | `/api/admin/model-configs/fetch-models` | `/api/admin/model-configs/fetch-models` |
| [ ] | admin.js:2493 | POST | `/api/admin/model-configs/test` | `/api/admin/model-configs/test` |
| [ ] | admin.js:2542 | GET | `/api/admin/notion/gallery` | `/api/admin/notion/gallery` |
| [ ] | admin.js:2563 | POST | `/api/admin/smtp/test` | `/api/admin/smtp/test` |
| [ ] | admin.js:2600 | GET | `/api/admin/zip-imports` | `/api/admin/zip-imports` |
| [ ] | admin.js:2623 | GET | `/api/admin/zip-imports/:token` | `/api/admin/zip-imports/{token}` |
| [ ] | admin.js:2636 | GET | `/api/admin/import-batch` | `/api/admin/import-batch` |
| [ ] | admin.js:2657 | POST | `/api/admin/import-batch` | `/api/admin/import-batch` |
| [ ] | admin.js:2683 | GET | `/api/admin/import-batch/:id` | `/api/admin/import-batch/{id}` |
| [ ] | admin.js:2703 | POST | `/api/admin/import-batch/:id/cancel` | `/api/admin/import-batch/{id}/cancel` |
| [ ] | admin.js:2718 | GET | `/api/admin/link-entries` | `/api/admin/link-entries` |
| [ ] | admin.js:2747 | DELETE | `/api/admin/link-entries/:id` | `/api/admin/link-entries/{id}` |
| [ ] | admin.js:2795 | GET | `/api/admin/link-schedules` | `/api/admin/link-schedules` |
| [ ] | admin.js:2808 | POST | `/api/admin/link-schedules` | `/api/admin/link-schedules` |
| [ ] | admin.js:2820 | PATCH | `/api/admin/link-schedules/:id` | `/api/admin/link-schedules/{id}` |
| [ ] | admin.js:2833 | POST | `/api/admin/link-schedules/:id/run` | `/api/admin/link-schedules/{id}/run` |
| [ ] | admin.js:2866 | DELETE | `/api/admin/link-schedules/:id` | `/api/admin/link-schedules/{id}` |
| [ ] | admin.js:3034 | POST | `/api/admin/albums/:albumId/images/:imageId/source-meta` | `/api/admin/albums/{albumId}/images/{imageId}/source-meta` |
| [ ] | admin.js:3074 | GET | `/api/admin/albums/:albumId/images/:imageId/telegram-original` | `/api/admin/albums/{albumId}/images/{imageId}/telegram-original` |
| [ ] | admin.js:3093 | POST | `/api/admin/albums/:albumId/images/:imageId/telegram-original` | `/api/admin/albums/{albumId}/images/{imageId}/telegram-original` |
| [ ] | admin.js:3132 | POST | `/api/admin/albums/:albumId/images/:imageId/refresh-source` | `/api/admin/albums/{albumId}/images/{imageId}/refresh-source` |
| [x] | auth.js:41 | POST | `/api/auth/config` | `/api/auth/config` |
| [x] | auth.js:85 | POST | `/api/auth/info` | `/api/auth/info` |
| [x] | auth.js:113 | POST | `/api/auth/my` | `/api/auth/my` |
| [x] | auth.js:152 | DELETE | `/api/auth/images/:id` | `/api/auth/images/{id}` |
| [x] | auth.js:169 | POST | `/api/auth/register/send-code` | `/api/auth/register/send-code` |
| [x] | auth.js:214 | POST | `/api/auth/register` | `/api/auth/register` |
| [x] | auth.js:313 | POST | `/api/auth/login` | `/api/auth/login` |
| [x] | auth.js:349 | POST | `/api/auth/send-code` | `/api/auth/send-code` |
| [x] | auth.js:379 | POST | `/api/auth/verify-code` | `/api/auth/verify-code` |
| [x] | auth.js:415 | POST | `/api/auth/reset-password` | `/api/auth/reset-password` |
| [x] | auth.js:443 | POST | `/api/auth/change-password` | `/api/auth/change-password` |
| [x] | auth.js:464 | POST | `/api/auth/user/send-code` | `/api/auth/user/send-code` |
| [x] | auth.js:495 | POST | `/api/auth/user/verify-code` | `/api/auth/user/verify-code` |
| [x] | auth.js:525 | POST | `/api/auth/albums` | `/api/auth/albums` |
| [x] | auth.js:553 | POST | `/api/auth/albums/my` | `/api/auth/albums/my` |
| [x] | auth.js:585 | GET | `/api/auth/albums/:id` | `/api/auth/albums/{id}` |
| [x] | auth.js:608 | PATCH | `/api/auth/albums/:id` | `/api/auth/albums/{id}` |
| [x] | auth.js:658 | DELETE | `/api/auth/albums/:id` | `/api/auth/albums/{id}` |
| [x] | auth.js:679 | POST | `/api/auth/albums/:id/whitelist` | `/api/auth/albums/{id}/whitelist` |
| [x] | auth.js:713 | DELETE | `/api/auth/albums/:id/whitelist/:userId` | `/api/auth/albums/{id}/whitelist/{userId}` |
| [x] | auth.js:734 | GET | `/api/auth/albums/:id/access-requests` | `/api/auth/albums/{id}/access-requests` |
| [x] | auth.js:759 | PATCH | `/api/auth/access-requests/:id` | `/api/auth/access-requests/{id}` |
| [x] | auth.js:827 | GET | `/api/auth/albums/:id/tourist-uploads` | `/api/auth/albums/{id}/tourist-uploads` |
| [x] | auth.js:919 | POST | `/api/auth/albums/:id/tourist-uploads/:imageId/approve` | `/api/auth/albums/{id}/tourist-uploads/{imageId}/approve` |
| [x] | auth.js:923 | POST | `/api/auth/albums/:id/tourist-uploads/:imageId/reject` | `/api/auth/albums/{id}/tourist-uploads/{imageId}/reject` |
| [x] | auth.js:930 | POST | `/api/auth/albums/:id/follow` | `/api/auth/albums/{id}/follow` |
| [x] | auth.js:959 | POST | `/api/auth/follow/albums` | `/api/auth/follow/albums` |
| [x] | auth.js:991 | POST | `/api/auth/follow/feed` | `/api/auth/follow/feed` |
| [x] | auth.js:1017 | PATCH | `/api/auth/images/album/batch` | `/api/auth/images/album/batch` |
| [x] | auth.js:1048 | PATCH | `/api/auth/images/:id/album` | `/api/auth/images/{id}/album` |
| [x] | auth.js:1077 | PATCH | `/api/auth/images/:id/remarks` | `/api/auth/images/{id}/remarks` |
| [x] | auth.js:1101 | POST | `/api/auth/albums/:id/notes/merge` | `/api/auth/albums/{id}/notes/merge` |
| [x] | auth.js:1139 | PATCH | `/api/auth/images/:id/tags` | `/api/auth/images/{id}/tags` |
| [x] | auth.js:1163 | PATCH | `/api/auth/images/:id/public` | `/api/auth/images/{id}/public` |
| [x] | auth.js:1183 | PATCH | `/api/auth/images/public/batch` | `/api/auth/images/public/batch` |
| [x] | auth.js:1210 | POST | `/api/auth/images/delete/batch` | `/api/auth/images/delete/batch` |
| [x] | config.js:60 | POST | `/api/admin/config` | `/api/admin/config` |
| [x] | config.js:159 | PUT | `/api/admin/config` | `/api/admin/config` |
| [x] | config.js:268 | PATCH | `/api/admin/config/default-source` | `/api/admin/config/default-source` |
| [x] | config.js:313 | GET | `/api/admin/notion-config` | `/api/admin/notion-config` |
| [x] | config.js:332 | PUT | `/api/admin/notion-config` | `/api/admin/notion-config` |
| [x] | config.js:366 | POST | `/api/admin/notion/test` | `/api/admin/notion/test` |
| [x] | config.js:379 | POST | `/api/admin/notion/create-columns` | `/api/admin/notion/create-columns` |
| [x] | config.js:398 | GET | `/api/admin/google-photos-config` | `/api/admin/google-photos-config` |
| [x] | config.js:419 | PUT | `/api/admin/google-photos-config` | `/api/admin/google-photos-config` |
| [x] | config.js:459 | POST | `/api/admin/google-photos/test` | `/api/admin/google-photos/test` |
| [x] | config.js:514 | POST | `/api/admin/storage/test` | `/api/admin/storage/test` |
| [x] | config.js:537 | POST | `/api/admin/upload-watermark` | `/api/admin/upload-watermark` |
| [x] | config.js:660 | GET | `/api/admin/proxy-config` | `/api/admin/proxy-config` |
| [x] | config.js:670 | PUT | `/api/admin/proxy-config` | `/api/admin/proxy-config` |
| [x] | config.js:711 | POST | `/api/admin/proxy/test` | `/api/admin/proxy/test` |
| [x] | display.js:198 | GET | `/api/images/display` | `/api/images/display` |
| [x] | images.js:93 | POST | `/api/images` | `/api/images` |
| [x] | images.js:1105 | POST | `/api/upload` | `/api/upload` |
| [x] | images.js:1124 | POST | `/api/tourist/upload` | `/api/tourist/upload` |
| [x] | images.js:1160 | POST | `/api/images/albums/:albumId/upload` | `/api/images/albums/{albumId}/upload` |
| [ ] | images.js:1293 | POST | `/api/upload/zip` | `/api/upload/zip` |
| [ ] | images.js:1298 | POST | `/api/tourist/upload/zip` | `/api/tourist/upload/zip` |
| [ ] | images.js:1317 | GET | `/api/upload/zip/:token` | `/api/upload/zip/{token}` |
| [x] | images.js:1347 | POST | `/api/upload-avatar` | `/api/upload-avatar` |
| [x] | logs.js:10 | POST | `/api/admin/logs` | `/api/admin/logs` |
| [x] | logs.js:52 | POST | `/api/admin/logs/stats` | `/api/admin/logs/stats` |
| [x] | logs.js:121 | DELETE | `/api/admin/logs/:id` | `/api/admin/logs/{id}` |
| [x] | logs.js:137 | DELETE | `/api/admin/logs` | `/api/admin/logs` |
| [x] | oauth.js:109 | GET | `/oauth/:type` | `/oauth/{type}` |
| [x] | oauth.js:163 | GET | `/oauth/:type/callback` | `/oauth/{type}/callback` |
| [x] | oauth.js:424 | POST | `/oauth/bind` | `/oauth/bind` |
| [x] | oauth.js:455 | POST | `/oauth/unbind` | `/oauth/unbind` |
| [ ] | parse.js:334 | GET | `/api/parse/config` | `/api/parse/config` |
| [ ] | parse.js:348 | POST | `/api/parse/` | `/api/parse/` |
| [ ] | parse.js:364 | POST | `/api/parse/admin/resolve` | `/api/parse/admin/resolve` |
| [ ] | parse.js:504 | POST | `/api/parse/store` | `/api/parse/store` |
| [ ] | parse.js:815 | POST | `/api/parse/check-imported` | `/api/parse/check-imported` |
| [ ] | parse.js:840 | POST | `/api/parse/store-urls` | `/api/parse/store-urls` |
| [ ] | parse.js:927 | POST | `/api/parse/web-import` | `/api/parse/web-import` |
| [ ] | parse.js:1080 | POST | `/api/parse/web-import/:taskId/retry` | `/api/parse/web-import/{taskId}/retry` |
| [ ] | parse.js:1120 | POST | `/api/parse/web-import/:taskId/force/:index` | `/api/parse/web-import/{taskId}/force/{index}` |
| [ ] | parse.js:1589 | POST | `/api/parse/cloud-import` | `/api/parse/cloud-import` |
| [ ] | parse.js:1699 | POST | `/api/parse/cloud-import/:taskId/cloud-done` | `/api/parse/cloud-import/{taskId}/cloud-done` |
| [ ] | parse.js:1743 | GET | `/api/parse/cloud-import/tick` | `/api/parse/cloud-import/tick` |
| [ ] | parse.js:1744 | POST | `/api/parse/cloud-import/tick` | `/api/parse/cloud-import/tick` |
| [ ] | parse.js:1747 | POST | `/api/parse/cloud-import/:taskId/retry-recheck` | `/api/parse/cloud-import/{taskId}/retry-recheck` |
| [ ] | parse.js:1812 | POST | `/api/parse/collect-links` | `/api/parse/collect-links` |
| [ ] | parse.js:1931 | POST | `/api/parse/browser` | `/api/parse/browser` |
| [ ] | parse.js:1995 | POST | `/api/parse/google-photos` | `/api/parse/google-photos` |
| [ ] | parse.js:2239 | GET | `/api/parse/xhs-import/config` | `/api/parse/xhs-import/config` |
| [ ] | parse.js:2257 | POST | `/api/parse/xhs-import/resolve` | `/api/parse/xhs-import/resolve` |
| [ ] | parse.js:2333 | POST | `/api/parse/xhs-import/commit` | `/api/parse/xhs-import/commit` |
| [ ] | parse.js:2448 | GET | `/api/parse/xhs-import/albums` | `/api/parse/xhs-import/albums` |
| [ ] | parse.js:2564 | POST | `/api/parse/xhs-import/receive` | `/api/parse/xhs-import/receive` |
| [ ] | parse.js:2736 | POST | `/api/parse/xhs-import/push` | `/api/parse/xhs-import/push` |
| [ ] | parse.js:2779 | GET | `/api/parse/xhs-import/receive-records` | `/api/parse/xhs-import/receive-records` |
| [x] | public.js:103 | POST | `/api/public/users/:userId` | `/api/public/users/{userId}` |
| [x] | public.js:118 | GET | `/api/public/albums/by-domain` | `/api/public/albums/by-domain` |
| [x] | public.js:154 | POST | `/api/public/users/:userId/albums` | `/api/public/users/{userId}/albums` |
| [x] | public.js:178 | GET | `/api/public/albums/allow-tourist-upload` | `/api/public/albums/allow-tourist-upload` |
| [x] | public.js:200 | POST | `/api/public/albums` | `/api/public/albums` |
| [x] | public.js:249 | POST | `/api/public/albums/:albumId/session` | `/api/public/albums/{albumId}/session` |
| [x] | public.js:276 | POST | `/api/public/albums/:albumId/stay` | `/api/public/albums/{albumId}/stay` |
| [x] | public.js:302 | POST | `/api/public/albums/:albumId/view` | `/api/public/albums/{albumId}/view` |
| [x] | public.js:334 | POST | `/api/public/albums/:albumId/unlock` | `/api/public/albums/{albumId}/unlock` |
| [x] | public.js:367 | POST | `/api/public/albums/:albumId/access-request` | `/api/public/albums/{albumId}/access-request` |
| [x] | public.js:422 | POST | `/api/public/albums/:albumId/images` | `/api/public/albums/{albumId}/images` |
| [x] | public.js:534 | POST | `/api/public/albums/:albumId/daily-counts` | `/api/public/albums/{albumId}/daily-counts` |
| [x] | public.js:618 | POST | `/api/public/albums/:albumId/images/:imageId/broken` | `/api/public/albums/{albumId}/images/{imageId}/broken` |
| [x] | public.js:673 | POST | `/api/public/albums/:albumId/broken-images` | `/api/public/albums/{albumId}/broken-images` |
| [x] | public.js:715 | POST | `/api/public/albums/:albumId/notes` | `/api/public/albums/{albumId}/notes` |
| [x] | storageGroups.js:18 | GET | `/api/admin/storage-groups/` | `/api/admin/storage-groups/` |
| [x] | storageGroups.js:40 | POST | `/api/admin/storage-groups/` | `/api/admin/storage-groups/` |
| [x] | storageGroups.js:62 | PATCH | `/api/admin/storage-groups/:id` | `/api/admin/storage-groups/{id}` |
| [x] | storageGroups.js:95 | DELETE | `/api/admin/storage-groups/:id` | `/api/admin/storage-groups/{id}` |
| [x] | unified.js:131 | GET | `/api/admin/unified/stats` | `/api/admin/unified/stats` |
| [x] | unified.js:177 | POST | `/api/admin/unified/album-views` | `/api/admin/unified/album-views` |
| [x] | unified.js:213 | POST | `/api/admin/unified/albums` | `/api/admin/unified/albums` |
