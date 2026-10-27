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
) {
    val processed: Int get() = succeeded + failed + skipped
    val active: Boolean get() = status == "pending" || status == "running"
    val progress: Float
        get() = when {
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
    @SerializedName("sort_order") val sortOrder: Int = 0,
    @SerializedName("cloud_marked") val cloudMarked: Boolean = false,
    @SerializedName("telegram_synced") val telegramSynced: Boolean = false,
    @SerializedName("stb_pushed") val stbPushed: Boolean = false,
    @SerializedName("created_at") val createdAt: String = "",
)

data class BatchDeleteAssetsRequest(
    @SerializedName("asset_ids") val assetIds: List<Long>,
)

data class BatchDeleteAssetsResponse(
    val deleted: Int = 0,
    val status: String = "",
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
