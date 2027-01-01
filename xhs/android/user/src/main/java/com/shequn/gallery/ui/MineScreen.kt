package com.shequn.gallery.ui

import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.CardGiftcard
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.shequn.gallery.data.PointState
import com.shequn.gallery.data.UserProfile

@Composable
fun MineScreen(
    profile: UserProfile?,
    points: PointState?,
    noticeUnread: Int,
    versionName: String = "",
    versionCode: Int = 0,
    onRefresh: () -> Unit,
    onOpenPrivileges: () -> Unit,
    onOpenNotices: () -> Unit,
    onCheckUpdate: () -> Unit = {},
    onLogout: () -> Unit,
    calendar: com.shequn.gallery.data.PointCalendar? = null,
    checkinBusy: Boolean = false,
    checkinMessage: String? = null,
    onCheckin: () -> Unit = {},
    onMakeup: (String) -> Unit = {},
    onLoadCalendar: () -> Unit = {},
    onConsumeCheckinMessage: () -> Unit = {},
) {
    LaunchedEffect(Unit) {
        onRefresh()
        onLoadCalendar()
    }
    val context = LocalContext.current
    LaunchedEffect(checkinMessage) {
        if (!checkinMessage.isNullOrBlank()) {
            android.widget.Toast.makeText(context, checkinMessage, android.widget.Toast.LENGTH_SHORT).show()
            onConsumeCheckinMessage()
        }
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(20.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(18.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                AvatarCircle(
                    url = profile?.avatarUrl,
                    size = 60,
                    frameUrl = profile?.avatarFrame?.imageUrl,
                )
                Column(modifier = Modifier.weight(1f).padding(start = 14.dp)) {
                    Text(
                        profile?.nickname?.takeIf { it.isNotBlank() } ?: "相册用户",
                        fontFamily = FontFamily.Serif,
                        fontSize = 22.sp,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onBackground,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.height(3.dp))
                    Text(
                        if (profile?.uid?.isNotBlank() == true) "ID ${profile.uid}" else "欢迎回来",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    val frameName = profile?.avatarFrame?.name
                    if (!frameName.isNullOrBlank()) {
                        Spacer(Modifier.height(4.dp))
                        Text(
                            "头像框 · $frameName",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                }
            }
        }

        item {
            CheckinCard(
                points = points,
                calendar = calendar,
                busy = checkinBusy,
                onCheckin = onCheckin,
                onMakeup = onMakeup,
            )
        }

        item {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(vertical = 14.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        (points?.balance ?: 0).toString(),
                        fontFamily = FontFamily.Monospace,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Text("积分", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(vertical = 14.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        (profile?.medalCount ?: 0).toString(),
                        fontFamily = FontFamily.Monospace,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Text("勋章", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(16.dp))
                        .background(MaterialTheme.colorScheme.surface)
                        .padding(vertical = 14.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        (points?.makeupCards ?: 0).toString(),
                        fontFamily = FontFamily.Monospace,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onBackground,
                    )
                    Text("补签卡", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surface),
            ) {
                MineRow(
                    title = "我的权益",
                    icon = { Icon(Icons.Filled.CardGiftcard, null, tint = MaterialTheme.colorScheme.primary) },
                    onClick = onOpenPrivileges,
                )
                Divider()
                MineRow(
                    title = "在线阅读",
                    icon = { Icon(Icons.Filled.MenuBook, null, tint = MaterialTheme.colorScheme.primary) },
                    onClick = {
                        context.startActivity(Intent(context, ReaderActivity::class.java))
                    },
                )
                Divider()
                MineRow(
                    title = "消息中心",
                    badge = noticeUnread,
                    icon = { Icon(Icons.Filled.Notifications, null, tint = MaterialTheme.colorScheme.primary) },
                    onClick = onOpenNotices,
                )
            }
        }

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(MaterialTheme.colorScheme.surface),
            ) {
                MineRow(
                    title = "退出登录",
                    icon = { Icon(Icons.AutoMirrored.Filled.Logout, null, tint = MaterialTheme.colorScheme.error) },
                    titleColor = MaterialTheme.colorScheme.error,
                    showChevron = false,
                    onClick = onLogout,
                )
            }
        }

        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 10.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                TextButton(onClick = onCheckUpdate) {
                    Icon(
                        Icons.Filled.Refresh,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(Modifier.size(6.dp))
                    Text("检查更新")
                }
                Text(
                    "版本 $versionName ($versionCode)",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun MineRow(
    title: String,
    icon: @Composable () -> Unit,
    badge: Int = 0,
    titleColor: androidx.compose.ui.graphics.Color = MaterialTheme.colorScheme.onBackground,
    showChevron: Boolean = true,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 15.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        icon()
        Spacer(Modifier.size(12.dp))
        Text(
            title,
            style = MaterialTheme.typography.bodyLarge,
            color = titleColor,
            modifier = Modifier.weight(1f),
        )
        if (badge > 0) {
            Box(
                modifier = Modifier
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.error)
                    .padding(horizontal = 6.dp, vertical = 1.dp),
            ) {
                Text(
                    if (badge > 99) "99+" else badge.toString(),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onError,
                )
            }
        }
        if (showChevron) {
            Icon(
                Icons.Filled.ChevronRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(18.dp),
            )
        }
    }
}

@Composable
private fun Divider() {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 46.dp)
            .height(1.dp)
            .background(MaterialTheme.colorScheme.outline),
    )
}

@Composable
private fun CheckinCard(
    points: PointState?,
    calendar: com.shequn.gallery.data.PointCalendar?,
    busy: Boolean,
    onCheckin: () -> Unit,
    onMakeup: (String) -> Unit,
) {
    val todayChecked = points?.todayChecked ?: calendar?.todayChecked ?: false
    val streak = points?.streak ?: calendar?.streak ?: 0
    val makeupCards = points?.makeupCards ?: calendar?.makeupCards ?: 0
    // 最近一个可补签日（服务端 makeup_dates 倒序第一个）
    val makeupDate = calendar?.makeupDates?.firstOrNull()?.date.orEmpty()

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    if (todayChecked) "今日已签到" else "今日还没签到",
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 16.sp,
                )
                Text(
                    buildString {
                        append("连签 $streak 天")
                        if (makeupCards > 0) append(" · 补签卡 $makeupCards 张")
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Button(
                onClick = onCheckin,
                enabled = !busy && !todayChecked,
            ) {
                Text(if (busy) "签到中…" else if (todayChecked) "已签到" else "签到")
            }
        }
        // 可补签时给一行快捷补签入口；无日历数据时点一下加载
        if (!todayChecked && makeupDate.isNotBlank() && makeupCards > 0) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "漏签 $makeupDate 可补",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f),
                )
                TextButton(onClick = { onMakeup(makeupDate) }, enabled = !busy) {
                    Text(if (busy) "处理中…" else "补签")
                }
            }
        }
    }
}
