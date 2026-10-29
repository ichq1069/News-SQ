package com.shequn.quicksave.ui.wechat

import com.shequn.quicksave.data.WechatDraftBlock
import com.shequn.quicksave.data.WechatDraftImage
import java.util.UUID

enum class DraftPickTarget { COVER, NEWSPIC, BLOCK }

data class WechatDraftArticleEdit(
    val title: String = "",
    val author: String = "",
    val digest: String = "",
    val contentSourceUrl: String = "",
    val thumbMediaId: String = "",
    val coverUrl: String = "",
    val needOpenComment: Boolean = false,
    val onlyFansCanComment: Boolean = false,
    val imageMediaIds: List<String> = emptyList(),
    val imageUrls: List<String> = emptyList(),
    val blocks: List<WechatDraftBlock> = emptyList(),
    val fallbackHtml: String = "",
)

data class WechatDraftEditorState(
    val draftId: Long = 0L,
    val accountId: Long = 0L,
    val accountName: String = "",
    val articleType: String = "news",
    val status: String = "local",
    val publishedUrl: String = "",
    val wxErrorMessage: String = "",
    val articles: List<WechatDraftArticleEdit> = emptyList(),
    val activeIndex: Int = 0,
    val loading: Boolean = false,
    val saving: Boolean = false,
    val submitting: Boolean = false,
    val publishing: Boolean = false,
    val previewOpen: Boolean = false,
    val previewOpenid: String = "",
    val previewSending: Boolean = false,
) {
    val activeArticle: WechatDraftArticleEdit?
        get() = articles.getOrNull(activeIndex)

    val canPublish: Boolean
        get() = draftId > 0L && status in setOf("submitted", "published")
}

data class WechatPickImage(
    val key: String,
    val url: String = "",
    val thumb: String = "",
    val mediaId: String = "",
    val assetId: Long = 0L,
    val rawUrl: String = "",
    val label: String = "",
)

data class WechatImagePickerState(
    val visible: Boolean = false,
    val source: String = "material",
    val target: DraftPickTarget = DraftPickTarget.COVER,
    val blockIndex: Int = -1,
    val loading: Boolean = false,
    val items: List<WechatPickImage> = emptyList(),
    val selectedKeys: Set<String> = emptySet(),
    val albums: List<Pair<String, String>> = emptyList(),
    val albumId: String = "",
    val keyword: String = "",
    val error: String? = null,
) {
    val selected: List<WechatPickImage>
        get() = items.filter { it.key in selectedKeys }

    val multiple: Boolean
        get() = target != DraftPickTarget.COVER
}

fun emptyDraftArticle(): WechatDraftArticleEdit = WechatDraftArticleEdit(
    blocks = listOf(newDraftBlock("text")),
)

fun newDraftBlock(type: String): WechatDraftBlock = WechatDraftBlock(
    id = UUID.randomUUID().toString().take(8),
    type = type,
    columns = if (type == "grid") 3 else 3,
)

fun escapeHtml(value: String): String = value
    .replace("&", "&amp;")
    .replace("<", "&lt;")
    .replace(">", "&gt;")
    .replace("\"", "&quot;")

