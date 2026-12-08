import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Button, Card, Checkbox, Empty, Input, message, Modal, Popconfirm, Select, Space, Spin, Table, Tabs, Tag, Typography } from "antd";
import { CloudUploadOutlined, DatabaseOutlined, DeleteOutlined, ExportOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { cloudMarkAssets, batchDeleteNoteAssets, deleteNoteAsset, deleteSavedNote, fetchHubAssets, fetchHubNotes, fetchStbAlbums, pushNotesToStb } from "../../../lib/api";
import { useDragSelect, rangeKeys, DragSelectOverlay } from "../../../hooks/use-drag-select";
import { readPreferredPlatform } from "../../settings/settings-page";
import type { HubAsset, HubNote } from "../../../types";

const { Text, Title } = Typography;

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X (Twitter)",
  telegram: "Telegram",
};

const PLATFORM_COLORS: Record<string, string> = {
  xhs: "red",
  douyin: "geekblue",
  weibo: "orange",
  ins: "magenta",
  x: "default",
  telegram: "cyan",
};

const platformTag = (p: string) => (
  <Tag color={PLATFORM_COLORS[p] ?? "default"}>{PLATFORM_LABELS[p] ?? p}</Tag>
);

const typeOptions = [
  { value: "", label: "全部类型" },
  { value: "image", label: "图片" },
  { value: "video", label: "视频" },
];

const cloudOptions = [
  { value: "", label: "云存不限" },
  { value: "1", label: "已云存" },
  { value: "0", label: "未云存" },
];

const stbOptions = [
  { value: "", label: "推STB不限" },
  { value: "1", label: "已推STB" },
  { value: "0", label: "未推STB" },
];

function isAudioAsset(asset: HubAsset): boolean {
  const src = (asset.url || asset.local_path || "").toLowerCase();
  return src.includes(".mp3") || src.includes(".m4a") || src.includes(".wav") || src.includes("ies-music") || src.includes("/music/");
}

function assetThumb(asset: HubAsset) {
  if (asset.asset_type === "video") {
    const src = asset.url || asset.local_path;
    if (src && isAudioAsset(asset)) {
      return (
        <div
          style={{
            width: "100%",
            aspectRatio: "1",
            background: "#1a1a2e",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            borderRadius: 6,
            color: "#aaa",
            fontSize: 12,
            gap: 4,
          }}
        >
          <span style={{ fontSize: 22 }}>♪</span>
          <span>音频素材</span>
        </div>
      );
    }
    if (src) {
      return (
        <video
          src={src}
          preload="none"
          muted
          style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 6, background: "#1a1a2e", display: "block" }}
        />
      );
    }
    return (
      <div
        style={{
          width: "100%",
          aspectRatio: "1",
          background: "#1a1a2e",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          borderRadius: 6,
          color: "#aaa",
          fontSize: 12,
        }}
      >
        视频
      </div>
    );
  }
  const src = asset.url || asset.local_path;
  return src ? (
    <img
      src={src}
      alt={asset.note_title || `asset-${asset.id}`}
      referrerPolicy="no-referrer"
      loading="lazy"
      decoding="async"
      style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 6, display: "block" }}
    />
  ) : (
    <div style={{ width: "100%", aspectRatio: "1", background: "#f0f0f0", borderRadius: 6 }} />
  );
}

