package com.shequn.quicksave.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shequn.quicksave.AppContainer
import com.shequn.quicksave.data.AppUpdater
import com.shequn.quicksave.data.FeaturePermissionAuditor
import com.shequn.quicksave.data.SessionState
import com.shequn.quicksave.data.isSupportedShareLink
import com.shequn.quicksave.ui.QuickLaunchBus
import com.shequn.quicksave.ui.admin.ManagementRoute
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
import com.shequn.quicksave.ui.theme.AccentMint
import com.shequn.quicksave.ui.theme.Ink
import com.shequn.quicksave.ui.theme.Line
import com.shequn.quicksave.ui.theme.Panel
import com.shequn.quicksave.ui.theme.PrimaryBlue
import com.shequn.quicksave.ui.theme.TextMuted
import com.shequn.quicksave.ui.theme.TextPrimary
import com.shequn.quicksave.ui.wechat.WechatDraftRoute
import kotlinx.coroutines.delay

/** 方向 A「墙即世界」主壳：四 Tab 路由与经典一致，二级页复用旧 Composable。 */
@Composable
fun MainShellNext(container: AppContainer, session: SessionState.LoggedIn) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val route = backStackEntry?.destination?.route
    val isAdmin = session.user.role == "admin"
    val tabs = remember(isAdmin) { nextTabsFor(isAdmin) }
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
        if (clipboardTick > 0 && clipboardTick % 15 == 0) {
            FeaturePermissionAuditor.runCheck(context)
        }
        delay(450)
        if (!lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return@LaunchedEffect
        val clip = runCatching { clipboard.getText()?.text }.getOrNull().orEmpty().trim()
        if (clip.isBlank()) return@LaunchedEffect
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
        lastClipboard = shareLaunch
        if (route != "quick") {
            navController.navigate("quick") { launchSingleTop = true }
        }
    }

    Scaffold(
        containerColor = Ink,
        bottomBar = {
            if (showBottomBar) {
                NextTabBar(
                    tabs = tabs,
                    route = route,
                    onSelect = { tab ->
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
                )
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

private data class NextTabItem(
    val route: String,
    val mark: String,
    val label: String,
)

private val nextBaseTabs = listOf(
    NextTabItem("quick", "存", "速存"),
    NextTabItem("queue", "任", "任务"),
    NextTabItem("library", "库", "内容库"),
    NextTabItem("profile", "我", "我的"),
)

private val nextStatsTab = NextTabItem("stats", "管", "管理")

private fun nextTabsFor(isAdmin: Boolean): List<NextTabItem> =
    if (isAdmin) nextBaseTabs.dropLast(1) + nextStatsTab + nextBaseTabs.last() else nextBaseTabs

@Composable
private fun NextTabBar(
    tabs: List<NextTabItem>,
    route: String?,
    onSelect: (NextTabItem) -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(Color(0xFF080E18))
            .border(1.dp, Line, RoundedCornerShape(topStart = 0.dp, topEnd = 0.dp)),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(1.dp)
                .background(
                    Brush.horizontalGradient(
                        listOf(Color.Transparent, PrimaryBlue.copy(alpha = 0.35f), Color.Transparent),
                    ),
                ),
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            tabs.forEach { tab ->
                val selected = route == tab.route
                Column(
                    modifier = Modifier
                        .clip(RoundedCornerShape(14.dp))
                        .background(
                            if (selected) PrimaryBlue.copy(alpha = 0.12f) else Color.Transparent,
                        )
                        .clickable { onSelect(tab) }
                        .padding(horizontal = 14.dp, vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(26.dp)
                            .clip(CircleShape)
                            .background(
                                if (selected) AccentMint.copy(alpha = 0.16f) else Panel,
                            )
                            .border(
                                width = 1.dp,
                                color = if (selected) AccentMint.copy(alpha = 0.45f) else Line,
                                shape = CircleShape,
                            ),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = tab.mark,
                            style = MaterialTheme.typography.labelSmall,
                            color = if (selected) AccentMint else TextMuted,
                        )
                    }
                    Text(
                        text = tab.label,
                        style = MaterialTheme.typography.labelSmall,
                        color = if (selected) TextPrimary else TextMuted,
                        textAlign = TextAlign.Center,
                    )
                }
            }
        }
    }
}
