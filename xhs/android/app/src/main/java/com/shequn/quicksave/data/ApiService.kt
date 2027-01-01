package com.shequn.quicksave.data

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface ApiService {
    @POST("api/auth/login")
    suspend fun login(@Body credentials: Credentials): AuthPayload

    @GET("api/auth/me")
    suspend fun me(@Header("Authorization") authorization: String): User

    @GET("api/notes/thumb-settings")
    suspend fun thumbSettings(): ThumbSettingsPayload

    @POST("api/admin/app-logs/upload")
    suspend fun uploadAppLogs(@Body body: UploadAppLogsRequest): UploadAppLogsResponse

    @POST("api/quick-save")
    suspend fun quickSave(@Body body: QuickSaveRequest): QuickSaveResponse

    @GET("api/quick-save/accounts")
    suspend fun quickAccounts(): QuickAccountsResponse

    @GET("api/quick-save/jobs")
    suspend fun quickJobs(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 30,
    ): Page<CrawlJob>

    @GET("api/quick-save/jobs/{jobId}")
    suspend fun quickJob(@Path("jobId") jobId: Long): CrawlJob

    @GET("api/quick-save/jobs/failed/summary")
    suspend fun failedJobsSummary(): FailedJobsSummary

    @POST("api/quick-save/jobs/failed/retry")
    suspend fun retryFailedJobs(@Body body: RetryFailedRequest): RetryFailedResponse

    @GET("api/notes")
    suspend fun notes(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 20,
        @Query("q") query: String? = null,
        @Query("platform") platform: String? = null,
    ): Page<SavedNote>

    @GET("api/notes/assets/wall")
    suspend fun wallAssets(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 60,
        @Query("q") query: String? = null,
        @Query("platform") platform: String? = null,
        @Query("platforms") platforms: String? = null,
        @Query("cloud_marked") cloudMarked: Boolean? = null,
        @Query("telegram_synced") telegramSynced: Boolean? = null,
        @Query("stb_pushed") stbPushed: Boolean? = null,
        @Query("media") media: String? = null,
        @Query("exclude_tidied") excludeTidied: Boolean? = null,
        @Query("tidied") tidied: Boolean? = null,
        @Query("order") order: String? = null,
    ): Page<WallAsset>

    @GET("api/notes/private-assets")
    suspend fun privateAssets(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 60,
    ): Page<PrivateAsset>

    @POST("api/notes/assets/{assetId}/private")
    suspend fun setAssetPrivate(
        @Path("assetId") assetId: Long,
        @Body body: AssetPrivateRequest,
    ): AssetPrivateResponse

    @GET("api/notes/assets/expired-scan")
    suspend fun startExpiredScan(
        @Query("limit") limit: Int = 300,
    ): ExpiredScanResult

    @GET("api/notes/assets/expired-scan/{taskId}")
    suspend fun expiredScanStatus(
        @Path("taskId") taskId: String,
    ): ExpiredScanResult

    @POST("api/notes/assets/repair-expired")
    suspend fun repairExpiredAssets(@Body body: RepairExpiredRequest): RepairExpiredResult

    @GET("api/notes/assets/repair-expired/{taskId}")
    suspend fun repairExpiredStatus(
        @Path("taskId") taskId: String,
    ): RepairExpiredResult

    @POST("api/notes/assets/batch-delete")
    suspend fun batchDeleteAssets(@Body body: BatchDeleteAssetsRequest): BatchDeleteAssetsResponse

    @POST("api/notes/assets/batch-tidy")
    suspend fun batchTidyAssets(@Body body: BatchTidyAssetsRequest): BatchTidyAssetsResponse

    @POST("api/notes/assets/batch-private")
    suspend fun batchSetAssetsPrivate(@Body body: BatchPrivateAssetsRequest): BatchPrivateAssetsResponse

    @GET("api/wechat/stats/overview")
    suspend fun wechatStatsOverview(
        @Query("days") days: Int = 7,
        @Query("refresh") refresh: Int = 0,
    ): WechatStatsOverview

    @GET("api/wechat/album-bindings/stats/by-album")
    suspend fun wechatAlbumStats(
        @Query("date_from") dateFrom: String = "",
        @Query("date_to") dateTo: String = "",
    ): AlbumStatsResponse

    @POST("api/notes/assets/{assetId}/resolve-source")
    suspend fun resolveAssetSource(
        @Path("assetId") assetId: Long,
        @Body body: AssetSourceRequest,
    ): AssetSourceResponse

    @GET("api/notes/{id}")
    suspend fun note(@Path("id") id: Long): SavedNote

    @DELETE("api/notes/{id}")
    suspend fun deleteNote(@Path("id") id: Long): StatusResponse

    @DELETE("api/notes/{noteId}/assets/{assetId}")
    suspend fun deleteNoteAsset(
        @Path("noteId") noteId: Long,
        @Path("assetId") assetId: Long,
    ): StatusResponse

    @POST("api/telegram-sync/videos")
    suspend fun syncVideosToTelegram(@Body body: TelegramVideoSyncRequest): TelegramVideoSyncResponse

    @GET("api/trash")
    suspend fun trash(
        @Query("kind") kind: String,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 20,
    ): Page<TrashItem>

    @POST("api/trash/note/{id}/restore")
    suspend fun restoreNote(@Path("id") id: Long): StatusResponse

    @POST("api/trash/asset/{id}/restore")
    suspend fun restoreAsset(@Path("id") id: Long): StatusResponse

    @DELETE("api/trash/note/{id}")
    suspend fun purgeNote(@Path("id") id: Long): StatusResponse

    @DELETE("api/trash/asset/{id}")
    suspend fun purgeAsset(@Path("id") id: Long): StatusResponse

    @POST("api/trash/clear")
    suspend fun clearTrash(): ClearTrashResponse

    @POST("api/xhs/crawl/push-notes")
    suspend fun pushNoteToStb(@Body body: PushStbRequest): PushStbResponse

    @GET("api/xhs/crawl/stb-albums")
    suspend fun stbAlbums(): StbAlbumsResponse

    @GET("api/wechat/accounts")
    suspend fun wechatAccounts(): WechatAccountsResponse

    @GET("api/wechat/drafts")
    suspend fun wechatDrafts(
        @Query("account_id") accountId: Long? = null,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 20,
    ): WechatDraftPage

    @POST("api/wechat/drafts/from-notes")
    suspend fun createWechatDraft(@Body body: CreateWechatDraftRequest): WechatDraft

    @POST("api/wechat/drafts/{draftId}/submit")
    suspend fun submitWechatDraft(@Path("draftId") draftId: Long): WechatDraft

    @DELETE("api/wechat/drafts/{draftId}")
    suspend fun deleteWechatDraft(@Path("draftId") draftId: Long): StatusResponse

    @GET("api/wechat/drafts/{draftId}")
    suspend fun wechatDraft(@Path("draftId") draftId: Long): WechatDraft

    @POST("api/wechat/drafts")
    suspend fun createWechatDraftBlank(@Body body: WechatDraftPayload): WechatDraft

    @PUT("api/wechat/drafts/{draftId}")
    suspend fun updateWechatDraft(
        @Path("draftId") draftId: Long,
        @Body body: WechatDraftPayload,
    ): WechatDraft

    @POST("api/wechat/drafts/{draftId}/preview")
    suspend fun previewWechatDraft(
        @Path("draftId") draftId: Long,
        @Body body: PreviewWechatDraftRequest,
    ): StatusResponse

    @POST("api/wechat/drafts/{draftId}/publish")
    suspend fun publishWechatDraft(@Path("draftId") draftId: Long): WechatPublishResponse

    @GET("api/wechat/materials")
    suspend fun wechatMaterials(
        @Query("account_id") accountId: Long? = null,
        @Query("media_type") mediaType: String = "image",
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 40,
    ): WechatMaterialPage

    @GET("api/wechat/image-sources/platform-images")
    suspend fun wechatPlatformImages(
        @Query("platform") platform: String = "",
        @Query("keyword") keyword: String = "",
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 40,
    ): WechatPlatformImagePage

    @GET("api/wechat/image-sources/stb-albums")
    suspend fun wechatStbAlbums(): WechatImageSourceAlbums

    @GET("api/wechat/image-sources/stb-images")
    suspend fun wechatStbImages(
        @Query("album_id") albumId: String = "",
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 40,
    ): WechatStbImagePage

    @POST("api/wechat/materials/from-url")
    suspend fun wechatMaterialFromUrl(
        @Body body: WechatMaterialFromUrlRequest,
    ): WechatMaterialResponse

    @POST("api/wechat/materials/from-asset")
    suspend fun wechatMaterialFromAsset(
        @Body body: WechatMaterialFromAssetRequest,
    ): WechatMaterialResponse

    @GET("api/platforms/{platform}/jobs")
    suspend fun jobs(
        @Path("platform") platform: String,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 20,
    ): Page<CrawlJob>

    @GET("api/platforms/{platform}/jobs/{jobId}")
    suspend fun job(
        @Path("platform") platform: String,
        @Path("jobId") jobId: Long,
    ): CrawlJob

    @POST("api/platforms/{platform}/jobs/{jobId}/retry-failed")
    suspend fun retryFailedJob(
        @Path("platform") platform: String,
        @Path("jobId") jobId: Long,
        @Query("force") force: Boolean = false,
    ): CrawlJob

    @POST("api/quick-save/jobs/{jobId}/retry")
    suspend fun retryQuickJob(@Path("jobId") jobId: Long): CrawlJob

    @POST("api/stb-admin/stats")
    suspend fun adminStats(): AdminStatsResponse

    @POST("api/stb-admin/users/query")
    suspend fun adminUsers(@Body body: AdminPageRequest): AdminUserPage

    @POST("api/stb-admin/invite-codes/query")
    suspend fun adminInviteCodes(@Body body: AdminPageRequest): AdminInviteCodePage

    @POST("api/stb-admin/logs/query")
    suspend fun adminLogs(@Body body: AdminLogsQuery): AdminLogPage

    @GET("api/stb-admin/reviews")
    suspend fun adminReviews(
        @Query("status") status: String = "pending",
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 20,
        @Query("album_id") albumId: String = "",
        @Query("keyword") keyword: String = "",
        @Query("date_from") dateFrom: String = "",
        @Query("date_to") dateTo: String = "",
    ): AdminReviewPage

    @GET("api/stb-admin/reviews/stats")
    suspend fun adminReviewStats(): AdminReviewStats

    @POST("api/stb-admin/reviews/batch")
    suspend fun adminReviewBatch(@Body body: AdminReviewBatchRequest): AdminReviewBatchResult

    @GET("api/stb-admin/duplicate-uploads")
    suspend fun adminDuplicateUploads(
        @Query("status") status: String = "pending",
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 20,
    ): AdminDuplicatePage

    @POST("api/stb-admin/duplicate-uploads/{requestId}/decision")
    suspend fun adminDuplicateDecision(
        @Path("requestId") requestId: String,
        @Body body: Map<String, String>,
    ): StatusResponse

    @GET("api/stb-admin/intermediate")
    suspend fun adminIntermediate(
        @Query("status") status: String = "",
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 20,
    ): AdminIntermediatePage

    @GET("api/stb-admin/intermediate/settings")
    suspend fun adminIntermediateSettings(): AdminIntermediateSettings

    @PUT("api/stb-admin/intermediate/settings")
    suspend fun updateAdminIntermediateSettings(
        @Body body: AdminIntermediateSettingsRequest,
    ): AdminIntermediateSettings

    @DELETE("api/stb-admin/intermediate/{itemId}")
    suspend fun deleteAdminIntermediate(@Path("itemId") itemId: Int): AdminIntermediateDeleteResult

    @POST("api/stb-admin/intermediate/supplement")
    suspend fun supplementAdminIntermediate(
        @Body body: Map<String, Int> = emptyMap(),
    ): AdminIntermediateSupplementResult

    @POST("api/stb-admin/intermediate/retry")
    suspend fun retryAdminIntermediate(
        @Body body: Map<String, List<Int>>,
    ): AdminIntermediateRetryResult

    @GET("api/stb-admin/intermediate/plan")
    suspend fun adminIntermediatePlan(): AdminIntermediatePlan

    @GET("api/stb-admin/intermediate/plan/pool")
    suspend fun adminIntermediatePlanPool(
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 20,
    ): AdminIntermediatePage

    @POST("api/stb-admin/intermediate/plan/auto")
    suspend fun adminIntermediatePlanAuto(
        @Body body: Map<String, Int> = emptyMap(),
    ): AdminIntermediatePlanAutoResult

    @POST("api/stb-admin/intermediate/plan/swap")
    suspend fun adminIntermediatePlanSwap(
        @Body body: Map<String, Int>,
    ): AdminIntermediatePlanOpResult

    @POST("api/stb-admin/intermediate/plan/reschedule")
    suspend fun adminIntermediatePlanReschedule(
        @Body body: Map<String, String>,
    ): AdminIntermediatePlanOpResult

    @POST("api/stb-admin/intermediate/plan/unschedule")
    suspend fun adminIntermediatePlanUnschedule(
        @Body body: Map<String, Int>,
    ): AdminIntermediatePlanOpResult

    @GET("api/stb-admin/album-bindings")
    suspend fun albumBindings(@Query("keyword") keyword: String = ""): AlbumBindingList

    @GET("api/stb-admin/album-bindings/{bindingId}")
    suspend fun albumBinding(@Path("bindingId") bindingId: Long): AlbumBindingDetail

    @PUT("api/stb-admin/album-bindings/{bindingId}")
    suspend fun updateAlbumBinding(
        @Path("bindingId") bindingId: Long,
        @Body body: AlbumBindingUpdateRequest,
    ): AlbumBindingDetail

    @PUT("api/stb-admin/album-bindings/{bindingId}/album")
    suspend fun updateAlbumSettings(
        @Path("bindingId") bindingId: Long,
        @Body body: AlbumSettingsUpdateRequest,
    ): AlbumBindingDetail

    @GET("api/stb-admin/album-bindings/{bindingId}/images")
    suspend fun albumImages(
        @Path("bindingId") bindingId: Long,
        @Query("page") page: Int = 1,
        @Query("limit") limit: Int = 30,
    ): AlbumImagePage

    @POST("api/stb-admin/album-bindings/{bindingId}/notes/merge")
    suspend fun mergeAlbumNote(
        @Path("bindingId") bindingId: Long,
        @Body body: AlbumNoteMergeRequest,
    ): StatusResponse

    @DELETE("api/stb-admin/album-bindings/{bindingId}/images/{imageId}")
    suspend fun deleteAlbumImage(
        @Path("bindingId") bindingId: Long,
        @Path("imageId") imageId: String,
    ): StatusResponse

    @POST("api/stb-admin/reviews/{albumId}/{imageId}")
    suspend fun adminReview(
        @Path("albumId") albumId: String,
        @Path("imageId") imageId: String,
        @Body body: Map<String, String>,
    ): StatusResponse
}

interface AuthApi {
    @POST("api/auth/login")
    suspend fun login(@Body credentials: Credentials): AuthPayload

    @POST("api/auth/refresh")
    suspend fun refresh(@Body body: RefreshRequest): RefreshPayload

    @GET("api/auth/me")
    suspend fun me(@Header("Authorization") authorization: String): User

    @POST("api/auth/logout")
    suspend fun logout(@Header("Authorization") authorization: String): Response<Unit>
}
