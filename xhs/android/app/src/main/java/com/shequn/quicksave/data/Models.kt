package com.shequn.quicksave.data

import com.google.gson.annotations.SerializedName

data class Credentials(
    val username: String,
    val password: String,
)

data class RefreshRequest(
    @SerializedName("refresh_token") val refreshToken: String,
)

data class User(
    val id: Long = 0,
    val username: String = "",
    val role: String = "user",
)

data class AuthPayload(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("refresh_token") val refreshToken: String? = null,
    @SerializedName("token_type") val tokenType: String = "bearer",
    val user: User? = null,
)

data class RefreshPayload(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("token_type") val tokenType: String = "bearer",
)

data class QuickSaveRequest(
    val text: String,
    val save: Boolean = true,
    @SerializedName("account_ids") val accountIds: Map<String, Long> = emptyMap(),
)

data class QuickAccount(
    val id: Long = 0,
    val platform: String = "",
    @SerializedName("sub_type") val subType: String = "",
    val nickname: String = "",
    @SerializedName("avatar_url") val avatarUrl: String = "",
    val status: String = "",
    @SerializedName("status_message") val statusMessage: String = "",
    val usable: Boolean = true,
)

data class QuickAccountsResponse(
    val items: List<QuickAccount> = emptyList(),
)

data class QuickSaveAccount(
    val id: Long = 0,
    val nickname: String = "",
    val status: String = "",
)

data class QuickSaveResult(
    val platform: String = "",
    @SerializedName("platform_label") val platformLabel: String = "",
    @SerializedName("original_url") val originalUrl: String = "",
    @SerializedName("resolved_url") val resolvedUrl: String = "",
    val status: String = "",
    val error: String = "",
    @SerializedName("note_id") val noteId: String = "",
    val title: String = "",
    @SerializedName("author_name") val authorName: String = "",
    @SerializedName("cover_url") val coverUrl: String = "",
    val account: QuickSaveAccount? = null,
    val created: Int = 0,
    val skipped: Int = 0,
    @SerializedName("job_id") val jobId: Long? = null,
    @SerializedName("job_platform") val jobPlatform: String = "",
    @SerializedName("note_db_id") val noteDbId: Long? = null,
    val message: String = "",
    @SerializedName("created_at") val createdAt: String = "",
    val progress: Int = 0,
)

data class QuickSaveResponse(
    val results: List<QuickSaveResult> = emptyList(),
    val total: Int = 0,
    val saved: Int = 0,
    val skipped: Int = 0,
    val failed: Int = 0,
    val message: String = "",
)

data class Page<T>(
    val items: List<T> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 20,
)

data class Tag(
    val id: Long = 0,
    val name: String = "",
    val color: String? = null,
)

data class SavedNote(
    val id: Long = 0,
    val platform: String = "",
    @SerializedName("platform_account_id") val platformAccountId: Long = 0,
    @SerializedName("note_id") val noteId: String = "",
    val title: String = "",
    val content: String = "",
    @SerializedName("author_name") val authorName: String = "",
    @SerializedName("author_id") val authorId: String? = null,
    @SerializedName("cover_url") val coverUrl: String = "",
    @SerializedName("asset_urls") val assetUrls: List<String>? = null,
    val assets: List<NoteAsset>? = null,
    @SerializedName("video_url") val videoUrl: String? = null,
    @SerializedName("created_at") val createdAt: String = "",
    @SerializedName("cloud_marked") val cloudMarked: Boolean = false,
    @SerializedName("stb_pushed") val stbPushed: Boolean = false,
    @SerializedName("stb_pushed_at") val stbPushedAt: String? = null,
    val tags: List<Tag>? = null,
)

data class NoteAsset(
    val id: Long = 0,
    @SerializedName("note_id") val noteId: Long = 0,
    @SerializedName("asset_type") val assetType: String = "",
    val url: String = "",
    @SerializedName("local_path") val localPath: String = "",
    @SerializedName("download_url") val downloadUrl: String? = null,
    @SerializedName("sort_order") val sortOrder: Int = 0,
    @SerializedName("cloud_marked") val cloudMarked: Boolean = false,
    @SerializedName("telegram_synced") val telegramSynced: Boolean = false,
)

