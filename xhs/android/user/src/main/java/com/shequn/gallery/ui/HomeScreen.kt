package com.shequn.gallery.ui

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Refresh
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shequn.gallery.data.AlbumItem
import com.shequn.gallery.data.AppPageResponse
import com.shequn.gallery.data.PointState
import com.shequn.gallery.data.UserProfile

private val serif = FontFamily.Serif
private val mono = FontFamily.Monospace

@Composable
fun HomeScreen(
    profile: UserProfile?,
    points: PointState?,
    noticeUnread: Int,
    albums: List<AlbumItem>,
    loading: Boolean,
    onRefresh: () -> Unit,
    onOpenAlbum: (Int) -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    diyHome: AppPageResponse? = null,
    onOpenPage: (String) -> Unit = {},
) {
    LaunchedEffect(Unit) { onRefresh() }

    val diy = diyHome
    if (diy != null && !diy.components.isNullOrEmpty()) {
        DiyHomeScreen(
            page = diy,
            profile = profile,
            albums = albums,
            onRefresh = onRefresh,
            onOpenAlbum = onOpenAlbum,
            onOpenPrivileges = onOpenPrivileges,
            onOpenNotices = onOpenNotices,
            onOpenPage = onOpenPage,
        )
        return
    }

    var filter by remember { mutableStateOf("all") }
    val filtered = when (filter) {
        "unlocked" -> albums.filter { it.unlocked == true }
        else -> albums
    }
    val hero = filtered.firstOrNull()
    val rest = if (hero != null) filtered.drop(1) else filtered

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.Bottom,
            ) {
                Text(
                    "相册集",
                    fontFamily = serif,
                    fontSize = 30.sp,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.onBackground,
                )
                Spacer(Modifier.size(10.dp))
                Text(
                    "${albums.size} 册",
                    fontFamily = mono,
                    fontSize = 13.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(bottom = 6.dp),
                )
                Spacer(Modifier.weight(1f))
                IconRound(onClick = onRefresh) {
                    Icon(
                        Icons.Filled.Refresh,
                        contentDescription = "刷新",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(19.dp),
                    )
                }
            }
        }

        if (hero != null) {
            item { HeroAlbumCard(hero) { onOpenAlbum(hero.id) } }
        }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(22.dp)) {
                FilterTab("全部", filter == "all") { filter = "all" }
                FilterTab("最新", filter == "latest") { filter = "latest" }
                FilterTab("已解锁", filter == "unlocked") { filter = "unlocked" }
            }
        }

        if (filtered.isEmpty()) {
            item {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(vertical = 28.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        if (loading) "加载中…" else "暂无可访问的相册",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        } else {
            items(rest.chunked(2)) { row ->
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    row.forEach { album ->
                        AlbumCoverCard(
                            album = album,
                            modifier = Modifier.weight(1f),
                            onClick = { onOpenAlbum(album.id) },
                        )
                    }
                    if (row.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun FilterTab(label: String, selected: Boolean, onClick: () -> Unit) {
    Column(
        modifier = Modifier.clickable(onClick = onClick),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            label,
            fontSize = 15.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) MaterialTheme.colorScheme.onBackground else MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(4.dp))
        Box(
            modifier = Modifier
                .size(width = if (selected) 20.dp else 0.dp, height = 2.dp)
                .background(MaterialTheme.colorScheme.primary),
        )
    }
}

@Composable
private fun HeroAlbumCard(album: AlbumItem, onClick: () -> Unit) {
    val unlocked = album.unlocked == true
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(190.dp)
            .clip(RoundedCornerShape(22.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .clickable(onClick = onClick),
    ) {
        Column(modifier = Modifier.padding(18.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "No.01",
                    fontFamily = mono,
                    fontSize = 12.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.weight(1f))
                if (unlocked) {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .background(MaterialTheme.colorScheme.primary)
                            .padding(horizontal = 7.dp, vertical = 2.dp),
                    ) {
                        Text("新", fontSize = 11.sp, color = MaterialTheme.colorScheme.onPrimary)
                    }
                } else {
                    Icon(
                        Icons.Filled.Lock,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(16.dp),
                    )
                }
            }
            Spacer(Modifier.weight(1f))
            Text(
                album.albumName.takeIf { it.isNotBlank() } ?: "未命名相册",
                fontFamily = serif,
                fontSize = 26.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onBackground,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(4.dp))
            val meta = buildString {
                album.accountName?.takeIf { it.isNotBlank() }?.let { append(it).append(" · ") }
                append(if (unlocked) "已解锁" else "未解锁")
            }
            Text(meta, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun AlbumCoverCard(album: AlbumItem, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val unlocked = album.unlocked == true
    Column(modifier = modifier.clickable(onClick = onClick)) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(0.86f)
                .clip(RoundedCornerShape(18.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
        ) {
            Text(
                "No.",
                fontFamily = mono,
                fontSize = 12.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(12.dp),
            )
            if (!unlocked) {
                Box(
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(10.dp)
                        .clip(RoundedCornerShape(8.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(4.dp),
                ) {
                    Icon(
                        Icons.Filled.Lock,
                        contentDescription = "未解锁",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(14.dp),
                    )
                }
            }
            Text(
                album.albumName.takeIf { it.isNotBlank() } ?: "未命名相册",
                fontFamily = serif,
                fontSize = 19.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onBackground,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .padding(12.dp),
            )
        }
        Spacer(Modifier.height(8.dp))
        val meta = buildString {
            album.accountName?.takeIf { it.isNotBlank() }?.let { append(it).append(" · ") }
            append(if (unlocked) "已解锁" else "未解锁")
        }
        Text(meta, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
fun AvatarCircle(url: String?, size: Int, frameUrl: String? = null) {
    Box(modifier = Modifier.size(size.dp), contentAlignment = Alignment.Center) {
        GalleryMediaImage(
            model = url,
            contentDescription = "头像",
            modifier = Modifier
                .size(size.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentScale = androidx.compose.ui.layout.ContentScale.Crop,
        )
        if (!frameUrl.isNullOrBlank()) {
            GalleryMediaImage(
                model = frameUrl,
                contentDescription = "头像框",
                modifier = Modifier.size((size * 1.3f).dp),
                contentScale = androidx.compose.ui.layout.ContentScale.Fit,
            )
        }
    }
}
