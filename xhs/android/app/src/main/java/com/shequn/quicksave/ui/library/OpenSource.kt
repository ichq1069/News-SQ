package com.shequn.quicksave.ui.library

import android.content.Context
import android.content.Intent
import android.net.Uri

private data class SourceTarget(val packageName: String, val deepLink: String)

fun openSourceApp(context: Context, platform: String, noteId: String, fallbackUrl: String) {
    val target = when (platform.lowercase()) {
        "xhs" -> SourceTarget("com.xingin.xhs", "xhsdiscover://item/$noteId")
        "douyin" -> SourceTarget("com.ss.android.ugc.aweme", "snssdk1128://aweme/detail/$noteId")
        "weibo" -> SourceTarget("com.sina.weibo", "sinaweibo://detail?mid=$noteId")
        "x", "twitter" -> SourceTarget("com.twitter.android", "twitter://status?id=$noteId")
        "instagram", "ins" -> SourceTarget("com.instagram.android", "instagram://media?id=$noteId")
        else -> null
    }
    if (target != null && noteId.isNotBlank()) {
        val withPackage = Intent(Intent.ACTION_VIEW, Uri.parse(target.deepLink)).apply {
            setPackage(target.packageName)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        if (runCatching { context.startActivity(withPackage) }.isSuccess) return
        val generic = Intent(Intent.ACTION_VIEW, Uri.parse(target.deepLink)).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        if (runCatching { context.startActivity(generic) }.isSuccess) return
    }
    if (fallbackUrl.isNotBlank()) {
        val web = Intent(Intent.ACTION_VIEW, Uri.parse(fallbackUrl)).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        runCatching { context.startActivity(web) }
    }
}
