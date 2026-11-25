package com.shequn.quicksave

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import com.shequn.quicksave.data.FeaturePermissionAuditor
import com.shequn.quicksave.data.isSupportedShareLink
import com.shequn.quicksave.ui.QuickLaunchBus
import com.shequn.quicksave.ui.QuickSaveApp
import com.shequn.quicksave.ui.theme.QuickSaveTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // 金融级防截屏：系统级阻断截图/录屏（HarmonyOS/Android 原生有效）
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
        )
        val container = (application as QuickSaveApplication).container
        lifecycleScope.launch {
            container.session.bootstrapIfNeeded()
            container.loadThumbSettings()
        }
        if (FloatingIconService.isEnabled(this)) {
            FloatingIconService.startIfPermitted(this)
        }
        FeaturePermissionAuditor.runCheck(this)
        handleLaunchIntent(intent, savedInstanceState == null)
        setContent {
            QuickSaveTheme {
                QuickSaveApp(container)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleLaunchIntent(intent, true)
    }

    override fun onResume() {
        super.onResume()
        FloatingIconService.setAppVisible(true)
        FeaturePermissionAuditor.runCheck(this)
    }

    override fun onPause() {
        FloatingIconService.setAppVisible(false)
        super.onPause()
    }

    private fun handleLaunchIntent(intent: Intent?, allowShare: Boolean) {
        if (intent?.getBooleanExtra(FloatingIconService.EXTRA_FROM_FLOATING, false) == true) {
            intent.removeExtra(FloatingIconService.EXTRA_FROM_FLOATING)
            QuickLaunchBus.notifyFloating()
        }
        if (!allowShare || intent?.action != Intent.ACTION_SEND) {
            return
        }
        val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT).orEmpty().trim()
        val body = intent.getStringExtra(Intent.EXTRA_TEXT)
            ?: intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()
            ?: ""
        val shared = listOf(subject, body.trim())
            .filter { it.isNotBlank() }
            .joinToString(" ")
        intent.action = null
        intent.removeExtra(Intent.EXTRA_TEXT)
        intent.removeExtra(Intent.EXTRA_SUBJECT)
        if (isSupportedShareLink(shared)) {
            QuickLaunchBus.notifyShare(shared)
        }
    }
}
