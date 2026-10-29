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

    private val _share = MutableStateFlow("")
    val share = _share.asStateFlow()

    fun notifyFloating() {
        _floating.value += 1
    }

    /** 系统分享（ACTION_SEND）带进来的文本，直接解析保存 */
    fun notifyShare(text: String) {
        _share.value = text
    }

    fun consumeShare(text: String) {
        if (_share.value == text) {
            _share.value = ""
        }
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
