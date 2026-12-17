package com.shequn.gallery.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import com.shequn.gallery.data.AlbumItem
import com.shequn.gallery.data.AppPageComponent
import com.shequn.gallery.data.AppPageResponse
import com.shequn.gallery.data.UserProfile

@Composable
fun DiyHomeScreen(
    page: AppPageResponse,
    profile: UserProfile?,
    albums: List<AlbumItem>,
    onRefresh: () -> Unit,
    onOpenAlbum: (Int) -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    onOpenPage: (String) -> Unit = {},
) {
    val context = LocalContext.current
    val blocks = page.components.orEmpty()
    val onAction: (String) -> Unit = { link ->
        handleDiyLink(context, link, onOpenAlbum, onOpenPrivileges, onOpenNotices, onOpenPage)
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(diyColor(page.theme?.str("background"), MaterialTheme.colorScheme.background))
            .statusBarsPadding(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "__diy_header") {
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = page.title?.takeIf { it.isNotBlank() } ?: "首页",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.weight(1f),
                )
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
        items(blocks, key = { it.id ?: it.type + blocks.indexOf(it) }) { block ->
            DiyBlockView(
                block = block,
                profile = profile,
                albums = albums,
                onAction = onAction,
                onOpenAlbum = onOpenAlbum,
            )
        }
    }
}

@Composable
fun DiySubPageScreen(
    page: AppPageResponse,
    profile: UserProfile?,
    albums: List<AlbumItem>,
    onBack: () -> Unit,
    onOpenAlbum: (Int) -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    onOpenPage: (String) -> Unit = {},
) {
    val context = LocalContext.current
    val blocks = page.components.orEmpty()
    val onAction: (String) -> Unit = { link ->
        handleDiyLink(context, link, onOpenAlbum, onOpenPrivileges, onOpenNotices, onOpenPage)
    }
    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(diyColor(page.theme?.str("background"), MaterialTheme.colorScheme.background))
            .statusBarsPadding(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item(key = "__diy_sub_header") {
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                IconRound(onClick = onBack) {
                    Icon(
                        Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = "返回",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(19.dp),
                    )
                }
                Text(
                    text = page.title?.takeIf { it.isNotBlank() } ?: "页面",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.weight(1f).padding(start = 8.dp),
                )
            }
        }
        items(blocks, key = { it.id ?: it.type + blocks.indexOf(it) }) { block ->
            DiyBlockView(
                block = block,
                profile = profile,
                albums = albums,
                onAction = onAction,
                onOpenAlbum = onOpenAlbum,
            )
        }
    }
}

@Composable
private fun DiyBlockView(
    block: AppPageComponent,
    profile: UserProfile?,
    albums: List<AlbumItem>,
    onAction: (String) -> Unit,
    onOpenAlbum: (Int) -> Unit,
) {
    val props = block.props
    when (block.type) {
        "banner" -> DiyBanner(props, onAction)
        "image" -> DiyImage(props, onAction)
        "text" -> DiyText(props)
        "notice" -> DiyNotice(props)
        "button" -> DiyButton(props, onAction)
        "albums" -> DiyAlbums(props, albums, onOpenAlbum)
        "grid" -> DiyGrid(props, onAction)
        "divider" -> DiyDivider(props)
        "spacer" -> Spacer(Modifier.height(diyDp(props.i("height", 32))))
        "card" -> DiyCard(props, onAction)
        "rich_text" -> DiyRichText(props)
        "nav" -> DiyNav(props, onAction)
        "profile" -> DiyProfile(props, profile)
        "tabs" -> DiyTabs(props, profile, albums, onAction, onOpenAlbum)
        "columns" -> DiyColumns(props, profile, albums, onAction, onOpenAlbum)
        "reader" -> DiyReader(props, onAction)
        else -> Unit
    }
}

@Composable
private fun DiyBanner(props: JsonObject?, onAction: (String) -> Unit) {
    val images = props?.arr("images")?.mapNotNull { image ->
        when {
            image.isJsonPrimitive -> image.asString
            image.isJsonObject -> image.asJsonObject.str("url").ifBlank { image.asJsonObject.str("src") }
            else -> ""
        }
    }?.filter { it.isNotBlank() }.orEmpty()
    if (images.isEmpty()) return
    val height = diyDp(props.i("height", 320))
    val links = props?.arr("links")
    LazyRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        items(images) { url ->
            val index = images.indexOf(url)
            val link = links?.let { if (index in 0 until it.size()) it[index].asString else "" }.orEmpty()
            GalleryMediaImage(
                model = url,
                contentDescription = null,
                modifier = Modifier
                    .fillParentMaxWidth()
                    .height(height)
                    .clip(RoundedCornerShape(16.dp))
                    .clickable(enabled = link.isNotBlank()) { onAction(link) },
                contentScale = ContentScale.Crop,
            )
        }
    }
}

