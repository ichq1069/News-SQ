package com.shequn.gallery.ui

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

@Composable
private fun PdfViewer(cacheKey: String, docId: Int) {
    val context = LocalContext.current
    var file by remember(cacheKey) { mutableStateOf<File?>(null) }
    var pageCount by remember(cacheKey) { mutableStateOf(0) }
    var error by remember(cacheKey) { mutableStateOf("") }
    var loading by remember(cacheKey) { mutableStateOf(true) }

    LaunchedEffect(cacheKey) {
        loading = true
        error = ""
        file = null
        pageCount = 0
        try {
            val local = File(context.cacheDir, "reader_" + docId + "_" + Math.abs(cacheKey.hashCode()) + ".pdf")
            if (!local.exists() || local.length() <= 0L) {
                withContext(Dispatchers.IO) {
                    val body = try {
                        ApiClient.api.readerDocFile(docId)
                    } catch (e: Exception) {
                        throw IllegalStateException(ApiClient.httpMessage(e))
                    }
                    val temp = File(context.cacheDir, local.name + ".tmp")
                    try {
                        body.use { responseBody ->
                            responseBody.byteStream().use { input ->
                                temp.outputStream().use { output -> input.copyTo(output) }
                            }
                        }
                        if (temp.length() <= 0L) throw IllegalStateException("PDF 下载失败")
                        if (local.exists()) local.delete()
                        if (!temp.renameTo(local)) {
                            temp.copyTo(local, overwrite = true)
                            temp.delete()
                        }
                    } finally {
                        if (temp.exists()) temp.delete()
                    }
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
            error = e.message ?: "PDF 加载失败"
        } finally {
            loading = false
        }
    }

    when {
        loading -> Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        error.isNotBlank() -> ReaderMessage(error = error, onRetry = {})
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
