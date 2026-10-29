package com.shequn.quicksave.ui.wechat

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.shequn.quicksave.data.WechatDraftBlock
import com.shequn.quicksave.ui.components.NetworkImage
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Danger
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary
import com.shequn.quicksave.ui.theme.Warning

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WechatDraftEditorScreen(
    editor: WechatDraftEditorState,
    onClose: () -> Unit,
    onSelectArticle: (Int) -> Unit,
    onSetArticleType: (String) -> Unit,
    onAddArticle: () -> Unit,
    onRemoveArticle: (Int) -> Unit,
    onUpdateArticle: ((WechatDraftArticleEdit) -> WechatDraftArticleEdit) -> Unit,
    onAddBlock: (String) -> Unit,
    onUpdateBlock: (Int, (WechatDraftBlock) -> WechatDraftBlock) -> Unit,
    onRemoveBlock: (Int) -> Unit,
    onMoveBlock: (Int, Int) -> Unit,
    onRemoveNewspicImage: (Int) -> Unit,
    onMoveNewspicImage: (Int, Int) -> Unit,
    onSave: () -> Unit,
    onSubmit: () -> Unit,
    onPublish: () -> Unit,
    onPreview: () -> Unit,
    onPickCover: () -> Unit,
    onAddImages: () -> Unit,
    onAddBlockImage: (Int) -> Unit,
) {
    val article = editor.activeArticle
    Surface(color = Color.Transparent) {
        Column(modifier = Modifier.fillMaxSize()) {
            CenterAlignedTopAppBar(
                title = {
                    Text(
                        text = if (editor.draftId > 0) "编辑草稿" else "新建草稿",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                    )
                },
                navigationIcon = {
                    TextButton(onClick = onClose) {
                        Text("‹ 返回", style = MaterialTheme.typography.labelLarge, color = PrimaryBlue)
                    }
                },
                actions = {
                    TextButton(onClick = onPreview) {
                        Text("预览", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = Color.Transparent),
            )

            if (editor.loading || article == null) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = PrimaryBlue, strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                }
                return@Column
            }

            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 32.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item { EditorHeader(editor) }

                item {
                    DraftTypeRow(
                        selected = editor.articleType,
                        onSelect = onSetArticleType,
                    )
                }

                if (editor.articleType == "news" && editor.articles.size > 1) {
                    item {
                        ArticleTabs(
                            articles = editor.articles,
                            activeIndex = editor.activeIndex,
                            onSelect = onSelectArticle,
                            onAdd = onAddArticle,
                            onRemove = onRemoveArticle,
                        )
                    }
                }

                item {
                    DraftSection(title = "基础信息") {
                        DraftField(
                            label = "标题",
                            value = article.title,
                            onValueChange = { value -> onUpdateArticle { it.copy(title = value) } },
                            singleLine = true,
                        )
                        DraftField(
                            label = "作者",
                            value = article.author,
                            onValueChange = { value -> onUpdateArticle { it.copy(author = value.take(16)) } },
                            singleLine = true,
                        )
                        DraftField(
                            label = "摘要",
                            value = article.digest,
                            onValueChange = { value -> onUpdateArticle { it.copy(digest = value.take(120)) } },
                            minLines = 2,
                        )
                        DraftField(
                            label = "原文链接",
                            value = article.contentSourceUrl,
                            onValueChange = { value -> onUpdateArticle { it.copy(contentSourceUrl = value) } },
                            singleLine = true,
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            CommentToggle(
                                label = "开放评论",
                                checked = article.needOpenComment,
                                onChange = { value -> onUpdateArticle { it.copy(needOpenComment = value) } },
                                modifier = Modifier.weight(1f),
                            )
                            CommentToggle(
                                label = "仅粉丝可评",
                                checked = article.onlyFansCanComment,
                                onChange = { value -> onUpdateArticle { it.copy(onlyFansCanComment = value) } },
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }
                }

                if (editor.articleType == "news") {
                    item {
                        DraftSection(
                            title = "封面",
                            action = "选择封面",
                            onAction = onPickCover,
                        ) {
                            if (article.thumbMediaId.isBlank()) {
                                Text(
                                    "还没有选择封面，提交到微信前必须设置。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = Warning,
                                )
                            } else {
                                if (article.coverUrl.isNotBlank()) {
                                    NetworkImage(
                                        url = article.coverUrl,
                                        contentDescription = "封面",
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .height(150.dp)
                                            .clip(RoundedCornerShape(12.dp)),
                                    )
                                }
                                Text(
                                    "封面已选择（${article.thumbMediaId.take(18)}…）",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = AccentMint,
                                )
                            }
                        }
                    }

                    item {
                        DraftSection(title = "正文内容块") {
                            article.blocks.forEachIndexed { index, block ->
                                DraftBlockCard(
                                    index = index,
                                    total = article.blocks.size,
                                    block = block,
                                    onUpdate = { transform -> onUpdateBlock(index, transform) },
                                    onRemove = { onRemoveBlock(index) },
                                    onMove = { offset -> onMoveBlock(index, offset) },
                                    onAddImage = { onAddBlockImage(index) },
                                )
                            }
                            BlockTypeRow(onAdd = onAddBlock)
                            Text(
                                "内容块支持文字、单图、多图与分割线；保存时会自动生成公众号正文。",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextMuted,
                            )
                        }
                    }
                } else {
                    item {
                        DraftSection(
                            title = if (editor.articleType == "newspic") "图集图片" else "多图素材",
                            action = "添加图片",
                            onAction = onAddImages,
                        ) {
                            ImageRows(
                                urls = article.imageUrls,
                                onRemove = onRemoveNewspicImage,
                                onMove = onMoveNewspicImage,
                            )
                            if (article.imageUrls.isEmpty()) {
                                Text(
                                    "请选择至少一张图片，图片会转换为公众号永久素材。",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = Warning,
                                )
                            }
                        }
                    }
                    item {
                        DraftSection(title = "说明文字") {
                            DraftField(
                                label = "正文说明",
                                value = blockText(article),
                                onValueChange = { value ->
                                    onUpdateArticle { current ->
                                        val blocks = current.blocks.toMutableList()
                                        val index = blocks.indexOfFirst { it.type == "text" }
                                        if (index >= 0) {
                                            blocks[index] = blocks[index].copy(text = value)
                                        } else {
                                            blocks += newDraftBlock("text").copy(text = value)
                                        }
                                        current.copy(blocks = blocks)
                                    }
                                },
                                minLines = 4,
                            )
                        }
                    }
                }

                if (editor.wxErrorMessage.isNotBlank()) {
                    item {
                        Text(editor.wxErrorMessage, style = MaterialTheme.typography.bodySmall, color = Danger)
                    }
                }

                if (editor.publishedUrl.isNotBlank()) {
                    item {
                        Text(
                            "已发布：${editor.publishedUrl}",
                            style = MaterialTheme.typography.bodySmall,
                            color = AccentMint,
                        )
                    }
                }

                item { EditorActions(editor, onSave = onSave, onSubmit = onSubmit, onPublish = onPublish) }
            }
        }
    }
}

private fun blockText(article: WechatDraftArticleEdit): String =
    article.blocks.firstOrNull { it.type == "text" }?.text.orEmpty()

@Composable
private fun EditorHeader(editor: WechatDraftEditorState) {
    val meta = editorStatus(editor.status)
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(18.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    editor.accountName.ifBlank { "公众号 #${editor.accountId}" },
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                )
                Text(
                    "草稿 ID：${if (editor.draftId > 0) editor.draftId.toString() else "未保存"}",
                    style = MaterialTheme.typography.labelSmall,
                    color = TextMuted,
                    modifier = Modifier.padding(top = 3.dp),
                )
            }
            Text(
                meta.first,
                style = MaterialTheme.typography.labelSmall,
                color = meta.second,
                modifier = Modifier
                    .clip(CircleShape)
                    .background(meta.second.copy(alpha = 0.12f))
                    .padding(horizontal = 10.dp, vertical = 4.dp),
            )
        }
    }
}

