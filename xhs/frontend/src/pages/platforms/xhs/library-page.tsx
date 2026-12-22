import { proxiedMediaUrl, thumbMediaUrl, thumbWidth, videoThumbMediaUrl } from "../../../lib/media";
import {
  BookOutlined,
  CheckSquareOutlined,
  CloudUploadOutlined,
  ImportOutlined,
  CopyOutlined,
  DatabaseOutlined,
  DeleteOutlined,
  DownloadOutlined,
  EditOutlined,
  FileAddOutlined,
  FileTextOutlined,
  HeartOutlined,
  LinkOutlined,
  LockOutlined,
  MessageOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  SendOutlined,
  ShareAltOutlined,
  StarOutlined,
  TagsOutlined,
  TeamOutlined} from "@ant-design/icons";
import { pushNotesToStb, formatStbPushMsg, cloudMarkAssets, browserTransferAssets, browserFetchAssets, ingestAssetFile, refreshAssetUrl, runTelegramVideoSync } from "../../../lib/api";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Descriptions,
  Drawer,
  Empty,
  Image,
  Input,
  InputNumber,
  message,
  Modal,
  Pagination,
  Popconfirm,
  Progress,
  Row,
  Segmented,
  Select,
  Tooltip,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useEffect, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { PrivateVault } from "./private-vault";

import {
  batchCreateDraftsFromNotes,
  batchDeleteNoteAssets,
  batchDeleteSavedNotes,
  batchPrivateNoteAssets,
  batchTagNotes,
  createDraftFromNote,
  createTag,
  deleteNoteAsset,
  deleteSavedNote,
  downloadExportFile,
  exportSavedNotes,
  fetchAdminLibraryUsers,
  fetchStbAlbums,
  fetchSavedNote,
  fetchSavedNoteAssets,
  fetchSavedNoteComments,
  fetchSavedNotes,
  fetchTags,
} from "../../../lib/api";
import { formatDate, formatDateTime } from "../../../lib/datetime";
import { useDragSelect, rangeKeys, DragSelectOverlay } from "../../../hooks/use-drag-select";
import { useAuth } from "../../../hooks/use-auth";
import type { AdminUserSummary, NoteAsset, NoteComment, NotesExportResponse, SavedNote, Tag as TagType } from "../../../types";

const { Title, Text, Paragraph } = Typography;

function formatSavedTime(v: string): string { return formatDateTime(v); }
function getRawNoteType(note: SavedNote): string {
  const t = note.raw_json?.work_type ?? note.raw_json?.model_type ?? note.raw_json?.type;
  if (typeof t === "string" && t) return t;
  return note.assets?.some((a) => a.asset_type === "video") ? "video" : "note";
}
function getNotePublishTime(note: SavedNote): string {
  const raw = note.raw_json ?? {};
  const data = (raw.data && typeof raw.data === "object") ? raw.data as Record<string, unknown> : {};
  const items = Array.isArray(data.items) ? data.items : [];
  const item = (items[0] && typeof items[0] === "object") ? items[0] as Record<string, unknown> : {};
  const card = (item.note_card && typeof item.note_card === "object") ? item.note_card as Record<string, unknown> : {};
  const ts = card.time ?? card.create_time ?? card.last_update_time ?? raw.create_time ?? raw.time;
  if (ts) {
    const n = typeof ts === "number" ? ts : Number(ts);
    if (Number.isFinite(n) && n > 0) return formatDate(n);
  }
  return "";
}
function getNoteUrl(note: SavedNote): string {
  const raw = note.raw_json ?? {};
  for (const key of ["note_url", "url", "share_url"]) {
    const v = raw[key];
    if (typeof v === "string" && v.startsWith("http")) return v;
  }
  const data = (raw.data && typeof raw.data === "object") ? raw.data as Record<string, unknown> : {};
  const items = Array.isArray(data.items) ? data.items : [];
  const item = (items[0] && typeof items[0] === "object") ? items[0] as Record<string, unknown> : {};
  const card = (item.note_card && typeof item.note_card === "object") ? item.note_card as Record<string, unknown> : {};
  for (const obj of [card, item]) {
    const xsec = obj.xsec_token;
    if (typeof xsec === "string" && xsec) {
      const src = (typeof obj.xsec_source === "string" ? obj.xsec_source : "") || "pc_feed";
      return `https://www.xiaohongshu.com/explore/${note.note_id}?xsec_token=${xsec}&xsec_source=${src}`;
    }
    for (const k of ["note_url", "url", "share_url"]) {
      const v = obj[k];
      if (typeof v === "string" && v.startsWith("http")) return v;
    }
  }
  return `https://www.xiaohongshu.com/explore/${note.note_id}`;
}
function getAuthorProfileUrl(note: SavedNote): string {
  const raw = note.raw_json ?? {};
  const directId = raw.author_id;
  if (typeof directId === "string" && directId) return `https://www.xiaohongshu.com/user/profile/${directId}`;
  const data = (raw.data && typeof raw.data === "object") ? raw.data as Record<string, unknown> : {};
  const items = Array.isArray(data.items) ? data.items : [];
  const item = (items[0] && typeof items[0] === "object") ? items[0] as Record<string, unknown> : {};
  const card = (item.note_card && typeof item.note_card === "object") ? item.note_card as Record<string, unknown> : {};
  const user = (card.user && typeof card.user === "object") ? card.user as Record<string, unknown> : {};
  const uid = user.user_id ?? user.id;
  if (typeof uid === "string" && uid) return `https://www.xiaohongshu.com/user/profile/${uid}`;
  return "";
}
function getNoteTags(note: SavedNote): string[] {
  const raw = note.raw_json ?? {};
  const directList = raw.tag_list ?? raw.tags;
  if (Array.isArray(directList) && directList.length > 0) {
    return directList.map((t: unknown) => {
      if (typeof t === "string") return t;
      if (t && typeof t === "object" && "name" in (t as Record<string, unknown>)) return String((t as Record<string, unknown>).name);
      return "";
    }).filter(Boolean);
  }
  const data = (raw.data && typeof raw.data === "object") ? raw.data as Record<string, unknown> : {};
  const items = Array.isArray(data.items) ? data.items : [];
  const item = (items[0] && typeof items[0] === "object") ? items[0] as Record<string, unknown> : {};
  const card = (item.note_card && typeof item.note_card === "object") ? item.note_card as Record<string, unknown> : {};
  const nestedList = card.tag_list;
  if (Array.isArray(nestedList) && nestedList.length > 0) {
    return nestedList.map((t: unknown) => {
      if (typeof t === "string") return t;
      if (t && typeof t === "object" && "name" in (t as Record<string, unknown>)) return String((t as Record<string, unknown>).name);
      return "";
    }).filter(Boolean);
  }
  return [];
}
function getNoteEngagement(note: SavedNote): { likes: number; collects: number; comments: number; shares: number } {
  const raw = note.raw_json ?? {};
  // Direct fields (from search results / douyin statistics)
  const likes = Number(raw.liked_count ?? raw.digg_count ?? raw.likes ?? 0);
  const collects = Number(raw.collected_count ?? raw.collect_count ?? raw.collects ?? 0);
  const comments = Number(raw.comment_count ?? raw.comments ?? 0);
  const shares = Number(raw.share_count ?? raw.shares ?? 0);
  if (likes || collects || comments || shares) return { likes, collects, comments, shares };
  // Nested in data.items[0].note_card.interact_info
  const data = (raw.data && typeof raw.data === "object") ? raw.data as Record<string, unknown> : {};
  const items = Array.isArray(data.items) ? data.items : [];
  const item = (items[0] && typeof items[0] === "object") ? items[0] as Record<string, unknown> : {};
  const card = (item.note_card && typeof item.note_card === "object") ? item.note_card as Record<string, unknown> : {};
  const info = (card.interact_info && typeof card.interact_info === "object") ? card.interact_info as Record<string, unknown> : {};
  return {
    likes: Number(info.liked_count ?? 0),
    collects: Number(info.collected_count ?? 0),
    comments: Number(info.comment_count ?? 0),
    shares: Number(info.share_count ?? 0),
  };
}
function rawString(note: SavedNote, keys: string[]): string { for (const k of keys) { const v = note.raw_json?.[k]; if (typeof v === "string" && v) return v; } return ""; }
function getSavedNoteCoverUrl(note: SavedNote): string { return note.cover_url || note.asset_urls?.[0] || rawString(note, ["cover_url", "image_url"]); }
/** 只有视频资产时 asset_urls[0] 可能是视频地址，避免拿它去请求图片缩略图。 */
function looksLikeVideoUrl(url: string): boolean {
  const path = url.split("?")[0].split("#")[0].toLowerCase();
  return /\.(mp4|m3u8|mov|webm|flv|mkv)$/.test(path);
}


type TransferMsg = string;

async function browserTransferNoteIds(noteIds: number[]): Promise<TransferMsg> {
  const assetIds: number[] = [];
  for (const nid of noteIds) {
    const assets = await fetchSavedNoteAssets(nid);
    for (const a of assets.items || []) {
      if (a.asset_type === "image" && !a.cloud_marked) assetIds.push(a.id);
    }
  }
  if (!assetIds.length) return "所选笔记无待转存图片资产";
  const plan = await browserTransferAssets(assetIds);
  let ok = 0;
  let fail = 0;
  const okIds: number[] = [];
  for (const item of plan.items) {
    try {
      const resp = await fetch(item.url, { mode: "cors" });
      if (!resp.ok) throw new Error(String(resp.status));
      const blob = await resp.blob();
      await ingestAssetFile(item.asset_id, blob, `asset-${item.asset_id}.bin`, false);
      ok += 1;
      okIds.push(item.asset_id);
    } catch {
      fail += 1;
    }
  }
  let cloudPart = "";
  if (okIds.length) {
    try {
      const c = await cloudMarkAssets({ asset_ids: okIds });
      cloudPart = c.submitted ? `；合并云存提交 ${c.pending} 个` : "";
    } catch {
      cloudPart = "；云存提交失败";
    }
  }
  const bq = await browserFetchAssets(plan.items.map((i) => i.asset_id));
  return `浏览器转存：客户端成功 ${ok}，失败 ${fail}；服务端无头补传 ${bq.queued}（单批次）${cloudPart}`;
}

function assetSourceLabel(a: { url?: string; local_path?: string; cloud_marked?: boolean }): string {
  if (a.cloud_marked) return "云存R2";
  if (a.local_path) return "本地";
  const u = a.url || "";
  if (!u) return "未知";
  if (u.startsWith("/api/files/media/")) return "本地服务";
  try {
    const h = new URL(u, window.location.origin).hostname;
    if (h.includes("xhscdn") || h.includes("xiaohongshu")) return "小红书";
    if (h.includes("r2")) return "R2";
    return h;
  } catch {
    return "链接";
  }
}

