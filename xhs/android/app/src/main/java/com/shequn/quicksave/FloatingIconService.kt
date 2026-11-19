package com.shequn.quicksave

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.shequn.quicksave.data.isSupportedShareLink
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import retrofit2.HttpException
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

class FloatingIconService : Service() {
    private lateinit var windowManager: WindowManager
    private lateinit var params: WindowManager.LayoutParams
    private var iconView: View? = null
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        createChannel()
        startForeground(NOTIFICATION_ID, buildNotification())
        if (Settings.canDrawOverlays(this)) {
            addIcon()
        } else {
            stopSelf()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (iconView == null && Settings.canDrawOverlays(this)) {
            addIcon()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        serviceScope.cancel()
        iconView?.let { view ->
            runCatching { windowManager.removeView(view) }
        }
        iconView = null
        if (instance === this) instance = null
        super.onDestroy()
    }

    private fun addIcon() {
        if (iconView != null) return
        val size = dp(58)
        val container = FrameLayout(this)
        val badge = TextView(this).apply {
            text = "存"
            setTextColor(Color.parseColor("#07111E"))
            textSize = 20f
            gravity = Gravity.CENTER
            background = GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.parseColor("#72B6FF"), Color.parseColor("#5FE3C0")),
            ).apply {
                shape = GradientDrawable.OVAL
                setStroke(dp(2), Color.parseColor("#66FFFFFF"))
            }
            elevation = dp(8).toFloat()
        }
        container.addView(badge, FrameLayout.LayoutParams(size, size))

        params = WindowManager.LayoutParams(
            size,
            size,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(12)
            y = dp(220)
        }

        var startX = 0
        var startY = 0
        var downX = 0f
        var downY = 0f
        var moved = false
        container.setOnTouchListener { _, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    startX = params.x
                    startY = params.y
                    downX = event.rawX
                    downY = event.rawY
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downX
                    val dy = event.rawY - downY
                    if (abs(dx) > dp(6) || abs(dy) > dp(6)) moved = true
                    if (moved) {
                        val metrics = resources.displayMetrics
                        params.x = min(max(0, startX + dx.toInt()), metrics.widthPixels - size)
                        params.y = min(max(0, startY + dy.toInt()), metrics.heightPixels - size)
                        runCatching { windowManager.updateViewLayout(container, params) }
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) submitClipboard()
                    true
                }
                else -> false
            }
        }
        container.visibility = if (appVisible) View.GONE else View.VISIBLE
        iconView = container
        runCatching { windowManager.addView(container, params) }
    }

    @Suppress("DEPRECATION")
    private fun readClipboard(): String {
        val manager = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        return manager.primaryClip?.getItemAt(0)?.coerceToText(this)?.toString()?.trim().orEmpty()
    }

    /** 点浮窗：剪贴板有支持链接则后台直接入库并下载，无需进 App 二次确认 */
    private fun submitClipboard() {
        val clip = readClipboard()
        if (clip.isBlank() || !isSupportedShareLink(clip)) {
            Toast.makeText(this, "剪贴板里没有可保存的链接", Toast.LENGTH_SHORT).show()
            openApp()
            return
        }
        val app = application as? QuickSaveApplication
        val repository = app?.container?.repository
        if (repository == null) {
            openApp()
            return
        }
        Toast.makeText(this, "正在保存到内容库…", Toast.LENGTH_SHORT).show()
        serviceScope.launch {
            try {
                val response = repository.quickSave(clip)
                val message = when {
                    response.failed > 0 && response.saved == 0 && response.skipped == 0 ->
                        "保存失败，请打开应用查看"
                    response.skipped > 0 && response.saved == 0 && response.failed == 0 ->
                        "内容库已有该作品，未重复提交"
                    response.saved > 0 && response.skipped > 0 ->
                        "已保存 ${response.saved} 条，${response.skipped} 条已存在"
                    response.saved > 0 ->
                        "已保存到内容库"
                    else ->
                        response.message.ifBlank { "未识别到可保存的链接" }
                }
                Toast.makeText(this@FloatingIconService, message, Toast.LENGTH_LONG).show()
            } catch (error: HttpException) {
                if (error.code() == 401) {
                    Toast.makeText(this@FloatingIconService, "登录已过期，请重新登录", Toast.LENGTH_LONG).show()
                    openApp()
                } else {
                    val detail = runCatching {
                        error.response()?.errorBody()?.string()?.let { body ->
                            com.google.gson.JsonParser.parseString(body).asJsonObject.get("detail")?.asString
                        }
                    }.getOrNull()
                    Toast.makeText(
                        this@FloatingIconService,
                        detail?.takeIf { it.isNotBlank() } ?: "保存失败，请稍后重试",
                        Toast.LENGTH_LONG,
                    ).show()
                }
            } catch (_: Exception) {
                Toast.makeText(this@FloatingIconService, "网络连接失败，请检查网络后重试", Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java).apply {
            addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or
                    Intent.FLAG_ACTIVITY_CLEAR_TOP or
                    Intent.FLAG_ACTIVITY_SINGLE_TOP,
            )
            putExtra(EXTRA_FROM_FLOATING, true)
        }
        startActivity(intent)
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            CHANNEL_ID,
            "浮窗快捷入口",
            NotificationManager.IMPORTANCE_MIN,
        ).apply {
            description = "保持链接速存浮窗图标运行"
            setShowBadge(false)
        }
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification() = NotificationCompat.Builder(this, CHANNEL_ID)
        .setSmallIcon(R.drawable.ic_notification)
        .setContentTitle("社群速存浮窗已开启")
        .setContentText("点击浮窗图标可快速回到链接速存")
        .setOngoing(true)
        .setPriority(NotificationCompat.PRIORITY_MIN)
        .build()

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    companion object {
        @Volatile
        private var instance: FloatingIconService? = null
        @Volatile
        private var appVisible = false
        const val EXTRA_FROM_FLOATING = "from_floating"
        private const val CHANNEL_ID = "quicksave_floating"
        private const val NOTIFICATION_ID = 4101
        private const val PREFS = "floating_prefs"
        private const val KEY_ENABLED = "enabled"

        fun isEnabled(context: Context): Boolean =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)

        fun setEnabled(context: Context, enabled: Boolean) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_ENABLED, enabled)
                .apply()
        }

        fun startIfPermitted(context: Context) {
            if (!Settings.canDrawOverlays(context)) return
            val intent = Intent(context, FloatingIconService::class.java)
            ContextCompat.startForegroundService(context, intent)
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, FloatingIconService::class.java))
        }

        fun setAppVisible(visible: Boolean) {
            appVisible = visible
            instance?.iconView?.visibility = if (visible) View.GONE else View.VISIBLE
        }

        fun overlaySettingsIntent(context: Context): Intent =
            Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:${context.packageName}"),
            )
    }
}
