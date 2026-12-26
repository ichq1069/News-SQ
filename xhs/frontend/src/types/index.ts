import type { DraftBlock } from "../components/wechat/draft-blocks";

export type PlatformId =
  | "xhs"
  | "douyin"
  | "kuaishou"
  | "weibo"
  | "xianyu"
  | "taobao"
  | "ins"
  | "x"
  | "stb"
  | "app";

export type PlatformMeta = {
  id: PlatformId;
  name_cn: string;
  name_en: string;
  enabled: boolean;
  status: "enabled" | "coming_soon";
  accent_color: string;
  icon: string;
};

export type Paginated<T> = {
  total: number;
  page: number;
  page_size: number;
  items: T[];
};

export type DashboardOverview = {
  platform: "xhs";
  today_crawls: number;
  saved_notes: number;
  pending_publishes: number;
  healthy_accounts: number;
  at_risk_accounts: number;
  comment_count?: number;
  total_engagement?: number;
  hot_topics: Array<{ keyword: string; notes: number; engagement: number }>;
  recent_activity: Array<{ type: string; title: string; status: string }>;
};

export type PlatformUser = {
  id: number;
  username: string;
  role?: string;
};

export type AuthTokens = {
  access_token: string;
  refresh_token?: string;
  token_type: "bearer";
};

export type AuthPayload = AuthTokens & {
  user: PlatformUser;
};

export type PlatformAccount = {
  id: number;
  platform: PlatformId;
  sub_type: "pc" | "creator" | "web" | null;
  external_user_id?: string;
  nickname: string;
  avatar_url?: string;
  status: "active" | "healthy" | "expired" | "risk" | "unknown" | string;
  status_message?: string;
  profile?: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
  action?: "created" | "updated" | string;
};

export type XhsQrLoginSession = {
  session_id: number;
  status: "pending" | "scanned" | "confirmed" | "expired" | string;
  qr_url: string;
  qr_image_data_url?: string;
  account?: PlatformAccount | null;
  creator_account?: PlatformAccount | null;
};

export type XhsSearchNote = {
  note_id: string;
  note_url?: string;
  title: string;
  content: string;
  author_id: string;
  author_name: string;
  author_avatar: string;
  cover_url: string;
  likes: number;
  collects: number;
  comments: number;
  shares: number;
  type: string;
  timestamp?: number | string;
  image_urls?: string[];
  video_url?: string;
  video_addr?: string;
  tags?: string[];
  raw: Record<string, unknown>;
};

export type XhsNoteSearchResponse = {
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
  items: XhsSearchNote[];
  raw: Record<string, unknown>;
};

export type XhsSearchOptions = {
  account_id: number;
  keyword: string;
  page?: number;
  sort_type_choice?: number;
  note_type?: number;
  note_time?: number;
  note_range?: number;
  pos_distance?: number;
  geo?: string;
};

export type XhsDataCrawlMode = "note_urls" | "search" | "comments" | "user";

export type XhsDataCrawlPayload = {
  account_id: number;
  mode: XhsDataCrawlMode;
  urls?: string[];
  keyword?: string;
  pages?: number;
  max_notes?: number;
  time_sleep?: number;
  fetch_comments?: boolean;
  sort_type_choice?: number;
  note_type?: number;
  note_time?: number;
  note_range?: number;
  pos_distance?: number;
  geo?: string;
};

export type XhsDataCrawlItem = {
  source: string;
  status: "success" | "failed" | string;
  error: string;
  note?: XhsSearchNote | null;
  comments: NoteComment[];
  comment_count: number;
};

export type XhsDataCrawlResponse = {
  task: TaskRecord;
  total: number;
  success_count: number;
  failed_count: number;
  items: XhsDataCrawlItem[];
};

export type SavedNote = {
  id: number;
  platform: PlatformId;
  platform_account_id: number;
  note_id: string;
  title: string;
  content: string;
  author_name: string;
  author_id?: string;
  raw_json?: Record<string, unknown>;
  asset_urls?: string[];
  assets?: NoteAsset[];
  cover_url?: string;
  video_url?: string;
  video_addr?: string;
  cloud_marked?: boolean;
  cloud_marked_at?: string | null;
  stb_pushed?: boolean;
  stb_pushed_at?: string | null;
  created_at: string;
  tags?: Tag[];
};

export type AnalyticsTopContent = {
  id: number;
  note_id: string;
  title: string;
  author_name: string;
  created_at: string;
  likes: number;
  collects: number;
  comments: number;
  shares: number;
  engagement: number;
};

export type AnalyticsHotTopic = {
  keyword: string;
  notes: number;
  engagement: number;
};

export type AnalyticsCommentInsight = {
  total_comments: number;
  question_count: number;
  top_terms: Array<{ term: string; count: number }>;
  top_comments: Array<{
    id: number;
    note_id: number;
    user_name: string;
    content: string;
    like_count: number;
  }>;
};

export type BenchmarkTopNote = AnalyticsTopContent;

export type BenchmarkItem = {
  target_id: number;
  target_type: "account" | "brand" | string;
  name: string;
  value: string;
  status: string;
  last_refreshed_at?: string | null;
  matched_notes: number;
  total_engagement: number;
  average_engagement: number;
  top_notes: BenchmarkTopNote[];
};

export type BenchmarkOverview = {
  total_targets: number;
  matched_notes: number;
  total_engagement: number;
  average_engagement: number;
  items: BenchmarkItem[];
};

export type NoteAsset = {
  id: number;
  note_id: number;
  asset_type: "image" | "video" | string;
  url: string;
  original_url?: string;
  local_path: string;
  download_url?: string;
  sort_order?: number;
  cloud_marked?: boolean;
  cloud_marked_at?: string | null;
  telegram_synced?: boolean;
  telegram_synced_at?: string | null;
  yike_synced?: boolean;
};

export type PrivateAsset = {
  id: number;
  note_id: number;
  asset_type: "image" | "video" | string;
  url: string;
  note_title: string;
  private_at: string | null;
  telegram_synced: boolean;
};

export type NoteComment = {
  id: number;
  note_id: number;
  comment_id: string;
  user_name: string;
  user_id?: string | null;
  content: string;
  like_count: number;
  parent_comment_id?: string | null;
  created_at_remote?: string | null;
  raw_json?: Record<string, unknown>;
};

export type Tag = {
  id: number;
  name: string;
  color: string;
};

export type TagPayload = {
  name: string;
  color?: string;
};

export type BatchTagNotesPayload = {
  note_ids: number[];
  tag_ids: number[];
  mode: "replace" | "add" | "remove";
};

export type BatchTagNotesResponse = {
  updated_count: number;
  items: SavedNote[];
};

export type BatchCreateDraftsPayload = {
  note_ids: number[];
  intent?: "rewrite" | "publish" | string;
};

export type BatchCreateDraftsResponse = {
  created_count: number;
  items: Draft[];
};

export type BenchmarkCreateDraftsResponse = BatchCreateDraftsResponse;

export type NotesExportPayload = {
  note_ids: number[];
  format?: "json" | "csv";
};

export type NotesExportResponse = {
  exported_count: number;
  file_name: string;
  file_path: string;
  download_url: string;
};

export type AnalyticsReportPayload = {
  note_ids?: number[];
  format?: "json";
};

export type AnalyticsReportResponse = {
  report_type: "operations";
  generated_at: string;
  note_count: number;
  file_name: string;
  file_path: string;
  download_url: string;
  summary: {
    note_count: number;
    total_engagement: number;
    comment_count: number;
    top_topics: AnalyticsHotTopic[];
    top_notes: AnalyticsTopContent[];
    benchmark_count: number;
  };
};

export type SaveNotesResponse = {
  saved_count: number;
  items: SavedNote[];
};

export type Draft = {
  id: number;
  platform: PlatformId;
  title: string;
  body: string;
  tags?: { id?: string; name: string }[];
  source_note_id?: number | null;
  created_at: string;
};

export type CreateDraftPayload = {
  platform: "xhs";
  source_note_id?: number;
  title?: string;
  body?: string;
  intent?: "rewrite" | "publish" | string;
};

export type ModelType = "text" | "image";

export type ModelConfig = {
  id: number;
  name: string;
  model_type: ModelType;
  provider: string;
  model_name: string;
  base_url: string;
  has_api_key: boolean;
  is_default: boolean;
};

export type ModelConfigPayload = {
  name: string;
  model_type: ModelType;
  provider: string;
  model_name: string;
  base_url: string;
  api_key: string;
  is_default: boolean;
};

export type RewriteDraftPayload = {
  draft_id: number;
  instruction?: string;
};

export type GenerateNotePayload = {
  platform?: "xhs";
  topic: string;
  reference?: string;
  instruction?: string;
};

