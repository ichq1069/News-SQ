package com.shequn.gallery.data

import com.google.gson.annotations.SerializedName
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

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

data class AlbumsResponse(val albums: List<AlbumItem>)

data class ImageItem(
    val id: String? = null,
    val url: String? = null,
    val thumb: String? = null,
    @SerializedName("raw_url") val rawUrl: String? = null,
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

data class UnlockQrResponse(
    @SerializedName("binding_id") val bindingId: Int,
    @SerializedName("album_name") val albumName: String? = null,
    @SerializedName("day_key") val dayKey: String? = null,
    val scene: String? = null,
    @SerializedName("qr_path") val qrPath: String? = null,
    val direct: Boolean? = null,
    val unlocked: Boolean? = null,
)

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
}
