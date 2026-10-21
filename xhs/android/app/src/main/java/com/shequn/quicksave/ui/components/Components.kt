package com.shequn.quicksave.ui.components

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
import androidx.compose.runtime.remember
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
import coil.request.ImageRequest
import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Ink
import com.shequn.quicksave.data.API_BASE_URL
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
    onSize: ((Int, Int) -> Unit)? = null,
) {
    val context = LocalContext.current
    val placeholder = remember { ColorPainter(PanelRaised) }
    val resolved = remember(url) { resolveMediaUrl(url) }
    val cacheKey = remember(resolved) { mediaCacheKey(resolved) }
    val request = remember(resolved, cacheKey, context) {
        resolved.takeIf { it.isNotBlank() }?.let {
            ImageRequest.Builder(context)
                .data(thumbnailUrl(it))
                .memoryCacheKey(cacheKey)
                .diskCacheKey(cacheKey)
                .crossfade(160)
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
    )
}

private val thumbHosts = listOf(
    "wo58.cn",
    "xhscdn.com",
    "weibocdn.com",
    "sinaimg.cn",
    "douyinpic.com",
    "byteimg.com",
    "twimg.com",
    "cdninstagram.com",
    "hdslb.com",
)

private val videoExtensions = listOf(".mp4", ".m3u8", ".webm", ".mov", ".flv")

fun thumbnailUrl(url: String, width: Int = 720): String {
    if (url.isBlank()) return url
    if (url.contains("/api/notes/assets/thumb") || url.contains("/api/notes/assets/video-thumb")) return url
    val lower = url.lowercase().substringBefore("?")
    if (lower.contains("/api/files/media/")) return url
    val isVideo = videoExtensions.any { lower.endsWith(it) }
    val host = runCatching { java.net.URI(url).host.orEmpty().lowercase() }.getOrDefault("")
    if (host.isBlank()) return url
    if (thumbHosts.none { host == it || host.endsWith(".$it") }) return url
    val encoded = URLEncoder.encode(url, "UTF-8")
    val base = API_BASE_URL.trimEnd('/')
    return if (isVideo) {
        "$base/api/notes/assets/video-thumb?url=$encoded&w=480"
    } else {
        "$base/api/notes/assets/thumb?url=$encoded&w=$width"
    }
}

fun resolveMediaUrl(url: String): String {
    if (url.isBlank()) return url
    if (url.startsWith("http://") || url.startsWith("https://")) return url
    if (url.startsWith("/")) return API_BASE_URL.trimEnd('/') + url
    return url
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
