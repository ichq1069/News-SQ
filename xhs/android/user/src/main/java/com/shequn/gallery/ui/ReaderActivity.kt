package com.shequn.gallery.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.webkit.WebView
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items as gridItems
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import coil.compose.AsyncImage
import com.shequn.gallery.data.ApiClient
import com.shequn.gallery.data.ReaderDocItem
import com.shequn.gallery.data.ReaderTocItem
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile

private val BOOK_COVER_PALETTES = listOf(
    listOf(Color(0xFF4263EB), Color(0xFF91A7FF)),
    listOf(Color(0xFF7048E8), Color(0xFFB197FC)),
    listOf(Color(0xFF0CA678), Color(0xFF63E6BE)),
    listOf(Color(0xFFE8590C), Color(0xFFFFC078)),
    listOf(Color(0xFFC2255C), Color(0xFFFFA8C5)),
)

private data class ReaderProgress(val page: Int, val pageCount: Int)

private class ReaderProgressStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("gallery_reader_progress", Context.MODE_PRIVATE)

    fun get(docId: Int, version: String): ReaderProgress? {
        val savedVersion = prefs.getString("version_" + docId, null) ?: return null
        if (savedVersion != version) return null
        val total = prefs.getInt("total_" + docId, 0)
        if (total <= 0) return null
        val page = prefs.getInt("page_" + docId, 0).coerceIn(0, total - 1)
        return ReaderProgress(page = page, pageCount = total)
    }

    fun save(docId: Int, version: String, page: Int, pageCount: Int) {
        if (docId <= 0 || pageCount <= 0) return
        prefs.edit()
            .putInt("page_" + docId, page.coerceIn(0, pageCount - 1))
            .putInt("total_" + docId, pageCount)
            .putString("version_" + docId, version)
            .putInt("last_doc_id", docId)
            .apply()
    }

    fun lastDocId(): Int = prefs.getInt("last_doc_id", 0)
}

private fun readerDocVersion(doc: ReaderDocItem): String =
    doc.updatedAt.orEmpty() + ":" + doc.fileSize

class ReaderActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    ReaderZoneContent()
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ReaderZoneContent() {
    val context = LocalContext.current
    val progressStore = remember(context) { ReaderProgressStore(context) }
    var docs by remember { mutableStateOf<List<ReaderDocItem>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    var reloadTick by remember { mutableStateOf(0) }
    var selected by remember { mutableStateOf<ReaderDocItem?>(null) }
    var detail by remember { mutableStateOf<ReaderDocItem?>(null) }
    var detailLoading by remember { mutableStateOf(false) }
    var detailError by remember { mutableStateOf("") }
    var detailTick by remember { mutableStateOf(0) }

    LaunchedEffect(reloadTick) {
        loading = true
        error = ""
        try {
            docs = ApiClient.api.readerDocs().items.orEmpty()
        } catch (e: Exception) {
            error = ApiClient.httpMessage(e)
        } finally {
            loading = false
        }
    }

    LaunchedEffect(selected?.id, detailTick) {
        val current = selected ?: return@LaunchedEffect
        detailLoading = true
        detailError = ""
        if (detail?.id != current.id) {
            detail = docs.firstOrNull { it.id == current.id } ?: current
        }
        try {
            detail = ApiClient.api.readerDoc(current.id)
        } catch (e: Exception) {
            detailError = ApiClient.httpMessage(e)
        } finally {
            detailLoading = false
        }
    }

    val activeDoc = detail ?: selected

    BackHandler(enabled = selected != null) {
        selected = null
        detail = null
        detailError = ""
        detailLoading = false
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    if (selected != null) {
                        Text(
                            text = activeDoc?.title.orEmpty().ifBlank { "在线阅读" },
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            fontWeight = FontWeight.SemiBold,
                        )
                    } else {
                        Column {
                            Text("在线阅读", fontWeight = FontWeight.SemiBold)
                            Text(
                                text = "我的书架 · " + docs.size + " 本",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                },
                navigationIcon = {
                    if (selected != null) {
                        IconButton(onClick = {
                            selected = null
                            detail = null
                            detailError = ""
                            detailLoading = false
                        }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                        }
                    }
                },
            )
        },
    ) { padding ->
        Box(modifier = Modifier.fillMaxSize().padding(padding)) {
            when {
                selected != null -> ReaderDetailPane(
                    doc = activeDoc,
                    loading = detailLoading,
                    error = detailError,
                    onRetry = { detailTick += 1 },
                )
                loading -> Column(
                    modifier = Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    CircularProgressIndicator()
                    Spacer(Modifier.height(12.dp))
                    Text("正在整理书架...", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
                }
                error.isNotBlank() -> ReaderMessage(error = error, onRetry = { reloadTick += 1 })
                docs.isEmpty() -> Column(
                    modifier = Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("书架还是空的", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.height(6.dp))
                    Text("暂时没有可阅读的内容", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                else -> ShelfContent(
                    docs = docs,
                    progressStore = progressStore,
                    onOpen = { doc ->
                        selected = doc
                        detail = doc
                        detailError = ""
                        detailLoading = true
                        detailTick += 1
                    },
                )
            }
        }
    }
}

@Composable
private fun ShelfContent(docs: List<ReaderDocItem>, progressStore: ReaderProgressStore, onOpen: (ReaderDocItem) -> Unit) {
    var query by remember { mutableStateOf("") }
    var selectedCategory by remember { mutableStateOf("") }
    val categories = remember(docs) {
        listOf("") + docs.mapNotNull { doc ->
            doc.category?.trim()?.takeIf { it.isNotEmpty() }
        }.distinct()
    }
    val keyword = query.trim()
    val filtered = remember(docs, keyword, selectedCategory) {
        docs.filter { doc ->
            val category = doc.category.orEmpty().trim()
            val matchCategory = selectedCategory.isBlank() || category == selectedCategory
            val matchKeyword = keyword.isBlank() ||
                doc.title.orEmpty().contains(keyword, ignoreCase = true) ||
                doc.summary.orEmpty().contains(keyword, ignoreCase = true) ||
                category.contains(keyword, ignoreCase = true)
            matchCategory && matchKeyword
        }
    }
    val lastDoc = docs.firstOrNull { it.id == progressStore.lastDocId() }
    val lastProgress = lastDoc?.let { progressStore.get(it.id, readerDocVersion(it)) }

    Column(modifier = Modifier.fillMaxSize()) {
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 6.dp),
            singleLine = true,
            shape = RoundedCornerShape(14.dp),
            placeholder = { Text("搜索书名、简介或分类") },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { query = "" }) {
                        Icon(Icons.Default.Close, contentDescription = "清除")
                    }
                }
            },
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            categories.forEach { category ->
                val active = category == selectedCategory
                Surface(
                    shape = RoundedCornerShape(50),
                    color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
                    contentColor = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.clickable { selectedCategory = category },
                ) {
                    Text(
                        text = category.ifBlank { "全部" },
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp),
                        fontSize = 13.sp,
                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                    )
                }
            }
        }
        if (lastDoc != null && lastProgress != null && keyword.isBlank() && selectedCategory.isBlank()) {
            ContinueReadingCard(doc = lastDoc, progress = lastProgress, onClick = { onOpen(lastDoc) })
            Spacer(Modifier.height(4.dp))
        }
        if (filtered.isEmpty()) {
            Box(
                modifier = Modifier.fillMaxWidth().weight(1f),
                contentAlignment = Alignment.Center,
            ) {
                Text("没有找到匹配的书籍", color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(3),
                modifier = Modifier.fillMaxWidth().weight(1f),
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 6.dp, bottom = 24.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                gridItems(filtered, key = { it.id }) { doc ->
                    BookGridCard(
                        doc = doc,
                        progress = progressStore.get(doc.id, readerDocVersion(doc)),
                        onClick = { onOpen(doc) },
                    )
                }
            }
        }
    }
}

@Composable
private fun ContinueReadingCard(doc: ReaderDocItem, progress: ReaderProgress, onClick: () -> Unit) {
    val fraction = ((progress.page + 1).toFloat() / progress.pageCount.toFloat()).coerceIn(0f, 1f)
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = MaterialTheme.colorScheme.primaryContainer,
        contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp)
            .clickable(onClick = onClick),
    ) {
        Row(modifier = Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            BookCover(doc = doc, modifier = Modifier.width(48.dp).aspectRatio(0.72f), compact = true)
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    "继续阅读",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    doc.title.orEmpty(),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(8.dp))
                LinearProgressIndicator(
                    progress = { fraction },
                    modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)),
                    color = MaterialTheme.colorScheme.primary,
                    trackColor = MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.15f),
                )
                Spacer(Modifier.height(6.dp))
                val pageNumber = minOf(progress.page + 1, progress.pageCount)
                Text(
                    "第 " + pageNumber + " / " + progress.pageCount + " 页 · " + (fraction * 100).toInt() + "%",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.75f),
                )
            }
        }
    }
}

