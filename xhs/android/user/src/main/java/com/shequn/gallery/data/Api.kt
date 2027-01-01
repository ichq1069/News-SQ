package com.shequn.gallery.data

import com.google.gson.annotations.SerializedName
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

data class LoginRequest(
    @SerializedName("qq") val username: String,
    @SerializedName("password") val password: String,
)

data class LoginResponse(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("refresh_token") val refreshToken: String? = null,
    val tokenType: String? = null,
    val user: UserDto? = null,
)

data class QrcodeStartResponse(
    val challenge: String,
    @SerializedName("public_id") val publicId: String,
    val scene: String? = null,
    @SerializedName("qr_png_base64") val qrPngBase64: String? = null,
    @SerializedName("expires_in") val expiresIn: Int? = null,
    @SerializedName("poll_seconds") val pollSeconds: Int? = null,
)

data class QrcodeStatusResponse(
    val status: String,
    val method: String? = null,
    @SerializedName("expires_in") val expiresIn: Int? = null,
    @SerializedName("public_id") val publicId: String? = null,
)

data class OaStartResponse(
    val challenge: String,
    @SerializedName("public_id") val publicId: String,
    val code: String? = null,
    val keyword: String? = null,
    val hint: String? = null,
    @SerializedName("expires_in") val expiresIn: Int? = null,
    @SerializedName("code_ttl_seconds") val codeTtlSeconds: Int? = null,
    @SerializedName("poll_seconds") val pollSeconds: Int? = null,
)

data class OaQrStartRequest(
    val challenge: String? = null,
)

data class OaQrStartResponse(
    val challenge: String,
    @SerializedName("public_id") val publicId: String,
    @SerializedName("qr_url") val qrUrl: String? = null,
    @SerializedName("account_name") val accountName: String? = null,
    @SerializedName("expires_in") val expiresIn: Int? = null,
    @SerializedName("poll_seconds") val pollSeconds: Int? = null,
)

data class OaVerifyRequest(
    val challenge: String,
    val code: String,
)

data class ChallengeRequest(val challenge: String)

data class RefreshRequest(
    @SerializedName("refresh_token") val refreshToken: String,
)

data class RefreshResponse(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("refresh_token") val refreshToken: String? = null,
    val tokenType: String? = null,
)

data class UserDto(
    val id: Int,
    val username: String,
    val role: String? = null,
    val qq: String? = null,
)

data class AlbumItem(
    val id: Int,
    @SerializedName("album_name") val albumName: String,
    @SerializedName("account_name") val accountName: String? = null,
    @SerializedName("album_id") val albumId: String? = null,
    @SerializedName("app_only") val appOnly: Boolean? = null,
    @SerializedName("app_notice") val appNotice: String? = null,
    val unlocked: Boolean? = null,
    @SerializedName("unlock_label") val unlockLabel: String? = null,
    @SerializedName("ad_enabled") val adEnabled: Boolean? = null,
    val direct: Boolean? = null,
)

data class UserProfile(
    val nickname: String = "",
    @SerializedName("avatar_url") val avatarUrl: String = "",
    @SerializedName("background_url") val backgroundUrl: String = "",
    val uid: String = "",
    val qq: String = "",
    @SerializedName("birth_days") val birthDays: Int = 0,
    @SerializedName("created_at") val createdAt: String = "",
    val privileges: ProfilePrivileges? = null,
    @SerializedName("avatar_frame") val avatarFrame: AvatarFrame? = null,
    @SerializedName("medal_count") val medalCount: Int = 0,
    val groups: List<UserGroup> = emptyList(),
)

data class ProfilePrivileges(
    @SerializedName("skip_ad") val skipAd: Boolean = false,
    @SerializedName("daily_extra") val dailyExtra: Int = 0,
    @SerializedName("point_multiplier") val pointMultiplier: Double = 1.0,
    val badge: String = "",
)

data class AvatarFrame(
    val kind: String = "css",
    @SerializedName("css_class") val cssClass: String = "",
    @SerializedName("image_url") val imageUrl: String = "",
    val name: String = "",
)

