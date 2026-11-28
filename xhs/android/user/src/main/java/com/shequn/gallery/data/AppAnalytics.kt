package com.shequn.gallery.data

import android.content.Context
import android.provider.Settings
import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlinx.coroutines.runBlocking
import retrofit2.http.Body
import retrofit2.http.POST

data class AnalyticsEvent(
    val event_name: String,
    val occurred_at: String? = null,
    val props: Map<String, Any?> = emptyMap(),
)

data class AnalyticsUploadRequest(
    val app_id: String,
    val app_name: String,
    val device_id: String,
    val person_key: String,
    val app_version: String,
    val events: List<AnalyticsEvent>,
)

data class AnalyticsUploadResponse(val uploaded: Int, val app_id: String)

interface AnalyticsApi {
    @POST("api/app-analytics/events")
    suspend fun upload(@Body body: AnalyticsUploadRequest): AnalyticsUploadResponse
}

object AppAnalytics {
    const val APP_ID = "com.shequn.gallery"
    const val APP_NAME = "Gallery"
    private const val PREFS = "app_analytics_queue"
    private const val KEY_EVENTS = "events"
    private const val MAX_QUEUE = 500
    private const val FLUSH_SIZE = 20
    private const val FLUSH_SECONDS = 45L

    private val gson = Gson()
    private val lock = ReentrantLock()
    private var api: AnalyticsApi? = null
    private var appContext: Context? = null
    private var appVersion: String = "1.0.0"
    private var personKeyProvider: () -> String = { "" }
    private var lastFlush = 0L

    fun init(context: Context, versionName: String, personKey: () -> String) {
        appContext = context.applicationContext
        appVersion = versionName
        personKeyProvider = personKey
        api = ApiClient.analyticsApi
        Executors.newSingleThreadScheduledExecutor { runnable ->
            Thread(runnable, "gallery-analytics").apply { isDaemon = true }
        }.scheduleAtFixedRate({ maybeFlush() }, 15, FLUSH_SECONDS, TimeUnit.SECONDS)
    }

    fun setPersonKeyProvider(provider: () -> String) {
        personKeyProvider = provider
    }

    fun track(event: String, props: Map<String, Any?> = emptyMap()) {
        if (event.isBlank()) return
        val store = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE) ?: return
        val list = parseQueue().toMutableList()
        if (list.size >= MAX_QUEUE) list.removeAt(0)
        val obj = JsonObject()
        obj.addProperty("event_name", event)
        obj.addProperty("occurred_at", isoNow())
        val propsObj = JsonObject()
        props.forEach { (k, v) -> if (v != null) propsObj.addProperty(k, v.toString()) }
        obj.add("props", propsObj)
        list.add(obj)
        store.edit().putString(KEY_EVENTS, gson.toJson(list)).apply()
        if (list.size >= FLUSH_SIZE) maybeFlush()
    }

    fun screen(name: String) = track("screen_view", mapOf("screen" to name))

    private fun parseQueue(): List<JsonObject> {
        val raw = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.getString(KEY_EVENTS, null)
            ?: return emptyList()
        val arr = gson.fromJson(raw, JsonArray::class.java) ?: return emptyList()
        return arr.mapNotNull { it as? JsonObject }
    }

    private fun deviceId(): String {
        val ctx = appContext ?: return "unknown"
        return Settings.Secure.getString(ctx.contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"
    }

    private fun isoNow(): String =
        java.time.Instant.now().toString()

    private fun maybeFlush() {
        val store = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE) ?: return
        val queue = parseQueue()
        if (queue.isEmpty()) return
        if (System.currentTimeMillis() - lastFlush < FLUSH_SECONDS * 1000 && queue.size < FLUSH_SIZE) return
        lock.lock()
        try {
            lastFlush = System.currentTimeMillis()
            val service = api ?: return
            val batch = queue.take(FLUSH_SIZE).map { el ->
                AnalyticsEvent(
                    event_name = el.get("event_name")?.asString ?: return,
                    occurred_at = el.get("occurred_at")?.asString,
                    props = runCatching {
                        el.getAsJsonObject("props")?.entrySet()?.associate { it.key to it.value.toString() }
                    }.getOrNull() ?: emptyMap(),
                )
            }
            if (batch.isEmpty()) return
            runBlocking {
                runCatching {
                    service.upload(
                        AnalyticsUploadRequest(
                            app_id = APP_ID,
                            app_name = APP_NAME,
                            device_id = deviceId(),
                            person_key = personKeyProvider().ifBlank { "device:${deviceId()}" },
                            app_version = appVersion,
                            events = batch,
                        ),
                    )
                }
            }.onSuccess {
                val remain = queue.drop(batch.size)
                store.edit().putString(KEY_EVENTS, gson.toJson(remain)).apply()
            }
        } finally {
            lock.unlock()
        }
    }
}
