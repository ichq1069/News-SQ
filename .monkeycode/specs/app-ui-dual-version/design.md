# APP 双界面版本切换（经典 / 新版 A）

Feature Name: app-ui-dual-version  
Updated: 2026-11-22

## Description

在保留现网旧版 Compose UI 的前提下，落地方向 A「墙即世界」主壳与四 Tab 关键屏，并提供本机「界面版本」开关：设置内切换经典/新版，全员默认经典，偏好持久化，业务数据与会话共享。

## Architecture

```mermaid
flowchart TD
  subgraph data [数据与偏好]
    SP[SharedPreferences ui_version]
    REPO[QuickSaveRepository 等业务层]
    SESS[SessionState]
  end

  subgraph shell [入口分发]
    APP[QuickSaveApp]
    MS_OLD[MainShell 经典]
    MS_NEXT[MainShellNext 方向 A]
  end

  subgraph next [新版关键屏]
    N_QUICK[NextQuickSave 速存]
    N_QUEUE[NextQueue 任务]
    N_LIB[NextLibrary 墙即世界]
    N_ME[NextProfile 我的]
  end

  subgraph classic [旧版保留]
    C_QUICK[QuickSaveRoute]
    C_QUEUE[QueueRoute]
    C_LIB[LibraryRoute / ImageWall]
    C_ME[ProfileRoute / ConfigRoute]
  end

  APP -->|读取 SP| SP
  APP -->|classic| MS_OLD
  APP -->|next| MS_NEXT
  MS_OLD --> C_QUICK & C_QUEUE & C_LIB & C_ME
  MS_NEXT --> N_QUICK & N_QUEUE & N_LIB & N_ME
  N_* --> REPO
  C_* --> REPO
  MS_OLD --> SESS
  MS_NEXT --> SESS
  N_ME -->|设置项写回 SP| SP
```

**分发点：** `App.kt` 的 `MainShell` 外包一层：`UiVersionStore.isNext()` 为真走 `MainShellNext`，否则走现有 `MainShell`。两套壳共享 `container`、导航语义与 Tab 路由名。

## Components and Interfaces

| 组件 | 职责 |
|------|------|
| `data/UiVersionStore.kt` | 读写 `ui_version`：`classic` / `next`；缺省与非法值 → `classic` |
| `App.kt` | `QuickSaveApp` 按偏好选择经典/新壳；切换后强制重组主壳 |
| `ui/next/MainShellNext.kt` | 方向 A 主壳：极轻筛选感底栏、四 Tab、NavHost |
| `ui/next/QuickSaveNext.kt` | 速存关键屏：复用现有速存 ViewModel/Repository |
| `ui/next/QueueNext.kt` | 任务列表 + 胶囊/发丝进度；100% 完成态与经典一致 |
| `ui/next/LibraryNext.kt` | 双列错落墙（方向 A）；点击进 `note`/`wall` 详情复用旧页 |
| `ui/next/ProfileNext.kt` | 我的 + 「界面版本」行（经典/新版分段或单选） |
| `ConfigScreen` 或 `ProfileScreen` | 增加入口行跳转/就地切换（推荐就地分段控件，少一跳） |

**Tab 路由（两套一致）：** `quick` / `queue` / `library` / `profile`（管理员仍含 `stats`）。

**二级路由复用：** `note/{id}`、`wall`、`vault`、`job/...`、`config` 等继续挂旧 Composable，避免全量重做。

## Data Models

```kotlin
// UiVersionStore
enum class UiVersion { CLASSIC, NEXT }

fun read(): UiVersion  // "next" -> NEXT, else CLASSIC
fun write(v: UiVersion)
```

- Pref 文件：`ui_version_prefs`，键 `ui_version`，值 `classic` | `next`。
- 不写服务端；卸载重装后回默认经典。

## Correctness Properties

1. 默认 `CLASSIC`；未设置行为与现网一致。
2. 切换仅改 UI 分发，不 clear 会话、不 clear 业务缓存。
3. 新旧壳 Tab 路由名与业务调用同一 `AppContainer` API。
4. 修复/采集进度 100% 在两套 UI 均进入完成态（沿用已有 `progressComplete` 逻辑）。
5. 管理员 `stats` Tab 在两套壳均可达。

## Error Handling

| 场景 | 策略 |
|------|------|
| 偏好值非法 | 读回 `CLASSIC` |
| 新版屏组合异常导致启动失败 | 保留经典启动路径；设置可改回；必要时 catch 分发处回退经典 |
| 切换瞬间导航 | 重建主壳，startDestination=`quick`，不保留错误 back stack |

## Test Strategy

- 单元：`UiVersionStore` 缺省/读写/非法值。
- 人工/截图：经典默认；切新版四 Tab；速存入库；任务 100% 完成；管理员 stats；重启仍保持。
- 回归：权限核实、浮窗、更新检查在新壳 ON_RESUME 链路仍触发（MainShellNext 复制同等 LaunchedEffect）。

## Implementation Sketch（落地顺序）

1. `UiVersionStore` + `AppContainer` 注入。
2. `MainShell` 分发开关；设置「界面版本」控件（写 pref + 重建）。
3. `MainShellNext` 骨架 + 四 Tab 路由（先复用旧 Route，保证能用）。
4. 按 `dir-a-wall.html` 替换四关键屏视觉（墙、发丝进度、薄荷态）。
5. 编译 + 真机切换验收 + 发版说明写明「设置可切回旧版」。

## References

- 需求：`.monkeycode/specs/app-ui-dual-version/requirements.md`
- 方向稿：`docs/design/app-redesign/dir-a-wall.html`、`directions.md`
- 现壳：`xhs/android/.../ui/App.kt`（`MainShell` ~L140）
- 偏好样例：`data/AccountPreferences.kt`
- 设置入口样例：`ui/settings/ProfileScreen.kt`（应用配置行）、`ConfigScreen.kt`
