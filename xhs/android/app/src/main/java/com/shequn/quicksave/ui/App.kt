package com.shequn.quicksave.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.AppUpdater
import com.shequn.quicksave.data.FeaturePermissionAuditor
import com.shequn.quicksave.data.SessionState
import com.shequn.quicksave.data.UiVersion
import com.shequn.quicksave.data.isSupportedShareLink
import com.shequn.quicksave.ui.QuickLaunchBus
import com.shequn.quicksave.ui.components.AppBackground
import com.shequn.quicksave.ui.components.LogoMark
import com.shequn.quicksave.ui.components.UpdateDialog
import com.shequn.quicksave.ui.library.ImageWallRoute
import com.shequn.quicksave.ui.library.LibraryRoute
import com.shequn.quicksave.ui.library.NoteDetailRoute
import com.shequn.quicksave.ui.library.PrivateVaultRoute
import com.shequn.quicksave.ui.library.QuickProcessRoute
import com.shequn.quicksave.ui.library.TidyRoute
import com.shequn.quicksave.ui.quick.QuickSaveRoute
import com.shequn.quicksave.ui.queue.JobDetailRoute
import com.shequn.quicksave.ui.queue.QueueRoute
import com.shequn.quicksave.ui.settings.ConfigRoute
import com.shequn.quicksave.ui.settings.ProfileRoute
import com.shequn.quicksave.ui.admin.ManagementRoute
import com.shequn.quicksave.ui.wechat.WechatDraftRoute
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Ink
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import kotlinx.coroutines.delay

private data class TabItem(
    val route: String,
    val mark: String,
    val label: String,
)

private val baseTabs = listOf(
    TabItem("quick", "存", "链接速存"),
    TabItem("queue", "任", "任务"),
    TabItem("library", "库", "内容库"),
    TabItem("profile", "我", "我的"),
)

private val statsTab = TabItem("stats", "管", "管理")

private fun tabsFor(isAdmin: Boolean): List<TabItem> =
    if (isAdmin) baseTabs.dropLast(1) + statsTab + baseTabs.last() else baseTabs

@Composable
fun QuickSaveApp(container: AppContainer) {
    val sessionState by container.session.state.collectAsStateWithLifecycle()
    when (val state = sessionState) {
        is SessionState.Restoring -> SplashScreen()
        is SessionState.LoggedOut -> LoginRoute(container)
        is SessionState.LoggedIn -> {
            val uiVersion = remember(container) { container.uiVersionStore.read() }
            if (uiVersion == UiVersion.NEXT) {
                MainShellNext(container, state)
            } else {
                MainShell(container, state)
            }
        }
    }
}

@Composable
private fun SplashScreen() {
    AppBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            LogoMark(64)
            Text(
                text = "社群速存",
                style = MaterialTheme.typography.headlineMedium,
                color = TextPrimary,
                modifier = Modifier.padding(top = 18.dp),
            )
            Text(
                text = "链接入库，随时取用",
                style = MaterialTheme.typography.bodyMedium,
                color = TextMuted,
                modifier = Modifier.padding(top = 6.dp),
            )
            CircularProgressIndicator(
                modifier = Modifier
                    .padding(top = 30.dp)
                    .size(24.dp),
                color = PrimaryBlue,
                strokeWidth = 2.5.dp,
            )
        }
    }
}

