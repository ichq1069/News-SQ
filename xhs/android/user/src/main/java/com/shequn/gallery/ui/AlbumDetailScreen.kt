package com.shequn.gallery.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.shequn.gallery.data.ImageItem
import kotlin.math.roundToInt

@Composable
fun AlbumDetailScreen(
    bindingId: Int,
    viewModel: GalleryViewModel,
    onBack: () -> Unit,
    onOpenImage: (Int) -> Unit,
) {
    LaunchedEffect(bindingId) {
        viewModel.loadImages(bindingId, page = 1)
        com.shequn.gallery.data.AppNoticeCenter.trigger(page = "album_detail")
    }

    val images = viewModel.imagesFor(bindingId)
    val unlockMessage = viewModel.unlockMessage
    val needsUnlock = unlockMessage != null && images.isEmpty()

    Box(modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        when {
            needsUnlock -> UnlockState(
                message = unlockMessage ?: "该相册需要观看广告解锁",
                qrUrl = viewModel.unlockQrUrl,
                linkUrl = viewModel.unlockQrLinkUrl,
                qrLoading = viewModel.unlockQrLoading,
                error = viewModel.error,
                onBack = onBack,
                onRequestQr = { viewModel.requestUnlockQr(bindingId) },
                onCheckNow = { viewModel.checkUnlockNow(bindingId) },
            )

            viewModel.loading && images.isEmpty() -> {
                BackFab(onBack)
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
            }

            viewModel.error != null && images.isEmpty() -> {
                BackFab(onBack)
                Column(
                    modifier = Modifier.fillMaxSize().padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(viewModel.error ?: "", color = MaterialTheme.colorScheme.error)
                    Spacer(Modifier.height(12.dp))
                    Button(onClick = { viewModel.loadImages(bindingId, page = 1) }) {
                        Text("重试")
                    }
                }
            }

            else -> {
                Box(modifier = Modifier.fillMaxSize()) {
                Column(modifier = Modifier.fillMaxSize()) {
                    AlbumHero(
                        albumName = viewModel.albumName,
                        cover = images.firstOrNull { !it.isVideo }?.listImageUrl()?.takeIf { it.isNotBlank() }
                            ?: images.firstOrNull()?.listImageUrl(),
                        stats = viewModel.albumStats,
                        validUntil = viewModel.validUntil,
                        cutoffLabel = viewModel.cutoffLabel,
                        onBack = onBack,
                        onRefresh = { viewModel.loadImages(bindingId, page = 1, type = viewModel.mediaType) },
                    )
                    if (images.isEmpty()) {
                        Box(
                            modifier = Modifier.fillMaxSize().padding(24.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(
                                    if (viewModel.mediaType == "video") "相册暂无影片" else "相册暂无照片",
                                    style = MaterialTheme.typography.titleMedium,
                                )
                                Spacer(Modifier.height(6.dp))
                                Text(
                                    "换个标签看看，或稍后再来",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                    } else {
                        AlbumGrid(
                            images = images,
                            total = viewModel.imagesTotal,
                            page = viewModel.imagesPage,
                            loading = viewModel.loading,
                            mediaType = viewModel.mediaType,
                            onOpenImage = onOpenImage,
                            onLoadMore = {
                                viewModel.loadImages(
                                    bindingId,
                                    page = viewModel.imagesPage + 1,
                                    append = true,
                                    type = viewModel.mediaType,
                                )
                            },
                        )
                    }
                }
                AlbumBottomTabs(
                    selected = viewModel.mediaType,
                    onSelect = { type ->
                        if (type != viewModel.mediaType) {
                            viewModel.loadImages(bindingId, page = 1, type = type)
                        }
                    },
                    modifier = Modifier.align(Alignment.BottomCenter),
                )
                }
            }
        }
    }
}

@Composable
private fun AlbumHero(
    albumName: String?,
    cover: String?,
    stats: Map<String, Any?>,
    validUntil: String?,
    cutoffLabel: String?,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
) {
    val photos = statValue(stats, "photos")
    val videos = statValue(stats, "videos")
    val views = statValue(stats, "mini_view_count").takeIf { it > 0 } ?: statValue(stats, "view_count")

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(268.dp)
            .background(MaterialTheme.colorScheme.surfaceVariant),
    ) {
        if (!cover.isNullOrBlank()) {
            GalleryMediaImage(
                model = cover,
                contentDescription = albumName,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
                indicatorSize = 30.dp,
            )
        }
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(
                    Brush.verticalGradient(
                        colors = listOf(
                            Color.Black.copy(alpha = 0.35f),
                            Color.Transparent,
                            Color.Black.copy(alpha = 0.82f),
                        ),
                    ),
                ),
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 8.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            CircleIconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回", tint = Color.White)
            }
            CircleIconButton(onClick = onRefresh) {
                Icon(Icons.Filled.Refresh, contentDescription = "刷新", tint = Color.White)
            }
        }
        Column(
            modifier = Modifier
                .align(Alignment.BottomStart)
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 18.dp),
        ) {
            Text(
                text = albumName?.takeIf { it.isNotBlank() } ?: "相册",
                color = Color.White,
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (!validUntil.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    "解锁有效至今日 $validUntil",
                    color = Color.White.copy(alpha = 0.85f),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            if (!cutoffLabel.isNullOrBlank()) {
                Spacer(Modifier.height(2.dp))
                Text(
                    cutoffLabel,
                    color = Color.White.copy(alpha = 0.85f),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            Spacer(Modifier.height(14.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                HeroStat(photos, "照片")
                HeroDivider()
                HeroStat(videos, "视频")
                HeroDivider()
                HeroStat(views, "浏览")
            }
        }
    }
}

@Composable
private fun HeroStat(value: Int, label: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            value.toString(),
            color = Color.White,
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
        )
        Text(
            label,
            color = Color.White.copy(alpha = 0.75f),
            style = MaterialTheme.typography.labelSmall,
        )
    }
}

@Composable
private fun HeroDivider() {
    Box(
        modifier = Modifier
            .padding(horizontal = 16.dp)
            .size(width = 1.dp, height = 22.dp)
            .background(Color.White.copy(alpha = 0.3f)),
    )
}

@Composable
private fun AlbumBottomTabs(
    selected: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.96f)),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(0.5.dp)
                .background(MaterialTheme.colorScheme.outline),
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .height(52.dp),
        ) {
            BottomTab("照片", "image", selected, onSelect, Modifier.weight(1f))
            BottomTab("影片", "video", selected, onSelect, Modifier.weight(1f))
        }
    }
}