function AssetCollection({
  fixedType,
  platform,
  assetType,
  cloudMarked,
  stbPushed,
  reloadToken = 0,
  onOpen,
}: {
  fixedType?: "video";
  platform: string;
  assetType: string;
  cloudMarked: string;
  stbPushed: string;
  reloadToken?: number;
  onOpen: (a: HubAsset) => void;
}) {
  const [assets, setAssets] = useState<HubAsset[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(24);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [batching, setBatching] = useState(false);
  const [batchMsg, setBatchMsg] = useState<string | null>(null);
  const [albumOptions, setAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string | undefined>(undefined);
  const [customAlbumName, setCustomAlbumName] = useState("");
  const anchorIdRef = useRef<number | null>(null);
  const ds = useDragSelect((keys, additive) => {
    setSelectedIds((s) => {
      const n = additive ? new Set(s) : new Set<number>();
      for (const k of keys) n.add(Number(k));
      return n;
    });
  });

  const load = useCallback(
    async (p: number) => {
      setLoading(true);
      try {
        const r = await fetchHubAssets({
          page: p,
          page_size: pageSize,
          ...(fixedType ? { asset_type: fixedType } : assetType ? { asset_type: assetType } : {}),
          ...(platform ? { platform } : {}),
          ...(cloudMarked ? { cloud_marked: cloudMarked === "1" } : {}),
          ...(stbPushed ? { stb_pushed: stbPushed === "1" } : {}),
        });
        setAssets(r.items);
        setTotal(r.total);
      } finally {
        setLoading(false);
      }
    },
    [pageSize, fixedType, assetType, platform, cloudMarked, stbPushed]
  );

  useEffect(() => {
    setPage(1);
    void load(1);
    setSelectedIds(new Set());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fixedType, platform, assetType, cloudMarked, stbPushed, reloadToken]);

  useEffect(() => {
    void load(page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  useEffect(() => {
    void fetchStbAlbums().then((list) => setAlbumOptions(list || [])).catch(() => setAlbumOptions([]));
  }, []);

  const toggleSelect = (id: number) => {
    setSelectedIds((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  };

  const selectAllPage = () => setSelectedIds(new Set(assets.map((a) => a.id)));
  const clearSel = () => setSelectedIds(new Set());

  const batchDelete = () => {
    if (!selectedIds.size) return;
    Modal.confirm({
      title: `批量移入回收站（${selectedIds.size} 个）？`,
      content: "选中的素材将进入回收站，可在回收站恢复或彻底删除。",
      okText: "移入",
      cancelText: "取消",
      onOk: async () => {
        setBatching(true);
        setBatchMsg(null);
        try {
          const ids = [...selectedIds];
          const r = await batchDeleteNoteAssets(ids);
          setBatchMsg(`批量删除完成：成功 ${r.deleted ?? ids.length}，失败 ${Math.max(0, ids.length - (r.deleted ?? 0))}`);
          setSelectedIds(new Set());
          await load(page);
        } catch (e) {
          message.error(e instanceof Error ? e.message : "批量删除失败");
        } finally {
          setBatching(false);
        }
      },
    });
  };

  const batchCloud = async () => {
    const targets = assets.filter((a) => selectedIds.has(a.id) && !a.cloud_marked);
    if (!targets.length) { message.info("选中素材均已云存或无待云存项"); return; }
    setBatching(true);
    setBatchMsg(null);
    try {
      const r = await cloudMarkAssets({ asset_ids: targets.map((a) => a.id) });
      setBatchMsg(r.submitted ? `已提交云存储 ${r.pending} 个素材（已云存的自动跳过）` : (r.reason || "无待云存素材"));
      await load(page);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "云存失败");
    } finally {
      setBatching(false);
    }
  };

  const batchPush = async () => {
    const picked = albumOptions.find((a) => a.id === selectedAlbumId);
    const albumLabel = picked ? picked.name : customAlbumName.trim();
    if (!albumLabel) { message.info("请选择或填写 STB 相册"); return; }
    const targets = assets.filter((a) => selectedIds.has(a.id) && !a.stb_pushed && (a.url || a.local_path));
    if (!targets.length) { message.info("选中素材均已推送或无可用直链（已推STB自动跳过）"); return; }
    setBatching(true);
    setBatchMsg(null);
    try {
      const byNote = new Map<number, number[]>();
      for (const a of targets) {
        const list = byNote.get(a.note_id) || [];
        list.push(a.id);
        byNote.set(a.note_id, list);
      }
      const r = await pushNotesToStb({
        images: [...byNote].map(([noteId, assetIds]) => ({ note_id: noteId, urls: [], asset_ids: assetIds })),
        album_id: selectedAlbumId || "",
        album_name: albumLabel,
      });
      setBatchMsg(r.intermediate
        ? `已加入中间库：${r.queued || 0} 张，将自动补入公共分享相册`
        : `已推送至相册【${albumLabel}】：新增 ${r.pushed}，跳过 ${r.skipped}，失败 ${r.failed}`);
      setSelectedIds(new Set());
      await load(page);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "推送失败");
    } finally {
      setBatching(false);
    }
  };

  return (
    <div>
      <Space style={{ marginBottom: 12 }} wrap>
        <Text type="secondary">已选 {selectedIds.size} 个</Text>
        <Text type="secondary" style={{ fontSize: 12 }}>Shift+点击区间选 · 按住拖动框选</Text>
        <Button size="small" onClick={selectAllPage} disabled={!assets.length || batching}>全选本页</Button>
        <Button size="small" onClick={clearSel} disabled={!selectedIds.size || batching}>清空</Button>
        <Button size="small" danger icon={<DeleteOutlined />} loading={batching} disabled={!selectedIds.size} onClick={batchDelete}>
          批量删除
        </Button>
        <Button size="small" icon={<CloudUploadOutlined />} loading={batching} disabled={!selectedIds.size} onClick={() => void batchCloud()}>
          批量云存
        </Button>
        <Select
          size="small"
          style={{ width: 160 }}
          placeholder="选择 STB 相册"
          allowClear
          showSearch
          value={selectedAlbumId}
          onChange={(v) => setSelectedAlbumId(v)}
          options={albumOptions.map((a) => ({ value: a.id, label: a.name }))}
          notFoundContent="暂无相册"
        />
        <Input
          size="small"
          style={{ width: 140 }}
          placeholder="或自定义相册名"
          value={customAlbumName}
          onChange={(e) => { setCustomAlbumName(e.target.value); if (e.target.value) setSelectedAlbumId(undefined); }}
          disabled={!!selectedAlbumId}
        />
        <Button
          size="small"
          type="primary"
          icon={<DatabaseOutlined />}
          loading={batching}
          disabled={!selectedIds.size || (!selectedAlbumId && !customAlbumName.trim())}
          onClick={() => void batchPush()}
        >
          批量推STB（跳过已推）
        </Button>
        <Button size="small" icon={<ReloadOutlined />} loading={loading} onClick={() => void load(page)}>
          刷新
        </Button>
        {batchMsg && <Alert message={batchMsg} type="info" showIcon closable onClose={() => setBatchMsg(null)} />}
      </Space>
      {loading && !assets.length ? (
        <div style={{ textAlign: "center", padding: 48 }}><Spin /></div>
      ) : assets.length === 0 ? (
        <Empty description="暂无素材" />
      ) : (
        <div
          ref={ds.containerRef}
          {...ds.handlers}
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 10, position: "relative" }}
        >
          <DragSelectOverlay box={ds.box} />
          {assets.map((a) => (
            <Card
              key={a.id}
              size="small"
              hoverable
              styles={{ body: { padding: 8 } }}
              data-ds-key={String(a.id)}
              onClick={(e) => {
                if (ds.consumeDragged()) return;
                if (e.shiftKey) {
                  const all = assets.map((x) => String(x.id));
                  const range = rangeKeys(all, anchorIdRef.current != null ? String(anchorIdRef.current) : null, String(a.id));
                  setSelectedIds((s) => { const n = new Set(s); for (const k of range) n.add(Number(k)); return n; });
                  anchorIdRef.current = a.id;
                  return;
                }
                anchorIdRef.current = a.id;
                onOpen(a);
              }}
            >
              <div style={{ position: "relative" }}>
                <Checkbox
                  checked={selectedIds.has(a.id)}
                  onClick={(e) => e.stopPropagation()}
                  onChange={() => { anchorIdRef.current = a.id; toggleSelect(a.id); }}
                  style={{ position: "absolute", top: 6, left: 6, zIndex: 2 }}
                />
                {assetThumb(a)}
              </div>
              <div style={{ marginTop: 6 }}>
                <Space size={4} wrap>
                  {platformTag(a.platform)}
                  {a.cloud_marked && <Tag color="green" style={{ margin: 0 }}>云存</Tag>}
                  {a.stb_pushed && <Tag color="blue" style={{ margin: 0 }}>已推</Tag>}
                </Space>
                <Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 4 }} ellipsis={{ tooltip: a.note_title }}>
                  {a.note_title || `#${a.note_id}`}
                </Text>
              </div>
            </Card>
          ))}
        </div>
      )}
      <div style={{ marginTop: 12, textAlign: "right" }}>
        <Button size="small" disabled={page <= 1 || batching} onClick={() => setPage((p) => p - 1)}>上一页</Button>
        <Text style={{ margin: "0 12px", fontSize: 12 }}>
          {page} / {Math.max(1, Math.ceil(total / pageSize))}
        </Text>
        <Button size="small" disabled={page * pageSize >= total || batching} onClick={() => setPage((p) => p + 1)}>下一页</Button>
      </div>
    </div>
  );
}

export function HubPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = searchParams.get("tab");
  const [tab, setTab] = useState<"assets" | "videos" | "notes">(
    initialTab === "videos" || initialTab === "notes" ? initialTab : "assets"
  );

  const [assetPlatform, setAssetPlatform] = useState(() => searchParams.get("platform") ?? readPreferredPlatform());
  const [assetType, setAssetType] = useState(() => searchParams.get("type") ?? "");
  const [cloudMarked, setCloudMarked] = useState(() => searchParams.get("cloud") ?? "");
  const [stbPushed, setStbPushed] = useState(() => searchParams.get("stb") ?? "");

  const [noteQ, setNoteQ] = useState("");
  const [noteSearch, setNoteSearch] = useState("");
  const [notes, setNotes] = useState<HubNote[]>([]);
  const [noteTotal, setNoteTotal] = useState(0);
  const [notePage, setNotePage] = useState(1);
  const [notePageSize] = useState(20);
  const [notesLoading, setNotesLoading] = useState(false);

  const [activeAsset, setActiveAsset] = useState<HubAsset | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [albumOptions, setAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string | undefined>(undefined);
  const [customAlbumName, setCustomAlbumName] = useState("");
  const [isPushing, setIsPushing] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [pushMsg, setPushMsg] = useState<string | null>(null);

  useEffect(() => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      const setOrDelete = (key: string, value: string) => {
        if (value) next.set(key, value);
        else next.delete(key);
      };
      setOrDelete("tab", tab === "assets" ? "" : tab);
      setOrDelete("platform", assetPlatform);
      setOrDelete("type", assetType);
      setOrDelete("cloud", cloudMarked);
      setOrDelete("stb", stbPushed);
      return next;
    }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, assetPlatform, assetType, cloudMarked, stbPushed]);

  const loadNotes = useCallback(
    async (p = notePage) => {
      setNotesLoading(true);
      try {
        const r = await fetchHubNotes({
          page: p,
          page_size: notePageSize,
          ...(assetPlatform ? { platform: assetPlatform } : {}),
          ...(noteSearch ? { q: noteSearch } : {}),
        });
        setNotes(r.items);
        setNoteTotal(r.total);
      } finally {
        setNotesLoading(false);
      }
    },
    [notePage, notePageSize, assetPlatform, noteSearch]
  );

  useEffect(() => {
    void loadNotes();
  }, [loadNotes]);

  useEffect(() => {
    void fetchStbAlbums().then((list) => setAlbumOptions(list || [])).catch(() => setAlbumOptions([]));
  }, []);

  const openNote = (n: HubNote) => {
    navigate(`/platforms/${n.platform}/library?note_id=${n.id}`);
  };

  const openAssetNote = () => {
    if (!activeAsset) return;
    navigate(`/platforms/${activeAsset.platform}/library?note_id=${activeAsset.note_id}&asset_id=${activeAsset.id}`);
    setActiveAsset(null);
  };

  const closeAssetModal = () => {
    setActiveAsset(null);
    setPushMsg(null);
  };

  const removeActiveAsset = async () => {
    if (!activeAsset) return;
    setIsDeleting(true);
    try {
      await deleteNoteAsset(activeAsset.note_id, activeAsset.id);
      message.success("已移入回收站");
      setActiveAsset(null);
      setReloadToken((t) => t + 1);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    } finally {
      setIsDeleting(false);
    }
  };

  const confirmRemoveActiveAsset = () => {
    if (!activeAsset) return;
    Modal.confirm({
      title: "移入回收站？",
      content: "该素材将进入回收站，可在回收站恢复或彻底删除。",
      okText: "移入",
      cancelText: "取消",
      onOk: () => removeActiveAsset(),
    });
  };

  const pushActiveAsset = async () => {
    if (!activeAsset) return;
    const link = activeAsset.url || activeAsset.local_path;
    if (!link) { message.info("该素材没有可用直链，无法推送"); return; }
    const picked = albumOptions.find((a) => a.id === selectedAlbumId);
    const albumLabel = picked ? picked.name : customAlbumName.trim();
    if (!albumLabel) { message.info("请选择或填写 STB 相册"); return; }
    setIsPushing(true);
    setPushMsg(null);
    try {
      const r = await pushNotesToStb({
        images: [{ note_id: activeAsset.note_id, urls: [], asset_ids: [activeAsset.id] }],
        album_id: selectedAlbumId || "",
        album_name: albumLabel,
      });
      setPushMsg(r.intermediate
        ? `已加入中间库：${r.queued || 0} 张，将自动补入公共分享相册`
        : `已推送至相册【${albumLabel || r.album_id}】：新增 ${r.pushed}，跳过 ${r.skipped}，失败 ${r.failed}`);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "推送失败");
    } finally {
      setIsPushing(false);
    }
  };

  const noteColumns = [
    {
      title: "标题",
      dataIndex: "title",
      ellipsis: true,
      render: (t: string, r: HubNote) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => openNote(r)}>
          {t || `#${r.id}`}
        </Button>
      ),
    },
    { title: "平台", dataIndex: "platform", width: 90, render: platformTag },
    { title: "作者", dataIndex: "author_name", width: 140, ellipsis: true, render: (t: string) => t || "-" },
    { title: "来源", dataIndex: "source", width: 110, render: (t: string) => t || "-" },
    { title: "素材数", dataIndex: "asset_count", width: 80 },
    {
      title: "云存",
      dataIndex: "cloud_marked",
      width: 80,
      render: (v: boolean) => (v ? <Tag color="green">已存</Tag> : <Tag>未存</Tag>),
    },
    {
      title: "操作",
      key: "actions",
      width: 110,
      render: (_: unknown, r: HubNote) => (
        <Popconfirm
          title="移入回收站？"
          description="与各模块内容库回收站同步，可恢复或彻底删除。"
          okText="移入"
          cancelText="取消"
          onConfirm={() => {
            void deleteSavedNote(r.id)
              .then(() => {
                message.success("已移入回收站（各模块同步可见）");
                void loadNotes(notePage);
              })
              .catch((e: unknown) => message.error(e instanceof Error ? e.message : "删除失败"));
          }}
        >
          <Button type="link" size="small" danger style={{ padding: 0 }}>移入回收站</Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <Title level={5} style={{ margin: 0 }}>统管平台</Title>
          <Text type="secondary" style={{ fontWeight: "normal", fontSize: 12 }}>
            跨平台汇总小红书、抖音、微博、Instagram 与 X 的媒体素材与笔记；数据源在设置中切换
          </Text>
        </Space>
      }
      extra={
        <Space>
          <Select
            options={[
              { value: "", label: "全部平台" },
              { value: "xhs", label: "小红书" },
              { value: "douyin", label: "抖音" },
              { value: "weibo", label: "微博" },
              { value: "ins", label: "Instagram" },
              { value: "x", label: "X (Twitter)" },
            ]}
            value={assetPlatform}
            style={{ width: 130 }}
            onChange={(v) => setAssetPlatform(v)}
          />
          <Select options={typeOptions} value={assetType} style={{ width: 120 }} onChange={setAssetType} />
          <Select options={cloudOptions} value={cloudMarked} style={{ width: 120 }} onChange={setCloudMarked} />
          <Select options={stbOptions} value={stbPushed} style={{ width: 130 }} onChange={setStbPushed} />
        </Space>
      }
    >
      <Tabs
        activeKey={tab}
        onChange={(k) => setTab(k as "assets" | "videos" | "notes")}
        items={[
          {
            key: "assets",
            label: "媒体汇总",
            children: (
              <AssetCollection
                platform={assetPlatform}
                assetType={assetType}
                cloudMarked={cloudMarked}
                stbPushed={stbPushed}
                reloadToken={reloadToken}
                onOpen={(a) => { setPushMsg(null); setActiveAsset(a); }}
              />
            ),
          },
          {
            key: "videos",
            label: "视频库",
            children: (
              <AssetCollection
                fixedType="video"
                platform={assetPlatform}
                assetType={assetType}
                cloudMarked={cloudMarked}
                stbPushed={stbPushed}
                reloadToken={reloadToken}
                onOpen={(a) => { setPushMsg(null); setActiveAsset(a); }}
              />
            ),
          },
          {
            key: "notes",
            label: `笔记列表（${noteTotal}）`,
            children: (
              <>
                <Space style={{ marginBottom: 12 }}>
                  <Input
                    prefix={<SearchOutlined />}
                    placeholder="标题或作者"
                    value={noteQ}
                    allowClear
                    style={{ width: 220 }}
                    onChange={(e) => setNoteQ(e.target.value)}
                    onPressEnter={() => { setNoteSearch(noteQ); setNotePage(1); }}
                  />
                  <Button icon={<SearchOutlined />} onClick={() => { setNoteSearch(noteQ); setNotePage(1); }}>搜索</Button>
                </Space>
                <Table
                  rowKey="id"
                  size="small"
                  loading={notesLoading}
                  columns={noteColumns}
                  dataSource={notes}
                  pagination={{
                    current: notePage,
                    pageSize: notePageSize,
                    total: noteTotal,
                    showSizeChanger: false,
                    showTotal: (t) => `共 ${t} 条`,
                    onChange: (p) => setNotePage(p),
                  }}
                />
              </>
            ),
          },
        ]}
      />
      <Modal
        open={!!activeAsset}
        onCancel={closeAssetModal}
        footer={null}
        width={680}
        title={
          activeAsset ? (
            <Space>
              {platformTag(activeAsset.platform)}
              <Text strong ellipsis style={{ maxWidth: 420 }} title={activeAsset.note_title}>
                {activeAsset.note_title || `#${activeAsset.note_id}`}
              </Text>
              {activeAsset.cloud_marked && <Tag color="green" style={{ margin: 0 }}>云存</Tag>}
              {activeAsset.stb_pushed && <Tag color="blue" style={{ margin: 0 }}>已推STB</Tag>}
            </Space>
          ) : null
        }
      >
        {activeAsset && (
          <div style={{ display: "flex", gap: 16, alignItems: "flex-start", flexWrap: "wrap" }}>
            <div style={{ width: 280, flexShrink: 0 }}>
              {activeAsset.asset_type === "video" ? (
                (() => {
                  const src = activeAsset.url || activeAsset.local_path;
                  if (src && isAudioAsset(activeAsset)) {
                    return (
                      <audio
                        src={src}
                        controls
                        preload="none"
                        style={{ width: "100%" }}
                      />
                    );
                  }
                  return src ? (
                    <video
                      src={src}
                      controls
                      preload="none"
                      style={{ width: "100%", borderRadius: 6, background: "#000", maxHeight: 320 }}
                    />
                  ) : (
                    <div
                      style={{
                        width: "100%",
                        aspectRatio: "1",
                        background: "#1a1a2e",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        borderRadius: 6,
                        color: "#aaa",
                        fontSize: 14,
                      }}
                    >
                      视频素材
                    </div>
                  );
                })()
              ) : activeAsset.url || activeAsset.local_path ? (
                <img
                  src={activeAsset.url || activeAsset.local_path}
                  alt={activeAsset.note_title || `asset-${activeAsset.id}`}
                  referrerPolicy="no-referrer"
                  style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 6, display: "block", cursor: "pointer" }}
                  onClick={() => window.open(activeAsset.url || activeAsset.local_path, "_blank")}
                  title="点击查看原图"
                />
              ) : (
                <div style={{ width: "100%", aspectRatio: "1", background: "#f0f0f0", borderRadius: 6 }} />
              )}
            </div>
            <div style={{ flex: 1, minWidth: 240 }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                作者：{activeAsset.author_name || "-"}
              </Text>
              <br />
              <Text type="secondary" style={{ fontSize: 12 }}>
                素材 #{activeAsset.id} · {activeAsset.asset_type === "video" ? "视频" : "图片"}
              </Text>
              {pushMsg && (
                <Alert message={pushMsg} type="info" showIcon closable onClose={() => setPushMsg(null)} style={{ marginTop: 12 }} />
              )}
              <Space style={{ marginTop: 16 }} wrap>
                <Button icon={<ExportOutlined />} type="primary" onClick={openAssetNote}>
                  打开对应平台笔记
                </Button>
                <Button danger icon={<DeleteOutlined />} loading={isDeleting} onClick={confirmRemoveActiveAsset}>
                  删除素材
                </Button>
              </Space>
              <div style={{ marginTop: 16, borderTop: "1px solid rgba(128,128,128,0.2)", paddingTop: 12 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>推送到 STB 相册</Text>
                <Space style={{ marginTop: 8 }} wrap>
                  <Select
                    size="small"
                    style={{ width: 160 }}
                    placeholder="选择相册（同名进入）"
                    allowClear
                    showSearch
                    value={selectedAlbumId}
                    onChange={(v) => setSelectedAlbumId(v)}
                    options={albumOptions.map((a) => ({ value: a.id, label: a.name }))}
                    notFoundContent="暂无相册"
                  />
                  <Input
                    size="small"
                    style={{ width: 140 }}
                    placeholder="或自定义相册名"
                    value={customAlbumName}
                    onChange={(e) => { setCustomAlbumName(e.target.value); if (e.target.value) setSelectedAlbumId(undefined); }}
                    disabled={!!selectedAlbumId}
                  />
                  <Button
                    size="small"
                    type="primary"
                    ghost
                    disabled={!selectedAlbumId && !customAlbumName.trim()}
                    loading={isPushing}
                    onClick={() => void pushActiveAsset()}
                  >
                    推送此素材
                  </Button>
                </Space>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </Card>
  );
}