type AssetMutation = {
  noteId: number;
  assetId?: number;
  removed?: boolean;
  noteTrashed?: boolean;
};

function applyAssetMutations(prev: SavedNote[], changes: AssetMutation[]): SavedNote[] {
  if (!changes.length) return prev;
  const trashedNotes = new Set<number>();
  const removedByNote = new Map<number, Set<number>>();
  for (const c of changes) {
    if (c.noteTrashed) {
      trashedNotes.add(c.noteId);
      continue;
    }
    if (c.removed === false || !c.assetId) continue;
    if (!removedByNote.has(c.noteId)) removedByNote.set(c.noteId, new Set());
    removedByNote.get(c.noteId)!.add(c.assetId);
  }
  let next = prev;
  if (trashedNotes.size) next = next.filter((n) => !trashedNotes.has(n.id));
  if (removedByNote.size) {
    next = next.map((n) => {
      const ids = removedByNote.get(n.id);
      if (!ids || !n.assets?.length) return n;
      return { ...n, assets: n.assets.filter((a) => !ids.has(a.id)) };
    });
  }
  return next;
}

function GalleryView({ notes, onAssetsMutated, onRefreshed }: { notes: SavedNote[]; onAssetsMutated?: (changes: AssetMutation[]) => void; onRefreshed?: () => void }) {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [isPushing, setIsPushing] = useState(false);
  const [isCloudWorking, setIsCloudWorking] = useState(false);
  const [isBrowserWorking, setIsBrowserWorking] = useState(false);
  const [deletingAssetId, setDeletingAssetId] = useState<number | undefined>(undefined);
  const [isDeletingSelected, setIsDeletingSelected] = useState(false);
  const [isPrivatingSelected, setIsPrivatingSelected] = useState(false);
  const anchorKeyRef = useRef<string | null>(null);
  const ds = useDragSelect((keys, additive) => {
    setSelectedKeys((s) => {
      const n = additive ? new Set(s) : new Set<string>();
      for (const k of keys) n.add(k);
      return n;
    });
  });
  const [pushMsg, setPushMsg] = useState<string | null>(null);
  const [albumOptions, setAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string | undefined>(undefined);
  const [customAlbumName, setCustomAlbumName] = useState("");
  const [isAlbumLoading, setIsAlbumLoading] = useState(false);
  const images: { key: string; url: string; original: string; noteId: number; title: string; assetId?: number; source: string; cloud: boolean; telegram: boolean; yike: boolean }[] = [];
  for (const note of notes) {
    const assets = note.assets?.filter((a) => a.asset_type !== "video") || [];
    if (assets.length) {
      for (const a of assets) {
        if (a.url) {
          images.push({
            key: `${note.id}|${a.id}`,
            url: a.url,
            original: a.original_url || a.url,
            noteId: note.id,
            title: note.title || "未命名",
            assetId: a.id,
            source: assetSourceLabel(a),
            cloud: !!a.cloud_marked,
            telegram: !!a.telegram_synced,
            yike: !!a.yike_synced,
          });
        }
      }
    } else {
      for (const url of note.asset_urls || []) {
        if (url && !url.endsWith(".mp4") && !url.endsWith(".mov")) {
          images.push({
            key: `${note.id}|${url}`,
            url,
            original: url,
            noteId: note.id,
            title: note.title || "未命名",
            source: assetSourceLabel({ url }),
            cloud: false,
            telegram: false,
            yike: false,
          });
        }
      }
    }
  }
  const [imgUrlOverrides, setImgUrlOverrides] = useState<Record<string, string>>({});
  const [refreshingKeys, setRefreshingKeys] = useState<Set<string>>(new Set());
  const [failedKeys, setFailedKeys] = useState<Set<string>>(new Set());
  const [imageProgress, setImageProgress] = useState({ loaded: 0, failed: 0 });
  const loadedKeysRef = useRef<Set<string>>(new Set());
  const failedKeysRef = useRef<Set<string>>(new Set());
  const refreshAttemptedRef = useRef<Set<string>>(new Set());
  const progressTimerRef = useRef<number | null>(null);
  const scheduleProgress = () => {
    if (progressTimerRef.current !== null) return;
    progressTimerRef.current = window.setTimeout(() => {
      progressTimerRef.current = null;
      setImageProgress({ loaded: loadedKeysRef.current.size, failed: failedKeysRef.current.size });
    }, 80);
  };
  const prevNotesRef = useRef<SavedNote[]>(notes);
  useEffect(() => {
    if (prevNotesRef.current === notes) return;
    prevNotesRef.current = notes;
    loadedKeysRef.current = new Set();
    failedKeysRef.current = new Set();
    refreshAttemptedRef.current = new Set();
    if (progressTimerRef.current !== null) {
      window.clearTimeout(progressTimerRef.current);
      progressTimerRef.current = null;
    }
    setImgUrlOverrides({});
    setFailedKeys(new Set());
    setImageProgress({ loaded: 0, failed: 0 });
  }, [notes]);
  useEffect(() => () => {
    if (progressTimerRef.current !== null) {
      window.clearTimeout(progressTimerRef.current);
      progressTimerRef.current = null;
    }
  }, []);
  const markImageLoaded = (key: string) => {
    if (loadedKeysRef.current.has(key) || failedKeysRef.current.has(key)) return;
    loadedKeysRef.current.add(key);
    scheduleProgress();
  };
  const markImageFailed = (key: string) => {
    if (failedKeysRef.current.has(key)) return;
    loadedKeysRef.current.delete(key);
    failedKeysRef.current.add(key);
    setFailedKeys((s) => new Set(s).add(key));
    setImageProgress({ loaded: loadedKeysRef.current.size, failed: failedKeysRef.current.size });
  };
  async function refreshBrokenImage(img: { key: string; url: string; assetId?: number }) {
    if (!img.assetId || refreshingKeys.has(img.key) || refreshAttemptedRef.current.has(img.key)) return;
    refreshAttemptedRef.current.add(img.key);
    setRefreshingKeys((s) => new Set(s).add(img.key));
    try {
      const r = await refreshAssetUrl(img.assetId);
      const nextUrl = r.ok && r.url ? r.url : "";
      if (nextUrl) {
        setImgUrlOverrides((o) => ({ ...o, [img.key]: nextUrl }));
        loadedKeysRef.current.delete(img.key);
        failedKeysRef.current.delete(img.key);
        setFailedKeys((s) => {
          if (!s.has(img.key)) return s;
          const next = new Set(s);
          next.delete(img.key);
          return next;
        });
        setImageProgress({ loaded: loadedKeysRef.current.size, failed: failedKeysRef.current.size });
        message.success("图片链接已刷新");
      } else {
        markImageFailed(img.key);
      }
    } catch {
      markImageFailed(img.key);
    } finally {
      setRefreshingKeys((s) => {
        const n = new Set(s);
        n.delete(img.key);
        return n;
      });
    }
  }
  useEffect(() => {
    let cancelled = false;
    setIsAlbumLoading(true);
    fetchStbAlbums()
      .then((list) => {
        if (cancelled) return;
        const albums = list || [];
        setAlbumOptions(albums);
        const pub = albums.find((a) => (a.name || "").trim() === "公共分享");
        if (pub) setSelectedAlbumId((cur) => cur ?? pub.id);
      })
      .catch(() => { if (!cancelled) setAlbumOptions([]); })
      .finally(() => { if (!cancelled) setIsAlbumLoading(false); });
    return () => { cancelled = true; };
  }, []);

  const toggleImage = (key: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const cloudMarkSelected = async () => {
    const noteIds = [...new Set(images.filter((i) => selectedKeys.has(i.key)).map((i) => i.noteId))];
    if (!noteIds.length) return;
    setIsCloudWorking(true);
    setPushMsg(null);
    try {
      const r = await cloudMarkAssets({ note_ids: noteIds });
      setPushMsg(r.submitted ? `已提交云存储 ${r.pending} 个素材` : (r.reason || "无待云存素材"));
    } catch (e) {
      setPushMsg(`云存储失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setIsCloudWorking(false);
    }
  };

  const browserTransferSelected = async () => {
    const noteIds = [...new Set(images.filter((i) => selectedKeys.has(i.key)).map((i) => i.noteId))];
    if (!noteIds.length) return;
    setIsBrowserWorking(true);
    setPushMsg(null);
    try {
      setPushMsg(await browserTransferNoteIds(noteIds));
    } catch (e) {
      setPushMsg(`浏览器转存失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setIsBrowserWorking(false);
    }
  };
  const selectAll = () => setSelectedKeys(new Set(images.map((i) => i.key)));
  const clearSel = () => setSelectedKeys(new Set());
  const deleteImage = async (img: { noteId: number; assetId?: number }) => {
    if (!img.assetId) { message.info("该图没有资产记录，无法删除"); return; }
    setDeletingAssetId(img.assetId);
    try {
      const r = await deleteNoteAsset(img.noteId, img.assetId);
      message.success("已移入回收站");
      onAssetsMutated?.([{ noteId: img.noteId, assetId: img.assetId, removed: true, noteTrashed: (r.notes_deleted || 0) > 0 }]);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    } finally {
      setDeletingAssetId(undefined);
    }
  };
  const deleteSelected = async () => {
    const targets = images.filter((i) => selectedKeys.has(i.key) && i.assetId);
    if (!targets.length) { message.info("选中的图片没有资产记录，无法删除"); return; }
    setIsDeletingSelected(true);
    try {
      const assetIds = targets.map((t) => t.assetId as number);
      const noteByAsset = new Map(targets.map((t) => [t.assetId as number, t.noteId]));
      const r = await batchDeleteNoteAssets(assetIds);
      const trashed = new Set(r.trashed_note_ids || []);
      const changes: AssetMutation[] = assetIds.map((id) => ({
        noteId: noteByAsset.get(id) as number,
        assetId: id,
        removed: true,
        noteTrashed: trashed.has(noteByAsset.get(id) as number),
      }));
      setSelectedKeys(new Set());
      if (changes.length) onAssetsMutated?.(changes);
      message.success(`已删除 ${r.deleted ?? assetIds.length} 张图片`);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    } finally {
      setIsDeletingSelected(false);
    }
  };
  const privateSelected = async () => {
    const targets = images.filter((i) => selectedKeys.has(i.key) && i.assetId);
    if (!targets.length) { message.info("选中的图片没有资产记录，无法移入私密库"); return; }
    setIsPrivatingSelected(true);
    try {
      const assetIds = targets.map((t) => t.assetId as number);
      const noteByAsset = new Map(targets.map((t) => [t.assetId as number, t.noteId]));
      await batchPrivateNoteAssets(assetIds, true);
      const changes: AssetMutation[] = assetIds.map((id) => ({
        noteId: noteByAsset.get(id) as number,
        assetId: id,
        removed: true,
      }));
      setSelectedKeys(new Set());
      if (changes.length) onAssetsMutated?.(changes);
      message.success(`已移入私密库 ${assetIds.length} 张`);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "移入私密库失败");
    } finally {
      setIsPrivatingSelected(false);
    }
  };
  const exportLinks = (format: "txt" | "csv") => {
    const picked = selectedKeys.size ? images.filter((i) => selectedKeys.has(i.key)) : images;
    if (!picked.length) return;
    let content: string;
    let mime: string;
    let ext: string;
    if (format === "csv") {
      const esc = (s: string) => '"' + s.replace(/"/g, '""') + '"';
      const nl = "\n";
      content = "url,note_id,title" + nl + picked.map((i) => [esc(i.original || i.url), String(i.noteId), esc(i.title)].join(",")).join(nl);
      mime = "text/csv;charset=utf-8";
      ext = "csv";
    } else {
      content = picked.map((i) => i.original || i.url).join("\n");
      mime = "text/plain;charset=utf-8";
      ext = "txt";
    }
    const bom = format === "csv" ? "\ufeff" : "";
    const blob = new Blob([bom + content], { type: mime });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "xhs-image-links-" + Date.now() + "." + ext;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const pushToStb = async () => {
    if (!selectedKeys.size) return;
    setIsPushing(true);
    setPushMsg(null);
    try {
      const byNote = new Map<number, string[]>();
      for (const img of images) {
        if (!selectedKeys.has(img.key)) continue;
        const list = byNote.get(img.noteId) || [];
        list.push(img.url);
        byNote.set(img.noteId, list);
      }
      const picked = albumOptions.find((a) => a.id === selectedAlbumId);
      const albumName = picked ? picked.name : customAlbumName.trim() || "公共分享";
      const result = await pushNotesToStb({
        images: [...byNote].map(([noteId, urls]) => ({ note_id: noteId, urls })),
        album_id: selectedAlbumId || "",
        album_name: albumName,
      });
      const albumLabel = albumName;
      setPushMsg(formatStbPushMsg(result, albumLabel));
      setSelectedKeys(new Set());
      onRefreshed?.();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e);
      setPushMsg(`推送失败：${msg}`);
    } finally {
      setIsPushing(false);
    }
  };
  if (!images.length) return <Empty description="暂无图片素材" />;
  const loadedCount = imageProgress.loaded;
  const failedCount = imageProgress.failed;
  const finishedCount = loadedCount + failedCount;
  const loadPercent = images.length ? Math.round((finishedCount / images.length) * 100) : 0;
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
        <Text type="secondary">共 {images.length} 张图片（来自 {notes.length} 篇笔记）</Text>
        <Text type="secondary">加载进度 {finishedCount}/{images.length}（{loadPercent}%）{failedCount ? `，失败 ${failedCount}` : ""}</Text>
        <Progress
          percent={loadPercent}
          size="small"
          showInfo={false}
          status={loadPercent < 100 ? "active" : failedCount ? "exception" : "success"}
          style={{ width: 140, margin: 0 }}
        />
        <Text type="secondary">已选 {selectedKeys.size} 张</Text>
        <Text type="secondary" style={{ fontSize: 12 }}>Shift+点击区间选 · 按住拖动框选</Text>
        <Button size="small" onClick={selectAll}>全选</Button>
        <Button size="small" onClick={clearSel}>清空</Button>
        <Button size="small" onClick={() => exportLinks("txt")}>导出直链 TXT</Button>
        <Button size="small" onClick={() => exportLinks("csv")}>导出直链 CSV</Button>
        <Popconfirm title={`确定删除选中的 ${selectedKeys.size} 张图片？`} description="删除后可在回收站恢复" onConfirm={() => void deleteSelected()} disabled={!selectedKeys.size}>
          <Button size="small" danger icon={<DeleteOutlined />} loading={isDeletingSelected} disabled={!selectedKeys.size}>删除所选</Button>
        </Popconfirm>
        <Popconfirm title={`将选中的 ${selectedKeys.size} 张图片移入私密库？`} description="移入后不在内容库显示，可在「私密库」查看" onConfirm={() => void privateSelected()} disabled={!selectedKeys.size}>
          <Button size="small" icon={<LockOutlined />} loading={isPrivatingSelected} disabled={!selectedKeys.size}>移入私密库</Button>
        </Popconfirm>
        <Tooltip title="云存储所选：服务端直传 R2——把服务器已下载落盘的图片直接上传云存储，速度快；服务端取不到文件时改用浏览器转存。">
          <Button size="small" type="primary" ghost loading={isCloudWorking} disabled={!selectedKeys.size} onClick={() => void cloudMarkSelected()}>云存储所选</Button>
        </Tooltip>
        <Tooltip title="浏览器转存所选：用你的浏览器代抓源图再入库转存 R2——解决源图 403/签名过期、服务端拉不到的问题；抓到后自动落盘并提交云存。">
          <Button size="small" loading={isBrowserWorking} disabled={!selectedKeys.size} onClick={() => void browserTransferSelected()}>浏览器转存所选</Button>
        </Tooltip>
        <Select
          size="small"
          style={{ width: 180 }}
          placeholder="选择 STB 相册（默认公共分享）"
          allowClear
          showSearch
          loading={isAlbumLoading}
          value={selectedAlbumId}
          onChange={(v) => setSelectedAlbumId(v)}
          options={albumOptions.map((a) => ({ value: a.id, label: a.name }))}
          notFoundContent={isAlbumLoading ? "加载中..." : "暂无相册"}
        />
        <Input
          size="small"
          style={{ width: 160 }}
          placeholder="或自定义相册名"
          value={customAlbumName}
          onChange={(e) => { setCustomAlbumName(e.target.value); if (e.target.value) setSelectedAlbumId(undefined); }}
          disabled={!!selectedAlbumId}
        />
        <Button type="primary" size="small" icon={<DatabaseOutlined />} disabled={!selectedKeys.size || isPushing} loading={isPushing} onClick={() => void pushToStb()}>
          导入 STB 相册
        </Button>
        {pushMsg && <Alert message={pushMsg} type="info" showIcon closable onClose={() => setPushMsg(null)} />}
      </div>
      <div
        ref={ds.containerRef}
        {...ds.handlers}
        style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 12, position: "relative" }}
      >
        <DragSelectOverlay box={ds.box} />
        {images.map((img) => {
          const sourceLabel = img.source;
          const sourceColor = img.cloud ? "green" : img.source === "本地" || img.source === "本地服务" ? "blue" : "default";
          const displayUrl = imgUrlOverrides[img.key] || img.url;
          const originalUrl = img.original || displayUrl;
          const thumbSrc = thumbMediaUrl(displayUrl, "", thumbWidth("list"));
          return (
          <div key={img.key} data-ds-key={img.key} style={{ position: "relative", borderRadius: 6, overflow: "hidden", background: "#1a1a1a" }}>
            <Checkbox checked={selectedKeys.has(img.key)} onChange={() => { anchorKeyRef.current = img.key; toggleImage(img.key); }}
              style={{ position: "absolute", top: 8, left: 8, zIndex: 2 }} />
            {(img.telegram || img.yike) ? (
              <div style={{ position: "absolute", top: 6, right: 6, zIndex: 2, display: "flex", gap: 4 }}>
                {img.telegram ? (
                  <span title="已同步 Telegram" style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 20, height: 20, borderRadius: 4, background: "#229ED9", color: "#fff", fontSize: 12 }}>
                    <SendOutlined />
                  </span>
                ) : null}
                {img.yike && img.assetId ? (
                  <span
                    title="已同步一刻相册 · 点击从一刻取原图"
                    onClick={(e) => {
                      e.stopPropagation();
                      window.open(`/api/media/yike-original?asset_id=${img.assetId}`, "_blank");
                    }}
                    style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 20, height: 20, borderRadius: 4, background: "#1677ff", color: "#fff", fontSize: 12, cursor: "pointer" }}
                  >
                    <PictureOutlined />
                  </span>
                ) : img.yike ? (
                  <span title="已同步一刻相册" style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 20, height: 20, borderRadius: 4, background: "#1677ff", color: "#fff", fontSize: 12 }}>
                    <PictureOutlined />
                  </span>
                ) : null}
              </div>
            ) : null}
            <img
              key={thumbSrc}
              src={thumbSrc}
              alt={img.title}
              referrerPolicy="no-referrer"
              decoding="async"
              onLoad={(e) => {
                (e.currentTarget as HTMLImageElement).style.opacity = "1";
                markImageLoaded(img.key);
              }}
              onError={(e) => {
                const el = e.currentTarget as HTMLImageElement;
                if (el.dataset.thumbTried !== "1") {
                  el.dataset.thumbTried = "1";
                  el.src = displayUrl;
                  return;
                }
                el.style.opacity = "0.35";
                markImageFailed(img.key);
                void refreshBrokenImage(img);
              }}
              style={{ width: "100%", aspectRatio: "1/1", objectFit: "cover", display: "block", cursor: "pointer" }}
              onClick={(e) => {
                if (ds.consumeDragged()) return;
                if (e.shiftKey) {
                  const all = images.map((i) => i.key);
                  const range = rangeKeys(all, anchorKeyRef.current, img.key);
                  setSelectedKeys((s) => { const n = new Set(s); for (const k of range) n.add(k); return n; });
                  anchorKeyRef.current = img.key;
                  return;
                }
                anchorKeyRef.current = img.key;
                toggleImage(img.key);
              }}
              onDoubleClick={() => window.open(originalUrl, "_blank")}
              title="点击选中；Shift+点击区间选；按住拖动可框选；双击查看原图"
            />
            {refreshingKeys.has(img.key) ? (
              <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", background: "rgba(0,0,0,.35)" }}>解析中…</div>
            ) : null}
            {failedKeys.has(img.key) && !refreshingKeys.has(img.key) ? (
              <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontSize: 12, background: "rgba(0,0,0,.45)", pointerEvents: "none" }}>加载失败</div>
            ) : null}
            <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, padding: "4px 8px", background: "linear-gradient(transparent, rgba(0,0,0,.8))", display: "flex", alignItems: "center", gap: 6 }}>
              <Text ellipsis style={{ color: "#fff", fontSize: 12, flex: 1 }}>{img.title}</Text>
              <Tag style={{ margin: 0, fontSize: 10, lineHeight: "14px", padding: "0 4px" }} color={sourceColor}>{sourceLabel}</Tag>
              {img.assetId ? (
                <Popconfirm
                  title="移入回收站？"
                  description="图片资产将进入回收站，可在回收站恢复或彻底删除。"
                  okText="移入"
                  cancelText="取消"
                  onConfirm={() => void deleteImage(img)}
                >
                  <DeleteOutlined
                    title="删除"
                    style={{ color: "#fff", fontSize: 12, cursor: "pointer", opacity: deletingAssetId === img.assetId ? 0.3 : 0.85 }}
                  />
                </Popconfirm>
              ) : null}
            </div>
          </div>
          );
        })}
      </div>
    </div>
  );
}

