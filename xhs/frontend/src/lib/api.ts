import axios from "axios";
import { message } from "antd";

import { fallbackPlatforms } from "./platforms";
import type {
  AuthPayload,
  AutoTask,
  AutoTaskCreatePayload,
  AutoTaskRunResult,
  AutoTaskUpdatePayload,
  AnalyticsCommentInsight,
  AnalyticsHotTopic,
  AnalyticsReportPayload,
  AnalyticsReportResponse,
  AnalyticsTopContent,
  AppNotification,
  BenchmarkCreateDraftsResponse,
  BenchmarkOverview,
  BatchCreateDraftsPayload,
  BatchCreateDraftsResponse,
  BatchTagNotesPayload,
  BatchTagNotesResponse,
  CleanupResult,
  ComposeImagePayload,
  CreateDraftPayload,
  DashboardOverview,
  Draft,
  DescribeImagePayload,
  GenerateNotePayload,
  GenerateCoverPayload,
  GenerateImagePayload,
  GenerateImageResult,
  GeneratedImageAsset,
  GenerateTagsPayload,
  GenerateTitlePayload,
  ImageUtilityFile,
  InsCrawlJob,
  XCrawlJob,
  XPreviewResult,
  XSetting,
  InsPreviewResult,
  InsSetting,
  KeywordGroup,
  KeywordGroupDetail,
  KeywordGroupPayload,
  ModelConfig,
  ModelConfigPayload,
  ModelType,
  MonitoringNote,
  MonitoringRefreshResponse,
  MonitoringSnapshot,
  MonitoringTarget,
  MonitoringTargetPayload,
  NoteAsset,
  NoteComment,
  NotesExportPayload,
  NotesExportResponse,
  Paginated,
  PlatformAccount,
  PrivateAsset,
  PlatformMeta,
  PlatformUser,
  PublishAsset,
  PublishAssetPayload,
  PublishJob,
  PublishJobUpdatePayload,
  PolishTextPayload,
  ResizeImagePayload,
  RewriteDraftPayload,
  RunDueTasksResponse,
  SchedulerStatus,
  SavedNote,
  SaveNotesResponse,
  SendDraftToPublishPayload,
  Tag,
  HubAsset,
  HubNote,
  TrashAssetItem,
  TrashNoteItem,
  UserImageFile,
  TagPayload,
  TaskRecord,
  XhsNoteSearchResponse,
  XhsDataCrawlItem,
  XhsDataCrawlPayload,
  XhsDataCrawlResponse,
  XhsSearchOptions,
  XhsSearchNote,
  XhsQrLoginSession,
  DownloadJobRecord,
  PushRecord,
  AdminAsset,
  AdminNote,
  AdminNoteDetail,
  AdminOverview,
  AdminUserSummary,
  UserHallAuthor,
  KeywordCollectTask,
  KeywordCollectTaskPayload,
  StbAlbumOption,
  QuickSaveResponse,
  WechatAccount,
  WechatMiniProgramPreview,
  WechatMiniProgramStatus,
  WechatMiniProgramUploadResult,
  WechatMiniPageAccess,
  WechatMiniUiConfig,
  WechatMiniCapturePolicy,
  WechatMiniImageDetailConfig,
  WechatMiniImageDetailFieldDef,
  WechatMiniImageDetailFields,
  WechatMiniImageDetailStats,
  WechatMiniDownloadLookup,
  WechatMiniImageDetailAlbumConfig,
  WechatMiniPageConfig,
  WechatMiniPageDoc,
  WechatMiniPageVersion,
  WechatMiniTabConfig,
  WechatMiniTabItem,
  WechatMiniGrowthConfig,
  WechatMiniMedalAdmin,
  WechatMiniMedalInput,
  WechatMiniFrameAdmin,
  WechatMiniFrameAiImageResult,
  WechatMiniFrameInput,
  WechatMiniFrameStyle,
  WechatMiniProfileField,
  WechatMiniProfileFieldInput,
  WechatMiniAd,
  WechatUsersResponse,
  WechatAlbumBinding,
  WechatAlbumLink,
  WechatAlbumLinkEvent,
  WechatAlbumStats,
  WechatCallbackConfig,
  WechatDraft,
  WechatDraftConfig,
  WechatDraftSchedule,
  WechatDraftTaskLog,
  WechatDraftTemplate,
  WechatUsedImage,
  WechatKeyword,
  WechatMaterial,
  WechatMessage,
  WechatQrcode,
  WechatQrcodeStats,
  WechatPathMap,
  WechatPlatformImage,
  WechatPublishRecord,
  WechatSubscribeTemplate,
  WechatSubscriber,
  WechatNotification,
  WechatMiniOverview,
  WechatMiniLive,
  WechatMiniUser,
  WechatMiniUnlock,
  WechatStbImage,
  WechatAudienceDetail,
  WechatAudienceListResponse,
  WechatAudienceRecordType,
  WechatAudienceRecordsResponse,
  WechatStatsOverview,
} from "../types";

const http = axios.create({
  baseURL: "/api",
  timeout: 120000,
});

const REFRESH_TOKEN_KEY = "spider_xhs_refresh_token";
const IMP_REFRESH_KEY = "spider_xhs_impersonation_token";
let accessToken: string | null = null;
let impAccessToken: string | null = null;
let refreshInflight: Promise<string> | null = null;

function isRefreshRequest(config: { url?: string } | undefined): boolean {
  const url = String(config?.url || "");
  return url.includes("/auth/refresh") || url.includes("/auth/impersonate/refresh");
}

export type AuthCredentials = {
  username: string;
  password: string;
};

export function getAccessToken(): string | null {
  return impAccessToken || accessToken;
}

export function hasRefreshToken(): boolean {
  return Boolean(window.localStorage.getItem(REFRESH_TOKEN_KEY));
}

export function hasImpersonationToken(): boolean {
  return Boolean(window.localStorage.getItem(IMP_REFRESH_KEY));
}

export function isImpersonating(): boolean {
  return Boolean(impAccessToken || window.localStorage.getItem(IMP_REFRESH_KEY));
}

function getRefreshToken(): string | null {
  return window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

function getImpRefreshToken(): string | null {
  return window.localStorage.getItem(IMP_REFRESH_KEY);
}

function setAccessToken(token: string | null): void {
  accessToken = token;
}

function setImpAccessToken(token: string | null): void {
  impAccessToken = token;
}

function persistAuthPayload(payload: AuthPayload): AuthPayload {
  setImpAccessToken(null);
  window.localStorage.removeItem(IMP_REFRESH_KEY);
  setAccessToken(payload.access_token);
  if (payload.refresh_token) {
    window.localStorage.setItem(REFRESH_TOKEN_KEY, payload.refresh_token);
  }
  return payload;
}

export function clearAuthTokens(): void {
  setAccessToken(null);
  setImpAccessToken(null);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
  window.localStorage.removeItem(IMP_REFRESH_KEY);
}

export function clearImpersonationTokens(): void {
  setImpAccessToken(null);
  window.localStorage.removeItem(IMP_REFRESH_KEY);
}

function activeAuthorizationToken(): string | null {
  if (isImpersonating()) {
    return impAccessToken;
  }
  return accessToken;
}

http.interceptors.request.use((config) => {
  const token = activeAuthorizationToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config as typeof error.config & { _authRetry?: boolean; _silent?: boolean };
    if (
      error.response?.status !== 401 ||
      originalRequest?._authRetry ||
      isRefreshRequest(originalRequest) ||
      !(isImpersonating() ? getImpRefreshToken() : getRefreshToken())
    ) {
      const status = error.response?.status;
      const detail = error.response?.data?.detail;
      let msg = typeof detail === "string" ? detail : "请求失败，请稍后重试";
      if (status === 502 || status === 503 || status === 504) {
        msg = typeof detail === "string" && detail ? detail : "系统正在升级维护中，请稍后再试";
        error.message = msg;
      }
      if (!originalRequest?._silent) {
        message.error(msg);
      }
      return Promise.reject(error);
    }

    originalRequest._authRetry = true;
    try {
      const token = await refreshAccessToken();
      originalRequest.headers.Authorization = `Bearer ${token}`;
      return http(originalRequest);
    } catch (refreshError) {
      if (isImpersonating()) {
        clearImpersonationTokens();
        message.error("切换会话已过期，请重新进入");
      } else {
        clearAuthTokens();
        message.error("登录已过期，请重新登录");
      }
      return Promise.reject(refreshError);
    }
  }
);

export async function login(credentials: AuthCredentials): Promise<AuthPayload> {
  const response = await http.post<AuthPayload>("/auth/login", credentials);
  return persistAuthPayload(response.data);
}

export async function register(credentials: AuthCredentials): Promise<AuthPayload> {
  const response = await http.post<AuthPayload>("/auth/register", credentials);
  return persistAuthPayload(response.data);
}

export async function refreshAccessToken(): Promise<string> {
  if (refreshInflight) {
    return refreshInflight;
  }
  refreshInflight = doRefreshAccessToken().finally(() => {
    refreshInflight = null;
  });
  return refreshInflight;
}

async function doRefreshAccessToken(): Promise<string> {
  if (isImpersonating()) {
    const refreshToken = getImpRefreshToken();
    if (!refreshToken) {
      throw new Error("Missing impersonation refresh token");
    }
    const response = await http.post<{ access_token: string; token_type: "bearer" }>(
      "/auth/impersonate/refresh",
      { refresh_token: refreshToken },
      { _silent: true } as Record<string, unknown>
    );
    setImpAccessToken(response.data.access_token);
    return response.data.access_token;
  }

  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    throw new Error("Missing refresh token");
  }

  const response = await http.post<{ access_token: string; token_type: "bearer" }>(
    "/auth/refresh",
    { refresh_token: refreshToken },
    { _silent: true } as Record<string, unknown>
  );
  setAccessToken(response.data.access_token);
  return response.data.access_token;
}

export async function fetchMe(): Promise<PlatformUser> {
  const response = await http.get<PlatformUser>("/auth/me");
  return response.data;
}

export async function bootstrapAuth(): Promise<PlatformUser | null> {
  if (hasImpersonationToken()) {
    try {
      if (!impAccessToken) {
        await refreshAccessToken();
      }
      return await fetchMe();
    } catch {
      clearImpersonationTokens();
    }
  }
  if (!accessToken && hasRefreshToken()) {
    await refreshAccessToken();
  }
  if (!accessToken) {
    return null;
  }
  return fetchMe();
}

export type ImpersonationPayload = {
  access_token: string;
  refresh_token?: string | null;
  token_type: string;
  user: PlatformUser;
  actor?: PlatformUser | null;
};

export async function enterImpersonation(userId: number): Promise<ImpersonationPayload> {
  const response = await http.post<ImpersonationPayload>("/auth/impersonate", { user_id: userId });
  const data = response.data;
  setImpAccessToken(data.access_token);
  if (data.refresh_token) {
    window.localStorage.setItem(IMP_REFRESH_KEY, data.refresh_token);
  }
  return data;
}

export async function exitImpersonation(): Promise<PlatformUser | null> {
  clearImpersonationTokens();
  accessToken = null;
  if (!hasRefreshToken()) {
    return null;
  }
  await refreshAccessToken();
  return fetchMe();
}

export async function logout(): Promise<void> {
  try {
    await http.post("/auth/logout");
  } finally {
    clearAuthTokens();
  }
}

export async function fetchPlatforms(): Promise<PlatformMeta[]> {
  try {
    const response = await http.get<Paginated<PlatformMeta>>("/platforms");
    return response.data.items;
  } catch {
    return fallbackPlatforms;
  }
}

export async function fetchXhsOverview(): Promise<DashboardOverview> {
  const response = await http.get<DashboardOverview>("/xhs/analytics/overview");
  return response.data;
}

export type DouyinOverview = {
  platform: string;
  today_crawls: number;
  saved_notes: number;
  video_count: number;
  image_count: number;
  healthy_accounts: number;
  at_risk_accounts: number;
  total_engagement: number;
  top_authors: { author_name: string; note_count: number }[];
  recent_activity: { type: string; title: string; status: string }[];
};

export async function fetchDouyinOverview(): Promise<DouyinOverview> {
  const response = await http.get<DouyinOverview>("/douyin/analytics/overview");
  return response.data;
}

export async function fetchXhsTopContent(): Promise<{ items: AnalyticsTopContent[] }> {
  const response = await http.get<{ items: AnalyticsTopContent[] }>("/xhs/analytics/top-content");
  return response.data;
}

export async function fetchXhsHotTopics(): Promise<{ items: AnalyticsHotTopic[] }> {
  const response = await http.get<{ items: AnalyticsHotTopic[] }>("/xhs/analytics/hot-topics");
  return response.data;
}

export async function fetchXhsCommentInsights(): Promise<AnalyticsCommentInsight> {
  const response = await http.get<AnalyticsCommentInsight>("/xhs/analytics/comment-insights");
  return response.data;
}

export async function fetchXhsBenchmarks(): Promise<BenchmarkOverview> {
  const response = await http.get<BenchmarkOverview>("/xhs/analytics/benchmarks");
  return response.data;
}

export async function createBenchmarkDrafts(targetId: number, limit = 5): Promise<BenchmarkCreateDraftsResponse> {
  const response = await http.post<BenchmarkCreateDraftsResponse>(
    `/xhs/analytics/benchmarks/${targetId}/create-drafts`,
    null,
    { params: { limit } }
  );
  return response.data;
}

export async function createXhsAnalyticsReport(
  payload: AnalyticsReportPayload = { format: "json" }
): Promise<AnalyticsReportResponse> {
  const response = await http.post<AnalyticsReportResponse>("/xhs/analytics/reports", payload);
  return response.data;
}

export async function fetchAccounts(platform = "xhs"): Promise<PlatformAccount[]> {
  const response = await http.get<Paginated<PlatformAccount>>("/accounts", { params: { platform } });
  return response.data.items;
}

export type SavedNoteFilters = {
  platform?: string;
  q?: string;
  tag_id?: number;
  has_assets?: boolean;
  has_comments?: boolean;
  cloud_marked?: boolean;
  stb_pushed?: boolean;
  source?: string;
  order?: "newest" | "oldest";
  page?: number;
  page_size?: number;
  user_id?: number;
};

export async function fetchSavedNoteIds(platform = "xhs"): Promise<string[]> {
  const response = await http.get<{ items: string[] }>("/notes/ids", { params: { platform } });
  return response.data.items;
}

export async function fetchSavedNotes(platformOrFilters: string | SavedNoteFilters = "xhs"): Promise<Paginated<SavedNote>> {
  const filters = typeof platformOrFilters === "string" ? { platform: platformOrFilters } : platformOrFilters;
  const params = {
    platform: filters.platform ?? (filters.source ? undefined : "xhs"),
    q: filters.q || undefined,
    tag_id: filters.tag_id,
    has_assets: filters.has_assets,
    has_comments: filters.has_comments,
    cloud_marked: filters.cloud_marked,
    stb_pushed: filters.stb_pushed,
    source: filters.source || undefined,
    order: filters.order,
    page: filters.page,
    page_size: filters.page_size,
    user_id: filters.user_id,
  };
  const response = await http.get<Paginated<SavedNote>>("/notes", { params });
  return response.data;
}

export async function fetchSavedNote(noteId: number, silent = false): Promise<SavedNote> {
  const response = await http.get<SavedNote>(`/notes/${noteId}`, { _silent: silent } as never);
  return response.data;
}

export async function fetchSavedNoteAssets(noteId: number): Promise<Paginated<NoteAsset>> {
  const response = await http.get<Paginated<NoteAsset>>(`/notes/${noteId}/assets`);
  return response.data;
}

export async function addNoteAsset(noteId: number, payload: { asset_type: string; url?: string; local_path?: string }): Promise<NoteAsset> {
  const response = await http.post<NoteAsset>(`/notes/${noteId}/assets`, payload);
  return response.data;
}

export async function deleteNoteAsset(noteId: number, assetId: number): Promise<{ id: number; notes_deleted?: number; status?: string }> {
  const response = await http.delete<{ id: number; notes_deleted?: number; status?: string }>(`/notes/${noteId}/assets/${assetId}`);
  return response.data;
}

export async function batchDeleteNoteAssets(assetIds: number[]): Promise<{ deleted: number; notes_deleted?: number; trashed_note_ids?: number[]; asset_ids?: number[]; status?: string }> {
  const response = await http.post<{ deleted: number; notes_deleted?: number; trashed_note_ids?: number[]; asset_ids?: number[]; status?: string }>("/notes/assets/batch-delete", { asset_ids: assetIds });
  return response.data;
}

export async function batchPrivateNoteAssets(assetIds: number[], isPrivate = true): Promise<{ updated: number; matched: number; private: boolean }> {
  const response = await http.post<{ updated: number; matched: number; private: boolean }>("/notes/assets/batch-private", { asset_ids: assetIds, private: isPrivate });
  return response.data;
}

export async function setAssetPrivate(assetId: number, isPrivate: boolean): Promise<void> {
  await http.post(`/notes/assets/${assetId}/private`, { private: isPrivate });
}