export type GenerateTitlePayload = {
  title?: string;
  body: string;
  count?: number;
};

export type GenerateTagsPayload = {
  title?: string;
  body: string;
  count?: number;
};

export type PolishTextPayload = {
  text: string;
  instruction?: string;
};

export type GeneratedImageAsset = {
  id: number;
  draft_id?: number | null;
  prompt: string;
  model_name: string;
  params: Record<string, unknown>;
  file_path: string;
  created_at: string;
};

export type GenerateCoverPayload = {
  prompt: string;
  draft_id?: number;
  size?: string;
  style?: string;
};

export type GenerateImagePayload = {
  prompt: string;
  reference_images?: string[];
  save_to_assets?: boolean;
};

export type GenerateImageResult = {
  url: string;
  raw?: unknown;
  asset?: GeneratedImageAsset;
};

export type UserImageFile = {
  file_name: string;
  url: string;
  size: number;
};

export type DescribeImagePayload = {
  image_url: string;
  instruction?: string;
};

export type ImageUtilityFile = {
  file_name: string;
  file_path: string;
  download_url: string;
  width: number;
  height: number;
  media_type: string;
};

export type ComposeImagePayload = {
  title: string;
  body?: string;
  width?: number;
  height?: number;
  background_color?: string;
  accent_color?: string;
};

export type ResizeImagePayload = {
  source_file_name: string;
  width?: number;
  height?: number;
  mode?: "cover" | "contain";
  format?: "png" | "jpeg";
  quality?: number;
};

export type TaskRecord = {
  id: number;
  platform: PlatformId;
  task_type: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled" | "exhausted" | string;
  progress: number;
  payload: Record<string, unknown>;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_ms?: number | null;
  error_type?: string | null;
  retry_count?: number;
  max_retries?: number;
  parent_task_id?: number | null;
  children?: TaskRecord[];
};

export type SchedulerStatus = {
  enabled: boolean;
  running: boolean;
  interval_seconds: number;
  jobs: Array<{
    id: string;
    next_run_time?: string | null;
  }>;
  recent_tasks: TaskRecord[];
};

export type RunDueTasksResponse = {
  executed_count: number;
  failed_count: number;
  items: PublishJob[];
};

export type MonitoringTarget = {
  id: number;
  platform: PlatformId;
  target_type: "keyword" | "account" | "brand" | "note_url" | string;
  name: string;
  value: string;
  status: "active" | "paused" | string;
  config: Record<string, unknown>;
  last_refreshed_at?: string | null;
  created_at: string;
  updated_at: string;
};

export type MonitoringTargetPayload = {
  target_type: "keyword" | "account" | "brand" | "note_url";
  name?: string;
  value: string;
  status?: "active" | "paused";
  config?: Record<string, unknown>;
};

export type MonitoringSnapshot = {
  id: number;
  target_id: number;
  payload: {
    matched_count?: number;
    total_engagement?: number;
    top_notes?: Array<{
      id: number;
      note_id: string;
      title: string;
      author_name: string;
      engagement: number;
    }>;
  };
  created_at: string;
};

export type MonitoringNote = {
  id: number;
  note_id: string;
  title: string;
  author_name: string;
  created_at: string;
  likes: number;
  collects: number;
  comments: number;
  shares: number;
  engagement: number;
};

export type MonitoringRefreshResponse = {
  target: MonitoringTarget;
  task: TaskRecord;
  snapshot: MonitoringSnapshot;
};

export type KeywordGroup = {
  id: number;
  platform: PlatformId;
  name: string;
  keywords: string[];
  created_at: string;
  updated_at: string;
};

export type KeywordGroupPayload = {
  platform?: PlatformId;
  name: string;
  keywords: string[];
};

export type KeywordGroupDetail = KeywordGroup & {
  trend: {
    total_matches: number;
    total_engagement: number;
    keywords: Array<{ keyword: string; notes: number; engagement: number }>;
    matched_notes: Array<{
      id: number;
      note_id: string;
      title: string;
      author_name: string;
      engagement: number;
      created_at: string;
    }>;
  };
};

export type PublishJob = {
  id: number;
  platform_account_id: number;
  source_draft_id?: number | null;
  platform: PlatformId;
  title: string;
  body: string;
  publish_mode: "immediate" | "scheduled" | string;
  publish_options?: PublishOptions;
  status: "pending" | "uploading" | "publishing" | "scheduled" | "published" | "failed" | "cancelled" | string;
  scheduled_at?: string | null;
  external_note_id: string;
  publish_error: string;
  published_at?: string | null;
  created_at: string;
};

export type PublishOptions = {
  topics?: string[];
  location?: string;
  privacy_type?: 0 | 1 | number;
  is_private?: boolean;
  draft_tags?: Array<{ id?: string; name?: string }>;
};

export type SendDraftToPublishPayload = {
  platform_account_id?: number | null;
  publish_mode?: "immediate" | "scheduled";
  scheduled_at?: string | null;
  topics?: string[];
  location?: string | null;
  privacy_type?: 0 | 1 | null;
  is_private?: boolean | null;
};

export type PublishJobUpdatePayload = {
  title?: string;
  body?: string;
  platform_account_id?: number | null;
  publish_mode?: "immediate" | "scheduled";
  scheduled_at?: string | null;
  topics?: string[];
  location?: string | null;
  privacy_type?: 0 | 1 | null;
  is_private?: boolean | null;
};

export type PublishAsset = {
  id: number;
  publish_job_id: number;
  asset_type: "image" | "video" | string;
  file_path: string;
  upload_status: "pending" | "uploading" | "uploaded" | "failed" | string;
  creator_media_id: string;
  upload_error: string;
  creator_upload_info: Record<string, unknown>;
};

export type PublishAssetPayload = {
  asset_type: "image" | "video";
  file_path: string;
};

export type AutoTask = {
  id: number;
  user_id: number;
  name: string;
  keywords: string[];
  pc_account_id: number;
  creator_account_id: number;
  ai_instruction: string;
  status: "active" | "paused" | "completed" | string;
  last_run_at?: string | null;
  next_run_at?: string | null;
  total_published: number;
  created_at: string;
  schedule_type: "manual" | "daily" | "weekly" | "interval";
  schedule_time: string;
  schedule_days: string;
  schedule_interval_hours: number;
};

export type AutoTaskCreatePayload = {
  name: string;
  keywords: string[];
  pc_account_id: number;
  creator_account_id: number;
  ai_instruction?: string;
  schedule_type?: "manual" | "daily" | "weekly" | "interval";
  schedule_time?: string;
  schedule_days?: string;
  schedule_interval_hours?: number;
};

export type AutoTaskUpdatePayload = {
  name?: string;
  keywords?: string[];
  ai_instruction?: string;
  status?: "active" | "paused" | "completed";
  schedule_type?: "manual" | "daily" | "weekly" | "interval";
  schedule_time?: string;
  schedule_days?: string;
  schedule_interval_hours?: number;
};

export type AutoTaskRunResult = {
  auto_task: AutoTask;
  keyword: string;
  source_note: {
    note_id: string;
    title: string;
    likes: number;
    collects: number;
    comments: number;
  };
  draft: {
    id: number;
    title: string;
    body: string;
    created_at: string;
  };
  publish_job: {
    id: number;
    status: string;
    platform_account_id: number;
  };
};

export type AppNotification = {
  id: number;
  title: string;
  body: string;
  level: "info" | "warning" | "error" | string;
  source_task_id?: number | null;
  source_type?: string | null;
  source_id?: number | null;
  read: boolean;
  created_at: string;
};

export type DownloadJobRecord = {
  id: number;
  note_id: number;
  note_title: string;
  platform: string;
  source: string;
  status: string;
  total_assets: number;
  downloaded: number;
  failed_count: number;
  attempt_count: number;
  error: string;
  created_at: string | null;
  updated_at: string | null;
  finished_at: string | null;
};

export type PushRecord = {
  id: number;
  target_url: string;
  note_ids: string[];
  album_id: string;
  created: number;
  skipped: number;
  failed: number;
  error: string;
  created_at: string | null;
};

export type UserHallAuthor = {
  author_name: string;
  author_id?: string;
  note_count: number;
  home_total?: number | null;
  last_note_at: string | null;
  tracked: boolean;
  tracked_at: string | null;
  author_avatar?: string;
  auto_track?: boolean;
  auto_track_account_id?: number | null;
  last_auto_pickup_at?: string | null;
  last_auto_error?: string;
};

export type IgnoredNote = {
  id: number;
  note_id: string;
  title: string;
  cover_url: string;
  author_name: string;
  in_library: boolean;
  created_at: string;
};

