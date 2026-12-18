package com.shequn.quicksave.ui.components

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.painter.ColorPainter
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import coil.imageLoader
import coil.request.ImageRequest
import coil.request.Priority
import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Ink
import com.shequn.quicksave.data.ApiHost
import com.shequn.quicksave.data.ThumbKind
import com.shequn.quicksave.data.ThumbSettings
import com.shequn.quicksave.ui.theme.PanelRaised
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary
import com.shequn.quicksave.ui.theme.Warning

@Composable
fun AppBackground(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(
        modifier = modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(
                        Color(0xFF0B1524),
                        Ink,
                        Color(0xFF080D16),
                    ),
                ),
            ),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(1.4f)
                .background(
                    Brush.radialGradient(
                        colors = listOf(Color(0x332C5A8F), Color.Transparent),
                    ),
                ),
        )
        content()
    }
}

@Composable
fun NetworkImage(
    url: String,
    contentDescription: String?,
    modifier: Modifier = Modifier,
    contentScale: ContentScale = ContentScale.Crop,
    kind: ThumbKind = ThumbKind.Cover,
    widthOverride: Int? = null,
    onSize: ((Int, Int) -> Unit)? = null,
) {
    val context = LocalContext.current
    val placeholder = remember { ColorPainter(PanelRaised) }
    val revision = ThumbSettings.revision
    val primaryUrl = remember(url, kind, widthOverride, revision) { thumbnailUrl(url, kind, widthOverride) }
    var fallbackUrl by remember(url, kind, widthOverride, revision) { mutableStateOf<String?>(null) }
    val requestUrl = fallbackUrl ?: primaryUrl
    val resolved = remember(requestUrl) { resolveMediaUrl(requestUrl) }
    val cacheKey = remember(resolved) { mediaCacheKey(resolved) }
    val request = remember(resolved, cacheKey, context) {
        resolved.takeIf { it.isNotBlank() }?.let {
            ImageRequest.Builder(context)
                .data(it)
                .memoryCacheKey(cacheKey)
                .diskCacheKey(cacheKey)
                .crossfade(0)
                .build()
        }
    }
    AsyncImage(
        model = request,
        contentDescription = contentDescription,
        modifier = modifier,
        contentScale = contentScale,
        filterQuality = FilterQuality.Low,
        placeholder = placeholder,
        error = placeholder,
        fallback = placeholder,
        onSuccess = { state ->
            if (onSize != null) {
                val size = state.painter.intrinsicSize
                if (size.width > 1f && size.height > 1f) {
                    onSize(size.width.toInt(), size.height.toInt())
                }
            }
        },
        onError = {
            // 缩略图生成/代理失败时回退：代理包装链接回原代理地址，远端裸链走服务端代理，本地签名图用原签名 URL
            if (fallbackUrl == null) {
                val next = fallbackRequestUrl(url, primaryUrl)
                if (next.isNotBlank() && resolveMediaUrl(next) != resolved) {
                    fallbackUrl = next
                }
            }
        },
    )
}

fun preloadThumbnail(
    context: Context,
    url: String,
    kind: ThumbKind = ThumbKind.Cover,
    priority: Priority = Priority.LOW,
) {
    if (url.isBlank()) return
    val requestUrl = thumbnailUrl(url, kind)
    val resolved = resolveMediaUrl(requestUrl)
    if (resolved.isBlank()) return
    val cacheKey = mediaCacheKey(resolved)
    val request = ImageRequest.Builder(context)
        .data(resolved)
        .memoryCacheKey(cacheKey)
        .diskCacheKey(cacheKey)
        .priority(priority)
        .crossfade(0)
        .build()
    context.imageLoader.enqueue(request)
}

private val thumbHosts = listOf(
    "wo58.cn",
    "dhso.top",
    "xhscdn.com",
    "weibocdn.com",
    "sinaimg.cn",
    "sinaimg.com",
    "douyinpic.com",
    "douyincdn.com",
    "byteimg.com",
    "twimg.com",
    "cdninstagram.com",
    "fbcdn.net",
    "hdslb.com",
)

private val videoExtensions = listOf(".mp4", ".m3u8", ".webm", ".mov", ".flv")

private const val MEDIA_PATH = "/api/files/media/"

private fun localMediaPath(url: String): String? {
    val index = url.indexOf(MEDIA_PATH)
    if (index < 0) return null
    return url.substring(index)
}

