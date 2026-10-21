package com.shequn.quicksave.ui.components

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.shequn.quicksave.data.StbAlbum
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.theme.TextSecondary

@Composable
fun StbAlbumPickerDialog(
    title: String,
    albums: List<StbAlbum>,
    loading: Boolean,
    error: String?,
    selectedId: String?,
    allowClear: Boolean,
    onDismiss: () -> Unit,
    onRetry: () -> Unit,
    onSelect: (StbAlbum?) -> Unit,
) {
    var query by remember { mutableStateOf("") }
    val filtered = remember(albums, query) {
        if (query.isBlank()) albums
        else albums.filter { it.name.contains(query.trim(), ignoreCase = true) }
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Panel,
        titleContentColor = TextPrimary,
        textContentColor = TextSecondary,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    singleLine = true,
                    label = { Text("搜索相册") },
                    modifier = Modifier.fillMaxWidth(),
                )
                if (allowClear) {
                    Text(
                        text = "不指定相册（使用作者名）",
                        style = MaterialTheme.typography.bodyMedium,
                        color = AccentMint,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onSelect(null) }
                            .padding(vertical = 10.dp),
                    )
                }
                when {
                    loading -> Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 24.dp),
                        contentAlignment = Alignment.Center,
                    ) { Text("相册加载中…", color = TextMuted) }
                    !error.isNullOrBlank() -> Column(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Text(error, style = MaterialTheme.typography.bodySmall, color = TextMuted)
                        TextButton(onClick = onRetry) { Text("重试", color = PrimaryBlue) }
                    }
                    filtered.isEmpty() -> Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 24.dp),
                        contentAlignment = Alignment.Center,
                    ) { Text("没有匹配的相册", color = TextMuted) }
                    else -> LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(max = 360.dp),
                        contentPadding = PaddingValues(vertical = 4.dp),
                    ) {
                        items(filtered, key = { it.id.ifBlank { it.name } }) { album ->
                            val selected = album.id == selectedId
                            Text(
                                text = album.name.ifBlank { album.id },
                                style = MaterialTheme.typography.bodyMedium,
                                color = if (selected) AccentMint else TextPrimary,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { onSelect(album) }
                                    .padding(vertical = 11.dp, horizontal = 4.dp),
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text("取消", color = TextMuted)
            }
        },
    )
}