function VideoGalleryView({ notes, onAssetsMutated }: { notes: SavedNote[]; onAssetsMutated?: (changes: AssetMutation[]) => void }) {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [isWorking, setIsWorking] = useState(false);
  const [tgBusy, setTgBusy] = useState<"server" | "direct" | null>(null);
  const [workMsg, setWorkMsg] = useState<string | null>(null);
  const [coverFailures, setCoverFailures] = useState<Record<string, number>>({});
  const anchorKeyRef = useRef<string | null>(null);
  const ds = useDragSelect((keys, additive) => {
    setSelectedKeys((s) => {
      const n = additive ? new Set(s) : new Set<string>();
      for (const k of keys) n.add(k);
      return n;
    });
  });
  const videos: { key: string; url: string; noteId: number; title: string; assetId?: number; cloud: boolean; cover: string; platform: string }[] = [];
  for (const note of notes) {
    const assets = note.assets?.filter((a) => a.asset_type === "video") || [];
    for (const a of assets) {
      if (a.url) {
        videos.push({
          key: `${note.id}|${a.id}`,
          url: a.url,
          noteId: note.id,
          title: note.title || "未命名",
          assetId: a.id,
          cloud: !!a.cloud_marked,
          cover: getSavedNoteCoverUrl(note),
          platform: note.platform,
        });
      }
    }
  }
  const toggleVideo = (key: string) =>
    setSelectedKeys((s) => {
      const n = new Set(s);
      if (n.has(key)) n.delete(key);
      else n.add(key);
      return n;
    });
  const handleVideoClick = (key: string, event: ReactMouseEvent) => {
    if (ds.consumeDragged()) return;
    if (event.shiftKey) {
      const all = videos.map((x) => x.key);
      const range = rangeKeys(all, anchorKeyRef.current, key);
      setSelectedKeys((s) => { const n = new Set(s); for (const k of range) n.add(k); return n; });
      anchorKeyRef.current = key;
      return;
    }
    anchorKeyRef.current = key;
    toggleVideo(key);
  };
  const selectAll = () => setSelectedKeys(new Set(videos.map((v) => v.key)));
  const clearSel = () => setSelectedKeys(new Set());
  const targets = () => videos.filter((v) => selectedKeys.has(v.key) && v.assetId);
  const exportLinks = (format: "txt" | "csv") => {
    const picked = selectedKeys.size ? videos.filter((v) => selectedKeys.has(v.key)) : videos;
    if (!picked.length) return;
    let content: string;
    let mime: string;
    let ext: string;
    if (format === "csv") {
      const esc = (s: string) => '"' + s.replace(/"/g, '""') + '"';
      content = "url,note_id,title\n" + picked.map((v) => [esc(v.url), String(v.noteId), esc(v.title)].join(",")).join("\n");
      mime = "text/csv;charset=utf-8";
      ext = "csv";
    } else {
      content = picked.map((v) => v.url).join("\n");
      mime = "text/plain;charset=utf-8";
      ext = "txt";
    }
    const bom = format === "csv" ? "\ufeff" : "";
    const blob = new Blob([bom + content], { type: mime });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "xhs-video-links-" + Date.now() + "." + ext;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const deleteVideos = async (items: { noteId: number; assetId?: number }[]) => {
    const targets = items.filter((v) => v.assetId);
    if (!targets.length) return;
    setIsWorking(true);
    setWorkMsg(null);
    try {
      const assetIds = targets.map((v) => v.assetId as number);
      const noteByAsset = new Map(targets.map((v) => [v.assetId as number, v.noteId]));
      const r = await batchDeleteNoteAssets(assetIds);
      const trashed = new Set(r.trashed_note_ids || []);
      const changes: AssetMutation[] = assetIds.map((id) => ({
        noteId: noteByAsset.get(id) as number,
        assetId: id,
        removed: true,
        noteTrashed: trashed.has(noteByAsset.get(id) as number),
      }));
      setWorkMsg(`已移入回收站：成功 ${r.deleted ?? assetIds.length}，失败 0`);
      setSelectedKeys(new Set());
      if (changes.length) onAssetsMutated?.(changes);
    } catch (e) {
      setWorkMsg(`删除失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setIsWorking(false);
    }
  };
  const cloudSelected = async () => {
    const t = targets();
    if (!t.length) { message.info("请先勾选视频（需有资产记录）"); return; }
    setIsWorking(true);
    setWorkMsg(null);
    try {
      const r = await cloudMarkAssets({ asset_ids: t.map((v) => v.assetId!) });
      setWorkMsg(r.submitted ? `已提交云存储 ${r.pending} 个视频（已云存自动跳过）` : (r.reason || "无待云存视频"));
    } catch (e) {
      setWorkMsg(`云存失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setIsWorking(false);
    }
  };
  const syncTelegram = async (delivery: "server" | "direct") => {
    const picked = targets();
    if (!picked.length) { message.info("请先勾选视频（需有资产记录）"); return; }
    const noteIds = Array.from(new Set(picked.map((v) => v.noteId)));
    setTgBusy(delivery);
    setWorkMsg(null);
    try {
      const r = await runTelegramVideoSync({ note_ids: noteIds, delivery });
      const mode = delivery === "direct" ? "Telegram 直传" : "下载到服务器后上传";
      setWorkMsg(`${mode}：批次 #${r.batch_id}，待同步视频 ${r.queued} 个`);
    } catch (e) {
      setWorkMsg(`Telegram 同步失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setTgBusy(null);
    }
  };
  if (!videos.length) return <Empty description="暂无视频素材" />;
  const pickedCount = targets().length;
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
        <Text type="secondary">共 {videos.length} 个视频（来自 {notes.length} 篇笔记）</Text>
        <Text type="secondary">已选 {selectedKeys.size} 个</Text>
        <Text type="secondary" style={{ fontSize: 12 }}>Shift+点击区间选 · 按住拖动框选</Text>
        <Button size="small" onClick={selectAll}>全选</Button>
        <Button size="small" onClick={clearSel}>清空</Button>
        <Button size="small" onClick={() => exportLinks("txt")}>导出直链 TXT</Button>
        <Button size="small" onClick={() => exportLinks("csv")}>导出直链 CSV</Button>
        <Button size="small" icon={<CloudUploadOutlined />} loading={isWorking} disabled={!pickedCount} onClick={() => void cloudSelected()}>
          云存所选
        </Button>
        <Button size="small" loading={tgBusy === "server"} disabled={!pickedCount || !!tgBusy} onClick={() => void syncTelegram("server")}>
          TG 服务器上传
        </Button>
        <Button size="small" loading={tgBusy === "direct"} disabled={!pickedCount || !!tgBusy} onClick={() => void syncTelegram("direct")}>
          TG 直传
        </Button>
        <Popconfirm
          title={`移入回收站 ${pickedCount} 个视频？`}
          description="视频资产将进入回收站，可在回收站恢复或彻底删除。"
          okText="移入"
          cancelText="取消"
          onConfirm={() => void deleteVideos(targets())}
        >
          <Button size="small" danger loading={isWorking} disabled={!pickedCount}>删除所选</Button>
        </Popconfirm>
        {workMsg && <Alert message={workMsg} type="info" showIcon closable onClose={() => setWorkMsg(null)} />}
      </div>
      <div
        ref={ds.containerRef}
        {...ds.handlers}
        style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 12, position: "relative" }}
      >
        <DragSelectOverlay box={ds.box} />
        {videos.map((v) => {
          const coverWidth = thumbWidth("cover");
          const imageCover = v.cover && !looksLikeVideoUrl(v.cover)
            ? thumbMediaUrl(v.cover, v.platform, coverWidth)
            : "";
          // 回退顺序：笔记封面 → 服务端抽帧 → 占位；failures 即当前候选下标。
          const coverCandidates = [imageCover, videoThumbMediaUrl(v.url, coverWidth)].filter(Boolean);
          const coverSrc = coverCandidates[coverFailures[v.key] ?? 0] ?? "";
          return (
            <div key={v.key} data-ds-key={v.key} style={{ position: "relative", borderRadius: 6, overflow: "hidden", background: "#1a1a1a" }}>
              <Checkbox
                checked={selectedKeys.has(v.key)}
                onChange={() => { anchorKeyRef.current = v.key; toggleVideo(v.key); }}
                style={{ position: "absolute", top: 8, left: 8, zIndex: 2 }}
              />
              {coverSrc ? (
                <>
                  <img
                    src={coverSrc}
                    alt={v.title}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    draggable={false}
                    style={{ width: "100%", aspectRatio: "16/9", objectFit: "cover", display: "block", userSelect: "none" }}
                    title="点击选中；Shift+点击区间选；按住拖动可框选"
                    onClick={(e) => handleVideoClick(v.key, e)}
                    onError={() => setCoverFailures((s) => ({ ...s, [v.key]: (s[v.key] ?? 0) + 1 }))}
                  />
                  <div style={{ position: "absolute", top: "50%", left: "50%", transform: "translate(-50%, -50%)", color: "rgba(255,255,255,.9)", fontSize: 32, pointerEvents: "none" }}>
                    <PlayCircleOutlined />
                  </div>
                </>
              ) : (
                <div
                  title="点击选中；Shift+点击区间选；按住拖动可框选"
                  onClick={(e) => handleVideoClick(v.key, e)}
                  style={{ width: "100%", aspectRatio: "16/9", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4, color: "rgba(255,255,255,.45)", fontSize: 28, cursor: "pointer" }}
                >
                  <PlayCircleOutlined />
                  <span style={{ fontSize: 12 }}>暂无封面</span>
                </div>
              )}
              <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, padding: "4px 8px", background: "linear-gradient(transparent, rgba(0,0,0,.8))", display: "flex", alignItems: "center", gap: 6 }}>
                <Text ellipsis style={{ color: "#fff", fontSize: 12, flex: 1 }}>{v.title}</Text>
                {v.cloud && <Tag style={{ margin: 0, fontSize: 10, lineHeight: "14px", padding: "0 4px" }} color="green">云存</Tag>}
                {v.assetId ? (
                  <Popconfirm
                    title="移入回收站？"
                    description="视频资产将进入回收站，可在回收站恢复或彻底删除。"
                    okText="移入"
                    cancelText="取消"
                    onConfirm={() => void deleteVideos([v])}
                  >
                    <DeleteOutlined title="删除" style={{ color: "#fff", fontSize: 12, cursor: "pointer", opacity: 0.85 }} />
                  </Popconfirm>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function XhsLibraryPage({ platform = "xhs" }: { platform?: string }) {
  const navigate = useNavigate();
  const auth = useAuth();
  const isXhs = platform === "xhs";
  const isAdmin = (auth.user?.role || "") === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const authorFilter = searchParams.get("author") || "";
  const [filterUserId, setFilterUserId] = useState<number | undefined>(undefined);
  const [filterUsername, setFilterUsername] = useState<string>("");
  const [isUsersDrawerOpen, setIsUsersDrawerOpen] = useState(false);
  const [libraryUsers, setLibraryUsers] = useState<AdminUserSummary[]>([]);
  const [isUsersLoading, setIsUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState<string | null>(null);
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNote, setSelectedNote] = useState<SavedNote | null>(null);
  const [selectedAssets, setSelectedAssets] = useState<NoteAsset[]>([]);
  const [isDetailOpen, setIsDetailOpen] = useState(false);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailActionMessage, setDetailActionMessage] = useState<string | null>(null);
  const [isCreatingDraft, setIsCreatingDraft] = useState(false);
  const [availableTags, setAvailableTags] = useState<TagType[]>([]);
  const [newTagName, setNewTagName] = useState("");
  const [tagActionMessage, setTagActionMessage] = useState<string | null>(null);
  const [isCommentsOpen, setIsCommentsOpen] = useState(false);
  const [comments, setComments] = useState<NoteComment[]>([]);
  const [commentsTotal, setCommentsTotal] = useState(0);
  const [commentsPage, setCommentsPage] = useState(1);
  const [isCommentsLoading, setIsCommentsLoading] = useState(false);
  const [commentsError, setCommentsError] = useState<string | null>(null);
  const [keywordFilter, setKeywordFilter] = useState("");
  const [selectedTagFilter, setSelectedTagFilter] = useState("");
  const [hasAssetsFilter, setHasAssetsFilter] = useState(false);
  const [hasCommentsFilter, setHasCommentsFilter] = useState(false);
  const [cloudMarkedFilter, setCloudMarkedFilter] = useState<string | undefined>(undefined);
  const [stbPushedFilter, setStbPushedFilter] = useState<string | undefined>(undefined);
  const [orderFilter, setOrderFilter] = useState<"newest" | "oldest">("newest");
  const [viewMode, setViewMode] = useState<string>("card");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(24);
  const [selectedNoteIds, setSelectedNoteIds] = useState<number[]>([]);
  const [batchAlbumId, setBatchAlbumId] = useState<string | undefined>(undefined);
  const [batchAlbumName, setBatchAlbumName] = useState("");
  const [batchAlbumOptions, setBatchAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [isBatchTransferring, setIsBatchTransferring] = useState(false);
  const [batchTagId, setBatchTagId] = useState<string>("");
  const [batchActionMessage, setBatchActionMessage] = useState<string | null>(null);
  const [isBatchWorking, setIsBatchWorking] = useState(false);
  const [latestExport, setLatestExport] = useState<NotesExportResponse | null>(null);
  const [selectedPreviewAsset, setSelectedPreviewAsset] = useState<NoteAsset | null>(null);
  const [isVaultOpen, setIsVaultOpen] = useState(false);

  const selectedNoteIdSet = new Set(selectedNoteIds);

  async function loadNotes(override?: { q?: string; tag_id?: number; has_assets?: boolean; has_comments?: boolean; cloud_marked?: boolean; stb_pushed?: boolean; order?: "newest" | "oldest"; page?: number; page_size?: number; resetFilters?: boolean; user_id?: number }) {
    setIsLoading(true); setError(null);
    const nextUserId = override && "user_id" in override ? override.user_id : filterUserId;
    const base = override?.resetFilters
      ? {
          q: undefined,
          tag_id: undefined,
          has_assets: undefined,
          has_comments: undefined,
          cloud_marked: undefined,
          stb_pushed: undefined,
          order: "newest" as const,
          user_id: undefined,
        }
      : {
          q: keywordFilter.trim() || authorFilter || undefined,
          tag_id: selectedTagFilter ? Number(selectedTagFilter) : undefined,
          has_assets: hasAssetsFilter || undefined,
          has_comments: hasCommentsFilter || undefined,
          cloud_marked: cloudMarkedFilter === "1" ? true : cloudMarkedFilter === "0" ? false : undefined,
          stb_pushed: stbPushedFilter === "1" ? true : stbPushedFilter === "0" ? false : undefined,
          order: override?.order ?? orderFilter,
          user_id: nextUserId,
        };
    const reqPage = override?.page ?? page;
    const reqSize = override?.page_size ?? pageSize;
    try {
      const r = await fetchSavedNotes({ platform, ...base, page: reqPage, page_size: reqSize });
      setNotes(r.items); setTotal(r.total);
      const ids = new Set(r.items.map((n) => n.id));
      setSelectedNoteIds((c) => c.filter((id) => ids.has(id)));
    } catch { setError("内容库加载失败。"); } finally { setIsLoading(false); }
  }

  useEffect(() => { void loadNotes({ page: 1, page_size: pageSize }); void loadTags(); void loadAlbums(); }, [authorFilter, pageSize, orderFilter]);

  const focusNoteId = Number(searchParams.get("note_id") || 0);
  const noteFocusHandled = useRef(false);
  useEffect(() => {
    if (noteFocusHandled.current || !focusNoteId || Number.isNaN(focusNoteId)) return;
    if (isLoading) return;
    noteFocusHandled.current = true;
    const found = notes.find((n) => n.id === focusNoteId);
    if (found) { void openDetail(found); return; }
    void fetchSavedNote(focusNoteId, true).then((d) => openDetail(d)).catch(() => { /* 笔记可能不存在或已删 */ });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notes, isLoading, focusNoteId]);

  async function loadAlbums() {
    try {
      const list = await fetchStbAlbums();
      const albums = list || [];
      setBatchAlbumOptions(albums);
      const pub = albums.find((a) => (a.name || "").trim() === "公共分享");
      if (pub) setBatchAlbumId((cur) => cur ?? pub.id);
    } catch {
      setBatchAlbumOptions([]);
    }
  }

  async function cloudMarkSelectedNotes() {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    setIsBatchWorking(true); setBatchActionMessage(null);
    try {
      const r = await cloudMarkAssets({ note_ids: selectedNoteIds });
      setBatchActionMessage(r.submitted ? `已提交云存储 ${r.pending} 个素材` : (r.reason || "无待云存素材"));
      void loadNotes();
    } catch (e) {
      setBatchActionMessage(`云存储失败：${e instanceof Error ? e.message : String(e)}`);
    } finally { setIsBatchWorking(false); }
  }

  async function browserTransferSelectedNotes() {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    setIsBatchTransferring(true); setBatchActionMessage(null);
    try {
      setBatchActionMessage(await browserTransferNoteIds(selectedNoteIds));
      void loadNotes();
    } catch (e) {
      setBatchActionMessage(`浏览器转存失败：${e instanceof Error ? e.message : String(e)}`);
    } finally { setIsBatchTransferring(false); }
  }

  async function pushSelectedNotesToStb() {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    const picked = batchAlbumOptions.find((a) => a.id === batchAlbumId);
    const albumLabel = picked ? picked.name : batchAlbumName.trim() || "公共分享";
    setIsBatchWorking(true); setBatchActionMessage(null);
    try {
      const r = await pushNotesToStb({
        note_ids: selectedNoteIds,
        album_id: batchAlbumId || "",
        album_name: albumLabel,
      });
      setBatchActionMessage(formatStbPushMsg(r, albumLabel));
      void loadNotes();
    } catch (e) {
      setBatchActionMessage(`推送失败：${e instanceof Error ? e.message : String(e)}`);
    } finally { setIsBatchWorking(false); }
  }

  function clearFilters() {
    setKeywordFilter(""); setSelectedTagFilter(""); setHasAssetsFilter(false); setHasCommentsFilter(false);
    setCloudMarkedFilter(undefined); setStbPushedFilter(undefined); setOrderFilter("newest");
    setFilterUserId(undefined); setFilterUsername("");
    setPage(1);
    void loadNotes({ resetFilters: true, page: 1, page_size: pageSize, user_id: undefined });
  }

  async function loadLibraryUsers() {
    setIsUsersLoading(true); setUsersError(null);
    try {
      const r = await fetchAdminLibraryUsers();
      setLibraryUsers(r.items);
    } catch {
      setUsersError("分用户信息加载失败，请稍后重试。");
      setLibraryUsers([]);
    } finally { setIsUsersLoading(false); }
  }

  function openUsersDrawer() {
    setIsUsersDrawerOpen(true);
    void loadLibraryUsers();
  }

  function applyUserFilter(row: AdminUserSummary) {
    setFilterUserId(row.id);
    setFilterUsername(row.username);
    setIsUsersDrawerOpen(false);
    setPage(1);
    void loadNotes({ page: 1, page_size: pageSize, user_id: row.id });
  }
  function toggleNoteSelection(id: number) { setSelectedNoteIds((c) => c.includes(id) ? c.filter((i) => i !== id) : [...c, id]); }
  function toggleVisibleSelection() { if (!notes.length) return; const vis = notes.map((n) => n.id); const allSel = vis.every((id) => selectedNoteIdSet.has(id)); setSelectedNoteIds((c) => allSel ? c.filter((id) => !vis.includes(id)) : Array.from(new Set([...c, ...vis]))); }
  function clearSelection() { setSelectedNoteIds([]); setBatchActionMessage(null); }

  async function loadTags() { try { const r = await fetchTags(); setAvailableTags(r.items); } catch { setAvailableTags([]); } }

  async function openDetail(note: SavedNote) {
    setIsDetailOpen(true); setSelectedNote(note); setDetailError(null); setDetailActionMessage(null); setTagActionMessage(null); resetComments(); setIsDetailLoading(true);
    try { const [d, a] = await Promise.all([fetchSavedNote(note.id), fetchSavedNoteAssets(note.id)]); setSelectedNote(d); setSelectedAssets(a.items); }
    catch { setDetailError("笔记详情加载失败。"); } finally { setIsDetailLoading(false); }
  }
  function closeDetail() { setIsDetailOpen(false); setDetailError(null); setDetailActionMessage(null); setTagActionMessage(null); setSelectedAssets([]); resetComments(); }
  function resetComments() { setIsCommentsOpen(false); setComments([]); setCommentsTotal(0); setCommentsPage(1); setIsCommentsLoading(false); setCommentsError(null); }

  async function copySelectedNote() {
    if (!selectedNote) return;
    try { await navigator.clipboard.writeText(`${selectedNote.title}\n\n${selectedNote.content}`.trim()); setDetailActionMessage("已复制标题和正文。"); }
    catch { setDetailActionMessage("复制失败。"); }
  }

  async function createDraft(intent: "rewrite" | "publish") {
    if (!selectedNote) return; setIsCreatingDraft(true); setDetailActionMessage(null);
    try {
      const d = await createDraftFromNote({ platform: "xhs", source_note_id: selectedNote.id, intent });
      setDetailActionMessage(intent === "rewrite" ? `已创建草稿 #${d.id}，正在跳转...` : `已创建草稿 #${d.id}，正在跳转...`);
      setTimeout(() => navigate("/platforms/xhs/drafts"), 600);
    }
    catch { setDetailActionMessage("草稿创建失败。"); } finally { setIsCreatingDraft(false); }
  }

  async function addToDrafts() {
    if (!selectedNote) return; setIsCreatingDraft(true); setDetailActionMessage(null);
    try {
      const d = await createDraftFromNote({ platform: "xhs", source_note_id: selectedNote.id, intent: "rewrite" });
      setDetailActionMessage(`已加入草稿工坊，草稿 #${d.id}。`);
    }
    catch { setDetailActionMessage("加入草稿工坊失败。"); } finally { setIsCreatingDraft(false); }
  }

  async function handleDeleteNote(note: SavedNote) {
    Modal.confirm({
      title: "移入回收站？", content: "笔记与素材将移入回收站，可在回收站恢复；评论与标签关系保留。",
      onOk: async () => {
        try {
          await deleteSavedNote(note.id);
          setNotes((c) => c.filter((n) => n.id !== note.id));
          setSelectedNoteIds((c) => c.filter((id) => id !== note.id));
          setTotal((c) => Math.max(0, c - 1));
          if (selectedNote?.id === note.id) closeDetail();
          setBatchActionMessage("已移入回收站。");
        } catch { setBatchActionMessage("操作失败。"); }
      },
    });
  }

  async function removeAssetFromNote(asset: NoteAsset) {
    if (!selectedNote) return;
    try {
      const r = await deleteNoteAsset(selectedNote.id, asset.id);
      const noteTrashed = (r.notes_deleted || 0) > 0;
      setSelectedAssets((c) => c.filter((x) => x.id !== asset.id));
      setNotes((c) => applyAssetMutations(c, [{ noteId: selectedNote.id, assetId: asset.id, removed: true, noteTrashed }]));
      if (noteTrashed) closeDetail();
      setDetailActionMessage(noteTrashed ? "图片已删光，笔记已移入回收站。" : "该素材已移入回收站，可在回收站恢复或彻底删除。");
    } catch {
      setDetailActionMessage("素材删除失败。");
    }
  }

  function selectedNoteHasTag(tagId: number): boolean { return Boolean(selectedNote?.tags?.some((t) => t.id === tagId)); }
  function replaceNoteInList(u: SavedNote) { setNotes((c) => c.map((n) => n.id === u.id ? u : n)); }
  function replaceNotesInList(us: SavedNote[]) { const m = new Map(us.map((n) => [n.id, n])); setNotes((c) => c.map((n) => m.get(n.id) ?? n)); if (selectedNote) { const u = m.get(selectedNote.id); if (u) setSelectedNote(u); } }

  async function applyBatchTag(mode: "add" | "remove") {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    if (!batchTagId) { setBatchActionMessage("请选择一个标签。"); return; }
    setIsBatchWorking(true); setBatchActionMessage(null);
    try { const r = await batchTagNotes({ note_ids: selectedNoteIds, tag_ids: [Number(batchTagId)], mode }); replaceNotesInList(r.items); setBatchActionMessage(mode === "add" ? `已添加标签 (${r.updated_count})` : `已移除标签 (${r.updated_count})`); }
    catch { setBatchActionMessage("批量标签操作失败。"); } finally { setIsBatchWorking(false); }
  }

  async function createBatchRewriteDrafts() {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    setIsBatchWorking(true); setBatchActionMessage(null);
    try { const r = await batchCreateDraftsFromNotes({ note_ids: selectedNoteIds, intent: "rewrite" }); setBatchActionMessage(`已创建 ${r.created_count} 个改写草稿。`); }
    catch { setBatchActionMessage("批量创建草稿失败。"); } finally { setIsBatchWorking(false); }
  }

  async function exportSelectedNotes(format: "json" | "csv") {
    if (!selectedNoteIds.length) { setBatchActionMessage("请先选择笔记。"); return; }
    setIsBatchWorking(true); setBatchActionMessage(null);
    try { const r = await exportSavedNotes({ note_ids: selectedNoteIds, format }); setLatestExport(r); setBatchActionMessage(`已导出 ${r.exported_count} 条笔记。`); }
    catch { setBatchActionMessage("导出失败。"); } finally { setIsBatchWorking(false); }
  }

  async function batchDeleteNotes() {
    if (!selectedNoteIds.length) return;
    setIsBatchWorking(true); setBatchActionMessage(null);
    try {
      const ids = [...selectedNoteIds];
      const r = await batchDeleteSavedNotes(ids);
      setNotes((c) => c.filter((n) => !ids.includes(n.id)));
      setTotal((c) => Math.max(0, c - ids.length));
      setBatchActionMessage(`已将 ${r.deleted ?? ids.length} 条笔记移入回收站。`);
      setSelectedNoteIds([]);
    } catch { setBatchActionMessage("批量操作失败。"); }
    finally { setIsBatchWorking(false); }
  }

  async function downloadLatestExport() {
    if (!latestExport) return; setIsBatchWorking(true); setBatchActionMessage(null);
    try { await downloadExportFile(latestExport.download_url, latestExport.file_name); setBatchActionMessage(`已下载：${latestExport.file_name}`); }
    catch { setBatchActionMessage("下载失败。"); } finally { setIsBatchWorking(false); }
  }

  async function toggleSelectedTag(tag: TagType) {
    if (!selectedNote) return; setTagActionMessage(null);
    const mode = selectedNoteHasTag(tag.id) ? "remove" : "add";
    try { const r = await batchTagNotes({ note_ids: [selectedNote.id], tag_ids: [tag.id], mode }); const u = r.items[0]; setSelectedNote(u); replaceNoteInList(u); }
    catch { setTagActionMessage("标签更新失败。"); }
  }

  async function createAndAssignTag() {
    if (!selectedNote) return; const name = newTagName.trim(); if (!name) { setTagActionMessage("请输入标签名称。"); return; }
    setTagActionMessage(null);
    try { const c = await createTag({ name, color: "#111111" }); setAvailableTags((t) => [...t, c]); setNewTagName(""); const r = await batchTagNotes({ note_ids: [selectedNote.id], tag_ids: [c.id], mode: "add" }); const u = r.items[0]; setSelectedNote(u); replaceNoteInList(u); }
    catch { setTagActionMessage("标签创建失败。"); }
  }

  async function loadComments(page = 1) {
    if (!selectedNote) return; setIsCommentsLoading(true); setCommentsError(null);
    try { const r = await fetchSavedNoteComments(selectedNote.id, page); setComments((c) => page === 1 ? r.items : [...c, ...r.items]); setCommentsTotal(r.total); setCommentsPage(page); }
    catch { setCommentsError("评论加载失败。"); } finally { setIsCommentsLoading(false); }
  }

  function toggleComments() { const next = !isCommentsOpen; setIsCommentsOpen(next); if (next && selectedNote && comments.length === 0) void loadComments(1); }
  const topLevelComments = comments.filter((c) => !c.parent_comment_id);
  function childComments(pid: string) { return comments.filter((c) => c.parent_comment_id === pid); }

  const tableColumns: ColumnsType<SavedNote> = [
    { title: "标题", dataIndex: "title", ellipsis: true, render: (t: string, n) => <a onClick={() => void openDetail(n)}>{t || "未命名"}</a> },
    { title: "作者", dataIndex: "author_name", width: 120 },
    { title: "笔记 ID", dataIndex: "note_id", width: 140, ellipsis: true },
    { title: "状态", key: "status", width: 120, render: (_, n) => (
      <Space size={4} wrap>
        {n.cloud_marked && <Tag color="green">云存储</Tag>}
        {n.stb_pushed && <Tag color="purple">STB</Tag>}
        {!n.cloud_marked && !n.stb_pushed && <Text type="secondary">-</Text>}
      </Space>
    ) },
    { title: "保存时间", dataIndex: "created_at", width: 160, render: (v: string) => formatSavedTime(v) },
    { title: "标签", key: "tags", width: 180, render: (_, n) => n.tags?.length ? <Space size={4} wrap>{n.tags.map((t) => <Tag key={t.id} color="blue">{t.name}</Tag>)}</Space> : <Text type="secondary">-</Text> },
    { title: "操作", key: "actions", width: 80, render: (_, n) => <Button type="text" danger icon={<DeleteOutlined />} size="small" onClick={(e) => { e.stopPropagation(); void handleDeleteNote(n); }} /> },
  ];

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 24 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>内容库{authorFilter ? ` · ${authorFilter}` : ""}{filterUsername ? ` · 用户:${filterUsername}` : ""}</Title>
          <Text type="secondary">保存的笔记素材，支持标签、筛选、批量操作和导出</Text>
          {(authorFilter || filterUserId) && (
            <div>
              <Button size="small" type="link" style={{ padding: 0 }} onClick={() => { setSearchParams({}); clearFilters(); }}>清除筛选</Button>
            </div>
          )}
        </Col>
        <Col>
          <Space>
            {isAdmin && (
              <Button icon={<TeamOutlined />} onClick={openUsersDrawer}>分用户信息</Button>
            )}
            <Button icon={<LockOutlined />} onClick={() => setIsVaultOpen(true)}>私密库</Button>
            <Button icon={<ReloadOutlined />} onClick={() => void loadNotes()} loading={isLoading}>刷新</Button>
          </Space>
        </Col>
      </Row>

      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}><Card size="small"><Statistic title="已保存笔记" value={total} /></Card></Col>
        <Col span={6}><Card size="small"><Statistic title="当前视图" value={viewMode === "card" ? "卡片" : viewMode === "gallery" ? "图片库" : viewMode === "video-gallery" ? "视频库" : "表格"} /></Card></Col>
        <Col span={6}><Card size="small"><Statistic title="已选择" value={selectedNoteIds.length} suffix="条" /></Card></Col>
        <Col span={6}><Card size="small"><Statistic title="平台" value={platform.toUpperCase()} /></Card></Col>
      </Row>

      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={12} align="middle">
          <Col span={5}><Input placeholder="标题、正文、作者" value={keywordFilter} onChange={(e) => setKeywordFilter(e.target.value)} allowClear /></Col>
          <Col span={4}><Select value={selectedTagFilter || undefined} onChange={(v) => setSelectedTagFilter(v ?? "")} placeholder="全部标签" allowClear style={{ width: "100%" }} options={availableTags.map((t) => ({ value: String(t.id), label: t.name }))} /></Col>
          <Col><Checkbox checked={hasAssetsFilter} onChange={(e) => setHasAssetsFilter(e.target.checked)}>有素材</Checkbox></Col>
          <Col><Checkbox checked={hasCommentsFilter} onChange={(e) => setHasCommentsFilter(e.target.checked)}>有评论</Checkbox></Col>
          <Col>
            <Text type="secondary" style={{ marginRight: 6 }}>云存储</Text>
            <Select
              size="small"
              style={{ width: 90 }}
              allowClear
              placeholder="全部"
              value={cloudMarkedFilter}
              onChange={(v) => setCloudMarkedFilter(v)}
              options={[{ value: "1", label: "是" }, { value: "0", label: "否" }]}
            />
          </Col>
          <Col>
            <Text type="secondary" style={{ marginRight: 6 }}>已推STB</Text>
            <Select
              size="small"
              style={{ width: 90 }}
              allowClear
              placeholder="全部"
              value={stbPushedFilter}
              onChange={(v) => setStbPushedFilter(v)}
              options={[{ value: "1", label: "是" }, { value: "0", label: "否" }]}
            />
          </Col>
          <Col>
            <Text type="secondary" style={{ marginRight: 6 }}>排序</Text>
            <Select
              size="small"
              style={{ width: 100 }}
              value={orderFilter}
              onChange={(v) => setOrderFilter(v as "newest" | "oldest")}
              options={[{ value: "newest", label: "最新在前" }, { value: "oldest", label: "最早在前" }]}
            />
          </Col>
          <Col><Segmented value={viewMode} onChange={(v) => setViewMode(v as string)} options={[{ label: "卡片", value: "card" }, { label: "表格", value: "table" }, { label: "图片库", value: "gallery" }, { label: "视频库", value: "video-gallery" }]} /></Col>
          <Col>
            <Space size={4}>
              <Text type="secondary" style={{ marginRight: 2 }}>每页笔记数</Text>
              <InputNumber
                size="small"
                min={1}
                max={100}
                value={pageSize}
                onChange={(v) => { const n = Math.max(1, Math.min(100, Number(v) || 24)); setPageSize(n); setPage(1); }}
                style={{ width: 72 }}
              />
              <Text type="secondary" style={{ fontSize: 12 }}>篇</Text>
            </Space>
          </Col>
          <Col><Button onClick={clearFilters}>重置</Button></Col>
          <Col><Button type="primary" onClick={() => { setPage(1); void loadNotes({ page: 1, page_size: pageSize }); }} loading={isLoading}>筛选</Button></Col>
        </Row>
      </Card>

      {notes.length > 0 && viewMode !== "gallery" && viewMode !== "video-gallery" && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space wrap>
            <Checkbox checked={notes.length > 0 && notes.every((n) => selectedNoteIdSet.has(n.id))} onChange={toggleVisibleSelection}>选择当前页</Checkbox>
            <Text strong>{selectedNoteIds.length} 条已选</Text>
            {isXhs && (
              <Button icon={<CheckSquareOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} onClick={createBatchRewriteDrafts} size="small">批量加入草稿工坊</Button>
            )}
            <Tooltip title="云存储所选：服务端直传 R2——服务器已有本地文件的素材直接上传云存储；服务端取不到文件时改用浏览器转存。">
              <Button type="primary" ghost icon={<CloudUploadOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} onClick={() => void cloudMarkSelectedNotes()} size="small">云存储所选</Button>
            </Tooltip>
            <Tooltip title="浏览器转存所选：用你的浏览器代抓源图再入库转存 R2——解决源图 403/签名过期、服务端拉不到的问题。">
              <Button icon={<ImportOutlined />} disabled={isBatchTransferring || !selectedNoteIds.length} loading={isBatchTransferring} onClick={() => void browserTransferSelectedNotes()} size="small">浏览器转存所选</Button>
            </Tooltip>
            <Select
              size="small"
              style={{ width: 160 }}
              placeholder="STB 相册（默认公共分享）"
              allowClear
              showSearch
              value={batchAlbumId}
              onChange={(v) => setBatchAlbumId(v)}
              options={batchAlbumOptions.map((a) => ({ value: a.id, label: a.name }))}
            />
            <Input
              size="small"
              style={{ width: 140 }}
              placeholder="或自定义相册名"
              value={batchAlbumName}
              onChange={(e) => { setBatchAlbumName(e.target.value); if (e.target.value) setBatchAlbumId(undefined); }}
              disabled={!!batchAlbumId}
            />
            <Button icon={<DatabaseOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} onClick={() => void pushSelectedNotesToStb()} size="small">推送 STB 所选</Button>
            <Button type="primary" icon={<DownloadOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} onClick={() => exportSelectedNotes("json")} size="small">JSON</Button>
            <Button icon={<DownloadOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} onClick={() => exportSelectedNotes("csv")} size="small">CSV</Button>
            {latestExport && <Button icon={<DownloadOutlined />} disabled={isBatchWorking} onClick={downloadLatestExport} size="small">下载</Button>}
            <Popconfirm title={`确定将选中的 ${selectedNoteIds.length} 条笔记移入回收站？`} onConfirm={batchDeleteNotes}>
              <Button danger icon={<DeleteOutlined />} disabled={isBatchWorking || !selectedNoteIds.length} size="small">批量移入回收站</Button>
            </Popconfirm>
            <Button disabled={!selectedNoteIds.length} onClick={clearSelection} size="small">清空选择</Button>
          </Space>
          {batchActionMessage && <Alert message={batchActionMessage} type="info" showIcon style={{ marginTop: 8 }} closable onClose={() => setBatchActionMessage(null)} />}
        </Card>
      )}

      {error && <Alert message={error} type="error" showIcon style={{ marginBottom: 16 }} />}

      {isLoading ? <Spin size="large" style={{ display: "block", textAlign: "center", margin: "48px 0" }} /> : notes.length === 0 ? (
        <Empty description="内容库还是空的"><Link to={isXhs ? "/platforms/xhs/discovery" : platform === "ins" ? "/platforms/ins/crawl" : "/platforms/douyin/search"}><Button type="primary" icon={<BookOutlined />}>去发现笔记</Button></Link></Empty>
      ) : viewMode === "gallery" ? (
        <GalleryView notes={notes} onAssetsMutated={(changes) => setNotes((c) => applyAssetMutations(c, changes))} onRefreshed={() => void loadNotes({ page, page_size: pageSize })} />
      ) : viewMode === "video-gallery" ? (
        <VideoGalleryView notes={notes} onAssetsMutated={(changes) => setNotes((c) => applyAssetMutations(c, changes))} />
      ) : viewMode === "table" ? (
        <Card size="small">
          <Table<SavedNote> columns={tableColumns} dataSource={notes} rowKey="id" size="small"
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              pageSizeOptions: [12, 24, 48, 100],
              onChange: (p, ps) => { setPage(p); setPageSize(ps); void loadNotes({ page: p, page_size: ps }); },
            }}
            rowSelection={{ selectedRowKeys: selectedNoteIds, onChange: (keys) => setSelectedNoteIds(keys as number[]) }}
            onRow={(n) => ({ onClick: () => void openDetail(n), style: { cursor: "pointer" } })} />
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {notes.map((note) => {
            const cover = getSavedNoteCoverUrl(note);
            const kind = getRawNoteType(note);
            return (
              <Col xs={12} sm={8} md={6} lg={4} xl={4} key={note.id}>
                <Card hoverable size="small" style={{ overflow: "hidden" }} onClick={() => void openDetail(note)}
                  cover={
                    <div style={{ position: "relative", background: "#262626" }}>
                      <Checkbox checked={selectedNoteIdSet.has(note.id)} onClick={(e) => { e.stopPropagation(); toggleNoteSelection(note.id); }} style={{ position: "absolute", top: 8, left: 8, zIndex: 2 }} />
                      {cover ? <img src={thumbMediaUrl(cover, note.platform, thumbWidth("cover"))} alt={note.title} referrerPolicy="no-referrer" loading="lazy" onError={(e) => { const el = e.currentTarget; if (el.dataset.originTried !== "1") { el.dataset.originTried = "1"; el.src = proxiedMediaUrl(cover, note.platform); } }} style={{ width: "100%", aspectRatio: "1/1", objectFit: "cover", display: "block" }} /> : <div style={{ width: "100%", aspectRatio: "1/1", display: "flex", alignItems: "center", justifyContent: "center", color: "rgba(255,255,255,.2)", fontSize: 28 }}><PictureOutlined /></div>}
                      <Tag color={kind.includes("video") ? "purple" : "blue"} style={{ position: "absolute", top: 8, right: 8 }} icon={kind.includes("video") ? <PlayCircleOutlined /> : <PictureOutlined />}>{kind.includes("video") ? "视频" : "图文"}</Tag>
                    </div>
                  }>
                  <Card.Meta title={<Text ellipsis style={{ fontSize: 13 }}>{note.title || "未命名"}</Text>} description={
                    <>
                      <div>
                        <Text type="secondary" style={{ fontSize: 12 }}>{note.author_name}</Text>
                        {getNotePublishTime(note) ? <Text type="secondary" style={{ fontSize: 11, marginLeft: 6 }}>{getNotePublishTime(note)}</Text> : <Text type="secondary" style={{ fontSize: 11, marginLeft: 6 }}>{formatSavedTime(note.created_at)}</Text>}
                      </div>
                      {(() => {
                        const eng = getNoteEngagement(note);
                        if (!eng.likes && !eng.collects && !eng.comments && !eng.shares) return null;
                        return (
                          <div style={{ marginTop: 4, display: "flex", gap: 8, fontSize: 11, color: "rgba(255,255,255,.45)" }}>
                            {eng.likes > 0 && <span><HeartOutlined /> {eng.likes}</span>}
                            {eng.collects > 0 && <span><StarOutlined /> {eng.collects}</span>}
                            {eng.comments > 0 && <span><MessageOutlined /> {eng.comments}</span>}
                            {eng.shares > 0 && <span><ShareAltOutlined /> {eng.shares}</span>}
                          </div>
                        );
                      })()}
                    </>
                  } />
                  {note.tags?.length ? <div style={{ marginTop: 6 }}>{note.tags.map((t) => <Tag key={t.id} color="blue" style={{ fontSize: 11 }}>{t.name}</Tag>)}</div> : null}
                  {(note.cloud_marked || note.stb_pushed) && (
                    <div style={{ marginTop: 4, display: "flex", gap: 4 }}>
                      {note.cloud_marked && <Tag color="green" style={{ fontSize: 11, margin: 0 }}>云存储</Tag>}
                      {note.stb_pushed && <Tag color="purple" style={{ fontSize: 11, margin: 0 }}>STB</Tag>}
                    </div>
                  )}
                </Card>
              </Col>
            );
          })}
        </Row>
      )}

      {viewMode !== "table" && total > 0 && (
        <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 16 }}>
          <Pagination
            current={page}
            pageSize={pageSize}
            total={total}
            showSizeChanger
            pageSizeOptions={[12, 24, 48, 100]}
            showTotal={(t) => `共 ${t} 条`}
            onChange={(p, ps) => { setPage(p); setPageSize(ps); void loadNotes({ page: p, page_size: ps }); }}
          />
        </div>
      )}

      <Drawer title={selectedNote?.title || "笔记详情"} open={isDetailOpen} onClose={closeDetail} width={640} styles={{ body: { background: "#1a1a1a" } }}>
        {selectedNote && (
          <Spin spinning={isDetailLoading}>
            {detailError && <Alert message={detailError} type="warning" showIcon style={{ marginBottom: 12 }} />}
            {detailActionMessage && <Alert message={detailActionMessage} type="success" showIcon style={{ marginBottom: 12 }} closable onClose={() => setDetailActionMessage(null)} />}

            <Descriptions column={1} size="small" style={{ marginBottom: 16 }}>
              <Descriptions.Item label="作者">{getAuthorProfileUrl(selectedNote) ? <Typography.Link href={getAuthorProfileUrl(selectedNote)} target="_blank" rel="noreferrer">{selectedNote.author_name || "未知"}</Typography.Link> : (selectedNote.author_name || "未知")}</Descriptions.Item>
              <Descriptions.Item label="互动">赞 {getNoteEngagement(selectedNote).likes} · 藏 {getNoteEngagement(selectedNote).collects} · 评 {getNoteEngagement(selectedNote).comments}</Descriptions.Item>
              <Descriptions.Item label="笔记 ID">{selectedNote.note_id}</Descriptions.Item>
              <Descriptions.Item label="状态">
                {selectedNote.cloud_marked || selectedNote.stb_pushed ? (
                  <Space size={4}>
                    {selectedNote.cloud_marked && <Tag color="green">云存储{selectedNote.cloud_marked_at ? ` ${formatSavedTime(selectedNote.cloud_marked_at)}` : ""}</Tag>}
                    {selectedNote.stb_pushed && <Tag color="purple">已推STB{selectedNote.stb_pushed_at ? ` ${formatSavedTime(selectedNote.stb_pushed_at)}` : ""}</Tag>}
                  </Space>
                ) : <Text type="secondary">-</Text>}
              </Descriptions.Item>
              <Descriptions.Item label="保存时间">{formatSavedTime(selectedNote.created_at)}</Descriptions.Item>
              {getNotePublishTime(selectedNote) && <Descriptions.Item label="发布时间">{getNotePublishTime(selectedNote)}</Descriptions.Item>}
              <Descriptions.Item label="作品链接"><Typography.Link href={getNoteUrl(selectedNote)} target="_blank" rel="noreferrer" style={{ fontSize: 12, wordBreak: "break-all" }}>{getNoteUrl(selectedNote)}</Typography.Link></Descriptions.Item>
            </Descriptions>

            {getNoteTags(selectedNote).length > 0 && (
              <div style={{ marginBottom: 12 }}>{getNoteTags(selectedNote).map((t) => <Tag key={t} color="blue">#{t}</Tag>)}</div>
            )}

            <Button type="link" icon={<LinkOutlined />} href={getNoteUrl(selectedNote)} target="_blank" rel="noreferrer" style={{ padding: 0, marginBottom: 16 }}>查看原文</Button>

            <Space wrap style={{ marginBottom: 16 }}>
              <Button icon={<CopyOutlined />} onClick={copySelectedNote} size="small">复制内容</Button>
              {isXhs && (
                <>
                  <Button icon={<FileAddOutlined />} onClick={addToDrafts} loading={isCreatingDraft} size="small">加入草稿工坊</Button>
                  <Button icon={<EditOutlined />} onClick={() => createDraft("rewrite")} loading={isCreatingDraft} size="small">AI 改写</Button>
                </>
              )}
              <Popconfirm title="移入回收站？" onConfirm={() => void handleDeleteNote(selectedNote)}><Button danger icon={<DeleteOutlined />} size="small">移入回收站</Button></Popconfirm>
            </Space>

            {selectedAssets.length > 0 && (
              <div style={{ marginBottom: 16 }}>
                <Text strong style={{ display: "block", marginBottom: 6 }}>
                  素材 ({selectedAssets.length})
                  <Text type="secondary" style={{ fontWeight: "normal", fontSize: 12, marginLeft: 8 }}>
                    悬停单张可单独移入回收站
                  </Text>
                </Text>
                <Image.PreviewGroup>
                  <Space size={8} wrap>
                    {selectedAssets.map((a) => (
                      <div key={a.id} style={{ position: "relative", width: 80, height: 80 }}>
                        {a.asset_type === "video" ? (
                          <div style={{ width: 80, height: 80, background: "#262626", borderRadius: 6, display: "flex", alignItems: "center", justifyContent: "center" }}>
                            <Button type="link" icon={<PlayCircleOutlined />} href={a.url} target="_blank" rel="noreferrer">视频</Button>
                          </div>
                        ) : <Image src={thumbMediaUrl(a.url, selectedNote.platform, 160)} preview={{ src: a.original_url || a.url }} width={80} height={80} style={{ objectFit: "cover", borderRadius: 6 }} referrerPolicy="no-referrer" />}
                        <Popconfirm
                          title="将该素材移入回收站？"
                          description="仅删除这一张（或该视频），笔记其余素材保留。"
                          onConfirm={() => void removeAssetFromNote(a)}
                        >
                          <Button
                            danger
                            size="small"
                            icon={<DeleteOutlined />}
                            style={{ position: "absolute", top: 2, right: 2, width: 20, height: 20, minWidth: 20, padding: 0, opacity: 0.75 }}
                          />
                        </Popconfirm>
                      </div>
                    ))}
                  </Space>
                </Image.PreviewGroup>
              </div>
            )}

            <div style={{ marginBottom: 16 }}>
              <Text strong>正文</Text>
              <Paragraph style={{ marginTop: 4, color: "rgba(255,255,255,.65)", whiteSpace: "pre-wrap" }}>{selectedNote.content || "暂无正文。"}</Paragraph>
            </div>

            <Button onClick={toggleComments} style={{ marginBottom: 8 }}>{isCommentsOpen ? "收起评论" : `查看评论 (${commentsTotal})`}</Button>
            {isCommentsOpen && (
              <Card size="small" style={{ background: "#1f1f1f" }}>
                {commentsError && <Alert message={commentsError} type="error" showIcon style={{ marginBottom: 8 }} />}
                {isCommentsLoading && <Spin size="small" />}
                {topLevelComments.length === 0 && !isCommentsLoading ? <Text type="secondary">暂无评论</Text> : null}
                {topLevelComments.map((c) => (
                  <div key={c.comment_id} style={{ marginBottom: 10, paddingBottom: 8, borderBottom: "1px solid #303030" }}>
                    <Space><Text strong style={{ fontSize: 13 }}>{c.user_name}</Text><Text type="secondary" style={{ fontSize: 11 }}>{c.created_at_remote} · {c.like_count} likes</Text></Space>
                    <div style={{ color: "rgba(255,255,255,.65)", fontSize: 13, marginTop: 2 }}>{c.content}</div>
                    {childComments(c.comment_id).map((r) => (
                      <div key={r.comment_id} style={{ marginLeft: 20, marginTop: 4, paddingLeft: 8, borderLeft: "2px solid #303030" }}>
                        <Space><Text strong style={{ fontSize: 12 }}>{r.user_name}</Text><Text type="secondary" style={{ fontSize: 11 }}>{r.like_count} likes</Text></Space>
                        <div style={{ color: "rgba(255,255,255,.55)", fontSize: 12 }}>{r.content}</div>
                      </div>
                    ))}
                  </div>
                ))}
                {comments.length < commentsTotal && <Button size="small" onClick={() => void loadComments(commentsPage + 1)} loading={isCommentsLoading}>加载更多</Button>}
              </Card>
            )}

            {selectedNote.raw_json && (
              <details style={{ marginTop: 16 }}>
                <summary style={{ cursor: "pointer", color: "rgba(255,255,255,.45)", fontSize: 12 }}>原始 JSON</summary>
                <pre style={{ fontSize: 11, color: "rgba(255,255,255,.5)", background: "#1f1f1f", padding: 8, borderRadius: 6, overflow: "auto", maxHeight: 300 }}>{JSON.stringify(selectedNote.raw_json, null, 2)}</pre>
              </details>
            )}
          </Spin>
        )}
      </Drawer>

      <PrivateVault open={isVaultOpen} onClose={() => setIsVaultOpen(false)} onChanged={() => void loadNotes()} />

      <Drawer
        title="分用户信息"
        width={720}
        open={isUsersDrawerOpen}
        onClose={() => setIsUsersDrawerOpen(false)}
        destroyOnClose
      >
        {usersError && <Alert message={usersError} type="error" showIcon style={{ marginBottom: 12 }} />}
        <Table<AdminUserSummary>
          size="small"
          rowKey="id"
          loading={isUsersLoading}
          dataSource={libraryUsers}
          pagination={false}
          onRow={(row) => ({
            onClick: () => applyUserFilter(row),
            style: { cursor: "pointer" },
          })}
          columns={[
            { title: "ID", dataIndex: "id", width: 70 },
            { title: "用户名", dataIndex: "username" },
            {
              title: "角色",
              dataIndex: "role",
              width: 90,
              render: (role: string) => <Tag color={role === "admin" ? "gold" : "default"}>{role === "admin" ? "管理员" : "用户"}</Tag>,
            },
            { title: "笔记数", dataIndex: "note_count", width: 90 },
            { title: "素材数", dataIndex: "asset_count", width: 90 },
            {
              title: "最近入库",
              dataIndex: "last_note_at",
              width: 170,
              render: (v: string | null) => (v ? formatSavedTime(v) : "-"),
            },
          ]}
        />
        <Text type="secondary" style={{ fontSize: 12 }}>点击行可按该用户过滤内容库列表。</Text>
      </Drawer>
    </div>
  );
}
