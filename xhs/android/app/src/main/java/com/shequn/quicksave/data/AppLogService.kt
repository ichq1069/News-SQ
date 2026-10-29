package com.shequn.quicksave.data

import android.content.Context
import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlinx.coroutines.runBlocking

data class AppLogRecord(
    val category: String = "operation",
    val content: String = "",
    val time_window: String = "recent_1m",
)

data class UploadAppLogsRequest(
    val app_id: String = "",
    val app_name: String = "",
    val records: List<AppLogRecord> = emptyList(),
)

data class UploadAppLogsResponse(val uploaded: Int, val app_id: String)

object AppLogService {

    private const val PREFS_NAME = "app_log_records"
    private const val KEY_RECORDS = "records"
    private const val KEY_MAX = "max_records"
    private const val DEFAULT_MAX = 800
    private const val UPLOAD_INTERVAL_SECONDS = 60L
    private const val SAMPLE_WINDOW = "recent_1m"

    private val gson = Gson()

    private var api: ApiService? = null
    private var appContext: Context? = null
    private var lastUpload = 0L
    private val lock = ReentrantLock()

    fun init(context: Context, session: SessionManager) {
        appContext = context.applicationContext
        api = ApiFactory.api(session)
        Executors.newSingleThreadScheduledExecutor { runnable ->
            Thread(runnable, "app-log-upload").apply { isDaemon = true }
        }.scheduleAtFixedRate(
            { maybeAutoUpload() },
            30,
            UPLOAD_INTERVAL_SECONDS,
            TimeUnit.SECONDS,
        )
    }

    private fun parseRecords(): List<AppLogRecord> {
        val raw = appContext
            ?.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            ?.getString(KEY_RECORDS, null) ?: return emptyList()
        val arr = gson.fromJson(raw, JsonArray::class.java) ?: return emptyList()
        return arr.map { el ->
            val obj = el as? JsonObject
            AppLogRecord(
                category = obj?.get("category")?.asString ?: "operation",
                content = obj?.get("content")?.asString ?: "",
                time_window = obj?.get("time_window")?.asString ?: SAMPLE_WINDOW,
            )
        }
    }

    private fun record(category: String, content: String) {
        val list = parseRecords().toMutableList()
        if (list.size >= DEFAULT_MAX) return
        list.add(AppLogRecord(category, content))
        val store = appContext?.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE) ?: return
        store.edit().putString(KEY_RECORDS, gson.toJson(list)).apply()
    }

    fun collectOperation(category: String, content: String) {
        record(category.ifEmpty { "operation" }, content)
    }

    fun captureCrash(throwable: Throwable) {
        val stackTrace = throwable.stackTrace.joinToString("\n") { it.toString() }
        record("crash", "${throwable.javaClass.name}\n${throwable.message ?: ""}\n$stackTrace")
    }

    private fun maybeAutoUpload() {
        val store = appContext?.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE) ?: return
        val raw = store.getString(KEY_RECORDS, null) ?: return
        val arr = gson.fromJson(raw, JsonArray::class.java) ?: return
        if (arr.size() < 10) return
        if (System.currentTimeMillis() - lastUpload < UPLOAD_INTERVAL_SECONDS * 1000) return
        lock.lock()
        try {
            lastUpload = System.currentTimeMillis()
            runBlocking { doUpload() }
        } finally {
            lock.unlock()
        }
    }

    private suspend fun doUpload() {
        val records = parseRecords()
        if (records.isEmpty()) return
        val service = api ?: return
        val request = UploadAppLogsRequest(records = records)
        runCatching { service.uploadAppLogs(request) }
            .onSuccess {
                appContext
                    ?.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                    ?.edit()?.remove(KEY_RECORDS)?.apply()
            }
    }
}
