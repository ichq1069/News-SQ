import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "../components/layout/app-shell";
import { TelegramAppShell } from "../components/layout/telegram-app-shell";
import { YikeAppShell } from "../components/layout/yike-app-shell";
import { StbAppShell } from "../components/layout/stb-app-shell";
import { WechatAppShell } from "../components/layout/wechat-app-shell";
import { DouyinAppShell } from "../components/layout/douyin-app-shell";
import { HubShell } from "../components/layout/hub-shell";
import { AdminShell } from "../components/layout/admin-shell";
import { AppModuleShell } from "../components/layout/app-module-shell";
import { ComingSoonPage } from "../components/platforms/coming-soon";
import { ProtectedRoute, PublicOnlyRoute } from "../components/ui/protected-route";
const LoginPage = lazy(() => import("../pages/login/login-page").then((m) => ({ default: m.LoginPage })));
const ModelConfigPage = lazy(() => import("../pages/models/model-config-page").then((m) => ({ default: m.ModelConfigPage })));
const PlatformSelectPage = lazy(() => import("../pages/platform-select/platform-select-page").then((m) => ({ default: m.PlatformSelectPage })));
const SettingsPage = lazy(() => import("../pages/settings/settings-page").then((m) => ({ default: m.SettingsPage })));
const AdminPage = lazy(() => import("../pages/admin/admin-page").then((m) => ({ default: m.AdminPage })));
const AppManagePanel = lazy(() => import("../pages/admin/app-manage-panel").then((m) => ({ default: m.AppManagePanel })));
const ReaderDocsPage = lazy(() => import("../pages/wechat/reader-docs-page").then((m) => ({ default: m.ReaderDocsPage })));
const AppSettingsPage = lazy(() => import("../pages/wechat/app-settings-page").then((m) => ({ default: m.AppSettingsPage })));
const PickupPage = lazy(() => import("../pages/wechat/pickup-page").then((m) => ({ default: m.PickupPage })));
const AppStatsPanel = lazy(() => import("../pages/admin/app-stats-panel").then((m) => ({ default: m.AppStatsPanel })));
const AppDownloadPage = lazy(() => import("../pages/admin/app-download-page").then((m) => ({ default: m.AppDownloadPage })));
const ApiLogsPage = lazy(() => import("../pages/logs/api-logs-page").then((m) => ({ default: m.ApiLogsPage })));
const TelegramSyncPage = lazy(() => import("../pages/telegram/telegram-sync-page").then((m) => ({ default: m.TelegramSyncPage })));
const TelegramLibraryPage = lazy(() => import("../pages/telegram/telegram-library-page").then((m) => ({ default: m.TelegramLibraryPage })));
const YikeSyncPage = lazy(() => import("../pages/yike/yike-sync-page").then((m) => ({ default: m.YikeSyncPage })));
const YikeItemsPage = lazy(() => import("../pages/yike/yike-items-page").then((m) => ({ default: m.YikeItemsPage })));
const StbFusionPage = lazy(() => import("../pages/admin/stb-fusion-page").then((m) => ({ default: m.StbFusionPage })));