private fun hostOf(url: String): String {
    val withoutScheme = url.substringAfter("://", url)
    val authority = withoutScheme.substringBefore('/').substringBefore('?').substringBefore('#')
    return authority.substringAfterLast('@').substringBefore(':').lowercase()
}

private fun rawQueryParam(url: String, key: String): String? = runCatching {
    val query = url.substringAfter('?', "")
    if (query.isBlank()) return@runCatching null
    query.split('&')
        .firstOrNull { it == key || it.startsWith("$key=") }
        ?.substringAfter('=', "")
        ?.takeIf { it.isNotBlank() }
        ?.let { URLDecoder.decode(it, "UTF-8") }
}.getOrNull()

/** 从 /api/media/proxy 或 /api/files/remote-image 包装链接里取出真实远端图片地址。 */
private fun unwrapMediaTarget(url: String): String? {
    val lower = url.lowercase()
    if (!lower.contains("/api/media/proxy") && !lower.contains("/api/files/remote-image")) return null
    return rawQueryParam(url, "url")
        ?.takeIf { it.startsWith("http://") || it.startsWith("https://") }
}

private fun platformForProxyUrl(url: String): String? =
    rawQueryParam(url, "platform")?.trim()?.lowercase()?.takeIf { it == "x" || it == "ins" }

private fun fallbackRequestUrl(url: String, primary: String): String {
    val direct = resolveMediaUrl(url)
    val candidate = when {
        url.isBlank() -> direct
        url.contains("/api/files/media/") -> direct
        url.contains("/api/media/proxy") || url.contains("/api/files/remote-image") -> direct
        url.startsWith("http://") || url.startsWith("https://") -> mediaProxyUrl(url)
        else -> direct
    }
    return if (resolveMediaUrl(candidate) == resolveMediaUrl(primary)) {
        if (url.startsWith("http://") || url.startsWith("https://")) direct else ""
    } else {
        candidate
    }
}

private fun platformForHost(host: String): String? = when {
    host == "twimg.com" || host.endsWith(".twimg.com") -> "x"
    host == "cdninstagram.com" || host.endsWith(".cdninstagram.com") -> "ins"
    host == "fbcdn.net" || host.endsWith(".fbcdn.net") -> "ins"
    else -> null
}

fun thumbnailUrl(
    url: String,
    kind: ThumbKind = ThumbKind.Cover,
    widthOverride: Int? = null,
): String {
    if (url.isBlank()) return url
    if (url.contains("/api/notes/assets/thumb") || url.contains("/api/notes/assets/video-thumb")) {
        return resolveMediaUrl(url)
    }
    val original = resolveMediaUrl(url)
    if (!ThumbSettings.enabled) return original
    // 代理/中转包装链接先还原真实图片地址，否则会漏走缩略图、直接拉原图
    val unwrapped = unwrapMediaTarget(url)
    val sourceUrl = unwrapped ?: url
    val localPath = if (unwrapped == null) localMediaPath(url) else null
    val lower = sourceUrl.lowercase().substringBefore("?")
    val isVideo = videoExtensions.any { lower.endsWith(it) }
    if (localPath != null && isVideo) return original
    val host = if (localPath == null) hostOf(sourceUrl) else ""
    if (localPath == null) {
        if (host.isBlank()) return original
        if (thumbHosts.none { host == it || host.endsWith(".$it") }) return original
    }
    val width = widthOverride ?: if (isVideo) {
        ThumbSettings.width(ThumbKind.Cover).coerceIn(160, 1200)
    } else {
        ThumbSettings.width(kind)
    }.coerceIn(96, 1600)
    val target = localPath ?: sourceUrl
    val encoded = URLEncoder.encode(target, "UTF-8")
    val base = ApiHost.baseUrl().trimEnd('/')
    if (isVideo) {
        return "$base/api/notes/assets/video-thumb?url=$encoded&w=$width"
    }
    val platform = platformForHost(host) ?: platformForProxyUrl(url)
    val suffix = platform?.let { "&platform=$it" }.orEmpty()
    return "$base/api/notes/assets/thumb?url=$encoded&w=$width$suffix"
}

fun resolveMediaUrl(url: String): String {
    if (url.isBlank()) return url
    if (url.startsWith("http://") || url.startsWith("https://")) return url
    if (url.startsWith("/")) return ApiHost.baseUrl().trimEnd('/') + url
    return url
}