export type KeywordCollectSkipSample = {
  note_id: string;
  title: string;
  reason: string;
};

export type KeywordCollectRunDetails = {
  fetched?: number;
  raw_total?: number;
  pages?: number;
  max_notes?: number;
  stop_reason?: string;
  message?: string;
  skip_reasons?: Record<string, number>;
  samples?: KeywordCollectSkipSample[];
  account_id?: number;
  account_nickname?: string;
  account_status?: string;
  account_status_message?: string;
  fallback_used?: boolean;
  primary_account_id?: number;
  primary_account_nickname?: string;
  accounts_tried?: { id: number; nickname: string; error: string }[];
};

export type KeywordCollectRun = {
  id: number;
  keyword: string;
  added: number;
  skipped: number;
  failed: number;
  error: string;
  details: KeywordCollectRunDetails | null;
  created_at: string | null;
};

export type KeywordCollectAccount = {
  id: number;
  nickname: string;
  sub_type: string;
  status: string;
  status_message: string;
};

export type KeywordCollectTask = {
  id: number;
  name: string;
  platform_account_id: number;
  account: KeywordCollectAccount | null;
  keywords: string[];
  interval_minutes: number;
  max_notes_per_keyword: number;
  fetch_comments: boolean;
  enabled: boolean;
  last_run_at: string | null;
  last_result: Record<string, unknown> | null;
  created_at: string | null;
  runs: KeywordCollectRun[];
};

export type KeywordCollectTaskPayload = {
  name?: string;
  platform_account_id: number;
  keywords: string[];
  interval_minutes?: number;
  max_notes_per_keyword?: number;
  fetch_comments?: boolean;
  enabled?: boolean;
};

export type StbAlbumOption = {
  id: string;
  name: string;
};

export type BloggerNote = {
  id: number;
  blogger_note_id: string;
  author_id: string;
  author_name: string;
  title: string;
  content: string;
  cover_url: string;
  image_urls: string[];
  video_url: string;
  note_url: string;
  in_content_library: boolean;
  created_at: string | null;
};

export type BloggerCollectPayload = {
  account_id: number;
  author_id?: string;
  author_name?: string;
  user_url: string;
  max_notes?: number;
  channel?: string;
};

export type CrawlUserNotesPageResult = {
  items: XhsSearchNote[];
  next_cursor: string;
  has_more: boolean;
  result_count: number;
  home_note_total: number | null;
  skipped_in_library?: number;
  skipped_ignored?: number;
};

export type ImportUserNotesResult = {
  created: number;
  skipped: number;
  failed: number;
  errors: { note_id: string; error: string }[];
};

export type ApiLogItem = {
  id: number;
  endpoint: string;
  status: string;
  duration_ms?: number | null;
  status_code?: number | null;
  user_id?: number | null;
  platform?: string | null;
  ip?: string;
  user_agent?: string;
  query?: string;
  error?: string;
  created_at: string | null;
  meta?: Record<string, unknown>;
};

export type TelegramConfig = {
  user_id?: number | null;
  enabled: boolean;
  auto_sync: boolean;
  video_auto_sync: boolean;
  ins_auto_sync: boolean;
  x_auto_sync: boolean;
  bot_token_masked: string;
  has_bot_token: boolean;
  chat_id: string;
  chat_ids?: Record<string, string>;
  proxy: string;
  timeout: number;
  base_api_url: string;
  file_proxy_url: string;
  ingest_enabled?: boolean;
  ingest_chat_ids?: string[];
  updated_at: string | null;
};

export type TelegramSyncBatch = {
  id: number;
  user_id?: number | null;
  status: string;
  trigger: string;
  total: number;
  success: number;
  failed: number;
  skipped: number;
  error?: string | null;
  started_at: string | null;
  finished_at: string | null;
};

export type TelegramSyncItem = {
  id: number;
  asset_id: number;
  note_id?: number | null;
  status: string;
  error?: string | null;
  message_id?: string | null;
  created_at: string | null;
};

export type DouyinAccount = {
  id: number;
  platform: string;
  sub_type?: string | null;
  external_user_id?: string | null;
  nickname: string;
  avatar_url: string;
  status: string;
  status_message: string;
  created_at?: string | null;
  updated_at?: string | null;
  action?: string;
};

export type DouyinWorkRow = {
  note_id: string;
  title: string;
  content: string;
  author_name: string;
  author_id: string;
  author_avatar?: string;
  user_url?: string;
  work_url: string;
  work_type: string;
  cover_url: string;
  video_url: string;
  image_urls: string[];
  topics: string[];
  create_time: number;
  digg_count: number;
  comment_count: number;
  collect_count: number;
  share_count: number;
  follower_count?: number;
};

export type DouyinUserWorksResult = {
  items: DouyinWorkRow[];
  max_cursor: string;
  has_more: number;
  created: number;
  skipped: number;
  assets_failed: number;
};

export type DouyinSearchResult = {
  items: DouyinWorkRow[];
  offset: string;
  has_more: number;
};

export type DouyinStoredWork = {
  id: number;
  note_id: string;
  title: string;
  content: string;
  author_name: string;
  author_id: string;
  work_url: string;
  work_type: string;
  cover_url: string;
  image_urls: string[];
  digg_count: number;
  comment_count: number;
  collect_count: number;
  share_count: number;
  create_time: number;
  created_at: string | null;
};

export type DouyinQrStart = { session_id: string };
export type DouyinQrStatus = {
  status: string;
  qr_url: string;
  qr_image_data_url?: string;
  error: string;
  account_id?: number;
  account?: DouyinAccount;
};

export type TrashNoteItem = {
  kind: "note";
  id: number;
  platform: string;
  title: string;
  author_name: string;
  asset_count: number;
  deleted_at: string;
};

export type TrashAssetItem = {
  kind: "asset";
  id: number;
  note_id: number;
  platform: string;
  note_title: string;
  asset_type: string;
  url: string;
  local_path: string;
  cloud_marked: boolean;
  deleted_at: string;
};

export type CleanupResult = {
  db_removed: number;
  local_removed: number;
  r2_removed: number;
  r2_skipped_shared: number;
  tele_removed: number;
  failed: string[];
};

export type HubAsset = {
  id: number;
  note_id: number;
  platform: string;
  note_title: string;
  author_name: string;
  asset_type: string;
  url: string;
  local_path: string;
  cloud_marked: boolean;
  telegram_synced: boolean;
  stb_pushed: boolean;
  created_at: number;
};

export type HubNote = {
  id: number;
  platform: string;
  title: string;
  author_name: string;
  source: string;
  asset_count: number;
  cloud_marked: boolean;
};

export type WeiboWorkRow = {
  note_id: string;
  title: string;
  content: string;
  author_name: string;
  author_id: string;
  author_avatar?: string;
  user_url?: string;
  work_url: string;
  work_type: string;
  cover_url: string;
  video_url: string;
  image_urls: string[];
  topics: string[];
  create_time: number;
  digg_count: number;
  comment_count: number;
  repost_count: number;
  follower_count?: number;
  is_long_text?: boolean;
  retweeted_note_id?: string;
};

export type WeiboUserPostsResult = {
  items: WeiboWorkRow[];
  fetched: number;
  next_since_id: string;
  has_more: boolean;
  total: number | null;
  created: number;
  skipped: number;
  assets_failed: number;
};

export type WeiboSearchResult = {
  items: WeiboWorkRow[];
  warning: string;
  created: number;
  skipped: number;
  assets_failed: number;
};

export type WeiboFetchDetailResult = {
  item: WeiboWorkRow;
  created: number;
  skipped: number;
  assets_failed: number;
};

export type WeiboHotSearchItem = {
  word: string;
  num?: number | string | null;
  rank?: number | string | null;
  label_name?: string;
  topic_scheme?: string;
};

export type WeiboPublishResult = {
  ok: boolean;
  note_id: string;
  task_id: number;
};

export type InsSetting = {
  proxy: string;
  updated_at?: string | null;
};

export type InsCrawlItem = {
  id: number;
  shortcode: string;
  url: string;
  status: "pending" | "success" | "failed" | "skipped" | string;
  note_id?: number | null;
  error?: string;
};

export type CrawlBatchJob = {
  id: number;
  total: number;
  username: string;
};

export type InsCrawlJob = {
  id: number;
  account_id: number;
  username: string;
  status: "pending" | "running" | "completed" | "partial" | "failed" | "cancelled" | string;
  total: number;
  succeeded: number;
  failed: number;
  skipped: number;
  error?: string;
  created_at: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  items?: InsCrawlItem[];
  filtered?: number;
  batch_count?: number;
  batch_jobs?: CrawlBatchJob[];
  note_db_id?: number | null;
  cover_url?: string;
  image_count?: number;
};