export async function fetchPrivateAssets(page = 1, pageSize = 60): Promise<Paginated<PrivateAsset>> {
  const response = await http.get<Paginated<PrivateAsset>>("/notes/private-assets", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function reorderNoteAssets(noteId: number, assetIds: number[]): Promise<void> {
  await http.put(`/notes/${noteId}/assets/reorder`, { asset_ids: assetIds });
}

export async function fetchSavedNoteComments(noteId: number, page = 1): Promise<Paginated<NoteComment>> {
  const response = await http.get<Paginated<NoteComment>>(`/notes/${noteId}/comments`, {
    params: { page, page_size: 50 }
  });
  return response.data;
}

export async function deleteSavedNote(noteId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/notes/${noteId}`);
  return response.data;
}

export async function batchDeleteSavedNotes(noteIds: number[]): Promise<{ deleted: number; ids: number[]; status: string }> {
  const response = await http.post<{ deleted: number; ids: number[]; status: string }>("/notes/batch-delete", { note_ids: noteIds });
  return response.data;
}

export async function fetchTrash(
  kind: "note" | "asset",
  params?: { page?: number; page_size?: number; platform?: string }
): Promise<Paginated<TrashNoteItem | TrashAssetItem>> {
  const response = await http.get<Paginated<TrashNoteItem | TrashAssetItem>>("/trash", {
    params: { kind, ...params }
  });
  return response.data;
}

export async function restoreTrashNote(noteId: number): Promise<{ id: number; status: string }> {
  const response = await http.post<{ id: number; status: string }>(`/trash/note/${noteId}/restore`);
  return response.data;
}

export async function restoreTrashAsset(assetId: number): Promise<{ id: number; status: string }> {
  const response = await http.post<{ id: number; status: string }>(`/trash/asset/${assetId}/restore`);
  return response.data;
}

export async function purgeTrashNote(noteId: number): Promise<{ id: number; status: string; result: CleanupResult }> {
  const response = await http.delete<{ id: number; status: string; result: CleanupResult }>(`/trash/note/${noteId}`);
  return response.data;
}

export async function purgeTrashAsset(assetId: number): Promise<{ id: number; status: string; result: CleanupResult }> {
  const response = await http.delete<{ id: number; status: string; result: CleanupResult }>(`/trash/asset/${assetId}`);
  return response.data;
}

export async function clearTrash(): Promise<{
  succeeded: number;
  failed: number;
  reasons: string[];
  cleared_at: string;
}> {
  const response = await http.post<{ succeeded: number; failed: number; reasons: string[]; cleared_at: string }>(
    "/trash/clear"
  );
  return response.data;
}

export async function fetchHubAssets(params?: {
  page?: number;
  page_size?: number;
  platform?: string;
  asset_type?: string;
  cloud_marked?: boolean;
  stb_pushed?: boolean;
}): Promise<Paginated<HubAsset>> {
  const response = await http.get<Paginated<HubAsset>>("/hub/assets", { params });
  return response.data;
}

export async function fetchHubNotes(params?: {
  page?: number;
  page_size?: number;
  platform?: string;
  q?: string;
}): Promise<Paginated<HubNote>> {
  const response = await http.get<Paginated<HubNote>>("/hub/notes", { params });
  return response.data;
}

export async function fetchTags(): Promise<Paginated<Tag>> {
  const response = await http.get<Paginated<Tag>>("/tags");
  return response.data;
}

export async function createTag(payload: TagPayload): Promise<Tag> {
  const response = await http.post<Tag>("/tags", payload);
  return response.data;
}

export async function batchTagNotes(payload: BatchTagNotesPayload): Promise<BatchTagNotesResponse> {
  const response = await http.post<BatchTagNotesResponse>("/notes/batch-tag", payload);
  return response.data;
}

export async function batchCreateDraftsFromNotes(
  payload: BatchCreateDraftsPayload
): Promise<BatchCreateDraftsResponse> {
  const response = await http.post<BatchCreateDraftsResponse>("/notes/batch-create-drafts", payload);
  return response.data;
}

export async function exportSavedNotes(payload: NotesExportPayload): Promise<NotesExportResponse> {
  const response = await http.post<NotesExportResponse>("/notes/export", payload);
  return response.data;
}

export async function downloadExportFile(downloadUrl: string, fileName: string): Promise<void> {
  const endpoint = downloadUrl.startsWith("/api") ? downloadUrl.slice(4) : downloadUrl;
  const response = await http.get<Blob>(endpoint, { responseType: "blob" });
  const objectUrl = window.URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(objectUrl);
}

export async function downloadMediaFile(downloadUrl: string, fileName: string): Promise<void> {
  return downloadExportFile(downloadUrl, fileName);
}

export type UploadedFile = {
  file_name: string;
  file_path: string;
  download_url: string;
  asset_type: "image" | "video";
  size: number;
};

export async function uploadAssetFile(file: File): Promise<UploadedFile> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await http.post<UploadedFile>("/files/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120000,
  });
  return response.data;
}

export async function createMediaObjectUrl(downloadUrl: string): Promise<string> {
  const endpoint = downloadUrl.startsWith("/api") ? downloadUrl.slice(4) : downloadUrl;
  const response = await http.get<Blob>(endpoint, { responseType: "blob" });
  return window.URL.createObjectURL(response.data);
}

export async function searchXhsNotes(payload: XhsSearchOptions): Promise<XhsNoteSearchResponse> {
  const response = await http.post<XhsNoteSearchResponse>("/xhs/pc/search/notes", payload);
  return response.data;
}

export async function crawlXhsDataStream(
  payload: XhsDataCrawlPayload,
  onItem: (index: number, item: XhsDataCrawlItem) => void,
  onProgress?: (message: string) => void,
  onError?: (message: string) => void,
): Promise<{ total: number; success_count: number; failed_count: number }> {
  const token = getAccessToken();
  const response = await fetch("/api/xhs/crawl/data", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error((body as { detail?: string }).detail || `HTTP ${response.status}`);
  }
  const reader = response.body?.getReader();
  if (!reader) throw new Error("No response stream");
  const decoder = new TextDecoder();
  let buffer = "";
  let result = { total: 0, success_count: 0, failed_count: 0 };
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      try {
        const event = JSON.parse(line.slice(6));
        if (event.type === "item") onItem(event.index, event.item);
        else if (event.type === "progress") onProgress?.(event.message);
        else if (event.type === "error") onError?.(event.message);
        else if (event.type === "done") result = { total: event.total, success_count: event.success_count, failed_count: event.failed_count };
      } catch { /* skip malformed events */ }
    }
  }
  return result;
}

export async function saveXhsCrawlResult(
  accountId: number,
  note: XhsSearchNote,
): Promise<{ saved: number; already: boolean; note_id: string }> {
  const response = await http.post("/xhs/crawl/save-result", { account_id: accountId, note });
  return response.data;
}

export async function fetchXhsNoteDetail(payload: { account_id: number; url: string }): Promise<XhsSearchNote> {
  const response = await http.post<XhsSearchNote>("/xhs/pc/notes/detail", payload);
  return response.data;
}

export async function fetchXhsNoteComments(payload: {
  account_id: number;
  note_url: string;
}): Promise<Paginated<NoteComment>> {
  const response = await http.post<{ total: number; items: NoteComment[] }>("/xhs/pc/notes/comments", payload);
  return {
    total: response.data.total,
    page: 1,
    page_size: response.data.items.length,
    items: response.data.items
  };
}

export async function saveXhsNotesToLibrary(payload: {
  account_id: number;
  notes: XhsSearchNote[];
}): Promise<SaveNotesResponse> {
  const response = await http.post<SaveNotesResponse>("/notes/batch-save", payload);
  return response.data;
}

export async function createDraftFromNote(payload: CreateDraftPayload): Promise<Draft> {
  const response = await http.post<Draft>("/drafts", payload);
  return response.data;
}

export async function fetchDrafts(platform = "xhs"): Promise<Paginated<Draft>> {
  const response = await http.get<Paginated<Draft>>("/drafts", { params: { platform } });
  return response.data;
}

export async function updateDraft(draftId: number, payload: { title?: string; body?: string; tags?: { id?: string; name: string }[] }): Promise<Draft> {
  const response = await http.patch<Draft>(`/drafts/${draftId}`, payload);
  return response.data;
}

export async function deleteDraft(draftId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/drafts/${draftId}`);
  return response.data;
}

export type DraftAsset = {
  id: number;
  draft_id: number;
  asset_type: "image" | "video" | string;
  url: string;
  local_path: string;
  sort_order: number;
};

export async function fetchDraftAssets(draftId: number): Promise<{ items: DraftAsset[] }> {
  const response = await http.get<{ items: DraftAsset[] }>(`/drafts/${draftId}/assets`);
  return response.data;
}

export async function addDraftAsset(draftId: number, payload: { asset_type: string; url?: string; local_path?: string }): Promise<DraftAsset> {
  const response = await http.post<DraftAsset>(`/drafts/${draftId}/assets`, payload);
  return response.data;
}

export async function deleteDraftAsset(draftId: number, assetId: number): Promise<void> {
  await http.delete(`/drafts/${draftId}/assets/${assetId}`);
}

export async function updateDraftAsset(draftId: number, assetId: number, payload: { url?: string; local_path?: string }): Promise<DraftAsset> {
  const response = await http.patch<DraftAsset>(`/drafts/${draftId}/assets/${assetId}`, payload);
  return response.data;
}

export async function reorderDraftAssets(draftId: number, assetIds: number[]): Promise<void> {
  await http.put(`/drafts/${draftId}/assets/reorder`, { asset_ids: assetIds });
}

export async function sendDraftToPublish(draftId: number, payload: SendDraftToPublishPayload): Promise<PublishJob> {
  const response = await http.post<PublishJob>(`/drafts/${draftId}/send-to-publish`, payload);
  return response.data;
}

export async function rewriteDraftWithAi(payload: RewriteDraftPayload): Promise<Draft> {
  const response = await http.post<Draft>("/ai/rewrite-note", payload);
  return response.data;
}

export async function generateNoteWithAi(payload: GenerateNotePayload): Promise<Draft> {
  const response = await http.post<Draft>("/ai/generate-note", payload);
  return response.data;
}

export async function generateTitleOptions(payload: GenerateTitlePayload): Promise<{ items: string[] }> {
  const response = await http.post<{ items: string[] }>("/ai/generate-title", payload);
  return response.data;
}

export async function generateTagOptions(payload: GenerateTagsPayload): Promise<{ items: string[] }> {
  const response = await http.post<{ items: string[] }>("/ai/generate-tags", payload);
  return response.data;
}

export async function polishTextWithAi(payload: PolishTextPayload): Promise<{ text: string }> {
  const response = await http.post<{ text: string }>("/ai/polish-text", payload);
  return response.data;
}

export async function fetchGeneratedImageAssets(): Promise<Paginated<GeneratedImageAsset>> {
  const response = await http.get<Paginated<GeneratedImageAsset>>("/ai/images/assets");
  return response.data;
}

export async function deleteGeneratedImageAsset(assetId: number): Promise<void> {
  await http.delete(`/ai/images/assets/${assetId}`);
}

export async function deleteUserImage(fileName: string): Promise<void> {
  await http.delete(`/files/images/${fileName}`);
}

export async function generateCoverWithAi(payload: GenerateCoverPayload): Promise<GeneratedImageAsset> {
  const response = await http.post<GeneratedImageAsset>("/ai/images/generate-cover", payload);
  return response.data;
}

export async function generateImageWithAi(payload: GenerateImagePayload): Promise<GenerateImageResult> {
  const response = await http.post<GenerateImageResult>("/ai/images/generate", payload, { timeout: 180000 });
  return response.data;
}

export async function fetchUserImages(): Promise<{ items: UserImageFile[] }> {
  const response = await http.get<{ items: UserImageFile[] }>("/files/images");
  return response.data;
}

export async function describeImageWithAi(payload: DescribeImagePayload): Promise<{ text: string }> {
  const response = await http.post<{ text: string }>("/ai/images/describe", payload);
  return response.data;
}

export async function composeImageUtility(payload: ComposeImagePayload): Promise<ImageUtilityFile> {
  const response = await http.post<ImageUtilityFile>("/files/images/compose", payload);
  return response.data;
}

export async function resizeImageUtility(payload: ResizeImagePayload): Promise<ImageUtilityFile> {
  const response = await http.post<ImageUtilityFile>("/files/images/resize", payload);
  return response.data;
}

export async function fetchModelConfigs(modelType?: ModelType): Promise<Paginated<ModelConfig>> {
  const response = await http.get<Paginated<ModelConfig>>("/model-configs", {
    params: modelType ? { model_type: modelType } : undefined
  });
  return response.data;
}

export async function createModelConfig(payload: ModelConfigPayload): Promise<ModelConfig> {
  const response = await http.post<ModelConfig>("/model-configs", payload);
  return response.data;
}

export async function setDefaultModelConfig(configId: number): Promise<ModelConfig> {
  const response = await http.post<ModelConfig>(`/model-configs/${configId}/set-default`);
  return response.data;
}

export async function updateModelConfig(configId: number, payload: Partial<ModelConfigPayload>): Promise<ModelConfig> {
  const response = await http.patch<ModelConfig>(`/model-configs/${configId}`, payload);
  return response.data;
}

export async function testModelConfig(configId: number): Promise<{ id: number; status: string; message: string }> {
  const response = await http.post<{ id: number; status: string; message: string }>(`/model-configs/${configId}/test`);
  return response.data;
}

export async function deleteModelConfig(configId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/model-configs/${configId}`);
  return response.data;
}

export async function fetchTasks(platform?: string): Promise<Paginated<TaskRecord>> {
  const response = await http.get<Paginated<TaskRecord>>("/tasks", {
    params: platform ? { platform } : undefined
  });
  return response.data;
}

export async function fetchSchedulerStatus(): Promise<SchedulerStatus> {
  const response = await http.get<SchedulerStatus>("/tasks/scheduler/status");
  return response.data;
}

export async function cancelTask(taskId: number): Promise<TaskRecord> {
  const response = await http.post<TaskRecord>(`/tasks/${taskId}/cancel`);
  return response.data;
}

export async function retryTask(taskId: number): Promise<TaskRecord> {
  const response = await http.post<TaskRecord>(`/tasks/${taskId}/retry`);
  return response.data;
}

export async function runDueTasks(platform = "xhs"): Promise<RunDueTasksResponse> {
  const response = await http.post<RunDueTasksResponse>("/tasks/run-due", null, { params: { platform } });
  return response.data;
}

export async function fetchMonitoringTargets(): Promise<Paginated<MonitoringTarget>> {
  const response = await http.get<Paginated<MonitoringTarget>>("/xhs/monitoring/targets");
  return response.data;
}

export async function createMonitoringTarget(payload: MonitoringTargetPayload): Promise<MonitoringTarget> {
  const response = await http.post<MonitoringTarget>("/xhs/monitoring/targets", payload);
  return response.data;
}

export async function updateMonitoringTarget(
  targetId: number,
  payload: Partial<MonitoringTargetPayload>
): Promise<MonitoringTarget> {
  const response = await http.patch<MonitoringTarget>(`/xhs/monitoring/targets/${targetId}`, payload);
  return response.data;
}

export async function deleteMonitoringTarget(targetId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/xhs/monitoring/targets/${targetId}`);
  return response.data;
}

export async function refreshMonitoringTarget(targetId: number): Promise<MonitoringRefreshResponse> {
  const response = await http.post<MonitoringRefreshResponse>(`/xhs/monitoring/targets/${targetId}/refresh`);
  return response.data;
}

export async function fetchMonitoringSnapshots(targetId: number): Promise<{ target_id: number; items: MonitoringSnapshot[] }> {
  const response = await http.get<{ target_id: number; items: MonitoringSnapshot[] }>(
    `/xhs/monitoring/targets/${targetId}/snapshots`
  );
  return response.data;
}

export async function fetchMonitoringTargetNotes(targetId: number): Promise<{ target_id: number; items: MonitoringNote[] }> {
  const response = await http.get<{ target_id: number; items: MonitoringNote[] }>(
    `/xhs/monitoring/targets/${targetId}/notes`
  );
  return response.data;
}

export async function fetchKeywordGroups(platform = "xhs"): Promise<Paginated<KeywordGroup>> {
  const response = await http.get<Paginated<KeywordGroup>>("/keyword-groups", { params: { platform } });
  return response.data;
}

export async function createKeywordGroup(payload: KeywordGroupPayload): Promise<KeywordGroup> {
  const response = await http.post<KeywordGroup>("/keyword-groups", payload);
  return response.data;
}

export async function fetchKeywordGroup(groupId: number): Promise<KeywordGroupDetail> {
  const response = await http.get<KeywordGroupDetail>(`/keyword-groups/${groupId}`);
  return response.data;
}

export async function updateKeywordGroup(
  groupId: number,
  payload: Partial<KeywordGroupPayload>
): Promise<KeywordGroup> {
  const response = await http.patch<KeywordGroup>(`/keyword-groups/${groupId}`, payload);
  return response.data;
}

export async function deleteKeywordGroup(groupId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/keyword-groups/${groupId}`);
  return response.data;
}

export async function fetchPublishJobs(platform = "xhs"): Promise<Paginated<PublishJob>> {
  const response = await http.get<Paginated<PublishJob>>("/publish/jobs", { params: { platform } });
  return response.data;
}

export async function fetchPublishJob(jobId: number): Promise<PublishJob> {
  const response = await http.get<PublishJob>(`/publish/jobs/${jobId}`);
  return response.data;
}

export async function updatePublishJob(jobId: number, payload: PublishJobUpdatePayload): Promise<PublishJob> {
  const response = await http.patch<PublishJob>(`/publish/jobs/${jobId}`, payload);
  return response.data;
}

export async function publishJobToCreator(jobId: number): Promise<PublishJob> {
  const response = await http.post<PublishJob>(`/publish/jobs/${jobId}/publish`);
  return response.data;
}

export async function retryPublishJob(jobId: number): Promise<PublishJob> {
  const response = await http.post<PublishJob>(`/publish/jobs/${jobId}/retry`);
  return response.data;
}

export async function cancelPublishJob(jobId: number): Promise<PublishJob> {
  const response = await http.post<PublishJob>(`/publish/jobs/${jobId}/cancel`);
  return response.data;
}

export async function deletePublishJob(jobId: number): Promise<void> {
  await http.delete(`/publish/jobs/${jobId}`);
}

export async function fetchPublishAssets(jobId: number): Promise<Paginated<PublishAsset>> {
  const response = await http.get<Paginated<PublishAsset>>(`/publish/jobs/${jobId}/assets`);
  return response.data;
}

export async function addPublishAsset(jobId: number, payload: PublishAssetPayload): Promise<PublishAsset> {
  const response = await http.post<PublishAsset>(`/publish/jobs/${jobId}/assets`, payload);
  return response.data;
}

export async function deletePublishAsset(assetId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/publish/assets/${assetId}`);
  return response.data;
}

export async function uploadPublishAsset(assetId: number): Promise<PublishAsset> {
  const response = await http.post<PublishAsset>(`/publish/assets/${assetId}/upload`);
  return response.data;
}

export async function importXhsCookieAccount(payload: {
  sub_type: "pc" | "creator";
  cookie_string: string;
  sync_creator?: boolean;
}): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>("/accounts/import-cookie", {
    platform: "xhs",
    ...payload
  });
  return response.data;
}

export async function checkAccount(accountId: number): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/accounts/${accountId}/check`);
  return response.data;
}

export async function deleteAccount(accountId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/accounts/${accountId}`);
  return response.data;
}

export async function createXhsPcQrLoginSession(payload?: {
  sync_creator?: boolean;
}): Promise<XhsQrLoginSession> {
  const response = await http.post<XhsQrLoginSession>("/xhs/login-sessions/pc/qrcode", payload ?? {});
  return response.data;
}

export async function createXhsCreatorQrLoginSession(): Promise<XhsQrLoginSession> {
  const response = await http.post<XhsQrLoginSession>("/xhs/login-sessions/creator/qrcode");
  return response.data;
}

export async function pollXhsLoginSession(sessionId: number): Promise<XhsQrLoginSession> {
  const response = await http.get<XhsQrLoginSession>(`/xhs/login-sessions/${sessionId}`);
  return response.data;
}

export async function sendXhsPhoneCode(payload: {
  sub_type: "pc" | "creator";
  phone: string;
  sync_creator?: boolean;
}): Promise<{ session_id: number; status: string; message: string }> {
  const response = await http.post<{ session_id: number; status: string; message: string }>(
    `/xhs/login-sessions/${payload.sub_type}/phone/send-code`,
    { phone: payload.phone, sync_creator: payload.sync_creator }
  );
  return response.data;
}

export async function confirmXhsPhoneLogin(payload: {
  sub_type: "pc" | "creator";
  session_id: number;
  phone: string;
  code: string;
  sync_creator?: boolean;
}): Promise<XhsQrLoginSession> {
  const response = await http.post<XhsQrLoginSession>(`/xhs/login-sessions/${payload.sub_type}/phone/confirm`, {
    session_id: payload.session_id,
    phone: payload.phone,
    code: payload.code,
    sync_creator: payload.sync_creator
  });
  return response.data;
}

export async function fetchNotifications(params?: { unread?: boolean; page?: number; page_size?: number }): Promise<Paginated<AppNotification>> {
  const response = await http.get<Paginated<AppNotification>>("/notifications", { params });
  return response.data;
}

export async function markNotificationRead(id: number): Promise<AppNotification> {
  const response = await http.post<AppNotification>(`/notifications/${id}/read`);
  return response.data;
}

export async function markAllNotificationsRead(): Promise<{ marked: number }> {
  const response = await http.post<{ marked: number }>("/notifications/read-all");
  return response.data;
}

// Auto Tasks (Auto Operations)

export async function fetchAutoTasks(): Promise<Paginated<AutoTask>> {
  const response = await http.get<Paginated<AutoTask>>("/auto-tasks");
  return response.data;
}

export async function createAutoTask(payload: AutoTaskCreatePayload): Promise<AutoTask> {
  const response = await http.post<AutoTask>("/auto-tasks", payload);
  return response.data;
}

export async function updateAutoTask(taskId: number, payload: AutoTaskUpdatePayload): Promise<AutoTask> {
  const response = await http.patch<AutoTask>(`/auto-tasks/${taskId}`, payload);
  return response.data;
}

export async function deleteAutoTask(taskId: number): Promise<{ id: number; status: string }> {
  const response = await http.delete<{ id: number; status: string }>(`/auto-tasks/${taskId}`);
  return response.data;
}

export async function runAutoTask(taskId: number): Promise<AutoTaskRunResult> {
  const response = await http.post<AutoTaskRunResult>(`/auto-tasks/${taskId}/run`);
  return response.data;
}

export type StbPushResult = {
  pushed: number;
  skipped: number;
  failed: number;
  queued?: number;
  intermediate?: boolean;
  album_id: string;
  notes_count: number;
  video_direct?: { created?: number; skipped?: number; failed?: number; notes?: number; error?: string };
};

export async function pushNotesToStb(payload: {
  note_ids?: number[];
  images?: { note_id: number; urls: string[]; asset_ids?: number[] }[];
  album_name?: string;
  album_id?: string;
}): Promise<StbPushResult> {
  const response = await http.post("/xhs/crawl/push-notes", payload, { timeout: 300000 });
  return response.data;
}

/** 推送结果文案：图片走中间库计数，视频走直推计数，不再用一个「中间库」提示盖住视频结果。 */
export function formatStbPushMsg(result: StbPushResult, albumLabel: string): string {
  if (result.intermediate) {
    const parts: string[] = [];
    if (result.queued) {
      parts.push(`图片已加入中间库 ${result.queued} 张（每日自动补入公共分享相册）`);
    }
    const created = result.pushed || 0;
    const skipped = result.skipped || 0;
    const failed = result.failed || 0;
    if (created || skipped || failed) {
      parts.push(`视频已直推相册【${albumLabel || result.album_id}】：新增 ${created}，跳过 ${skipped}，失败 ${failed}`);
    }
    if (!parts.length) {
      return "没有新增可推送的媒体（图片与视频均已存在）";
    }
    return parts.join("；");
  }
  return `已推送至相册【${albumLabel || result.album_id}】：新增 ${result.pushed}，跳过 ${result.skipped}，失败 ${result.failed}`;
}

export async function fetchDownloadJobs(params?: { page?: number; page_size?: number; status?: string; platform?: string; source?: string }): Promise<Paginated<DownloadJobRecord>> {
  const r = await http.get("/notes/download-jobs", { params });
  return r.data;
}

export async function retryDownloadJob(jobId: number, force = false): Promise<{ ok: boolean; job_id: number }> {
  const r = await http.post(`/notes/download-jobs/${jobId}/retry`, null, { params: { force } });
  return r.data;
}

export async function cloudMarkAssets(payload: { asset_ids?: number[]; note_ids?: number[] }): Promise<{ submitted: boolean; pending: number; reason?: string }> {
  const r = await http.post<{ submitted: boolean; pending: number; reason?: string }>("/notes/assets/cloud-mark", payload);
  return r.data;
}

export async function browserTransferAssets(assetIds: number[]): Promise<{ total: number; items: { asset_id: number; url: string }[] }> {
  const r = await http.post<{ total: number; items: { asset_id: number; url: string }[] }>("/notes/assets/browser-transfer", { asset_ids: assetIds });
  return r.data;
}

export async function browserFetchAssets(assetIds: number[]): Promise<{ queued: number }> {
  const r = await http.post<{ queued: number }>("/notes/assets/browser-fetch", { asset_ids: assetIds });
  return r.data;
}

