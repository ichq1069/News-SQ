package com.shequn.gallery.ui

import android.util.Base64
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import coil.compose.AsyncImage
import com.shequn.gallery.data.OaQrStartResponse
import com.shequn.gallery.data.OaStartResponse
import com.shequn.gallery.data.QrcodeStartResponse

@Composable
fun LoginScreen(
    onLogin: (String, String) -> Unit,
    error: String?,
    loading: Boolean,
    method: String = "password",
    onMethodChange: (String) -> Unit = {},
    qrStart: QrcodeStartResponse? = null,
    qrStatus: String? = null,
    onStartQrcode: () -> Unit = {},
    onRefreshQrcode: () -> Unit = {},
    oaStart: OaStartResponse? = null,
    oaStatus: String? = null,
    oaQr: OaQrStartResponse? = null,
    onStartOa: () -> Unit = {},
    onRefreshOa: () -> Unit = {},
    onStartOaQr: () -> Unit = {},
    onScanInput: (String) -> Unit = {},
) {
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var scanInput by remember { mutableStateOf("") }
    val tabs = listOf("密码", "小程序码", "公众号")
    val tabIndex = when (method) {
        "qrcode" -> 1
        "oa" -> 2
        else -> 0
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(64.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                "相",
                color = MaterialTheme.colorScheme.primary,
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold,
            )
        }
        Spacer(Modifier.height(14.dp))
        Text(
            "社群相册",
            fontFamily = androidx.compose.ui.text.font.FontFamily.Serif,
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onBackground,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            "选择登录方式",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(24.dp))

        SegmentedTabs(
            tabs = tabs,
            index = tabIndex,
            onSelect = { index ->
                val next = when (index) {
                    1 -> "qrcode"
                    2 -> "oa"
                    else -> "password"
                }
                onMethodChange(next)
            },
        )
        Spacer(Modifier.height(16.dp))

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(MaterialTheme.colorScheme.surface)
                .padding(18.dp),
        ) {
            when (tabIndex) {
                0 -> PasswordTab(
                    username = username,
                    password = password,
                    onUsername = { username = it },
                    onPassword = { password = it },
                    error = error,
                    loading = loading,
                    onSubmit = { onLogin(username, password) },
                )
                1 -> QrcodeTab(
                    qrStart = qrStart,
                    qrStatus = qrStatus,
                    loading = loading,
                    error = error,
                    scanInput = scanInput,
                    onScanInput = { scanInput = it },
                    onStartQrcode = onStartQrcode,
                    onRefreshQrcode = onRefreshQrcode,
                    onComplete = { onScanInput(scanInput) },
                )
                else -> OaTab(
                    oaStart = oaStart,
                    oaStatus = oaStatus,
                    oaQr = oaQr,
                    loading = loading,
                    error = error,
                    onStartOa = onStartOa,
                    onRefreshOa = onRefreshOa,
                    onStartOaQr = onStartOaQr,
                )
            }
        }

        Spacer(Modifier.height(16.dp))
        Text(
            "首次使用请先在微信小程序登录",
            style = MaterialTheme.typography.bodySmall,
            fontSize = 12.sp,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun SegmentedTabs(tabs: List<String>, index: Int, onSelect: (Int) -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        tabs.forEachIndexed { i, title ->
            val on = i == index
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(9.dp))
                    .background(if (on) MaterialTheme.colorScheme.surface else androidx.compose.ui.graphics.Color.Transparent)
                    .clickable { onSelect(i) }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    title,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun PasswordTab(
    username: String,
    password: String,
    onUsername: (String) -> Unit,
    onPassword: (String) -> Unit,
    error: String?,
    loading: Boolean,
    onSubmit: () -> Unit,
) {
    OutlinedTextField(
        value = username,
        onValueChange = onUsername,
        label = { Text("QQ 号") },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
    )
    Spacer(Modifier.height(12.dp))
    OutlinedTextField(
        value = password,
        onValueChange = onPassword,
        label = { Text("密码") },
        singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
        shape = RoundedCornerShape(12.dp),
        modifier = Modifier.fillMaxWidth(),
    )
    if (error != null) {
        Spacer(Modifier.height(12.dp))
        Text(error, color = MaterialTheme.colorScheme.error)
    }
    Spacer(Modifier.height(20.dp))
    Button(
        onClick = onSubmit,
        enabled = !loading && username.isNotBlank() && password.isNotBlank(),
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(50),
    ) {
        if (loading) {
            CircularProgressIndicator(Modifier.height(18.dp))
        } else {
            Text("登录")
        }
    }
}

@Composable
private fun QrcodeTab(
    qrStart: QrcodeStartResponse?,
    qrStatus: String?,
    loading: Boolean,
    error: String?,
    scanInput: String,
    onScanInput: (String) -> Unit,
    onStartQrcode: () -> Unit,
    onRefreshQrcode: () -> Unit,
    onComplete: () -> Unit,
) {
    Text("用微信扫码，或在小程序中出示登录码", style = MaterialTheme.typography.bodySmall)
    Spacer(Modifier.height(12.dp))

    val qrBase64 = qrStart?.qrPngBase64
    if (qrBase64.isNullOrBlank()) {
        OutlinedButton(
            onClick = onStartQrcode,
            enabled = !loading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(if (loading) "生成中…" else "获取小程序登录码")
        }
    } else {
        val bitmap = remember(qrBase64) {
            runCatching {
                val bytes = Base64.decode(qrBase64, Base64.DEFAULT)
                android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
            }.getOrNull()
        }
        if (bitmap != null) {
            Image(
                bitmap = bitmap,
                contentDescription = "小程序登录码",
                modifier = Modifier.size(220.dp),
            )
        }
        Spacer(Modifier.height(8.dp))
        val statusText = when (qrStatus) {
            null, "pending" -> "请用微信扫码并在小程序中确认登录"
            "confirmed" -> "已确认，正在登录…"
            else -> qrStatus
        }
        Text(statusText ?: "", style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = onRefreshQrcode, enabled = !loading) {
                Text("刷新")
            }
        }
    }

    Spacer(Modifier.height(16.dp))
    Text("小程序出示的登录码，粘贴后登录", style = MaterialTheme.typography.bodySmall)
    Spacer(Modifier.height(8.dp))
    OutlinedTextField(
        value = scanInput,
        onValueChange = onScanInput,
        label = { Text("登录码 / alogin 内容") },
        singleLine = true,
        modifier = Modifier.fillMaxWidth(),
    )
    Spacer(Modifier.height(12.dp))
    Button(
        onClick = onComplete,
        enabled = !loading && scanInput.isNotBlank(),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text("用登录码登录")
    }
    if (error != null) {
        Spacer(Modifier.height(12.dp))
        Text(error, color = MaterialTheme.colorScheme.error)
    }
}

@Composable
private fun OaTab(
    oaStart: OaStartResponse?,
    oaStatus: String?,
    oaQr: OaQrStartResponse?,
    loading: Boolean,
    error: String?,
    onStartOa: () -> Unit,
    onRefreshOa: () -> Unit,
    onStartOaQr: () -> Unit,
) {
    var copied by remember { mutableStateOf(false) }
    val clipboard = LocalClipboardManager.current
    // 进入页面即同时准备二维码与 6 位验证码，用户任选一种即可
    LaunchedEffect(Unit) {
        if (oaQr == null) onStartOaQr()
        if (oaStart == null) onStartOa()
    }

    Text(
        "微信扫码登录",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.SemiBold,
    )
    Spacer(Modifier.height(10.dp))
    Box(modifier = Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        val qrUrl = oaQr?.qrUrl
        if (qrUrl.isNullOrBlank()) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                if (loading) {
                    CircularProgressIndicator(Modifier.size(26.dp))
                    Spacer(Modifier.height(8.dp))
                    Text("正在生成二维码…", style = MaterialTheme.typography.bodySmall)
                } else {
                    OutlinedButton(onClick = onStartOaQr) { Text("生成二维码") }
                }
            }
        } else {
            AsyncImage(
                model = qrUrl,
                contentDescription = "服务号登录二维码",
                modifier = Modifier.size(200.dp),
            )
        }
    }
    Spacer(Modifier.height(10.dp))
    if (oaStatus == "confirmed") {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(10.dp))
                .background(MaterialTheme.colorScheme.primaryContainer)
                .padding(horizontal = 12.dp, vertical = 8.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                "已扫码确认，正在登录…",
                style = MaterialTheme.typography.bodySmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.primary,
            )
        }
    } else {
        Text(
            when {
                oaStatus == "expired" -> "二维码已过期，请点下方刷新"
                (oaStatus ?: "").startsWith("error") -> "获取扫码状态失败，请刷新"
                else -> "打开微信扫一扫，扫码后自动登录"
            },
            style = MaterialTheme.typography.bodySmall,
        )
    }
    TextButton(onClick = onStartOaQr, enabled = !loading) { Text("刷新二维码") }

    Spacer(Modifier.height(4.dp))
    HorizontalDivider()
    Spacer(Modifier.height(12.dp))

    Text(
        "或用 6 位验证码",
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.SemiBold,
    )
    Spacer(Modifier.height(6.dp))
    if (oaStart == null) {
        Text(
            "在公众号回复 6 位登录码即可自动登录",
            style = MaterialTheme.typography.bodySmall,
        )
        Spacer(Modifier.height(10.dp))
        OutlinedButton(
            onClick = onStartOa,
            enabled = !loading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(if (loading) "请求中…" else "获取登录码")
        }
    } else {
        val code = oaStart.code ?: oaStart.keyword ?: ""
        Text(
            oaStart.hint ?: "请在公众号回复：$code",
            style = MaterialTheme.typography.bodySmall,
        )
        Spacer(Modifier.height(16.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                code,
                style = MaterialTheme.typography.headlineLarge,
                color = MaterialTheme.colorScheme.primary,
                letterSpacing = 6.sp,
            )
            TextButton(onClick = {
                clipboard.setText(AnnotatedString(code))
                copied = true
            }) {
                Text(if (copied) "已复制" else "复制")
            }
        }
        Spacer(Modifier.height(8.dp))
        val statusLabel = when (oaStatus) {
            "pending" -> "等待公众号回复…"
            "confirmed" -> "已确认，正在登录…"
            "expired" -> "已过期"
            "consumed" -> "已使用"
            else -> "回复后将自动登录"
        }
        Text(statusLabel, style = MaterialTheme.typography.bodySmall)
        if (oaStatus == "pending" || oaStatus == null || (oaStatus ?: "").startsWith("error")) {
            Spacer(Modifier.height(8.dp))
            CircularProgressIndicator(Modifier.size(20.dp))
        }
        Spacer(Modifier.height(16.dp))
        TextButton(onClick = onRefreshOa, enabled = !loading) {
            Text("重新获取登录码")
        }
    }
    if (error != null) {
        Spacer(Modifier.height(12.dp))
        Text(error, color = MaterialTheme.colorScheme.error)
    }
}
