package com.shequn.quicksave.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.quicksave.data.SessionManager
import com.shequn.quicksave.data.userMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class LoginUiState(
    val username: String = "",
    val password: String = "",
    val loading: Boolean = false,
    val error: String? = null,
)

class LoginViewModel(
    private val session: SessionManager,
) : ViewModel() {
    private val _state = MutableStateFlow(LoginUiState())
    val state: StateFlow<LoginUiState> = _state.asStateFlow()

    fun onUsernameChange(value: String) {
        _state.value = _state.value.copy(username = value, error = null)
    }

    fun onPasswordChange(value: String) {
        _state.value = _state.value.copy(password = value, error = null)
    }

    fun submit() {
        val current = _state.value
        if (current.loading) return
        if (current.username.isBlank() || current.password.isBlank()) {
            _state.value = current.copy(error = "请输入账号和密码")
            return
        }
        viewModelScope.launch {
            _state.value = current.copy(loading = true, error = null)
            try {
                session.login(current.username, current.password)
                _state.value = _state.value.copy(loading = false)
            } catch (error: Throwable) {
                _state.value = _state.value.copy(
                    loading = false,
                    error = error.userMessage(),
                )
            }
        }
    }
}
