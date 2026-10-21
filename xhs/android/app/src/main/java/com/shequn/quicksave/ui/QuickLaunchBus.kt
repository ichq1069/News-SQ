package com.shequn.quicksave.ui

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

object QuickLaunchBus {
    private val _floating = MutableStateFlow(0L)
    val floating = _floating.asStateFlow()

    private val _scan = MutableStateFlow(0L)
    val scan = _scan.asStateFlow()

    private val _clipboard = MutableStateFlow("")
    val clipboard = _clipboard.asStateFlow()

    fun notifyFloating() {
        _floating.value += 1
    }

    fun requestScan() {
        _scan.value += 1
    }

    fun notifyClipboard(text: String) {
        _clipboard.value = text
    }

    fun consumeClipboard(text: String) {
        if (_clipboard.value == text) {
            _clipboard.value = ""
        }
    }
}
