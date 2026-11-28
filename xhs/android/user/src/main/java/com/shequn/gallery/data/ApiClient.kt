package com.shequn.gallery.data

import android.content.Context
import com.shequn.gallery.UserApp
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

object ApiClient {
    const val BASE_URL = "https://xhs-down.wo58.cn/"

    private var tokenProvider: suspend () -> String? = { null }

    fun bindToken(provider: suspend () -> String?) {
        tokenProvider = provider
    }

    private val authInterceptor = Interceptor { chain: Interceptor.Chain ->
        val token = runBlocking { tokenProvider() }
        val request = if (token.isNullOrBlank()) {
            chain.request()
        } else {
            chain.request().newBuilder()
                .header("Authorization", "Bearer $token")
                .build()
        }
        chain.proceed(request)
    }

    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .addInterceptor(authInterceptor)
        .build()

    private val retrofit: Retrofit = Retrofit.Builder()
        .baseUrl(BASE_URL)
        .client(client)
        .addConverterFactory(GsonConverterFactory.create())
        .build()

    val api: GalleryApi = retrofit.create(GalleryApi::class.java)
    val analyticsApi: AnalyticsApi = retrofit.create(AnalyticsApi::class.java)

    fun bindSession(context: Context) {
        val session = (context.applicationContext as UserApp).session
        bindToken { session.token.first() }
    }
}
