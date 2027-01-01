package com.shequn.gallery.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shequn.gallery.data.AlbumItem
import com.shequn.gallery.data.ApiClient
import com.shequn.gallery.data.AppAnalytics
import com.shequn.gallery.data.AppNoticeCenter
import com.shequn.gallery.data.AppPageResponse
import com.shequn.gallery.data.ChallengeRequest
import com.shequn.gallery.data.ImageItem
import com.shequn.gallery.data.LoginRequest
import com.shequn.gallery.data.LoginResponse
import com.shequn.gallery.data.NoticeItem
import com.shequn.gallery.data.OaQrStartRequest
import com.shequn.gallery.data.OaQrStartResponse
import com.shequn.gallery.data.OaStartResponse
import com.shequn.gallery.data.PointState
import com.shequn.gallery.data.PrivilegesResponse
import com.shequn.gallery.data.QrcodeStartResponse
import com.shequn.gallery.data.ResolveLinkRequest
import com.shequn.gallery.data.SessionStore
import com.shequn.gallery.data.UserProfile
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class GalleryViewModel : ViewModel() {
    var loading by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var loggedIn by mutableStateOf(false)
        private set
    var username by mutableStateOf<String?>(null)
        private set
    var albums by mutableStateOf<List<AlbumItem>>(emptyList())
        private set
    var images by mutableStateOf<List<ImageItem>>(emptyList())
        private set
    var imagesTotal by mutableStateOf(0)
        private set
    var imagesPage by mutableStateOf(1)
        private set
    var albumName by mutableStateOf<String?>(null)
        private set
    var albumStats by mutableStateOf<Map<String, Any?>>(emptyMap())
        private set
    var validUntil by mutableStateOf<String?>(null)
        private set
    var cutoffLabel by mutableStateOf<String?>(null)
        private set
    var mediaType by mutableStateOf("image")
        private set
    var unlockMessage by mutableStateOf<String?>(null)
        private set
    var unlockQrUrl by mutableStateOf<String?>(null)
        private set
    var unlockQrLinkUrl by mutableStateOf<String?>(null)
        private set
    var unlockQrBindingId by mutableStateOf<Int?>(null)
        private set
    var unlockQrLoading by mutableStateOf(false)
        private set
    var loginMethod by mutableStateOf("password")
        private set
    var qrStart by mutableStateOf<QrcodeStartResponse?>(null)
        private set
    var qrStatus by mutableStateOf<String?>(null)
        private set
    var oaStart by mutableStateOf<OaStartResponse?>(null)
        private set
    var oaStatus by mutableStateOf<String?>(null)
        private set
    var oaQr by mutableStateOf<OaQrStartResponse?>(null)
        private set
    var profile by mutableStateOf<UserProfile?>(null)
        private set
    var pointState by mutableStateOf<PointState?>(null)
        private set
    var privileges by mutableStateOf<PrivilegesResponse?>(null)
        private set
    var notices by mutableStateOf<List<NoticeItem>>(emptyList())
        private set
    var noticeUnread by mutableStateOf(0)
        private set
    var diyHome by mutableStateOf<AppPageResponse?>(null)
        private set
    var diySubPage by mutableStateOf<AppPageResponse?>(null)
        private set
    var diySubPageKey by mutableStateOf<String?>(null)
        private set
    var diySubPageLoading by mutableStateOf(false)
        private set
    var noticeLoading by mutableStateOf(false)
        private set
    var openLinkBindingId by mutableStateOf<Int?>(null)
        private set
    var openLinkLoading by mutableStateOf(false)
        private set
    var checkinBusy by mutableStateOf(false)
        private set
    var checkinMessage by mutableStateOf<String?>(null)
        private set
    var calendar by mutableStateOf<com.shequn.gallery.data.PointCalendar?>(null)
        private set
    var calendarBusy by mutableStateOf(false)
        private set

    private var session: SessionStore? = null
    private var imagesBindingId: Int? = null
    private var imagesBindingKey: String? = null
    private var qrPollJob: kotlinx.coroutines.Job? = null
    private var oaPollJob: kotlinx.coroutines.Job? = null
    private var oaQrPollJob: kotlinx.coroutines.Job? = null
    private var unlockPollJob: kotlinx.coroutines.Job? = null

    fun bindSession(store: SessionStore) {
        session = store
        AppAnalytics.setPersonKeyProvider { store.personKey() }
        viewModelScope.launch {
            store.refreshPersonKey()
            AppAnalytics.setPersonKeyProvider { store.personKey() }
        }
    }

    fun bootstrap() {
        val store = session ?: return
        viewModelScope.launch {
            store.refreshPersonKey()
            AppAnalytics.setPersonKeyProvider { store.personKey() }
            val token = store.token.first()
            if (!token.isNullOrBlank()) {
                loggedIn = true
                username = store.username.first()
                loadAlbums()
                loadDashboard()
            }
        }
    }

    fun chooseLoginMethod(method: String) {
        loginMethod = method
        error = null
        if (method != "qrcode") stopQrPoll()
    }

    private fun applyLogin(resp: LoginResponse, method: String, fallbackName: String, onSuccess: () -> Unit) {
        val name = resp.user?.qq?.takeIf { it.isNotBlank() }
            ?: resp.user?.username
            ?: fallbackName
        viewModelScope.launch {
            session?.save(resp.accessToken, name, resp.user?.id, resp.refreshToken)
            AppAnalytics.setPersonKeyProvider { session?.personKey() ?: "" }
            AppAnalytics.track("login", mapOf("method" to method, "name" to name))
            AppNoticeCenter.trigger(trigger = "login")
            AppNoticeCenter.onLoginSuccess()
            loggedIn = true
            username = name
            loadAlbums()
            loadDashboard()
            onSuccess()
        }
    }

    fun login(loginUser: String, password: String, onSuccess: () -> Unit) {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                val resp = ApiClient.api.login(LoginRequest(loginUser.trim(), password))
                applyLogin(resp, "password", loginUser.trim(), onSuccess)
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
            } finally {
                loading = false
            }
        }
    }

    fun startQrcodeLogin() {
        viewModelScope.launch {
            loading = true
            error = null
            qrStatus = null
            stopQrPoll()
            try {
                val resp = ApiClient.api.qrcodeStart()
                qrStart = resp
                AppAnalytics.track("login_qr_start")
                startQrPoll(resp.challenge, resp.pollSeconds ?: 2)
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
                qrStart = null
            } finally {
                loading = false
            }
        }
    }

    fun refreshQrcode() = startQrcodeLogin()

    private fun startQrPoll(challenge: String, intervalSec: Int) {
        stopQrPoll()
        qrPollJob = viewModelScope.launch {
            while (true) {
                kotlinx.coroutines.delay((intervalSec.coerceIn(1, 10) * 1000L))
                try {
                    val st = ApiClient.api.qrcodeStatus(challenge)
                    qrStatus = st.status
                    if (st.status == "confirmed") {
                        val resp = ApiClient.api.qrcodeComplete(ChallengeRequest(challenge))
                        stopQrPoll()
                        qrStart = null
                        applyLogin(resp, "qrcode", "微信用户") {
                            // navigated by caller via loggedIn
                        }
                        return@launch
                    }
                    if (st.status == "expired" || st.status == "consumed" || st.status == "failed") {
                        stopQrPoll()
                        error = when (st.status) {
                            "expired" -> "登录码已过期，请重新获取"
                            "consumed" -> "登录码已被使用"
                            else -> "登录失败，请重试"
                        }
                        return@launch
                    }
                } catch (e: Exception) {
                    // transient network during poll — keep trying until challenge expires
                    qrStatus = "error:${ApiClient.httpMessage(e)}"
                }
            }
        }
    }

    fun stopQrPoll() {
        qrPollJob?.cancel()
        qrPollJob = null
    }

    fun completeQrcodeScanned(challengeOrScene: String, onSuccess: () -> Unit) {
        val raw = challengeOrScene.trim()
        if (raw.isEmpty()) {
            error = "请输入或扫描登录码"
            return
        }
        viewModelScope.launch {
            loading = true
            error = null
            try {
                val resp = ApiClient.api.qrcodeComplete(ChallengeRequest(raw))
                applyLogin(resp, "qrcode_scan", "微信用户", onSuccess)
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
            } finally {
                loading = false
            }
        }
    }

    fun startOaLogin() {
        viewModelScope.launch {
            loading = true
            error = null
            oaStatus = null
            stopOaPoll()
            try {
                val resp = ApiClient.api.oaStart()
                oaStart = resp
                AppAnalytics.track("login_oa_start")
                startOaPoll(resp.challenge, resp.pollSeconds ?: 2)
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
                oaStart = null
            } finally {
                loading = false
            }
        }
    }

    fun startOaQrLogin() {
        viewModelScope.launch {
            loading = true
            error = null
            oaStatus = null
            stopOaPoll()
            try {
                val resp = ApiClient.api.oaQrStart(OaQrStartRequest(challenge = oaQr?.challenge))
                oaQr = resp
                AppAnalytics.track("login_oa_qr_start")
                startOaQrPoll(resp.challenge, resp.pollSeconds ?: 2)
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
                oaQr = null
            } finally {
                loading = false
            }
        }
    }

    fun stopOaPoll() {
        oaPollJob?.cancel()
        oaPollJob = null
    }

    private fun startOaPoll(challenge: String, intervalSec: Int) {
        stopOaPoll()
        oaPollJob = viewModelScope.launch {
            while (true) {
                kotlinx.coroutines.delay((intervalSec.coerceIn(1, 10) * 1000L))
                try {
                    val st = ApiClient.api.oaStatus(challenge)
                    oaStatus = st.status
                    if (st.status == "confirmed") {
                        val resp = ApiClient.api.oaComplete(ChallengeRequest(challenge))
                        stopOaPoll()
                        stopOaQrPoll()
                        oaStart = null
                        applyLogin(resp, "oa_code", "微信用户") {
                            // navigated by caller via loggedIn
                        }
                        return@launch
                    }
                    if (st.status == "expired" || st.status == "consumed" || st.status == "failed") {
                        stopOaPoll()
                        error = when (st.status) {
                            "expired" -> "登录已过期，请重新获取"
                            "consumed" -> "登录请求已使用"
                            else -> "登录失败，请重试"
                        }
                        return@launch
                    }
                } catch (e: Exception) {
                    oaStatus = "error:${ApiClient.httpMessage(e)}"
                }
            }
        }
    }

    fun stopOaQrPoll() {
        oaQrPollJob?.cancel()
        oaQrPollJob = null
    }

    private fun startOaQrPoll(challenge: String, intervalSec: Int) {
        stopOaQrPoll()
        oaQrPollJob = viewModelScope.launch {
            while (true) {
                kotlinx.coroutines.delay((intervalSec.coerceIn(1, 10) * 1000L))
                try {
                    val st = ApiClient.api.oaStatus(challenge)
                    oaStatus = st.status
                    if (st.status == "confirmed") {
                        val resp = ApiClient.api.oaComplete(ChallengeRequest(challenge))
                        stopOaQrPoll()
                        stopOaPoll()
                        oaQr = null
                        oaStart = null
                        applyLogin(resp, "oa_qr", "微信用户") {
                            // navigated by caller via loggedIn
                        }
                        return@launch
                    }
                    if (st.status == "expired" || st.status == "consumed" || st.status == "failed") {
                        stopOaQrPoll()
                        return@launch
                    }
                } catch (e: Exception) {
                    oaStatus = "error:${ApiClient.httpMessage(e)}"
                }
            }
        }
    }

    fun logout(onDone: () -> Unit) {
        stopQrPoll()
        stopOaPoll()
        stopOaQrPoll()
        viewModelScope.launch {
            AppAnalytics.track("logout")
            session?.clear()
            AppAnalytics.setPersonKeyProvider { "" }
            loggedIn = false
            username = null
            albums = emptyList()
            images = emptyList()
            imagesBindingId = null
            imagesBindingKey = null
            unlockMessage = null
            stopUnlockPoll()
            unlockQrUrl = null
            unlockQrLinkUrl = null
            unlockQrBindingId = null
            profile = null
            pointState = null
            privileges = null
            notices = emptyList()
            noticeUnread = 0
            calendar = null
            checkinMessage = null
            error = null
            onDone()
        }
    }

    private fun onApiError(e: Exception): String {
        if (ApiClient.isAuthExpired(e)) {
            viewModelScope.launch {
                session?.clear()
                AppAnalytics.setPersonKeyProvider { "" }
                loggedIn = false
                username = null
                albums = emptyList()
                images = emptyList()
                imagesBindingId = null
                imagesBindingKey = null
            }
            return "登录已过期，请重新登录"
        }
        val message = ApiClient.httpMessage(e)
        if (message.contains("额度") || message.contains("次数") || message.contains("上限") || message.contains("超过")) {
            AppNoticeCenter.trigger(trigger = "quota_exhausted")
        }
        return message
    }

    fun openAlbumByLink(link: String) {
        val text = link.trim()
        if (text.isEmpty()) {
            error = "请输入相册链接或口令"
            return
        }
        viewModelScope.launch {
            openLinkLoading = true
            error = null
            try {
                val resolved = ApiClient.api.resolveLink(ResolveLinkRequest(text))
                AppAnalytics.track("album_open_link", mapOf("binding_id" to resolved.bindingId))
                openLinkBindingId = resolved.bindingId
            } catch (e: Exception) {
                error = ApiClient.httpMessage(e)
            } finally {
                openLinkLoading = false
            }
        }
    }

    fun consumeOpenLink() {
        openLinkBindingId = null
    }

    fun loadAlbums() {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                albums = ApiClient.api.albums().albums
                AppAnalytics.screen("albums")
                AppAnalytics.track("album_list_view", mapOf("count" to albums.size))
            } catch (e: Exception) {
                error = onApiError(e)
            } finally {
                loading = false
            }
        }
    }

    /** 今日签到：连签加成由服务端计算，成功后刷新积分与日历。 */
    fun doCheckin() {
        if (checkinBusy) return
        viewModelScope.launch {
            checkinBusy = true
            try {
                val state = ApiClient.api.checkin(com.shequn.gallery.data.CheckinRequest())
                pointState = state
                checkinMessage = "签到成功 +${state.logs.firstOrNull { it.delta > 0 }?.delta ?: 1} 积分"
                loadCalendar(quiet = true)
                AppAnalytics.track("checkin", mapOf("streak" to state.streak))
            } catch (e: Exception) {
                checkinMessage = ApiClient.httpMessage(e)
            } finally {
                checkinBusy = false
            }
        }
    }

    /** 补签指定日期（用补签卡）。 */
    fun doMakeupCheckin(date: String) {
        if (checkinBusy) return
        viewModelScope.launch {
            checkinBusy = true
            try {
                val state = ApiClient.api.makeupCheckin(com.shequn.gallery.data.MakeupRequest(date))
                pointState = state
                checkinMessage = "补签成功 +${state.logs.firstOrNull { it.delta > 0 }?.delta ?: 1} 积分"
                loadCalendar(quiet = true)
            } catch (e: Exception) {
                checkinMessage = ApiClient.httpMessage(e)
            } finally {
                checkinBusy = false
            }
        }
    }

    fun loadCalendar(quiet: Boolean = false) {
        if (calendarBusy) return
        viewModelScope.launch {
            calendarBusy = true
            if (!quiet) loading = true
            try {
                calendar = ApiClient.api.pointCalendar()
            } catch (_: Exception) {
                if (!quiet) checkinMessage = "日历加载失败，请稍后重试"
            } finally {
                calendarBusy = false
                if (!quiet) loading = false
            }
        }
    }

    fun consumeCheckinMessage() {
        checkinMessage = null
    }

    fun loadDashboard() {
        viewModelScope.launch {
            try {
                profile = ApiClient.api.profile()
            } catch (e: Exception) {
                val msg = onApiError(e)
                if (msg.contains("登录已过期")) error = msg
            }
            try {
                pointState = ApiClient.api.points()
            } catch (_: Exception) {
            }
            try {
                noticeUnread = ApiClient.api.noticeUnread().unread
            } catch (_: Exception) {
            }
            try {
                diyHome = ApiClient.api.page("home").takeIf { !it.components.isNullOrEmpty() }
            } catch (_: Exception) {
                diyHome = null
            }
        }
    }

    fun openDiySubPage(pageKey: String) {
        val raw = pageKey.trim().lowercase()
        if (raw.isEmpty()) return
        // 后端 /api/app/page 会自行加 app_ 前缀；兼容编辑器里带前缀的 page_key。
        val key = raw.removePrefix("app_")
        if (key.isEmpty()) return
        if (diySubPageKey == key && diySubPage != null) return
        viewModelScope.launch {
            diySubPageLoading = true
            try {
                val page = ApiClient.api.page(key)
                if (page.components.isNullOrEmpty()) {
                    diySubPage = null
                    diySubPageKey = null
                } else {
                    diySubPage = page
                    diySubPageKey = key
                }
            } catch (_: Exception) {
                diySubPage = null
                diySubPageKey = null
            } finally {
                diySubPageLoading = false
            }
        }
    }

    fun closeDiySubPage() {
        diySubPage = null
        diySubPageKey = null
    }

    fun loadPrivileges() {
        viewModelScope.launch {
            loading = true
            error = null
            try {
                val resp = ApiClient.api.privileges()
                privileges = resp
                profile = resp.profile ?: profile
                pointState = resp.points ?: pointState
                AppAnalytics.screen("privileges")
            } catch (e: Exception) {
                error = onApiError(e)
            } finally {
                loading = false
            }
        }
    }

    fun loadNotices() {
        viewModelScope.launch {
            noticeLoading = true
            error = null
            try {
                val resp = ApiClient.api.notices(page = 1, pageSize = 50)
                notices = resp.items
                noticeUnread = resp.items.count { !it.read }
                AppAnalytics.screen("notices")
            } catch (e: Exception) {
                error = onApiError(e)
            } finally {
                noticeLoading = false
            }
        }
    }

    fun markNoticeRead(id: Int) {
        val target = notices.firstOrNull { it.id == id } ?: return
        if (target.read) return
        viewModelScope.launch {
            try {
                ApiClient.api.noticeRead(id)
                notices = notices.map { if (it.id == id) it.copy(read = true) else it }
                noticeUnread = notices.count { !it.read }
            } catch (_: Exception) {
            }
        }
    }

    fun markAllNoticesRead() {
        if (noticeUnread <= 0) return
        viewModelScope.launch {
            try {
                ApiClient.api.noticesReadAll()
                notices = notices.map { it.copy(read = true) }
                noticeUnread = 0
            } catch (_: Exception) {
            }
        }
    }

    fun loadImages(
        bindingId: Int,
        page: Int = 1,
        append: Boolean = false,
        type: String = "image",
    ) {
        viewModelScope.launch {
            loading = true
            error = null
            unlockMessage = null
            try {
                val key = "$bindingId:$type"
                if (imagesBindingKey != key) {
                    images = emptyList()
                    imagesPage = 1
                    imagesBindingId = bindingId
                    imagesBindingKey = key
                    mediaType = type
                }
                val resp = ApiClient.api.images(bindingId, page = page, type = type)
                imagesTotal = resp.total
                imagesPage = resp.page
                albumName = resp.albumName ?: albumName
                images = if (append) images + resp.items else resp.items
                if (page == 1) {
                    albumStats = resp.stats ?: emptyMap()
                    validUntil = resp.validUntil
                    cutoffLabel = resp.cutoffLabel
                }
                stopUnlockPoll()
                unlockQrUrl = null
                unlockQrBindingId = null
                if (page == 1) {
                    AppAnalytics.screen("album_detail")
                    AppAnalytics.track(
                        "album_open",
                        mapOf(
                            "binding_id" to bindingId,
                            "album_name" to (resp.albumName ?: ""),
                            "total" to resp.total,
                            "items" to resp.items.size,
                        ),
                    )
                }
                if (append || page > 1) {
                    AppAnalytics.track("image_view", mapOf("binding_id" to bindingId, "page" to page))
                }
            } catch (e: Exception) {
                val msg = onApiError(e)
                if (msg.contains("解锁") || msg.contains("App")) {
                    unlockMessage = msg
                } else {
                    error = msg
                }
            } finally {
                loading = false
            }
        }
    }

    fun requestUnlockQr(bindingId: Int) {
        if (unlockQrLoading) return
        viewModelScope.launch {
            unlockQrLoading = true
            error = null
            try {
                val resp = ApiClient.api.unlockQr(bindingId)
                if (resp.direct == true || resp.unlocked == true) {
                    loadImages(bindingId, page = 1)
                    return@launch
                }
                val path = resp.qrPath
                val url = if (path.isNullOrBlank()) "" else ApiClient.baseUrl().trimEnd('/') + path
                if (url.isBlank()) {
                    error = "暂未配置小程序广告码，请稍后重试"
                    AppNoticeCenter.trigger(trigger = "ad_fail")
                    return@launch
                }
                unlockQrUrl = url
                unlockQrLinkUrl = resp.urlLink?.takeIf { it.isNotBlank() }
                unlockQrBindingId = bindingId
                startUnlockPoll(bindingId)
                AppAnalytics.track("unlock_qr", mapOf("binding_id" to bindingId))
                AppNoticeCenter.trigger(trigger = "unlock_qr")
            } catch (e: Exception) {
                error = onApiError(e)
                AppNoticeCenter.trigger(trigger = "ad_fail")
            } finally {
                unlockQrLoading = false
            }
        }
    }

    fun checkUnlockNow(bindingId: Int) {
        viewModelScope.launch {
            try {
                val status = ApiClient.api.unlockStatus(bindingId)
                if (status.unlocked == true) {
                    stopUnlockPoll()
                    unlockQrUrl = null
                    unlockQrLinkUrl = null
                    unlockQrBindingId = null
                    unlockMessage = null
                    loadImages(bindingId, page = 1)
                    AppAnalytics.track("unlock", mapOf("binding_id" to bindingId, "already" to false))
                    AppNoticeCenter.trigger(trigger = "unlock")
                } else {
                    unlockMessage = "尚未检测到解锁，请在小程序看完广告后点此刷新"
                }
            } catch (e: Exception) {
                error = onApiError(e)
            }
        }
    }

    private fun startUnlockPoll(bindingId: Int) {
        stopUnlockPoll()
        unlockPollJob = viewModelScope.launch {
            repeat(100) {
                delay(3000)
                try {
                    val status = ApiClient.api.unlockStatus(bindingId)
                    if (status.unlocked == true) {
                        stopUnlockPoll()
                        unlockQrUrl = null
                        unlockQrBindingId = null
                        unlockMessage = null
                        loadImages(bindingId, page = 1)
                        AppAnalytics.track("unlock", mapOf("binding_id" to bindingId, "already" to false))
                    AppNoticeCenter.trigger(trigger = "unlock")
                        return@launch
                    }
                } catch (_: Exception) {
                }
            }
        }
    }

    private fun stopUnlockPoll() {
        unlockPollJob?.cancel()
        unlockPollJob = null
    }

    fun imagesFor(bindingId: Int): List<ImageItem> {
        return if (imagesBindingId == bindingId) images else emptyList()
    }
}