val PLATFORM_LABELS = mapOf(
    "xhs" to "小红书",
    "douyin" to "抖音",
    "weibo" to "微博",
    "x" to "X",
    "twitter" to "X",
    "instagram" to "Instagram",
    "ins" to "Instagram",
    "wx" to "公众号",
    "weixin" to "公众号",
)

fun platformLabel(platform: String): String =
    PLATFORM_LABELS[platform.lowercase()] ?: platform.ifBlank { "未知平台" }

private val SUPPORTED_SHARE_HOSTS = listOf(
    "xhslink.com",
    "xiaohongshu.com",
    "v.douyin.com",
    "douyin.com",
    "iesdouyin.com",
    "t.cn",
    "weibo.com",
    "weibo.cn",
    "t.co",
    "x.com",
    "twitter.com",
    "instagram.com",
    "instagr.am",
    "mp.weixin.qq.com",
    "weixin.qq.com",
)

private val SHARE_URL_PATTERN = Regex("""https?://([^/\s?#]+)""", RegexOption.IGNORE_CASE)

fun isSupportedShareLink(text: String): Boolean {
    if (text.isBlank()) return false
    return SHARE_URL_PATTERN.findAll(text).any { match ->
        val host = match.groupValues[1].substringBefore(':').lowercase()
        host.isNotBlank() && SUPPORTED_SHARE_HOSTS.any { host == it || host.endsWith(".$it") }
    }
}

fun sourceUrl(platform: String, noteId: String): String = when (platform.lowercase()) {
    "xhs" -> "https://www.xiaohongshu.com/explore/$noteId"
    "douyin" -> "https://www.douyin.com/video/$noteId"
    "weibo" -> "https://m.weibo.cn/detail/$noteId"
    "x", "twitter" -> "https://x.com/i/status/$noteId"
    "instagram", "ins" -> "https://www.instagram.com/p/$noteId/"
    "wx", "weixin" -> "https://mp.weixin.qq.com/s/$noteId"
    else -> ""
}


data class CrawlJob(
    val id: Long = 0,
    @SerializedName("account_id") val accountId: Long = 0,
    val platform: String = "",
    @SerializedName("display_platform") val displayPlatform: String = "",
    @SerializedName("note_db_id") val noteDbId: Long? = null,
    val username: String = "",
    val status: String = "",
    val total: Int = 0,
    val succeeded: Int = 0,
    val failed: Int = 0,
    val skipped: Int = 0,
    val error: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("started_at") val startedAt: String? = null,
    @SerializedName("finished_at") val finishedAt: String? = null,
    val title: String = "",
    @SerializedName("cover_url") val coverUrl: String = "",
    @SerializedName("image_count") val imageCount: Int = 0,
    @SerializedName("author_name") val authorName: String = "",
    @SerializedName("result_status") val resultStatus: String = "",
    @SerializedName("account_nickname") val accountNickname: String = "",
    val items: List<CrawlJobItem>? = null,
    @SerializedName("progress") val serverProgress: Int? = null,
) {
    val processed: Int get() = succeeded + failed + skipped
    val active: Boolean get() = status == "pending" || status == "running"
    val progress: Float
        get() = when {
            serverProgress != null -> (serverProgress.coerceIn(0, 100) / 100f)
            total <= 0 -> if (active) 0f else 1f
            else -> (processed.toFloat() / total).coerceIn(0f, 1f)
        }
}

data class CrawlJobItem(
    val id: Long = 0,
    val shortcode: String = "",
    val url: String = "",
    val status: String = "",
    @SerializedName("note_id") val noteId: Long? = null,
    val error: String = "",
)

data class PlatformJob(
    val platform: String,
    val job: CrawlJob,
)

data class FailedJobGroup(
    val error: String = "",
    val count: Int = 0,
    @SerializedName("job_ids") val jobIds: List<Long> = emptyList(),
    @SerializedName("latest_created_at") val latestCreatedAt: String = "",
)

data class FailedJobsSummary(
    val total: Int = 0,
    val retryable: Int = 0,
    val groups: List<FailedJobGroup> = emptyList(),
)

