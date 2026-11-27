package com.shequn.gallery.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.shequn.gallery.data.ImageItem

@OptIn(ExperimentalMaterial3Api::class)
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
    var index by remember { mutableIntStateOf(startIndex.coerceIn(0, (images.size - 1).coerceAtLeast(0))) }
    val current: ImageItem? = images.getOrNull(index)

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(if (images.isEmpty()) "查看" else "${index + 1}/${images.size}")
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                    }
                },
                actions = {
                    if (images.size > 1) {
                        IconButton(
                            onClick = {
                                if (index > 0) index -= 1
                            },
                            enabled = index > 0,
                        ) {
                            Text("上一张")
                        }
                        Spacer(Modifier.width(4.dp))
                        IconButton(
                            onClick = {
                                if (index < images.lastIndex) index += 1
                            },
                            enabled = index < images.lastIndex,
                        ) {
                            Text("下一张")
                        }
                    }
                },
            )
        },
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .background(Color.Black),
            contentAlignment = Alignment.Center,
        ) {
            if (current == null) {
                Text("图片加载中…", color = Color.White)
            } else {
                val url = current.rawUrl ?: current.url ?: current.thumb
                if (url.isNullOrBlank()) {
                    Text("无图片地址", color = Color.White)
                } else {
                    AsyncImage(
                        model = url,
                        contentDescription = current.title,
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize(),
                    )
                }
            }
            if (images.size > 1) {
                Row(
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(16.dp)
                        .fillMaxWidth(),
                    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.SpaceEvenly,
                ) {
                    Text(
                        if (index > 0) "‹ 上一张" else " ",
                        color = if (index > 0) Color.White else Color.Transparent,
                    )
                    Text(
                        "${index + 1} / ${images.size}",
                        color = Color.White,
                        style = MaterialTheme.typography.labelLarge,
                    )
                    Text(
                        if (index < images.lastIndex) "下一张 ›" else " ",
                        color = if (index < images.lastIndex) Color.White else Color.Transparent,
                    )
                }
            }
        }
    }
}
