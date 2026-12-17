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
import { LoginPage } from "../pages/login/login-page";
import { ModelConfigPage } from "../pages/models/model-config-page";
import { PlatformSelectPage } from "../pages/platform-select/platform-select-page";
import { SettingsPage } from "../pages/settings/settings-page";
import { AdminPage } from "../pages/admin/admin-page";
import { AppManagePanel } from "../pages/admin/app-manage-panel";
import { ReaderDocsPage } from "../pages/wechat/reader-docs-page";
import { AppSettingsPage } from "../pages/wechat/app-settings-page";
import { PickupPage } from "../pages/wechat/pickup-page";
import { AppStatsPanel } from "../pages/admin/app-stats-panel";
import { AppDownloadPage } from "../pages/admin/app-download-page";
import { ApiLogsPage } from "../pages/logs/api-logs-page";
import { TelegramSyncPage } from "../pages/telegram/telegram-sync-page";
import { TelegramLibraryPage } from "../pages/telegram/telegram-library-page";
import { YikeSyncPage } from "../pages/yike/yike-sync-page";
import { YikeItemsPage } from "../pages/yike/yike-items-page";
import { StbFusionPage } from "../pages/admin/stb-fusion-page";

import { StbUsersPage } from "../pages/stb/stb-users-page";
import { StbStoragePage } from "../pages/stb/stb-storage-page";
import { StbConfigPage } from "../pages/stb/stb-config-page";
import { StbLogsPage } from "../pages/stb/stb-logs-page";
import { StbDashboardPage } from "../pages/stb/stb-dashboard-page";
import { StbImagesPage } from "../pages/stb/stb-images-page";
import { StbAlbumsPage } from "../pages/stb/stb-albums-page";
import { StbInvitePage } from "../pages/stb/stb-invite-page";
import { StbLinksPage } from "../pages/stb/stb-links-page";
import { StbAgentsPage } from "../pages/stb/stb-agents-page";
import { StbSitePage } from "../pages/stb/stb-site-page";
import { StbSiteAlbumPage } from "../pages/stb/stb-site-album-page";
import { StbGalleryPage } from "../pages/stb/stb-gallery-page";
import { StbFeedPage } from "../pages/stb/stb-feed-page";
import { StbUserPage } from "../pages/stb/stb-user-page";
import { StbAlbumManagePage } from "../pages/stb/stb-album-manage-page";
import { StbSettingsPage } from "../pages/stb/stb-settings-page";
import { StbUploadPage } from "../pages/stb/stb-upload-page";
import { StbDocsPage } from "../pages/stb/stb-docs-page";
import { StbRegisterPage, StbResetPasswordPage } from "../pages/stb/stb-account-pages";
import { StbMiniChannelsPage } from "../pages/stb/stb-minichannels-page";
import { StbXhsImportPage } from "../pages/stb/stb-xhsimport-page";
import { TrashPage } from "../pages/platforms/xhs/trash-page";
import { TaskCenterPage } from "../pages/tasks/task-center-page";
import { AutoOpsPage } from "../pages/platforms/xhs/auto-ops-page";
import { XhsAccountsPage } from "../pages/platforms/xhs/accounts-page";
import { QuickSavePage } from "../pages/quick-save/quick-save-page";
import { XhsAnalyticsPage } from "../pages/platforms/xhs/analytics-page";
import { XhsBenchmarksPage } from "../pages/platforms/xhs/benchmarks-page";
import { XhsDashboard } from "../pages/platforms/xhs/xhs-dashboard";
import { XhsCrawlerPage } from "../pages/platforms/xhs/crawler-page";
import { XhsDiscoveryPage } from "../pages/platforms/xhs/discovery-page";
import { XhsDraftsPage } from "../pages/platforms/xhs/rewrite-page";
import { XhsKeywordsPage } from "../pages/platforms/xhs/keywords-page";
import { XhsLibraryPage } from "../pages/platforms/xhs/library-page";
import { HubPage } from "../pages/platforms/hub/hub-page";
import { HubTasksPage } from "../pages/platforms/hub/hub-tasks-page";
import { R2DirectoryPage } from "../pages/hub/r2-directory-page";
import { XhsDownloadQueuePage } from "../pages/platforms/xhs/download-queue-page";
import { AuthorHubPage } from "../pages/platforms/xhs/author-hub-page";
import { AuthorNotesPage } from "../pages/platforms/xhs/author-notes-page";
import { XhsMonitoringPage } from "../pages/platforms/xhs/monitoring-page";
import { XhsImageStudioPage } from "../pages/platforms/xhs/image-studio-page";
import { XhsMockupPage } from "../pages/platforms/xhs/mockup-page";
import { XhsPublishPage } from "../pages/platforms/xhs/publish-page";
import { XhsVideoStudioPage } from "../pages/platforms/xhs/video-studio-page";
import { XhsSectionPage } from "../pages/platforms/xhs/xhs-section-page";
import { DouyinAccountsPage } from "../pages/platforms/douyin/douyin-accounts-page";
import { DouyinAuthorHallPage } from "../pages/platforms/douyin/douyin-author-hall-page";
import { DouyinCrawlPage } from "../pages/platforms/douyin/douyin-crawl-page";
import { DouyinDashboardPage } from "../pages/platforms/douyin/douyin-dashboard-page";
import { DouyinSearchPage } from "../pages/platforms/douyin/douyin-search-page";
import { DouyinWorksPage } from "../pages/platforms/douyin/douyin-works-page";
import { InsAppShell } from "../components/layout/ins-app-shell";
import { InsAccountsPage } from "../pages/platforms/ins/ins-accounts-page";
import { InsCrawlPage } from "../pages/platforms/ins/ins-crawl-page";
import { InsDashboardPage } from "../pages/platforms/ins/ins-dashboard-page";
import { XAppShell } from "../components/layout/x-app-shell";
import { XAccountsPage } from "../pages/platforms/x/x-accounts-page";
import { XCrawlPage } from "../pages/platforms/x/x-crawl-page";
import { XDashboardPage } from "../pages/platforms/x/x-dashboard-page";
import { WeiboAppShell } from "../components/layout/weibo-app-shell";
import { WeiboDashboardPage } from "../pages/platforms/weibo/weibo-dashboard-page";
import { WeiboAccountsPage } from "../pages/platforms/weibo/weibo-accounts-page";
import { WeiboCrawlPage } from "../pages/platforms/weibo/weibo-crawl-page";
import { WeiboSearchPage } from "../pages/platforms/weibo/weibo-search-page";
import { WeiboLinkPage } from "../pages/platforms/weibo/weibo-link-page";
import { WeiboWorksPage } from "../pages/platforms/weibo/weibo-works-page";
import { WeiboPublishPage } from "../pages/platforms/weibo/weibo-publish-page";
import { PlatformAuthorHallPage } from "../pages/platforms/shared/platform-author-hall-page";
import { WechatHomePage } from "../pages/wechat/home-page";
import { WechatAccountsPage } from "../pages/wechat/accounts-page";
import { WechatDraftsPage } from "../pages/wechat/drafts-page";
import { WechatDraftEditorPage } from "../pages/wechat/draft-editor-page";
import { WechatGalleryPage } from "../pages/wechat/gallery-page";
import { WechatKeywordsPage } from "../pages/wechat/keywords-page";
import { WechatMessagesPage } from "../pages/wechat/messages-page";
import { WechatQrcodesPage } from "../pages/wechat/qrcodes-page";
import { WechatQrcodeStatsPage } from "../pages/wechat/qrcode-stats-page";
import { WechatMiniPage } from "../pages/wechat/mini-page";
import { WechatMiniPageEditorPage } from "../pages/wechat/mini-page-editor-page";
import { WechatMiniGrowthPage } from "../pages/wechat/mini-growth-page";
import { WechatLeaderboardPage } from "../pages/wechat/leaderboard-page";
import { WechatMiniSegmentsPage } from "../pages/wechat/mini-segments-page";
import { WechatMiniOpsPage } from "../pages/wechat/mini-ops-page";
import { WechatMiniTasksPage } from "../pages/wechat/mini-tasks-page";
import { WechatMiniProfilePage } from "../pages/wechat/mini-profile-page";
import { WechatMiniStylePage } from "../pages/wechat/mini-style-page";
import { WechatMiniUiPage } from "../pages/wechat/mini-ui-page";
import { MiniNoticesPage } from "../pages/admin/mini-notices-page";
import { WechatNotificationsPage } from "../pages/wechat/notifications-page";
import { WechatAppAdminPage } from "../pages/wechat/app-admin-page";
import { WechatUsersPage } from "../pages/wechat/users-page";
import { WechatStatsPage } from "../pages/wechat/stats-page";
import { WechatDownloadsPage } from "../pages/wechat/downloads-page";
import { WechatArchivePage } from "../pages/wechat/archive-page";
import { WechatBindingsPage } from "../pages/wechat/bindings-page";
import { WechatGuidePage } from "../pages/wechat-guide-page";
import { WechatBindingStatsPage } from "../pages/wechat/binding-stats-page";
import { PathGeneratorPage } from "../pages/wechat/path-generator-page";
import { MatrixPublicPage } from "../pages/matrix/matrix-public-page";
import { MatrixAdminPage } from "../pages/matrix/matrix-admin-page";
import { UnifiedPublishPage } from "../pages/unified-publish/unified-publish-page";

export function AppRouter() {
  return (
    <BrowserRouter>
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
          <Route path="/models" element={<ModelConfigPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/matrix/admin" element={<MatrixAdminPage />} />
          <Route path="/unified-publish" element={<UnifiedPublishPage />} />
          <Route path="/logs" element={<ApiLogsPage />} />
          <Route path="/trash" element={<TrashPage />} />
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
          <Route path="/wechat/mini-tasks" element={<WechatMiniTasksPage />} />
          <Route path="/wechat/mini-profile" element={<WechatMiniProfilePage />} />
          <Route path="/wechat/mini-style" element={<WechatMiniStylePage />} />
          <Route path="/wechat/mini-ui" element={<WechatMiniUiPage />} />
          <Route path="/wechat/pickup" element={<PickupPage />} />
          <Route path="/wechat/mini-notices" element={<MiniNoticesPage />} />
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
    </BrowserRouter>
  );
}