const StbUsersPage = lazy(() => import("../pages/stb/stb-users-page").then((m) => ({ default: m.StbUsersPage })));
const StbStoragePage = lazy(() => import("../pages/stb/stb-storage-page").then((m) => ({ default: m.StbStoragePage })));
const StbConfigPage = lazy(() => import("../pages/stb/stb-config-page").then((m) => ({ default: m.StbConfigPage })));
const StbLogsPage = lazy(() => import("../pages/stb/stb-logs-page").then((m) => ({ default: m.StbLogsPage })));
const StbDashboardPage = lazy(() => import("../pages/stb/stb-dashboard-page").then((m) => ({ default: m.StbDashboardPage })));
const StbImagesPage = lazy(() => import("../pages/stb/stb-images-page").then((m) => ({ default: m.StbImagesPage })));
const StbAlbumsPage = lazy(() => import("../pages/stb/stb-albums-page").then((m) => ({ default: m.StbAlbumsPage })));
const StbInvitePage = lazy(() => import("../pages/stb/stb-invite-page").then((m) => ({ default: m.StbInvitePage })));
const StbLinksPage = lazy(() => import("../pages/stb/stb-links-page").then((m) => ({ default: m.StbLinksPage })));
const StbAgentsPage = lazy(() => import("../pages/stb/stb-agents-page").then((m) => ({ default: m.StbAgentsPage })));
const StbSitePage = lazy(() => import("../pages/stb/stb-site-page").then((m) => ({ default: m.StbSitePage })));
const StbSiteAlbumPage = lazy(() => import("../pages/stb/stb-site-album-page").then((m) => ({ default: m.StbSiteAlbumPage })));
const StbGalleryPage = lazy(() => import("../pages/stb/stb-gallery-page").then((m) => ({ default: m.StbGalleryPage })));
const StbFeedPage = lazy(() => import("../pages/stb/stb-feed-page").then((m) => ({ default: m.StbFeedPage })));
const StbUserPage = lazy(() => import("../pages/stb/stb-user-page").then((m) => ({ default: m.StbUserPage })));
const StbAlbumManagePage = lazy(() => import("../pages/stb/stb-album-manage-page").then((m) => ({ default: m.StbAlbumManagePage })));
const StbSettingsPage = lazy(() => import("../pages/stb/stb-settings-page").then((m) => ({ default: m.StbSettingsPage })));
const StbUploadPage = lazy(() => import("../pages/stb/stb-upload-page").then((m) => ({ default: m.StbUploadPage })));
const StbDocsPage = lazy(() => import("../pages/stb/stb-docs-page").then((m) => ({ default: m.StbDocsPage })));
const StbRegisterPage = lazy(() => import("../pages/stb/stb-account-pages").then((m) => ({ default: m.StbRegisterPage })));
const StbResetPasswordPage = lazy(() => import("../pages/stb/stb-account-pages").then((m) => ({ default: m.StbResetPasswordPage })));
const StbMiniChannelsPage = lazy(() => import("../pages/stb/stb-minichannels-page").then((m) => ({ default: m.StbMiniChannelsPage })));
const StbXhsImportPage = lazy(() => import("../pages/stb/stb-xhsimport-page").then((m) => ({ default: m.StbXhsImportPage })));
const TrashPage = lazy(() => import("../pages/platforms/xhs/trash-page").then((m) => ({ default: m.TrashPage })));
const TaskCenterPage = lazy(() => import("../pages/tasks/task-center-page").then((m) => ({ default: m.TaskCenterPage })));
const AutoOpsPage = lazy(() => import("../pages/platforms/xhs/auto-ops-page").then((m) => ({ default: m.AutoOpsPage })));
const XhsAccountsPage = lazy(() => import("../pages/platforms/xhs/accounts-page").then((m) => ({ default: m.XhsAccountsPage })));
const QuickSavePage = lazy(() => import("../pages/quick-save/quick-save-page").then((m) => ({ default: m.QuickSavePage })));
const XhsAnalyticsPage = lazy(() => import("../pages/platforms/xhs/analytics-page").then((m) => ({ default: m.XhsAnalyticsPage })));
const XhsBenchmarksPage = lazy(() => import("../pages/platforms/xhs/benchmarks-page").then((m) => ({ default: m.XhsBenchmarksPage })));
const XhsDashboard = lazy(() => import("../pages/platforms/xhs/xhs-dashboard").then((m) => ({ default: m.XhsDashboard })));
const XhsCrawlerPage = lazy(() => import("../pages/platforms/xhs/crawler-page").then((m) => ({ default: m.XhsCrawlerPage })));
const XhsDiscoveryPage = lazy(() => import("../pages/platforms/xhs/discovery-page").then((m) => ({ default: m.XhsDiscoveryPage })));
const XhsDraftsPage = lazy(() => import("../pages/platforms/xhs/rewrite-page").then((m) => ({ default: m.XhsDraftsPage })));
const XhsKeywordsPage = lazy(() => import("../pages/platforms/xhs/keywords-page").then((m) => ({ default: m.XhsKeywordsPage })));
const XhsLibraryPage = lazy(() => import("../pages/platforms/xhs/library-page").then((m) => ({ default: m.XhsLibraryPage })));
const HubPage = lazy(() => import("../pages/platforms/hub/hub-page").then((m) => ({ default: m.HubPage })));
const HubTasksPage = lazy(() => import("../pages/platforms/hub/hub-tasks-page").then((m) => ({ default: m.HubTasksPage })));
const R2DirectoryPage = lazy(() => import("../pages/hub/r2-directory-page").then((m) => ({ default: m.R2DirectoryPage })));
const XhsDownloadQueuePage = lazy(() => import("../pages/platforms/xhs/download-queue-page").then((m) => ({ default: m.XhsDownloadQueuePage })));
const AuthorHubPage = lazy(() => import("../pages/platforms/xhs/author-hub-page").then((m) => ({ default: m.AuthorHubPage })));
const AuthorNotesPage = lazy(() => import("../pages/platforms/xhs/author-notes-page").then((m) => ({ default: m.AuthorNotesPage })));
const XhsMonitoringPage = lazy(() => import("../pages/platforms/xhs/monitoring-page").then((m) => ({ default: m.XhsMonitoringPage })));
const XhsImageStudioPage = lazy(() => import("../pages/platforms/xhs/image-studio-page").then((m) => ({ default: m.XhsImageStudioPage })));
const XhsMockupPage = lazy(() => import("../pages/platforms/xhs/mockup-page").then((m) => ({ default: m.XhsMockupPage })));
const XhsPublishPage = lazy(() => import("../pages/platforms/xhs/publish-page").then((m) => ({ default: m.XhsPublishPage })));
const XhsVideoStudioPage = lazy(() => import("../pages/platforms/xhs/video-studio-page").then((m) => ({ default: m.XhsVideoStudioPage })));
const XhsSectionPage = lazy(() => import("../pages/platforms/xhs/xhs-section-page").then((m) => ({ default: m.XhsSectionPage })));
const DouyinAccountsPage = lazy(() => import("../pages/platforms/douyin/douyin-accounts-page").then((m) => ({ default: m.DouyinAccountsPage })));
const DouyinAuthorHallPage = lazy(() => import("../pages/platforms/douyin/douyin-author-hall-page").then((m) => ({ default: m.DouyinAuthorHallPage })));
const DouyinCrawlPage = lazy(() => import("../pages/platforms/douyin/douyin-crawl-page").then((m) => ({ default: m.DouyinCrawlPage })));
const DouyinDashboardPage = lazy(() => import("../pages/platforms/douyin/douyin-dashboard-page").then((m) => ({ default: m.DouyinDashboardPage })));
const DouyinSearchPage = lazy(() => import("../pages/platforms/douyin/douyin-search-page").then((m) => ({ default: m.DouyinSearchPage })));
const DouyinWorksPage = lazy(() => import("../pages/platforms/douyin/douyin-works-page").then((m) => ({ default: m.DouyinWorksPage })));
import { InsAppShell } from "../components/layout/ins-app-shell";
const InsAccountsPage = lazy(() => import("../pages/platforms/ins/ins-accounts-page").then((m) => ({ default: m.InsAccountsPage })));
const InsCrawlPage = lazy(() => import("../pages/platforms/ins/ins-crawl-page").then((m) => ({ default: m.InsCrawlPage })));
const InsDashboardPage = lazy(() => import("../pages/platforms/ins/ins-dashboard-page").then((m) => ({ default: m.InsDashboardPage })));
import { XAppShell } from "../components/layout/x-app-shell";
const XAccountsPage = lazy(() => import("../pages/platforms/x/x-accounts-page").then((m) => ({ default: m.XAccountsPage })));
const XCrawlPage = lazy(() => import("../pages/platforms/x/x-crawl-page").then((m) => ({ default: m.XCrawlPage })));
const XDashboardPage = lazy(() => import("../pages/platforms/x/x-dashboard-page").then((m) => ({ default: m.XDashboardPage })));
import { WeiboAppShell } from "../components/layout/weibo-app-shell";
const WeiboDashboardPage = lazy(() => import("../pages/platforms/weibo/weibo-dashboard-page").then((m) => ({ default: m.WeiboDashboardPage })));
const WeiboAccountsPage = lazy(() => import("../pages/platforms/weibo/weibo-accounts-page").then((m) => ({ default: m.WeiboAccountsPage })));
const WeiboCrawlPage = lazy(() => import("../pages/platforms/weibo/weibo-crawl-page").then((m) => ({ default: m.WeiboCrawlPage })));
const WeiboSearchPage = lazy(() => import("../pages/platforms/weibo/weibo-search-page").then((m) => ({ default: m.WeiboSearchPage })));
const WeiboLinkPage = lazy(() => import("../pages/platforms/weibo/weibo-link-page").then((m) => ({ default: m.WeiboLinkPage })));
const WeiboWorksPage = lazy(() => import("../pages/platforms/weibo/weibo-works-page").then((m) => ({ default: m.WeiboWorksPage })));
const WeiboPublishPage = lazy(() => import("../pages/platforms/weibo/weibo-publish-page").then((m) => ({ default: m.WeiboPublishPage })));
const PlatformAuthorHallPage = lazy(() => import("../pages/platforms/shared/platform-author-hall-page").then((m) => ({ default: m.PlatformAuthorHallPage })));
const WechatHomePage = lazy(() => import("../pages/wechat/home-page").then((m) => ({ default: m.WechatHomePage })));
const WechatAccountsPage = lazy(() => import("../pages/wechat/accounts-page").then((m) => ({ default: m.WechatAccountsPage })));
const WechatDraftsPage = lazy(() => import("../pages/wechat/drafts-page").then((m) => ({ default: m.WechatDraftsPage })));
const WechatDraftEditorPage = lazy(() => import("../pages/wechat/draft-editor-page").then((m) => ({ default: m.WechatDraftEditorPage })));
const WechatGalleryPage = lazy(() => import("../pages/wechat/gallery-page").then((m) => ({ default: m.WechatGalleryPage })));
const WechatKeywordsPage = lazy(() => import("../pages/wechat/keywords-page").then((m) => ({ default: m.WechatKeywordsPage })));
const WechatMessagesPage = lazy(() => import("../pages/wechat/messages-page").then((m) => ({ default: m.WechatMessagesPage })));
const WechatQrcodesPage = lazy(() => import("../pages/wechat/qrcodes-page").then((m) => ({ default: m.WechatQrcodesPage })));
const WechatQrcodeStatsPage = lazy(() => import("../pages/wechat/qrcode-stats-page").then((m) => ({ default: m.WechatQrcodeStatsPage })));
const WechatMiniPage = lazy(() => import("../pages/wechat/mini-page").then((m) => ({ default: m.WechatMiniPage })));
const WechatMiniPageEditorPage = lazy(() => import("../pages/wechat/mini-page-editor-page").then((m) => ({ default: m.WechatMiniPageEditorPage })));
const WechatMiniGrowthPage = lazy(() => import("../pages/wechat/mini-growth-page").then((m) => ({ default: m.WechatMiniGrowthPage })));
const WechatLeaderboardPage = lazy(() => import("../pages/wechat/leaderboard-page").then((m) => ({ default: m.WechatLeaderboardPage })));
const WechatMiniSegmentsPage = lazy(() => import("../pages/wechat/mini-segments-page").then((m) => ({ default: m.WechatMiniSegmentsPage })));
const WechatMiniOpsPage = lazy(() => import("../pages/wechat/mini-ops-page").then((m) => ({ default: m.WechatMiniOpsPage })));
const WechatMiniActivitiesPage = lazy(() => import("../pages/wechat/mini-activities-page").then((m) => ({ default: m.WechatMiniActivitiesPage })));
const WechatMiniTasksPage = lazy(() => import("../pages/wechat/mini-tasks-page").then((m) => ({ default: m.WechatMiniTasksPage })));
const WechatMiniProfilePage = lazy(() => import("../pages/wechat/mini-profile-page").then((m) => ({ default: m.WechatMiniProfilePage })));
const WechatMiniStylePage = lazy(() => import("../pages/wechat/mini-style-page").then((m) => ({ default: m.WechatMiniStylePage })));
const WechatMiniUiPage = lazy(() => import("../pages/wechat/mini-ui-page").then((m) => ({ default: m.WechatMiniUiPage })));
const MiniNoticesPage = lazy(() => import("../pages/admin/mini-notices-page").then((m) => ({ default: m.MiniNoticesPage })));
const WechatBrokenImagesPage = lazy(() => import("../pages/wechat/broken-images-page").then((m) => ({ default: m.WechatBrokenImagesPage })));
const WechatNotificationsPage = lazy(() => import("../pages/wechat/notifications-page").then((m) => ({ default: m.WechatNotificationsPage })));
const WechatAppAdminPage = lazy(() => import("../pages/wechat/app-admin-page").then((m) => ({ default: m.WechatAppAdminPage })));
const WechatUsersPage = lazy(() => import("../pages/wechat/users-page").then((m) => ({ default: m.WechatUsersPage })));
const WechatStatsPage = lazy(() => import("../pages/wechat/stats-page").then((m) => ({ default: m.WechatStatsPage })));
const WechatDailyReportPage = lazy(() => import("../pages/wechat/daily-report-page").then((m) => ({ default: m.WechatDailyReportPage })));
const WechatTitleAbPage = lazy(() => import("../pages/wechat/title-ab-page").then((m) => ({ default: m.WechatTitleAbPage })));
const WechatDownloadsPage = lazy(() => import("../pages/wechat/downloads-page").then((m) => ({ default: m.WechatDownloadsPage })));
const WechatArchivePage = lazy(() => import("../pages/wechat/archive-page").then((m) => ({ default: m.WechatArchivePage })));
const WechatBindingsPage = lazy(() => import("../pages/wechat/bindings-page").then((m) => ({ default: m.WechatBindingsPage })));
const WechatGuidePage = lazy(() => import("../pages/wechat-guide-page").then((m) => ({ default: m.WechatGuidePage })));
const WechatBindingStatsPage = lazy(() => import("../pages/wechat/binding-stats-page").then((m) => ({ default: m.WechatBindingStatsPage })));
const PathGeneratorPage = lazy(() => import("../pages/wechat/path-generator-page").then((m) => ({ default: m.PathGeneratorPage })));
const MatrixPublicPage = lazy(() => import("../pages/matrix/matrix-public-page").then((m) => ({ default: m.MatrixPublicPage })));
const MatrixAdminPage = lazy(() => import("../pages/matrix/matrix-admin-page").then((m) => ({ default: m.MatrixAdminPage })));
const UnifiedPublishPage = lazy(() => import("../pages/unified-publish/unified-publish-page").then((m) => ({ default: m.UnifiedPublishPage })));

