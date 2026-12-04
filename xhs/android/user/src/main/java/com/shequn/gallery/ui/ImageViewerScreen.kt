package com.shequn.gallery.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.pager.VerticalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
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
    }

    val images = viewModel.imagesFor(bindingId)
    if (images.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize().background(Color.Black), contentAlignment = Alignment.Center) {
            Text("图片加载中…", color = Color.White)
        }
        return
    }

    val pagerState = rememberPagerState(
        initialPage = startIndex.coerceIn(0, images.lastIndex),
        pageCount = { images.size },
    )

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
            ViewerPage(item)
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .background(Color.Black.copy(alpha = 0.4f))
                    .clickable(onClick = onBack),
                contentAlignment = Alignment.Center,
            ) {
                Icon(Icons.Filled.Close, contentDescription = "关闭", tint = Color.White)
            }
            Text(
                "${pagerState.currentPage + 1} / ${images.size}",
                color = Color.White,
                style = MaterialTheme.typography.labelLarge,
            )
            Spacer(Modifier.size(40.dp))
        }

        val current = images.getOrNull(pagerState.currentPage)
        if (current != null) {
            ViewerInfo(
                item = current,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .navigationBarsPadding(),
            )
        }
    }
}

@Composable
private fun ViewerPage(item: ImageItem) {
    val url = item.rawUrl ?: item.url ?: item.thumb
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        if (url.isNullOrBlank()) {
            Text("无图片地址", color = Color.White)
        } else {
            AsyncImage(
                model = if (item.isVideo) (item.thumb ?: url) else url,
                contentDescription = item.title,
                contentScale = ContentScale.Fit,
                modifier = Modifier.fillMaxSize(),
            )
        }
        if (item.isVideo) {
            Box(
                modifier = Modifier.size(64.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.45f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Filled.PlayArrow,
                    contentDescription = "视频",
                    tint = Color.White,
                    modifier = Modifier.size(40.dp),
                )
            }
        }
    }
}

@Composable
private fun ViewerInfo(item: ImageItem, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 14.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(Color.Black.copy(alpha = 0.42f))
            .padding(horizontal = 16.dp, vertical = 12.dp),
    ) {
        Text(
            if (item.isVideo) "影片" else "图片",
            color = Color.White,
            style = MaterialTheme.typography.titleSmall,
        )
        val time = item.capturedAt ?: item.createdAt
        if (!time.isNullOrBlank()) {
            Spacer(Modifier.height(4.dp))
            Text("拍摄/上传 ${shortTime(time)}", color = Color.White.copy(alpha = 0.8f), style = MaterialTheme.typography.bodySmall)
        }
        val w = item.width ?: 0
        val h = item.height ?: 0
        if (w > 0 && h > 0) {
            Spacer(Modifier.height(2.dp))
            Text("尺寸 $w × $h", color = Color.White.copy(alpha = 0.8f), style = MaterialTheme.typography.bodySmall)
        }
        val name = item.filename ?: item.title
        if (!name.isNullOrBlank()) {
            Spacer(Modifier.height(2.dp))
            Text(
                name,
                color = Color.White.copy(alpha = 0.8f),
                style = MaterialTheme.typography.bodySmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

private fun shortTime(raw: String): String {
    val text = raw.trim()
    if (text.length < 16) return text
    return text.replace("T", " ").take(16)
}