@Composable
private fun BookGridCard(doc: ReaderDocItem, progress: ReaderProgress?, onClick: () -> Unit) {
    Column(modifier = Modifier.clickable(onClick = onClick)) {
        Box {
            BookCover(doc = doc, modifier = Modifier.fillMaxWidth().aspectRatio(0.72f))
            if (progress != null && progress.pageCount > 0) {
                val percent = (((progress.page + 1) * 100) / progress.pageCount).coerceIn(1, 100)
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = Color.Black.copy(alpha = 0.62f),
                    contentColor = Color.White,
                    modifier = Modifier.align(Alignment.BottomStart).padding(6.dp),
                ) {
                    Text(
                        "已读 " + percent + "%",
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                        fontSize = 10.sp,
                    )
                }
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(
            text = doc.title.orEmpty(),
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.Medium,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            lineHeight = 18.sp,
        )
        val category = doc.category.orEmpty().trim()
        val meta = buildString {
            append(if (doc.kind == "pdf") "PDF" else "图文")
            if (category.isNotBlank()) append(" · ").append(category)
        }
        Spacer(Modifier.height(2.dp))
        Text(
            text = meta,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun BookCover(doc: ReaderDocItem, modifier: Modifier = Modifier, compact: Boolean = false) {
    val cover = doc.coverUrl.orEmpty().trim()
    val shape = RoundedCornerShape(if (compact) 8.dp else 12.dp)
    if (cover.isNotEmpty()) {
        AsyncImage(
            model = cover,
            contentDescription = doc.title,
            contentScale = ContentScale.Crop,
            modifier = modifier.clip(shape),
        )
    } else {
        val colors = BOOK_COVER_PALETTES[Math.abs(doc.id) % BOOK_COVER_PALETTES.size]
        Box(
            modifier = modifier.clip(shape).background(Brush.linearGradient(colors)),
            contentAlignment = Alignment.Center,
        ) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                modifier = Modifier.padding(6.dp),
            ) {
                if (!compact) {
                    Text(
                        if (doc.kind == "pdf") "PDF" else "图文",
                        color = Color.White.copy(alpha = 0.86f),
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Medium,
                    )
                    Spacer(Modifier.height(6.dp))
                }
                Text(
                    doc.title.orEmpty().take(2),
                    color = Color.White,
                    fontWeight = FontWeight.Bold,
                    fontSize = if (compact) 13.sp else 22.sp,
                    maxLines = 1,
                    textAlign = TextAlign.Center,
                )
            }
        }
    }
}

@Composable
private fun ReaderDetailPane(doc: ReaderDocItem?, loading: Boolean, error: String, onRetry: () -> Unit) {
    if (doc == null) {
        if (loading) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
        } else {
            ReaderMessage(error = error.ifBlank { "加载失败" }, onRetry = onRetry)
        }
        return
    }
    when {
        doc.kind == "pdf" -> PdfViewer(doc = doc, toc = doc.toc.orEmpty())
        doc.contentHtml.orEmpty().isNotBlank() -> ArticleView(html = doc.contentHtml.orEmpty())
        error.isNotBlank() -> ReaderMessage(error = error, onRetry = onRetry)
        else -> ReaderLoadingCard(doc = doc, progress = 0, title = "正在加载文章...")
    }
}

@Composable
private fun ReaderLoadingCard(doc: ReaderDocItem, progress: Int, title: String) {
    Box(
        modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.28f)),
        contentAlignment = Alignment.Center,
    ) {
        Surface(
            shape = RoundedCornerShape(22.dp),
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 2.dp,
            shadowElevation = 3.dp,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 28.dp),
        ) {
            Column(
                modifier = Modifier.padding(22.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                BookCover(doc = doc, modifier = Modifier.width(106.dp).aspectRatio(0.72f))
                Spacer(Modifier.height(16.dp))
                Text(
                    doc.title.orEmpty(),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    textAlign = TextAlign.Center,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                val summary = doc.summary.orEmpty().trim()
                if (summary.isNotBlank()) {
                    Spacer(Modifier.height(6.dp))
                    Text(
                        summary,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Spacer(Modifier.height(18.dp))
                if (progress in 1..99) {
                    LinearProgressIndicator(
                        progress = { progress / 100f },
                        modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)),
                    )
                } else {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)))
                }
                Spacer(Modifier.height(10.dp))
                Text(
                    text = if (progress in 1..99) title + " " + progress + "%" else title,
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun PdfErrorView(doc: ReaderDocItem, error: String, onRetry: () -> Unit) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Surface(
            shape = RoundedCornerShape(22.dp),
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 2.dp,
            shadowElevation = 3.dp,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 28.dp),
        ) {
            Column(
                modifier = Modifier.padding(22.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                BookCover(doc = doc, modifier = Modifier.width(92.dp).aspectRatio(0.72f))
                Spacer(Modifier.height(14.dp))
                Text(
                    doc.title.orEmpty(),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    textAlign = TextAlign.Center,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    error,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                    textAlign = TextAlign.Center,
                )
                Spacer(Modifier.height(14.dp))
                Button(onClick = onRetry) { Text("重新加载") }
            }
        }
    }
}