export type InsPreviewResult = {
  username: string;
  user_id: string;
  total: number;
  duplicates?: number;
  urls: string[];
};

export type XSetting = {
  proxy: string;
  updated_at?: string | null;
};

export type XCrawlItem = {
  id: number;
  shortcode: string;
  url: string;
  status: "pending" | "success" | "failed" | "skipped" | string;
  note_id?: number | null;
  error?: string;
};

export type XCrawlJob = {
  id: number;
  account_id: number;
  username: string;
  status: "pending" | "running" | "completed" | "partial" | "failed" | "cancelled" | string;
  total: number;
  succeeded: number;
  failed: number;
  skipped: number;
  error?: string;
  created_at: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  items?: XCrawlItem[];
  filtered?: number;
  batch_count?: number;
  batch_jobs?: CrawlBatchJob[];
  note_db_id?: number | null;
  cover_url?: string;
  image_count?: number;
};

export type XPreviewItem = {
  work_id: string;
  url: string;
  title: string;
  text?: string;
  work_type: string;
  create_time: string;
  cover_url?: string;
  image_urls?: string[];
  video_urls?: string[];
  like_count?: number;
  reply_count?: number;
  retweet_count?: number;
};

export type XPreviewResult = {
  username: string;
  user_id: string;
  total: number;
  duplicates?: number;
  urls: string[];
  items?: XPreviewItem[];
};


export type AdminOverview = {
  users: number;
  notes: number;
  assets: number;
  accounts: number;
  platform_notes: { platform: string; count: number }[];
  recent_users: { id: number; username: string; role: string; created_at: string | null }[];
};

export type AdminUserSummary = {
  id: number;
  username: string;
  role: string;
  created_at: string | null;
  note_count: number;
  asset_count: number;
  account_count: number;
  last_note_at?: string | null;
  platform_notes?: { platform: string; count: number }[];
  accounts?: AdminAccount[];
};

export type AdminAccount = {
  id: number;
  user_id: number;
  platform: string;
  sub_type: string;
  external_user_id: string;
  nickname: string;
  avatar_url: string;
  status: string;
  status_message: string;
  profile: Record<string, unknown>;
  created_at: string | null;
  updated_at: string | null;
};

export type AdminNote = {
  id: number;
  user_id: number;
  username: string;
  platform: string;
  note_id: string;
  title: string;
  author_name: string;
  author_id: string;
  source: string;
  asset_count: number;
  cloud_marked: boolean;
  created_at: string | null;
};

export type AdminNoteAsset = {
  id: number;
  asset_type: "image" | "video";
  url: string;
  local_path: string;
  file_size: number;
  cloud_marked: boolean;
  telegram_synced: boolean;
};

export type AdminNoteDetail = AdminNote & {
  content: string;
  raw: Record<string, unknown>;
  assets: AdminNoteAsset[];
};

export type AdminAsset = {
  id: number;
  note_id: number;
  user_id: number;
  username: string;
  platform: string;
  note_title: string;
  author_name: string;
  asset_type: "image" | "video";
  url: string;
  file_size: number;
  cloud_marked: boolean;
  telegram_synced: boolean;
  tidied?: boolean;
};

export type QuickSaveResult = {
  platform: string;
  platform_label: string;
  original_url: string;
  resolved_url: string;
  status: "saved" | "exists" | "queued" | "error" | "unsupported" | "resolved";
  error: string;
  note_id: string;
  title: string;
  author_name: string;
  cover_url: string;
  account: { id: number; nickname: string; status: string } | null;
  created: number;
  skipped: number;
  job_id: number | null;
  message: string;
};

export type QuickSaveResponse = {
  results: QuickSaveResult[];
  total: number;
  saved: number;
  skipped: number;
  failed: number;
  message: string;
};

export type WechatAccount = {
  id: number;
  name: string;
  app_id: string;
  account_type: string;
  original_id: string;
  mini_private_key_path?: string;
  follow_qr_url?: string;
  subscribe_reply?: string;
  subscribe_image_url?: string;
  enabled: boolean;
  last_error: string;
  last_checked_at?: string | null;
  created_at?: string | null;
};

export type WechatMiniProgramPreview = {
  version: string;
  name: string;
  created_at: string;
  data_url: string;
};

export type WechatMiniProgramStatus = {
  configured: boolean;
  key_path: string;
  node_available: boolean;
  project_root: string;
  version: string;
  latest_preview?: WechatMiniProgramPreview | null;
};

export type WechatMiniProgramUploadResult = {
  version: string;
  output: string;
  uploaded_at: string;
};

export type MiniPageComponent = {
  id: string;
  type: string;
  props: Record<string, unknown>;
};

export type WechatMiniPageConfig = {
  title?: string;
  theme?: Record<string, string>;
  components: MiniPageComponent[];
  is_home?: boolean;
  single_page?: boolean;
  share_enabled?: boolean;
};

export type WechatMiniTabItem = {
  type: "home" | "mine" | "page";
  text: string;
  icon: string;
  icon_url?: string;
  icon_active_url?: string;
  visible: boolean;
  page_key?: string;
  slot?: number;
};

export type WechatMiniTabConfig = {
  tabs: WechatMiniTabItem[];
};

export type WechatMiniUiTokens = {
  primary: string;
  background: string;
  surface: string;
  ink: string;
  muted: string;
  line: string;
  radius: number;
  page_x: number;
  loading_style: "spinner" | "dots" | "pulse" | "bars" | "skeleton";
};

export type WechatMiniUiConfig = {
  enabled: boolean;
  tokens: WechatMiniUiTokens;
  hash: string;
};

export type WechatMiniCapturePolicy = {
  allow_reviewer: boolean;
  group_ids: number[];
  uids: string[];
};
export type WechatMiniImageDetailField = {
  enabled: boolean;
  copyable: boolean;
  groups: number[];
  uids: string[];
};

export type WechatMiniImageDetailFields = Record<string, WechatMiniImageDetailField>;

export type WechatMiniImageDetailConfig = {
  enabled: boolean;
  fields: WechatMiniImageDetailFields;
};

export type WechatMiniImageDetailFieldDef = {
  key: string;
  label: string;
};

export type WechatMiniImageDetailStats = {
  total: number;
  user_total: number;
  image_total: number;
  by_image: { image_id: string; count: number }[];
  by_group: { group_id: number; name: string; count: number }[];
  by_day: { day: string; count: number }[];
  trend: { day: string; count: number }[];
  records: {
    id: number;
    binding_id: number;
    album_id: string;
    album_name: string;
    image_id: string;
    image_url: string;
    thumb: string;
    is_thumb?: boolean;
    storage?: string;
    filename: string;
    uid: number;
    user_uid: string;
    user_nickname: string;
    groups: string[];
    created_at: string;
  }[];
};

export type WechatMiniDownloadSource = {
  kind: string;
  label: string;
  url: string;
  size: number;
  size_text: string;
  cached: boolean;
  cache_available: boolean;
  cache_label: string;
  cache_size: number;
};

export type WechatMiniDownloadLookup = {
  found: boolean;
  image_id: string;
  album_id?: string;
  album_name?: string;
  filename?: string;
  message?: string;
  source_page_url?: string;
  original_url?: string;
  preview_url?: string;
  thumb_url?: string;
  original_size?: number;
  original_size_text?: string;
  thumb_size?: number;
  thumb_size_text?: string;
  media_kind?: string;
  storage?: string;
  cache_label?: string;
  cached?: boolean;
  sources: WechatMiniDownloadSource[];
};

export type WechatMiniAdFailCode = {
  id: number;
  code_hint: string;
  status: string;
  binding_id: number;
  album_name: string;
  day_key: string;
  ad_unit_id: string;
  scene: string;
  error: string;
  subject: string;
  user_uid?: string;
  user_nickname?: string;
  expires_at: string;
  consumed_at: string;
  created_at: string;
};

export type WechatMiniImageDetailAlbumConfig = {
  enabled: boolean;
  fields: WechatMiniImageDetailFields;
  override: WechatMiniImageDetailFields;
};