@Composable
private fun DiyImage(props: JsonObject?, onAction: (String) -> Unit) {
    val url = props.str("url").ifBlank { props.str("src") }
    if (url.isBlank()) return
    val height = diyDp(props.i("height", 0))
    val modifier = if (props.i("height", 0) > 0) {
        Modifier.fillMaxWidth().height(height)
    } else {
        Modifier.fillMaxWidth().aspectRatio(4f / 3f)
    }
    GalleryMediaImage(
        model = url,
        contentDescription = null,
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .clickable(enabled = props.str("link").isNotBlank()) { onAction(props.str("link")) },
        contentScale = ContentScale.Crop,
    )
}

@Composable
private fun DiyText(props: JsonObject?) {
    val content = props.str("content").ifBlank { props.str("text") }
    if (content.isBlank()) return
    val align = when (props.str("align")) {
        "center" -> TextAlign.Center
        "right" -> TextAlign.End
        else -> TextAlign.Start
    }
    Text(
        text = content,
        fontSize = (props.i("size", 30) / 2f).sp,
        color = diyColor(props.str("color"), MaterialTheme.colorScheme.onBackground),
        textAlign = align,
        lineHeight = (props.i("size", 30) / 2f * 1.7f).sp,
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun DiyNotice(props: JsonObject?) {
    val text = props.str("text").ifBlank { props.str("content") }
    if (text.isBlank()) return
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(diyColor(props.str("background"), MaterialTheme.colorScheme.surfaceVariant))
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Text(
            text = text,
            fontSize = (props.i("size", 26) / 2f).sp,
            color = diyColor(props.str("color"), MaterialTheme.colorScheme.onSurfaceVariant),
            lineHeight = (props.i("size", 26) / 2f * 1.6f).sp,
        )
    }
}

@Composable
private fun DiyButton(props: JsonObject?, onAction: (String) -> Unit) {
    val text = props.str("text").ifBlank { props.str("content") }
    if (text.isBlank()) return
    Button(
        onClick = { onAction(props.str("link")) },
        modifier = Modifier.fillMaxWidth(),
        colors = ButtonDefaults.buttonColors(
            containerColor = diyColor(props.str("background"), MaterialTheme.colorScheme.primary),
            contentColor = diyColor(props.str("color"), Color.White),
        ),
        shape = RoundedCornerShape(12.dp),
    ) {
        Text(text, fontSize = (props.i("size", 28) / 2f).sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun DiyAlbums(props: JsonObject?, albums: List<AlbumItem>, onOpenAlbum: (Int) -> Unit) {
    val title = props.str("title")
    val ids = props.arr("albumIds")?.mapNotNull { runCatching { it.asInt }.getOrNull() }.orEmpty()
    val shown = if (ids.isEmpty()) albums else albums.filter { it.id in ids }
    Column(modifier = Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (title.isNotBlank()) {
            Text(
                title,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                color = diyColor(props.str("titleColor"), MaterialTheme.colorScheme.onBackground),
            )
        }
        if (shown.isEmpty()) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 28.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text("暂无可访问的相册", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        } else {
            shown.forEachIndexed { index, album ->
                DiyAlbumRow(index + 1, album) { onOpenAlbum(album.id) }
            }
        }
    }
}

@Composable
private fun DiyAlbumRow(index: Int, album: AlbumItem, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(44.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                index.toString().padStart(2, '0'),
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
            )
        }
        Column(modifier = Modifier.weight(1f).padding(horizontal = 12.dp)) {
            Text(
                album.albumName.takeIf { it.isNotBlank() } ?: "未命名相册",
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = FontWeight.Medium,
                color = MaterialTheme.colorScheme.onBackground,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (album.unlocked == true) {
                Text("已解锁", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Icon(
            Icons.Filled.ChevronRight,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.outline,
            modifier = Modifier.size(18.dp),
        )
    }
}

@Composable
private fun DiyGrid(props: JsonObject?, onAction: (String) -> Unit) {
    val images = props?.arr("images")?.mapNotNull { image ->
        when {
            image.isJsonPrimitive -> image.asString
            image.isJsonObject -> image.asJsonObject.str("url").ifBlank { image.asJsonObject.str("src") }
            else -> ""
        }
    }?.filter { it.isNotBlank() }.orEmpty()
    if (images.isEmpty()) return
    val columns = props.i("columns", 3).coerceIn(2, 4)
    val cellHeight = diyDp(props.i("height", 220))
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        images.chunked(columns).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { url ->
                    GalleryMediaImage(
                        model = url,
                        contentDescription = null,
                        modifier = Modifier
                            .weight(1f)
                            .height(cellHeight)
                            .clip(RoundedCornerShape(10.dp))
                            .clickable(enabled = props.str("link").isNotBlank()) { onAction(props.str("link")) },
                        contentScale = ContentScale.Crop,
                    )
                }
                repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

@Composable
private fun DiyDivider(props: JsonObject?) {
    Spacer(Modifier.height(diyDp(props.i("margin", 24))))
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height((props.i("height", 1)).coerceAtLeast(1).dp)
            .background(diyColor(props.str("color"), MaterialTheme.colorScheme.outlineVariant)),
    )
}

@Composable
private fun DiyCard(props: JsonObject?, onAction: (String) -> Unit) {
    val src = props.str("url").ifBlank { props.str("src") }
    val title = props.str("title")
    val description = props.str("description")
    if (src.isBlank() && title.isBlank()) return
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable(enabled = props.str("link").isNotBlank()) { onAction(props.str("link")) },
    ) {
        if (src.isNotBlank()) {
            GalleryMediaImage(
                model = src,
                contentDescription = null,
                modifier = Modifier.fillMaxWidth().aspectRatio(16f / 9f),
                contentScale = ContentScale.Crop,
            )
        }
        Column(modifier = Modifier.padding(14.dp)) {
            if (title.isNotBlank()) {
                Text(title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.onSurface)
            }
            if (description.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (props.str("buttonText").isNotBlank()) {
                Spacer(Modifier.height(10.dp))
                Button(onClick = { onAction(props.str("link")) }, shape = RoundedCornerShape(10.dp)) {
                    Text(props.str("buttonText"))
                }
            }
        }
    }
}

@Composable
private fun DiyReader(props: JsonObject?, onAction: (String) -> Unit) {
    val title = props.str("title").ifBlank { "在线阅读" }
    val description = props.str("description").ifBlank { "PDF 文档与图文文章在线阅读" }
    val buttonText = props.str("buttonText").ifBlank { "进入阅读" }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable { onAction("reader:open") }
            .padding(16.dp),
    ) {
        Text(
            title,
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            description,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(12.dp))
        Button(onClick = { onAction("reader:open") }, shape = RoundedCornerShape(10.dp)) {
            Text(buttonText)
        }
    }
}

@Composable
private fun DiyRichText(props: JsonObject?) {
    val html = props.str("html").ifBlank { props.str("content") }
    val text = stripHtml(html)
    if (text.isBlank()) return
    Text(
        text = text,
        fontSize = (props.i("size", 28) / 2f).sp,
        color = diyColor(props.str("color"), MaterialTheme.colorScheme.onBackground),
        lineHeight = (props.i("size", 28) / 2f * 1.8f).sp,
        modifier = Modifier.fillMaxWidth(),
    )
}

@Composable
private fun DiyNav(props: JsonObject?, onAction: (String) -> Unit) {
    val items = props.arr("navItems")?.mapNotNull { item ->
        val obj = item.takeIf { it.isJsonObject }?.asJsonObject ?: return@mapNotNull null
        val label = obj.str("label")
        if (label.isBlank()) null else Triple(obj.str("icon"), label, obj.str("link"))
    }.orEmpty()
    if (items.isEmpty()) return
    val columns = props.i("columns", 4).coerceIn(2, 4)
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        items.chunked(columns).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { (icon, label, link) ->
                    Column(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(12.dp))
                            .clickable { onAction(link) }
                            .padding(vertical = 10.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(icon, fontSize = 20.sp)
                        Spacer(Modifier.height(4.dp))
                        Text(label, style = MaterialTheme.typography.labelSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

@Composable
private fun DiyProfile(props: JsonObject?, profile: UserProfile?) {
    val title = props.str("title")
    Column(modifier = Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (title.isNotBlank()) {
            Text(title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            AvatarCircle(url = profile?.avatarUrl, size = 52)
            Column(modifier = Modifier.weight(1f).padding(start = 12.dp)) {
                Text(
                    profile?.nickname?.takeIf { it.isNotBlank() } ?: "相册用户",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    if (props.b("showUid") && profile?.uid?.isNotBlank() == true) "ID ${profile.uid}" else "欢迎回来",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun DiyTabs(
    props: JsonObject?,
    profile: UserProfile?,
    albums: List<AlbumItem>,
    onAction: (String) -> Unit,
    onOpenAlbum: (Int) -> Unit,
) {
    val tabs = props.arr("tabs")?.filter { it.isJsonObject }?.map { it.asJsonObject }.orEmpty()
    if (tabs.isEmpty()) return
    var selected by remember { mutableIntStateOf(0) }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            tabs.forEachIndexed { index, tab ->
                val active = index == selected
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface)
                        .clickable { selected = index }
                        .padding(horizontal = 14.dp, vertical = 7.dp),
                ) {
                    Text(
                        tab.str("label"),
                        style = MaterialTheme.typography.labelMedium,
                        color = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
        val activeTab = tabs.getOrNull(selected) ?: tabs.first()
        val components = activeTab.arr("components")?.filter { it.isJsonObject }?.map { it.asJsonObject }.orEmpty()
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            components.forEachIndexed { index, raw ->
                DiyBlockView(
                    block = AppPageComponent(
                        id = raw.str("id").ifBlank { "tab-block-$index" },
                        type = raw.str("type"),
                        props = raw.obj("props"),
                    ),
                    profile = profile,
                    albums = albums,
                    onAction = onAction,
                    onOpenAlbum = onOpenAlbum,
                )
            }
        }
    }
}

@Composable
private fun DiyColumns(
    props: JsonObject?,
    profile: UserProfile?,
    albums: List<AlbumItem>,
    onAction: (String) -> Unit,
    onOpenAlbum: (Int) -> Unit,
) {
    val panes = props.arr("panes")?.filter { it.isJsonObject }?.map { it.asJsonObject }.orEmpty()
    if (panes.size < 2) return
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.Top) {
        panes.forEachIndexed { paneIndex, pane ->
            val width = pane.i("width", 100 / panes.size).coerceIn(15, 85)
            Column(modifier = Modifier.weight(width.toFloat()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                val components = pane.arr("components")?.filter { it.isJsonObject }?.map { it.asJsonObject }.orEmpty()
                components.forEachIndexed { index, raw ->
                    DiyBlockView(
                        block = AppPageComponent(
                            id = raw.str("id").ifBlank { "pane-$paneIndex-$index" },
                            type = raw.str("type"),
                            props = raw.obj("props"),
                        ),
                        profile = profile,
                        albums = albums,
                        onAction = onAction,
                        onOpenAlbum = onOpenAlbum,
                    )
                }
            }
        }
    }
}

private fun handleDiyLink(
    context: Context,
    link: String,
    onOpenAlbum: (Int) -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    onOpenPage: (String) -> Unit = {},
) {
    val target = link.trim()
    if (target.isEmpty()) return
    if (target.startsWith("page:")) {
        val key = target.removePrefix("page:").trim()
        if (key.isNotEmpty()) {
            onOpenPage(key)
            return
        }
    }
    if (target.startsWith("album:")) {
        val id = target.removePrefix("album:").takeWhile { it.isDigit() }.toIntOrNull()
        if (id != null && id > 0) {
            onOpenAlbum(id)
            return
        }
    }
    if (target == "reader" || target.startsWith("reader:")) {
        runCatching {
            context.startActivity(Intent(context, ReaderActivity::class.java))
        }
        return
    }
    if (target.startsWith("privileges")) {
        onOpenPrivileges()
        return
    }
    if (target.startsWith("notices")) {
        onOpenNotices()
        return
    }
    if (target.startsWith("http://") || target.startsWith("https://")) {
        runCatching {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
        }
        return
    }
    val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
    clipboard?.setPrimaryClip(ClipData.newPlainText("link", target))
    Toast.makeText(context, "链接已复制", Toast.LENGTH_SHORT).show()
                    com.shequn.gallery.data.AppNoticeCenter.trigger(trigger = "copy_link")
}

private fun stripHtml(html: String): String {
    if (html.isBlank()) return ""
    return html
        .replace(Regex("(?i)<br\\s*/?>"), "\n")
        .replace(Regex("(?i)</p>"), "\n")
        .replace(Regex("<[^>]+>"), "")
        .replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .trim()
}

private fun diyDp(rpx: Int): androidx.compose.ui.unit.Dp = (rpx / 2f).dp

private fun diyColor(value: String?, fallback: Color): Color {
    val raw = value?.trim().orEmpty()
    if (raw.isEmpty()) return fallback
    return runCatching { Color(android.graphics.Color.parseColor(raw)) }.getOrDefault(fallback)
}

private fun JsonObject?.str(key: String): String {
    val element = this?.get(key) ?: return ""
    return if (element.isJsonPrimitive) runCatching { element.asString }.getOrDefault("") else ""
}

private fun JsonObject?.i(key: String, default: Int = 0): Int {
    val element = this?.get(key) ?: return default
    return if (element.isJsonPrimitive) runCatching { element.asInt }.getOrDefault(default) else default
}

private fun JsonObject?.b(key: String, default: Boolean = true): Boolean {
    val element = this?.get(key) ?: return default
    return if (element.isJsonPrimitive) runCatching { element.asBoolean }.getOrDefault(default) else default
}

private fun JsonObject?.obj(key: String): JsonObject? {
    val element = this?.get(key) ?: return null
    return if (element.isJsonObject) element.asJsonObject else null
}

private fun JsonObject?.arr(key: String): JsonArray? {
    val element = this?.get(key) ?: return null
    return if (element.isJsonArray) element.asJsonArray else null
}