@Composable
private fun ReaderMessage(error: String, onRetry: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(error, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center)
        Spacer(Modifier.height(12.dp))
        Button(onClick = onRetry) { Text("重试") }
    }
}

@Composable
private fun ArticleView(html: String) {
    val wrapped = remember(html) {
        val head = "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" +
            "<style>body{margin:16px;font-size:16px;line-height:1.8;color:#222;background:#fff;" +
            "word-break:break-word;}img{max-width:100%;height:auto;border-radius:8px;}p{margin:0 0 12px;}</style>"
        "<!doctype html><html><head>" + head + "</head><body>" + html + "</body></html>"
    }
    AndroidView(
        modifier = Modifier.fillMaxSize(),
        factory = { context ->
            WebView(context).apply {
                settings.javaScriptEnabled = false
                setBackgroundColor(AndroidColor.WHITE)
                loadDataWithBaseURL(null, wrapped, "text/html", "utf-8", null)
            }
        },
    )
}

private const val PDF_DOWNLOAD_CHUNK = 4 * 1024 * 1024

private fun readerPdfCacheFile(context: Context, docId: Int, cacheKey: String): File =
    File(context.cacheDir, "reader_" + docId + "_" + Math.abs(cacheKey.hashCode()) + ".pdf")

private fun parseContentRangeTotal(value: String): Long {
    val slash = value.lastIndexOf('/')
    if (slash < 0) return -1L
    return value.substring(slash + 1).trim().toLongOrNull() ?: -1L
}

private fun friendlyPdfError(error: Throwable?): String {
    if (error == null) return "PDF 加载失败"
    if (error is java.net.SocketTimeoutException) return "PDF 下载超时，请检查网络后重试"
    val raw = error.message.orEmpty()
    if (raw.contains("timeout", ignoreCase = true) || raw.contains("timed out", ignoreCase = true)) {
        return "PDF 下载超时，请检查网络后重试"
    }
    if (error is java.io.IOException) return "PDF 下载失败，请检查网络后重试"
    return if (raw.isNotBlank()) raw else "PDF 加载失败"
}

