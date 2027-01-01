package com.shequn.gallery.ui

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.widget.MediaController
import android.widget.Toast
import android.widget.VideoView
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.VerticalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.shequn.gallery.data.ImageItem

@Composable
fun ImageViewerScreen(
    bindingId: Int,
    startIndex: Int,
    viewModel: GalleryViewModel,
    onBack: () -> Unit,
) {
    LaunchedEffect(bindingId) {
        if (viewModel.imagesFor(bindingId).isEmpty()) {
            viewModel.loadImages(bindingId, page = 1)
        }
        com.shequn.gallery.data.AppNoticeCenter.trigger(trigger = "image_view")
        com.shequn.gallery.data.AppNoticeCenter.trigger(page = "image_viewer")
    }

    val images = viewModel.imagesFor(bindingId)
    if (images.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize().background(Color.Black), contentAlignment = Alignment.Center) {
            Text("图片加载中…", color = Color.White)
        }
        return
    }

    val context = LocalContext.current
    val pagerState = rememberPagerState(
        initialPage = startIndex.coerceIn(0, images.lastIndex),
        pageCount = { images.size },
    )
    var infoOpen by remember { mutableStateOf(false) }

    LaunchedEffect(pagerState.currentPage) {
        infoOpen = false
    }
    LaunchedEffect(pagerState.currentPage, images.size, viewModel.imagesTotal) {
        if (pagerState.currentPage >= images.size - 3 && images.size < viewModel.imagesTotal && !viewModel.loading) {
            viewModel.loadImages(
                bindingId,
                page = viewModel.imagesPage + 1,
                append = true,
                type = viewModel.mediaType,
            )
        }
    }

    Box(modifier = Modifier.fillMaxSize().background(Color.Black)) {
        VerticalPager(
            state = pagerState,
            modifier = Modifier.fillMaxSize(),
        ) { page ->
            val item = images.getOrNull(page) ?: return@VerticalPager
            ViewerPage(
                item = item,
                onTap = { if (infoOpen) infoOpen = false },
                onLongPress = { saveImage(context, item) },
            )
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            HeadButton(onClick = onBack) {
                Icon(Icons.Filled.Close, contentDescription = "关闭", tint = Color.White)
            }
            Text(
                "${pagerState.currentPage + 1} / ${images.size}",
                color = Color.White,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.Medium,
            )
            Spacer(Modifier.size(40.dp))
        }

        val current = images.getOrNull(pagerState.currentPage)
        if (current != null) {
            Column(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .padding(horizontal = 16.dp, vertical = 14.dp),
            ) {
                if (infoOpen) {
                    ViewerInfo(item = current)
                    Spacer(Modifier.height(10.dp))
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    FootPill(
                        label = "详情",
                        active = infoOpen,
                        onClick = { infoOpen = !infoOpen },
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        "上下滑动切换图片",
                        color = Color.White.copy(alpha = 0.66f),
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.weight(1f),
                    )
                    FootPill(
                        label = "保存",
                        active = false,
                        onClick = { saveImage(context, current) },
                    )
                }
            }
        }
    }
}

@Composable
private fun HeadButton(onClick: () -> Unit, content: @Composable () -> Unit) {
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(Color.Black.copy(alpha = 0.4f))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        content()
    }
}

@Composable
private fun FootPill(label: String, active: Boolean, onClick: () -> Unit) {
    Text(
        label,
        color = if (active) Color.Black else Color.White,
        style = MaterialTheme.typography.labelMedium,
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(if (active) Color.White else Color.White.copy(alpha = 0.16f))
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp),
    )
}

