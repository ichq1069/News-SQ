package com.shequn.gallery.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.Modifier
import com.shequn.gallery.BuildConfig
import com.shequn.gallery.data.AppUpdater

@Composable
fun MainTabs(
    viewModel: GalleryViewModel,
    onOpenAlbum: (Int) -> Unit,
    onOpenLink: (String) -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    onLogout: () -> Unit,
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    var tab by rememberSaveable { mutableIntStateOf(0) }
    androidx.compose.runtime.LaunchedEffect(tab) {
        when (tab) {
            0 -> com.shequn.gallery.data.AppNoticeCenter.trigger(page = "home")
            1 -> {
                com.shequn.gallery.data.AppNoticeCenter.trigger(page = "album_list")
                com.shequn.gallery.data.AppNoticeCenter.trigger(trigger = "album_list_view")
            }
            else -> com.shequn.gallery.data.AppNoticeCenter.trigger(page = "mine")
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Box(modifier = Modifier.weight(1f)) {
            if (viewModel.diySubPage != null) {
                DiySubPageScreen(
                    page = viewModel.diySubPage!!,
                    profile = viewModel.profile,
                    albums = viewModel.albums,
                    onBack = { viewModel.closeDiySubPage() },
                    onOpenAlbum = onOpenAlbum,
                    onOpenPrivileges = onOpenPrivileges,
                    onOpenNotices = onOpenNotices,
                    onOpenPage = { viewModel.openDiySubPage(it) },
                )
                return@Box
            }
            when (tab) {
                0 -> HomeScreen(
                    profile = viewModel.profile,
                    points = viewModel.pointState,
                    noticeUnread = viewModel.noticeUnread,
                    albums = viewModel.albums,
                    loading = viewModel.loading,
                    onRefresh = {
                        viewModel.loadAlbums()
                        viewModel.loadDashboard()
                    },
                    onOpenAlbum = onOpenAlbum,
                    onOpenPrivileges = onOpenPrivileges,
                    onOpenNotices = onOpenNotices,
                    diyHome = viewModel.diyHome,
                    onOpenPage = { viewModel.openDiySubPage(it) },
                )
                1 -> AlbumListScreen(
                    albums = viewModel.albums,
                    loading = viewModel.loading,
                    error = viewModel.error,
                    username = viewModel.username,
                    onRefresh = { viewModel.loadAlbums() },
                    onOpen = onOpenAlbum,
                    onOpenLink = onOpenLink,
                    openLinkLoading = viewModel.openLinkLoading,
                    onLogout = onLogout,
                )
                else -> MineScreen(
                    profile = viewModel.profile,
                    points = viewModel.pointState,
                    noticeUnread = viewModel.noticeUnread,
                    versionName = BuildConfig.VERSION_NAME,
                    versionCode = BuildConfig.VERSION_CODE,
                    onRefresh = { viewModel.loadDashboard() },
                    onOpenPrivileges = onOpenPrivileges,
                    onOpenNotices = onOpenNotices,
                    onCheckUpdate = { AppUpdater.check(context, manual = true) },
                    onLogout = onLogout,
                )
            }
        }
        NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
            NavigationBarItem(
                selected = tab == 0,
                onClick = { tab = 0 },
                icon = { Icon(Icons.Filled.Home, contentDescription = "首页") },
                label = { Text("首页") },
                colors = barColors(),
            )
            NavigationBarItem(
                selected = tab == 1,
                onClick = { tab = 1 },
                icon = { Icon(Icons.Filled.PhotoLibrary, contentDescription = "相册") },
                label = { Text("相册") },
                colors = barColors(),
            )
            NavigationBarItem(
                selected = tab == 2,
                onClick = { tab = 2 },
                icon = { Icon(Icons.Filled.Person, contentDescription = "我的") },
                label = { Text("我的") },
                colors = barColors(),
            )
        }
    }
}

@Composable
private fun barColors() = NavigationBarItemDefaults.colors(
    selectedIconColor = MaterialTheme.colorScheme.primary,
    selectedTextColor = MaterialTheme.colorScheme.primary,
    indicatorColor = MaterialTheme.colorScheme.primaryContainer,
    unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
    unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
)