export async function ingestAssetFile(assetId: number, blob: Blob, fileName = "asset.bin", submitCloud = true): Promise<{ ok: boolean; local_path: string; cloud_submitted: boolean }> {
  const form = new FormData();
  form.append("file", blob, fileName);
  const r = await http.post<{ ok: boolean; local_path: string; cloud_submitted: boolean }>(`/notes/assets/ingest?asset_id=${assetId}&submit_cloud=${submitCloud}`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return r.data;
}

export async function refreshImageUrl(url: string): Promise<{ ok: boolean; url?: string; error?: string }> {
  const r = await http.post<{ ok: boolean; url?: string; error?: string }>("/notes/assets/refresh-by-url", { url });
  return r.data;
}

export async function refreshAssetUrl(assetId: number): Promise<{ ok: boolean; url?: string; error?: string }> {
  const r = await http.post<{ ok: boolean; url?: string; error?: string }>(`/notes/assets/${assetId}/refresh-url`, {});
  return r.data;
}

export type AssetSourceKind = "dynamic" | "r2" | "tele";

export async function resolveAssetSource(
  assetId: number,
  source: AssetSourceKind,
): Promise<{ ok: boolean; url?: string; error?: string; source?: string; via?: string }> {
  const r = await http.post<{ ok: boolean; url?: string; error?: string; source?: string; via?: string }>(
    `/notes/assets/${assetId}/resolve-source`,
    { source },
  );
  return r.data;
}

export async function fetchPushRecords(params?: { page?: number; page_size?: number }): Promise<Paginated<PushRecord>> {
  const r = await http.get("/notes/push-records", { params });
  return r.data;
}

export async function fetchUserHall(params?: { page?: number; page_size?: number; q?: string; platform?: string }): Promise<Paginated<UserHallAuthor>> {
  const r = await http.get("/notes/user-hall", { params });
  return r.data;
}

export async function fetchAuthorNotes(authorName: string, params?: { page?: number; page_size?: number }): Promise<Paginated<SavedNote>> {
  const r = await http.get(`/notes/authors/${encodeURIComponent(authorName)}/notes`, { params });
  return r.data;
}

export async function fetchKeywordCollectTasks(params?: { page?: number; page_size?: number }): Promise<Paginated<KeywordCollectTask>> {
  const r = await http.get("/keyword-collect", { params });
  return r.data;
}

export async function createKeywordCollectTask(payload: KeywordCollectTaskPayload): Promise<KeywordCollectTask> {
  const r = await http.post("/keyword-collect", payload);
  return r.data;
}

export async function updateKeywordCollectTask(taskId: number, payload: KeywordCollectTaskPayload): Promise<KeywordCollectTask> {
  const r = await http.put(`/keyword-collect/${taskId}`, payload);
  return r.data;
}

export async function deleteKeywordCollectTask(taskId: number): Promise<{ ok: boolean }> {
  const r = await http.delete(`/keyword-collect/${taskId}`);
  return r.data;
}

export async function fetchKeywordCollectHomefeedChannels(accountId: number): Promise<{ items: { id: string; name: string }[]; ok: boolean; error: string }> {
  const r = await http.get("/keyword-collect/homefeed/channels", { params: { account_id: accountId } });
  return r.data;
}

export async function runKeywordCollectTask(taskId: number): Promise<{ ok: boolean; summary: Record<string, unknown>; task: KeywordCollectTask }> {
  const r = await http.post(`/keyword-collect/${taskId}/run-now`);
  return r.data;
}

export async function quickSaveLink(text: string): Promise<QuickSaveResponse> {
  const r = await http.post("/quick-save", { text, save: true });
  return r.data;
}

export async function fetchStbAlbums(): Promise<StbAlbumOption[]> {
  const r = await http.get("/xhs/crawl/stb-albums");
  return r.data.albums || [];
}

export async function collectAuthorNotes(
  authorName: string,
  payload: { max_notes?: number; time_sleep?: number } = {},
): Promise<{
  author_name: string;
  author_id: string;
  user_url: string;
  fetched: number;
  saved_count: number;
  pages: number;
  error: string;
}> {
  const r = await http.post(
    `/notes/authors/${encodeURIComponent(authorName)}/collect`,
    { max_notes: payload.max_notes ?? 80, time_sleep: payload.time_sleep ?? 0.4 },
  );
  return r.data;
}

export async function fetchBloggerNotes(params?: {
  author_id?: string;
  page?: number;
  page_size?: number;
}): Promise<Paginated<import("../types").BloggerNote>> {
  const r = await http.get("/blogger/notes", { params });
  return r.data;
}

export async function addBloggerNotesToLibrary(ids: number[]): Promise<{ created: number; skipped: number }> {
  const r = await http.post("/blogger/notes/add-to-library", { ids });
  return r.data;
}

export async function deleteBloggerNote(id: number): Promise<{ id: number; status: string }> {
  const r = await http.delete(`/blogger/notes/${id}`);
  return r.data;
}

export async function collectAuthorToBlogger(payload: import("../types").BloggerCollectPayload): Promise<{
  saved: number;
  skipped: number;
  channel: string;
}> {
  const r = await http.post("/blogger/authors/collect", payload);
  return r.data;
}

export async function crawlUserNotesPage(payload: {
  account_id: number;
  user_url: string;
  cursor?: string;
}): Promise<import("../types").CrawlUserNotesPageResult> {
  const r = await http.post("/xhs/crawl/user-notes-page", payload);
  return r.data;
}

export async function importUserNotes(payload: {
  account_id: number;
  items: import("../types").XhsSearchNote[];
}): Promise<import("../types").ImportUserNotesResult> {
  const r = await http.post("/xhs/crawl/user-notes/import", payload);
  return r.data;
}

export async function setUserHallAutoTrack(payload: {
  author_name: string;
  enabled: boolean;
  account_id?: number;
}): Promise<{
  author_name: string;
  auto_track: boolean;
  auto_track_account_id: number | null;
  last_auto_pickup_at: string | null;
  last_auto_error: string;
}> {
  const r = await http.post("/notes/user-hall/auto-track", payload);
  return r.data;
}

export async function fetchIgnoredNotes(params?: { page?: number; page_size?: number }): Promise<Paginated<import("../types").IgnoredNote>> {
  const r = await http.get("/xhs/crawl/ignored-notes", { params });
  return r.data;
}

export async function ignoreNote(noteId: string): Promise<{ note_id: string; ignored: boolean }> {
  const r = await http.post("/xhs/crawl/ignored-notes", { note_id: noteId });
  return r.data;
}

export async function unignoreNote(noteId: string): Promise<{ note_id: string; ignored: boolean }> {
  const r = await http.delete(`/xhs/crawl/ignored-notes/${encodeURIComponent(noteId)}`);
  return r.data;
}

export async function fetchApiLogs(params?: {
  page?: number;
  page_size?: number;
  status?: string;
  endpoint?: string;
}): Promise<Paginated<import("../types").ApiLogItem>> {
  const r = await http.get("/logs", { params });
  return r.data;
}

export async function fetchTelegramConfig(): Promise<import("../types").TelegramConfig> {
  const r = await http.get("/settings/telegram");
  return r.data;
}

export async function fetchYikeConfig(): Promise<import("../types").YikeSyncConfig> {
  const r = await http.get("/settings/yike");
  return r.data;
}

export async function updateYikeConfig(
  payload: Partial<import("../types").YikeSyncConfig & { cookie?: string }>
): Promise<import("../types").YikeSyncConfig> {
  const r = await http.put("/settings/yike", payload);
  return r.data;
}

export async function runYikeSync(payload?: {
  force?: boolean;
  limit?: number;
}): Promise<{
  ok: boolean;
  synced: number;
  failed: number;
  skipped: number;
  errors?: string[];
  last_error?: string;
  album_id?: string;
  trigger?: string;
}> {
  const r = await http.post("/yike-sync/run", payload || { force: false, limit: 30 });
  return r.data;
}

export async function fetchYikeStatus(): Promise<import("../types").YikeSyncConfig> {
  const r = await http.get("/yike-sync/status");
  return r.data;
}

export async function fetchYikeItems(params?: {
  status?: "pending" | "synced" | "failed";
  page?: number;
  page_size?: number;
}): Promise<Paginated<import("../types").YikeSyncItemRow>> {
  const r = await http.get<Paginated<import("../types").YikeSyncItemRow>>("/yike-sync/items", { params });
  return r.data;
}

export async function retryYikeFailed(): Promise<import("../types").YikeRetryResult> {
  const r = await http.post<import("../types").YikeRetryResult>("/yike-sync/retry-failed");
  return r.data;
}

export async function updateTelegramConfig(payload: Partial<import("../types").TelegramConfig & { bot_token?: string }>): Promise<import("../types").TelegramConfig> {
  const r = await http.put("/settings/telegram", payload);
  return r.data;
}

export async function resolveTelegramChat(chatId: string): Promise<{ id: string; title: string; type: string }> {
  const r = await http.post("/settings/telegram/resolve-chat", { chat_id: chatId });
  return r.data;
}

export async function testTelegramConfig(): Promise<{
  ok: boolean;
  bot?: string;
  chat?: string;
  chats?: Record<string, string>;
  chat_errors?: Record<string, string>;
  error?: string;
  chat_error?: string;
}> {
  const r = await http.post("/settings/telegram/test", {});
  return r.data;
}

export async function runTelegramSync(payload: {
  note_ids?: number[];
  asset_ids?: number[];
  force?: boolean;
  limit?: number;
}): Promise<{ ok: boolean; batch_id: number; queued: number }> {
  const r = await http.post("/telegram-sync/run", payload);
  return r.data;
}

export async function runTelegramVideoSync(payload: {
  note_ids?: number[];
  asset_ids?: number[];
  delivery: "server" | "direct";
  force?: boolean;
  limit?: number;
}): Promise<{ ok: boolean; batch_id: number; queued: number }> {
  const r = await http.post("/telegram-sync/videos", payload);
  return r.data;
}

export async function fetchTelegramHistory(params?: { page?: number; page_size?: number }): Promise<Paginated<import("../types").TelegramSyncBatch>> {
  const r = await http.get("/telegram-sync/history", { params });
  return r.data;
}

export async function fetchTelegramBatch(batchId: number, params?: { page?: number; page_size?: number }): Promise<{
  batch: import("../types").TelegramSyncBatch;
  total: number;
  page: number;
  page_size: number;
  items: import("../types").TelegramSyncItem[];
}> {
  const r = await http.get(`/telegram-sync/batches/${batchId}`, { params });
  return r.data;
}

export async function retryTelegramBatch(batchId: number): Promise<{ ok: boolean; batch_id?: number; error?: string }> {
  const r = await http.post(`/telegram-sync/batches/${batchId}/retry-failed`, {});
  return r.data;
}

export async function cancelTelegramBatch(batchId: number): Promise<{ ok: boolean; batch_id?: number; status?: string; error?: string }> {
  const r = await http.post(`/telegram-sync/batches/${batchId}/cancel`, {});
  return r.data;
}

// ---- Douyin platform ----

export async function fetchDouyinAccounts(): Promise<import("../types").DouyinAccount[]> {
  const r = await http.get("/douyin/accounts");
  return r.data.items;
}

export async function createDouyinAccount(cookieString: string): Promise<import("../types").DouyinAccount> {
  const r = await http.post("/douyin/accounts", { cookie_string: cookieString });
  return r.data;
}

export async function deleteDouyinAccount(accountId: number): Promise<{ deleted: boolean; id: number }> {
  const r = await http.delete(`/douyin/accounts/${accountId}`);
  return r.data;
}

export async function testDouyinAccount(accountId: number): Promise<import("../types").DouyinAccount> {
  const r = await http.post(`/douyin/accounts/${accountId}/test`, {});
  return r.data;
}

export async function startDouyinQrLogin(): Promise<import("../types").DouyinQrStart> {
  const r = await http.post("/douyin/login/qr", {});
  return r.data;
}

export async function fetchDouyinQrStatus(sessionId: string): Promise<import("../types").DouyinQrStatus> {
  const r = await http.get(`/douyin/login/qr/${sessionId}/status`);
  return r.data;
}

export async function sendDouyinSms(phone: string): Promise<{ session_id: string }> {
  const r = await http.post("/douyin/login/sms/send", { phone });
  return r.data;
}

export async function loginDouyinSms(payload: { phone: string; code: string; session_id: string }): Promise<import("../types").DouyinAccount> {
  const r = await http.post("/douyin/login/sms/login", payload);
  return r.data;
}

export async function fetchDouyinUserWorks(payload: {
  account_id: number;
  user_url: string;
  max_cursor?: string;
  save?: boolean;
}): Promise<import("../types").DouyinUserWorksResult> {
  const r = await http.post("/douyin/crawl/user-works", payload);
  return r.data;
}

export async function fetchDouyinWorkDetail(payload: { account_id: number; url: string }): Promise<import("../types").DouyinWorkRow> {
  const r = await http.post("/douyin/crawl/work-detail", payload);
  return r.data;
}

export async function resolveDouyinWorkMedia(payload: { account_id: number; url: string }): Promise<{ video_url: string; cover_url: string }> {
  const r = await http.post("/douyin/crawl/work-media/resolve", payload);
  return r.data;
}

export async function searchDouyinWorks(payload: {
  account_id: number;
  query: string;
  offset?: string;
  sort_type?: string;
  publish_time?: string;
  content_type?: string;
}): Promise<import("../types").DouyinSearchResult> {
  const r = await http.post("/douyin/works/search", payload);
  return r.data;
}

export async function ingestDouyinWorks(payload: { account_id: number; rows: import("../types").DouyinWorkRow[] }): Promise<{
  created: number;
  skipped: number;
  assets_failed: number;
  note_ids: number[];
}> {
  const r = await http.post("/douyin/works/ingest", payload);
  return r.data;
}

export async function fetchDouyinStoredWorks(params?: { page?: number; page_size?: number; work_type?: string }): Promise<{
  items: import("../types").DouyinStoredWork[];
  page: number;
  page_size: number;
  total: number;
}> {
  const r = await http.get("/douyin/works", { params });
  return r.data;
}

// ---------- Weibo ----------

export async function importWeiboAccount(cookieString: string): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>("/accounts/import-cookie", {
    platform: "weibo",
    cookie_string: cookieString,
  });
  return response.data;
}

export async function checkWeiboAccount(accountId: number): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/accounts/${accountId}/check`, {});
  return response.data;
}

export type WeiboUserPostsPayload = {
  account_id: number;
  uid: string;
  page?: number;
  since_id?: string;
  save?: boolean;
};

export async function weiboUserPosts(payload: WeiboUserPostsPayload) {
  const r = await http.post<import("../types").WeiboUserPostsResult>("/platforms/weibo/user-posts", payload);
  return r.data;
}

export type WeiboSearchPayload = {
  account_id: number;
  keyword: string;
  page?: number;
  save_ids?: string[];
};

export async function weiboSearch(payload: WeiboSearchPayload) {
  const r = await http.post<import("../types").WeiboSearchResult>("/platforms/weibo/search", payload);
  return r.data;
}

export type WeiboFetchDetailPayload = {
  link: string;
  account_id?: number | null;
  save?: boolean;
};

export async function weiboFetchDetail(payload: WeiboFetchDetailPayload) {
  const r = await http.post<import("../types").WeiboFetchDetailResult>("/platforms/weibo/fetch-detail", payload);
  return r.data;
}

export async function weiboHotSearch(keyword = "") {
  const r = await http.post<{ items: import("../types").WeiboHotSearchItem[]; warning: string }>(
    "/platforms/weibo/hot-search",
    { keyword },
  );
  return r.data;
}

export type WeiboPublishImagePayload = {
  account_id: number;
  content: string;
  image_file_names: string[];
  topics?: string[];
  visible?: string;
};

export type WeiboPublishVideoPayload = {
  account_id: number;
  content: string;
  video_file_name: string;
  topics?: string[];
  visible?: string;
};

export async function weiboPublishImage(payload: WeiboPublishImagePayload) {
  const r = await http.post<import("../types").WeiboPublishResult>("/platforms/weibo/publish/image", payload);
  return r.data;
}

export async function weiboPublishVideo(payload: WeiboPublishVideoPayload) {
  const r = await http.post<import("../types").WeiboPublishResult>("/platforms/weibo/publish/video", payload);
  return r.data;
}

// ---------- Instagram ----------

export async function importInsAccount(cookieString: string, username = ""): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>("/accounts/import-cookie", {
    platform: "ins",
    cookie_string: cookieString,
    username,
  });
  return response.data;
}

export async function checkInsAccount(accountId: number): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/accounts/${accountId}/check`, {});
  return response.data;
}

export async function fetchInsSettings(): Promise<InsSetting> {
  const response = await http.get<InsSetting>("/platforms/ins/settings");
  return response.data;
}

export async function saveInsSettings(proxy: string): Promise<InsSetting> {
  const response = await http.put<InsSetting>("/platforms/ins/settings", { proxy });
  return response.data;
}

export async function previewInsProfile(accountId: number, username: string): Promise<InsPreviewResult> {
  const response = await http.post<InsPreviewResult>("/platforms/ins/preview", {
    account_id: accountId,
    username,
  });
  return response.data;
}

export async function createInsCrawl(payload: {
  account_id: number;
  username?: string;
  urls?: string[];
}): Promise<InsCrawlJob> {
  const response = await http.post<InsCrawlJob>("/platforms/ins/crawl", payload);
  return response.data;
}

export async function fetchInsJobs(page = 1, pageSize = 20): Promise<Paginated<InsCrawlJob>> {
  const response = await http.get<Paginated<InsCrawlJob>>("/platforms/ins/jobs", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function fetchInsJob(jobId: number): Promise<InsCrawlJob> {
  const response = await http.get<InsCrawlJob>(`/platforms/ins/jobs/${jobId}`);
  return response.data;
}

export async function cancelInsJob(jobId: number): Promise<InsCrawlJob> {
  const response = await http.post<InsCrawlJob>(`/platforms/ins/jobs/${jobId}/cancel`, {});
  return response.data;
}

export async function retryInsJob(jobId: number): Promise<InsCrawlJob> {
  const response = await http.post<InsCrawlJob>(`/platforms/ins/jobs/${jobId}/retry-failed`, {});
  return response.data;
}

export type BrowserLoginSession = {
  session_id: string;
  width: number;
  height: number;
};

export type BrowserLoginFrame = {
  seq: number;
  w?: number;
  h?: number;
  img?: string;
  closed?: boolean;
  error?: string;
};

export type BrowserLoginInput =
  | { type: "mouse_move"; x: number; y: number }
  | { type: "mouse_down"; x: number; y: number; button?: string }
  | { type: "mouse_up"; x: number; y: number; button?: string }
  | { type: "wheel"; delta_y: number }
  | { type: "text"; text: string }
  | { type: "key"; key: string }
  | { type: "navigate"; url: string };

export async function startInsBrowserLogin(proxy: string): Promise<BrowserLoginSession> {
  const response = await http.post<BrowserLoginSession>("/platforms/ins/browser-login/start", { proxy });
  return response.data;
}

export async function fetchInsBrowserFrame(sessionId: string, after: number): Promise<BrowserLoginFrame> {
  const response = await http.get<BrowserLoginFrame>(`/platforms/ins/browser-login/${sessionId}/frame`, {
    params: { after },
    timeout: 30000,
  });
  return response.data;
}

export async function sendInsBrowserInput(sessionId: string, payload: BrowserLoginInput): Promise<void> {
  await http.post(`/platforms/ins/browser-login/${sessionId}/input`, payload, { timeout: 15000 });
}

export async function finishInsBrowserLogin(sessionId: string): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/platforms/ins/browser-login/${sessionId}/finish`, {}, { timeout: 120000 });
  return response.data;
}

export async function cancelInsBrowserLogin(sessionId: string): Promise<void> {
  await http.post(`/platforms/ins/browser-login/${sessionId}/cancel`, {}, { timeout: 15000 });
}

export async function startXBrowserLogin(proxy: string): Promise<BrowserLoginSession> {
  const response = await http.post<BrowserLoginSession>("/platforms/x/browser-login/start", { proxy });
  return response.data;
}

export async function fetchXBrowserFrame(sessionId: string, after: number): Promise<BrowserLoginFrame> {
  const response = await http.get<BrowserLoginFrame>(`/platforms/x/browser-login/${sessionId}/frame`, {
    params: { after },
    timeout: 30000,
  });
  return response.data;
}

export async function sendXBrowserInput(sessionId: string, payload: BrowserLoginInput): Promise<void> {
  await http.post(`/platforms/x/browser-login/${sessionId}/input`, payload, { timeout: 15000 });
}

export async function finishXBrowserLogin(sessionId: string): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/platforms/x/browser-login/${sessionId}/finish`, {}, { timeout: 120000 });
  return response.data;
}

export async function cancelXBrowserLogin(sessionId: string): Promise<void> {
  await http.post(`/platforms/x/browser-login/${sessionId}/cancel`, {}, { timeout: 15000 });
}

export async function startWeiboBrowserLogin(proxy: string): Promise<BrowserLoginSession> {
  const response = await http.post<BrowserLoginSession>("/platforms/weibo/browser-login/start", { proxy });
  return response.data;
}

export async function fetchWeiboBrowserFrame(sessionId: string, after: number): Promise<BrowserLoginFrame> {
  const response = await http.get<BrowserLoginFrame>(`/platforms/weibo/browser-login/${sessionId}/frame`, {
    params: { after },
    timeout: 30000,
  });
  return response.data;
}

export async function sendWeiboBrowserInput(sessionId: string, payload: BrowserLoginInput): Promise<void> {
  await http.post(`/platforms/weibo/browser-login/${sessionId}/input`, payload, { timeout: 15000 });
}

