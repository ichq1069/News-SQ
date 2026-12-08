import {
  DatabaseOutlined,
  DeleteOutlined,
  ExportOutlined,
  LockOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Empty,
  Input,
  message,
  Pagination,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";

import { proxiedMediaUrl, thumbMediaUrl, thumbWidth, videoThumbMediaUrl } from "../../lib/media";
import {
  batchDeleteNoteAssets,
  batchDeleteSavedNotes,
  batchPrivateNoteAssets,
  fetchSavedNotes,
  fetchStbAlbums,
  formatStbPushMsg,
  pushNotesToStb,
} from "../../lib/api";
import type { SavedNote } from "../../types";

const { Text, Title } = Typography;

const PAGE_SIZE = 24;

const PLATFORM_TAG_COLORS: Record<string, string> = {
  xhs: "red",
  douyin: "geekblue",
  weibo: "orange",
  ins: "magenta",
  x: "default",
  telegram: "blue",
};

const VIDEO_URL_RE = /\.(mp4|mov|m4v|webm)(\?|$)/i;

type ViewMode = "media" | "links";
type MediaTab = "images" | "videos";
type StatusFilter = "all" | "pushed" | "unpushed" | "clouded" | "unclouded";

type AssetItem = {
  key: string;
  url: string;
  noteId: number;
  title: string;
  assetId?: number;
  platform: string;
  cover?: string;
};

export function TelegramLibraryPage() {
  const [view, setView] = useState<ViewMode>("media");
  const [mediaTab, setMediaTab] = useState<MediaTab>("images");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [assetSel, setAssetSel] = useState<Set<string>>(new Set());
  const [videoCoverFailures, setVideoCoverFailures] = useState<Record<string, number>>({});
  const [deleting, setDeleting] = useState(false);
  const [privating, setPrivating] = useState(false);
  const [pushing, setPushing] = useState(false);
  const [pushMsg, setPushMsg] = useState<string | null>(null);
  const [albumOptions, setAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [albumLoading, setAlbumLoading] = useState(false);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string | undefined>(undefined);
  const [customAlbumName, setCustomAlbumName] = useState("");

  const load = useCallback(
    async (p = page, keyword = query, mode = view) => {
      setLoading(true);
      try {
        const statusParams =
          statusFilter === "pushed"
            ? { stb_pushed: true }
            : statusFilter === "unpushed"
              ? { stb_pushed: false }
              : statusFilter === "clouded"
                ? { cloud_marked: true }
                : statusFilter === "unclouded"
                  ? { cloud_marked: false }
                  : {};
        const r = await fetchSavedNotes({
          platform: mode === "media" ? "telegram" : undefined,
          source: mode === "links" ? "telegram_link" : undefined,
          q: keyword || undefined,
          ...statusParams,
          page: p,
          page_size: PAGE_SIZE,
        });
        setNotes(r.items || []);
        setTotal(r.total || 0);
        setSelectedIds(new Set());
        setAssetSel(new Set());
        setVideoCoverFailures({});
      } catch (e) {
        message.error(e instanceof Error ? e.message : "内容库加载失败");
      } finally {
        setLoading(false);
      }
    },
    [page, query, view, statusFilter]
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (view !== "media") return;
    let alive = true;
    setAlbumLoading(true);
    fetchStbAlbums()
      .then((list) => {
        if (alive) setAlbumOptions(list || []);
      })
      .catch(() => undefined)
      .finally(() => {
        if (alive) setAlbumLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [view]);

  const { imageItems, videoItems } = useMemo(() => {
    const imageItems: AssetItem[] = [];
    const videoItems: AssetItem[] = [];
    for (const note of notes) {
      const title = note.title || note.note_id || `#${note.id}`;
      const assets = note.assets || [];
      const imgAssets = assets.filter((a) => a.asset_type !== "video" && a.url);
      const vidAssets = assets.filter((a) => a.asset_type === "video" && a.url);
      if (assets.length) {
        for (const a of imgAssets) {
          imageItems.push({ key: `${note.id}|${a.id}`, url: a.url, noteId: note.id, title, assetId: a.id, platform: note.platform });
        }
        for (const a of vidAssets) {
          const cover = note.cover_url && !VIDEO_URL_RE.test(note.cover_url) ? note.cover_url : imgAssets[0]?.url || "";
          videoItems.push({ key: `${note.id}|${a.id}`, url: a.url, noteId: note.id, title, assetId: a.id, platform: note.platform, cover });
        }
      } else {
        const urls = (note.asset_urls || []).filter(Boolean);
        const videoUrl = note.video_url || note.video_addr || "";
        const cover = note.cover_url && !VIDEO_URL_RE.test(note.cover_url) ? note.cover_url : "";
        for (const url of urls) {
          if (VIDEO_URL_RE.test(url)) {
            videoItems.push({ key: `${note.id}|${url}`, url, noteId: note.id, title, platform: note.platform, cover });
          } else {
            imageItems.push({ key: `${note.id}|${url}`, url, noteId: note.id, title, platform: note.platform });
          }
        }
        if (videoUrl && !urls.includes(videoUrl)) {
          videoItems.push({ key: `${note.id}|${videoUrl}`, url: videoUrl, noteId: note.id, title, platform: note.platform, cover });
        }
      }
    }
    return { imageItems, videoItems };
  }, [notes]);

  const currentItems = mediaTab === "images" ? imageItems : videoItems;

  const switchView = (v: string) => {
    setView(v as ViewMode);
    setPage(1);
  };

  const applySearch = () => {
    setPage(1);
    setQuery(q.trim());
  };

  const toggleSelect = (id: number, checked: boolean) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  const selectAllNotes = () => setSelectedIds(new Set(notes.map((n) => n.id)));
  const clearNoteSel = () => setSelectedIds(new Set());

  const toggleAsset = (key: string) => {
    setAssetSel((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };
  const selectAllAssets = () => setAssetSel(new Set(currentItems.map((i) => i.key)));
  const clearAssetSel = () => setAssetSel(new Set());
  const pickedAssets = () => currentItems.filter((i) => assetSel.has(i.key));

  const exportRows = (rows: { url: string; noteId: number; title: string }[], prefix: string, format: "txt" | "csv") => {
    if (!rows.length) {
      message.warning("所选内容没有可导出的直链");
      return;
    }
    let content: string;
    let mime: string;
    let ext: string;
    if (format === "csv") {
      const esc = (s: string) => '"' + s.replace(/"/g, '""') + '"';
      const nl = "\n";
      content = "url,note_id,title" + nl + rows.map((r) => [esc(r.url), String(r.noteId), esc(r.title)].join(",")).join(nl);
      mime = "text/csv;charset=utf-8";
      ext = "csv";
    } else {
      content = rows.map((r) => r.url).join("\n");
      mime = "text/plain;charset=utf-8";
      ext = "txt";
    }
    const bom = format === "csv" ? "\ufeff" : "";
    const blob = new Blob([bom + content], { type: mime });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${prefix}-${Date.now()}.${ext}`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const exportLinks = (format: "txt" | "csv") => {
    const picked = selectedIds.size ? notes.filter((n) => selectedIds.has(n.id)) : notes;
    const rows: { url: string; noteId: number; title: string }[] = [];
    for (const note of picked) {
      for (const url of note.asset_urls || []) {
        if (url) rows.push({ url, noteId: note.id, title: note.title || "" });
      }
    }
    exportRows(rows, "telegram-links", format);
  };

  const exportAssets = (format: "txt" | "csv") => {
    const picked = assetSel.size ? pickedAssets() : currentItems;
    exportRows(
      picked.map((i) => ({ url: i.url, noteId: i.noteId, title: i.title })),
      `telegram-${mediaTab === "images" ? "images" : "videos"}`,
      format
    );
  };

  const deleteSelectedNotes = async () => {
    if (!selectedIds.size) return;
    setDeleting(true);
    try {
      const r = await batchDeleteSavedNotes([...selectedIds]);
      message.success(`已移入回收站 ${r.deleted} 条`);
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    } finally {
      setDeleting(false);
    }
  };

  const deleteSelectedAssets = async () => {
    const targets = pickedAssets().filter((i) => i.assetId);
    if (!targets.length) {
      message.info("所选素材没有资产记录，无法删除");
      return;
    }
    setDeleting(true);
    try {
      const r = await batchDeleteNoteAssets(targets.map((i) => i.assetId as number));
      message.success(`已移入回收站 ${r.deleted} 个素材`);
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    } finally {
      setDeleting(false);
    }
  };

  const privateSelected = async () => {
    const assetIds = pickedAssets()
      .map((i) => i.assetId)
      .filter((id): id is number => typeof id === "number");
    if (!assetIds.length) {
      message.info("所选素材没有资产记录，无法移入私密库");
      return;
    }
    setPrivating(true);
    try {
      const r = await batchPrivateNoteAssets(assetIds, true);
      message.success(`已移入私密库 ${r.updated} 张`);
      setAssetSel(new Set());
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "移入私密库失败");
    } finally {
      setPrivating(false);
    }
  };

  const pushToStb = async () => {
    const picked = pickedAssets();
    if (!picked.length) return;
    const byNote = new Map<number, { note_id: number; urls: string[] }>();
    for (const item of picked) {
      const entry = byNote.get(item.noteId) || { note_id: item.noteId, urls: [] };
      entry.urls.push(item.url);
      byNote.set(item.noteId, entry);
    }
    const images = [...byNote.values()].filter((x) => x.urls.length);
    if (!images.length) {
      message.warning("所选内容没有可推送的媒体直链");
      return;
    }
    setPushing(true);
    setPushMsg(null);
    try {
      const album = albumOptions.find((a) => a.id === selectedAlbumId);
      const albumName = album ? album.name : customAlbumName.trim() || "公共分享";
      const result = await pushNotesToStb({
        images,
        album_id: selectedAlbumId || "",
        album_name: albumName,
      });
      setPushMsg(formatStbPushMsg(result, albumName));
      setAssetSel(new Set());
      await load();
    } catch (e) {
      setPushMsg(`推送失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setPushing(false);
    }
  };

  const renderToolbar = () => {
    if (view === "links") {
      return (
        <>
          <Button size="small" onClick={selectAllNotes}>
            全选本页
          </Button>
          <Button size="small" onClick={clearNoteSel}>
            清空
          </Button>
          <Button size="small" icon={<ExportOutlined />} onClick={() => exportLinks("txt")}>
            导出直链 TXT
          </Button>
          <Button size="small" icon={<ExportOutlined />} onClick={() => exportLinks("csv")}>
            导出直链 CSV
          </Button>
          <Popconfirm
            title={`确定将选中的 ${selectedIds.size} 条移入回收站？`}
            description="删除后可在回收站恢复"
            onConfirm={() => void deleteSelectedNotes()}
            disabled={!selectedIds.size}
          >
            <Button size="small" danger icon={<DeleteOutlined />} loading={deleting} disabled={!selectedIds.size}>
              删除所选
            </Button>
          </Popconfirm>
          <Text type="secondary">共 {total} 条 · 已选 {selectedIds.size} 条</Text>
        </>
      );
    }
    return (
      <>
        <Button size="small" onClick={selectAllAssets}>
          全选本页
        </Button>
        <Button size="small" onClick={clearAssetSel}>
          清空
        </Button>
        <Button size="small" icon={<ExportOutlined />} onClick={() => exportAssets("txt")}>
          导出直链 TXT
        </Button>
        <Button size="small" icon={<ExportOutlined />} onClick={() => exportAssets("csv")}>
          导出直链 CSV
        </Button>
        <Popconfirm
          title={`将选中的 ${assetSel.size} 个素材移入回收站？`}
          description="删除后可在回收站恢复"
          onConfirm={() => void deleteSelectedAssets()}
          disabled={!assetSel.size}
        >
          <Button size="small" danger icon={<DeleteOutlined />} loading={deleting} disabled={!assetSel.size}>
            删除所选
          </Button>
        </Popconfirm>
        <Popconfirm
          title={`将选中的 ${assetSel.size} 个素材移入私密库？`}
          description="移入后不在内容库显示，可在「私密库」查看"
          onConfirm={() => void privateSelected()}
          disabled={!assetSel.size}
        >
          <Button size="small" icon={<LockOutlined />} loading={privating} disabled={!assetSel.size}>
            移入私密库
          </Button>
        </Popconfirm>
        <Select
          size="small"
          style={{ width: 180 }}
          placeholder="选择 STB 相册（默认公共分享）"
          allowClear
          showSearch
          loading={albumLoading}
          value={selectedAlbumId}
          onChange={(v) => setSelectedAlbumId(v)}
          options={albumOptions.map((a) => ({ value: a.id, label: a.name }))}
          notFoundContent={albumLoading ? "加载中..." : "暂无相册"}
        />
        <Input
          size="small"
          style={{ width: 160 }}
          placeholder="或自定义相册名"
          value={customAlbumName}
          onChange={(e) => {
            setCustomAlbumName(e.target.value);
            if (e.target.value) setSelectedAlbumId(undefined);
          }}
          disabled={!!selectedAlbumId}
        />
        <Button
          type="primary"
          size="small"
          icon={<DatabaseOutlined />}
          disabled={!assetSel.size || pushing}
          loading={pushing}
          onClick={() => void pushToStb()}
        >
          推送 STB 相册
        </Button>
        <Text type="secondary">
          共 {total} 条笔记 · 本页 {currentItems.length} 个{mediaTab === "images" ? "图片" : "视频"} · 已选 {assetSel.size} 个
        </Text>
      </>
    );
  };

  const renderMediaGrid = () => {
    if (loading && !notes.length) return <Card loading />;
    if (!currentItems.length) {
      return <Empty description={mediaTab === "images" ? "暂无图片素材" : "暂无视频素材"} />;
    }
    return (
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))",
          gap: 12,
        }}
      >
        {currentItems.map((item) => {
          const checked = assetSel.has(item.key);
          if (mediaTab === "images") {
            return (
              <div
                key={item.key}
                style={{ position: "relative", borderRadius: 6, overflow: "hidden", background: "#1a1a1a" }}
              >
                <Checkbox
                  style={{ position: "absolute", top: 8, left: 8, zIndex: 2 }}
                  checked={checked}
                  onChange={() => toggleAsset(item.key)}
                />
                <img
                  src={thumbMediaUrl(item.url, item.platform, thumbWidth("list"))}
                  alt={item.title}
                  referrerPolicy="no-referrer"
                  loading="lazy"
                  onError={(e) => {
                    const el = e.currentTarget;
                    if (el.dataset.originTried !== "1") {
                      el.dataset.originTried = "1";
                      el.src = proxiedMediaUrl(item.url, item.platform);
                    }
                  }}
                  style={{
                    width: "100%",
                    aspectRatio: "1/1",
                    objectFit: "cover",
                    display: "block",
                    cursor: "pointer",
                  }}
                  onClick={() => toggleAsset(item.key)}
                  title="点击选中"
                />
                <div
                  style={{
                    position: "absolute",
                    bottom: 0,
                    left: 0,
                    right: 0,
                    padding: "4px 8px",
                    background: "linear-gradient(transparent, rgba(0,0,0,.8))",
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                  }}
                >
                  <Text ellipsis style={{ color: "#fff", fontSize: 12, flex: 1 }}>
                    {item.title}
                  </Text>
                  {item.assetId ? null : (
                    <Tag style={{ margin: 0, fontSize: 10, lineHeight: "14px", padding: "0 4px" }} color="default">
                      无资产
                    </Tag>
                  )}
                </div>
              </div>
            );
          }
          const coverIdx = videoCoverFailures[item.key] ?? 0;
          const imageCover = item.cover ? thumbMediaUrl(item.cover, item.platform, thumbWidth("cover")) : "";
          const coverCandidates = [imageCover, videoThumbMediaUrl(item.url, thumbWidth("cover"))].filter(Boolean);
          const coverSrc = coverCandidates[coverIdx] ?? "";
          return (
            <div
              key={item.key}
              style={{ position: "relative", borderRadius: 6, overflow: "hidden", background: "#1a1a1a" }}
            >
              <Checkbox
                style={{ position: "absolute", top: 8, left: 8, zIndex: 2 }}
                checked={checked}
                onChange={() => toggleAsset(item.key)}
              />
              {coverSrc ? (
                <>
                  <img
                    src={coverSrc}
                    alt={item.title}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    draggable={false}
                    style={{
                      width: "100%",
                      aspectRatio: "16/9",
                      objectFit: "cover",
                      display: "block",
                      userSelect: "none",
                      cursor: "pointer",
                    }}
                    onClick={() => toggleAsset(item.key)}
                    title="点击选中"
                    onError={() =>
                      setVideoCoverFailures((s) => ({ ...s, [item.key]: (s[item.key] ?? 0) + 1 }))
                    }
                  />
                  <div
                    style={{
                      position: "absolute",
                      top: "50%",
                      left: "50%",
                      transform: "translate(-50%, -50%)",
                      color: "rgba(255,255,255,.9)",
                      fontSize: 32,
                      pointerEvents: "none",
                    }}
                  >
                    <PlayCircleOutlined />
                  </div>
                </>
              ) : (
                <div
                  title="点击选中"
                  onClick={() => toggleAsset(item.key)}
                  style={{
                    width: "100%",
                    aspectRatio: "16/9",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 4,
                    color: "rgba(255,255,255,.45)",
                    fontSize: 28,
                    cursor: "pointer",
                  }}
                >
                  <PlayCircleOutlined />
                  <span style={{ fontSize: 12 }}>暂无封面</span>
                </div>
              )}
              <div
                style={{
                  position: "absolute",
                  bottom: 0,
                  left: 0,
                  right: 0,
                  padding: "4px 8px",
                  background: "linear-gradient(transparent, rgba(0,0,0,.8))",
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                <Text ellipsis style={{ color: "#fff", fontSize: 12, flex: 1 }}>
                  {item.title}
                </Text>
                {item.assetId ? null : (
                  <Tag style={{ margin: 0, fontSize: 10, lineHeight: "14px", padding: "0 4px" }} color="default">
                    无资产
                  </Tag>
                )}
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  const renderLinksGrid = () => {
    if (loading && !notes.length) return <Card loading />;
    if (notes.length === 0) return <Empty description="暂无内容" />;
    return (
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))",
          gap: 12,
        }}
      >
        {notes.map((note) => {
          const checked = selectedIds.has(note.id);
          const url = note.cover_url || note.asset_urls?.[0] || "";
          return (
            <Card
              key={note.id}
              size="small"
              styles={{ body: { padding: 8 } }}
              style={{ borderColor: checked ? "#4f8cff" : undefined }}
            >
              <div style={{ position: "relative" }}>
                <Checkbox
                  style={{ position: "absolute", top: 6, left: 6, zIndex: 2 }}
                  checked={checked}
                  onChange={(e) => toggleSelect(note.id, e.target.checked)}
                />
                {url ? (
                  <img
                    src={thumbMediaUrl(url, note.platform, thumbWidth("list"))}
                    alt={note.title || ""}
                    referrerPolicy="no-referrer"
                    loading="lazy"
                    onError={(e) => {
                      const el = e.currentTarget;
                      if (el.dataset.originTried !== "1") {
                        el.dataset.originTried = "1";
                        el.src = proxiedMediaUrl(url, note.platform);
                      }
                    }}
                    style={{
                      width: "100%",
                      aspectRatio: "1/1",
                      objectFit: "cover",
                      display: "block",
                      borderRadius: 6,
                    }}
                  />
                ) : (
                  <div
                    style={{
                      width: "100%",
                      aspectRatio: "1/1",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      color: "rgba(255,255,255,.2)",
                      fontSize: 28,
                      background: "rgba(255,255,255,.04)",
                      borderRadius: 6,
                    }}
                  >
                    <PictureOutlined />
                  </div>
                )}
              </div>
              <div style={{ marginTop: 6 }}>
                <Text ellipsis title={note.title} style={{ fontSize: 12, display: "block" }}>
                  {note.title || note.note_id || `#${note.id}`}
                </Text>
                <Space size={4} wrap style={{ marginTop: 4 }}>
                  <Tag color={PLATFORM_TAG_COLORS[note.platform] || "default"} style={{ marginInlineEnd: 0 }}>
                    {note.platform}
                  </Tag>
                  {(note.asset_urls || []).length ? (
                    <Text type="secondary" style={{ fontSize: 11 }}>
                      {(note.asset_urls || []).length} 媒体
                    </Text>
                  ) : null}
                </Space>
              </div>
            </Card>
          );
        })}
      </div>
    );
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <div>
        <Title level={4} style={{ margin: 0 }}>
          Telegram 内容库
        </Title>
        <Text type="secondary">
          群消息入库的媒体素材与 Telegram 群内链接解析入库的笔记。
        </Text>
      </div>

      <Card size="small">
        <Space wrap size={12}>
          <Segmented
            value={view}
            onChange={switchView}
            options={[
              { label: "群入库媒体", value: "media" },
              { label: "链接解析", value: "links" },
            ]}
          />
          {view === "media" ? (
            <>
              <Segmented
                value={mediaTab}
                onChange={(v) => {
                  setMediaTab(v as MediaTab);
                  setAssetSel(new Set());
                }}
                options={[
                  { label: "图片库", value: "images" },
                  { label: "视频库", value: "videos" },
                ]}
              />
              <Select
                size="small"
                style={{ width: 150 }}
                value={statusFilter}
                onChange={(v) => {
                  setStatusFilter(v as StatusFilter);
                  setPage(1);
                }}
                options={[
                  { value: "all", label: "全部状态" },
                  { value: "pushed", label: "已推送 STB" },
                  { value: "unpushed", label: "未推送 STB" },
                  { value: "clouded", label: "已云存" },
                  { value: "unclouded", label: "未云存" },
                ]}
              />
            </>
          ) : null}
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder="搜索标题 / 作者 / note_id"
            style={{ width: 260 }}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onPressEnter={applySearch}
          />
          <Button icon={<SearchOutlined />} onClick={applySearch}>
            搜索
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>
            刷新
          </Button>
          {renderToolbar()}
        </Space>
        {view === "media" && pushMsg ? (
          <Alert
            message={pushMsg}
            type="info"
            showIcon
            closable
            onClose={() => setPushMsg(null)}
            style={{ marginTop: 8 }}
          />
        ) : null}
      </Card>

      {view === "media" ? renderMediaGrid() : renderLinksGrid()}

      {total > PAGE_SIZE ? (
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <Pagination
            current={page}
            pageSize={PAGE_SIZE}
            total={total}
            showSizeChanger={false}
            showTotal={(t) => `共 ${t} 条`}
            onChange={(p) => {
              setPage(p);
            }}
          />
        </div>
      ) : null}
    </Space>
  );
}