@Composable
private fun BottomTab(
    label: String,
    value: String,
    selected: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val on = selected == value
    Box(
        modifier = modifier
            .fillMaxSize()
            .clickable { onSelect(value) },
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            color = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal,
        )
        if (on) {
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 8.dp)
                    .size(width = 16.dp, height = 2.dp)
                    .clip(RoundedCornerShape(2.dp))
                    .background(MaterialTheme.colorScheme.primary),
            )
        }
    }
}

@Composable
private fun AlbumGrid(
    images: List<ImageItem>,
    total: Int,
    page: Int,
    loading: Boolean,
    mediaType: String,
    onOpenImage: (Int) -> Unit,
    onLoadMore: () -> Unit,
) {
    val state = rememberLazyGridState()
    val nearEnd by remember {
        derivedStateOf {
            val info = state.layoutInfo
            val last = info.visibleItemsInfo.lastOrNull()?.index ?: -1
            info.totalItemsCount > 0 && last >= info.totalItemsCount - 7
        }
    }
    LaunchedEffect(nearEnd, images.size, total, loading) {
        if (nearEnd && images.size < total && !loading) onLoadMore()
    }

    LazyVerticalGrid(
        columns = GridCells.Fixed(3),
        state = state,
        contentPadding = PaddingValues(start = 2.dp, end = 2.dp, top = 2.dp, bottom = 76.dp),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
        modifier = Modifier.fillMaxSize(),
    ) {
        itemsIndexed(images, key = { index, item -> item.id ?: "idx-$index" }) { index, item ->
            AlbumCell(item = item, onClick = { onOpenImage(index) })
        }
        item(span = { GridItemSpan(maxLineSpan) }) {
            val hasMore = images.size < total
            Box(
                modifier = Modifier.fillMaxWidth().padding(vertical = 18.dp),
                contentAlignment = Alignment.Center,
            ) {
                when {
                    loading -> CircularProgressIndicator(modifier = Modifier.size(22.dp), strokeWidth = 2.dp)
                    hasMore -> OutlinedButton(onClick = onLoadMore) {
                        Text("加载更多 (${images.size}/$total)")
                    }
                    else -> Text(
                        "已加载全部",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
    }
}

@Composable
private fun AlbumCell(item: ImageItem, onClick: () -> Unit) {
    val url = item.listImageUrl()
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(1f)
            .clip(RoundedCornerShape(2.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        if (url.isNullOrBlank()) {
            Text("—", color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            GalleryMediaImage(
                model = url,
                contentDescription = item.title,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
                indicatorSize = 20.dp,
            )
        }
        if (item.isVideo) {
            Box(
                modifier = Modifier.size(36.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.42f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Filled.PlayArrow,
                    contentDescription = "视频",
                    tint = Color.White,
                    modifier = Modifier.size(22.dp),
                )
            }
            val duration = formatDuration(item.duration)
            if (duration.isNotBlank()) {
                Text(
                    duration,
                    color = Color.White,
                    style = MaterialTheme.typography.labelSmall,
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(5.dp)
                        .clip(RoundedCornerShape(4.dp))
                        .background(Color.Black.copy(alpha = 0.55f))
                        .padding(horizontal = 5.dp, vertical = 1.dp),
                )
            }
        }
    }
}

@Composable
private fun CircleIconButton(onClick: () -> Unit, content: @Composable () -> Unit) {
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .background(Color.Black.copy(alpha = 0.32f))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        content()
    }
}

@Composable
private fun BackFab(onBack: () -> Unit) {
    Box(modifier = Modifier.fillMaxSize()) {
        Box(
            modifier = Modifier
                .statusBarsPadding()
                .padding(8.dp)
                .align(Alignment.TopStart),
        ) {
            CircleIconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
            }
        }
    }
}

@Composable
private fun UnlockState(
    message: String,
    qrUrl: String?,
    linkUrl: String?,
    qrLoading: Boolean,
    error: String?,
    onBack: () -> Unit,
    onRequestQr: () -> Unit,
    onCheckNow: () -> Unit,
) {
    val context = LocalContext.current
    Box(modifier = Modifier.fillMaxSize()) {
        BackFab(onBack)
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                modifier = Modifier
                    .size(64.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)),
                contentAlignment = Alignment.Center,
            ) {
                Text("锁", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.primary)
            }
            Spacer(Modifier.height(16.dp))
            Text("今日内容未解锁", style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(8.dp))
            Text(
                message,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            if (qrUrl != null) {
                Spacer(Modifier.height(20.dp))
                GalleryMediaImage(
                    model = qrUrl,
                    contentDescription = "小程序广告码",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.size(220.dp).clip(RoundedCornerShape(12.dp)),
                    indicatorSize = 26.dp,
                )
                Spacer(Modifier.height(12.dp))
                Text(
                    "请用微信扫码，在小程序观看广告后会自动解锁",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
                Spacer(Modifier.height(12.dp))
                Button(onClick = onCheckNow) { Text("我已完成解锁") }
                if (!linkUrl.isNullOrBlank()) {
                    Spacer(Modifier.height(8.dp))
                    OutlinedButton(onClick = {
                        val clipboard =
                            context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                        clipboard?.setPrimaryClip(ClipData.newPlainText("相册解锁链接", linkUrl))
                        Toast.makeText(context, "链接已复制，去微信粘贴打开", Toast.LENGTH_SHORT).show()
                    com.shequn.gallery.data.AppNoticeCenter.trigger(trigger = "copy_link")
                    }) { Text("复制链接，微信打开") }
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "不方便扫码时可复制链接，在微信里粘贴打开",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                }
            } else {
                Spacer(Modifier.height(20.dp))
                Button(enabled = !qrLoading, onClick = onRequestQr) {
                    Text(if (qrLoading) "生成中…" else "去看广告解锁")
                }
            }
            if (error != null) {
                Spacer(Modifier.height(8.dp))
                Text(
                    error,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodySmall,
                    textAlign = TextAlign.Center,
                )
            }
        }
    }
}

private fun statValue(stats: Map<String, Any?>, key: String): Int {
    return when (val v = stats[key]) {
        is Number -> v.toInt()
        is String -> v.toDoubleOrNull()?.let { it.roundToInt() } ?: 0
        else -> 0
    }
}

private fun formatDuration(seconds: Double?): String {
    val total = seconds?.toInt() ?: return ""
    if (total <= 0) return ""
    val m = total / 60
    val s = total % 60
    return if (m > 0) "%d:%02d".format(m, s) else "0:%02d".format(s)
}
