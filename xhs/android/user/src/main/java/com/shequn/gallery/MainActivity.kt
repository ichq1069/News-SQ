package com.shequn.gallery

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import coil.compose.AsyncImage
import com.shequn.gallery.data.AppNoticeCenter
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.shequn.gallery.data.ApiClient
import com.shequn.gallery.data.AppAnalytics
import com.shequn.gallery.data.SessionStore
import com.shequn.gallery.ui.AlbumDetailScreen
import com.shequn.gallery.ui.AlbumListScreen
import com.shequn.gallery.ui.GalleryUpdateDialog
import com.shequn.gallery.ui.GalleryViewModel
import com.shequn.gallery.ui.ImageViewerScreen
import com.shequn.gallery.ui.LoginScreen
import com.shequn.gallery.ui.MainTabs
import com.shequn.gallery.ui.NoticesScreen
import com.shequn.gallery.ui.PrivilegesScreen

private val LightColors = lightColorScheme(
    primary = Color(0xFFD0453A),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFF7DFDA),
    onPrimaryContainer = Color(0xFF7A1F16),
    secondary = Color(0xFF17171A),
    onSecondary = Color.White,
    background = Color(0xFFF7F5F0),
    onBackground = Color(0xFF17171A),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF17171A),
    surfaceVariant = Color(0xFFEFEBE2),
    onSurfaceVariant = Color(0xFF8A857C),
    outline = Color(0xFFE2DDD3),
    error = Color(0xFFC0392B),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFFE06255),
    onPrimary = Color.White,
    primaryContainer = Color(0xFF3A1D19),
    onPrimaryContainer = Color(0xFFFFD9D3),
    secondary = Color(0xFFF2EFE6),
    onSecondary = Color(0xFF17171A),
    background = Color(0xFF0E0E10),
    onBackground = Color(0xFFF2EFE6),
    surface = Color(0xFF17171A),
    onSurface = Color(0xFFF2EFE6),
    surfaceVariant = Color(0xFF222225),
    onSurfaceVariant = Color(0xFF8C8A84),
    outline = Color(0xFF2A2A2E),
    error = Color(0xFFE06255),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        ApiClient.bindSession(applicationContext)
        AppNoticeCenter.init(applicationContext)
        AppNoticeCenter.loadSplash()
        val session = (application as UserApp).session
        AppAnalytics.track("app_foreground")
        setContent {
            val dark = isSystemInDarkTheme()
            MaterialTheme(colorScheme = if (dark) DarkColors else LightColors) {
                GalleryRoot(session = session)
                GalleryUpdateDialog()
            }
        }
    }

    override fun onStart() {
        super.onStart()
        AppAnalytics.track("app_foreground")
        AppNoticeCenter.trigger(trigger = "app_foreground")
    }

    override fun onStop() {
        AppAnalytics.track("app_background")
        super.onStop()
    }
}