export type WechatMiniPageDoc = {
  id: number;
  account_id: number;
  page_key: string;
  title: string;
  access_mode: "public" | "login" | "grant" | "key" | "group" | "group_key";
  has_access_code?: boolean;
  access_groups?: number[];
  draft_config: WechatMiniPageConfig;
  published_config: WechatMiniPageConfig;
  published_version: number;
  draft_updated_at?: string | null;
  published_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatMiniPageVersion = {
  id: number;
  version: number;
  note: string;
  created_by: number;
  created_at?: string | null;
};

export type WechatMaterial = {
  id: number;
  account_id: number;
  media_id: string;
  media_type: string;
  usage: string;
  wx_url: string;
  filename: string;
  file_size: number;
  created_at?: string | null;
};

export type WechatDraftArticle = {
  sort_order: number;
  title: string;
  author: string;
  digest: string;
  content_html: string;
  thumb_media_id: string;
  content_source_url: string;
  need_open_comment: boolean;
  only_fans_can_comment: boolean;
  image_media_ids: string[];
  image_urls?: string[];
  blocks?: DraftBlock[];
};

export type WechatDraftProgress = {
  done: number;
  total: number;
  step?: string;
};

export type WechatDraft = {
  id: number;
  account_id: number;
  media_id: string;
  article_type: "news" | "newspic" | "single_multi";
  title: string;
  digest: string;
  article_count: number;
  status: string;
  wx_error_code?: number | null;
  wx_error_message: string;
  published_url: string;
  source_note_ids: number[];
  layout?: string;
  tracking_id?: string;
  qr?: { count: number; scan_count: number; unlock_count: number; qrcode_ids?: number[] };
  is_adopted?: boolean;
  sync_status?: string;
  progress?: WechatDraftProgress | null;
  created_at?: string | null;
  updated_at?: string | null;
  articles: WechatDraftArticle[];
};

export type WechatDraftStrategy = {
  enabled?: boolean;
  first_url?: string;
  nth_n?: number;
  nth_url?: string;
  last_url?: string;
  copyright_enabled?: boolean;
  copyright_ids?: number[];
  copyright_texts?: { id: number; text: string; enabled?: boolean; mode?: "image" | "text" }[];
  title_keyword?: string;
  tags?: string[];
  ai_digest_enabled?: boolean;
  image_caption_enabled?: boolean;
  mockup_mode?: string;
  mockup_enabled?: boolean;
  delete_local_after_draft?: boolean;
};

export type YikeSyncConfig = {
  enabled: boolean;
  auto_sync: boolean;
  sync_stb: boolean;
  sync_sq: boolean;
  cookie_masked: string;
  has_cookie: boolean;
  album_id: string;
  last_error: string;
  last_sync_at?: string | null;
  updated_at?: string | null;
  counts?: { pending: number; failed: number; synced: number };
};

export type YikeSyncItemRow = {
  id: number;
  source_type: string;
  source_key: string;
  status: string;
  fsid: number | null;
  source_url: string;
  attempts: number;
  error: string;
  created_at: string | null;
  updated_at: string | null;
  original_url: string;
  title: string;
  platform: string;
};

export type YikeRetryResult = {
  ok: boolean;
  synced: number;
  failed: number;
  skipped: number;
  failed_remaining?: number;
  errors?: string[];
  last_error?: string;
  trigger?: string;
};

export type WechatDraftConfig = {
  strategy: WechatDraftStrategy;
  default_author: string;
  default_digest: string;
};

export type WechatUsedImage = {
  id: number;
  draft_id: number;
  draft_title: string;
  draft_status: string;
  tracking_id: string;
  is_adopted: boolean;
  asset_id?: number | null;
  source_url: string;
  preview_url: string;
  media_id: string;
  used_at?: string | null;
};

export type WechatDraftTemplate = {
  id: number;
  account_id: number;
  user_id: number;
  name: string;
  layout: string;
  columns: number;
  title_template: string;
  blocks: unknown[];
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatDraftSchedule = {
  account_id: number;
  enabled: boolean;
  generate_time: string;
  layout: string;
  columns: number;
  min_images: number;
  max_images: number;
  source: "auto" | "platform" | "album" | string;
  platform: string;
  album_id: string;
  title_template: string;
  submit: boolean;
  qrcode_id?: number | null;
  template_id?: number | null;
  qr_mode?: "auto" | "manual" | string;
  qr_material_id?: number | null;
  token: string;
  last_run_date: string;
  last_status: string;
  last_message: string;
  next_run_at?: string;
  updated_at?: string | null;
};

export type WechatDraftTaskLog = {
  id: number;
  account_id: number;
  account_name: string;
  task_name: string;
  status: string;
  message: string;
  duration_ms: number;
  draft_id?: number | null;
  execution_time?: string | null;
};

export type WechatPublishRecord = {
  id: number;
  draft_id: number;
  publish_id: string;
  status: string;
  article_url: string;
  wx_error_code?: number | null;
  wx_error_message: string;
  updated_at?: string | null;
};

export type WechatCallbackConfig = {
  account_id: number;
  callback_path: string;
  token: string;
  enabled: boolean;
};

export type WechatKeyword = {
  id: number;
  account_id: number;
  keyword: string;
  match_type: "exact" | "contains";
  reply_content: string;
  reply_image_url?: string;
  priority: number;
  enabled: boolean;
  hit_count: number;
  updated_at?: string | null;
};

export type WechatQrcode = {
  id: number;
  account_id: number;
  account_name?: string;
  account_type?: string;
  name: string;
  channel: string;
  scene_str: string;
  ticket: string;
  qr_url: string;
  subscribe_reply: string;
  scan_reply: string;
  enabled: boolean;
  scan_count: number;
  subscribe_count: number;
  unlock_count?: number;
  binding_id?: number | null;
  action_type?: string;
  action_config?: Record<string, unknown>;
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatQrcodeEvent = {
  id: number;
  event_type: "scan" | "subscribe" | string;
  openid_masked: string;
  uid?: string | null;
  nickname?: string;
  created_at?: string | null;
};

export type WechatPathMap = {
  id: number;
  account_id: number;
  scene_key: string;
  path: string;
  kind: string;
  binding_id?: number | null;
  qrcode_id?: number | null;
  entry_page?: string;
  image_base64?: string;
  qrcode?: {
    id: number;
    name: string;
    channel: string;
    scene_str: string;
    qr_url: string;
    scan_count: number;
    enabled: boolean;
  };
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatQrcodeStats = {
  qrcode: WechatQrcode;
  range: { date_from: string; date_to: string };
  summary: {
    scan_count: number;
    subscribe_count: number;
    unique_scanners: number;
    conversion_rate: number;
    range_scan: number;
    range_subscribe: number;
    range_unique: number;
    range_conversion_rate: number;
    unlock_count?: number;
    range_unlock?: number;
  };
  trend: { date: string; scan: number; subscribe: number }[];
  events: { total: number; page: number; page_size: number; items: WechatQrcodeEvent[] };
};

export type WechatSubscribeFieldDef = {
  key: string;
  label: string;
  type: string;
  max_length?: number | null;
  numeric: boolean;
};

export type WechatSubscribeTemplate = {
  id: number;
  channel: "official" | "mini";
  account_id: number;
  template_id: string;
  title: string;
  content: string;
  example: string;
  kind: string;
  fields: string[];
  field_defs?: WechatSubscribeFieldDef[];
  enabled: boolean;
  is_primary: boolean;
  synced_at?: string | null;
};

export type WechatSubscriber = {
  id: number;
  channel: "official" | "mini";
  account_id: number;
  openid_masked: string;
  nickname: string;
  avatar: string;
  tags: Array<number | string>;
  subscribed: boolean;
  source: string;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
};

export type WechatNotificationDelivery = {
  id: number;
  subscriber_id: number;
  openid_masked: string;
  status: "sent" | "failed";
  errcode: number;
  errmsg: string;
  msgid: string;
  created_at?: string | null;
};

export type WechatNotification = {
  id: number;
  channel: "official" | "mini";
  source: "manual" | "auto";
  source_label: string;
  account_id: number;
  template_id: string;
  title: string;
  audience_type: string;
  audience: Record<string, unknown>;
  data: Record<string, unknown>;
  page: string;
  status: "sending" | "done" | "failed" | "partial";
  total: number;
  sent: number;
  failed: number;
  error: string;
  created_at?: string | null;
  sent_at?: string | null;
  deliveries?: WechatNotificationDelivery[];
};

export type WechatMiniOverview = {
  users: number;
  today_new_users: number;
  today_returning_users: number;
  today_active_users: number;
  subscribers: number;
  unlocks_total: number;
  unlocks_today: number;
  templates: number;
  enabled: boolean;
};

export type WechatMiniSegment = {
  key: string;
  label: string;
  count: number;
};

export type WechatMiniSegmentUser = {
  id: number;
  uid: string;
  nickname: string;
  avatar_url: string;
  account_id?: number | null;
  login_count: number;
  created_at?: string | null;
  last_login_at?: string | null;
  prev_login_at?: string | null;
};

export type WechatMiniSegmentNoticePayload = {
  title: string;
  body: string;
  level?: string;
  show_inbox?: boolean;
  show_popup?: boolean;
  show_banner?: boolean;
  popup_policy?: string;
  action_type?: string;
  action_value?: string;
  enabled?: boolean;
  auto_repeat?: boolean;
};

export type WechatMiniSegmentGiftPayload = {
  action: "points" | "unlock" | "makeup" | "item" | "code";
  amount?: number;
  item_id?: string;
  quantity?: number;
  unlock_validity?: "day" | "permanent";
  group_id?: number;
  expires_days?: number;
  max_uses?: number;
  title?: string;
  body?: string;
  level?: string;
  show_inbox?: boolean;
  show_popup?: boolean;
  show_banner?: boolean;
  popup_policy?: string;
  auto_repeat?: boolean;
  end_at?: string;
  maintenance_compensation?: boolean;
};

export type WechatMiniUsersGiftPayload = WechatMiniSegmentGiftPayload & {
  uids?: string[];
  user_ids?: number[];
};

export type WechatMiniSegmentGiftResult = {
  id: number;
  recipients: number;
  granted: number;
  action: string;
  uids?: string[];
  missing?: string[];
  campaign_id?: number;
  auto_repeat?: boolean;
  auto_repeat_until?: string;
  amount?: number;
  item_id?: string;
  item_name?: string;
  quantity?: number;
  unlock_validity?: "day" | "permanent" | string;
  code?: string;
  group_id?: number;
  group_name?: string;
  max_uses?: number;
};

export type WechatMiniMaintenanceUser = {
  user_id: number;
  uid: string;
  nickname: string;
  hit_count: number;
  first_at?: string | null;
  last_at?: string | null;
  pages: string[];
  status: "pending" | "issued" | "ignored";
  status_label?: string;
  handled_at?: string | null;
};

export type WechatMiniSegmentCampaign = {
  id: number;
  segment: string;
  segment_label: string;
  action: string;
  action_label: string;
  title: string;
  body: string;
  start_at?: string | null;
  end_at?: string | null;
  enabled: boolean;
  granted_count: number;
  created_at?: string | null;
};

export type WechatMiniLive = {
  online_users: number;
  today_album_view_users: number;
  today_ad_play_users: number;
  today_ad_play_count: number;
  total_ad_play_count: number;
  total_ad_play_users: number;
  today_completion_rate: number;
  today_ad_ctr: number;
  refreshed_at: string;
};

export type WechatMiniUser = {
  id: number;
  subject: string;
  unionid_bound: boolean;
  account_name: string;
  nickname?: string;
  avatar?: string;
  openid_masked?: string;
  remark?: string;
  uid?: string | null;
  login_count: number;
  unlock_count: number;
  ad_unlock_count?: number;
  last_login_at?: string | null;
  created_at?: string | null;
};

export type WechatUserConsent = {
  template_id: string;
  status: string;
  updated_at?: string | null;
};

export type WechatUserSource = {
  subscriber_id?: number | null;
  channel: "mini" | "official";
  channel_label: string;
  account_id: number;
  account_name: string;
  openid_masked: string;
  nickname: string;
  avatar: string;
  source: string;
  subscribed: boolean;
  consent_count: number;
  consents: WechatUserConsent[];
  login_count: number;
  unlock_count: number;
  uid?: string | null;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
};

export type WechatManagedUser = {
  key: string;
  uid?: string | null;
  unionid_masked: string;
  shared: boolean;
  channels: string[];
  channel_labels: string[];
  display_name: string;
  remark?: string;
  account_names: string[];
  sources: WechatUserSource[];
  login_count: number;
  unlock_count: number;
  consent_count: number;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
};

export type WechatUsersResponse = {
  summary: { total: number; mini: number; official: number; shared: number };
  total: number;
  page: number;
  page_size: number;
  items: WechatManagedUser[];
};

export type WechatMiniUnlock = {
  id: number;
  subject: string;
  unionid_bound: boolean;
  binding_id: number;
  album_name: string;
  account_name: string;
  day_key: string;
  ad_unit_id: string;
  created_at?: string | null;
};

export type WechatMiniAd = {
  id: number;
  name: string;
  kind: "rewarded" | "banner" | "grid" | "video";
  kind_label: string;
  ad_unit_id: string;
  weight: number;
  enabled: boolean;
  remark: string;
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatMessage = {
  id: number;
  account_id: number;
  openid: string;
  uid?: string | null;
  msg_id: string;
  direction: "in" | "out";
  msg_type: string;
  content: string;
  event: string;
  status: string;
  reply_keyword_id?: number | null;
  created_at?: string | null;
};

export type WechatPlatformImage = {
  id: number;
  note_id: number;
  platform: string;
  note_title: string;
  author_name: string;
  url: string;
  media_type?: "image" | "video";
  filename: string;
};

export type WechatStbImage = {
  id: string;
  url: string;
  thumb: string;
  raw_url?: string;
  media_type?: "image" | "video";
  filename: string;
  album_id: string;
  created_at?: string | number | null;
};

export type WechatMiniPageAccessUser = {
  id: number;
  subject: string;
  nickname?: string;
  avatar_url?: string;
  unionid_bound: boolean;
  login_count: number;
  last_login_at?: string | null;
  granted: boolean;
};

export type WechatMiniPageAccess = {
  page_key: string;
  mode: "public" | "login" | "grant" | "key" | "group" | "group_key";
  total: number;
  page: number;
  page_size: number;
  granted_user_ids: number[];
  items: WechatMiniPageAccessUser[];
};

export type WechatAlbumBinding = {
  id: number;
  account_id: number;
  album_id: string;
  album_name: string;
  album_base_url: string;
  keyword: string;
  match_type: "exact" | "contains";
  menu_key: string;
  priority: number;
  link_mode: string;
  date_mode: string;
  link_ttl_seconds: number;
  code_ttl_seconds: number;
  session_ttl_seconds: number;
  in_wechat_browsing: boolean;
  unlock_open_mode: "miniapp" | "browser" | "both";
  searchable?: boolean;
  search_visible?: boolean;
  account_scope?: "single" | "all";
  entry_scenes?: string;
  clients?: string;
  access_mode?: "any" | "qr_only";
  app_only?: boolean;
  photo_api_base?: string;
  photo_api_mode?: "off" | "proxy" | "album" | string;
  miniapp_reply?: boolean;
  scene_cutoff_mode?: "off" | "issue_day";
  stale_notice?: string;
  group_ids?: number[];
  ad_exempt_group_ids?: number[];
  ad_enabled?: boolean;
  code_enabled?: boolean;
  code_max_attempts: number;
  share_enabled?: boolean;
  enabled: boolean;
  created_at?: string | null;
  updated_at?: string | null;
};

export type WechatAlbumLink = {
  id: number;
  binding_id: number;
  account_id: number;
  uid?: string | null;
  album_id: string;
  link_mode: string;
  date_mode: string;
  period_key: string;
  openid_masked: string;
  cutoff_at?: string | null;
  status: string;
  short_expires_at?: string | null;
  authorized_at?: string | null;
  consumed_at?: string | null;
  revoked_at?: string | null;
  first_open_at?: string | null;
  last_open_at?: string | null;
  open_count: number;
  auth_level: string;
  code_expires_at?: string | null;
  code_attempts: number;
  created_at?: string | null;
};

export type WechatAlbumStats = {
  issued: number;
  opened: number;
  unique_viewers: number;
  total_opens: number;
  failed: number;
  trend: { date: string; issued: number; opened: number; failed: number; opens: number }[];
};

export type WechatAlbumLinkEvent = {
  id: number;
  event_type: string;
  viewer_hash: string;
  ip: string;
  user_agent: string;
  detail?: Record<string, unknown>;
  created_at?: string | null;
};

export type WechatStatsRange = {
  start: string;
  end: string;
  days: number;
  timezone: string;
};

export type WechatStatsAudience = {
  unified: number;
  new: number;
  official_fans: number;
  mini_users: number;
  dual_channel: number;
  messages: number;
  scans: number;
  follows: number;
  unlocks: number;
  consents: number;
  album_opens: number;
  drafts: number;
  publishes: number;
};

export type WechatStatsSq = {
  notes: number;
  image_assets: number;
  video_assets: number;
  collect_tasks: number;
  downloads_done: number;
  downloads_failed: number;
};

export type WechatStatsStbAvailable = {
  available: true;
  albums: number;
  images: number;
  storage_bytes: number;
  uploads: number;
  daily: { day: string; images: number }[];
  timezone: string;
};

export type WechatStatsStbUnavailable = {
  available: false;
  error: string;
};

export type WechatStatsStb = WechatStatsStbAvailable | WechatStatsStbUnavailable;

export type WechatStatsAd = {
  exposures: number;
  clicks: number;
  ctr: number;
  unlocks: number;
  units: number;
  rewarded_units: number;
};

export type WechatStatsDailyPoint = {
  day: string;
  messages: number;
  ad_exposures: number;
  ad_clicks: number;
  scans: number;
  unlocks: number;
  album_opens: number;
  sq_notes: number;
  stb_uploads: number;
};

export type WechatStatsOverview = {
  range: WechatStatsRange;
  audience: WechatStatsAudience;
  sq: WechatStatsSq;
  stb: WechatStatsStb;
  ad: WechatStatsAd;
  daily: WechatStatsDailyPoint[];
};

export type WechatAudienceIdentity = {
  id: number;
  source: "wechat_official" | "wechat_mini";
  source_label: string;
  account_id: number;
  account_name: string;
  openid_masked: string;
  unionid_merged: boolean;
  nickname: string;
  subscribed: boolean;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  login_count: number;
};

export type WechatAudienceLink = {
  id: number;
  source: "wechat_official" | "wechat_mini";
  source_label: string;
  username: string;
  openid_masked: string;
};

export type WechatAudienceBinding = {
  merged: boolean;
  channels: string[];
  bind_code_used: boolean;
};

export type WechatAudienceListItem = {
  uid: string;
  display_name: string;
  nickname: string;
  channels: string[];
  channel_labels: string[];
  subscribed: boolean;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  unlock_count: number;
  ad_unlock_count: number;
  identities: WechatAudienceIdentity[];
};

export type WechatAudienceListResponse = {
  items: WechatAudienceListItem[];
  total: number;
  page: number;
  page_size: number;
};

export type WechatAudienceDetail = {
  uid: string;
  merged_from?: string | null;
  status: string;
  display_name: string;
  nickname: string;
  channels: string[];
  channel_labels: string[];
  unionid_merged: boolean;
  subscribed: boolean;
  first_seen_at?: string | null;
  last_seen_at?: string | null;
  login_count: number;
  unlock_count: number;
  ad_unlock_count: number;
  binding: WechatAudienceBinding;
  identities: WechatAudienceIdentity[];
  links: WechatAudienceLink[];
};

export type WechatAudienceRecord = {
  id?: number;
  time?: string | null;
  account_id?: number;
  direction?: string;
  msg_type?: string;
  event?: string;
  status?: string;
  content?: string;
  event_type?: string;
  channel?: string;
  qrcode_name?: string;
  openid_masked?: string;
  template_id?: string;
  page?: string;
  day_key?: string;
  binding_id?: number;
  link_id?: number;
  album_name?: string;
  ad_unit_id?: string;
  service_account_id?: number;
  unionid_bound?: boolean;
  expires_at?: string | null;
  used_at?: string | null;
  album_id?: string;
  authorized_at?: string | null;
  first_open_at?: string | null;
  last_open_at?: string | null;
  open_count?: number;
  reads?: number | null;
  views?: number | null;
  album_view_count?: number | null;
  album_follower_count?: number | null;
  album_image_count?: number | null;
  link_ids?: number[];
  stb_first_at?: string | null;
  stb_last_at?: string | null;
};

export type WechatAudienceStbStatus =
  | { available: true }
  | { available: false; error: string };

export type WechatAudienceRecordsResponse = {
  uid: string;
  type: string;
  total: number;
  page: number;
  page_size: number;
  items: WechatAudienceRecord[];
  stb?: WechatAudienceStbStatus;
};

export type WechatAudienceRecordType =
  | "messages"
  | "scans"
  | "consents"
  | "unlocks"
  | "bindcodes"
  | "albums";


export type WechatMiniGroupPrivileges = {
  skip_ad: boolean;
  daily_extra: number;
  point_multiplier: number;
  badge: string;
};

export type WechatMiniGroup = {
  id: number;
  name: string;
  remark: string;
  privileges: WechatMiniGroupPrivileges;
  default_duration: string;
  is_default?: boolean;
  member_count: number;
  created_at?: string | null;
};

export type WechatMiniGroupMember = {
  id: number;
  nickname: string;
  avatar_url: string;
  subject: string;
  joined_at?: string | null;
  expires_at?: string | null;
  permanent?: boolean;
  expired?: boolean;
};

export type WechatMiniGroupCode = {
  id: number;
  group_id: number;
  group_name: string;
  code: string;
  max_uses: number;
  used_count: number;
  expires_at?: string | null;
  created_at?: string | null;
};

export type WechatLeaderboardKind = "unlock" | "login" | "points" | "ads";
export type WechatLeaderboardPeriod = "today" | "7d" | "30d" | "all";

export type WechatLeaderboardItem = {
  rank: number;
  user_id: number;
  uid: string;
  nickname: string;
  avatar_url: string;
  value: number;
};

export type WechatLeaderboardResponse = {
  kind: WechatLeaderboardKind;
  period: WechatLeaderboardPeriod;
  kind_label: string;
  period_label: string;
  items: WechatLeaderboardItem[];
};

export type WechatMiniPointUser = {
  user_id: number;
  nickname: string;
  avatar_url: string;
  subject: string;
  balance: number;
  total_earned: number;
};

export type WechatMiniUserRow = {
  id: number;
  uid: string;
  channel: "XM" | "GZ" | string;
  nickname: string;
  avatar_url: string;
  login_count: number;
  is_reviewer: boolean;
  last_login_at?: string | null;
  created_at?: string | null;
  balance: number;
  total_earned: number;
  streak: number;
  checkin_count: number;
  groups: string[];
  openid_masked?: string;
  unionid_masked?: string;
  profile_complete?: boolean;
};

export type WechatMiniProfileField = {
  id: number;
  key: string;
  label: string;
  field_type: "text" | "textarea" | "number" | "date" | "select" | string;
  options: string[];
  required: boolean;
  enabled: boolean;
  sort_order: number;
};

export type WechatMiniProfileFieldInput = {
  key?: string;
  label: string;
  field_type?: string;
  options?: string[];
  required?: boolean;
  enabled?: boolean;
  sort_order?: number;
};

export type WechatMiniOfficialFollow = {
  account_id: number;
  name: string;
  subscribed: boolean;
  openid_masked?: string;
};

export type WechatMiniUserDetail = {
  id: number;
  uid: string;
  channel: "XM" | "GZ" | string;
  nickname: string;
  avatar_url: string;
  login_count: number;
  is_reviewer: boolean;
  last_login_at?: string | null;
  created_at?: string | null;
  points: {
    balance: number;
    total_earned: number;
    streak: number;
    today_checked: boolean;
  };
  groups: { id: number; name: string }[];
  official_follow?: WechatMiniOfficialFollow[];
  openid_masked?: string;
  unionid_masked?: string;
  active_group_id?: number | null;
  custom_fields?: { key: string; label: string; field_type: string; options: string[]; required: boolean; value: string }[];
  profile_complete?: boolean;
  checkins: { id: number; date: string; points: number; makeup?: boolean; created_at?: string | null }[];
  logs: { id: number; delta: number; balance_after: number; reason: string; created_at?: string | null }[];
  unlocks: { day_key: string; created_at?: string | null; album_name: string }[];
  stay?: {
    miniapp_seconds: number;
    web_seconds: number;
    total_seconds: number;
    days: { day_key: string; miniapp_seconds: number; web_seconds: number; visits: number }[];
  };
};

export type WechatMiniCheckinRow = {
  id: number;
  user_id: number;
  uid: string;
  nickname: string;
  date: string;
  points: number;
  makeup?: boolean;
  created_at?: string | null;
};

export type WechatMiniPointLogRow = {
  id: number;
  user_id: number;
  uid: string;
  nickname: string;
  delta: number;
  balance_after: number;
  reason: string;
  created_at?: string | null;
};

export type WechatMiniPointState = {
  balance: number;
  total_earned: number;
  today_checked: boolean;
  streak: number;
  checkin_points: number;
  logs: {
    id: number;
    delta: number;
    balance_after: number;
    reason: string;
    created_at?: string | null;
  }[];
};


export type WechatMiniCustomTask = {
  id?: string;
  title: string;
  desc?: string;
  icon?: string;
  points: number;
  behavior?: string;
  target?: number;
  group_ids?: number[];
  enabled?: boolean;
};

export type WechatMiniEntryGroupSource = "scene" | "launch" | "any";

export type WechatMiniEntryGroupRule = {
  id: string;
  name: string;
  source: WechatMiniEntryGroupSource;
  match: string;
  group_id: number;
  enabled: boolean;
};

export type WechatMiniSpendItem = {
  id: string;
  name: string;
  cost: number;
  unit: string;
  desc: string;
  category: string;
  group_id?: number;
  days?: number;
  unlock_validity?: "day" | "permanent";
  enabled: boolean;
};

export type WechatMiniGrowthConfig = {
  checkin_points: number;
  streak_bonus: number;
  streak_bonus_max_days: number;
  upload_points: number;
  invite_points: number;
  pickup_points?: number;
  pickup_limit?: number;
  browse_limit?: number;
  share_limit?: number;
  upload_limit?: number;
  trial_group_id?: number;
  view_images_points?: number;
  view_images_limit?: number;
  album_seconds_points?: number;
  album_seconds_target?: number;
  app_duration_points?: number;
  app_duration_target?: number;
  makeup_days?: number;
  spend_items?: WechatMiniSpendItem[];
  custom_tasks?: WechatMiniCustomTask[];
  entry_group_rules?: WechatMiniEntryGroupRule[];
};

export type WechatMiniMedalRuleType =
  | "manual"
  | "birth_days"
  | "checkin_streak"
  | "checkin_total"
  | "points_earned"
  | "invite_count"
  | "task_count";

export type WechatMiniMedalAdmin = {
  id: number;
  code: string;
  name: string;
  description: string;
  icon: string;
  image_url: string;
  color: string;
  rule_type: WechatMiniMedalRuleType;
  rule_value: number;
  enabled: boolean;
  sort_order: number;
  granted_count: number;
};

export type WechatMiniMedalInput = {
  code?: string;
  name: string;
  description?: string;
  icon?: string;
  image_url?: string;
  color?: string;
  rule_type: WechatMiniMedalRuleType;
  rule_value?: number;
  enabled?: boolean;
  sort_order?: number;
};

export type WechatMiniFrameKind = "css" | "image";
export type WechatMiniFrameUnlockType = "free" | "points" | "medal";

export type WechatMiniFrameStyle = {
  mode: "solid" | "gradient";
  colors: string[];
  angle: number;
  width: number;
  glow: string;
  glow_blur: number;
  glow_alpha: number;
  dashed: boolean;
  anim: "none" | "spin" | "pulse" | "spin_pulse";
  anim_speed: number;
  emblem: string;
  emblem_pos: string;
  emblem_size: number;
  emblem_color: string;
  emblem_bg: string;
};

export type WechatMiniFrameGeometry = {
  width: number;
  height: number;
  cx: number;
  cy: number;
  r: number;
};

export type WechatMiniFrameAiImageResult = {
  image_url: string;
  width: number;
  height: number;
  geometry?: WechatMiniFrameGeometry | null;
};

export type WechatMiniFrameAdmin = {
  id: number;
  code: string;
  name: string;
  kind: WechatMiniFrameKind;
  css_class: string;
  image_url: string;
  style?: WechatMiniFrameStyle | null;
  image_geometry?: WechatMiniFrameGeometry | null;
  price_points: number;
  unlock_type: WechatMiniFrameUnlockType;
  unlock_medal_id: number;
  unlock_medal_name: string;
  enabled: boolean;
  sort_order: number;
  owned_count: number;
};

export type WechatMiniFrameInput = {
  code?: string;
  name: string;
  kind: WechatMiniFrameKind;
  css_class?: string;
  image_url?: string;
  style?: WechatMiniFrameStyle | null;
  price_points?: number;
  unlock_type: WechatMiniFrameUnlockType;
  unlock_medal_id?: number;
  enabled?: boolean;
  sort_order?: number;
};

export type MiniNotice = {
  id: number;
  title: string;
  body: string;
  level: "info" | "success" | "warning" | string;
  scope: "all" | "group" | "users" | "album" | "segment" | string;
  target_group_ids: number[];
  target_segments?: string[];
  target_segment_labels?: string[];
  target_user_ids: number[];
  binding_id: number | null;
  album_name?: string;
  account_name?: string;
  show_inbox: boolean;
  show_popup: boolean;
  show_banner: boolean;
  popup_policy: "once" | "until_read" | "always" | string;
  action_type: "none" | "album" | "url" | "inbox" | string;
  action_value: string;
  enabled: boolean;
  start_at: string | null;
  end_at: string | null;
  created_at: string | null;
  read?: boolean;
  dismissed?: boolean;
};

export type MiniNoticeTargets = {
  segments: { key: string; label: string; count: number }[];
  groups: { id: number; name: string; account_id: number; account_name: string }[];
  albums: { id: number; album_id: string; album_name: string; account_id: number; account_name: string }[];
};

export type MiniNoticePayload = {
  title: string;
  body: string;
  level: string;
  scope: string;
  target_group_ids?: number[] | null;
  target_segments?: string[] | null;
  target_user_ids?: number[] | null;
  binding_id?: number | null;
  show_inbox: boolean;
  show_popup: boolean;
  show_banner: boolean;
  popup_policy: string;
  action_type: string;
  action_value: string;
  enabled: boolean;
  start_at?: string | null;
  end_at?: string | null;
};

export type R2FolderStat = {
  name: string;
  prefix: string;
  objects: number;
  size: number;
};

export type R2DirectoryResult = {
  enabled: boolean;
  bucket: string;
  prefix: string;
  folders: { name: string; prefix: string }[];
  files: { key: string; name: string; size: number; last_modified: string; url: string }[];
  is_truncated: boolean;
  next_token: string | null;
  pages_scanned?: number;
};

export type R2StatsResult = {
  enabled: boolean;
  bucket: string;
  prefix: string;
  total_objects: number;
  total_size: number;
  direct_objects: number;
  direct_size: number;
  folders: R2FolderStat[];
  truncated: boolean;
  elapsed_ms: number;
  cached?: boolean;
  stale?: boolean;
  refreshing?: boolean;
};

export type MatrixAccount = {
  id: number;
  platform: string;
  name: string;
  bio: string;
  avatar_url: string;
  home_url: string;
  qr_url: string;
  sort_order: number;
  enabled: boolean;
  external_id: string;
  created_at?: string | null;
  updated_at?: string | null;
  related?: MatrixRelated[];
};

export type MatrixSource = {
  key: string;
  source_type: string;
  platform: string;
  external_id: string;
  name: string;
  bio: string;
  avatar_url: string;
  home_url: string;
  qr_url: string;
  exists: boolean;
  ref?: Record<string, unknown>;
};

export type MatrixRelated = {
  platform: string;
  name: string;
  home_url: string;
  qr_url: string;
  label: string;
  binding_id: number;
};

export type MatrixBinding = {
  id: number;
  a_platform: string;
  a_ref_id: string;
  a_label: string;
  b_platform: string;
  b_ref_id: string;
  b_label: string;
  enabled: boolean;
  created_at?: string | null;
};

export type MatrixStats = {
  range_days: number;
  totals: { page_view: number; card_click: number; qr_expose: number; scan: number };
  items: {
    id: number;
    platform: string;
    name: string;
    enabled: boolean;
    page_view: number;
    card_click: number;
    qr_expose: number;
    scan: number;
  }[];
  orphan?: { page_view: number; card_click: number; qr_expose: number; scan: number };
};

export type MatrixPublicPayload = {
  items: MatrixAccount[];
  groups: Record<string, MatrixAccount[]>;
  visitor_key: string;
};

export type UnifiedCapability = {
  platform: string;
  adapter: string;
  label: string;
  available: boolean;
  media: string[];
};

export type UnifiedTarget = {
  id: number;
  platform: string;
  adapter: string;
  account_ref: string;
  status: string;
  error: string;
  external_id: string;
  attempts: number;
};

export type UnifiedJob = {
  id: number;
  source_type: string;
  source_id: string;
  title: string;
  status: string;
  media_urls: string[];
  created_at?: string | null;
  updated_at?: string | null;
  targets: UnifiedTarget[];
};

export type UnifiedCreatePayload = {
  source_type?: string;
  source_id?: string;
  title: string;
  body_html?: string;
  body_markdown?: string;
  media_urls?: string[];
  targets: { platform: string; account_id: string; account_ref?: string }[];
};

export type WechatBrokenImageItem = {
  _id?: string;
  id?: string;
  name?: string;
  url?: string;
  thumb?: string;
  brokenAt?: string;
  brokenReason?: string;
  [key: string]: unknown;
};

export type WechatBrokenScanItem = {
  binding_id: number;
  album_id: string;
  album_name: string;
  count: number;
};

export type WechatBrokenScan = {
  items: WechatBrokenScanItem[];
  total: number;
  scanned_bindings: number;
  failed_bindings: number;
  started_at: string;
  finished_at: string;
};

export type WechatBackgroundTask = {
  id: string;
  kind: string;
  title: string;
  state: "running" | "done" | "failed" | string;
  total: number;
  processed: number;
  success: number;
  failed: number;
  message: string;
  error: string;
  last_error: string;
  meta: Record<string, unknown>;
  key: string;
  result: Record<string, unknown>;
  created_at: string;
  started_at: string;
  finished_at: string;
  updated_at: string;
};
