package com.shequn.quicksave.data

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.core.content.ContextCompat
import com.shequn.quicksave.FloatingIconService

/**
 * 已开启功能 ↔ 所需权限 的定期核实。
 * 权限被系统/清理工具收回时写日志并提示；悬浮窗恢复后自动拉起服务。
 * 开关状态保留在 prefs，不因权限丢失被静默关闭。
 */
object FeaturePermissionAuditor {
    data class Issue(
        val key: String,
        val message: String,
    )

    private const val PREFS = "feature_permission_audit"
    private const val KEY_REPORTED = "reported_keys"
    private const val MIN_TOAST_INTERVAL_MS = 15_000L

    @Volatile
    private var lastToastAt = 0L

    fun verify(context: Context): List<Issue> {
        val issues = mutableListOf<Issue>()
        val floatingOn = FloatingIconService.isEnabled(context)

        if (floatingOn) {
            if (!Settings.canDrawOverlays(context)) {
                issues += Issue(
                    key = "floating_overlay",
                    message = "浮窗快捷入口已开启，但悬浮窗权限被关闭，小图标无法显示。请到系统设置重新允许。",
                )
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) != PackageManager.PERMISSION_GRANTED
            ) {
                issues += Issue(
                    key = "floating_notify",
                    message = "浮窗已开启，但通知权限被关闭，速存结果可能看不到。请到系统设置允许通知。",
                )
            }
        }

        return issues
    }

    /** 启动/回前台调用：提示新问题、记录日志；权限恢复则拉起浮窗。 */
    fun runCheck(context: Context) {
        val appContext = context.applicationContext
        val floatingOn = FloatingIconService.isEnabled(appContext)
        val overlayOk = Settings.canDrawOverlays(appContext)
        val wasBroken = loadReported(appContext).any {
            it == "floating_overlay" || it == "floating_notify"
        }

        if (floatingOn && overlayOk) {
            if (!FloatingIconService.isRunning() || wasBroken) {
                // 权限恢复或服务不在：发 start 让 onStartCommand 重建/补齐图标
                FloatingIconService.startIfPermitted(appContext)
                AppLogService.collectOperation(
                    "operation",
                    "权限核实：浮窗已开启且悬浮窗权限正常，拉起/刷新服务 " +
                        "running=${FloatingIconService.isRunning()}",
                )
            }
        } else if (floatingOn && !overlayOk && FloatingIconService.isRunning()) {
            // 悬浮窗权限已丢：停掉无效服务，开关保持开启，恢复后再拉起
            FloatingIconService.stop(appContext)
            AppLogService.collectOperation(
                "operation",
                "权限核实：悬浮窗权限丢失，已停止浮窗服务（开关仍为开启）",
            )
        }

        val issues = verify(appContext)
        val keys = issues.map { it.key }.toSet()
        val reported = loadReported(appContext)
        val newKeys = keys - reported

        if (issues.isEmpty()) {
            if (reported.isNotEmpty()) {
                clearReported(appContext)
                AppLogService.collectOperation("operation", "权限核实：此前异常已全部恢复")
            }
            return
        }

        val summary = issues.joinToString("；") { it.message }
        AppLogService.collectOperation("operation", "权限核实异常：$summary")

        if (newKeys.isNotEmpty()) {
            saveReported(appContext, keys)
            val now = System.currentTimeMillis()
            if (now - lastToastAt >= MIN_TOAST_INTERVAL_MS) {
                lastToastAt = now
                val text = issues.firstOrNull { it.key in newKeys }?.message
                    ?: issues.first().message
                Toast.makeText(appContext, text, Toast.LENGTH_LONG).show()
            }
        } else {
            saveReported(appContext, keys)
        }
    }

    private fun loadReported(context: Context): Set<String> {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_REPORTED, null)
            .orEmpty()
        return raw.split(',').mapNotNull { it.trim().takeIf(String::isNotEmpty) }.toSet()
    }

    private fun saveReported(context: Context, keys: Set<String>) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_REPORTED, keys.joinToString(","))
            .apply()
    }

    private fun clearReported(context: Context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .remove(KEY_REPORTED)
            .apply()
    }
}