export async function finishWeiboBrowserLogin(sessionId: string): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/platforms/weibo/browser-login/${sessionId}/finish`, {}, { timeout: 120000 });
  return response.data;
}

export async function cancelWeiboBrowserLogin(sessionId: string): Promise<void> {
  await http.post(`/platforms/weibo/browser-login/${sessionId}/cancel`, {}, { timeout: 15000 });
}

// ---------- X (Twitter) ----------

export async function importXAccount(cookieString: string, username = ""): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>("/accounts/import-cookie", {
    platform: "x",
    cookie_string: cookieString,
    username,
  });
  return response.data;
}

export async function checkXAccount(accountId: number): Promise<PlatformAccount> {
  const response = await http.post<PlatformAccount>(`/accounts/${accountId}/check`, {});
  return response.data;
}

export async function fetchXSettings(): Promise<XSetting> {
  const response = await http.get<XSetting>("/platforms/x/settings");
  return response.data;
}

export async function saveXSettings(proxy: string): Promise<XSetting> {
  const response = await http.put<XSetting>("/platforms/x/settings", { proxy });
  return response.data;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export async function previewXProfile(accountId: number, username: string): Promise<XPreviewResult> {
  const start = await http.post<{ task_id: string; status: string }>("/platforms/x/preview", {
    account_id: accountId,
    username,
  });
  const taskId = start.data.task_id;
  for (let attempt = 0; attempt < 90; attempt += 1) {
    await sleep(2000);
    const poll = await http.get<{ status: string; result?: XPreviewResult; error?: string }>(
      `/platforms/x/preview/${taskId}`,
    );
    if (poll.data.status === "done") {
      return (
        poll.data.result ?? {
          username: "",
          user_id: "",
          total: 0,
          urls: [],
          items: [],
        }
      );
    }
    if (poll.data.status === "failed") {
      throw new Error(poll.data.error || "预览失败");
    }
  }
  throw new Error("预览超时，请稍后重试");
}

export async function createXCrawl(payload: {
  account_id: number;
  username?: string;
  urls?: string[];
}): Promise<XCrawlJob> {
  const response = await http.post<XCrawlJob | { task_id: string; status: string; mode?: string }>(
    "/platforms/x/crawl",
    payload,
  );
  const data = response.data;
  if (data && typeof data === "object" && "task_id" in data && !("id" in data)) {
    const taskId = String((data as { task_id: string }).task_id);
    for (let attempt = 0; attempt < 90; attempt += 1) {
      await sleep(2000);
      const poll = await http.get<{ status: string; result?: XCrawlJob; error?: string }>(
        `/platforms/x/crawl/resolve/${taskId}`,
      );
      if (poll.data.status === "done" && poll.data.result) {
        return poll.data.result;
      }
      if (poll.data.status === "failed") {
        throw new Error(poll.data.error || "创建采集任务失败");
      }
    }
    throw new Error("创建任务超时，请稍后在任务列表查看");
  }
  return data as XCrawlJob;
}

export async function fetchXJobs(page = 1, pageSize = 20): Promise<Paginated<XCrawlJob>> {
  const response = await http.get<Paginated<XCrawlJob>>("/platforms/x/jobs", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function fetchXJob(jobId: number): Promise<XCrawlJob> {
  const response = await http.get<XCrawlJob>(`/platforms/x/jobs/${jobId}`);
  return response.data;
}

export async function cancelXJob(jobId: number): Promise<XCrawlJob> {
  const response = await http.post<XCrawlJob>(`/platforms/x/jobs/${jobId}/cancel`, {});
  return response.data;
}

export interface InsEgressInfo {
  checked_at: string;
  proxy: string;
  proxy_configured: boolean;
  direct: { ip: string; error: string };
  proxied: { ip: string; error: string };
  instagram: { state: string; status: number; detail: string };
  direct_changed: boolean;
  proxy_changed: boolean;
  history: { checked_at: string; direct_ip: string; proxy_ip: string; instagram_state: string }[];
}

export async function fetchInsEgress(force = false): Promise<InsEgressInfo> {
  const r = await http.get("/platforms/ins/egress", { params: { force } });
  return r.data;
}

export async function retryXJob(jobId: number, force = false): Promise<XCrawlJob> {
  const response = await http.post<XCrawlJob>(`/platforms/x/jobs/${jobId}/retry-failed`, null, { params: { force } });
  return response.data;
}


export type ThumbSettings = {
  enabled: boolean;
  smallWidth: number;
  selectWidth: number;
  listWidth: number;
  coverWidth: number;
  detailWidth: number;
  largeWidth: number;
  quality: number;
};

export async function fetchThumbSettings(): Promise<ThumbSettings> {
  const response = await http.get<ThumbSettings>("/admin/thumb-settings");
  return response.data;
}

export async function updateThumbSettings(payload: ThumbSettings): Promise<ThumbSettings> {
  const response = await http.put<ThumbSettings>("/admin/thumb-settings", payload);
  return response.data;
}

export async function fetchAdminOverview(): Promise<AdminOverview> {
  const response = await http.get<AdminOverview>("/admin/overview");
  return response.data;
}

export async function fetchAdminUsers(params: {
  q?: string;
  page?: number;
  page_size?: number;
}): Promise<Paginated<AdminUserSummary>> {
  const response = await http.get<Paginated<AdminUserSummary>>("/admin/users", { params });
  return response.data;
}

export async function fetchAdminLibraryUsers(): Promise<Paginated<AdminUserSummary>> {
  const response = await http.get<Paginated<AdminUserSummary>>("/admin/library/users");
  return response.data;
}

export async function fetchAdminUserDetail(userId: number): Promise<AdminUserSummary> {
  const response = await http.get<AdminUserSummary>(`/admin/users/${userId}`);
  return response.data;
}

export async function updateAdminUserRole(userId: number, role: "user" | "admin"): Promise<{ id: number; username: string; role: string }> {
  const response = await http.put(`/admin/users/${userId}/role`, { role });
  return response.data;
}

export async function fetchAdminNotes(params: {
  user_id?: number;
  platform?: string;
  q?: string;
  page?: number;
  page_size?: number;
}): Promise<Paginated<AdminNote>> {
  const response = await http.get<Paginated<AdminNote>>("/admin/notes", { params });
  return response.data;
}

export async function fetchAdminNoteDetail(noteId: number): Promise<AdminNoteDetail> {
  const response = await http.get<AdminNoteDetail>(`/admin/notes/${noteId}`);
  return response.data;
}

export async function fetchAdminAssets(params: {
  user_id?: number;
  platform?: string;
  asset_type?: "image" | "video";
  exclude_tidied?: boolean;
  page?: number;
  page_size?: number;
}): Promise<Paginated<AdminAsset>> {
  const response = await http.get<Paginated<AdminAsset>>("/admin/assets", { params });
  return response.data;
}

export async function deleteAdminAsset(assetId: number): Promise<void> {
  await http.delete(`/admin/assets/${assetId}`);
}

export async function adminBatchTidyAssets(assetIds: number[]): Promise<{ updated: number; matched: number }> {
  const response = await http.post<{ updated: number; matched: number }>("/admin/assets/batch-tidy", { asset_ids: assetIds });
  return response.data;
}

export async function fetchAdminWallAssets(params: {
  platform?: string;
  q?: string;
  media?: string;
  exclude_tidied?: boolean;
  page?: number;
  page_size?: number;
}): Promise<Paginated<AdminAsset>> {
  const response = await http.get<Paginated<AdminAsset>>("/admin/assets", { params });
  return response.data;
}

export type AppLogRecord = {
  id?: number;
  app_id?: string;
  app_name?: string;
  category?: string;
  content?: string;
  created_at?: string;
  time_window?: string;
};

export async function uploadAdminAppLogs(payload: {
  app_id?: string;
  app_name?: string;
  records: AppLogRecord[];
}): Promise<{ uploaded: number; app_id: string }> {
  const response = await http.post("/admin/app-logs/upload", payload);
  return response.data;
}

export async function fetchAdminAppLogs(params: {
  window?: string;
  category?: string;
  app_id?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; page: number; page_size: number; items: AppLogRecord[]; window: { window: string; start: string; until: string } }> {
  const response = await http.get("/admin/app-logs", { params });
  return response.data;
}

export async function exportAdminAppLogs(params: {
  window?: string;
  category?: string;
  app_id?: string;
}): Promise<string> {
  const response = await http.get("/admin/app-logs/export", { params, responseType: "text" });
  return typeof response.data === "string" ? response.data : JSON.stringify(response.data);
}

export type AppAnalyticsAppOverview = {
  app_id: string;
  label: string;
  dau: number;
  new_users: number;
  new_users_today: number;
  launches: number;
  screen_views: number;
  total_events: number;
  key_events: Record<string, number>;
};

export type AppAnalyticsOverview = {
  start: string;
  end: string;
  days: number;
  apps: AppAnalyticsAppOverview[];
};

export type AppAnalyticsTrendDay = {
  day: string;
  dau: number;
  launches: number;
  screen_views: number;
  logins: number;
  unlocks: number;
  album_opens: number;
  total: number;
};

export type AppAnalyticsEventRow = {
  id: number;
  app_id: string;
  app_name: string;
  event_name: string;
  event_label: string;
  category: string;
  person_key: string;
  device_id: string;
  app_version: string;
  props: Record<string, unknown>;
  is_registered: boolean;
  occurred_at: string | null;
  created_at: string | null;
};

export async function fetchAppAnalyticsOverview(params: {
  start?: string;
  end?: string;
  days?: number;
} = {}): Promise<AppAnalyticsOverview> {
  const response = await http.get("/admin/app-analytics/overview", { params });
  return response.data;
}

export async function fetchAppAnalyticsTrend(params: {
  start?: string;
  end?: string;
  days?: number;
  app_id?: string;
} = {}): Promise<{ items: AppAnalyticsTrendDay[]; start: string; end: string; app_id: string }> {
  const response = await http.get("/admin/app-analytics/trend", { params });
  return response.data;
}

export async function fetchAppAnalyticsEvents(params: {
  start?: string;
  end?: string;
  days?: number;
  app_id?: string;
  event_name?: string;
  category?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<{ total: number; page: number; page_size: number; items: AppAnalyticsEventRow[] }> {
  const response = await http.get("/admin/app-analytics/events", { params });
  return response.data;
}

export async function fetchAppAnalyticsDictionary(): Promise<{
  items: { event_name: string; category: string; label: string; apps: string[] }[];
}> {
  const response = await http.get("/admin/app-analytics/dictionary");
  return response.data;
}

export type AppReleaseItem = {
  channel: "user" | "admin";
  label: string;
  package: string;
  apk_prefix: string;
  versionName: string;
  versionCode: number;
  url: string;
  notes: string;
  md5: string;
  size: number;
  force: boolean;
  publishedAt: string;
  exists: boolean;
  path?: string;
};

export async function fetchAppReleases(): Promise<{
  items: AppReleaseItem[];
  dl_dir: string;
}> {
  const response = await http.get("/admin/app-releases");
  return response.data;
}

export async function updateAppRelease(
  channel: "user" | "admin",
  payload: {
    versionName: string;
    versionCode: number;
    url: string;
    notes?: string;
    md5?: string;
    size?: number;
    force?: boolean;
    publishedAt?: string;
  },
): Promise<AppReleaseItem> {
  const response = await http.put(`/admin/app-releases/${channel}`, payload);
  return response.data;
}

export type StbAlbum = {
  _id: string;
  name: string;
  permission: string;
  domainSlug?: string | null;
  allowTouristUpload?: boolean;
  imageCount?: number;
  createdAt?: string;
  updatedAt?: string;
  coverImage?: { thumb?: string; url?: string } | null;
  user?: { _id?: string; username?: string } | null;
};

export async function queryStbAlbums(payload: {
  page?: number;
  limit?: number;
  name?: string;
  permission?: string;
  username?: string;
}): Promise<{ albums: StbAlbum[]; total: number }> {
  const response = await http.post<{ albums: StbAlbum[]; total: number }>("/stb-admin/albums/query", payload);
  return response.data;
}

export type StbIntermediateItem = {
  id: number;
  note_id: string;
  asset_id: number | null;
  media_type: string;
  url: string;
  thumb: string;
  cover_url: string;
  note_url: string;
  title: string;
  content: string;
  author_name: string;
  album_id: string;
  album_name: string;
  status: "pending" | "published" | "failed";
  scheduled_day: string | null;
  attempts: number;
  last_error: string;
  published_at: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export async function fetchStbIntermediate(params: {
  status?: string;
  page?: number;
  limit?: number;
}): Promise<{ total: number; items: StbIntermediateItem[] }> {
  const response = await http.get<{ total: number; items: StbIntermediateItem[] }>(
    "/stb-admin/intermediate",
    { params }
  );
  return response.data;
}

export async function deleteStbIntermediate(id: number): Promise<{ deleted: number }> {
  const response = await http.delete<{ deleted: number }>(`/stb-admin/intermediate/${id}`);
  return response.data;
}

export type StbIntermediateSettings = {
  publish_hour: number;
  publish_minute: number;
  batch_size: number;
  auto_plan_enabled?: number;
  updated_at: string | null;
};

export async function fetchStbIntermediateSettings(): Promise<StbIntermediateSettings> {
  const response = await http.get<StbIntermediateSettings>("/stb-admin/intermediate/settings");
  return response.data;
}

export async function saveStbIntermediateSettings(
  payload: Pick<StbIntermediateSettings, "publish_hour" | "publish_minute" | "batch_size"> &
    Partial<Pick<StbIntermediateSettings, "auto_plan_enabled">>
): Promise<StbIntermediateSettings> {
  const response = await http.put<StbIntermediateSettings>("/stb-admin/intermediate/settings", payload);
  return response.data;
}

export type StbIntermediatePlanDay = {
  day: string;
  label: string;
  count: number;
  items: StbIntermediateItem[];
};

export type StbIntermediatePlan = {
  today: string;
  days: StbIntermediatePlanDay[];
  unscheduled_count: number;
  batch_size: number;
  auto_plan_enabled?: boolean;
};

export async function fetchStbIntermediatePlan(): Promise<StbIntermediatePlan> {
  const response = await http.get<StbIntermediatePlan>("/stb-admin/intermediate/plan");
  return response.data;
}

export async function autoPlanStbIntermediate(batchSize?: number): Promise<{
  assigned: number;
  skipped: number;
  failed: number;
  batch_size: number;
  days: { day: string; count: number }[];
}> {
  const response = await http.post("/stb-admin/intermediate/plan/auto", batchSize == null ? {} : { batch_size: batchSize });
  return response.data;
}

export async function swapStbIntermediatePlanItem(payload: {
  item_id: number;
  replacement_id: number;
}): Promise<{ ok: boolean; day: string; affected_days: string[] }> {
  const response = await http.post("/stb-admin/intermediate/plan/swap", payload);
  return response.data;
}

export async function rescheduleStbIntermediatePlanItem(payload: {
  item_id: number;
  day: string;
}): Promise<{ ok: boolean; day: string; affected_days: string[] }> {
  const response = await http.post("/stb-admin/intermediate/plan/reschedule", payload);
  return response.data;
}

export async function unscheduleStbIntermediatePlanItem(itemId: number): Promise<{
  ok: boolean;
  affected_days: string[];
}> {
  const response = await http.post("/stb-admin/intermediate/plan/unschedule", { item_id: itemId });
  return response.data;
}

export async function fetchStbIntermediatePlanPool(params: {
  page?: number;
  limit?: number;
}): Promise<{ total: number; items: StbIntermediateItem[] }> {
  const response = await http.get<{ total: number; items: StbIntermediateItem[] }>(
    "/stb-admin/intermediate/plan/pool",
    { params }
  );
  return response.data;
}

export async function supplementStbIntermediate(
  limit?: number
): Promise<{ published: number; failed: number; selected: number; errors?: string[] }> {
  const response = await http.post<{ published: number; failed: number; selected: number; errors?: string[] }>(
    "/stb-admin/intermediate/supplement",
    limit == null ? {} : { limit }
  );
  return response.data;
}

export async function retryStbIntermediate(ids: number[]): Promise<{ retried: number }> {
  const response = await http.post<{ retried: number }>("/stb-admin/intermediate/retry", { ids });
  return response.data;
}

export async function createStbAlbum(payload: {
  userId: string;
  name: string;
  permission: string;
  domainSlug?: string;
}): Promise<{ album: StbAlbum }> {
  const response = await http.post<{ album: StbAlbum }>("/stb-admin/albums", payload);
  return response.data;
}

export async function updateStbAlbum(
  albumId: string,
  payload: {
    name?: string;
    permission?: string;
    domainSlug?: string;
    allowTouristUpload?: boolean;
  }
): Promise<{ album?: StbAlbum }> {
  const response = await http.put(`/stb-admin/albums/${albumId}`, payload);
  return response.data;
}

export async function searchStbUsers(username: string): Promise<{ users: { value: string; label: string }[] }> {
  const response = await http.post<{ users: { value: string; label: string }[] }>("/stb-admin/users/search", {
    username,
  });
  return response.data;
}

export type StbTouristUpload = {
  _id: string;
  name: string;
  thumb?: string;
  url: string;
  status: string;
  uploaderEmail?: string;
  createdAt?: string;
  album?: { _id?: string; name?: string; user?: { username?: string } } | null;
};

export async function fetchStbTouristUploads(params: {
  status?: string;
  page?: number;
  limit?: number;
}): Promise<{ images: StbTouristUpload[]; total: number }> {
  const response = await http.get<{ images: StbTouristUpload[]; total: number }>("/stb-admin/tourist-uploads", {
    params,
  });
  return response.data;
}

export async function reviewStbTouristUpload(
  albumId: string,
  imageId: string,
  action: "approve" | "reject",
  reason?: string
): Promise<void> {
  await http.post(`/stb-admin/tourist-uploads/${albumId}/${imageId}/${action}`, reason ? { reason } : {});
}

export type StbDuplicateRow = {
  _id: string;
  status: string;
  dedupType?: string;
  uploaderEmail?: string;
  createdAt?: string;
  image: {
    _id?: string;
    name?: string;
    thumb?: string;
    url?: string;
    status?: string;
    album?: { _id?: string; name?: string; user?: { username?: string } } | null;
  } | null;
  targetAlbum: { _id?: string; name?: string; user?: { username?: string } } | null;
  sourceAlbum?: { name?: string } | null;
};

export async function fetchStbDuplicateUploads(params: {
  status?: string;
  page?: number;
  limit?: number;
}): Promise<{ requests: StbDuplicateRow[]; total: number }> {
  const response = await http.get<{ requests: StbDuplicateRow[]; total: number }>("/stb-admin/duplicate-uploads", {
    params,
  });
  return response.data;
}

export async function decideStbDuplicate(requestId: string, action: "join" | "ignore"): Promise<void> {
  await http.post(`/stb-admin/duplicate-uploads/${requestId}/decision`, { action });
}

export async function fetchStbSiteConfig(): Promise<{ site?: { url?: string; albumDomain?: string } }> {
  const response = await http.get<{ site?: { url?: string; albumDomain?: string } }>("/stb-admin/site-config");
  return response.data;
}

export async function fetchWechatAccounts(params: { include_mini?: boolean } = {}): Promise<{ items: WechatAccount[] }> {
  const response = await http.get<{ items: WechatAccount[] }>("/wechat/accounts", { params });
  return response.data;
}

export async function createWechatAccount(payload: {
  name: string;
  app_id: string;
  app_secret: string;
  account_type: string;
  original_id?: string;
  mini_private_key_path?: string;
  follow_qr_url?: string;
  subscribe_reply?: string;
  subscribe_image_url?: string;
}): Promise<{ id: number }> {
  const response = await http.post<{ id: number }>("/wechat/accounts", payload);
  return response.data;
}

export async function updateWechatAccount(
  accountId: number,
  payload: {
    name?: string;
    app_secret?: string;
    account_type?: string;
    original_id?: string;
    mini_private_key_path?: string;
    follow_qr_url?: string;
    subscribe_reply?: string;
    subscribe_image_url?: string;
    enabled?: boolean;
  }
): Promise<{ id: number }> {
  const response = await http.put<{ id: number }>(`/wechat/accounts/${accountId}`, payload);
  return response.data;
}

export async function uploadWechatFollowQr(accountId: number, file: File): Promise<{ url: string; file_name: string; size: number; width: number; height: number }> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post<{ url: string; file_name: string; size: number; width: number; height: number }>(
    `/wechat/accounts/${accountId}/follow-qr`,
    form
  );
  return response.data;
}

export async function testWechatAccount(accountId: number): Promise<{ ok: boolean }> {
  const response = await http.post<{ ok: boolean }>(`/wechat/accounts/${accountId}/test`);
  return response.data;
}

export async function fetchWechatMiniPages(accountId: number): Promise<{ items: WechatMiniPageDoc[] }> {
  const response = await http.get<{ items: WechatMiniPageDoc[] }>(`/wechat/accounts/${accountId}/miniprogram/pages`);
  return response.data;
}

export async function deleteWechatMiniPage(accountId: number, pageKey: string): Promise<{ ok: boolean; page_key: string }> {
  const response = await http.delete<{ ok: boolean; page_key: string }>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}`);
  return response.data;
}

export async function fetchWechatMiniTabBar(accountId: number): Promise<WechatMiniTabConfig> {
  const response = await http.get<WechatMiniTabConfig>(`/wechat/accounts/${accountId}/miniprogram/tabbar`);
  return response.data;
}

export async function saveWechatMiniTabBar(accountId: number, tabs: WechatMiniTabItem[]): Promise<WechatMiniTabConfig> {
  const response = await http.put<WechatMiniTabConfig>(`/wechat/accounts/${accountId}/miniprogram/tabbar`, { tabs });
  return response.data;
}

export async function fetchWechatMiniUi(accountId: number): Promise<WechatMiniUiConfig> {
  const response = await http.get<WechatMiniUiConfig>(`/wechat/accounts/${accountId}/miniprogram/ui`);
  return response.data;
}

export async function saveWechatMiniUi(
  accountId: number,
  payload: { enabled: boolean; tokens: Record<string, string | number> }
): Promise<WechatMiniUiConfig> {
  const response = await http.put<WechatMiniUiConfig>(`/wechat/accounts/${accountId}/miniprogram/ui`, payload);
  return response.data;
}

export async function fetchWechatMiniCapturePolicy(accountId: number): Promise<WechatMiniCapturePolicy> {
  const response = await http.get<WechatMiniCapturePolicy>(`/wechat/accounts/${accountId}/miniprogram/capture-policy`);
  return response.data;
}

export async function saveWechatMiniCapturePolicy(
  accountId: number,
  payload: WechatMiniCapturePolicy
): Promise<WechatMiniCapturePolicy> {
  const response = await http.put<WechatMiniCapturePolicy>(`/wechat/accounts/${accountId}/miniprogram/capture-policy`, payload);
  return response.data;
}