export function AppRouter() {
  return (
    <BrowserRouter>
      <Suspense fallback={<div style={{ padding: 24, color: "#8a8f98", fontSize: 13 }}>页面加载中…</div>}>
      <Routes>
        <Route path="/" element={<Navigate to="/platform-select" replace />} />
        <Route path="/matrix" element={<MatrixPublicPage />} />
        <Route
          path="/login"
          element={
            <PublicOnlyRoute>
              <LoginPage />
            </PublicOnlyRoute>
          }
        />
        <Route
          path="/platform-select"
          element={
            <ProtectedRoute>
              <PlatformSelectPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/platforms/:platformId"
          element={
            <ProtectedRoute>
              <ComingSoonPage />
            </ProtectedRoute>
          }
        />
        <Route
          element={
            <ProtectedRoute>
              <HubShell />
            </ProtectedRoute>
          }
        >
          <Route path="/hub" element={<HubPage />} />
          <Route path="/hub/tasks" element={<HubTasksPage />} />
          <Route path="/hub/r2" element={<R2DirectoryPage />} />
          <Route path="/hub/trash" element={<TrashPage />} />
          <Route path="/hub/models" element={<ModelConfigPage />} />
          <Route path="/hub/logs" element={<ApiLogsPage />} />
          <Route path="/hub/settings" element={<SettingsPage />} />
          <Route path="/hub/admin" element={<Navigate to="/admin" replace />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <AdminShell />
            </ProtectedRoute>
          }
        >
          <Route path="/admin" element={<AdminPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <AppModuleShell />
            </ProtectedRoute>
          }
        >
          <Route path="/app" element={<Navigate to="/app/manage" replace />} />
          <Route path="/app/manage" element={<AppManagePanel />} />
          <Route path="/app/stats" element={<AppStatsPanel />} />
          <Route path="/app/download" element={<AppDownloadPage />} />
          <Route path="/app/decoration" element={<WechatMiniPageEditorPage appMode />} />
          <Route path="/app/reader" element={<ReaderDocsPage />} />
          <Route path="/app/settings" element={<AppSettingsPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <AppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/quick-save" element={<QuickSavePage />} />
          <Route path="/platforms/xhs/dashboard" element={<XhsDashboard />} />
          <Route path="/platforms/xhs/accounts" element={<XhsAccountsPage />} />
          <Route path="/platforms/xhs/analytics" element={<XhsAnalyticsPage />} />
          <Route path="/platforms/xhs/discovery" element={<XhsDiscoveryPage />} />
          <Route path="/platforms/xhs/crawler" element={<XhsCrawlerPage />} />
          <Route path="/platforms/xhs/keywords" element={<XhsKeywordsPage />} />
          <Route path="/platforms/xhs/library" element={<XhsLibraryPage />} />
          <Route path="/platforms/xhs/download-queue" element={<XhsDownloadQueuePage platform="xhs" />} />
          <Route path="/platforms/xhs/user-hall" element={<AuthorHubPage defaultTab="authors" />} />
          <Route path="/platforms/xhs/authors/:authorName" element={<AuthorNotesPage />} />
          <Route path="/platforms/xhs/keyword-collect" element={<Navigate to="/platforms/xhs/discovery?tab=collect" replace />} />
          <Route path="/platforms/xhs/blogger" element={<Navigate to="/platforms/xhs/user-hall?tab=snapshots" replace />} />
          <Route path="/platforms/xhs/drafts" element={<XhsDraftsPage />} />
          <Route path="/platforms/xhs/benchmarks" element={<XhsBenchmarksPage />} />
          <Route path="/platforms/xhs/image-studio" element={<XhsImageStudioPage />} />
          <Route path="/platforms/xhs/mockup" element={<XhsMockupPage />} />
          <Route path="/platforms/xhs/video-studio" element={<XhsVideoStudioPage />} />
          <Route path="/platforms/xhs/publish" element={<XhsPublishPage />} />
          <Route path="/platforms/xhs/auto-ops" element={<AutoOpsPage />} />
          <Route path="/platforms/xhs/:section" element={<XhsSectionPage />} />
          <Route path="/tasks" element={<TaskCenterPage />} />
          <Route path="/models" element={<Navigate to="/hub/models" replace />} />
          <Route path="/settings" element={<Navigate to="/hub/settings" replace />} />
          <Route path="/matrix/admin" element={<MatrixAdminPage />} />
          <Route path="/unified-publish" element={<UnifiedPublishPage />} />
          <Route path="/logs" element={<Navigate to="/hub/logs" replace />} />
          <Route path="/trash" element={<Navigate to="/hub/trash" replace />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <TelegramAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/telegram" element={<Navigate to="/telegram/library" replace />} />
          <Route path="/telegram/library" element={<TelegramLibraryPage />} />
          <Route path="/telegram/sync" element={<TelegramSyncPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <YikeAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/yike" element={<Navigate to="/yike/items" replace />} />
          <Route path="/yike/items" element={<YikeItemsPage />} />
          <Route path="/yike/settings" element={<YikeSyncPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <StbAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/stb" element={<StbFusionPage />} />
          <Route path="/stb/upload" element={<StbUploadPage />} />
          <Route path="/stb/docs" element={<StbDocsPage />} />
          <Route path="/stb/dashboard" element={<StbDashboardPage />} />
          <Route path="/stb/images" element={<StbImagesPage />} />
          <Route path="/stb/gallery" element={<StbGalleryPage />} />
          <Route path="/stb/feed" element={<StbFeedPage />} />
          <Route path="/stb/user/:userId" element={<StbUserPage />} />
          <Route path="/stb/album-manage/:albumId" element={<StbAlbumManagePage />} />
          <Route path="/stb/settings" element={<StbSettingsPage />} />
          <Route path="/stb/albums" element={<StbAlbumsPage />} />
          <Route path="/stb/invite" element={<StbInvitePage />} />
          <Route path="/stb/links" element={<StbLinksPage />} />
          <Route path="/stb/agents" element={<StbAgentsPage />} />
          <Route path="/stb/users" element={<StbUsersPage />} />
          <Route path="/stb/storage" element={<StbStoragePage />} />
          <Route path="/stb/config" element={<StbConfigPage />} />
          <Route path="/stb/logs" element={<StbLogsPage />} />
          <Route path="/stb/minichannels" element={<StbMiniChannelsPage />} />
          <Route path="/stb/xhsimport" element={<StbXhsImportPage />} />
        </Route>
        <Route path="/stb/site" element={<StbSitePage />} />
        <Route path="/stb/site/album/:albumId" element={<StbSiteAlbumPage />} />
        <Route path="/stb/register" element={<StbRegisterPage />} />
        <Route path="/stb/reset-password" element={<StbResetPasswordPage />} />
        <Route path="/platforms/xhs/telegram-sync" element={<Navigate to="/telegram/sync" replace />} />
        <Route path="/platforms/douyin/telegram-sync" element={<Navigate to="/telegram/sync" replace />} />
        <Route path="/platforms/ins/telegram-sync" element={<Navigate to="/telegram/sync" replace />} />
        <Route path="/platforms/x/telegram-sync" element={<Navigate to="/telegram/sync" replace />} />
        <Route path="/platforms/weibo/telegram-sync" element={<Navigate to="/telegram/sync" replace />} />
        <Route path="/settings/yike-sync" element={<Navigate to="/yike/settings" replace />} />
        <Route path="/wechat/guide" element={<WechatGuidePage />} />
        <Route
          element={
            <ProtectedRoute>
              <WechatAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/wechat" element={<WechatHomePage />} />
          <Route path="/wechat/path-generator" element={<PathGeneratorPage />} />
          <Route path="/wechat/accounts" element={<WechatAccountsPage />} />
          <Route path="/wechat/miniprogram" element={<WechatMiniPage />} />
          <Route path="/wechat/mini-pages" element={<WechatMiniPageEditorPage />} />
          <Route path="/wechat/mini-growth" element={<WechatMiniGrowthPage />} />
          <Route path="/wechat/leaderboard" element={<WechatLeaderboardPage />} />
          <Route path="/wechat/mini-segments" element={<WechatMiniSegmentsPage />} />
          <Route path="/wechat/mini-ops" element={<WechatMiniOpsPage />} />
          <Route path="/wechat/mini-activities" element={<WechatMiniActivitiesPage />} />
          <Route path="/wechat/mini-tasks" element={<WechatMiniTasksPage />} />
          <Route path="/wechat/mini-profile" element={<WechatMiniProfilePage />} />
          <Route path="/wechat/mini-style" element={<WechatMiniStylePage />} />
          <Route path="/wechat/mini-ui" element={<WechatMiniUiPage />} />
          <Route path="/wechat/pickup" element={<PickupPage />} />
          <Route path="/wechat/mini-notices" element={<MiniNoticesPage />} />
          <Route path="/wechat/broken-images" element={<WechatBrokenImagesPage />} />
          <Route path="/wechat/qrcodes" element={<WechatQrcodesPage />} />
          <Route path="/wechat/qrcodes/:qrcodeId/stats" element={<WechatQrcodeStatsPage />} />
          <Route path="/wechat/bindings" element={<WechatBindingsPage />} />
          <Route path="/wechat/bindings/:bindingId/stats" element={<WechatBindingStatsPage />} />
          <Route path="/wechat/drafts" element={<WechatDraftsPage />} />
          <Route path="/wechat/drafts/:draftId" element={<WechatDraftEditorPage />} />
          <Route path="/wechat/gallery" element={<WechatGalleryPage />} />
          <Route path="/wechat/keywords" element={<WechatKeywordsPage />} />
          <Route path="/wechat/messages" element={<WechatMessagesPage />} />
          <Route path="/wechat/notifications" element={<WechatNotificationsPage />} />
          <Route path="/wechat/app-admin" element={<WechatAppAdminPage />} />
          <Route path="/wechat/stats" element={<WechatStatsPage />} />
          <Route path="/wechat/daily-report" element={<WechatDailyReportPage />} />
          <Route path="/wechat/title-ab" element={<WechatTitleAbPage />} />
          <Route path="/wechat/downloads" element={<WechatDownloadsPage />} />
          <Route path="/wechat/users" element={<WechatUsersPage />} />
          <Route path="/wechat/archive/:uid" element={<WechatArchivePage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <DouyinAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/platforms/douyin/dashboard" element={<DouyinDashboardPage />} />
          <Route path="/platforms/douyin/author-hall" element={<DouyinAuthorHallPage />} />
          <Route path="/platforms/douyin/accounts" element={<DouyinAccountsPage />} />
          <Route path="/platforms/douyin/crawl" element={<DouyinCrawlPage />} />
          <Route path="/platforms/douyin/search" element={<DouyinSearchPage />} />
          <Route path="/platforms/douyin/works" element={<DouyinWorksPage />} />
          <Route path="/platforms/douyin/download-queue" element={<XhsDownloadQueuePage platform="douyin" />} />
          <Route path="/platforms/douyin/library" element={<XhsLibraryPage platform="douyin" />} />
          <Route path="/platforms/douyin/image-studio" element={<XhsImageStudioPage />} />
          <Route path="/platforms/douyin/video-studio" element={<XhsVideoStudioPage />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <InsAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/platforms/ins/dashboard" element={<InsDashboardPage />} />
          <Route path="/platforms/ins/accounts" element={<InsAccountsPage />} />
          <Route path="/platforms/ins/crawl" element={<InsCrawlPage />} />
          <Route path="/platforms/ins/works" element={<XhsLibraryPage platform="ins" />} />
          <Route path="/platforms/ins/library" element={<XhsLibraryPage platform="ins" />} />
          <Route
            path="/platforms/ins/author-hall"
            element={
              <PlatformAuthorHallPage
                platform="ins"
                eyebrow="Spider Instagram"
                title="Instagram 名人堂"
                description="按已入库作品数聚合的 Instagram 作者榜。"
                emptyText="暂无 Instagram 作者。采集带作者名的作品后会自动出现在这里。"
                accent="magenta"
              />
            }
          />
          <Route path="/platforms/ins/download-queue" element={<XhsDownloadQueuePage platform="ins" />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <XAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/platforms/x/dashboard" element={<XDashboardPage />} />
          <Route path="/platforms/x/accounts" element={<XAccountsPage />} />
          <Route path="/platforms/x/crawl" element={<XCrawlPage />} />
          <Route path="/platforms/x/works" element={<XhsLibraryPage platform="x" />} />
          <Route path="/platforms/x/library" element={<XhsLibraryPage platform="x" />} />
          <Route
            path="/platforms/x/author-hall"
            element={
              <PlatformAuthorHallPage
                platform="x"
                eyebrow="Spider X"
                title="X 名人堂"
                description="按已入库作品数聚合的 X 作者榜。"
                emptyText="暂无 X 作者。采集带作者名的作品后会自动出现在这里。"
                accent="default"
              />
            }
          />
          <Route path="/platforms/x/download-queue" element={<XhsDownloadQueuePage platform="x" />} />
        </Route>
        <Route
          element={
            <ProtectedRoute>
              <WeiboAppShell />
            </ProtectedRoute>
          }
        >
          <Route path="/platforms/weibo/dashboard" element={<WeiboDashboardPage />} />
          <Route path="/platforms/weibo/accounts" element={<WeiboAccountsPage />} />
          <Route path="/platforms/weibo/crawl" element={<WeiboCrawlPage />} />
          <Route path="/platforms/weibo/search" element={<WeiboSearchPage />} />
          <Route path="/platforms/weibo/link" element={<WeiboLinkPage />} />
          <Route path="/platforms/weibo/works" element={<WeiboWorksPage />} />
          <Route path="/platforms/weibo/download-queue" element={<XhsDownloadQueuePage platform="weibo" />} />
          <Route path="/platforms/weibo/library" element={<XhsLibraryPage platform="weibo" />} />
          <Route
            path="/platforms/weibo/author-hall"
            element={
              <PlatformAuthorHallPage
                platform="weibo"
                eyebrow="Spider Weibo"
                title="微博名人堂"
                description="按已入库作品数聚合的微博作者榜。"
                emptyText="暂无微博作者。采集带作者名的作品后会自动出现在这里。"
                accent="orange"
              />
            }
          />
          <Route path="/platforms/weibo/publish" element={<WeiboPublishPage />} />
        </Route>
      </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