@Composable
fun GalleryRoot(
    session: SessionStore,
    viewModel: GalleryViewModel = viewModel(),
) {
    val nav = rememberNavController()
    var ready by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        viewModel.bindSession(session)
        viewModel.bootstrap()
        ready = true
    }

    if (!ready) return

    val loggedIn = viewModel.loggedIn
    val context = LocalContext.current
    val splashUrl by AppNoticeCenter.splashUrl.collectAsState()
    val splashSeconds by AppNoticeCenter.splashSeconds.collectAsState()
    var splashFinished by remember { mutableStateOf(false) }
    LaunchedEffect(splashUrl) {
        val current = splashUrl
        if (current != null) {
            if (current.isNotBlank()) kotlinx.coroutines.delay(splashSeconds * 1000L)
            splashFinished = true
        }
    }
    LaunchedEffect(loggedIn) {
        if (loggedIn) {
            AppNoticeCenter.trigger(trigger = "app_launch")
            AppNoticeCenter.trigger(page = "home")
        }
    }
    val notice by AppNoticeCenter.notice.collectAsState()
    notice?.let { item ->
        AlertDialog(
            onDismissRequest = { AppNoticeCenter.dismiss() },
            title = { Text(item.title) },
            text = {
                Column {
                    if (item.imageUrl.isNotBlank()) {
                        AsyncImage(
                            model = item.imageUrl,
                            contentDescription = null,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(max = 260.dp)
                                .padding(bottom = 8.dp),
                        )
                    }
                    if (item.body.isNotBlank()) Text(item.body)
                }
            },
            confirmButton = {
                if (item.actionLabel.isNotBlank() && item.actionUrl.isNotBlank()) {
                    TextButton(onClick = {
                        runCatching {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(item.actionUrl)))
                        }
                        AppNoticeCenter.dismiss()
                    }) { Text(item.actionLabel) }
                } else {
                    TextButton(onClick = { AppNoticeCenter.dismiss() }) { Text("知道了") }
                }
            },
            dismissButton = {
                if (item.actionLabel.isNotBlank() && item.actionUrl.isNotBlank()) {
                    TextButton(onClick = { AppNoticeCenter.dismiss() }) { Text("关闭") }
                }
            },
        )
    }

    Box(modifier = Modifier.fillMaxSize()) {
    NavHost(
        navController = nav,
        startDestination = if (loggedIn) "main" else "login",
    ) {
        composable("login") {
            val navigateAlbums: () -> Unit = {
                nav.navigate("main") {
                    popUpTo("login") { inclusive = true }
                }
            }
            LoginScreen(
                onLogin = { user, pass -> viewModel.login(user, pass, navigateAlbums) },
                error = viewModel.error,
                loading = viewModel.loading,
                method = viewModel.loginMethod,
                onMethodChange = { viewModel.chooseLoginMethod(it) },
                qrStart = viewModel.qrStart,
                qrStatus = viewModel.qrStatus,
                onStartQrcode = { viewModel.startQrcodeLogin() },
                onRefreshQrcode = { viewModel.refreshQrcode() },
                oaStart = viewModel.oaStart,
                oaStatus = viewModel.oaStatus,
                oaQr = viewModel.oaQr,
                onStartOa = { viewModel.startOaLogin() },
                onRefreshOa = { viewModel.startOaLogin() },
                onStartOaQr = { viewModel.startOaQrLogin() },
                onScanInput = { raw -> viewModel.completeQrcodeScanned(raw, navigateAlbums) },
            )
            LaunchedEffect(viewModel.loggedIn) {
                if (viewModel.loggedIn) navigateAlbums()
            }
            LaunchedEffect(viewModel.qrStatus) {
                if (viewModel.qrStatus == "confirmed" && viewModel.loggedIn) navigateAlbums()
            }
            LaunchedEffect(viewModel.oaStatus) {
                if (viewModel.oaStatus == "confirmed" && viewModel.loggedIn) navigateAlbums()
            }
        }
        composable("main") {
            if (!viewModel.loggedIn) {
                LaunchedEffect(Unit) { nav.navigate("login") { popUpTo(0) } }
            }
            MainTabs(
                viewModel = viewModel,
                onOpenAlbum = { id -> nav.navigate("album/$id") },
                onOpenLink = { link -> viewModel.openAlbumByLink(link) },
                onOpenPrivileges = { nav.navigate("privileges") },
                onOpenNotices = { nav.navigate("notices") },
                onLogout = {
                    viewModel.logout {
                        nav.navigate("login") { popUpTo(0) }
                    }
                },
            )
            LaunchedEffect(viewModel.openLinkBindingId) {
                val id = viewModel.openLinkBindingId
                if (id != null) {
                    nav.navigate("album/$id")
                    viewModel.consumeOpenLink()
                }
            }
        }
        composable("privileges") {
            PrivilegesScreen(
                profile = viewModel.profile,
                points = viewModel.pointState,
                loading = viewModel.loading,
                error = viewModel.error,
                onBack = { nav.popBackStack() },
                onRefresh = { viewModel.loadPrivileges() },
            )
        }
        composable("notices") {
            NoticesScreen(
                notices = viewModel.notices,
                unread = viewModel.noticeUnread,
                loading = viewModel.noticeLoading,
                error = viewModel.error,
                onBack = { nav.popBackStack() },
                onRefresh = { viewModel.loadNotices() },
                onOpen = { notice ->
                    viewModel.markNoticeRead(notice.id)
                    if (notice.actionType == "privileges" || notice.actionType == "item") {
                        nav.navigate("privileges")
                    }
                },
                onReadAll = { viewModel.markAllNoticesRead() },
            )
        }
        composable(
            "album/{bindingId}",
            arguments = listOf(navArgument("bindingId") { type = NavType.IntType }),
        ) { entry ->
            val id = entry.arguments?.getInt("bindingId") ?: return@composable
            AlbumDetailScreen(
                bindingId = id,
                viewModel = viewModel,
                onBack = { nav.popBackStack() },
                onOpenImage = { index -> nav.navigate("viewer/$id/$index") },
            )
        }
        composable(
            "viewer/{bindingId}/{index}",
            arguments = listOf(
                navArgument("bindingId") { type = NavType.IntType },
                navArgument("index") { type = NavType.IntType },
            ),
        ) { entry ->
            val id = entry.arguments?.getInt("bindingId") ?: return@composable
            val index = entry.arguments?.getInt("index") ?: 0
            ImageViewerScreen(
                bindingId = id,
                startIndex = index,
                viewModel = viewModel,
                onBack = { nav.popBackStack() },
            )
        }
    }
    val currentSplash = splashUrl
    if (!splashFinished && !currentSplash.isNullOrBlank()) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black),
        ) {
            AsyncImage(
                model = currentSplash,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
    }
    }
}