@Composable
private fun DraftTypeRow(selected: String, onSelect: (String) -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        listOf("news" to "图文消息", "newspic" to "小多图", "single_multi" to "单（多图）").forEach { (value, label) ->
            FilterChip(
                selected = selected == value,
                onClick = { onSelect(value) },
                label = { Text(label, style = MaterialTheme.typography.labelSmall) },
                colors = editorChipColors(),
                border = editorChipBorder(selected == value),
            )
        }
    }
}

@Composable
private fun ArticleTabs(
    articles: List<WechatDraftArticleEdit>,
    activeIndex: Int,
    onSelect: (Int) -> Unit,
    onAdd: () -> Unit,
    onRemove: (Int) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        articles.forEachIndexed { index, article ->
            FilterChip(
                selected = index == activeIndex,
                onClick = { onSelect(index) },
                label = {
                    Text(
                        article.title.ifBlank { "第 ${index + 1} 篇" },
                        style = MaterialTheme.typography.labelSmall,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                },
                colors = editorChipColors(),
                border = editorChipBorder(index == activeIndex),
            )
        }
        if (articles.size < 8) {
            OutlinedButton(onClick = onAdd, shape = RoundedCornerShape(12.dp)) {
                Text("+ 新增", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
            }
        }
        if (articles.size > 1) {
            TextButton(onClick = { onRemove(activeIndex) }) {
                Text("删除本篇", style = MaterialTheme.typography.labelSmall, color = Danger)
            }
        }
    }
}

@Composable
private fun DraftSection(
    title: String,
    action: String? = null,
    onAction: (() -> Unit)? = null,
    content: @Composable () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(Panel)
            .border(1.dp, Line.copy(alpha = 0.7f), RoundedCornerShape(18.dp))
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, style = MaterialTheme.typography.titleMedium, color = TextPrimary, modifier = Modifier.weight(1f))
            if (action != null && onAction != null) {
                TextButton(onClick = onAction) {
                    Text(action, style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                }
            }
        }
        content()
    }
}

