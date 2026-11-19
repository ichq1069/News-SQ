package com.shequn.quicksave.data

import com.google.gson.JsonParser
import java.io.IOException
import retrofit2.HttpException

fun Throwable.userMessage(): String {
    if (this is HttpException) {
        val body = runCatching { response()?.errorBody()?.string() }.getOrNull()
        val detail = body?.let {
            runCatching { JsonParser.parseString(it).asJsonObject.get("detail")?.asString }.getOrNull()
        }
        if (!detail.isNullOrBlank()) return detail
        return when (code()) {
            400 -> "请求参数有误"
            401 -> "登录已过期，请重新登录"
            403 -> "没有权限执行该操作"
            404 -> "内容不存在或已删除"
            422 -> "提交的内容格式不正确"
            in 500..599 -> when (code()) {
                502, 504 -> "服务暂时不可用，请稍后重试"
                else -> "服务器繁忙，请稍后再试"
            }
            else -> "请求失败（${code()}）"
        }
    }
    if (this is java.net.SocketTimeoutException) {
        return "请求超时，请稍后重试"
    }
    if (this is IOException) {
        return "网络连接失败，请检查网络后重试"
    }
    return message?.takeIf { it.isNotBlank() } ?: "操作失败，请稍后重试"
}