data class RetryFailedRequest(
    @SerializedName("max_count") val maxCount: Int = 50,
    @SerializedName("error_keyword") val errorKeyword: String = "",
)

data class RetryFailedResponse(
    val retried: Int = 0,
    val skipped: Int = 0,
)


data class TrashItem(
    val kind: String = "",
    val id: Long = 0,
    @SerializedName("note_id") val noteId: Long = 0,
    val platform: String = "",
    val title: String = "",
    @SerializedName("author_name") val authorName: String = "",
    @SerializedName("asset_count") val assetCount: Int = 0,
    @SerializedName("note_title") val noteTitle: String = "",
    @SerializedName("asset_type") val assetType: String = "",
    val url: String = "",
    @SerializedName("local_path") val localPath: String = "",
    @SerializedName("cloud_marked") val cloudMarked: Boolean = false,
    @SerializedName("deleted_at") val deletedAt: String = "",
)

data class StatusResponse(
    val id: Long = 0,
    val status: String = "",
)

data class ClearTrashResponse(
    val succeeded: Int = 0,
    val failed: Int = 0,
    val reasons: List<String> = emptyList(),
    @SerializedName("cleared_at") val clearedAt: String = "",
)


data class StbAlbum(
    val id: String = "",
    val name: String = "",
)

data class StbAlbumsResponse(
    val albums: List<StbAlbum> = emptyList(),
)

data class PrivateAsset(
    val id: Long = 0,
    @SerializedName("note_id") val noteId: Long = 0,
    @SerializedName("asset_type") val assetType: String = "",
    val url: String = "",
    @SerializedName("note_title") val noteTitle: String = "",
    @SerializedName("private_at") val privateAt: String = "",
    @SerializedName("telegram_synced") val telegramSynced: Boolean = false,
)

data class AssetPrivateRequest(
    val private: Boolean = true,
)

data class AssetPrivateResponse(
    val id: Long = 0,
    val private: Boolean = false,
)

data class BatchPrivateAssetsRequest(
    @SerializedName("asset_ids") val assetIds: List<Long>,
    val private: Boolean = true,
)

data class BatchPrivateAssetsResponse(
    val updated: Int = 0,
    val matched: Int = 0,
    val private: Boolean = false,
)

data class PushStbImage(
    @SerializedName("note_id") val noteId: Long,
    val urls: List<String> = emptyList(),
    @SerializedName("asset_ids") val assetIds: List<Long> = emptyList(),
)

data class PushStbRequest(
    @SerializedName("note_ids") val noteIds: List<Long> = emptyList(),
    val images: List<PushStbImage> = emptyList(),
    @SerializedName("album_name") val albumName: String = "",
    @SerializedName("album_id") val albumId: String = "",
)

data class PushStbResponse(
    val pushed: Int = 0,
    val skipped: Int = 0,
    val failed: Int = 0,
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("notes_count") val notesCount: Int = 0,
)


data class WallAsset(
    val id: Long = 0,
    @SerializedName("note_db_id") val noteDbId: Long = 0,
    @SerializedName("note_id") val noteId: String = "",
    val platform: String = "",
    val title: String = "",
    @SerializedName("author_name") val authorName: String = "",
    val url: String = "",
    @SerializedName("media_type") val mediaType: String = "image",
    @SerializedName("video_url") val videoUrl: String = "",
    @SerializedName("sort_order") val sortOrder: Int = 0,
    @SerializedName("cloud_marked") val cloudMarked: Boolean = false,
    @SerializedName("telegram_synced") val telegramSynced: Boolean = false,
    @SerializedName("stb_pushed") val stbPushed: Boolean = false,
    @SerializedName("tidied") val tidied: Boolean = false,
    @SerializedName("created_at") val createdAt: String = "",
) {
    val isVideo: Boolean get() = mediaType == "video"
}

data class ExpiredAssetItem(
    @SerializedName("asset_id") val assetId: Long = 0,
    @SerializedName("note_id") val noteId: Long = 0,
    @SerializedName("note_title") val noteTitle: String = "",
    val url: String = "",
    val status: Int? = null,
    val reason: String = "",
)