@Composable
private fun DraftField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    singleLine: Boolean = false,
    minLines: Int = 1,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = Modifier.fillMaxWidth(),
        label = { Text(label, style = MaterialTheme.typography.labelSmall) },
        singleLine = singleLine,
        minLines = minLines,
        shape = RoundedCornerShape(12.dp),
        keyboardOptions = KeyboardOptions(imeAction = if (singleLine) ImeAction.Done else ImeAction.Default),
        colors = OutlinedTextFieldDefaults.colors(
            focusedTextColor = TextPrimary,
            unfocusedTextColor = TextPrimary,
            focusedBorderColor = PrimaryBlue,
            unfocusedBorderColor = Line,
            cursorColor = AccentMint,
            focusedContainerColor = Color(0xFF101A2A),
            unfocusedContainerColor = Color(0xFF101A2A),
            focusedLabelColor = TextMuted,
            unfocusedLabelColor = TextMuted,
        ),
    )
}

@Composable
private fun CommentToggle(
    label: String,
    checked: Boolean,
    onChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(Color(0xFF101A2A))
            .clickable { onChange(!checked) }
            .padding(horizontal = 10.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelSmall,
            color = if (checked) AccentMint else TextMuted,
            modifier = Modifier.weight(1f),
        )
        Text(
            if (checked) "开" else "关",
            style = MaterialTheme.typography.labelSmall,
            color = if (checked) AccentMint else TextMuted,
        )
    }
}