data class UserGroup(
    val id: Int = 0,
    val name: String = "",
    val active: Boolean = false,
    val badge: String = "",
    val permanent: Boolean = false,
    @SerializedName("expires_at") val expiresAt: String = "",
)

data class CheckinRequest(val double: Boolean = false)

data class MakeupRequest(
    val date: String,
    val source: String = "card",
)

data class PointCalendarCheckin(
    val date: String = "",
    val points: Int = 0,
    val makeup: Boolean = false,
)

data class PointCalendarMakeupDate(
    val date: String = "",
    @SerializedName("ad_nonce") val adNonce: String = "",
)

data class PointCalendar(
    val balance: Int = 0,
    val streak: Int = 0,
    @SerializedName("today_checked") val todayChecked: Boolean = false,
    @SerializedName("checkin_points") val checkinPoints: Int = 0,
    @SerializedName("makeup_cards") val makeupCards: Int = 0,
    @SerializedName("makeup_days") val makeupDays: Int = 7,
    val month: String = "",
    val today: String = "",
    @SerializedName("first_weekday") val firstWeekday: Int = 0,
    @SerializedName("days_in_month") val daysInMonth: Int = 0,
    val checkins: List<PointCalendarCheckin> = emptyList(),
    @SerializedName("makeup_dates") val makeupDates: List<PointCalendarMakeupDate> = emptyList(),
)

data class PointLogEntry(
    val id: Long? = null,
    val delta: Int = 0,
    @SerializedName("balance_after") val balanceAfter: Int = 0,
    val reason: String = "",
    @SerializedName("created_at") val createdAt: String = "",
)

data class PointState(
    val balance: Int = 0,
    @SerializedName("total_earned") val totalEarned: Int = 0,
    @SerializedName("today_checked") val todayChecked: Boolean = false,
    val streak: Int = 0,
    @SerializedName("makeup_cards") val makeupCards: Int = 0,
    @SerializedName("extra_unlock_today") val extraUnlockToday: Int = 0,
    val logs: List<PointLogEntry> = emptyList(),
)

data class NoticeItem(
    val id: Int,
    val title: String = "",
    val body: String = "",
    val level: String = "info",
    val scope: String = "",
    @SerializedName("binding_id") val bindingId: Int? = null,
    @SerializedName("action_type") val actionType: String = "none",
    @SerializedName("action_value") val actionValue: String = "",
    @SerializedName("created_at") val createdAt: String = "",
    val read: Boolean = false,
)

data class NoticesResponse(
    val total: Int = 0,
    val page: Int = 1,
    @SerializedName("page_size") val pageSize: Int = 20,
    val items: List<NoticeItem> = emptyList(),
)

data class NoticeUnread(
    val unread: Int = 0,
    val total: Int = 0,
)

data class PrivilegesResponse(
    val profile: UserProfile? = null,
    val points: PointState? = null,
)

data class AlbumsResponse(val albums: List<AlbumItem>)

data class ImageItem(
    val id: String? = null,
    val url: String? = null,
    val thumb: String? = null,
    @SerializedName("raw_url") val rawUrl: String? = null,
    @SerializedName("preview_thumb") val previewThumb: String? = null,
    @SerializedName("preview_hd") val previewHd: String? = null,
    @SerializedName("fallback_thumb") val fallbackThumb: String? = null,
    @SerializedName("original_url") val originalUrl: String? = null,
    val title: String? = null,
    @SerializedName("media_type") val mediaType: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("captured_at") val capturedAt: String? = null,
    val width: Int? = null,
    val height: Int? = null,
    val duration: Double? = null,
    val filename: String? = null,
    val remarks: String? = null,
) {
    val isVideo: Boolean get() = mediaType == "video"

    /** 列表缩略图：优先 thumb（服务端 480 宽压缩代理），空串也要回退。 */
    fun listImageUrl(): String = firstNonBlank(thumb, fallbackThumb, url, rawUrl)

    /** 预览大图：和小程序一致，先 preview_thumb（1080 宽），再 preview_hd，最后才回退原图。 */
    fun previewImageUrl(): String {
        firstNonBlank(previewThumb, previewHd).takeIf { it.isNotBlank() }?.let { return it }
        val upgraded = thumb?.trim()?.takeIf { it.isNotBlank() }?.let { upgradeThumbWidth(it, 1080) }
        return firstNonBlank(upgraded, url, rawUrl)
    }

    /** 下载/保存用原图地址。 */
    fun originalImageUrl(): String = firstNonBlank(originalUrl, rawUrl, url, thumb)

    private fun firstNonBlank(vararg values: String?): String =
        values.firstOrNull { !it.isNullOrBlank() }?.trim().orEmpty()
}

