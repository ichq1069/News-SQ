package com.shequn.gallery

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.lifecycle.viewmodel.compose.viewModel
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
import com.shequn.gallery.ui.ImageViewerScreen
import com.shequn.gallery.ui.LoginScreen
import com.shequn.gallery.ui.GalleryUpdateDialog
import com.shequn.gallery.ui.GalleryViewModel

private val LightColors = lightColorScheme(
    primary = androidx.compose.ui.graphics.Color(0xFF72B6FF),
    secondary = androidx.compose.ui.graphics.Color(0xFF5FE3C0),
    background = androidx.compose.ui.graphics.Color(0xFFF5F7FB),
    surface = androidx.compose.ui.graphics.Color(0xFFFFFFFF),
)

private val DarkColors = darkColorScheme(
    primary = androidx.compose.ui.graphics.Color(0xFF72B6FF),
    secondary = androidx.compose.ui.graphics.Color(0xFF5FE3C0),
    background = androidx.compose.ui.graphics.Color(0xFF0E1A2B),
    surface = androidx.compose.ui.graphics.Color(0xFF141F31),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        ApiClient.bindSession(applicationContext)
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
    NavHost(
        navController = nav,
        startDestination = if (loggedIn) "albums" else "login",
    ) {
        composable("login") {
            val navigateAlbums: () -> Unit = {
                nav.navigate("albums") {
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
                onStartOa = { viewModel.startOaLogin() },
                onRefreshOa = { viewModel.startOaLogin() },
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
        composable("albums") {
            if (!viewModel.loggedIn) {
                LaunchedEffect(Unit) { nav.navigate("login") { popUpTo(0) } }
            }
            AlbumListScreen(
                albums = viewModel.albums,
                loading = viewModel.loading,
                error = viewModel.error,
                username = viewModel.username,
                onRefresh = { viewModel.loadAlbums() },
                onOpen = { id -> nav.navigate("album/$id") },
                onLogout = {
                    viewModel.logout {
                        nav.navigate("login") { popUpTo(0) }
                    }
                },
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
}
