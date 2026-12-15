package com.shequn.gallery.data

import android.content.Context
import android.net.Uri
import com.shequn.gallery.UserApp
import com.google.gson.JsonParser
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit

data class AppNotice(
    val id: Int = 0,
    val title: String = "",
    val body: String = "",
    val imageUrl: String = "",
    val actionLabel: String = "",
    val actionUrl: String = "",
    val displayMode: String = "popup",
    val pageKey: String = "",
    val triggerKey: String = "",
    val freq: String = "once",
)

/** App 启动页 + 应用内通知（弹窗 / 页面 / 机制），后台「APP 管理」配置。 */
object AppNoticeCenter {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .build()

    private var appContext: Context? = null
    private val shownThisSession = HashSet<Int>()

    private val _notice = MutableStateFlow<AppNotice?>(null)
    val notice: StateFlow<AppNotice?> = _notice

    private val _splashUrl = MutableStateFlow<String?>(null)
    val splashUrl: StateFlow<String?> = _splashUrl

    private val _splashSeconds = MutableStateFlow(2)
    val splashSeconds: StateFlow<Int> = _splashSeconds

    fun init(context: Context) {
        appContext = context.applicationContext
    }

    fun dismiss() {
        _notice.value = null
    }

    fun loadSplash() {
        val ctx = appContext ?: return
        if (_splashUrl.value != null) return
        scope.launch {
            try {
                val req = Request.Builder().url(ApiClient.BASE_URL + "api/app/splash").build()
                client.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) {
                        _splashUrl.value = ""
                        return@launch
                    }
                    val obj = JsonParser.parseString(resp.body?.string().orEmpty()).asJsonObject
                    val enabled = obj.get("splash_enabled")?.asBoolean ?: false
                    val url = obj.get("splash_url")?.asString.orEmpty()
                    _splashSeconds.value = (obj.get("splash_seconds")?.asInt ?: 2).coerceIn(0, 15)
                    _splashUrl.value = if (enabled && url.isNotBlank()) url else ""
                }
            } catch (_: Exception) {
                _splashUrl.value = ""
            }
        }
        // 触发点：沉默回流（≥7 天未打开）
        try {
            val prefs = ctx.getSharedPreferences("app_notices", Context.MODE_PRIVATE)
            val lastOpen = prefs.getLong("last_open_ms", 0L)
            val now = System.currentTimeMillis()
            if (lastOpen > 0L && now - lastOpen >= 7L * 24 * 3600 * 1000) {
                trigger("inactive_return")
            }
            prefs.edit().putLong("last_open_ms", now).apply()
        } catch (_: Exception) {
        }
        // 触发点：升级后首次打开（与上次记录的版本号比较）
        scope.launch {
            try {
                val prefs = ctx.getSharedPreferences("app_notices", Context.MODE_PRIVATE)
                val ctxApp = ctx.applicationContext as? UserApp ?: return@launch
                val current = ctxApp.packageManager.getPackageInfo(ctx.packageName, 0).versionCode
                val last = prefs.getInt("last_version_code", 0)
                if (last != 0 && last != current) {
                    trigger("first_open_after_update")
                    val now = ctxApp.packageManager.getPackageInfo(ctx.packageName, 0).versionCode
                    prefs.edit().putInt("last_version_code", now).apply()
                } else if (last == 0) {
                    prefs.edit().putInt("last_version_code", current).apply()
                }
            } catch (_: Exception) {
            }
        }
    }

    /** 登录成功后调用：本机首次登录视为新用户。 */
    fun onLoginSuccess() {
        val ctx = appContext ?: return
        try {
            val prefs = ctx.getSharedPreferences("app_notices", Context.MODE_PRIVATE)
            if (!prefs.getBoolean("first_login_done", false)) {
                prefs.edit().putBoolean("first_login_done", true).apply()
                trigger("new_user")
            }
        } catch (_: Exception) {
        }
    }

    private fun today(): String = SimpleDateFormat("yyyyMMdd", Locale.US).format(Date())

    private fun shouldShow(ctx: Context, item: AppNotice): Boolean {
        if (shownThisSession.contains(item.id)) return false
        val prefs = ctx.getSharedPreferences("app_notices", Context.MODE_PRIVATE)
        val saved = prefs.getString("seen_" + item.id, null)
        return when (item.freq) {
            "always" -> true
            "daily" -> saved != today()
            else -> saved == null
        }
    }

    private fun markShown(ctx: Context, item: AppNotice) {
        shownThisSession.add(item.id)
        val prefs = ctx.getSharedPreferences("app_notices", Context.MODE_PRIVATE)
        val value = if (item.freq == "daily") today() else "1"
        prefs.edit().putString("seen_" + item.id, value).apply()
    }

    /** 触发点：trigger 对应机制（app_launch/login/image_view…），page 对应页面（home/mine/…）。 */
    fun trigger(trigger: String = "", page: String = "") {
        val ctx = appContext ?: return
        if (trigger.isBlank() && page.isBlank()) return
        scope.launch {
            try {
                val session = (ctx.applicationContext as? UserApp)?.session ?: return@launch
                val token = session.token.first()
                if (token.isNullOrBlank()) return@launch
                val url = ApiClient.BASE_URL + "api/app/notices/active?page=" +
                    Uri.encode(page) + "&trigger=" + Uri.encode(trigger)
                val req = Request.Builder()
                    .url(url)
                    .header("Authorization", "Bearer " + token)
                    .build()
                client.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) return@launch
                    val obj = JsonParser.parseString(resp.body?.string().orEmpty()).asJsonObject
                    val items = obj.getAsJsonArray("items") ?: return@launch
                    for (el in items) {
                        val o = el.asJsonObject
                        val item = AppNotice(
                            id = o.get("id")?.asInt ?: 0,
                            title = o.get("title")?.asString.orEmpty(),
                            body = o.get("body")?.asString.orEmpty(),
                            imageUrl = o.get("image_url")?.asString.orEmpty(),
                            actionLabel = o.get("action_label")?.asString.orEmpty(),
                            actionUrl = o.get("action_url")?.asString.orEmpty(),
                            displayMode = o.get("display_mode")?.asString ?: "popup",
                            pageKey = o.get("page_key")?.asString.orEmpty(),
                            triggerKey = o.get("trigger_key")?.asString.orEmpty(),
                            freq = o.get("freq")?.asString ?: "once",
                        )
                        if (item.id > 0 && shouldShow(ctx, item)) {
                            markShown(ctx, item)
                            _notice.value = item
                            return@launch
                        }
                    }
                }
            } catch (_: Exception) {
            }
        }
    }
}