export async function fetchWechatMiniImageDetail(
  accountId: number
): Promise<{ config: WechatMiniImageDetailConfig; defs: WechatMiniImageDetailFieldDef[] }> {
  const response = await http.get<{ config: WechatMiniImageDetailConfig; defs: WechatMiniImageDetailFieldDef[] }>(
    `/wechat/accounts/${accountId}/miniprogram/image-detail`
  );
  return response.data;
}

export async function saveWechatMiniImageDetail(
  accountId: number,
  payload: WechatMiniImageDetailConfig
): Promise<WechatMiniImageDetailConfig> {
  const response = await http.put<WechatMiniImageDetailConfig>(
    `/wechat/accounts/${accountId}/miniprogram/image-detail`,
    payload
  );
  return response.data;
}

export async function fetchWechatMiniImageDetailStats(
  accountId: number,
  params: { binding_id?: number; days?: number; start?: string; end?: string } = {}
): Promise<WechatMiniImageDetailStats> {
  const response = await http.get<WechatMiniImageDetailStats>(
    `/wechat/accounts/${accountId}/miniprogram/image-detail/stats`,
    { params }
  );
  return response.data;
}

export async function fetchWechatMiniDownloadLookup(
  accountId: number,
  params: { image_id: string; album_id?: string; binding_id?: number }
): Promise<WechatMiniDownloadLookup> {
  const response = await http.get<WechatMiniDownloadLookup>(
    `/wechat/accounts/${accountId}/miniprogram/download-lookup`,
    { params }
  );
  return response.data;
}

export async function fetchWechatMiniAdFailCodes(
  accountId: number,
  params: { day_key?: string; limit?: number } = {}
): Promise<{ items: import("../types").WechatMiniAdFailCode[] }> {
  const response = await http.get<{ items: import("../types").WechatMiniAdFailCode[] }>(
    `/wechat/accounts/${accountId}/miniprogram/ad-fail-codes`,
    { params }
  );
  return response.data;
}

export async function fetchWechatMiniAlbumImageDetail(
  accountId: number,
  bindingId: number
): Promise<WechatMiniImageDetailAlbumConfig> {
  const response = await http.get<WechatMiniImageDetailAlbumConfig>(
    `/wechat/accounts/${accountId}/miniprogram/albums/${bindingId}/image-detail`
  );
  return response.data;
}

export async function saveWechatMiniAlbumImageDetail(
  accountId: number,
  bindingId: number,
  fields: WechatMiniImageDetailFields
): Promise<WechatMiniImageDetailAlbumConfig> {
  const response = await http.put<WechatMiniImageDetailAlbumConfig>(
    `/wechat/accounts/${accountId}/miniprogram/albums/${bindingId}/image-detail`,
    { fields }
  );
  return response.data;
}

export async function resetWechatMiniAlbumImageDetail(
  accountId: number,
  bindingId: number
): Promise<WechatMiniImageDetailAlbumConfig> {
  const response = await http.delete<WechatMiniImageDetailAlbumConfig>(
    `/wechat/accounts/${accountId}/miniprogram/albums/${bindingId}/image-detail`
  );
  return response.data;
}

export async function uploadWechatMiniAsset(accountId: number, file: File): Promise<{ url: string; file_name: string; size: number; width: number; height: number }> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post<{ url: string; file_name: string; size: number; width: number; height: number }>(
    `/wechat/accounts/${accountId}/miniprogram/assets`,
    form
  );
  return response.data;
}

export async function uploadWechatMiniStyleAsset(accountId: number, file: File): Promise<{ url: string; file_name: string; size: number; width: number; height: number }> {
  const form = new FormData();
  form.append("file", file);
  form.append("purpose", "style");
  const response = await http.post<{ url: string; file_name: string; size: number; width: number; height: number }>(
    `/wechat/accounts/${accountId}/miniprogram/assets`,
    form
  );
  return response.data;
}

export async function fetchWechatMiniPage(accountId: number, pageKey = "home"): Promise<WechatMiniPageDoc> {
  const response = await http.get<WechatMiniPageDoc>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}`);
  return response.data;
}

export async function fetchWechatMiniPageAccess(
  accountId: number,
  pageKey: string,
  params: { keyword?: string; page?: number; page_size?: number } = {}
): Promise<WechatMiniPageAccess> {
  const response = await http.get<WechatMiniPageAccess>(
    `/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}/access`,
    { params }
  );
  return response.data;
}

export async function saveWechatMiniPageAccess(
  accountId: number,
  pageKey: string,
  payload: {
    mode: "public" | "login" | "grant" | "key" | "group" | "group_key";
    user_ids?: number[] | null;
    group_ids?: number[] | null;
    access_code?: string;
  }
): Promise<WechatMiniPageDoc> {
  const response = await http.put<WechatMiniPageDoc>(
    `/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}/access`,
    payload
  );
  return response.data;
}

export async function saveWechatMiniPage(
  accountId: number,
  pageKey: string,
  config: WechatMiniPageConfig
): Promise<WechatMiniPageDoc> {
  const response = await http.put<WechatMiniPageDoc>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}`, { config });
  return response.data;
}

export async function publishWechatMiniPage(
  accountId: number,
  pageKey: string,
  note = ""
): Promise<WechatMiniPageDoc> {
  const response = await http.post<WechatMiniPageDoc>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}/publish`, { note });
  return response.data;
}

export async function fetchWechatMiniPageVersions(
  accountId: number,
  pageKey = "home"
): Promise<{ items: WechatMiniPageVersion[] }> {
  const response = await http.get<{ items: WechatMiniPageVersion[] }>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}/versions`);
  return response.data;
}

export async function restoreWechatMiniPageVersion(
  accountId: number,
  pageKey: string,
  versionId: number
): Promise<WechatMiniPageDoc> {
  const response = await http.post<WechatMiniPageDoc>(`/wechat/accounts/${accountId}/miniprogram/pages/${pageKey}/versions/${versionId}/restore`);
  return response.data;
}

export async function fetchWechatMiniReviewVersion(accountId: number): Promise<{ review_version: string }> {
  const response = await http.get<{ review_version: string }>(`/wechat/accounts/${accountId}/miniprogram/review-version`);
  return response.data;
}

export async function saveWechatMiniReviewVersion(accountId: number, reviewVersion: string): Promise<{ review_version: string }> {
  const response = await http.put<{ review_version: string }>(`/wechat/accounts/${accountId}/miniprogram/review-version`, { review_version: reviewVersion });
  return response.data;
}

export async function fetchWechatMiniProgramStatus(accountId: number): Promise<WechatMiniProgramStatus> {
  const response = await http.get<WechatMiniProgramStatus>(`/wechat/accounts/${accountId}/miniprogram/status`);
  return response.data;
}

export async function previewWechatMiniProgram(accountId: number, version = ""): Promise<WechatMiniProgramPreview> {
  const response = await http.post<WechatMiniProgramPreview>(
    `/wechat/accounts/${accountId}/miniprogram/preview`,
    { version },
    { timeout: 300000 }
  );
  return response.data;
}

export async function uploadWechatMiniProgram(
  accountId: number,
  payload: { version?: string; desc?: string; robot?: number }
): Promise<WechatMiniProgramUploadResult & { job_id: string }> {
  const response = await http.post<WechatMiniProgramUploadResult & { job_id: string }>(
    `/wechat/accounts/${accountId}/miniprogram/upload`,
    payload,
    { timeout: 300000 }
  );
  return response.data;
}

export async function fetchWechatMiniProgramJob(
  accountId: number,
  jobId: string
): Promise<WechatMiniProgramUploadResult & { job_id: string; status: string; error?: string }> {
  const response = await http.get<WechatMiniProgramUploadResult & { job_id: string; status: string; error?: string }>(
    `/wechat/accounts/${accountId}/miniprogram/jobs/${jobId}`
  );
  return response.data;
}

export async function deleteWechatAccount(accountId: number): Promise<void> {
  await http.delete(`/wechat/accounts/${accountId}`);
}