data class ExpiredScanResult(
    val status: String = "",
    @SerializedName("task_id") val taskId: String = "",
    val error: String = "",
    val scanned: Int = 0,
    val broken: Int = 0,
    val notes: Int = 0,
    @SerializedName("elapsed_ms") val elapsedMs: Int = 0,
    @SerializedName("note_ids") val noteIds: List<Long> = emptyList(),
    val items: List<ExpiredAssetItem> = emptyList(),
)

data class RepairExpiredRequest(
    @SerializedName("note_ids") val noteIds: List<Long> = emptyList(),
)

data class RepairExpiredResult(
    val status: String = "",
    @SerializedName("task_id") val taskId: String = "",
    val error: String = "",
    val total: Int = 0,
    val processed: Int = 0,
    val progress: Int = 0,
    val notes: Int = 0,
    val updated: Int = 0,
    @SerializedName("failed_notes") val failedNotes: List<Long> = emptyList(),
    val remaining: Int = 0,
) {
    val progressComplete: Boolean get() = total > 0 && processed >= total
    val done: Boolean get() =
        status == "done" || status == "failed" || (status == "running" && progressComplete)
    val running: Boolean get() = status == "running" && !done
}

data class BatchDeleteAssetsRequest(
    @SerializedName("asset_ids") val assetIds: List<Long>,
)

data class BatchDeleteAssetsResponse(
    val deleted: Int = 0,
    val status: String = "",
)

data class BatchTidyAssetsRequest(
    @SerializedName("asset_ids") val assetIds: List<Long>,
)

data class BatchTidyAssetsResponse(
    val updated: Int = 0,
    val matched: Int = 0,
)

data class TelegramVideoSyncRequest(
    @SerializedName("note_ids") val noteIds: List<Long>,
    val delivery: String = "server",
    val force: Boolean = false,
)

data class TelegramVideoSyncResponse(
    val ok: Boolean = false,
    @SerializedName("batch_id") val batchId: Long = 0,
    val queued: Int = 0,
)


data class AssetSourceRequest(
    @SerializedName("source") val source: String,
)

data class AssetSourceResponse(
    @SerializedName("ok") val ok: Boolean = false,
    @SerializedName("url") val url: String? = null,
    @SerializedName("error") val error: String? = null,
    @SerializedName("source") val source: String? = null,
)

data class WechatAccount(
    val id: Long = 0,
    val name: String = "",
    @SerializedName("app_id") val appId: String = "",
    @SerializedName("account_type") val accountType: String = "service",
    @SerializedName("original_id") val originalId: String = "",
    val enabled: Boolean = false,
    @SerializedName("last_error") val lastError: String = "",
    @SerializedName("last_checked_at") val lastCheckedAt: String? = null,
)

data class WechatAccountsResponse(
    val items: List<WechatAccount> = emptyList(),
)

data class WechatDraftImage(
    @SerializedName("mediaId") val mediaId: String = "",
    val url: String = "",
    val caption: String = "",
)

data class WechatDraftBlock(
    val id: String = "",
    val type: String = "text",
    val text: String = "",
    val images: List<WechatDraftImage> = emptyList(),
    val columns: Int = 3,
    val html: String = "",
)

data class WechatDraftArticle(
    @SerializedName("sort_order") val sortOrder: Int = 0,
    val title: String = "",
    val author: String = "",
    val digest: String = "",
    @SerializedName("content_html") val contentHtml: String = "",
    @SerializedName("thumb_media_id") val thumbMediaId: String = "",
    @SerializedName("content_source_url") val contentSourceUrl: String = "",
    @SerializedName("need_open_comment") val needOpenComment: Boolean = false,
    @SerializedName("only_fans_can_comment") val onlyFansCanComment: Boolean = false,
    @SerializedName("image_media_ids") val imageMediaIds: List<String> = emptyList(),
    @SerializedName("image_urls") val imageUrls: List<String> = emptyList(),
    val blocks: List<WechatDraftBlock> = emptyList(),
)

