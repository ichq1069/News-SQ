package com.shequn.quicksave.data

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue

enum class ThumbKind(val defaultWidth: Int) {
    Small(160),
    Select(240),
    List(480),
    Cover(640),
    Detail(960),
    Large(1600),
}

data class ThumbSettingsPayload(
    val enabled: Boolean = true,
    val smallWidth: Int = 160,
    val selectWidth: Int = 240,
    val listWidth: Int = 480,
    val coverWidth: Int = 640,
    val detailWidth: Int = 960,
    val largeWidth: Int = 1600,
)

object ThumbSettings {
    @Volatile
    private var payload = ThumbSettingsPayload()

    var revision by mutableIntStateOf(0)
        private set

    fun update(next: ThumbSettingsPayload) {
        if (payload == next) return
        payload = next
        revision += 1
    }

    fun reset() {
        payload = ThumbSettingsPayload()
        revision += 1
    }

    val enabled: Boolean
        get() = payload.enabled

    fun width(kind: ThumbKind): Int {
        val value = when (kind) {
            ThumbKind.Small -> payload.smallWidth
            ThumbKind.Select -> payload.selectWidth
            ThumbKind.List -> payload.listWidth
            ThumbKind.Cover -> payload.coverWidth
            ThumbKind.Detail -> payload.detailWidth
            ThumbKind.Large -> payload.largeWidth
        }
        return if (value >= 64) value.coerceAtMost(1600) else kind.defaultWidth
    }
}
