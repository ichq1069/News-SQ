package com.shequn.gallery.ui

import android.util.Base64
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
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
    onStartOa: () -> Unit = {},
    onVerifyOa: (String) -> Unit = {},
    onScanInput: (String) -> Unit = {},
) {
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var oaCode by remember { mutableStateOf("") }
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
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("社群相册", style = MaterialTheme.typography.headlineMedium)
        Spacer(Modifier.height(8.dp))
        Text("选择登录方式", style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(16.dp))

        TabRow(selectedTabIndex = tabIndex) {
            tabs.forEachIndexed { index, title ->
                Tab(
                    selected = tabIndex == index,
                    onClick = {
                        val next = when (index) {
                            1 -> "qrcode"
                            2 -> "oa"
                            else -> "password"
                        }
                        onMethodChange(next)
                    },
                    text = { Text(title) },
                )
            }
        }
        Spacer(Modifier.height(20.dp))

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
                oaCode = oaCode,
                onOaCode = { oaCode = it },
                loading = loading,
                error = error,
                onStartOa = onStartOa,
                onVerify = { onVerifyOa(oaCode) },
            )
        }

        Spacer(Modifier.height(16.dp))
        Text(
            "首次使用请先在微信小程序登录",
            style = MaterialTheme.typography.bodySmall,
            fontSize = 12.sp,
        )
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
    )
    Spacer(Modifier.height(12.dp))
    OutlinedTextField(
        value = password,
        onValueChange = onPassword,
        label = { Text("密码") },
        singleLine = true,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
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
    oaCode: String,
    onOaCode: (String) -> Unit,
    loading: Boolean,
    error: String?,
    onStartOa: () -> Unit,
    onVerify: () -> Unit,
) {
    val hint = oaStart?.hint ?: "在公众号回复登录关键词获取验证码"
    Text(hint, style = MaterialTheme.typography.bodySmall)
    Spacer(Modifier.height(12.dp))

    if (oaStart == null) {
        OutlinedButton(
            onClick = onStartOa,
            enabled = !loading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(if (loading) "请求中…" else "获取登录关键词")
        }
    } else {
        val keyword = oaStart.keyword ?: ""
        Text(
            "关键词：$keyword",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.primary,
        )
        Spacer(Modifier.height(4.dp))
        Text("复制后到公众号发送，再输入收到的 6 位验证码", style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(12.dp))
        OutlinedTextField(
            value = oaCode,
            onValueChange = { raw -> onOaCode(raw.filter { ch -> ch.isDigit() }.take(6)) },
            label = { Text("验证码") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(16.dp))
        Button(
            onClick = onVerify,
            enabled = !loading && oaCode.length == 6,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (loading) {
                CircularProgressIndicator(Modifier.height(18.dp))
            } else {
                Text("登录")
            }
        }
        TextButton(onClick = onStartOa, enabled = !loading) {
            Text("重新获取关键词")
        }
    }
    if (error != null) {
        Spacer(Modifier.height(12.dp))
        Text(error, color = MaterialTheme.colorScheme.error)
    }
}