data class WechatDraft(
    val id: Long = 0,
    @SerializedName("account_id") val accountId: Long = 0,
    @SerializedName("media_id") val mediaId: String = "",
    @SerializedName("article_type") val articleType: String = "news",
    val title: String = "",
    val digest: String = "",
    @SerializedName("article_count") val articleCount: Int = 0,
    val status: String = "local",
    @SerializedName("wx_error_code") val wxErrorCode: Int? = null,
    @SerializedName("wx_error_message") val wxErrorMessage: String = "",
    @SerializedName("published_url") val publishedUrl: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("updated_at") val updatedAt: String? = null,
    @SerializedName("source_note_ids") val sourceNoteIds: List<Long> = emptyList(),
    val articles: List<WechatDraftArticle> = emptyList(),
)

data class WechatDraftPage(
    val items: List<WechatDraft> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 20,
)

data class CreateWechatDraftRequest(
    @SerializedName("account_id") val accountId: Long,
    @SerializedName("note_ids") val noteIds: List<Long>,
    @SerializedName("article_type") val articleType: String = "news",
    val limit: Int = 8,
)

data class WechatDraftArticlePayload(
    val title: String = "",
    val author: String = "",
    val digest: String = "",
    @SerializedName("content_html") val contentHtml: String = "",
    @SerializedName("thumb_media_id") val thumbMediaId: String = "",
    @SerializedName("content_source_url") val contentSourceUrl: String = "",
    @SerializedName("need_open_comment") val needOpenComment: Boolean = false,
    @SerializedName("only_fans_can_comment") val onlyFansCanComment: Boolean = false,
    @SerializedName("image_media_ids") val imageMediaIds: List<String> = emptyList(),
    @SerializedName("image_urls") val imageUrls: List<String> = emptyList(),
    val blocks: List<WechatDraftBlock> = emptyList(),
)

data class WechatDraftPayload(
    @SerializedName("account_id") val accountId: Long,
    @SerializedName("article_type") val articleType: String = "news",
    val articles: List<WechatDraftArticlePayload> = emptyList(),
    @SerializedName("source_note_ids") val sourceNoteIds: List<Long> = emptyList(),
    val submit: Boolean = false,
)

data class PreviewWechatDraftRequest(val openid: String)

data class WechatMaterial(
    val id: Long = 0,
    @SerializedName("account_id") val accountId: Long = 0,
    @SerializedName("media_id") val mediaId: String = "",
    @SerializedName("media_type") val mediaType: String = "",
    val usage: String = "",
    @SerializedName("wx_url") val wxUrl: String = "",
    val filename: String = "",
    @SerializedName("file_size") val fileSize: Long = 0,
    @SerializedName("created_at") val createdAt: String? = null,
)

data class WechatMaterialPage(
    val items: List<WechatMaterial> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 40,
)

data class WechatPlatformImage(
    val id: Long = 0,
    @SerializedName("note_id") val noteId: Long = 0,
    val platform: String = "",
    @SerializedName("note_title") val noteTitle: String = "",
    @SerializedName("author_name") val authorName: String = "",
    val url: String = "",
    @SerializedName("media_type") val mediaType: String = "",
    val filename: String = "",
)

data class WechatPlatformImagePage(
    val items: List<WechatPlatformImage> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 40,
)

data class WechatStbImage(
    val id: String = "",
    val url: String = "",
    val thumb: String = "",
    @SerializedName("raw_url") val rawUrl: String = "",
    @SerializedName("media_type") val mediaType: String = "",
    val filename: String = "",
    @SerializedName("album_id") val albumId: String = "",
)

data class WechatStbImagePage(
    val items: List<WechatStbImage> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 40,
)

data class WechatImageSourceAlbums(
    val items: List<StbAlbum> = emptyList(),
)

data class WechatMaterialFromUrlRequest(
    @SerializedName("account_id") val accountId: Long,
    val url: String,
    val usage: String = "cover",
    val filename: String = "",
)

data class WechatMaterialFromAssetRequest(
    @SerializedName("account_id") val accountId: Long,
    @SerializedName("asset_id") val assetId: Long,
    val usage: String = "cover",
)