@Composable
private fun MainShell(container: AppContainer, session: SessionState.LoggedIn) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val route = backStackEntry?.destination?.route
    val isAdmin = session.user.role == "admin"
    val tabs = remember(isAdmin) { tabsFor(isAdmin) }
    val showBottomBar = tabs.any { it.route == route }
    val floatingLaunch by QuickLaunchBus.floating.collectAsStateWithLifecycle()
    val shareLaunch by QuickLaunchBus.share.collectAsStateWithLifecycle()
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var clipboardTick by remember { mutableIntStateOf(0) }
    var lastClipboard by rememberSaveable { mutableStateOf("") }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) clipboardTick += 1
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    LaunchedEffect(Unit) {
        while (true) {
            delay(2000)
            if (lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                clipboardTick += 1
            }
        }
    }

    LaunchedEffect(clipboardTick) {
        // 回前台后周期核实已开启功能的权限，防止被系统静默收回后无人知晓
        if (clipboardTick > 0 && clipboardTick % 15 == 0) {
            FeaturePermissionAuditor.runCheck(context)
        }
        delay(450)
        if (!lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return@LaunchedEffect
        val clip = runCatching { clipboard.getText()?.text }.getOrNull().orEmpty().trim()
        if (clip.isBlank()) return@LaunchedEffect
        // 仅识别受支持平台的分享链接，避免任意 http 链接触发速存弹窗
        if (!isSupportedShareLink(clip)) return@LaunchedEffect
        if (clip == lastClipboard) return@LaunchedEffect
        lastClipboard = clip
        QuickLaunchBus.notifyClipboard(clip)
        if (route != "quick") {
            navController.navigate("quick") { launchSingleTop = true }
        }
    }

    LaunchedEffect(Unit) {
        AppUpdater.check(context)
        FeaturePermissionAuditor.runCheck(context)
    }

    LaunchedEffect(floatingLaunch) {
        if (floatingLaunch > 0 && route != "quick") {
            navController.navigate("quick") { launchSingleTop = true }
        }
    }

    LaunchedEffect(shareLaunch) {
        if (shareLaunch.isBlank()) return@LaunchedEffect
        // 分享进来的文本不再当作剪贴板提示重复弹窗
        lastClipboard = shareLaunch
        if (route != "quick") {
            navController.navigate("quick") { launchSingleTop = true }
        }
    }

    Scaffold(
        containerColor = Ink,
        bottomBar = {
            if (showBottomBar) {
                NavigationBar(
                    containerColor = Color(0xFF0C1421),
                    tonalElevation = 0.dp,
                ) {
                    tabs.forEach { tab ->
                        val selected = route == tab.route
                        NavigationBarItem(
                            selected = selected,
                            onClick = {
                                if (route == "quick" && tab.route == "quick") {
                                    QuickLaunchBus.requestScan()
                                } else {
                                    navController.navigate(tab.route) {
                                        popUpTo(navController.graph.findStartDestination().id) {
                                            saveState = true
                                        }
                                        launchSingleTop = true
                                        restoreState = true
                                    }
                                }
                            },
                            icon = {
                                Box(
                                    modifier = Modifier
                                        .size(28.dp)
                                        .clip(CircleShape)
                                        .background(
                                            if (selected) PrimaryBlue.copy(alpha = 0.18f) else Color.Transparent,
                                        ),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(
                                        text = tab.mark,
                                        style = MaterialTheme.typography.labelLarge,
                                        color = if (selected) AccentMint else TextMuted,
                                    )
                                }
                            },
                            label = {
                                Text(
                                    text = tab.label,
                                    style = MaterialTheme.typography.labelSmall,
                                )
                            },
                            colors = NavigationBarItemDefaults.colors(
                                selectedTextColor = TextPrimary,
                                unselectedTextColor = TextMuted,
                                indicatorColor = Color.Transparent,
                            ),
                        )
                    }
                }
            }
        },
    ) { padding ->
        NavHost(
            navController = navController,
            startDestination = "quick",
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            composable("quick") {
                QuickSaveRoute(
                    container = container,
                    onOpenQueue = { navController.navigate("queue") },
                    onOpenJob = { platform, jobId -> navController.navigate("job/$platform/$jobId") },
                )
            }
            composable("queue") {
                QueueRoute(
                    container = container,
                    onOpenJob = { platform, jobId -> navController.navigate("job/$platform/$jobId") },
                    onOpenNote = { noteId -> navController.navigate("note/$noteId") },
                )
            }
            composable(
                route = "job/{platform}/{jobId}",
                arguments = listOf(
                    navArgument("platform") { type = NavType.StringType },
                    navArgument("jobId") { type = NavType.LongType },
                ),
            ) { entry ->
                val platform = entry.arguments?.getString("platform").orEmpty()
                val jobId = entry.arguments?.getLong("jobId") ?: 0L
                JobDetailRoute(
                    container = container,
                    platform = platform,
                    jobId = jobId,
                    onBack = { navController.popBackStack() },
                    onOpenNote = { noteId -> navController.navigate("note/$noteId") },
                )
            }
            composable("library") {
                LibraryRoute(
                    container = container,
                    onOpenNote = { noteId -> navController.navigate("note/$noteId") },
                    onOpenWall = { navController.navigate("wall") },
                    onOpenVault = { navController.navigate("vault") },
                )
            }
            composable("wall") {
                ImageWallRoute(
                    container = container,
                    onBack = { navController.popBackStack() },
                    onOpenNote = { noteId -> navController.navigate("note/$noteId") },
                    onOpenProcess = { noteId -> navController.navigate("process/$noteId") },
                    onOpenTidy = { navController.navigate("tidy") },
                )
            }
            composable("vault") {
                PrivateVaultRoute(
                    container = container,
                    onBack = { navController.popBackStack() },
                    onOpenNote = { noteId -> navController.navigate("note/$noteId") },
                )
            }
            if (isAdmin) {
                composable("stats") {
                    ManagementRoute(container = container)
                }
            }
            composable("profile") {
                ProfileRoute(
                    container = container,
                    user = session.user,
                    onOpenConfig = { navController.navigate("config") },
                    onOpenWechatDraft = { navController.navigate("wechat-drafts") },
                )
            }
            composable("wechat-drafts") {
                WechatDraftRoute(container, onBack = { navController.popBackStack() })
            }
            composable("config") {
                ConfigRoute(container, onBack = { navController.popBackStack() })
            }
            composable("tidy") {
                TidyRoute(
                    container = container,
                    onBack = { navController.popBackStack() },
                )
            }
            composable(
                route = "process/{noteId}",
                arguments = listOf(navArgument("noteId") { type = NavType.LongType }),
            ) { entry ->
                val noteId = entry.arguments?.getLong("noteId") ?: 0L
                QuickProcessRoute(
                    container = container,
                    noteId = noteId,
                    onBack = { navController.popBackStack() },
                )
            }
            composable(
                route = "note/{noteId}",
                arguments = listOf(navArgument("noteId") { type = NavType.LongType }),
            ) { entry ->
                val noteId = entry.arguments?.getLong("noteId") ?: 0L
                NoteDetailRoute(
                    container = container,
                    noteId = noteId,
                    isAdmin = isAdmin,
                    onBack = { navController.popBackStack() },
                    onOpenProcess = { navController.navigate("process/$noteId") },
                )
            }
        }
    }
    UpdateDialog()
}

@Composable
private fun BrandFooter() {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.Center,
    ) {
        Text(
            text = "SQ · 社群运营工作台",
            style = MaterialTheme.typography.labelSmall,
            color = TextMuted,
            textAlign = TextAlign.Center,
        )
    }
}