@Composable
private fun ViewerPage(
    item: ImageItem,
    onTap: () -> Unit,
    onLongPress: () -> Unit,
) {
    // 图片预览和小程序一致：先 1080 缩略图/1600 压缩图，避免一进来就拉原图；视频仍用视频直链
    val url = if (item.isVideo) {
        listOf(item.rawUrl, item.url).firstOrNull { !it.isNullOrBlank() }?.trim().orEmpty()
    } else {
        item.previewImageUrl()
    }
    var scale by remember(item.id, item.url) { mutableStateOf(1f) }
    var offset by remember(item.id, item.url) { mutableStateOf(Offset.Zero) }
    // 只有放大后才接管拖动手势；1x 时不拦截，VerticalPager 才能正常上下滑动切图
    val zoomed = scale > 1.01f
    Box(
        modifier = Modifier
            .fillMaxSize()
            .pointerInput(item.id, item.url) {
                detectTapGestures(
                    onTap = { onTap() },
                    onLongPress = { onLongPress() },
                    onDoubleTap = {
                        // 双击在 1x 与 2.5x 之间切换，回到 1x 时同时复位平移
                        if (scale > 1.01f) {
                            scale = 1f
                            offset = Offset.Zero
                        } else {
                            scale = 2.5f
                        }
                    },
                )
            }
            .then(
                if (zoomed) {
                    Modifier.pointerInput(item.id, item.url) {
                        detectTransformGestures { _, pan, zoom, _ ->
                            val next = (scale * zoom).coerceIn(1f, 5f)
                            if (next <= 1.01f) {
                                scale = 1f
                                offset = Offset.Zero
                            } else {
                                offset += pan
                                scale = next
                            }
                        }
                    }
                } else {
                    Modifier
                }
            ),
        contentAlignment = Alignment.Center,
    ) {
        if (url.isNullOrBlank()) {
            Text("无图片地址", color = Color.White)
        } else if (item.isVideo) {
            VideoPage(url = url)
        } else {
            GalleryMediaImage(
                model = url,
                contentDescription = item.title,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer(
                        scaleX = scale,
                        scaleY = scale,
                        translationX = offset.x,
                        translationY = offset.y,
                    ),
                indicatorSize = 32.dp,
            )
        }
    }
}

@Composable
private fun VideoPage(url: String) {
    var ready by remember(url) { mutableStateOf(false) }
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { context ->
                VideoView(context).apply {
                    setOnPreparedListener { player ->
                        player.isLooping = true
                        ready = true
                        start()
                    }
                    setVideoURI(Uri.parse(url))
                    setMediaController(MediaController(context).also { it.setAnchorView(this) })
                }
            },
            update = { view ->
                if (view.tag != url) {
                    view.tag = url
                    view.setVideoURI(Uri.parse(url))
                    view.start()
                }
            },
        )
        if (!ready) {
            CircularProgressIndicator(
                modifier = Modifier.size(32.dp),
                strokeWidth = 2.dp,
                color = Color.White,
            )
        }
    }
}

@Composable
private fun ViewerInfo(item: ImageItem, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Color.Black.copy(alpha = 0.62f))
            .padding(horizontal = 16.dp, vertical = 14.dp),
    ) {
        Text(
            if (item.isVideo) "影片详情" else "图片详情",
            color = Color.White,
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.SemiBold,
        )
        val time = item.capturedAt ?: item.createdAt
        if (!time.isNullOrBlank()) {
            Spacer(Modifier.height(6.dp))
            InfoRow("上传时间", shortTime(time))
        }
        val w = item.width ?: 0
        val h = item.height ?: 0
        if (w > 0 && h > 0) {
            InfoRow("尺寸", "$w × $h")
        }
        val name = item.filename ?: item.title
        if (!name.isNullOrBlank()) {
            InfoRow("文件名", name, maxLines = 1)
        }
    }
}

@Composable
private fun InfoRow(key: String, value: String, maxLines: Int = 2) {
    Spacer(Modifier.height(4.dp))
    Row(verticalAlignment = Alignment.Top) {
        Text(
            key,
            color = Color.White.copy(alpha = 0.58f),
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.width(72.dp),
        )
        Text(
            value,
            color = Color.White.copy(alpha = 0.9f),
            style = MaterialTheme.typography.bodySmall,
            maxLines = maxLines,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private fun saveImage(context: Context, item: ImageItem) {
    val url = item.originalImageUrl()
    if (url.isNullOrBlank()) {
        Toast.makeText(context, "暂无可保存的图片", Toast.LENGTH_SHORT).show()
        return
    }
    val fallbackExt = if (item.isVideo) ".mp4" else ".jpg"
    val rawName = item.filename?.takeIf { it.isNotBlank() }
        ?: "gallery-${item.id ?: System.currentTimeMillis()}$fallbackExt"
    val fileName = if (rawName.contains(".")) rawName else "$rawName$fallbackExt"
    try {
        val request = DownloadManager.Request(Uri.parse(url))
            .setMimeType(if (item.isVideo) "video/*" else "image/*")
            .setTitle(fileName)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
        val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        manager.enqueue(request)
        Toast.makeText(context, "已开始下载", Toast.LENGTH_SHORT).show()
                        com.shequn.gallery.data.AppNoticeCenter.trigger(trigger = "download_image")
    } catch (_: Exception) {
        Toast.makeText(context, "保存失败，请稍后重试", Toast.LENGTH_SHORT).show()
    }
}

private fun shortTime(raw: String): String {
    val text = raw.trim()
    if (text.length < 16) return text
    return text.replace("T", " ").take(16)
}