data class WechatMaterialResponse(
    val id: Long = 0,
    @SerializedName("media_id") val mediaId: String = "",
    @SerializedName("wx_url") val wxUrl: String = "",
    val usage: String = "",
    @SerializedName("media_type") val mediaType: String = "",
)

data class WechatPublishResponse(
    val id: Long = 0,
    @SerializedName("publish_id") val publishId: String = "",
    val status: String = "",
)

data class StatsRange(
    val start: String = "",
    val end: String = "",
    val days: Int = 0,
    val timezone: String = "",
)

data class WechatAudienceStats(
    val unified: Int = 0,
    val new: Int = 0,
    @SerializedName("official_fans") val officialFans: Int = 0,
    @SerializedName("mini_users") val miniUsers: Int = 0,
    @SerializedName("dual_channel") val dualChannel: Int = 0,
    val messages: Int = 0,
    val scans: Int = 0,
    val follows: Int = 0,
    val unlocks: Int = 0,
    val consents: Int = 0,
    @SerializedName("album_opens") val albumOpens: Int = 0,
    val drafts: Int = 0,
    val publishes: Int = 0,
)

data class SqContentStats(
    val notes: Int = 0,
    @SerializedName("image_assets") val imageAssets: Int = 0,
    @SerializedName("video_assets") val videoAssets: Int = 0,
    @SerializedName("collect_tasks") val collectTasks: Int = 0,
    @SerializedName("downloads_done") val downloadsDone: Int = 0,
    @SerializedName("downloads_failed") val downloadsFailed: Int = 0,
)

data class StbContentStats(
    val available: Boolean = false,
    val error: String = "",
    val albums: Int = 0,
    val images: Int = 0,
    @SerializedName("storage_bytes") val storageBytes: Long = 0,
    val uploads: Int = 0,
)

data class StatsDailyPoint(
    val day: String = "",
    val messages: Int = 0,
    val scans: Int = 0,
    val unlocks: Int = 0,
    @SerializedName("album_opens") val albumOpens: Int = 0,
    @SerializedName("sq_notes") val sqNotes: Int = 0,
    @SerializedName("stb_uploads") val stbUploads: Int = 0,
)

data class WechatStatsOverview(
    val range: StatsRange = StatsRange(),
    val audience: WechatAudienceStats = WechatAudienceStats(),
    val sq: SqContentStats = SqContentStats(),
    val stb: StbContentStats = StbContentStats(),
    val daily: List<StatsDailyPoint> = emptyList(),
)

data class AlbumStatItem(
    @SerializedName("binding_id") val bindingId: Long = 0,
    @SerializedName("account_id") val accountId: Long = 0,
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("album_name") val albumName: String = "",
    val enabled: Boolean = true,
    val issued: Int = 0,
    val opened: Int = 0,
    @SerializedName("unique_viewers") val uniqueViewers: Int = 0,
    @SerializedName("total_opens") val totalOpens: Int = 0,
    val failed: Int = 0,
    @SerializedName("album_view_count") val albumViewCount: Int? = null,
    @SerializedName("album_follower_count") val albumFollowerCount: Int? = null,
    @SerializedName("album_image_count") val albumImageCount: Int? = null,
)

data class AlbumStatsResponse(
    val items: List<AlbumStatItem> = emptyList(),
)

data class AdminStatItem(
    val name: String = "",
    val value: String = "",
)

data class AdminStatsResponse(
    val stats: List<AdminStatItem> = emptyList(),
)

data class AdminPageRequest(
    val page: Int = 1,
    val limit: Int = 20,
    val keyword: String = "",
)

data class AdminLogsQuery(
    val page: Int = 1,
    val limit: Int = 20,
    val keyword: String = "",
    @SerializedName("date_from") val dateFrom: String = "",
    @SerializedName("date_to") val dateTo: String = "",
)

data class AdminUserItem(
    val id: String = "",
    val username: String = "",
    val email: String = "",
    val role: String = "",
    val status: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
)

data class AdminUserPage(
    val items: List<AdminUserItem> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val limit: Int = 20,
)

data class AdminInviteCodeItem(
    val id: String = "",
    val code: String = "",
    val used: Boolean = false,
    @SerializedName("used_by") val usedBy: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
)

