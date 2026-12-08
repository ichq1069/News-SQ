import {
  DatabaseOutlined,
  DeleteOutlined,
  ExportOutlined,
  LockOutlined,
  PictureOutlined,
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
import { useCallback, useEffect, useState } from "react";

import { proxiedMediaUrl, thumbMediaUrl, thumbWidth } from "../../lib/media";
import {
  batchDeleteSavedNotes,
  batchPrivateNoteAssets,
  fetchSavedNotes,
  fetchStbAlbums,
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

type ViewMode = "media" | "links";

export function TelegramLibraryPage() {
  const [view, setView] = useState<ViewMode>("media");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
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
        const r = await fetchSavedNotes({
          platform: mode === "media" ? "telegram" : undefined,
          source: mode === "links" ? "telegram_link" : undefined,
          q: keyword || undefined,
          page: p,
          page_size: PAGE_SIZE,
        });
        setNotes(r.items || []);
        setTotal(r.total || 0);
        setSelectedIds(new Set());
      } catch (e) {
        message.error(e instanceof Error ? e.message : "内容库加载失败");
      } finally {
        setLoading(false);
      }
    },
    [page, query, view]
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

  const selectAll = () => setSelectedIds(new Set(notes.map((n) => n.id)));
  const clearSel = () => setSelectedIds(new Set());

  const exportLinks = (format: "txt" | "csv") => {
    const picked = selectedIds.size ? notes.filter((n) => selectedIds.has(n.id)) : notes;
    if (!picked.length) return;
    const rows: { url: string; noteId: number; title: string }[] = [];
    for (const note of picked) {
      for (const url of note.asset_urls || []) {
        if (url) rows.push({ url, noteId: note.id, title: note.title || "" });
      }
    }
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
      content =
        "url,note_id,title" +
        nl +
        rows.map((r) => [esc(r.url), String(r.noteId), esc(r.title)].join(",")).join(nl);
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
    a.download = `telegram-links-${Date.now()}.${ext}`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const deleteSelected = async () => {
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

  const privateSelected = async () => {
    const picked = notes.filter((n) => selectedIds.has(n.id));
    const assetIds = picked.flatMap((n) => (n.assets || []).map((a) => a.id));
    if (!assetIds.length) {
      message.info("选中的内容没有资产记录，无法移入私密库");
      return;
    }
    setPrivating(true);
    try {
      const r = await batchPrivateNoteAssets(assetIds, true);
      message.success(`已移入私密库 ${r.updated} 张`);
      setSelectedIds(new Set());
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "移入私密库失败");
    } finally {
      setPrivating(false);
    }
  };

  const pushToStb = async () => {
    const picked = notes.filter((n) => selectedIds.has(n.id));
    if (!picked.length) return;
    const images = picked
      .map((n) => ({ note_id: n.id, urls: (n.asset_urls || []).filter(Boolean) }))
      .filter((x) => x.urls.length);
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
      setPushMsg(
        result.intermediate
          ? `已加入中间库：${result.queued || 0} 张，将自动补入公共分享相册`
          : `已推送至相册【${albumName}】：新增 ${result.pushed}，跳过 ${result.skipped}，失败 ${result.failed}`
      );
      setSelectedIds(new Set());
      await load();
    } catch (e) {
      setPushMsg(`推送失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setPushing(false);
    }
  };

  const coverOf = (note: SavedNote): { url: string; isVideo: boolean } => {
    const video = note.video_url || note.video_addr || "";
    const images = (note.asset_urls || []).filter((u) => u && !u.match(/\.(mp4|mov|m4v|webm)(\?|$)/i));
    if (video && !images.length) return { url: note.cover_url || video, isVideo: true };
    return { url: note.cover_url || images[0] || "", isVideo: false };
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
          <Button size="small" onClick={selectAll}>
            全选本页
          </Button>
          <Button size="small" onClick={clearSel}>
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
            onConfirm={() => void deleteSelected()}
            disabled={!selectedIds.size}
          >
            <Button
              size="small"
              danger
              icon={<DeleteOutlined />}
              loading={deleting}
              disabled={!selectedIds.size}
            >
              删除所选
            </Button>
          </Popconfirm>
          {view === "media" ? (
            <>
              <Popconfirm
                title={`将选中的 ${selectedIds.size} 条移入私密库？`}
                description="移入后不在内容库显示，可在「私密库」查看"
                onConfirm={() => void privateSelected()}
                disabled={!selectedIds.size}
              >
                <Button
                  size="small"
                  icon={<LockOutlined />}
                  loading={privating}
                  disabled={!selectedIds.size}
                >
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
                disabled={!selectedIds.size || pushing}
                loading={pushing}
                onClick={() => void pushToStb()}
              >
                推送 STB 相册
              </Button>
            </>
          ) : null}
          <Text type="secondary">
            共 {total} 条 · 已选 {selectedIds.size} 条
          </Text>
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

      {loading && !notes.length ? (
        <Card loading />
      ) : notes.length === 0 ? (
        <Empty description="暂无内容" />
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))",
            gap: 12,
          }}
        >
          {notes.map((note) => {
            const { url, isVideo } = coverOf(note);
            const checked = selectedIds.has(note.id);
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
                  {isVideo ? (
                    <Tag
                      color="purple"
                      style={{ position: "absolute", top: 6, right: 6, zIndex: 2, margin: 0 }}
                    >
                      视频
                    </Tag>
                  ) : null}
                </div>
                <div style={{ marginTop: 6 }}>
                  <Text
                    ellipsis
                    title={note.title}
                    style={{ fontSize: 12, display: "block" }}
                  >
                    {note.title || note.note_id || `#${note.id}`}
                  </Text>
                  <Space size={4} wrap style={{ marginTop: 4 }}>
                    <Tag
                      color={PLATFORM_TAG_COLORS[note.platform] || "default"}
                      style={{ marginInlineEnd: 0 }}
                    >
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
      )}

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
