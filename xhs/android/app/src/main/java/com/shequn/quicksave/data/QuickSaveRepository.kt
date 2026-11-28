package com.shequn.quicksave.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update

class QuickSaveRepository(
    private val api: ApiService,
) {
    val notesRevision = MutableStateFlow(0)

    suspend fun quickSave(text: String, accountIds: Map<String, Long> = emptyMap()): QuickSaveResponse =
        api.quickSave(QuickSaveRequest(text = text, accountIds = accountIds)).also { response ->
            AdminAppAnalytics.track("album_publish", mapOf("result" to (response.message ?: "ok")))
            if (response.saved > 0) notesRevision.update { it + 1 }
        }

    suspend fun quickAccounts(): List<QuickAccount> = api.quickAccounts().items

    suspend fun quickJobs(page: Int = 1, pageSize: Int = 30): Page<CrawlJob> =
        api.quickJobs(page, pageSize)

    suspend fun quickJob(jobId: Long): CrawlJob = api.quickJob(jobId)

    suspend fun notes(
        page: Int,
        pageSize: Int = 20,
        query: String = "",
        platform: String? = null,
    ): Page<SavedNote> = api.notes(
        page = page,
        pageSize = pageSize,
        query = query.trim().takeIf { it.isNotBlank() },
        platform = platform,
    )

    suspend fun wallAssets(
        page: Int,
        pageSize: Int = 60,
        query: String = "",
        platforms: Set<String> = emptySet(),
        cloudMarked: Boolean? = null,
        telegramSynced: Boolean? = null,
        stbPushed: Boolean? = null,
        media: String? = null,
        excludeTidied: Boolean? = null,
        tidied: Boolean? = null,
        order: String? = null,
    ): Page<WallAsset> = api.wallAssets(
        page = page,
        pageSize = pageSize,
        query = query.trim().takeIf { it.isNotBlank() },
        platforms = platforms.joinToString(",").ifBlank { null },
        cloudMarked = cloudMarked,
        telegramSynced = telegramSynced,
        stbPushed = stbPushed,
        media = media,
        excludeTidied = excludeTidied,
        tidied = tidied,
        order = order,
    )

    suspend fun startExpiredScan(limit: Int = 300): ExpiredScanResult =
        api.startExpiredScan(limit)

    suspend fun expiredScanStatus(taskId: String): ExpiredScanResult =
        api.expiredScanStatus(taskId)

    suspend fun startRepairExpiredAssets(noteIds: List<Long>): RepairExpiredResult =
        api.repairExpiredAssets(RepairExpiredRequest(noteIds))

    suspend fun repairExpiredStatus(taskId: String): RepairExpiredResult =
        api.repairExpiredStatus(taskId)

    suspend fun repairExpiredAssets(noteIds: List<Long>): RepairExpiredResult {
        val started = api.repairExpiredAssets(RepairExpiredRequest(noteIds))
        if (started.taskId.isBlank() || started.status == "done" || started.status == "failed") {
            notesRevision.update { it + 1 }
            return started
        }
        var latest = started
        var completed = latest.done
        for (attempt in 0 until 180) {
            kotlinx.coroutines.delay(if (latest.progressComplete) 400 else 1500)
            latest = api.repairExpiredStatus(started.taskId)
            if (latest.status == "done" || latest.status == "failed") {
                completed = true
                break
            }
            if (latest.progressComplete) {
                completed = true
                break
            }
        }
        if (!completed && latest.progressComplete && latest.status == "running") {
            latest = latest.copy(status = "done")
        }
        notesRevision.update { it + 1 }
        return latest
    }

    suspend fun deleteAssets(assetIds: List<Long>): BatchDeleteAssetsResponse {
        val response = api.batchDeleteAssets(BatchDeleteAssetsRequest(assetIds))
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun tidyAssets(assetIds: List<Long>): BatchTidyAssetsResponse {
        val response = api.batchTidyAssets(BatchTidyAssetsRequest(assetIds))
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun stbAlbums(): List<StbAlbum> = api.stbAlbums().albums

    suspend fun privateAssets(page: Int = 1, pageSize: Int = 60): Page<PrivateAsset> =
        api.privateAssets(page = page, pageSize = pageSize)

    suspend fun setAssetPrivate(assetId: Long, private: Boolean): AssetPrivateResponse {
        val response = api.setAssetPrivate(assetId, AssetPrivateRequest(private))
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun setAssetsPrivate(assetIds: List<Long>, private: Boolean): BatchPrivateAssetsResponse {
        val response = api.batchSetAssetsPrivate(BatchPrivateAssetsRequest(assetIds, private))
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun wechatStatsOverview(days: Int = 7, refresh: Boolean = false): WechatStatsOverview =
        api.wechatStatsOverview(days = days, refresh = if (refresh) 1 else 0)

    suspend fun wechatAlbumStats(dateFrom: String = "", dateTo: String = ""): AlbumStatsResponse =
        api.wechatAlbumStats(dateFrom = dateFrom, dateTo = dateTo)

    suspend fun pushAssetsToStb(
        items: List<WallAsset>,
        albumName: String = "",
        albumId: String = "",
    ): PushStbResponse {
        val grouped = items.groupBy { it.noteDbId }.map { (noteId, assets) ->
            PushStbImage(
                noteId = noteId,
                urls = assets.map { it.url }.distinct(),
                assetIds = assets.map { it.id },
            )
        }
        val response = api.pushNoteToStb(
            PushStbRequest(images = grouped, albumName = albumName, albumId = albumId),
        )
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun note(id: Long): SavedNote = api.note(id)

    suspend fun resolveAssetSource(assetId: Long, source: String): AssetSourceResponse =
        api.resolveAssetSource(assetId, AssetSourceRequest(source))

    suspend fun deleteNote(id: Long) {
        api.deleteNote(id)
        notesRevision.update { it + 1 }
    }

    suspend fun deleteNoteAsset(noteId: Long, assetId: Long) {
        api.deleteNoteAsset(noteId, assetId)
        notesRevision.update { it + 1 }
    }

    suspend fun trash(kind: String, page: Int = 1, pageSize: Int = 30): Page<TrashItem> =
        api.trash(kind, page, pageSize)

    suspend fun restoreNote(id: Long) {
        api.restoreNote(id)
        notesRevision.update { it + 1 }
    }

    suspend fun restoreAsset(id: Long) {
        api.restoreAsset(id)
        notesRevision.update { it + 1 }
    }

    suspend fun purgeNote(id: Long) {
        api.purgeNote(id)
        notesRevision.update { it + 1 }
    }

    suspend fun purgeAsset(id: Long) {
        api.purgeAsset(id)
        notesRevision.update { it + 1 }
    }

    suspend fun clearTrash(): ClearTrashResponse {
        val response = api.clearTrash()
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun syncVideosToTelegram(noteId: Long, delivery: String): TelegramVideoSyncResponse =
        api.syncVideosToTelegram(
            TelegramVideoSyncRequest(noteIds = listOf(noteId), delivery = delivery),
        )

    suspend fun pushNoteToStb(noteId: Long, albumName: String = "", albumId: String = ""): PushStbResponse {
        val response = api.pushNoteToStb(
            PushStbRequest(noteIds = listOf(noteId), albumName = albumName, albumId = albumId),
        )
        notesRevision.update { it + 1 }
        return response
    }

    suspend fun wechatAccounts(): List<WechatAccount> = api.wechatAccounts().items

    suspend fun wechatDrafts(accountId: Long? = null, page: Int = 1, pageSize: Int = 30): WechatDraftPage =
        api.wechatDrafts(accountId, page, pageSize)

    suspend fun createWechatDraft(
        accountId: Long,
        noteIds: List<Long>,
        articleType: String,
        limit: Int,
    ): WechatDraft = api.createWechatDraft(
        CreateWechatDraftRequest(
            accountId = accountId,
            noteIds = noteIds,
            articleType = articleType,
            limit = limit,
        ),
    )

    suspend fun submitWechatDraft(draftId: Long): WechatDraft = api.submitWechatDraft(draftId)

    suspend fun deleteWechatDraft(draftId: Long) {
        api.deleteWechatDraft(draftId)
    }

    suspend fun wechatDraft(draftId: Long): WechatDraft = api.wechatDraft(draftId)

    suspend fun saveWechatDraft(draftId: Long, payload: WechatDraftPayload): WechatDraft =
        if (draftId > 0) api.updateWechatDraft(draftId, payload) else api.createWechatDraftBlank(payload)

    suspend fun previewWechatDraft(draftId: Long, openid: String) {
        api.previewWechatDraft(draftId, PreviewWechatDraftRequest(openid.trim()))
    }

    suspend fun publishWechatDraft(draftId: Long): WechatPublishResponse =
        api.publishWechatDraft(draftId)

    suspend fun wechatMaterials(accountId: Long): List<WechatMaterial> =
        api.wechatMaterials(accountId = accountId).items

    suspend fun wechatPlatformImages(platform: String, keyword: String): List<WechatPlatformImage> =
        api.wechatPlatformImages(platform = platform, keyword = keyword).items

    suspend fun wechatStbAlbums(): List<StbAlbum> = api.wechatStbAlbums().items

    suspend fun wechatStbImages(albumId: String): List<WechatStbImage> =
        api.wechatStbImages(albumId = albumId).items

    suspend fun wechatMaterialFromUrl(
        accountId: Long,
        url: String,
        usage: String,
        filename: String,
    ): WechatMaterialResponse = api.wechatMaterialFromUrl(
        WechatMaterialFromUrlRequest(
            accountId = accountId,
            url = url,
            usage = usage,
            filename = filename,
        ),
    )

    suspend fun wechatMaterialFromAsset(
        accountId: Long,
        assetId: Long,
        usage: String,
    ): WechatMaterialResponse = api.wechatMaterialFromAsset(
        WechatMaterialFromAssetRequest(
            accountId = accountId,
            assetId = assetId,
            usage = usage,
        ),
    )

    suspend fun jobs(platform: String, page: Int = 1, pageSize: Int = 20): Page<CrawlJob> =
        api.jobs(platform, page, pageSize)

    suspend fun job(platform: String, jobId: Long): CrawlJob =
        if (platform == "quick") api.quickJob(jobId) else api.job(platform, jobId)

    suspend fun retryJob(platform: String, jobId: Long, force: Boolean = false): CrawlJob =
        if (platform == "quick") {
            api.retryQuickJob(jobId)
        } else {
            api.retryFailedJob(platform, jobId, force)
        }

    suspend fun adminStats(): List<AdminStatItem> = api.adminStats().stats

    suspend fun adminUsers(page: Int = 1, keyword: String = ""): AdminUserPage =
        api.adminUsers(AdminPageRequest(page = page, keyword = keyword))

    suspend fun adminInviteCodes(page: Int = 1): AdminInviteCodePage =
        api.adminInviteCodes(AdminPageRequest(page = page))

    suspend fun adminLogs(
        page: Int = 1,
        keyword: String = "",
        dateFrom: String = "",
        dateTo: String = "",
    ): AdminLogPage = api.adminLogs(
        AdminLogsQuery(page = page, keyword = keyword, dateFrom = dateFrom, dateTo = dateTo),
    )

    suspend fun adminReviews(
        status: String,
        page: Int = 1,
        albumId: String = "",
        keyword: String = "",
        dateFrom: String = "",
        dateTo: String = "",
    ): AdminReviewPage = api.adminReviews(
        status = status,
        page = page,
        albumId = albumId,
        keyword = keyword,
        dateFrom = dateFrom,
        dateTo = dateTo,
    )

    suspend fun adminReviewStats(): AdminReviewStats = api.adminReviewStats()

    suspend fun adminReviewBatch(
        items: List<AdminReviewKey>,
        action: String,
        reason: String = "",
    ): AdminReviewBatchResult = api.adminReviewBatch(
        AdminReviewBatchRequest(items = items, action = action, reason = reason),
    )

    suspend fun adminReview(albumId: String, imageId: String, action: String, reason: String = ""): StatusResponse =
        api.adminReview(albumId, imageId, mapOf("action" to action, "reason" to reason))

    suspend fun adminDuplicateUploads(status: String = "pending", page: Int = 1): AdminDuplicatePage =
        api.adminDuplicateUploads(status = status, page = page)

    suspend fun adminDuplicateDecision(requestId: String, action: String): StatusResponse =
        api.adminDuplicateDecision(requestId, mapOf("action" to action))

    suspend fun adminIntermediate(status: String = "", page: Int = 1): AdminIntermediatePage =
        api.adminIntermediate(status = status, page = page)

    suspend fun adminIntermediateSettings(): AdminIntermediateSettings =
        api.adminIntermediateSettings()

    suspend fun saveAdminIntermediateSettings(
        publishHour: Int,
        publishMinute: Int,
        batchSize: Int,
        autoPlanEnabled: Int? = null,
    ): AdminIntermediateSettings = api.updateAdminIntermediateSettings(
        AdminIntermediateSettingsRequest(
            publishHour = publishHour,
            publishMinute = publishMinute,
            batchSize = batchSize,
            autoPlanEnabled = autoPlanEnabled,
        ),
    )

    suspend fun deleteAdminIntermediate(itemId: Int): AdminIntermediateDeleteResult =
        api.deleteAdminIntermediate(itemId)

    suspend fun supplementAdminIntermediate(): AdminIntermediateSupplementResult =
        api.supplementAdminIntermediate()

    suspend fun retryAdminIntermediate(ids: List<Int>): AdminIntermediateRetryResult =
        api.retryAdminIntermediate(mapOf("ids" to ids))

    suspend fun adminIntermediatePlan(): AdminIntermediatePlan =
        api.adminIntermediatePlan()

    suspend fun adminIntermediatePlanPool(page: Int = 1, limit: Int = 20): AdminIntermediatePage =
        api.adminIntermediatePlanPool(page = page, limit = limit)

    suspend fun adminIntermediatePlanAuto(batchSize: Int? = null): AdminIntermediatePlanAutoResult =
        api.adminIntermediatePlanAuto(batchSize?.let { mapOf("batch_size" to it) } ?: emptyMap())

    suspend fun adminIntermediatePlanSwap(itemId: Int, replacementId: Int): AdminIntermediatePlanOpResult =
        api.adminIntermediatePlanSwap(mapOf("item_id" to itemId, "replacement_id" to replacementId))

    suspend fun adminIntermediatePlanReschedule(itemId: Int, day: String): AdminIntermediatePlanOpResult =
        api.adminIntermediatePlanReschedule(mapOf("item_id" to itemId.toString(), "day" to day))

    suspend fun adminIntermediatePlanUnschedule(itemId: Int): AdminIntermediatePlanOpResult =
        api.adminIntermediatePlanUnschedule(mapOf("item_id" to itemId))

    suspend fun albumBindings(keyword: String = ""): List<AlbumBindingItem> =
        api.albumBindings(keyword).items

    suspend fun albumBinding(bindingId: Long): AlbumBindingDetail = api.albumBinding(bindingId)

    suspend fun updateAlbumBinding(bindingId: Long, body: AlbumBindingUpdateRequest): AlbumBindingDetail =
        api.updateAlbumBinding(bindingId, body)

    suspend fun updateAlbumSettings(bindingId: Long, body: AlbumSettingsUpdateRequest): AlbumBindingDetail =
        api.updateAlbumSettings(bindingId, body)

    suspend fun albumImages(bindingId: Long, page: Int = 1): AlbumImagePage =
        api.albumImages(bindingId, page)

    suspend fun mergeAlbumNote(bindingId: Long, imageId: String, text: String): StatusResponse =
        api.mergeAlbumNote(bindingId, AlbumNoteMergeRequest(imageIds = listOf(imageId), text = text))

    suspend fun deleteAlbumImage(bindingId: Long, imageId: String): StatusResponse =
        api.deleteAlbumImage(bindingId, imageId)
}