data class AdminInviteCodePage(
    val items: List<AdminInviteCodeItem> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val limit: Int = 20,
)

data class AdminLogItem(
    val id: String = "",
    val username: String = "",
    val ip: String = "",
    @SerializedName("file_name") val fileName: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
)

data class AdminLogPage(
    val items: List<AdminLogItem> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val limit: Int = 20,
)

data class AdminReviewItem(
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("album_name") val albumName: String = "",
    @SerializedName("image_id") val imageId: String = "",
    val name: String = "",
    val thumb: String = "",
    val url: String = "",
    val status: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
) {
    val key: String get() = "$albumId/$imageId"
}

data class AdminReviewAlbumOption(
    val id: String = "",
    val name: String = "",
)

data class AdminReviewPage(
    val items: List<AdminReviewItem> = emptyList(),
    val total: Int = 0,
    val albums: List<AdminReviewAlbumOption> = emptyList(),
)

data class AdminReviewStats(
    val pending: Int = 0,
    val approved: Int = 0,
    val rejected: Int = 0,
)

data class AdminReviewKey(
    @SerializedName("album_id") val albumId: String,
    @SerializedName("image_id") val imageId: String,
)

data class AdminReviewBatchRequest(
    val items: List<AdminReviewKey> = emptyList(),
    val action: String = "",
    val reason: String = "",
)

data class AdminReviewBatchResult(
    val ok: Boolean = false,
    val success: Int = 0,
    val failed: List<Map<String, String>> = emptyList(),
    val action: String = "",
)

data class AdminDuplicateItem(
    val id: String = "",
    val name: String = "",
    val thumb: String = "",
    val url: String = "",
    val md5: String = "",
    val status: String = "",
    @SerializedName("album") val albumName: String = "",
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("source_album") val sourceAlbum: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
)

data class AdminDuplicatePage(
    val items: List<AdminDuplicateItem> = emptyList(),
    val total: Int = 0,
)

data class AdminIntermediateItem(
    val id: Int = 0,
    @SerializedName("note_id") val noteId: String = "",
    @SerializedName("asset_id") val assetId: Int? = null,
    @SerializedName("media_type") val mediaType: String = "image",
    val url: String = "",
    val thumb: String = "",
    @SerializedName("cover_url") val coverUrl: String = "",
    @SerializedName("note_url") val noteUrl: String = "",
    val title: String = "",
    val content: String = "",
    @SerializedName("author_name") val authorName: String = "",
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("album_name") val albumName: String = "",
    val status: String = "pending",
    @SerializedName("scheduled_day") val scheduledDay: String? = null,
    val attempts: Int = 0,
    @SerializedName("last_error") val lastError: String = "",
    @SerializedName("published_at") val publishedAt: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("updated_at") val updatedAt: String? = null,
)

data class AdminIntermediatePage(
    val items: List<AdminIntermediateItem> = emptyList(),
    val total: Int = 0,
)

data class AdminIntermediateSettings(
    @SerializedName("publish_hour") val publishHour: Int = 3,
    @SerializedName("publish_minute") val publishMinute: Int = 0,
    @SerializedName("batch_size") val batchSize: Int = 30,
    @SerializedName("auto_plan_enabled") val autoPlanEnabled: Int = 1,
    @SerializedName("updated_at") val updatedAt: String? = null,
)

data class AdminIntermediateSettingsRequest(
    @SerializedName("publish_hour") val publishHour: Int,
    @SerializedName("publish_minute") val publishMinute: Int,
    @SerializedName("batch_size") val batchSize: Int,
    @SerializedName("auto_plan_enabled") val autoPlanEnabled: Int? = null,
)

data class AdminIntermediatePlanDay(
    val day: String = "",
    val label: String = "",
    val count: Int = 0,
    val items: List<AdminIntermediateItem> = emptyList(),
)

data class AdminIntermediatePlan(
    val today: String = "",
    val days: List<AdminIntermediatePlanDay> = emptyList(),
    @SerializedName("unscheduled_count") val unscheduledCount: Int = 0,
    @SerializedName("batch_size") val batchSize: Int = 30,
    @SerializedName("auto_plan_enabled") val autoPlanEnabled: Boolean = true,
)

