package com.shequn.quicksave.data

import android.content.Context
import android.provider.Settings
import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.time.Instant
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import kotlinx.coroutines.runBlocking
import retrofit2.http.Body
import retrofit2.http.POST

data class AdminAnalyticsEvent(
    val event_name: String,
    val occurred_at: String? = null,
    val props: Map<String, Any?> = emptyMap(),
)

data class AdminAnalyticsUploadRequest(
    val app_id: String,
    val app_name: String,
    val device_id: String,
    val person_key: String,
    val app_version: String,
    val events: List<AdminAnalyticsEvent>,
)

data class AdminAnalyticsUploadResponse(val uploaded: Int, val app_id: String)

interface AdminAnalyticsApi {
    @POST("api/app-analytics/events")
    suspend fun upload(@Body body: AdminAnalyticsUploadRequest): AdminAnalyticsUploadResponse
}

object AdminAppAnalytics {
    const val APP_ID = "com.shequn.quicksave"
    const val APP_NAME = "SQ Admin"
    private const val PREFS = "admin_app_analytics_queue"
    private const val KEY_EVENTS = "events"
    private const val MAX_QUEUE = 500
    private const val FLUSH_SIZE = 20
    private const val FLUSH_SECONDS = 45L

    private val gson = Gson()
    private val lock = ReentrantLock()
    private var api: AdminAnalyticsApi? = null
    private var appContext: Context? = null
    private var appVersion: String = "1.0.0"
    private var personKeyProvider: () -> String = { "" }
    private var lastFlush = 0L

    fun init(context: Context, versionName: String, personKey: () -> String) {
        appContext = context.applicationContext
        appVersion = versionName
        personKeyProvider = personKey
        api = AdminAnalyticsApiFactory.api
        Executors.newSingleThreadScheduledExecutor { runnable ->
            Thread(runnable, "admin-analytics").apply { isDaemon = true }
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
        obj.addProperty("occurred_at", Instant.now().toString())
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

    private fun maybeFlush() {
        val store = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE) ?: return
        val queue = parseQueue()
        if (queue.isEmpty()) return
        if (System.currentTimeMillis() - lastFlush < FLUSH_SECONDS * 1000 && queue.size < FLUSH_SIZE) return
        lock.lock()
        try {
            lastFlush = System.currentTimeMillis()
            val service = api ?: return
            val batch = queue.take(FLUSH_SIZE).mapNotNull { el ->
                val name = el.get("event_name")?.asString ?: return@mapNotNull null
                AdminAnalyticsEvent(
                    event_name = name,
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
                        AdminAnalyticsUploadRequest(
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

object AdminAnalyticsApiFactory {
    val api: AdminAnalyticsApi by lazy {
        val client = okhttp3.OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .build()
        retrofit2.Retrofit.Builder()
            .baseUrl(API_BASE_URL)
            .client(client)
            .addConverterFactory(retrofit2.converter.gson.GsonConverterFactory.create())
            .build()
            .create(AdminAnalyticsApi::class.java)
    }
}