private fun upgradeThumbWidth(url: String, width: Int): String {
    if (url.isBlank() || !url.contains("/api/notes/assets/thumb")) return url
    val cleaned = Regex("([?&])w=\\d+(&|$)").replace(url) { m ->
        if (m.groupValues[2].isNotEmpty()) m.groupValues[1] else ""
    }
    val sep = if (cleaned.contains("?")) "&" else "?"
    return cleaned + sep + "w=" + width
}

data class ImagesResponse(
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_name") val albumName: String?,
    val page: Int,
    @SerializedName("page_size") val pageSize: Int,
    val total: Int,
    val items: List<ImageItem>,
    val stats: Map<String, Any?>? = null,
    @SerializedName("valid_until") val validUntil: String? = null,
    @SerializedName("cutoff_label") val cutoffLabel: String? = null,
    val cutoff: String? = null,
    @SerializedName("scene_day") val sceneDay: String? = null,
    @SerializedName("stale_notice") val staleNotice: String? = null,
)

data class UnlockResponse(
    val already: Boolean? = null,
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_name") val albumName: String? = null,
    @SerializedName("day_key") val dayKey: String? = null,
)

data class UnlockStatusResponse(
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_name") val albumName: String? = null,
    @SerializedName("app_only") val appOnly: Boolean? = null,
    val unlocked: Boolean? = null,
    @SerializedName("day_key") val dayKey: String? = null,
    @SerializedName("ad_enabled") val adEnabled: Boolean? = null,
    val direct: Boolean? = null,
)

data class ResolveLinkRequest(val link: String)

data class ResolvedAlbum(
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_id") val albumId: String? = null,
    @SerializedName("album_name") val albumName: String? = null,
    @SerializedName("account_name") val accountName: String? = null,
    @SerializedName("day_key") val dayKey: String? = null,
    val unlocked: Boolean? = null,
    val direct: Boolean? = null,
    @SerializedName("ad_enabled") val adEnabled: Boolean? = null,
    @SerializedName("app_only") val appOnly: Boolean? = null,
)

data class UnlockQrResponse(
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_name") val albumName: String? = null,
    @SerializedName("day_key") val dayKey: String? = null,
    val scene: String? = null,
    @SerializedName("qr_path") val qrPath: String? = null,
    @SerializedName("url_link") val urlLink: String? = null,
    val direct: Boolean? = null,
    val unlocked: Boolean? = null,
)

data class AppPageComponent(
    val id: String? = null,
    val type: String? = null,
    val props: com.google.gson.JsonObject? = null,
)

data class AppPageResponse(
    @SerializedName("page_key") val pageKey: String? = null,
    val title: String? = null,
    val version: Int = 0,
    val theme: com.google.gson.JsonObject? = null,
    val components: List<AppPageComponent>? = null,
)

data class ReaderTocItem(
    val title: String? = null,
    @SerializedName("page_index") val pageIndex: Int = 0,
    val depth: Int = 0,
)

data class ReaderDocItem(
    val id: Int = 0,
    val kind: String? = null,
    val title: String? = null,
    val summary: String? = null,
    @SerializedName("cover_url") val coverUrl: String? = null,
    val category: String? = null,
    @SerializedName("content_html") val contentHtml: String? = null,
    @SerializedName("file_url") val fileUrl: String? = null,
    @SerializedName("file_name") val fileName: String? = null,
    @SerializedName("file_size") val fileSize: Long = 0,
    @SerializedName("page_count") val pageCount: Int = 0,
    val toc: List<ReaderTocItem>? = null,
    @SerializedName("updated_at") val updatedAt: String? = null,
)