@Composable
private fun DraftBlockCard(
    index: Int,
    total: Int,
    block: WechatDraftBlock,
    onUpdate: ((WechatDraftBlock) -> WechatDraftBlock) -> Unit,
    onRemove: () -> Unit,
    onMove: (Int) -> Unit,
    onAddImage: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(Color(0xFF101A2A))
            .border(1.dp, Line.copy(alpha = 0.55f), RoundedCornerShape(14.dp))
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                blockTypeLabel(block.type),
                style = MaterialTheme.typography.labelLarge,
                color = TextSecondary,
                modifier = Modifier.weight(1f),
            )
            TextButton(onClick = { onMove(-1) }, enabled = index > 0) {
                Text("↑", color = if (index > 0) PrimaryBlue else TextMuted)
            }
            TextButton(onClick = { onMove(1) }, enabled = index < total - 1) {
                Text("↓", color = if (index < total - 1) PrimaryBlue else TextMuted)
            }
            TextButton(onClick = onRemove) {
                Text("删除", style = MaterialTheme.typography.labelSmall, color = Danger)
            }
        }
        when (block.type) {
            "text" -> OutlinedTextField(
                value = block.text,
                onValueChange = { value -> onUpdate { it.copy(text = value) } },
                modifier = Modifier.fillMaxWidth(),
                minLines = 4,
                placeholder = { Text("输入正文段落", color = TextMuted) },
                shape = RoundedCornerShape(12.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = TextPrimary,
                    unfocusedTextColor = TextPrimary,
                    focusedBorderColor = PrimaryBlue,
                    unfocusedBorderColor = Line,
                    cursorColor = AccentMint,
                    focusedContainerColor = Panel,
                    unfocusedContainerColor = Panel,
                ),
            )
            "divider" -> Text("在正文中插入一条分割线", style = MaterialTheme.typography.bodySmall, color = TextMuted)
            "raw_html" -> Text(
                "该内容块为原始 HTML，请在网页端编辑。",
                style = MaterialTheme.typography.bodySmall,
                color = Warning,
            )
            else -> {
                if (block.images.isEmpty()) {
                    Text("还没有图片", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                } else {
                    ImageRows(
                        urls = block.images.map { it.url },
                        onRemove = { imageIndex ->
                            onUpdate { current ->
                                current.copy(
                                    images = current.images.filterIndexed { position, _ -> position != imageIndex },
                                )
                            }
                        },
                        onMove = { imageIndex, offset ->
                            onUpdate { current ->
                                val target = imageIndex + offset
                                if (imageIndex !in current.images.indices || target !in current.images.indices) {
                                    current
                                } else {
                                    val images = current.images.toMutableList()
                                    val item = images.removeAt(imageIndex)
                                    images.add(target, item)
                                    current.copy(images = images)
                                }
                            }
                        },
                    )
                }
                OutlinedButton(onClick = onAddImage, shape = RoundedCornerShape(10.dp)) {
                    Text("添加图片", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                }
            }
        }
    }
}

@Composable
private fun BlockTypeRow(onAdd: (String) -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        listOf("text" to "文字", "image" to "单图", "grid" to "多图", "divider" to "分割线").forEach { (type, label) ->
            OutlinedButton(onClick = { onAdd(type) }, shape = RoundedCornerShape(10.dp)) {
                Text("+ $label", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
            }
        }
    }
}