data class AdminIntermediatePlanAutoResult(
    val assigned: Int = 0,
    val skipped: Int = 0,
    val failed: Int = 0,
    @SerializedName("batch_size") val batchSize: Int = 30,
    val days: List<AdminIntermediatePlanCount> = emptyList(),
)

data class AdminIntermediatePlanCount(
    val day: String = "",
    val count: Int = 0,
)

data class AdminIntermediatePlanOpResult(
    val ok: Boolean = false,
    val day: String = "",
    @SerializedName("affected_days") val affectedDays: List<String> = emptyList(),
)

data class AdminIntermediateSupplementResult(
    val ok: Boolean = false,
    val error: String = "",
    val published: Int = 0,
    val failed: Int = 0,
    val selected: Int = 0,
    val errors: List<String> = emptyList(),
)

data class AdminIntermediateDeleteResult(
    val deleted: Int = 0,
)

data class AdminIntermediateRetryResult(
    val retried: Int = 0,
)

data class AlbumBindingItem(
    val id: Long = 0,
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("album_name") val albumName: String = "",
    val keyword: String = "",
    @SerializedName("link_mode") val linkMode: String = "",
    @SerializedName("date_mode") val dateMode: String = "",
    val enabled: Boolean = true,
    @SerializedName("share_url") val shareUrl: String = "",
)

data class AlbumBindingList(
    val items: List<AlbumBindingItem> = emptyList(),
)

data class AlbumBindingAlbumInfo(
    val name: String = "",
    val permission: String = "public",
    @SerializedName("allow_tourist_upload") val allowTouristUpload: Boolean = false,
    @SerializedName("domain_slug") val domainSlug: String = "",
    @SerializedName("cover_url") val coverUrl: String = "",
    @SerializedName("image_count") val imageCount: Int = 0,
)

data class AlbumBindingDetail(
    val id: Long = 0,
    @SerializedName("album_id") val albumId: String = "",
    @SerializedName("album_name") val albumName: String = "",
    val keyword: String = "",
    @SerializedName("link_mode") val linkMode: String = "",
    @SerializedName("date_mode") val dateMode: String = "",
    val enabled: Boolean = true,
    val searchable: Boolean = true,
    @SerializedName("search_visible") val searchVisible: Boolean = false,
    @SerializedName("in_wechat_browsing") val inWechatBrowsing: Boolean = false,
    @SerializedName("unlock_open_mode") val unlockOpenMode: String = "miniapp",
    @SerializedName("share_url") val shareUrl: String = "",
    val album: AlbumBindingAlbumInfo = AlbumBindingAlbumInfo(),
)

data class AlbumBindingUpdateRequest(
    @SerializedName("album_name") val albumName: String? = null,
    val keyword: String? = null,
    val enabled: Boolean? = null,
    val searchable: Boolean? = null,
    @SerializedName("search_visible") val searchVisible: Boolean? = null,
    @SerializedName("in_wechat_browsing") val inWechatBrowsing: Boolean? = null,
    @SerializedName("unlock_open_mode") val unlockOpenMode: String? = null,
    @SerializedName("link_mode") val linkMode: String? = null,
    @SerializedName("date_mode") val dateMode: String? = null,
)

data class AlbumSettingsUpdateRequest(
    val name: String? = null,
    val permission: String? = null,
    @SerializedName("access_password") val accessPassword: String? = null,
    @SerializedName("allow_tourist_upload") val allowTouristUpload: Boolean? = null,
    @SerializedName("domain_slug") val domainSlug: String? = null,
)

data class AlbumNoteMergeRequest(
    @SerializedName("image_ids") val imageIds: List<String> = emptyList(),
    val text: String = "",
)

data class AlbumImageItem(
    val id: String = "",
    val name: String = "",
    val thumb: String = "",
    val url: String = "",
    val remarks: String = "",
    val status: String = "",
    @SerializedName("created_at") val createdAt: String? = null,
)

data class AlbumImagePage(
    val items: List<AlbumImageItem> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    val limit: Int = 30,
    @SerializedName("album_name") val albumName: String = "",
)