data class ReaderDocsResponse(val items: List<ReaderDocItem>? = null)

interface GalleryApi {
    @POST("api/app/login")
    suspend fun login(@Body body: LoginRequest): LoginResponse

    @POST("api/app/login/qrcode/start")
    suspend fun qrcodeStart(): QrcodeStartResponse

    @GET("api/app/login/qrcode/status")
    suspend fun qrcodeStatus(@Query("challenge") challenge: String): QrcodeStatusResponse

    @POST("api/app/login/qrcode/complete")
    suspend fun qrcodeComplete(@Body body: ChallengeRequest): LoginResponse

    @POST("api/app/login/oa/start")
    suspend fun oaStart(): OaStartResponse

    @POST("api/app/login/oa/qr")
    suspend fun oaQrStart(@Body body: OaQrStartRequest): OaQrStartResponse

    @GET("api/app/login/oa/status")
    suspend fun oaStatus(@Query("challenge") challenge: String): QrcodeStatusResponse

    @POST("api/app/login/oa/complete")
    suspend fun oaComplete(@Body body: ChallengeRequest): LoginResponse

    @POST("api/app/login/oa/verify")
    suspend fun oaVerify(@Body body: OaVerifyRequest): LoginResponse

    @POST("api/app/refresh")
    suspend fun refresh(@Body body: RefreshRequest): RefreshResponse

    @GET("api/app/me")
    suspend fun me(): UserDto

    @GET("api/app/profile")
    suspend fun profile(): UserProfile

    @GET("api/app/page")
    suspend fun page(@Query("page_key") pageKey: String = "home"): AppPageResponse

    @GET("api/app/reader/docs")
    suspend fun readerDocs(): ReaderDocsResponse

    @GET("api/app/reader/docs/{id}")
    suspend fun readerDoc(@Path("id") id: Int): ReaderDocItem

    @Streaming
    @GET("api/app/reader/docs/{id}/file")
    suspend fun readerDocFile(
        @Path("id") id: Int,
        @Header("Range") range: String? = null,
    ): Response<ResponseBody>

    @GET("api/app/points")
    suspend fun points(): PointState

    @POST("api/app/points/checkin")
    suspend fun checkin(@Body body: CheckinRequest): PointState

    @POST("api/app/points/makeup")
    suspend fun makeupCheckin(@Body body: MakeupRequest): PointState

    @GET("api/app/points/calendar")
    suspend fun pointCalendar(@Query("month") month: String = ""): PointCalendar

    @GET("api/app/privileges")
    suspend fun privileges(): PrivilegesResponse

    @GET("api/app/notices")
    suspend fun notices(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 20,
    ): NoticesResponse

    @GET("api/app/notices/unread-count")
    suspend fun noticeUnread(): NoticeUnread

    @POST("api/app/notices/read-all")
    suspend fun noticesReadAll(): Map<String, Any?>

    @POST("api/app/notices/{id}/read")
    suspend fun noticeRead(@Path("id") id: Int): Map<String, Any?>

    @GET("api/app/albums")
    suspend fun albums(): AlbumsResponse

    @GET("api/app/albums/{id}/images")
    suspend fun images(
        @Path("id") bindingId: Int,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 40,
        @Query("type") type: String = "image",
        @Query("sort") sort: String = "desc",
    ): ImagesResponse

    @POST("api/app/albums/{id}/unlock")
    suspend fun unlock(@Path("id") bindingId: Int): UnlockResponse

    @GET("api/app/albums/{id}/unlock-qr")
    suspend fun unlockQr(@Path("id") bindingId: Int): UnlockQrResponse

    @GET("api/app/albums/{id}/unlock-status")
    suspend fun unlockStatus(@Path("id") bindingId: Int): UnlockStatusResponse

    @POST("api/app/albums/resolve-link")
    suspend fun resolveLink(@Body body: ResolveLinkRequest): ResolvedAlbum
}