@Composable
private fun ImageRows(
    urls: List<String>,
    onRemove: (Int) -> Unit,
    onMove: (Int, Int) -> Unit,
) {
    if (urls.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        urls.chunked(3).forEachIndexed { rowIndex, row ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEachIndexed { columnIndex, url ->
                    val index = rowIndex * 3 + columnIndex
                    Column(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(10.dp))
                            .background(Panel)
                            .padding(4.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        NetworkImage(
                            url = url,
                            contentDescription = "图片 ${index + 1}",
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(76.dp)
                                .clip(RoundedCornerShape(8.dp)),
                        )
                        Row {
                            Text(
                                "↑",
                                color = if (index > 0) PrimaryBlue else TextMuted,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .clickable(enabled = index > 0) { onMove(index, -1) }
                                    .padding(horizontal = 6.dp, vertical = 2.dp),
                            )
                            Text(
                                "↓",
                                color = if (index < urls.size - 1) PrimaryBlue else TextMuted,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .clickable(enabled = index < urls.size - 1) { onMove(index, 1) }
                                    .padding(horizontal = 6.dp, vertical = 2.dp),
                            )
                            Text(
                                "×",
                                color = Danger,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .clickable { onRemove(index) }
                                    .padding(horizontal = 6.dp, vertical = 2.dp),
                            )
                        }
                    }
                }
                repeat(3 - row.size) {
                    Spacer(modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun EditorActions(
    editor: WechatDraftEditorState,
    onSave: () -> Unit,
    onSubmit: () -> Unit,
    onPublish: () -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                onClick = onSave,
                enabled = !editor.saving && !editor.submitting && !editor.publishing,
                modifier = Modifier
                    .weight(1f)
                    .height(48.dp),
                shape = RoundedCornerShape(14.dp),
            ) {
                if (editor.saving) {
                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = PrimaryBlue)
                    Text(" 保存中", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                } else {
                    Text("保存草稿", style = MaterialTheme.typography.labelSmall, color = PrimaryBlue)
                }
            }
            Button(
                onClick = onSubmit,
                enabled = !editor.saving && !editor.submitting && !editor.publishing,
                modifier = Modifier
                    .weight(1f)
                    .height(48.dp),
                shape = RoundedCornerShape(14.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = PrimaryBlue,
                    contentColor = Color(0xFF04101F),
                ),
            ) {
                if (editor.submitting) {
                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = Color(0xFF04101F))
                    Text(" 提交中", style = MaterialTheme.typography.labelSmall)
                } else {
                    Text("提交到微信", style = MaterialTheme.typography.labelSmall)
                }
            }
        }
        Button(
            onClick = onPublish,
            enabled = editor.canPublish && !editor.publishing,
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp),
            shape = RoundedCornerShape(14.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = AccentMint,
                contentColor = Color(0xFF04101F),
                disabledContainerColor = Line,
                disabledContentColor = TextMuted,
            ),
        ) {
            if (editor.publishing) {
                CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = Color(0xFF04101F))
                Text(" 发布中", style = MaterialTheme.typography.labelSmall)
            } else {
                Text(
                    if (editor.canPublish) "发布到公众号" else "先提交到微信草稿箱后再发布",
                    style = MaterialTheme.typography.labelSmall,
                )
            }
        }
        Text(
            "保存只更新本地草稿；提交后可在公众号后台预览；发布会在公众号群发。",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
        )
    }
}