fun blocksToHtml(blocks: List<WechatDraftBlock>): String {
    val parts = mutableListOf<String>()
    blocks.forEach { block ->
        val images = block.images.filter { it.url.isNotBlank() }
        when (block.type) {
            "text" -> {
                val text = block.text.trim()
                if (text.isNotEmpty()) {
                    parts += "<p style=\"line-height:1.8;margin:0 0 16px;\">" +
                        escapeHtml(text).replace("\n", "<br/>") + "</p>"
                }
            }
            "image" -> {
                val image = images.firstOrNull()
                if (image != null) {
                    parts += "<p style=\"text-align:center;margin:0;\">" +
                        "<img src=\"${escapeHtml(image.url)}\" style=\"max-width:100%;\" /></p>"
                    if (image.caption.isNotBlank()) {
                        parts += "<p style=\"text-align:center;color:#888;font-size:14px;margin:8px 0 16px;\">" +
                            escapeHtml(image.caption) + "</p>"
                    }
                }
            }
            "concatenated" -> {
                if (images.isNotEmpty()) {
                    val width = 100 / images.size
                    val cells = images.joinToString("") { image ->
                        "<td style=\"padding:0;width:${width}%;vertical-align:top;\">" +
                            "<img src=\"${escapeHtml(image.url)}\" style=\"width:100%;display:block;\" /></td>"
                    }
                    parts += "<table style=\"width:100%;border-collapse:collapse;table-layout:fixed;\"><tr>$cells</tr></table>"
                }
            }
            "sliding" -> {
                if (images.isNotEmpty()) {
                    val inner = images.joinToString("") { image ->
                        "<img src=\"${escapeHtml(image.url)}\" style=\"display:inline-block;width:72%;margin-right:8px;vertical-align:top;\" />"
                    }
                    parts += "<section style=\"white-space:nowrap;overflow-x:auto;margin:0 0 16px;\">$inner</section>"
                }
            }
            "grid" -> {
                if (images.isNotEmpty()) {
                    val cols = block.columns.coerceIn(1, 4)
                    val rows = mutableListOf<String>()
                    images.chunked(cols).forEach { row ->
                        val cells = row.joinToString("") { image ->
                            "<td style=\"padding:2px;width:${100 / cols}%;vertical-align:top;\">" +
                                "<img src=\"${escapeHtml(image.url)}\" style=\"width:100%;display:block;\" /></td>"
                        }
                        rows += "<tr>$cells</tr>"
                    }
                    parts += "<table style=\"width:100%;border-collapse:collapse;table-layout:fixed;\">" +
                        rows.joinToString("") + "</table>"
                }
            }
            "big_multi" -> blocksToHtml(listOf(block.copy(type = "image"))).let { if (it.isNotBlank()) parts += it }
            "divider" -> parts += "<hr style=\"border:none;border-top:1px solid #e5e5e5;margin:16px 0;\" />"
            "raw_html" -> if (block.html.isNotBlank()) parts += block.html
        }
    }
    return parts.joinToString("")
}

private val IMG_RE = Regex("""<img\b[^>]*>""", RegexOption.IGNORE_CASE)
private val SRC_RE = Regex("""src\s*=\s*["']([^"']+)["']""", RegexOption.IGNORE_CASE)
private val ALT_RE = Regex("""alt\s*=\s*["']([^"']*)["']""", RegexOption.IGNORE_CASE)
private val TAG_RE = Regex("<[^>]+>")

fun htmlToBlocks(html: String): List<WechatDraftBlock> {
    val value = html
        .replace(Regex("(?is)<(script|style)[^>]*>.*?</\\1>"), "")
        .replace(Regex("(?i)<br\\s*/?>"), "\n")
    if (value.isBlank()) return emptyList()
    val blocks = mutableListOf<WechatDraftBlock>()
    var cursor = 0
    IMG_RE.findAll(value).forEach { match ->
        val before = value.substring(cursor, match.range.first)
        appendTextBlock(blocks, before)
        val tag = match.value
        val src = SRC_RE.find(tag)?.groupValues?.get(1).orEmpty()
        val hidden = tag.contains("display:none", ignoreCase = true) ||
            tag.contains("width=\"1\"", ignoreCase = true)
        if (src.isNotBlank() && !hidden) {
            val alt = ALT_RE.find(tag)?.groupValues?.get(1).orEmpty()
            blocks += WechatDraftBlock(
                id = UUID.randomUUID().toString().take(8),
                type = "image",
                images = listOf(WechatDraftImage(url = src, caption = alt)),
            )
        }
        cursor = match.range.last + 1
    }
    appendTextBlock(blocks, value.substring(cursor))
    return blocks
}

private fun appendTextBlock(blocks: MutableList<WechatDraftBlock>, chunk: String) {
    val text = decodeEntities(chunk.replace(TAG_RE, "\n"))
        .replace(Regex("[ \\t]+"), " ")
        .replace(Regex("\\n{2,}"), "\n")
        .trim()
    if (text.isNotBlank()) {
        blocks += WechatDraftBlock(
            id = UUID.randomUUID().toString().take(8),
            type = "text",
            text = text,
        )
    }
}

private fun decodeEntities(value: String): String = value
    .replace("&nbsp;", " ")
    .replace("&amp;", "&")
    .replace("&lt;", "<")
    .replace("&gt;", ">")
    .replace("&quot;", "\"")
    .replace("&#39;", "'")
