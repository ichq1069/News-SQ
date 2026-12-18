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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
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
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import coil.compose.AsyncImage
import com.shequn.gallery.data.ApiClient
import com.shequn.gallery.data.ReaderDocItem
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile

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
    val scope = rememberCoroutineScope()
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
            error = e.message ?: "加载失败"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(selected?.id, detailTick) {
        val current = selected ?: return@LaunchedEffect
        detailLoading = true
        detailError = ""
        detail = docs.firstOrNull { it.id == current.id }
        try {
            detail = ApiClient.api.readerDoc(current.id)
        } catch (e: Exception) {
            detailError = e.message ?: "加载失败"
        } finally {
            detailLoading = false
        }
    }

    BackHandler(enabled = selected != null) {
        selected = null
        detail = null
        detailError = ""
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(if (selected != null) "在线阅读" else "在线阅读专区") },
                navigationIcon = {
                    if (selected != null) {
                        IconButton(onClick = {
                            selected = null
                            detail = null
                            detailError = ""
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
                    doc = detail,
                    loading = detailLoading,
                    error = detailError,
                    onRetry = { detailTick += 1 },
                )
                loading -> Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
                error.isNotBlank() -> ReaderMessage(error = error, onRetry = { reloadTick += 1 })
                docs.isEmpty() -> Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text("暂无可阅读内容", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                else -> LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(docs, key = { it.id }) { doc ->
                        ReaderDocRow(doc = doc, onClick = {
                            selected = doc
                            detail = doc
                            detailTick += 1
                        })
                    }
                }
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
        Text(error, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(12.dp))
        Button(onClick = onRetry) { Text("重试") }
    }
}

@Composable
private fun ReaderDocRow(doc: ReaderDocItem, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable(onClick = onClick)
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        val cover = doc.coverUrl.orEmpty()
        if (cover.isBlank()) {
            Box(
                modifier = Modifier
                    .width(64.dp)
                    .height(82.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(MaterialTheme.colorScheme.secondaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    if (doc.kind == "pdf") "PDF" else "图文",
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 12.sp,
                    color = MaterialTheme.colorScheme.onSecondaryContainer,
                )
            }
        } else {
            AsyncImage(
                model = cover,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .width(64.dp)
                    .height(82.dp)
                    .clip(RoundedCornerShape(10.dp)),
            )
        }
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                doc.title.orEmpty(),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            val summary = doc.summary.orEmpty()
            if (summary.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    summary,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(6.dp))
            val label = buildString {
                append(if (doc.kind == "pdf") "PDF 文档" else "图文文章")
                val category = doc.category.orEmpty()
                if (category.isNotBlank()) append(" · ").append(category)
            }
            Text(
                label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.primary,
            )
        }
    }
}

@Composable
private fun ReaderDetailPane(doc: ReaderDocItem?, loading: Boolean, error: String, onRetry: () -> Unit) {
    if (loading && doc == null) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        return
    }
    if (error.isNotBlank() && doc == null) {
        ReaderMessage(error = error, onRetry = onRetry)
        return
    }
    val current = doc ?: return
    Column(modifier = Modifier.fillMaxSize()) {
        Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
            Text(
                current.title.orEmpty(),
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
            )
            val summary = current.summary.orEmpty()
            if (summary.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    summary,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        if (loading) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
        } else if (error.isNotBlank()) {
            ReaderMessage(error = error, onRetry = onRetry)
        } else if (current.kind == "pdf") {
            PdfViewer(
                cacheKey = "${current.id}:${current.updatedAt.orEmpty()}:${current.fileSize}",
                docId = current.id,
            )
        } else {
            ArticleView(html = current.contentHtml.orEmpty())
        }
    }
}

@Composable
private fun ArticleView(html: String) {
    val wrapped = remember(html) {
        val head = "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" +
            "<style>body{margin:16px;font-size:16px;line-height:1.8;color:#222;background:#fff;" +
            "word-break:break-word;}img{max-width:100%;height:auto;border-radius:8px;}p{margin:0 0 12px;}</style>"
        "<!doctype html><html><head>$head</head><body>$html</body></html>"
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

@Composable
private fun PdfViewer(cacheKey: String, docId: Int) {
    val context = LocalContext.current
    var file by remember(cacheKey) { mutableStateOf<File?>(null) }
    var pageCount by remember(cacheKey) { mutableStateOf(0) }
    var error by remember(cacheKey) { mutableStateOf("") }
    var loading by remember(cacheKey) { mutableStateOf(true) }
    var progress by remember(cacheKey) { mutableStateOf(0) }
    var retryTick by remember(cacheKey) { mutableStateOf(0) }

    LaunchedEffect(cacheKey, retryTick) {
        loading = true
        error = ""
        file = null
        pageCount = 0
        progress = 0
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

    when {
        loading -> Column(
            modifier = Modifier.fillMaxSize(),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            CircularProgressIndicator()
            Spacer(modifier = Modifier.height(12.dp))
            Text(
                text = if (progress in 1..99) "PDF 下载中 " + progress + "%" else "PDF 加载中...",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 14.sp,
            )
        }
        error.isNotBlank() -> ReaderMessage(error = error, onRetry = { retryTick += 1 })
        file != null && pageCount > 0 -> LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items((0 until pageCount).toList()) { index ->
                PdfPageView(file = file!!, pageIndex = index)
            }
        }
        else -> Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("PDF 暂无可显示页面", color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun PdfPageView(file: File, pageIndex: Int) {
    var bitmap by remember(file, pageIndex) { mutableStateOf<Bitmap?>(null) }
    var failed by remember(file, pageIndex) { mutableStateOf(false) }
    LaunchedEffect(file, pageIndex) {
        val rendered = withContext(Dispatchers.IO) {
            runCatching {
                val fd = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
                try {
                    val renderer = PdfRenderer(fd)
                    try {
                        val page = renderer.openPage(pageIndex)
                        try {
                            val width = 900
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
        if (rendered != null) bitmap = rendered else failed = true
    }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(Color.White),
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) {
            Image(
                bitmap = image.asImageBitmap(),
                contentDescription = "第 ${pageIndex + 1} 页",
                modifier = Modifier.fillMaxWidth(),
                contentScale = ContentScale.FillWidth,
            )
        } else if (failed) {
            Text(
                "第 ${pageIndex + 1} 页渲染失败",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(24.dp),
            )
        } else {
            Box(modifier = Modifier.height(320.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(modifier = Modifier.size(28.dp))
            }
        }
    }
}