@Composable
fun WechatDraftPreviewDialog(
    editor: WechatDraftEditorState,
    onDismiss: () -> Unit,
    onOpenidChange: (String) -> Unit,
    onSend: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Panel,
        titleContentColor = TextPrimary,
        textContentColor = TextSecondary,
        title = { Text("草稿预览") },
        text = {
            Column(modifier = Modifier.heightIn(max = 420.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                LazyColumn(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    editor.articles.forEach { article ->
                        item {
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(
                                    article.title.ifBlank { "未命名标题" },
                                    style = MaterialTheme.typography.titleMedium,
                                    color = TextPrimary,
                                )
                                if (article.digest.isNotBlank()) {
                                    Text(article.digest, style = MaterialTheme.typography.bodySmall, color = TextMuted)
                                }
                                article.blocks.forEach { block ->
                                    when (block.type) {
                                        "text" -> if (block.text.isNotBlank()) {
                                            Text(block.text, style = MaterialTheme.typography.bodyMedium, color = TextSecondary)
                                        }
                                        "divider" -> Box(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .height(1.dp)
                                                .background(Line),
                                        )
                                        else -> block.images.forEach { image ->
                                            NetworkImage(
                                                url = image.url,
                                                contentDescription = image.caption,
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(160.dp)
                                                    .clip(RoundedCornerShape(10.dp)),
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                OutlinedTextField(
                    value = editor.previewOpenid,
                    onValueChange = onOpenidChange,
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("接收预览的 OpenID") },
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text, imeAction = ImeAction.Done),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedTextColor = TextPrimary,
                        unfocusedTextColor = TextPrimary,
                        focusedBorderColor = PrimaryBlue,
                        unfocusedBorderColor = Line,
                        cursorColor = AccentMint,
                        focusedContainerColor = Color(0xFF101A2A),
                        unfocusedContainerColor = Color(0xFF101A2A),
                        focusedLabelColor = TextMuted,
                        unfocusedLabelColor = TextMuted,
                    ),
                )
            }
        },
        confirmButton = {
            TextButton(onClick = onSend, enabled = !editor.previewSending) {
                Text(if (editor.previewSending) "发送中…" else "发送微信预览", color = PrimaryBlue)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("关闭", color = TextMuted)
            }
        },
    )
}

@Composable
fun WechatImagePickerDialog(
    picker: WechatImagePickerState,
    onDismiss: () -> Unit,
    onSource: (String) -> Unit,
    onAlbum: (String) -> Unit,
    onKeyword: (String) -> Unit,
    onSearch: () -> Unit,
    onToggle: (String) -> Unit,
    onConfirm: () -> Unit,
) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier
                .fillMaxWidth(0.94f)
                .fillMaxHeight(0.86f),
            shape = RoundedCornerShape(20.dp),
            color = Panel,
        ) {
            Column(modifier = Modifier.fillMaxSize()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 16.dp, end = 8.dp, top = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("选择图片", style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                        Text(
                            pickerTitle(picker),
                            style = MaterialTheme.typography.labelSmall,
                            color = TextMuted,
                            modifier = Modifier.padding(top = 2.dp),
                        )
                    }
                    TextButton(onClick = onDismiss) { Text("取消", color = TextMuted) }
                    TextButton(onClick = onConfirm, enabled = !picker.loading && picker.selectedKeys.isNotEmpty()) {
                        Text(
                            if (picker.selectedKeys.isEmpty()) "确定" else "确定 (${picker.selectedKeys.size})",
                            color = if (picker.selectedKeys.isEmpty()) TextMuted else PrimaryBlue,
                        )
                    }
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState())
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    listOf("material" to "素材库", "platform" to "平台图库", "stb" to "STB 相册").forEach { (value, label) ->
                        FilterChip(
                            selected = picker.source == value,
                            onClick = { onSource(value) },
                            label = { Text(label, style = MaterialTheme.typography.labelSmall) },
                            colors = editorChipColors(),
                            border = editorChipBorder(picker.source == value),
                        )
                    }
                }
                if (picker.source == "platform") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        OutlinedTextField(
                            value = picker.keyword,
                            onValueChange = onKeyword,
                            modifier = Modifier.weight(1f),
                            placeholder = { Text("搜索笔记标题或作者", color = TextMuted) },
                            singleLine = true,
                            shape = RoundedCornerShape(12.dp),
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedTextColor = TextPrimary,
                                unfocusedTextColor = TextPrimary,
                                focusedBorderColor = PrimaryBlue,
                                unfocusedBorderColor = Line,
                                cursorColor = AccentMint,
                                focusedContainerColor = Color(0xFF101A2A),
                                unfocusedContainerColor = Color(0xFF101A2A),
                                focusedPlaceholderColor = TextMuted,
                                unfocusedPlaceholderColor = TextMuted,
                            ),
                        )
                        TextButton(onClick = onSearch) { Text("搜索", color = PrimaryBlue) }
                    }
                }
                if (picker.source == "stb") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState())
                            .padding(horizontal = 16.dp, vertical = 4.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        FilterChip(
                            selected = picker.albumId.isBlank(),
                            onClick = { onAlbum("") },
                            label = { Text("全部相册", style = MaterialTheme.typography.labelSmall) },
                            colors = editorChipColors(),
                            border = editorChipBorder(picker.albumId.isBlank()),
                        )
                        picker.albums.forEach { (id, name) ->
                            FilterChip(
                                selected = picker.albumId == id,
                                onClick = { onAlbum(id) },
                                label = {
                                    Text(name, style = MaterialTheme.typography.labelSmall, maxLines = 1)
                                },
                                colors = editorChipColors(),
                                border = editorChipBorder(picker.albumId == id),
                            )
                        }
                    }
                }
                picker.error?.let {
                    Text(
                        it,
                        style = MaterialTheme.typography.bodySmall,
                        color = Danger,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
                    )
                }
                Box(modifier = Modifier.weight(1f), contentAlignment = Alignment.Center) {
                    when {
                        picker.loading -> CircularProgressIndicator(color = PrimaryBlue, strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                        picker.items.isEmpty() -> Text("暂无图片", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                        else -> LazyColumn(
                            modifier = Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(picker.items.chunked(3), key = { row -> row.joinToString("|") { it.key } }) { row ->
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    row.forEach { item ->
                                        val selected = item.key in picker.selectedKeys
                                        Column(
                                            modifier = Modifier
                                                .weight(1f)
                                                .clip(RoundedCornerShape(10.dp))
                                                .background(Color(0xFF101A2A))
                                                .border(
                                                    2.dp,
                                                    if (selected) PrimaryBlue else Color.Transparent,
                                                    RoundedCornerShape(10.dp),
                                                )
                                                .clickable { onToggle(item.key) }
                                                .padding(4.dp),
                                        ) {
                                            NetworkImage(
                                                url = item.thumb.ifBlank { item.url },
                                                contentDescription = item.label,
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .height(84.dp)
                                                    .clip(RoundedCornerShape(7.dp)),
                                            )
                                            Text(
                                                item.label.ifBlank { "未命名" },
                                                style = MaterialTheme.typography.labelSmall,
                                                color = if (selected) AccentMint else TextMuted,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                                modifier = Modifier.padding(top = 2.dp),
                                            )
                                        }
                                    }
                                    repeat(3 - row.size) { Spacer(modifier = Modifier.weight(1f)) }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun pickerTitle(picker: WechatImagePickerState): String = when (picker.target) {
    DraftPickTarget.COVER -> "为文章选择封面"
    DraftPickTarget.NEWSPIC -> "添加到图集（可多选）"
    DraftPickTarget.BLOCK -> "插入到当前内容块"
}

private fun blockTypeLabel(type: String): String = when (type) {
    "text" -> "文字段落"
    "image" -> "单图"
    "grid" -> "多图"
    "divider" -> "分割线"
    "raw_html" -> "原始 HTML"
    "concatenated" -> "并排多图"
    "sliding" -> "滑动多图"
    "big_multi" -> "大图多图"
    else -> type
}

private fun editorStatus(status: String): Pair<String, Color> = when (status) {
    "published" -> "已发布" to AccentMint
    "submitted" -> "已提交" to PrimaryBlue
    "failed" -> "失败" to Danger
    else -> "本地草稿" to Warning
}

@Composable
private fun editorChipColors() = FilterChipDefaults.filterChipColors(
    containerColor = Color(0xFF101A2A),
    labelColor = TextMuted,
    selectedContainerColor = PrimaryBlue.copy(alpha = 0.18f),
    selectedLabelColor = TextPrimary,
)

@Composable
private fun editorChipBorder(selected: Boolean) = FilterChipDefaults.filterChipBorder(
    enabled = true,
    selected = selected,
    borderColor = Line,
    selectedBorderColor = PrimaryBlue.copy(alpha = 0.5f),
)