private suspend fun downloadReaderPdf(
    context: Context,
    docId: Int,
    cacheKey: String,
    onProgress: suspend (Int) -> Unit,
): File {
    val local = readerPdfCacheFile(context, docId, cacheKey)
    if (local.exists() && local.length() > 0L) return local
    val temp = File(context.cacheDir, local.name + ".tmp")
    try {
        RandomAccessFile(temp, "rw").use { it.setLength(0) }
        var offset = 0L
        var total = -1L
        var lastError: Throwable? = null
        onProgress(0)
        while (total < 0L || offset < total) {
            val end = if (total > 0L) minOf(offset + PDF_DOWNLOAD_CHUNK - 1, total - 1) else offset + PDF_DOWNLOAD_CHUNK - 1
            var advanced = false
            var attempt = 0
            while (!advanced && attempt < 3) {
                attempt += 1
                try {
                    val response = ApiClient.api.readerDocFile(docId, "bytes=" + offset + "-" + end)
                    if (!response.isSuccessful) {
                        if (response.code() == 416) throw IllegalStateException("PDF 下载范围无效")
                        if (response.code() == 401) throw IllegalStateException("登录状态已失效，请重新进入 APP")
                        throw IllegalStateException("PDF 下载失败（" + response.code() + "）")
                    }
                    val body = response.body() ?: throw IllegalStateException("PDF 下载失败")
                    if (response.code() == 200) {
                        temp.outputStream().use { output ->
                            body.use { responseBody ->
                                responseBody.byteStream().use { input -> input.copyTo(output) }
                            }
                        }
                        total = temp.length()
                        offset = total
                        if (total <= 0L) throw IllegalStateException("PDF 下载失败")
                        onProgress(100)
                        advanced = true
                        continue
                    }
                    val parsedTotal = parseContentRangeTotal(response.headers().get("Content-Range").orEmpty())
                    if (parsedTotal > 0L) total = parsedTotal
                    RandomAccessFile(temp, "rw").use { it.setLength(offset) }
                    var written = 0L
                    FileOutputStream(temp, true).use { output ->
                        body.use { responseBody ->
                            responseBody.byteStream().use { input ->
                                val buffer = ByteArray(64 * 1024)
                                while (true) {
                                    val read = input.read(buffer)
                                    if (read <= 0) break
                                    output.write(buffer, 0, read)
                                    written += read
                                }
                            }
                        }
                    }
                    if (written <= 0L) throw IllegalStateException("PDF 下载失败")
                    offset = temp.length()
                    if (total > 0L) {
                        if (offset > total) throw IllegalStateException("PDF 数据长度异常")
                        onProgress(((offset * 100L) / total).toInt().coerceIn(0, 100))
                    }
                    advanced = true
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Exception) {
                    lastError = e
                    try {
                        RandomAccessFile(temp, "rw").use { it.setLength(offset) }
                    } catch (_: Exception) {
                    }
                    if (attempt < 3) kotlinx.coroutines.delay(800L * attempt)
                }
            }
            if (!advanced) throw IllegalStateException(friendlyPdfError(lastError))
        }
        if (temp.length() <= 0L || (total > 0L && temp.length() != total)) {
            throw IllegalStateException("PDF 下载不完整，请稍后重试")
        }
        if (local.exists()) local.delete()
        if (!temp.renameTo(local)) {
            temp.copyTo(local, overwrite = true)
            temp.delete()
        }
        onProgress(100)
        return local
    } finally {
        if (temp.exists()) temp.delete()
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PdfViewer(doc: ReaderDocItem, toc: List<ReaderTocItem>) {
    val context = LocalContext.current
    val docId = doc.id
    val cacheKey = doc.id.toString() + ":" + doc.updatedAt.orEmpty() + ":" + doc.fileSize
    val progressVersion = readerDocVersion(doc)
    val store = remember(context) { ReaderProgressStore(context) }
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    var file by remember(cacheKey) { mutableStateOf<File?>(null) }
    var pageCount by remember(cacheKey) { mutableStateOf(0) }
    var error by remember(cacheKey) { mutableStateOf("") }
    var loading by remember(cacheKey) { mutableStateOf(true) }
    var progress by remember(cacheKey) { mutableStateOf(0) }
    var retryTick by remember(cacheKey) { mutableStateOf(0) }
    var restored by remember(cacheKey) { mutableStateOf(false) }
    var tocOpen by remember(cacheKey) { mutableStateOf(false) }
    var zoomPage by remember(cacheKey) { mutableStateOf<Int?>(null) }
    val initialPage = remember(docId, progressVersion) { store.get(docId, progressVersion)?.page ?: 0 }
    val currentPage = if (pageCount > 0) listState.firstVisibleItemIndex.coerceIn(0, pageCount - 1) else 0

    LaunchedEffect(cacheKey, retryTick) {
        loading = true
        error = ""
        file = null
        pageCount = 0
        progress = 0
        restored = false
        zoomPage = null
        try {
            val local = withContext(Dispatchers.IO) {
                downloadReaderPdf(context, docId, cacheKey) { pct ->
                    withContext(Dispatchers.Main) { progress = pct }
                }
            }
            val count = withContext(Dispatchers.IO) {
                val fd = ParcelFileDescriptor.open(local, ParcelFileDescriptor.MODE_READ_ONLY)
                try {
                    val renderer = PdfRenderer(fd)
                    try {
                        renderer.pageCount
                    } finally {
                        renderer.close()
                    }
                } finally {
                    fd.close()
                }
            }
            file = local
            pageCount = count
        } catch (e: Exception) {
            error = friendlyPdfError(e)
            try {
                readerPdfCacheFile(context, docId, cacheKey).delete()
            } catch (_: Exception) {
            }
        } finally {
            loading = false
        }
    }

    LaunchedEffect(file, pageCount) {
        if (file != null && pageCount > 0) {
            val target = initialPage.coerceIn(0, pageCount - 1)
            listState.scrollToItem(target)
            restored = true
        }
    }

    LaunchedEffect(restored, currentPage, pageCount, file) {
        if (restored && pageCount > 0) {
            store.save(docId, progressVersion, currentPage, pageCount)
        }
    }

    Box(
        modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.28f)),
    ) {
        when {
            loading -> ReaderLoadingCard(
                doc = doc,
                progress = progress,
                title = if (progress in 1..99) "PDF 下载中" else "正在解密并加载 PDF...",
            )
            error.isNotBlank() -> PdfErrorView(doc = doc, error = error, onRetry = { retryTick += 1 })
            file != null && pageCount > 0 -> {
                LazyColumn(
                    state = listState,
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 12.dp, bottom = 96.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(count = pageCount, key = { it }) { index ->
                        Column(
                            modifier = Modifier.fillMaxWidth().clickable { zoomPage = index },
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            PdfPageView(file = file!!, pageIndex = index)
                            Spacer(Modifier.height(4.dp))
                            Text(
                                "第 " + (index + 1) + " 页 · 点击放大",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
                Surface(
                    shape = RoundedCornerShape(26.dp),
                    color = MaterialTheme.colorScheme.surface,
                    tonalElevation = 4.dp,
                    shadowElevation = 8.dp,
                    modifier = Modifier.align(Alignment.BottomCenter).padding(horizontal = 16.dp, vertical = 14.dp),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TextButton(
                            onClick = {
                                if (currentPage > 0) scope.launch { listState.animateScrollToItem(currentPage - 1) }
                            },
                            enabled = currentPage > 0,
                        ) { Text("上一页") }
                        Text(
                            text = (currentPage + 1).toString() + " / " + pageCount,
                            modifier = Modifier.padding(horizontal = 4.dp),
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 14.sp,
                        )
                        TextButton(
                            onClick = {
                                if (currentPage < pageCount - 1) scope.launch { listState.animateScrollToItem(currentPage + 1) }
                            },
                            enabled = currentPage < pageCount - 1,
                        ) { Text("下一页") }
                        TextButton(onClick = { tocOpen = true }) { Text("目录") }
                    }
                }
            }
            else -> Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("PDF 暂无可显示页面", color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (tocOpen && pageCount > 0) {
            ModalBottomSheet(onDismissRequest = { tocOpen = false }) {
                ReaderTocSheet(
                    toc = toc,
                    pageCount = pageCount,
                    currentPage = currentPage,
                    onSelectPage = { pageIndex ->
                        tocOpen = false
                        val target = pageIndex.coerceIn(0, pageCount - 1)
                        scope.launch { listState.scrollToItem(target) }
                    },
                )
            }
        }
        val zoomIndex = zoomPage
        if (zoomIndex != null && file != null && pageCount > 0) {
            PdfZoomOverlay(
                file = file!!,
                pageIndex = zoomIndex.coerceIn(0, pageCount - 1),
                pageCount = pageCount,
                onClose = { zoomPage = null },
                onPageChange = { next ->
                    val target = next.coerceIn(0, pageCount - 1)
                    zoomPage = target
                    scope.launch { listState.scrollToItem(target) }
                },
            )
        }
    }
}

@Composable
private fun ReaderTocSheet(
    toc: List<ReaderTocItem>,
    pageCount: Int,
    currentPage: Int,
    onSelectPage: (Int) -> Unit,
) {
    var tab by remember { mutableStateOf(if (toc.isEmpty()) 1 else 0) }
    val pageNumbers = remember(pageCount) { (1..pageCount).toList() }
    Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
        Text("目录", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (toc.isNotEmpty()) {
                TocTab(label = "文档目录", selected = tab == 0, onClick = { tab = 0 })
            }
            TocTab(label = "按页选择", selected = tab == 1, onClick = { tab = 1 })
        }
        Spacer(Modifier.height(10.dp))
        if (tab == 0 && toc.isNotEmpty()) {
            LazyColumn(
                modifier = Modifier.fillMaxWidth().heightIn(max = 460.dp),
                contentPadding = PaddingValues(bottom = 24.dp),
            ) {
                items(toc) { item ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .clickable { onSelectPage(item.pageIndex) }
                            .padding(horizontal = 8.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "  ".repeat(item.depth.coerceIn(0, 3)) + item.title.orEmpty(),
                            modifier = Modifier.weight(1f),
                            style = MaterialTheme.typography.bodyMedium,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            "第 " + (item.pageIndex + 1) + " 页",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(5),
                modifier = Modifier.fillMaxWidth().heightIn(max = 460.dp),
                contentPadding = PaddingValues(bottom = 24.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                gridItems(pageNumbers, key = { it }) { pageNumber ->
                    val index = pageNumber - 1
                    val active = index == currentPage
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.height(44.dp).clickable { onSelectPage(index) },
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Text(
                                text = pageNumber.toString(),
                                fontSize = 13.sp,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TocTab(label: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(50),
        color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
        contentColor = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp),
            fontSize = 13.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
        )
    }
}

private const val PDF_PAGE_RENDER_WIDTH = 1200
private const val PDF_ZOOM_RENDER_WIDTH = 2200
private const val PDF_MAX_ZOOM = 4f

private fun renderPdfPageBitmap(file: File, pageIndex: Int, width: Int): Bitmap? {
    return runCatching {
        val fd = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
        try {
            val renderer = PdfRenderer(fd)
            try {
                val page = renderer.openPage(pageIndex)
                try {
                    val height = maxOf(1, (width * page.height.toFloat() / page.width.toFloat()).toInt())
                    val bmp = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
                    bmp.eraseColor(AndroidColor.WHITE)
                    page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    bmp
                } finally {
                    page.close()
                }
            } finally {
                renderer.close()
            }
        } finally {
            fd.close()
        }
    }.getOrNull()
}

@Composable
private fun PdfPageView(file: File, pageIndex: Int) {
    var bitmap by remember(file, pageIndex) { mutableStateOf<Bitmap?>(null) }
    var failed by remember(file, pageIndex) { mutableStateOf(false) }
    LaunchedEffect(file, pageIndex) {
        val rendered = withContext(Dispatchers.IO) {
            renderPdfPageBitmap(file, pageIndex, PDF_PAGE_RENDER_WIDTH)
        }
        if (rendered != null) bitmap = rendered else failed = true
    }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(6.dp))
            .background(Color.White),
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) {
            Image(
                bitmap = image.asImageBitmap(),
                contentDescription = "第 " + (pageIndex + 1) + " 页",
                modifier = Modifier.fillMaxWidth(),
                contentScale = ContentScale.FillWidth,
            )
        } else if (failed) {
            Text(
                "第 " + (pageIndex + 1) + " 页渲染失败",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(24.dp),
            )
        } else {
            Box(modifier = Modifier.height(360.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(modifier = Modifier.size(28.dp))
            }
        }
    }
}

@Composable
private fun PdfZoomOverlay(
    file: File,
    pageIndex: Int,
    pageCount: Int,
    onClose: () -> Unit,
    onPageChange: (Int) -> Unit,
) {
    BackHandler(onBack = onClose)
    var resetTick by remember(pageIndex) { mutableStateOf(0) }
    Surface(
        modifier = Modifier.fillMaxSize().pointerInput(Unit) { detectTapGestures { } },
        color = Color.Black,
        contentColor = Color.White,
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(top = 6.dp, start = 4.dp, end = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onClose) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回", tint = Color.White)
                }
                Text(
                    text = "第 " + (pageIndex + 1) + " / " + pageCount + " 页",
                    modifier = Modifier.weight(1f),
                    color = Color.White,
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 16.sp,
                )
                TextButton(onClick = { resetTick += 1 }) {
                    Text("复位", color = Color.White)
                }
            }
            ZoomablePdfPage(
                file = file,
                pageIndex = pageIndex,
                resetTick = resetTick,
                modifier = Modifier.fillMaxWidth().weight(1f),
            )
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
            ) {
                TextButton(
                    onClick = { if (pageIndex > 0) onPageChange(pageIndex - 1) },
                    enabled = pageIndex > 0,
                ) {
                    Text("上一页", color = if (pageIndex > 0) Color.White else Color.White.copy(alpha = 0.35f))
                }
                Text(
                    "双指缩放 · 双击放大 · 拖动查看",
                    color = Color.White.copy(alpha = 0.65f),
                    fontSize = 12.sp,
                    modifier = Modifier.padding(horizontal = 8.dp),
                )
                TextButton(
                    onClick = { if (pageIndex < pageCount - 1) onPageChange(pageIndex + 1) },
                    enabled = pageIndex < pageCount - 1,
                ) {
                    Text("下一页", color = if (pageIndex < pageCount - 1) Color.White else Color.White.copy(alpha = 0.35f))
                }
            }
        }
    }
}

@Composable
private fun ZoomablePdfPage(file: File, pageIndex: Int, resetTick: Int, modifier: Modifier = Modifier) {
    var bitmap by remember(file, pageIndex) { mutableStateOf<Bitmap?>(null) }
    var failed by remember(file, pageIndex) { mutableStateOf(false) }
    var scale by remember(file, pageIndex, resetTick) { mutableStateOf(1f) }
    var offset by remember(file, pageIndex, resetTick) { mutableStateOf(Offset.Zero) }
    var containerSize by remember(file, pageIndex) { mutableStateOf(IntSize.Zero) }

    LaunchedEffect(file, pageIndex) {
        bitmap = null
        failed = false
        val rendered = withContext(Dispatchers.IO) {
            renderPdfPageBitmap(file, pageIndex, PDF_ZOOM_RENDER_WIDTH)
        }
        if (rendered != null) bitmap = rendered else failed = true
    }

    fun clampOffset(value: Offset, currentScale: Float): Offset {
        val bmp = bitmap ?: return Offset.Zero
        if (containerSize.width <= 0 || containerSize.height <= 0) return Offset.Zero
        val fit = minOf(
            containerSize.width.toFloat() / bmp.width.toFloat(),
            containerSize.height.toFloat() / bmp.height.toFloat(),
        )
        val maxX = ((bmp.width * fit * currentScale - containerSize.width) / 2f).coerceAtLeast(0f)
        val maxY = ((bmp.height * fit * currentScale - containerSize.height) / 2f).coerceAtLeast(0f)
        return Offset(value.x.coerceIn(-maxX, maxX), value.y.coerceIn(-maxY, maxY))
    }

    Box(
        modifier = modifier
            .background(Color.Black)
            .clipToBounds()
            .onSizeChanged { containerSize = it }
            .pointerInput(file, pageIndex, resetTick) {
                detectTransformGestures { _, pan, zoom, _ ->
                    val newScale = (scale * zoom).coerceIn(1f, PDF_MAX_ZOOM)
                    scale = newScale
                    val nextOffset = if (newScale <= 1.001f) Offset.Zero else offset + pan
                    offset = clampOffset(nextOffset, newScale)
                }
            }
            .pointerInput(file, pageIndex, resetTick) {
                detectTapGestures(
                    onDoubleTap = {
                        if (scale > 1.05f) {
                            scale = 1f
                            offset = Offset.Zero
                        } else {
                            val newScale = 2.5f
                            scale = newScale
                            offset = clampOffset(Offset.Zero, newScale)
                        }
                    },
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) {
            Image(
                bitmap = image.asImageBitmap(),
                contentDescription = "第 " + (pageIndex + 1) + " 页放大查看",
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        scaleX = scale
                        scaleY = scale
                        translationX = offset.x
                        translationY = offset.y
                    },
                contentScale = ContentScale.Fit,
            )
        } else if (failed) {
            Text("第 " + (pageIndex + 1) + " 页渲染失败", color = Color.White)
        } else {
            CircularProgressIndicator(color = Color.White)
        }
        Surface(
            shape = RoundedCornerShape(50),
            color = Color.Black.copy(alpha = 0.55f),
            contentColor = Color.White,
            modifier = Modifier.align(Alignment.TopEnd).padding(12.dp),
        ) {
            Text(
                text = (scale * 100).toInt().toString() + "%",
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                fontSize = 12.sp,
                fontWeight = FontWeight.Medium,
            )
        }
    }
}