export async function fetchWechatMaterials(params: {
  account_id?: number;
  media_type?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatMaterial[] }> {
  const response = await http.get<{ total: number; items: WechatMaterial[] }>("/wechat/materials", { params });
  return response.data;
}

export async function uploadWechatMaterial(payload: {
  account_id: number;
  usage: string;
  media_type?: string;
  title?: string;
  file: File;
}): Promise<{ id: number; media_id: string; wx_url: string }> {
  const form = new FormData();
  form.append("account_id", String(payload.account_id));
  form.append("usage", payload.usage);
  form.append("media_type", payload.media_type ?? "image");
  form.append("title", payload.title ?? "");
  form.append("file", payload.file);
  const response = await http.post<{ id: number; media_id: string; wx_url: string }>("/wechat/materials/upload", form);
  return response.data;
}

export async function deleteWechatMaterial(materialId: number): Promise<void> {
  await http.delete(`/wechat/materials/${materialId}`);
}

export async function fetchWechatDrafts(params: {
  keyword?: string;
  article_type?: string;
  status?: string;
  account_id?: number;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatDraft[] }> {
  const response = await http.get<{ total: number; items: WechatDraft[] }>("/wechat/drafts", { params });
  return response.data;
}

export async function fetchWechatDraft(draftId: number): Promise<WechatDraft> {
  const response = await http.get<WechatDraft>(`/wechat/drafts/${draftId}`);
  return response.data;
}

export async function createWechatDraft(payload: {
  account_id: number;
  article_type: string;
  articles: Record<string, unknown>[];
  submit?: boolean;
  business_day?: string;
}): Promise<WechatDraft> {
  const response = await http.post<WechatDraft>("/wechat/drafts", payload);
  return response.data;
}

export async function createWechatDraftFromNotes(payload: {
  account_id: number;
  note_ids?: number[];
  asset_ids?: number[];
  article_type: string;
  limit?: number;
  business_day?: string;
}): Promise<WechatDraft> {
  const response = await http.post<WechatDraft>("/wechat/drafts/from-notes", payload);
  return response.data;
}

export async function createWechatDraftAutoFromAlbums(payload: {
  account_id: number;
  min_images?: number;
  max_images?: number;
  business_day?: string;
}): Promise<WechatDraft> {
  const response = await http.post<WechatDraft>("/wechat/drafts/auto-from-albums", payload);
  return response.data;
}

export type WechatBatchGenerateItem = {
  asset_id?: number;
  url?: string;
  filename?: string;
};

export async function batchGenerateWechatDraft(payload: {
  account_id: number;
  layout: string;
  columns?: number;
  title?: string;
  description?: string;
  items: WechatBatchGenerateItem[];
  submit?: boolean;
  business_day?: string;
}): Promise<{ id: number; status: string; poll_url: string }> {
  const response = await http.post<{ id: number; status: string; poll_url: string }>(
    "/wechat/drafts/batch-generate",
    payload
  );
  return response.data;
}

export async function fetchWechatDraftConfig(accountId: number): Promise<WechatDraftConfig> {
  const response = await http.get<WechatDraftConfig>("/wechat/drafts/config", {
    params: { account_id: accountId },
  });
  return response.data;
}

export async function updateWechatDraftConfig(
  accountId: number,
  payload: WechatDraftConfig
): Promise<WechatDraftConfig> {
  const response = await http.put<WechatDraftConfig>("/wechat/drafts/config", payload, {
    params: { account_id: accountId },
  });
  return response.data;
}

export type WechatDraftAiSuggest = {
  digests: string[];
  title_keywords: string[];
  tags: string[];
  sample_images?: number;
};

export async function suggestWechatDraftConfig(
  accountId: number,
  payload: { title_keyword?: string; tags?: string[] }
): Promise<WechatDraftAiSuggest> {
  const response = await http.post<WechatDraftAiSuggest>("/wechat/drafts/config/ai-suggest", payload, {
    params: { account_id: accountId },
  });
  return response.data;
}

export async function adoptWechatDraft(draftId: number, isAdopted: boolean): Promise<WechatDraft> {
  const response = await http.post<WechatDraft>(`/wechat/drafts/${draftId}/adopt`, {
    is_adopted: isAdopted,
  });
  return response.data;
}

export async function syncWechatDraftStatus(
  accountId: number
): Promise<{ checked: number; exists: number; missing: number }> {
  const response = await http.post<{ checked: number; exists: number; missing: number }>(
    "/wechat/drafts/sync-status",
    undefined,
    { params: { account_id: accountId } }
  );
  return response.data;
}

export async function fetchWechatUsedImages(params: {
  account_id?: number;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatUsedImage[] }> {
  const response = await http.get<{ total: number; items: WechatUsedImage[] }>(
    "/wechat/drafts/used-images",
    { params }
  );
  return response.data;
}

export async function deleteWechatUsedImage(rowId: number): Promise<void> {
  await http.delete(`/wechat/drafts/used-images/${rowId}`);
}

export async function fetchWechatDraftSchedule(accountId: number): Promise<WechatDraftSchedule> {
  const response = await http.get<WechatDraftSchedule>("/wechat/drafts/schedule", {
    params: { account_id: accountId },
  });
  return response.data;
}

export async function updateWechatDraftSchedule(
  accountId: number,
  payload: Omit<WechatDraftSchedule, "account_id" | "token" | "last_run_date" | "last_status" | "last_message" | "next_run_at" | "updated_at">
): Promise<WechatDraftSchedule> {
  const response = await http.put<WechatDraftSchedule>("/wechat/drafts/schedule", payload, {
    params: { account_id: accountId },
  });
  return response.data;
}

export async function runWechatDraftSchedule(
  accountId: number
): Promise<{ status: string; message: string; draft_id?: number | null; duration_ms?: number; schedule_id?: number }> {
  const response = await http.post<{
    status: string;
    message: string;
    draft_id?: number | null;
    duration_ms?: number;
    schedule_id?: number;
  }>(
    "/wechat/drafts/schedule/run",
    undefined,
    { params: { account_id: accountId } }
  );
  return response.data;
}

export async function fetchWechatDraftTaskLogs(params: {
  account_id?: number;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatDraftTaskLog[] }> {
  const response = await http.get<{ total: number; items: WechatDraftTaskLog[] }>(
    "/wechat/drafts/task-logs",
    { params }
  );
  return response.data;
}

export async function fetchWechatDraftTemplates(params: {
  account_id?: number;
} = {}): Promise<{ items: WechatDraftTemplate[] }> {
  const response = await http.get<{ items: WechatDraftTemplate[] }>("/wechat/drafts/templates", {
    params,
  });
  return response.data;
}

export async function createWechatDraftTemplate(
  accountId: number,
  payload: {
    name: string;
    layout?: string;
    columns?: number;
    title_template?: string;
    blocks?: unknown[];
  }
): Promise<WechatDraftTemplate> {
  const response = await http.post<WechatDraftTemplate>("/wechat/drafts/templates", payload, {
    params: { account_id: accountId },
  });
  return response.data;
}

export async function updateWechatDraftTemplate(
  templateId: number,
  payload: {
    name: string;
    layout?: string;
    columns?: number;
    title_template?: string;
    blocks?: unknown[];
  }
): Promise<WechatDraftTemplate> {
  const response = await http.put<WechatDraftTemplate>(
    `/wechat/drafts/templates/${templateId}`,
    payload
  );
  return response.data;
}

export async function deleteWechatDraftTemplate(templateId: number): Promise<void> {
  await http.delete(`/wechat/drafts/templates/${templateId}`);
}

export async function updateWechatDraft(
  draftId: number,
  payload: { account_id: number; article_type: string; articles: Record<string, unknown>[]; submit?: boolean }
): Promise<WechatDraft> {
  const response = await http.put<WechatDraft>(`/wechat/drafts/${draftId}`, payload);
  return response.data;
}

export async function submitWechatDraft(draftId: number): Promise<WechatDraft> {
  const response = await http.post<WechatDraft>(`/wechat/drafts/${draftId}/submit`);
  return response.data;
}

export async function deleteWechatDraft(draftId: number): Promise<void> {
  await http.delete(`/wechat/drafts/${draftId}`);
}

export async function previewWechatDraft(draftId: number, openid: string): Promise<void> {
  await http.post(`/wechat/drafts/${draftId}/preview`, { openid });
}

export async function publishWechatDraft(draftId: number): Promise<{ id: number; publish_id: string; status: string }> {
  const response = await http.post<{ id: number; publish_id: string; status: string }>(`/wechat/drafts/${draftId}/publish`);
  return response.data;
}

export async function fetchWechatPublishRecords(params: {
  draft_id?: number;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatPublishRecord[] }> {
  const response = await http.get<{ total: number; items: WechatPublishRecord[] }>("/wechat/publish-records", { params });
  return response.data;
}


export async function fetchWechatImagePlatforms(mediaType: "image" | "video" = "image"): Promise<{ platform: string; image_count: number; video_count: number }[]> {
  const response = await http.get<{ items: { platform: string; image_count: number; video_count: number }[] }>(
    "/wechat/image-sources/platforms",
    { params: { media_type: mediaType } }
  );
  return response.data.items;
}

export async function fetchWechatPlatformAssets(params: {
  media_type?: "image" | "video";
  platform?: string;
  keyword?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatPlatformImage[] }> {
  const response = await http.get<{ total: number; items: WechatPlatformImage[] }>("/wechat/image-sources/platform-assets", { params });
  return response.data;
}

export async function fetchWechatStbAssets(params: {
  album_id?: string;
  media_type?: "image" | "video";
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatStbImage[] }> {
  const response = await http.get<{ total: number; items: WechatStbImage[] }>("/wechat/image-sources/stb-assets", { params });
  return response.data;
}

export async function fetchWechatPlatformImages(params: {
  platform?: string;
  keyword?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatPlatformImage[] }> {
  const response = await http.get<{ total: number; items: WechatPlatformImage[] }>("/wechat/image-sources/platform-images", { params });
  return response.data;
}

export async function fetchWechatStbAlbums(): Promise<{ id: string; name: string }[]> {
  const response = await http.get<{ items: { id: string; name: string }[] }>("/wechat/image-sources/stb-albums");
  return response.data.items;
}

export async function fetchWechatStbImages(params: {
  album_id?: string;
  page?: number;
  page_size?: number;
  day?: string;
  sort_field?: "capturedAt" | "createdAt";
}): Promise<{ total: number; items: WechatStbImage[] }> {
  const response = await http.get<{ total: number; items: WechatStbImage[] }>("/wechat/image-sources/stb-images", { params });
  return response.data;
}

export async function importWechatMaterialFromUrl(payload: {
  account_id: number;
  url: string;
  usage: string;
  filename?: string;
}): Promise<{ id: number; media_id: string; wx_url: string; usage: string }> {
  const response = await http.post<{ id: number; media_id: string; wx_url: string; usage: string }>("/wechat/materials/from-url", payload);
  return response.data;
}

export async function importWechatMaterialFromAsset(payload: {
  account_id: number;
  asset_id: number;
  usage: string;
}): Promise<{ id: number; media_id: string; wx_url: string; usage: string }> {
  const response = await http.post<{ id: number; media_id: string; wx_url: string; usage: string }>("/wechat/materials/from-asset", payload);
  return response.data;
}

export async function fetchWechatCallbackConfig(accountId: number): Promise<WechatCallbackConfig> {
  const response = await http.get<WechatCallbackConfig>(`/wechat/accounts/${accountId}/callback`);
  return response.data;
}

export async function saveWechatCallbackConfig(accountId: number, payload: { token: string; enabled: boolean }): Promise<WechatCallbackConfig> {
  const response = await http.put<WechatCallbackConfig>(`/wechat/accounts/${accountId}/callback`, payload);
  return response.data;
}

export async function fetchWechatQrcodes(params: { account_id?: number }): Promise<{ items: WechatQrcode[] }> {
  const response = await http.get<{ items: WechatQrcode[] }>("/wechat/qrcodes", { params });
  return response.data;
}

export async function createWechatQrcode(payload: {
  account_id: number;
  name?: string;
  channel?: string;
  subscribe_reply?: string;
  scan_reply?: string;
  binding_id?: number;
  action_type?: string;
  action_config?: Record<string, unknown>;
}): Promise<WechatQrcode> {
  const response = await http.post<WechatQrcode>("/wechat/qrcodes", payload);
  return response.data;
}

export async function updateWechatQrcode(qrcodeId: number, payload: Partial<{
  name: string;
  subscribe_reply: string;
  scan_reply: string;
  binding_id: number;
  action_type: string;
  action_config: Record<string, unknown>;
  enabled: boolean;
}>): Promise<WechatQrcode> {
  const response = await http.put<WechatQrcode>(`/wechat/qrcodes/${qrcodeId}`, payload);
  return response.data;
}

export async function deleteWechatQrcode(qrcodeId: number): Promise<void> {
  await http.delete(`/wechat/qrcodes/${qrcodeId}`);
}

export async function rebuildWechatQrcode(qrcodeId: number): Promise<WechatQrcode> {
  const response = await http.post<WechatQrcode>(`/wechat/qrcodes/${qrcodeId}/rebuild`);
  return response.data;
}

export async function createWechatPathMap(payload: {
  account_id: number;
  path: string;
  kind?: string;
  binding_id?: number;
}): Promise<WechatPathMap> {
  const response = await http.post<WechatPathMap>("/wechat/path-maps", payload);
  return response.data;
}

export async function saveWechatPathMapQrcode(
  pathMapId: number,
  payload: { name?: string; channel?: string } = {},
): Promise<WechatPathMap> {
  const response = await http.post<WechatPathMap>(`/wechat/path-maps/${pathMapId}/save-qrcode`, payload);
  return response.data;
}

export async function fetchWechatQrcodeStats(
  qrcodeId: number,
  params: { date_from?: string; date_to?: string; page?: number; page_size?: number } = {},
): Promise<WechatQrcodeStats> {
  const response = await http.get<WechatQrcodeStats>(`/wechat/qrcodes/${qrcodeId}/stats`, { params });
  return response.data;
}

export async function fetchWechatUsers(
  params: {
    keyword?: string;
    channel?: string;
    binding?: string;
    page?: number;
    page_size?: number;
    sort?: "last_seen" | "first_seen";
    order?: "asc" | "desc";
  } = {}
): Promise<WechatUsersResponse> {
  const response = await http.get<WechatUsersResponse>("/wechat/users", { params });
  return response.data;
}

export async function fetchWechatStatsOverview(
  params: { days?: number; refresh?: boolean } = {},
): Promise<WechatStatsOverview> {
  const response = await http.get<WechatStatsOverview>("/wechat/stats/overview", {
    params: { days: params.days ?? 7, refresh: params.refresh ? 1 : 0 },
  });
  return response.data;
}

export async function fetchWechatAudienceList(
  params: {
    q?: string;
    page?: number;
    page_size?: number;
    sort?: "last_seen" | "first_seen";
    order?: "asc" | "desc";
  } = {},
): Promise<WechatAudienceListResponse> {
  const response = await http.get<WechatAudienceListResponse>("/wechat/audience", { params });
  return response.data;
}

export async function fetchWechatAudience(uid: string): Promise<WechatAudienceDetail> {
  const response = await http.get<WechatAudienceDetail>(`/wechat/audience/${encodeURIComponent(uid)}`);
  return response.data;
}

export async function fetchWechatAudienceRecords(
  uid: string,
  params: { type: WechatAudienceRecordType; page?: number; page_size?: number },
): Promise<WechatAudienceRecordsResponse> {
  const response = await http.get<WechatAudienceRecordsResponse>(
    `/wechat/audience/${encodeURIComponent(uid)}/records`,
    { params },
  );
  return response.data;
}

export async function renameWechatAudience(
  uid: string,
  displayName: string,
): Promise<{ uid: string; display_name: string }> {
  const response = await http.patch<{ uid: string; display_name: string }>(
    `/wechat/audience/${encodeURIComponent(uid)}`,
    { display_name: displayName },
  );
  return response.data;
}

export async function mergeWechatAudience(payload: {
  source_uid: string;
  target_uid: string;
}): Promise<{ uid: string; merged_from: string }> {
  const response = await http.post<{ uid: string; merged_from: string }>("/wechat/audience/merge", payload);
  return response.data;
}

export async function detachWechatAudienceLink(
  uid: string,
  linkId: number,
): Promise<{ uid: string; link_id: number; remaining_links: number }> {
  const response = await http.delete<{ uid: string; link_id: number; remaining_links: number }>(
    `/wechat/audience/${encodeURIComponent(uid)}/links/${linkId}`,
  );
  return response.data;
}

export async function syncWechatAudience(): Promise<Record<string, unknown>> {
  const response = await http.post<Record<string, unknown>>("/wechat/audience/sync");
  return response.data;
}

export async function fetchWechatMiniOverview(): Promise<WechatMiniOverview> {
  const response = await http.get<WechatMiniOverview>("/wechat/mini-admin/overview");
  return response.data;
}

export async function fetchWechatMiniSegments() {
  const response = await http.get<{ items: import("../types").WechatMiniSegment[] }>(
    "/wechat/mini-admin/segments"
  );
  return response.data;
}

export async function fetchWechatMiniSegmentUsers(
  segment: string,
  page = 1,
  pageSize = 20
) {
  const response = await http.get<{
    segment: string;
    label: string;
    total: number;
    page: number;
    page_size: number;
    users: import("../types").WechatMiniSegmentUser[];
  }>(`/wechat/mini-admin/segments/${encodeURIComponent(segment)}/users`, {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function sendWechatMiniSegmentNotice(
  segment: string,
  payload: import("../types").WechatMiniSegmentNoticePayload
) {
  const response = await http.post<{
    id: number;
    recipients: number;
    scope?: string;
    auto_repeat?: boolean;
    covers_later_today?: boolean;
  }>(
    `/wechat/mini-admin/segments/${encodeURIComponent(segment)}/notice`,
    payload
  );
  return response.data;
}

export type WechatMiniSegmentGiftGroup = {
  id: number;
  name: string;
  account_id: number;
  is_default: boolean;
};

export async function fetchWechatMiniSegmentGiftGroups(): Promise<{
  items: WechatMiniSegmentGiftGroup[];
}> {
  const response = await http.get<{ items: WechatMiniSegmentGiftGroup[] }>(
    "/wechat/mini-admin/segments/gift-groups"
  );
  return response.data;
}

export async function sendWechatMiniSegmentGift(
  segment: string,
  payload: import("../types").WechatMiniSegmentGiftPayload
) {
  const response = await http.post<import("../types").WechatMiniSegmentGiftResult>(
    `/wechat/mini-admin/segments/${encodeURIComponent(segment)}/gift`,
    payload
  );
  return response.data;
}

export async function fetchWechatMiniSegmentCampaigns(): Promise<{
  items: import("../types").WechatMiniSegmentCampaign[];
}> {
  const response = await http.get<{ items: import("../types").WechatMiniSegmentCampaign[] }>(
    "/wechat/mini-admin/segments/campaigns"
  );
  return response.data;
}

export async function fetchWechatMiniMaintenanceUsers(params: { days?: number; limit?: number } = {}): Promise<{
  items: import("../types").WechatMiniMaintenanceUser[];
  total: number;
  days: number;
  status_counts?: { pending: number; issued: number; ignored: number };
}> {
  const response = await http.get<{
    items: import("../types").WechatMiniMaintenanceUser[];
    total: number;
    days: number;
    status_counts?: { pending: number; issued: number; ignored: number };
  }>("/wechat/mini-admin/maintenance-users", { params });
  return response.data;
}

export async function ignoreWechatMiniMaintenanceUsers(payload: {
  targets: Array<{ user_id: number; uid: string; nickname?: string }>;
}): Promise<{ ignored: number }> {
  const response = await http.post<{ ignored: number }>(
    "/wechat/mini-admin/maintenance-users/ignore",
    payload
  );
  return response.data;
}

export async function disableWechatMiniSegmentCampaign(campaignId: number) {
  const response = await http.post<import("../types").WechatMiniSegmentCampaign>(
    "/wechat/mini-admin/segments/campaigns/" + encodeURIComponent(String(campaignId)) + "/disable"
  );
  return response.data;
}

export async function sendWechatMiniUsersGift(
  payload: import("../types").WechatMiniUsersGiftPayload
) {
  const response = await http.post<import("../types").WechatMiniSegmentGiftResult>(
    "/wechat/mini-admin/users/gift",
    payload
  );
  return response.data;
}

export async function fetchWechatMiniLive(): Promise<WechatMiniLive> {
  const response = await http.get<WechatMiniLive>("/wechat/mini-admin/live");
  return response.data;
}

export async function fetchWechatMiniUsers(params: { keyword?: string; page?: number; page_size?: number } = {}): Promise<{ total: number; page: number; page_size: number; items: WechatMiniUser[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: WechatMiniUser[] }>("/wechat/mini-admin/users", { params });
  return response.data;
}

export async function fetchWechatMiniUnlocks(params: { day?: string; page?: number; page_size?: number } = {}): Promise<{ total: number; page: number; page_size: number; items: WechatMiniUnlock[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: WechatMiniUnlock[] }>("/wechat/mini-admin/unlocks", { params });
  return response.data;
}

export async function fetchWechatSubscribeTemplates(params: { channel: "official" | "mini"; account_id?: number }): Promise<{ items: WechatSubscribeTemplate[] }> {
  const response = await http.get<{ items: WechatSubscribeTemplate[] }>("/wechat/notifications/templates", { params });
  return response.data;
}

export async function syncWechatSubscribeTemplates(payload: { channel: "official" | "mini"; account_id?: number }): Promise<{ items: WechatSubscribeTemplate[] }> {
  const response = await http.post<{ items: WechatSubscribeTemplate[] }>("/wechat/notifications/templates/sync", payload);
  return response.data;
}

export async function setWechatSubscribeTemplatePrimary(templatePk: number, isPrimary: boolean): Promise<WechatSubscribeTemplate> {
  const response = await http.post<WechatSubscribeTemplate>(`/wechat/notifications/templates/${templatePk}/primary`, { is_primary: isPrimary });
  return response.data;
}

export async function fetchWechatSubscribers(params: { channel: "official" | "mini"; account_id?: number; keyword?: string; page?: number; page_size?: number }): Promise<{ total: number; page: number; page_size: number; items: WechatSubscriber[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: WechatSubscriber[] }>("/wechat/notifications/subscribers", { params });
  return response.data;
}

export async function fetchWechatSubscriberTags(params: { channel: "official" | "mini"; account_id?: number }): Promise<{ items: string[] }> {
  const response = await http.get<{ items: string[] }>("/wechat/notifications/tags", { params });
  return response.data;
}

export type WechatNotificationPayload = {
  channel: "official" | "mini";
  account_id?: number;
  template_id: string;
  title?: string;
  audience_type: string;
  audience?: Record<string, unknown>;
  data?: Record<string, unknown>;
  page?: string;
};

export async function previewWechatNotification(payload: WechatNotificationPayload): Promise<{ count: number; sample: Array<{ id: number; nickname: string; openid_masked: string; tags: Array<number | string> }> }> {
  const response = await http.post<{ count: number; sample: Array<{ id: number; nickname: string; openid_masked: string; tags: Array<number | string> }> }>("/wechat/notifications/preview", payload);
  return response.data;
}

export async function sendWechatNotification(payload: WechatNotificationPayload): Promise<WechatNotification> {
  const response = await http.post<WechatNotification>("/wechat/notifications", payload);
  return response.data;
}

export async function fetchWechatNotifications(params: { channel?: string; source?: string; page?: number; page_size?: number } = {}): Promise<{ total: number; page: number; page_size: number; items: WechatNotification[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: WechatNotification[] }>("/wechat/notifications", { params });
  return response.data;
}

export async function fetchWechatNotification(notificationId: number): Promise<WechatNotification> {
  const response = await http.get<WechatNotification>(`/wechat/notifications/${notificationId}`);
  return response.data;
}

export async function syncWechatAccountSubscribers(accountId: number): Promise<{ total: number; synced: number }> {
  const response = await http.post<{ total: number; synced: number }>(`/wechat/accounts/${accountId}/subscribers/sync`);
  return response.data;
}

export async function fetchWechatKeywords(params: {
  account_id?: number;
  keyword?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatKeyword[] }> {
  const response = await http.get<{ total: number; items: WechatKeyword[] }>("/wechat/keywords", { params });
  return response.data;
}

export async function createWechatKeyword(payload: {
  account_id: number;
  keyword: string;
  match_type: string;
  reply_content: string;
  reply_image_url?: string;
  priority?: number;
  enabled?: boolean;
}): Promise<{ id: number }> {
  const response = await http.post<{ id: number }>("/wechat/keywords", payload);
  return response.data;
}

export async function updateWechatKeyword(keywordId: number, payload: Partial<{
  keyword: string;
  match_type: string;
  reply_content: string;
  reply_image_url: string;
  priority: number;
  enabled: boolean;
}>): Promise<{ id: number }> {
  const response = await http.put<{ id: number }>(`/wechat/keywords/${keywordId}`, payload);
  return response.data;
}

export async function deleteWechatKeyword(keywordId: number): Promise<void> {
  await http.delete(`/wechat/keywords/${keywordId}`);
}

export async function fetchWechatMessages(params: {
  account_id?: number;
  keyword?: string;
  direction?: string;
  msg_type?: string;
  event?: string;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: WechatMessage[] }> {
  const response = await http.get<{ total: number; items: WechatMessage[] }>("/wechat/messages", { params });
  return response.data;
}

export async function replyWechatMessage(messageId: number, content: string): Promise<{ id: number; status: string }> {
  const response = await http.post<{ id: number; status: string }>(`/wechat/messages/${messageId}/reply`, { content });
  return response.data;
}

export type WechatMiniReviewer = {
  id: number;
  uid?: string;
  channel?: string;
  nickname: string;
  avatar_url: string;
  is_reviewer: boolean;
  login_count: number;
  last_login_at: string | null;
};

export async function fetchWechatMiniReviewers(params?: { keyword?: string; only_reviewers?: boolean }): Promise<{ items: WechatMiniReviewer[] }> {
  const response = await http.get<{ items: WechatMiniReviewer[] }>("/wechat/mini-reviewers", { params });
  return response.data;
}

export async function updateWechatMiniReviewer(userId: number, isReviewer: boolean): Promise<{ id: number; is_reviewer: boolean }> {
  const response = await http.put<{ id: number; is_reviewer: boolean }>(`/wechat/mini-reviewers/${userId}`, { is_reviewer: isReviewer });
  return response.data;
}

export async function fetchWechatAlbumScenes(): Promise<{ items: { value: string; label: string }[] }> {
  const response = await http.get<{ items: { value: string; label: string }[] }>("/wechat/album-binding-scenes");
  return response.data;
}

export async function fetchWechatAlbumClients(): Promise<{ items: { value: string; label: string }[] }> {
  const response = await http.get<{ items: { value: string; label: string }[] }>("/wechat/album-binding-clients");
  return response.data;
}

export async function fetchWechatAlbumBindings(params: { account_id?: number; enabled?: boolean } = {}): Promise<{ items: WechatAlbumBinding[] }> {
  const response = await http.get<{ items: WechatAlbumBinding[] }>("/wechat/album-bindings", { params });
  return response.data;
}

export async function createWechatAlbumBinding(payload: Partial<WechatAlbumBinding> & { account_id: number; album_id: string }): Promise<WechatAlbumBinding> {
  const response = await http.post<WechatAlbumBinding>("/wechat/album-bindings", payload);
  return response.data;
}

export async function updateWechatAlbumBinding(bindingId: number, payload: Partial<WechatAlbumBinding>): Promise<WechatAlbumBinding> {
  const response = await http.put<WechatAlbumBinding>(`/wechat/album-bindings/${bindingId}`, payload);
  return response.data;
}

export async function disableWechatAlbumBinding(bindingId: number): Promise<void> {
  await http.delete(`/wechat/album-bindings/${bindingId}`);
}

export async function testWechatAlbumBinding(bindingId: number): Promise<{ short_url: string; code: string; account_type: string }> {
  const response = await http.post<{ short_url: string; code: string; account_type: string }>(`/wechat/album-bindings/${bindingId}/test`);
  return response.data;
}

export async function fetchWechatAlbumStats(params: { account_id?: number; binding_id?: number; date_from?: string; date_to?: string }): Promise<WechatAlbumStats> {
  const response = await http.get<WechatAlbumStats>("/wechat/album-bindings/stats", { params });
  return response.data;
}

export async function fetchWechatAlbumLinks(bindingId: number, params: { date?: string; status?: string; openid?: string; page?: number; page_size?: number }): Promise<{ total: number; page: number; page_size: number; items: WechatAlbumLink[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: WechatAlbumLink[] }>(`/wechat/album-bindings/${bindingId}/links`, { params });
  return response.data;
}

export async function fetchWechatAlbumLinkDetail(linkId: number): Promise<{ link: WechatAlbumLink; events: WechatAlbumLinkEvent[] }> {
  const response = await http.get<{ link: WechatAlbumLink; events: WechatAlbumLinkEvent[] }>(`/wechat/album-links/${linkId}`);
  return response.data;
}

export async function revokeWechatAlbumLink(linkId: number): Promise<void> {
  await http.post(`/wechat/album-links/${linkId}/revoke`);
}


export async function fetchWechatMiniAds(params: { kind?: string } = {}): Promise<{ items: WechatMiniAd[] }> {
  const response = await http.get<{ items: WechatMiniAd[] }>("/wechat/mini/ads", { params });
  return response.data;
}

export async function createWechatMiniAd(payload: {
  name: string;
  ad_unit_id: string;
  kind: string;
  weight: number;
  enabled: boolean;
  remark?: string;
}): Promise<WechatMiniAd> {
  const response = await http.post<WechatMiniAd>("/wechat/mini/ads", payload);
  return response.data;
}

export async function updateWechatMiniAd(adId: number, payload: {
  name?: string;
  ad_unit_id?: string;
  kind?: string;
  weight?: number;
  enabled?: boolean;
  remark?: string;
}): Promise<WechatMiniAd> {
  const response = await http.put<WechatMiniAd>(`/wechat/mini/ads/${adId}`, payload);
  return response.data;
}

export async function deleteWechatMiniAd(adId: number): Promise<WechatMiniAd> {
  const response = await http.delete<WechatMiniAd>(`/wechat/mini/ads/${adId}`);
  return response.data;
}


export async function fetchWechatMiniGroups(accountId: number, keyword = "") {
  const response = await http.get<{ items: import("../types").WechatMiniGroup[] }>(
    `/wechat/accounts/${accountId}/miniprogram/groups`,
    { params: { keyword } }
  );
  return response.data;
}

export async function createWechatMiniGroup(
  accountId: number,
  payload: {
    name: string;
    remark?: string;
    privileges?: import("../types").WechatMiniGroupPrivileges;
    default_duration?: string;
    is_default?: boolean;
  }
) {
  const response = await http.post<import("../types").WechatMiniGroup>(
    `/wechat/accounts/${accountId}/miniprogram/groups`,
    payload
  );
  return response.data;
}

export async function updateWechatMiniGroup(
  accountId: number,
  groupId: number,
  payload: {
    name?: string;
    remark?: string;
    privileges?: import("../types").WechatMiniGroupPrivileges;
    default_duration?: string;
    is_default?: boolean;
  }
) {
  const response = await http.patch<import("../types").WechatMiniGroup>(
    `/wechat/accounts/${accountId}/miniprogram/groups/${groupId}`,
    payload
  );
  return response.data;
}

export async function deleteWechatMiniGroup(accountId: number, groupId: number) {
  await http.delete(`/wechat/accounts/${accountId}/miniprogram/groups/${groupId}`);
}

export async function fetchWechatMiniGroupMembers(accountId: number, groupId: number) {
  const response = await http.get<{ items: import("../types").WechatMiniGroupMember[] }>(
    `/wechat/accounts/${accountId}/miniprogram/groups/${groupId}/members`
  );
  return response.data;
}

export async function backfillWechatMiniGroupMembers(accountId: number) {
  const response = await http.post<{ added: number; group_id: number; active_fixed: number }>(
    `/wechat/accounts/${accountId}/miniprogram/groups/backfill`
  );
  return response.data;
}

export async function regroupWechatMiniGroupsBySource(accountId: number) {
  const response = await http.post<{
    total: number;
    matched: number;
    switched: number;
    unchanged: number;
    skipped: number;
  }>(`/wechat/accounts/${accountId}/miniprogram/groups/regroup`);
  return response.data;
}

export async function addWechatMiniGroupMembers(
  accountId: number,
  groupId: number,
  userIds: number[],
  duration = ""
) {
  const response = await http.post<{ added: number; renewed?: number }>(
    `/wechat/accounts/${accountId}/miniprogram/groups/${groupId}/members`,
    { user_ids: userIds, duration }
  );
  return response.data;
}

export async function updateWechatMiniGroupMember(
  accountId: number,
  groupId: number,
  userId: number,
  duration: string
) {
  const response = await http.patch<{ duration: string; expires_at: string; permanent: boolean }>(
    `/wechat/accounts/${accountId}/miniprogram/groups/${groupId}/members/${userId}`,
    { duration }
  );
  return response.data;
}

export async function removeWechatMiniGroupMember(accountId: number, groupId: number, memberId: number) {
  await http.delete(`/wechat/accounts/${accountId}/miniprogram/groups/${groupId}/members/${memberId}`);
}

export async function fetchWechatMiniGroupCodes(accountId: number, groupId = 0) {
  const response = await http.get<{ items: import("../types").WechatMiniGroupCode[] }>(
    `/wechat/accounts/${accountId}/miniprogram/group-codes`,
    { params: { group_id: groupId } }
  );
  return response.data;
}

export async function createWechatMiniGroupCode(
  accountId: number,
  groupId: number,
  payload: { max_uses: number; expires_days: number }
) {
  const response = await http.post<import("../types").WechatMiniGroupCode>(
    `/wechat/accounts/${accountId}/miniprogram/groups/${groupId}/codes`,
    payload
  );
  return response.data;
}

export async function fetchWechatMiniLeaderboard(
  params: { kind?: import("../types").WechatLeaderboardKind; period?: import("../types").WechatLeaderboardPeriod; limit?: number } = {}
): Promise<import("../types").WechatLeaderboardResponse> {
  const response = await http.get<import("../types").WechatLeaderboardResponse>("/wechat/mini-admin/leaderboard", { params });
  return response.data;
}

export async function fetchWechatMiniPoints(
  accountId: number,
  params: { keyword?: string; page?: number; page_size?: number } = {}
) {
  const response = await http.get<{
    total: number;
    page: number;
    page_size: number;
    items: import("../types").WechatMiniPointUser[];
  }>(`/wechat/accounts/${accountId}/miniprogram/points`, { params });
  return response.data;
}

export async function adjustWechatMiniPoints(accountId: number, userId: number, payload: { delta: number; reason: string }) {
  const response = await http.post<import("../types").WechatMiniPointState>(
    `/wechat/accounts/${accountId}/miniprogram/points/${userId}/adjust`,
    payload
  );
  return response.data;
}

export async function fetchWechatMiniAccountUsers(
  accountId: number,
  params: { keyword?: string; page?: number; page_size?: number } = {}
) {
  const response = await http.get<{
    total: number;
    page: number;
    page_size: number;
    items: import("../types").WechatMiniUserRow[];
  }>(`/wechat/accounts/${accountId}/miniprogram/users`, { params });
  return response.data;
}

export async function fetchWechatMiniGrowthConfig(accountId: number): Promise<WechatMiniGrowthConfig> {
  const response = await http.get<WechatMiniGrowthConfig>(`/wechat/accounts/${accountId}/miniprogram/growth-config`);
  return response.data;
}

export async function saveWechatMiniGrowthConfig(
  accountId: number,
  payload: Partial<WechatMiniGrowthConfig>
): Promise<WechatMiniGrowthConfig> {
  const response = await http.put<WechatMiniGrowthConfig>(
    `/wechat/accounts/${accountId}/miniprogram/growth-config`,
    payload
  );
  return response.data;
}

export async function fetchWechatMiniMedals(accountId: number): Promise<WechatMiniMedalAdmin[]> {
  const response = await http.get<{ items: WechatMiniMedalAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/medals`
  );
  return response.data.items;
}

export async function createWechatMiniMedal(
  accountId: number,
  payload: WechatMiniMedalInput
): Promise<WechatMiniMedalAdmin[]> {
  const response = await http.post<{ items: WechatMiniMedalAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/medals`,
    payload
  );
  return response.data.items;
}

export async function updateWechatMiniMedal(
  accountId: number,
  medalId: number,
  payload: Partial<WechatMiniMedalInput>
): Promise<WechatMiniMedalAdmin[]> {
  const response = await http.put<{ items: WechatMiniMedalAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/medals/${medalId}`,
    payload
  );
  return response.data.items;
}

export async function deleteWechatMiniMedal(accountId: number, medalId: number): Promise<void> {
  await http.delete(`/wechat/accounts/${accountId}/miniprogram/medals/${medalId}`);
}

export async function grantWechatMiniMedal(
  accountId: number,
  medalId: number,
  userId: number
): Promise<void> {
  await http.post(`/wechat/accounts/${accountId}/miniprogram/medals/${medalId}/grant`, {
    user_id: userId,
  });
}

export async function fetchWechatMiniFrames(accountId: number): Promise<WechatMiniFrameAdmin[]> {
  const response = await http.get<{ items: WechatMiniFrameAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/frames`
  );
  return response.data.items;
}

export async function createWechatMiniFrame(
  accountId: number,
  payload: WechatMiniFrameInput
): Promise<WechatMiniFrameAdmin[]> {
  const response = await http.post<{ items: WechatMiniFrameAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/frames`,
    payload
  );
  return response.data.items;
}

export async function updateWechatMiniFrame(
  accountId: number,
  frameId: number,
  payload: Partial<WechatMiniFrameInput>
): Promise<WechatMiniFrameAdmin[]> {
  const response = await http.put<{ items: WechatMiniFrameAdmin[] }>(
    `/wechat/accounts/${accountId}/miniprogram/frames/${frameId}`,
    payload
  );
  return response.data.items;
}

export async function deleteWechatMiniFrame(accountId: number, frameId: number): Promise<void> {
  await http.delete(`/wechat/accounts/${accountId}/miniprogram/frames/${frameId}`);
}

export async function generateWechatMiniFrameStyle(
  accountId: number,
  payload: { name: string; hint?: string }
): Promise<{ style: WechatMiniFrameStyle }> {
  const response = await http.post<{ style: WechatMiniFrameStyle }>(
    `/wechat/accounts/${accountId}/miniprogram/frames/ai-style`,
    payload,
    { timeout: 60000 }
  );
  return response.data;
}

export async function generateWechatMiniFrameImage(
  accountId: number,
  payload: { name: string; hint?: string }
): Promise<WechatMiniFrameAiImageResult> {
  const response = await http.post<WechatMiniFrameAiImageResult>(
    `/wechat/accounts/${accountId}/miniprogram/frames/ai-image`,
    payload,
    { timeout: 240000 }
  );
  return response.data;
}

export async function fetchWechatMiniUserDetail(accountId: number, userId: number) {  const response = await http.get<import("../types").WechatMiniUserDetail>(
    `/wechat/accounts/${accountId}/miniprogram/users/${userId}`
  );
  return response.data;
}

export async function fetchWechatMiniProfileFields(accountId: number): Promise<WechatMiniProfileField[]> {
  const response = await http.get<{ items: WechatMiniProfileField[] }>(
    `/wechat/mini/accounts/${accountId}/profile-fields`
  );
  return response.data.items;
}

export async function createWechatMiniProfileField(
  accountId: number,
  payload: WechatMiniProfileFieldInput
): Promise<WechatMiniProfileField> {
  const response = await http.post<WechatMiniProfileField>(
    `/wechat/mini/accounts/${accountId}/profile-fields`,
    payload
  );
  return response.data;
}

export async function updateWechatMiniProfileField(
  accountId: number,
  fieldId: number,
  payload: WechatMiniProfileFieldInput
): Promise<WechatMiniProfileField> {
  const response = await http.put<WechatMiniProfileField>(
    `/wechat/mini/accounts/${accountId}/profile-fields/${fieldId}`,
    payload
  );
  return response.data;
}

export async function deleteWechatMiniProfileField(accountId: number, fieldId: number): Promise<void> {
  await http.delete(`/wechat/mini/accounts/${accountId}/profile-fields/${fieldId}`);
}

export async function fetchWechatMiniCheckins(
  accountId: number,
  params: { keyword?: string; page?: number; page_size?: number } = {}
) {
  const response = await http.get<{
    total: number;
    page: number;
    page_size: number;
    items: import("../types").WechatMiniCheckinRow[];
  }>(`/wechat/accounts/${accountId}/miniprogram/checkins`, { params });
  return response.data;
}

export async function fetchWechatMiniPointLogs(
  accountId: number,
  params: { keyword?: string; page?: number; page_size?: number } = {}
) {
  const response = await http.get<{
    total: number;
    page: number;
    page_size: number;
    items: import("../types").WechatMiniPointLogRow[];
  }>(`/wechat/accounts/${accountId}/miniprogram/point-logs`, { params });
  return response.data;
}

export async function fetchMiniNotices(
  params: { keyword?: string; scope?: string; enabled?: boolean; page?: number; page_size?: number } = {}
): Promise<{ total: number; page: number; page_size: number; items: import("../types").MiniNotice[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: import("../types").MiniNotice[] }>(
    "/wechat/mini-admin/notices",
    { params }
  );
  return response.data;
}

export async function fetchMiniNoticeTargets(): Promise<import("../types").MiniNoticeTargets> {
  const response = await http.get<import("../types").MiniNoticeTargets>("/wechat/mini-admin/notice-targets");
  return response.data;
}

export async function createMiniNotice(payload: import("../types").MiniNoticePayload): Promise<import("../types").MiniNotice> {
  const response = await http.post<import("../types").MiniNotice>("/wechat/mini-admin/notices", payload);
  return response.data;
}

export async function updateMiniNotice(
  noticeId: number,
  payload: import("../types").MiniNoticePayload
): Promise<import("../types").MiniNotice> {
  const response = await http.put<import("../types").MiniNotice>(`/wechat/mini-admin/notices/${noticeId}`, payload);
  return response.data;
}

export async function deleteMiniNotice(noticeId: number): Promise<{ id: number; deleted: boolean }> {
  const response = await http.delete<{ id: number; deleted: boolean }>(`/wechat/mini-admin/notices/${noticeId}`);
  return response.data;
}

export async function aiComposeMiniNotice(payload: {
  prompt: string;
  title?: string;
  body?: string;
  segment_label?: string;
}): Promise<{ title: string; body: string }> {
  const response = await http.post<{ title: string; body: string }>(
    "/wechat/mini-admin/notices/ai-compose",
    payload
  );
  return response.data;
}

export async function fetchWechatBrokenOverview(): Promise<{
  scan: import("../types").WechatBrokenScan;
  running_scan: import("../types").WechatBackgroundTask | null;
  tasks: import("../types").WechatBackgroundTask[];
}> {
  const response = await http.get<{
    scan: import("../types").WechatBrokenScan;
    running_scan: import("../types").WechatBackgroundTask | null;
    tasks: import("../types").WechatBackgroundTask[];
  }>("/wechat/mini-admin/broken-images");
  return response.data;
}

export async function startWechatBrokenScan(): Promise<{
  already_running: boolean;
  task: import("../types").WechatBackgroundTask;
}> {
  const response = await http.post<{
    already_running: boolean;
    task: import("../types").WechatBackgroundTask;
  }>("/wechat/mini-admin/broken-images/scan");
  return response.data;
}

export async function fetchWechatBrokenTask(
  taskId: string
): Promise<{ task: import("../types").WechatBackgroundTask }> {
  const response = await http.get<{ task: import("../types").WechatBackgroundTask }>(
    `/wechat/mini-admin/broken-images/tasks/${encodeURIComponent(taskId)}`
  );
  return response.data;
}

export async function fetchWechatBindingBrokenImages(
  bindingId: number,
  params: { page?: number; limit?: number } = {}
): Promise<{
  binding_id: number;
  album_id: string;
  album_name: string;
  total: number;
  page: number;
  limit: number;
  items: import("../types").WechatBrokenImageItem[];
}> {
  const response = await http.get<{
    binding_id: number;
    album_id: string;
    album_name: string;
    total: number;
    page: number;
    limit: number;
    items: import("../types").WechatBrokenImageItem[];
  }>(`/wechat/mini-admin/bindings/${bindingId}/broken-images`, { params });
  return response.data;
}

export async function refreshWechatBrokenImage(bindingId: number, imageId: string) {
  const response = await http.post<{ ok: boolean; image_id: string; url?: string }>(
    `/wechat/mini-admin/bindings/${bindingId}/broken-images/${encodeURIComponent(imageId)}/refresh`
  );
  return response.data;
}

export async function deleteWechatBrokenImage(bindingId: number, imageId: string) {
  const response = await http.post<{ ok: boolean; image_id: string; deleted: number }>(
    `/wechat/mini-admin/bindings/${bindingId}/broken-images/${encodeURIComponent(imageId)}/delete`
  );
  return response.data;
}

export async function startWechatBindingBrokenRefresh(bindingId: number) {
  const response = await http.post<{
    already_running: boolean;
    task: import("../types").WechatBackgroundTask;
  }>(`/wechat/mini-admin/bindings/${bindingId}/broken-images/refresh-all`);
  return response.data;
}

export async function deleteAllWechatBindingBrokenImages(bindingId: number) {
  const response = await http.post<{ ok: boolean; total: number; deleted: number }>(
    `/wechat/mini-admin/bindings/${bindingId}/broken-images/delete-all`
  );
  return response.data;
}

export type PublicRandomImageField = {
  source: string;
  target: string;
  enabled: boolean;
};

export type PublicRandomImageConfig = {
  enabled: boolean;
  album_id: string;
  album_name: string;
  default_format: "json" | "image";
  fields: PublicRandomImageField[];
  updated_at?: string | null;
  field_options?: Record<string, string>;
};

export type PublicApiKeyRecord = {
  id: number;
  name: string;
  key: string;
  masked: string;
  note: string;
  enabled: boolean;
  request_count: number;
  last_used_at?: string | null;
  created_at?: string | null;
};

export async function fetchPublicRandomImageConfig(): Promise<PublicRandomImageConfig> {
  const response = await http.get<PublicRandomImageConfig>("/admin/random-image/config");
  return response.data;
}

export async function updatePublicRandomImageConfig(
  payload: Partial<PublicRandomImageConfig>
): Promise<PublicRandomImageConfig> {
  const response = await http.put<PublicRandomImageConfig>("/admin/random-image/config", payload);
  return response.data;
}

export async function fetchPublicRandomImageAlbums(): Promise<{ items: Array<{ id: string; name: string }> }> {
  const response = await http.get<{ items: Array<{ id: string; name: string }> }>("/admin/random-image/albums");
  return response.data;
}

export async function testPublicRandomImage(payload: {
  album_id?: string;
  fields?: PublicRandomImageField[];
}): Promise<{ payload: Record<string, unknown>; image: string; thumb: string; album_id: string }> {
  const response = await http.post<{ payload: Record<string, unknown>; image: string; thumb: string; album_id: string }>(
    "/admin/random-image/test",
    payload
  );
  return response.data;
}

export async function fetchPublicApiKeys(): Promise<{ items: PublicApiKeyRecord[] }> {
  const response = await http.get<{ items: PublicApiKeyRecord[] }>("/admin/random-image/keys");
  return response.data;
}

export async function createPublicApiKey(payload: { name?: string; note?: string }): Promise<PublicApiKeyRecord> {
  const response = await http.post<PublicApiKeyRecord>("/admin/random-image/keys", payload);
  return response.data;
}

export async function updatePublicApiKey(
  keyId: number,
  payload: { name?: string; note?: string; enabled?: boolean; rotate?: boolean }
): Promise<PublicApiKeyRecord> {
  const response = await http.put<PublicApiKeyRecord>(`/admin/random-image/keys/${keyId}`, payload);
  return response.data;
}

export async function deletePublicApiKey(keyId: number): Promise<{ ok: boolean }> {
  const response = await http.delete<{ ok: boolean }>(`/admin/random-image/keys/${keyId}`);
  return response.data;
}

export type OpenApiKeyRecord = {
  id: number;
  name: string;
  prefix: string;
  masked: string;
  scopes: string[];
  note: string;
  enabled: boolean;
  quota_daily: number;
  rate_limit_per_min: number;
  used_today: number;
  used_day: string;
  request_count: number;
  last_used_at?: string | null;
  expires_at?: string | null;
  revoked_at?: string | null;
  created_at?: string | null;
  key?: string;
};

export type OpenApiUsageSummary = {
  days: number;
  total: number;
  success: number;
  errors: number;
  bytes: number;
  avg_latency_ms: number;
  by_day: Array<{ date: string; count: number; errors: number; bytes: number }>;
  by_endpoint: Array<{ endpoint: string; count: number; errors: number; avg_latency_ms: number }>;
  by_key: Array<{ key_id: number; count: number; errors: number }>;
  recent_errors: Array<{
    id: number;
    key_id: number;
    endpoint: string;
    method: string;
    status_code: number;
    latency_ms: number;
    ip: string;
    created_at?: string | null;
  }>;
};

export async function fetchOpenApiKeys(): Promise<{ items: OpenApiKeyRecord[] }> {
  const response = await http.get<{ items: OpenApiKeyRecord[] }>("/admin/openapi/keys");
  return response.data;
}

export async function createOpenApiKey(payload: {
  name?: string;
  note?: string;
  scopes?: string[];
  quota_daily?: number;
  rate_limit_per_min?: number;
  expires_at?: string | null;
}): Promise<OpenApiKeyRecord> {
  const response = await http.post<OpenApiKeyRecord>("/admin/openapi/keys", payload);
  return response.data;
}

export async function updateOpenApiKey(
  keyId: number,
  payload: {
    name?: string;
    note?: string;
    scopes?: string[];
    quota_daily?: number;
    rate_limit_per_min?: number;
    enabled?: boolean;
    rotate?: boolean;
    expires_at?: string | null;
  }
): Promise<OpenApiKeyRecord> {
  const response = await http.put<OpenApiKeyRecord>(`/admin/openapi/keys/${keyId}`, payload);
  return response.data;
}

export async function deleteOpenApiKey(keyId: number): Promise<{ ok: boolean }> {
  const response = await http.delete<{ ok: boolean }>(`/admin/openapi/keys/${keyId}`);
  return response.data;
}

export async function fetchOpenApiUsage(params?: {
  days?: number;
  key_id?: number;
}): Promise<OpenApiUsageSummary> {
  const response = await http.get<OpenApiUsageSummary>("/admin/openapi/usage", {
    params: {
      days: params?.days ?? 7,
      ...(params?.key_id ? { key_id: params.key_id } : {}),
    },
  });
  return response.data;
}

export async function fetchOpenApiScopes(): Promise<{
  scopes: Record<string, string>;
  defaults: string[];
}> {
  const response = await http.get<{ scopes: Record<string, string>; defaults: string[] }>(
    "/admin/openapi/scopes"
  );
  return response.data;
}

export type WechatDailyArticle = {
  msg_id: string;
  title: string;
  read_count: number;
  share_count: number;
  like_count: number;
  fav_count: number;
  comment_count: number;
  source: string;
};

export type WechatDailyAccount = {
  account_id: number;
  name: string;
  account_type: string;
  enabled: boolean;
  source: string;
  error: string;
  fans_total: number;
  new_fans: number;
  cancel_fans: number;
  net_fans: number;
  read_total: number;
  share_total: number;
  fav_total: number;
  like_total: number;
  articles: WechatDailyArticle[];
};

export type WechatDailyStats = {
  date: string;
  synced: boolean;
  accounts: WechatDailyAccount[];
  totals: {
    fans_total: number;
    new_fans: number;
    cancel_fans: number;
    net_fans: number;
    read_count: number;
    share_count: number;
    fav_count: number;
    like_count: number;
    article_count: number;
  };
  generated_at: string;
};

export type WechatStatsTrend = {
  days: number;
  start: string;
  end: string;
  items: Array<{
    date: string;
    fans_total: number;
    new_fans: number;
    cancel_fans: number;
    net_fans: number;
    read_count: number;
    share_count: number;
    fav_count: number;
  }>;
};

export async function fetchWechatDailyStats(params?: {
  date?: string;
  account_id?: number;
  refresh?: boolean;
}): Promise<WechatDailyStats> {
  const response = await http.get<WechatDailyStats>("/wechat/stats/daily", {
    params: {
      date: params?.date || "",
      ...(params?.account_id ? { account_id: params.account_id } : {}),
      ...(params?.refresh ? { refresh: 1 } : {}),
    },
  });
  return response.data;
}

export async function fetchWechatStatsTrend(params?: {
  days?: number;
  account_id?: number;
}): Promise<WechatStatsTrend> {
  const response = await http.get<WechatStatsTrend>("/wechat/stats/trend", {
    params: {
      days: params?.days ?? 30,
      ...(params?.account_id ? { account_id: params.account_id } : {}),
    },
  });
  return response.data;
}

export async function syncWechatDailyStats(payload?: {
  date?: string;
  days?: number;
  account_id?: number;
}): Promise<{ date?: string; accounts?: Array<{ account_id: number; name: string; source: string; error: string }>; results?: unknown[] }> {
  const response = await http.post("/wechat/stats/daily/sync", payload || {});
  return response.data;
}

export async function sendWechatDailyReport(payload?: {
  date?: string;
  to?: string;
}): Promise<{ ok: boolean; date: string; to: string; subject: string; text: string; error: string }> {
  const response = await http.post("/wechat/stats/daily/report", payload || {});
  return response.data;
}

export async function previewWechatDailyReport(date?: string): Promise<{ subject: string; text: string }> {
  const response = await http.get<{ subject: string; text: string }>("/wechat/stats/daily/report-preview", {
    params: { date: date || "" },
  });
  return response.data;
}

export async function fetchWechatDailyReportLogs(limit = 14): Promise<{
  items: Array<{ id: number; report_date: string; to: string; ok: boolean; error: string; created_at?: string | null }>;
}> {
  const response = await http.get<{ items: Array<{ id: number; report_date: string; to: string; ok: boolean; error: string; created_at?: string | null }> }>("/wechat/stats/daily/report-logs", {
    params: { limit },
  });
  return response.data;
}

export type WechatTitleVariant = {
  id: number;
  experiment_id: number;
  draft_id?: number | null;
  account_id: number;
  title: string;
  is_control: boolean;
  read_count: number;
  share_count: number;
  fav_count: number;
  fans_total: number;
  read_rate: number;
  synced_at?: string | null;
  draft_title: string;
  draft_status: string;
  published_at?: string | null;
  lift_vs_control?: number | null;
  is_winner: boolean;
};

export type WechatTitleExperiment = {
  id: number;
  name: string;
  note: string;
  metric: string;
  status: string;
  start_at?: string | null;
  end_at?: string | null;
  winner_variant_id?: number | null;
  variant_count: number;
  created_at?: string | null;
  updated_at?: string | null;
  variants?: WechatTitleVariant[];
  winner?: { variant_id: number; title: string } | null;
  computed_winner_variant_id?: number | null;
};

export async function fetchTitleExperiments(): Promise<{ items: WechatTitleExperiment[] }> {
  const response = await http.get<{ items: WechatTitleExperiment[] }>("/wechat/titles/ab");
  return response.data;
}

export async function createTitleExperiment(payload: {
  name?: string;
  note?: string;
  metric?: string;
}): Promise<WechatTitleExperiment> {
  const response = await http.post<WechatTitleExperiment>("/wechat/titles/ab", payload);
  return response.data;
}

export async function fetchTitleExperiment(id: number): Promise<WechatTitleExperiment> {
  const response = await http.get<WechatTitleExperiment>(`/wechat/titles/ab/${id}`);
  return response.data;
}

export async function updateTitleExperiment(
  id: number,
  payload: { name?: string; note?: string; metric?: string; status?: string }
): Promise<WechatTitleExperiment> {
  const response = await http.put<WechatTitleExperiment>(`/wechat/titles/ab/${id}`, payload);
  return response.data;
}

export async function deleteTitleExperiment(id: number): Promise<{ ok: boolean }> {
  const response = await http.delete<{ ok: boolean }>(`/wechat/titles/ab/${id}`);
  return response.data;
}

export async function addTitleVariant(
  id: number,
  payload: { draft_id?: number; title?: string; is_control?: boolean }
): Promise<WechatTitleExperiment> {
  const response = await http.post<WechatTitleExperiment>(`/wechat/titles/ab/${id}/variants`, payload);
  return response.data;
}

export async function deleteTitleVariant(id: number, variantId: number): Promise<WechatTitleExperiment> {
  const response = await http.delete<WechatTitleExperiment>(`/wechat/titles/ab/${id}/variants/${variantId}`);
  return response.data;
}

export async function refreshTitleExperiment(id: number): Promise<WechatTitleExperiment> {
  const response = await http.post<WechatTitleExperiment>(`/wechat/titles/ab/${id}/refresh`, {});
  return response.data;
}

export async function finishTitleExperiment(id: number): Promise<WechatTitleExperiment> {
  const response = await http.post<WechatTitleExperiment>(`/wechat/titles/ab/${id}/finish`, {});
  return response.data;
}

export async function fetchR2Directory(params?: { prefix?: string; continuation_token?: string; max_keys?: number }): Promise<import("../types").R2DirectoryResult> {
  const response = await http.get<import("../types").R2DirectoryResult>("/r2/directory", {
    params: {
      prefix: params?.prefix || "",
      ...(params?.continuation_token ? { continuation_token: params.continuation_token } : {}),
      max_keys: params?.max_keys ?? 200,
    },
    timeout: 60000,
  });
  return response.data;
}

export async function fetchR2Stats(params?: { prefix?: string }): Promise<import("../types").R2StatsResult> {
  const response = await http.get<import("../types").R2StatsResult>("/r2/stats", {
    params: { prefix: params?.prefix || "" },
    timeout: 180000,
  });
  return response.data;
}

export async function fetchMatrixAccounts(params?: { platform?: string }): Promise<{ items: import("../types").MatrixAccount[] }> {
  const r = await http.get("/matrix/accounts", { params: params || {} });
  return r.data;
}

export async function createMatrixAccount(payload: Partial<import("../types").MatrixAccount>): Promise<{ id: number }> {
  const r = await http.post("/matrix/accounts", payload);
  return r.data;
}

export async function updateMatrixAccount(id: number, payload: Partial<import("../types").MatrixAccount>): Promise<{ id: number }> {
  const r = await http.put(`/matrix/accounts/${id}`, payload);
  return r.data;
}

export async function deleteMatrixAccount(id: number): Promise<{ ok: boolean }> {
  const r = await http.delete(`/matrix/accounts/${id}`);
  return r.data;
}

export async function fetchMatrixSources(): Promise<{ items: import("../types").MatrixSource[] }> {
  const r = await http.get("/matrix/sources");
  return r.data;
}

export async function extractMatrixSources(source_keys: string[]): Promise<{
  created: { id: number; key: string; platform: string; name: string }[];
  skipped: string[];
  missing: string[];
}> {
  const r = await http.post("/matrix/extract", { source_keys });
  return r.data;
}

export async function importMatrixHomeUrl(payload: {
  url: string;
  platform?: string;
  name?: string;
  enabled?: boolean;
}): Promise<{ id: number; created: boolean; platform: string; name: string }> {
  const r = await http.post("/matrix/import-url", payload);
  return r.data;
}

export async function fetchMatrixPublic(): Promise<import("../types").MatrixPublicPayload> {
  const r = await http.get("/matrix/public");
  return r.data;
}

export async function pushMatrixEvent(payload: {
  event_type: string;
  account_id?: number;
  visitor_key?: string;
  qrcode_id?: number;
}): Promise<{ ok: boolean }> {
  const r = await http.post("/matrix/events", payload);
  return r.data;
}

export async function fetchMatrixStats(days = 30): Promise<import("../types").MatrixStats> {
  const r = await http.get("/matrix/stats", { params: { days } });
  return r.data;
}

export async function fetchMatrixBindings(): Promise<{ items: import("../types").MatrixBinding[] }> {
  const r = await http.get("/matrix/bindings");
  return r.data;
}

export async function createMatrixBinding(payload: {
  a_platform: string;
  a_ref_id: string;
  a_label?: string;
  b_platform: string;
  b_ref_id: string;
  b_label?: string;
  enabled?: boolean;
}): Promise<{ id: number }> {
  const r = await http.post("/matrix/bindings", payload);
  return r.data;
}

export async function deleteMatrixBinding(id: number): Promise<{ ok: boolean }> {
  const r = await http.delete(`/matrix/bindings/${id}`);
  return r.data;
}

export async function fetchUnifiedCapabilities(): Promise<{ items: import("../types").UnifiedCapability[]; engine: string }> {
  const r = await http.get("/unified-publish/capabilities");
  return r.data;
}

export async function prefillUnifiedFromDraft(payload: { source_type: string; source_id: string }): Promise<{
  source_type: string;
  source_id: string;
  title: string;
  body_html: string;
  body_markdown: string;
  media_urls: string[];
  account_id: number;
}> {
  const r = await http.post("/unified-publish/prefill", payload);
  return r.data;
}

export async function createUnifiedJob(payload: import("../types").UnifiedCreatePayload): Promise<import("../types").UnifiedJob> {
  const r = await http.post("/unified-publish/jobs", payload);
  return r.data;
}

export async function fetchUnifiedJobs(params?: { page?: number; page_size?: number }): Promise<{
  total: number;
  page: number;
  page_size: number;
  items: import("../types").UnifiedJob[];
}> {
  const r = await http.get("/unified-publish/jobs", { params: params || {} });
  return r.data;
}

export async function fetchUnifiedJob(id: number): Promise<import("../types").UnifiedJob> {
  const r = await http.get(`/unified-publish/jobs/${id}`);
  return r.data;
}

export async function retryUnifiedTarget(jobId: number, targetId: number): Promise<{ ok: boolean }> {
  const r = await http.post(`/unified-publish/jobs/${jobId}/targets/${targetId}/retry`);
  return r.data;
}

export type MiniOpsSegmentOption = { key: string; label: string };
export type MiniOpsRewardOption = { key: string; label: string };
export type MiniOpsGroupOption = { id: number; name: string; account_id?: number };
export type MiniOpsItemOption = { id: string; name: string; category: string };
export type MiniOpsAlbumOption = { id: number; album_id: string; album_name: string; account_id: number };
export type MiniOpsBinding = {
  id: number;
  account_id: number;
  button_key: string;
  label: string;
  channel: "mini" | "official" | "both";
  mini_template_id: string;
  official_template_id: string;
  page: string;
  title: string;
  content: string;
  data_json: Record<string, string>;
  enabled: boolean;
  sort: number;
  updated_at?: string | null;
};
export type MiniOpsRule = {
  id: number;
  account_id: number;
  name: string;
  segments: string[];
  trigger_mode: "login" | "schedule";
  reward_type: string;
  reward_payload: Record<string, unknown>;
  return_days: number;
  cooldown_days: number;
  daily_cap: number;
  notify_enabled: boolean;
  notify_button_key: string;
  start_at?: string | null;
  end_at?: string | null;
  priority: number;
  enabled: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};
export type MiniOpsGrant = {
  id: number;
  rule_id: number;
  rule_name: string;
  user_id: number;
  user_uid?: string;
  user_nickname?: string;
  segment: string;
  grant_date: string;
  reward_type: string;
  reward_payload: Record<string, unknown>;
  status: string;
  note: string;
  created_at?: string | null;
};

export async function fetchMiniOpsMeta(): Promise<{
  login_segments: MiniOpsSegmentOption[];
  schedule_segments: MiniOpsSegmentOption[];
  reward_types: MiniOpsRewardOption[];
  groups: MiniOpsGroupOption[];
  items: MiniOpsItemOption[];
  albums: MiniOpsAlbumOption[];
  bindings: MiniOpsBinding[];
}> {
  const r = await http.get("/wechat/mini-admin/ops/meta");
  return r.data;
}

export async function fetchMiniOpsRules(accountId = 0): Promise<{ items: MiniOpsRule[] }> {
  const r = await http.get("/wechat/mini-admin/ops/rules", { params: { account_id: accountId } });
  return r.data;
}

export async function createMiniOpsRule(payload: Partial<MiniOpsRule>): Promise<MiniOpsRule> {
  const r = await http.post("/wechat/mini-admin/ops/rules", payload);
  return r.data;
}

export async function updateMiniOpsRule(id: number, payload: Partial<MiniOpsRule>): Promise<MiniOpsRule> {
  const r = await http.put(`/wechat/mini-admin/ops/rules/${id}`, payload);
  return r.data;
}

export async function toggleMiniOpsRule(id: number): Promise<MiniOpsRule> {
  const r = await http.post(`/wechat/mini-admin/ops/rules/${id}/toggle`);
  return r.data;
}

export async function deleteMiniOpsRule(id: number): Promise<{ ok: boolean }> {
  const r = await http.delete(`/wechat/mini-admin/ops/rules/${id}`);
  return r.data;
}

export async function fetchMiniOpsGrants(params: { rule_id?: number; page?: number; page_size?: number }): Promise<{
  total: number;
  page: number;
  page_size: number;
  items: MiniOpsGrant[];
}> {
  const r = await http.get("/wechat/mini-admin/ops/grants", { params: params || {} });
  return r.data;
}

export async function fetchMiniOpsBindings(accountId = 0): Promise<{ items: MiniOpsBinding[] }> {
  const r = await http.get("/wechat/mini-admin/ops/bindings", { params: { account_id: accountId } });
  return r.data;
}

export async function createMiniOpsBinding(payload: Partial<MiniOpsBinding>): Promise<MiniOpsBinding> {
  const r = await http.post("/wechat/mini-admin/ops/bindings", payload);
  return r.data;
}

export async function updateMiniOpsBinding(id: number, payload: Partial<MiniOpsBinding>): Promise<MiniOpsBinding> {
  const r = await http.put(`/wechat/mini-admin/ops/bindings/${id}`, payload);
  return r.data;
}

export async function toggleMiniOpsBinding(id: number): Promise<MiniOpsBinding> {
  const r = await http.post(`/wechat/mini-admin/ops/bindings/${id}/toggle`);
  return r.data;
}

// ---- 小程序活动（限时免广告等）----

export type MiniActivity = {
  id: number;
  name: string;
  description: string;
  effect: string;
  effect_label: string;
  album_ids: string[];
  album_names: string[];
  banner_text: string;
  start_at: string | null;
  end_at: string | null;
  enabled: boolean;
  status: "active" | "pending" | "ended" | "disabled" | string;
  active: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

export type MiniActivityInput = {
  name: string;
  description?: string;
  effect?: string;
  album_ids?: string[];
  album_names?: string[];
  banner_text?: string;
  start_at?: string;
  end_at?: string;
  enabled?: boolean;
};

export async function fetchMiniActivities(): Promise<{ items: MiniActivity[] }> {
  const r = await http.get("/wechat/mini-admin/activities");
  return r.data;
}

export async function createMiniActivity(payload: MiniActivityInput): Promise<MiniActivity> {
  const r = await http.post("/wechat/mini-admin/activities", payload);
  return r.data;
}

export async function updateMiniActivity(id: number, payload: MiniActivityInput): Promise<MiniActivity> {
  const r = await http.put(`/wechat/mini-admin/activities/${id}`, payload);
  return r.data;
}

export async function toggleMiniActivity(id: number): Promise<MiniActivity> {
  const r = await http.post(`/wechat/mini-admin/activities/${id}/toggle`);
  return r.data;
}

export async function deleteMiniActivity(id: number): Promise<{ ok: boolean }> {
  const r = await http.delete(`/wechat/mini-admin/activities/${id}`);
  return r.data;
}

// ---- QTB 融合视图（第二代 STB 融合页面）----

export type QtbStbOverview = {
  mode: string;
  modeUpdatedAt?: string | null;
  mongoReachable: boolean;
  counts: { albums: number; publicAlbums: number; images: number; users: number };
  storageBytes: number;
  site: { url: string; albumDomain: string };
};

export type QtbStbAlbum = {
  _id: string;
  name: string;
  permission: string;
  owner: string;
  domainSlug: string;
  allowTouristUpload?: boolean;
  imageCount: number;
  viewCount: number;
  followerCount: number;
  cover: string;
  createdAt?: string | null;
  updatedAt?: string | null;
};

export type QtbStbImage = {
  _id: string;
  name: string;
  url: string;
  thumb: string;
  size: number;
  width?: number | null;
  height?: number | null;
  isPublic: boolean;
  remarks: string;
  tags: string[];
  date?: string | null;
};

export async function fetchQtbStbOverview(): Promise<QtbStbOverview> {
  const response = await http.get<QtbStbOverview>("/qtb/stb/overview");
  return response.data;
}

export async function queryQtbStbAlbums(
  params: { page?: number; page_size?: number; keyword?: string; permission?: string } = {}
): Promise<{ items: QtbStbAlbum[]; total: number; page: number; pageSize: number }> {
  const response = await http.get("/qtb/stb/albums", { params });
  return response.data;
}

export async function fetchQtbStbAlbumImages(
  albumId: string,
  params: { page?: number; page_size?: number } = {}
): Promise<{
  album: { _id: string; name: string };
  items: QtbStbImage[];
  total: number;
  page: number;
  pageSize: number;
}> {
  const response = await http.get(`/qtb/stb/albums/${albumId}/images`, { params });
  return response.data;
}

export type QtbStbAlbumUpdate = {
  name?: string;
  permission?: string;
  domainSlug?: string;
  allowTouristUpload?: boolean;
  coverImage?: string | null;
};

export async function updateQtbStbAlbum(
  albumId: string,
  payload: QtbStbAlbumUpdate
): Promise<{ message: string; album: QtbStbAlbum }> {
  const response = await http.patch(`/qtb/stb/albums/${albumId}`, payload);
  return response.data;
}

export async function deleteQtbStbAlbum(albumId: string): Promise<{ message: string }> {
  const response = await http.delete(`/qtb/stb/albums/${albumId}`);
  return response.data;
}

export type QtbStbUser = {
  _id: string;
  username: string;
  email: string;
  role: string;
  status: string;
  founder: boolean;
  storageGroupId: string;
  createdAt?: string | null;
  lastLogin?: string | null;
};

export type QtbStbStorageGroup = {
  _id: string;
  name: string;
  enabled: boolean;
  storageSourceId: string;
  createdAt?: string | null;
  updatedAt?: string | null;
};

export type QtbStbUploadLog = {
  _id: string;
  originalName: string;
  format: string;
  size: number;
  width?: number | null;
  height?: number | null;
  ip: string;
  owner: string;
  imageUrl: string;
  createdAt?: string | null;
};

export async function queryQtbStbUsers(
  params: { page?: number; page_size?: number; keyword?: string } = {}
): Promise<{ items: QtbStbUser[]; total: number; page: number; pageSize: number }> {
  const response = await http.get("/qtb/stb/users", { params });
  return response.data;
}

export async function fetchQtbStbStorageGroups(): Promise<{
  items: QtbStbStorageGroup[];
  total: number;
}> {
  const response = await http.get("/qtb/stb/storage-groups");
  return response.data;
}

export async function fetchQtbStbConfig(): Promise<{ config: Record<string, unknown> }> {
  const response = await http.get("/qtb/stb/config");
  return response.data;
}

export async function queryQtbStbUploadLogs(
  params: { page?: number; page_size?: number } = {}
): Promise<{ items: QtbStbUploadLog[]; total: number; page: number; pageSize: number }> {
  const response = await http.get("/qtb/stb/upload-logs", { params });
  return response.data;
}

export async function fetchQtbStbSessionToken(): Promise<{
  token: string;
  user: { _id: string; username: string; role: string };
}> {
  const response = await http.get("/qtb/stb/session-token");
  return response.data;
}

// ---------------------------------------------------------------------------
// APP 管理：启动页 + App 内通知（弹窗 / 页面 / 机制）
// ---------------------------------------------------------------------------

export interface AppSplashConfig {
  splash_url: string;
  splash_enabled: boolean;
  splash_seconds?: number;
}

export interface AppNoticeItem {
  id: number;
  title: string;
  body: string;
  image_url: string;
  action_label: string;
  action_url: string;
  display_mode: string;
  page_key: string;
  trigger_key: string;
  target: string;
  target_ref: string;
  freq: string;
  active: boolean;
  start_at?: string;
  end_at?: string;
  created_at?: string;
}

export async function fetchAdminAppSplash(): Promise<AppSplashConfig> {
  const response = await http.get("/wechat/app/splash");
  return response.data;
}

export async function saveAdminAppSplash(payload: AppSplashConfig): Promise<AppSplashConfig> {
  const response = await http.post("/wechat/app/splash", payload);
  return response.data;
}

export async function uploadAdminAppSplash(file: File): Promise<AppSplashConfig> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post("/wechat/app/splash/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
}

export async function fetchAdminAppNotices(): Promise<{ items: AppNoticeItem[] }> {
  const response = await http.get("/wechat/app/notices");
  return response.data;
}

export async function createAdminAppNotice(payload: Partial<AppNoticeItem>): Promise<AppNoticeItem> {
  const response = await http.post("/wechat/app/notices", payload);
  return response.data;
}

export async function updateAdminAppNotice(
  id: number,
  payload: Partial<AppNoticeItem>
): Promise<AppNoticeItem> {
  const response = await http.put(`/wechat/app/notices/${id}`, payload);
  return response.data;
}

export async function deleteAdminAppNotice(id: number): Promise<void> {
  await http.delete(`/wechat/app/notices/${id}`);
}


// ---------------------------------------------------------------------------
// App 专区在线阅读
// ---------------------------------------------------------------------------

export type ReaderDocItem = {
  id: number;
  kind: "pdf" | "article";
  title: string;
  summary: string;
  cover_url: string;
  category: string;
  content_html: string;
  file_url: string;
  file_name: string;
  file_size: number;
  enabled: boolean;
  sort_order: number;
  created_at?: string;
  updated_at?: string;
};

export type UploadedMaterial = {
  url: string;
  file_name: string;
  file_size: number;
  encrypted?: boolean;
};

export type AppSettings = {
  reader_pdf_password: string;
  default_reader_pdf_password: string;
  using_default: boolean;
  reencrypted?: number;
  skipped?: number;
};

export async function fetchAdminAppSettings(): Promise<AppSettings> {
  const response = await http.get<AppSettings>("/wechat/app/settings");
  return response.data;
}

export async function saveAdminAppSettings(payload: { reader_pdf_password: string }): Promise<AppSettings> {
  const response = await http.put<AppSettings>("/wechat/app/settings", payload);
  return response.data;
}

export async function fetchAdminReaderDocs(): Promise<{ items: ReaderDocItem[] }> {
  const response = await http.get<{ items: ReaderDocItem[] }>("/wechat/app/reader/docs");
  return response.data;
}

export async function createAdminReaderDoc(payload: Partial<ReaderDocItem>): Promise<ReaderDocItem> {
  const response = await http.post<ReaderDocItem>("/wechat/app/reader/docs", payload);
  return response.data;
}

export async function updateAdminReaderDoc(
  docId: number,
  payload: Partial<ReaderDocItem>
): Promise<ReaderDocItem> {
  const response = await http.put<ReaderDocItem>(`/wechat/app/reader/docs/${docId}`, payload);
  return response.data;
}

export async function deleteAdminReaderDoc(docId: number): Promise<void> {
  await http.delete(`/wechat/app/reader/docs/${docId}`);
}

export async function uploadAdminReaderPdf(file: File): Promise<UploadedMaterial> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post<UploadedMaterial>("/wechat/app/reader/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 180000,
  });
  return response.data;
}

// ---------------------------------------------------------------------------
// 小程序在线取件
// ---------------------------------------------------------------------------

export type PickupItem = {
  id: number;
  title: string;
  description: string;
  cover_url: string;
  category: string;
  is_public: boolean;
  pickup_code: string;
  valid_hours: number;
  expires_at: string;
  expired: boolean;
  methods: string[];
  pickup_mode: string;
  delivery_type: "file" | "link" | "code";
  file_url: string;
  file_name: string;
  file_size: number;
  link_url: string;
  extract_code: string;
  pickup_tip: string;
  ad_enabled: boolean;
  points_cost: number;
  pay_enabled: boolean;
  price_fen: number;
  free: boolean;
  enabled: boolean;
  sort_order: number;
  unlock_count: number;
  created_at?: string;
  updated_at?: string;
};

export type PickupUnlockRecord = {
  id: number;
  item_id: number;
  item_title: string;
  user_id: number;
  uid: string;
  nickname: string;
  method: string;
  created_at?: string;
  expires_at?: string;
  expired?: boolean;
};

export type PickupShareInfo = {
  item_id: number;
  title: string;
  page: string;
  scene: string;
  path: string;
  qr_path: string;
  qr_url: string;
  qr_width: number;
  url_link: string;
  url_link_error: string;
  enabled: boolean;
  expired: boolean;
};

export async function fetchAdminPickupShare(itemId: number, width = 430): Promise<PickupShareInfo> {
  const response = await http.get<PickupShareInfo>(`/wechat/app/pickup/items/${itemId}/share`, {
    params: { width },
  });
  return response.data;
}

export async function fetchAdminPickupItems(keyword = ""): Promise<{ items: PickupItem[] }> {
  const response = await http.get<{ items: PickupItem[] }>("/wechat/app/pickup/items", {
    params: keyword ? { keyword } : undefined,
  });
  return response.data;
}

export async function createAdminPickupItem(payload: Partial<PickupItem>): Promise<PickupItem> {
  const response = await http.post<PickupItem>("/wechat/app/pickup/items", payload);
  return response.data;
}

export async function updateAdminPickupItem(
  itemId: number,
  payload: Partial<PickupItem>
): Promise<PickupItem> {
  const response = await http.put<PickupItem>(`/wechat/app/pickup/items/${itemId}`, payload);
  return response.data;
}

export async function deleteAdminPickupItem(itemId: number): Promise<void> {
  await http.delete(`/wechat/app/pickup/items/${itemId}`);
}

export async function uploadAdminPickupFile(file: File): Promise<UploadedMaterial> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post<UploadedMaterial>("/wechat/app/pickup/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 180000,
  });
  return response.data;
}

export async function fetchAdminPickupUnlocks(params: {
  page?: number;
  page_size?: number;
  item_id?: number;
}): Promise<{ total: number; page: number; page_size: number; items: PickupUnlockRecord[] }> {
  const response = await http.get<{ total: number; page: number; page_size: number; items: PickupUnlockRecord[] }>(
    "/wechat/app/pickup/unlocks",
    { params }
  );
  return response.data;
}
