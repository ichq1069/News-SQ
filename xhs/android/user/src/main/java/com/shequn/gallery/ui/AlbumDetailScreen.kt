package com.shequn.gallery.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.shequn.gallery.data.ImageItem

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AlbumDetailScreen(
    bindingId: Int,
    viewModel: GalleryViewModel,
    onBack: () -> Unit,
    onOpenImage: (Int) -> Unit,
) {
    LaunchedEffect(bindingId) {
        viewModel.loadImages(bindingId, page = 1)
    }

    val images = viewModel.imagesFor(bindingId)
    val unlockMessage = viewModel.unlockMessage
    val needsUnlock = unlockMessage != null && images.isEmpty()

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("相册图片") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                    }
                },
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            if (needsUnlock) {
                val qrUrl = viewModel.unlockQrUrl
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        unlockMessage ?: "该相册需要观看广告解锁",
                        style = MaterialTheme.typography.bodyLarge,
                        textAlign = TextAlign.Center,
                    )
                    if (qrUrl != null) {
                        Spacer(Modifier.height(16.dp))
                        AsyncImage(
                            model = qrUrl,
                            contentDescription = "小程序广告码",
                            modifier = Modifier.size(220.dp),
                        )
                        Spacer(Modifier.height(12.dp))
                        Text(
                            "请用微信扫码，在小程序观看广告后会自动解锁",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            textAlign = TextAlign.Center,
                        )
                        Spacer(Modifier.height(12.dp))
                        Button(onClick = { viewModel.checkUnlockNow(bindingId) }) {
                            Text("我已完成解锁")
                        }
                    } else {
                        Spacer(Modifier.height(16.dp))
                        Button(
                            enabled = !viewModel.unlockQrLoading,
                            onClick = { viewModel.requestUnlockQr(bindingId) },
                        ) {
                            Text(if (viewModel.unlockQrLoading) "生成中…" else "获取小程序广告码")
                        }
                    }
                    if (viewModel.error != null) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            viewModel.error ?: "",
                            color = MaterialTheme.colorScheme.error,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            } else if (viewModel.loading && images.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
            } else if (viewModel.error != null && images.isEmpty()) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(viewModel.error ?: "", color = MaterialTheme.colorScheme.error)
                    Spacer(Modifier.height(12.dp))
                    Button(onClick = { viewModel.loadImages(bindingId, page = 1) }) {
                        Text("重试")
                    }
                }
            } else if (images.isEmpty()) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        if (viewModel.imagesTotal > 0) {
                            "当前筛选下没有可显示的图片（共 ${viewModel.imagesTotal} 张）"
                        } else {
                            "暂无图片"
                        },
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.height(12.dp))
                    Button(onClick = { viewModel.loadImages(bindingId, page = 1) }) {
                        Text("刷新")
                    }
                }
            } else {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(3),
                    contentPadding = PaddingValues(8.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.fillMaxSize(),
                ) {
                    itemsIndexed(images) { index, item ->
                        GridImage(
                            item = item,
                            onClick = { onOpenImage(index) },
                        )
                    }
                }
                if (images.size < viewModel.imagesTotal && !viewModel.loading) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(12.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Button(onClick = { viewModel.loadImages(bindingId, page = viewModel.imagesPage + 1, append = true) }) {
                            Text("加载更多 (${images.size}/${viewModel.imagesTotal})")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun GridImage(item: ImageItem, onClick: () -> Unit) {
    val url = item.thumb ?: item.url ?: item.rawUrl
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(1f)
            .clip(RoundedCornerShape(6.dp))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        if (url.isNullOrBlank()) {
            Text("—", color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            AsyncImage(
                model = url,
                contentDescription = item.title,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
    }
}