fun mediaProxyUrl(url: String): String {
    if (url.isBlank()) return url
    val encoded = URLEncoder.encode(url, "UTF-8")
    val platform = platformForHost(hostOf(url)) ?: platformForProxyUrl(url)
    val suffix = platform?.let { "&platform=$it" }.orEmpty()
    return "${ApiHost.baseUrl().trimEnd('/')}/api/media/proxy?url=$encoded$suffix"
}

private fun stripVolatileParams(url: String): String =
    url.replace(Regex("([?&])(exp|sig|token)=[^&]*"), "").trimEnd('?', '&')

private fun mediaCacheKey(url: String): String {
    if (url.isBlank()) return url
    return runCatching {
        val uri = URI(url)
        val parts = uri.rawQuery.orEmpty()
            .split("&")
            .filter { it.isNotBlank() }
            .filterNot { it.startsWith("exp=") || it.startsWith("sig=") || it.startsWith("token=") }
            .map { part ->
                if (part.startsWith("url=")) {
                    val inner = URLDecoder.decode(part.removePrefix("url="), "UTF-8")
                    "url=" + URLEncoder.encode(stripVolatileParams(inner), "UTF-8")
                } else {
                    part
                }
            }
        val path = uri.path.orEmpty()
        // 本机缩略图/代理：去掉 scheme+host，避免 dhso/wo58 线路切换导致缓存键全部失效
        if (path.startsWith("/api/notes/assets/thumb") ||
            path.startsWith("/api/notes/assets/video-thumb") ||
            path.startsWith("/api/media/proxy") ||
            path.startsWith("/api/files/remote-image")
        ) {
            return path + (parts.joinToString("&").takeIf { it.isNotBlank() }?.let { "?$it" } ?: "")
        }
        URI(uri.scheme, uri.authority, uri.path, parts.joinToString("&").ifBlank { null }, uri.fragment).toString()
    }.getOrDefault(url)
}

@Composable
fun LogoMark(size: Int = 44) {
    Box(
        modifier = Modifier
            .size(size.dp)
            .clip(RoundedCornerShape((size * 0.3f).dp))
            .background(Brush.linearGradient(listOf(PrimaryBlue, AccentMint))),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = "S",
            style = MaterialTheme.typography.titleLarge,
            color = Color(0xFF07111E),
        )
    }
}

@Composable
fun PlatformBadge(platform: String, label: String) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier
            .clip(CircleShape)
            .background(Color(0xFF1B2A42))
            .padding(horizontal = 10.dp, vertical = 4.dp),
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(platformColor(platform)),
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = TextSecondary,
        )
    }
}

@Composable
fun StatusBadge(status: String, text: String) {
    val color = statusColor(status)
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier
            .clip(CircleShape)
            .background(color.copy(alpha = 0.12f))
            .padding(horizontal = 10.dp, vertical = 4.dp),
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(color),
        )
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            color = color,
        )
    }
}

@Composable
fun EmptyState(title: String, description: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 32.dp, vertical = 60.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(
            modifier = Modifier
                .size(56.dp)
                .clip(CircleShape)
                .background(Color(0xFF17243A)),
            contentAlignment = Alignment.Center,
        ) {
            Text("·", style = MaterialTheme.typography.headlineMedium, color = PrimaryBlue)
        }
        Text(
            text = title,
            style = MaterialTheme.typography.titleMedium,
            color = TextPrimary,
            textAlign = TextAlign.Center,
        )
        Text(
            text = description,
            style = MaterialTheme.typography.bodySmall,
            color = TextMuted,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
fun CenterLoading(modifier: Modifier = Modifier) {
    Box(modifier = modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
        CircularProgressIndicator(
            modifier = Modifier.size(26.dp),
            color = PrimaryBlue,
            strokeWidth = 2.5.dp,
        )
    }
}

fun platformColor(platform: String): Color = when (platform.lowercase()) {
    "xhs" -> Color(0xFFFF5A6E)
    "douyin" -> Color(0xFF55E2E8)
    "weibo" -> Color(0xFFFFB454)
    "x", "twitter" -> Color(0xFFE7EDF7)
    "instagram", "ins" -> Color(0xFFDD7BD8)
    else -> PrimaryBlue
}

fun statusColor(status: String): Color = when (status) {
    "saved", "active" -> AccentMint
    "exists", "queued", "resolved" -> Warning
    "error", "unsupported" -> Danger
    else -> TextSecondary
}

val TransparentImageFilter = ColorFilter.tint(Color.Transparent)
