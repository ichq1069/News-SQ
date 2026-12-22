import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Card,
  Checkbox,
  Empty,
  Image,
  Input,
  Modal,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import { ImportOutlined, ReloadOutlined } from "@ant-design/icons";

import { stbErrorMessage, stbGet, stbPost } from "../../lib/stb-api";

const { Text } = Typography;

type XhsNote = {
  note_id: string;
  note_url: string;
  title: string;
  content: string;
  author_name: string;
  author_id: string;
  tags: string[];
  image_urls: string[];
};

type ResolveResp = {
  kind: "note" | "user";
  notes: XhsNote[];
  next_cursor: string;
  has_more: boolean;
  incremental_filtered?: boolean;
};

type CommitResp = {
  albumId: string;
  albumName: string;
  created: number;
  skipped: number;
  failed: number;
  failures?: { url: string; error: string }[];
};

type StorageSourceOpt = { id: string; name: string; type: string };
type AlbumRow = { _id: string; name: string };

const detectKind = (raw: string): "note" | "user" => {
  const url = raw.trim();
  if (url.includes("/user/profile/") || url.includes("/user/")) return "user";
  return "note";
};

export function StbXhsImportPage() {
  const [config, setConfig] = useState<{ configured: boolean; storageSources: StorageSourceOpt[] } | null>(null);
  const [inputUrl, setInputUrl] = useState("");
  const [incremental, setIncremental] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [triedResolve, setTriedResolve] = useState(false);
  const [notes, setNotes] = useState<XhsNote[]>([]);
  const [nextCursor, setNextCursor] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [currentKind, setCurrentKind] = useState<"note" | "user">("note");
  const [currentUrl, setCurrentUrl] = useState("");
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [albumMode, setAlbumMode] = useState<"auto" | "existing" | "new">("auto");
  const [albumId, setAlbumId] = useState<string | undefined>();
  const [albumName, setAlbumName] = useState("");
  const [storageMode, setStorageMode] = useState<"link" | "backup">("link");
  const [backupSourceId, setBackupSourceId] = useState<string | undefined>();
  const [albums, setAlbums] = useState<AlbumRow[]>([]);
  const [importing, setImporting] = useState(false);
  const [result, setResult] = useState<CommitResp | null>(null);
  const [resultOpen, setResultOpen] = useState(false);

  const fetchConfig = useCallback(async () => {
    try {
      const data = await stbGet<{ configured: boolean; storageSources?: StorageSourceOpt[] }>(
        "/parse/xhs-import/config"
      );
      setConfig({ configured: Boolean(data.configured), storageSources: data.storageSources || [] });
      if (data.configured) {
        void stbPost<{ albums?: AlbumRow[] }>("/auth/albums/my", {})
          .then((data) => setAlbums(data.albums || []))
          .catch(() => undefined);
      }
    } catch (error) {
      message.error(stbErrorMessage(error, "加载配置失败"));
    }
  }, []);

  useEffect(() => {
    void fetchConfig();
  }, [fetchConfig]);

  const totalImageCount = useMemo(() => notes.reduce((sum, n) => sum + n.image_urls.length, 0), [notes]);

  const applyResolve = (data: ResolveResp, append: boolean) => {
    setCurrentKind(data.kind);
    setCurrentUrl(inputUrl.trim());
    setNotes(append ? [...notes, ...data.notes] : data.notes);
    setNextCursor(data.next_cursor || "");
    setHasMore(Boolean(data.has_more));
    if (!append) setChecked(new Set());
    if (data.incremental_filtered && !data.notes.length) message.info("没有新增笔记");
    else if (data.incremental_filtered) message.info("已过滤已导入笔记");
  };

  const resolve = async () => {
    const url = inputUrl.trim();
    if (!url) return;
    setResolving(true);
    setTriedResolve(true);
    try {
      const kind = detectKind(url);
      const data = await stbPost<ResolveResp>("/parse/xhs-import/resolve", {
        kind,
        url,
        incremental: kind === "user" ? incremental : false,
      });
      applyResolve(data, false);
      if (!data.notes.length && kind === "user") message.info("该页没有可导入笔记");
    } catch (error) {
      setNotes([]);
      message.error(stbErrorMessage(error, "解析失败"));
    } finally {
      setResolving(false);
    }
  };

  const loadNextPage = async () => {
    if (!nextCursor || currentKind !== "user") return;
    setLoadingMore(true);
    try {
      const data = await stbPost<ResolveResp>("/parse/xhs-import/resolve", {
        kind: "user",
        url: currentUrl || inputUrl.trim(),
        cursor: nextCursor,
        incremental: false,
      });
      applyResolve(data, true);
    } catch (error) {
      message.error(stbErrorMessage(error, "加载下一页失败"));
    } finally {
      setLoadingMore(false);
    }
  };

  const toggleImage = (img: string) => {
    const next = new Set(checked);
    if (next.has(img)) next.delete(img);
    else next.add(img);
    setChecked(next);
  };

  const setNoteChecked = (note: XhsNote, value: boolean) => {
    const next = new Set(checked);
    for (const url of note.image_urls) {
      if (value) next.add(url);
      else next.delete(url);
    }
    setChecked(next);
  };

  const selectAll = () => {
    const next = new Set<string>();
    for (const note of notes) for (const url of note.image_urls) next.add(url);
    setChecked(next);
  };

  const commit = async (mode: "select" | "all") => {
    let payloadNotes: XhsNote[];
    if (mode === "all") {
      payloadNotes = notes;
    } else {
      const byNote = new Map<string, XhsNote>();
      for (const note of notes) {
        const picked = note.image_urls.filter((url) => checked.has(url));
        if (picked.length) byNote.set(note.note_id, { ...note, image_urls: picked });
      }
      payloadNotes = [...byNote.values()];
    }
    if (!payloadNotes.length) {
      message.warning(mode === "select" ? "请至少选择一张图片" : "没有可导入的图片");
      return;
    }
    if (storageMode === "backup" && !backupSourceId) {
      message.warning("请选择备用存储源");
      return;
    }
    if (albumMode === "existing" && !albumId) {
      message.warning("请选择目标相册");
      return;
    }
    setImporting(true);
    try {
      const body: Record<string, unknown> = {
        kind: currentKind,
        url: currentUrl || inputUrl.trim(),
        notes: payloadNotes,
        mode,
        storageMode,
      };
      if (albumMode === "existing" && albumId) body.albumId = albumId;
      if (albumMode === "new" && albumName.trim()) body.albumName = albumName.trim();
      if (storageMode === "backup" && backupSourceId) body.backupSourceId = backupSourceId;
      const data = await stbPost<CommitResp>("/parse/xhs-import/commit", body);
      setResult(data);
      setResultOpen(true);
    } catch (error) {
      message.error(stbErrorMessage(error, "导入失败"));
    } finally {
      setImporting(false);
    }
  };

  const detectedKind = inputUrl.trim() ? detectKind(inputUrl) : "";

  return (
    <Card
      title={
        <Space>
          <ImportOutlined />
          <span>小红书导入</span>
        </Space>
      }
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void fetchConfig()}>刷新配置</Button>
          {config?.configured ? <Tag color="success">XHS 服务已连接</Tag> : <Tag color="error">XHS 服务未配置</Tag>}
        </Space>
      }
    >
      {config?.configured ? (
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <Space wrap>
            <Input
              style={{ width: 460 }}
              placeholder="粘贴小红书笔记链接或用户主页链接"
              value={inputUrl}
              onChange={(event) => setInputUrl(event.target.value)}
              onPressEnter={() => void resolve()}
              allowClear
            />
            <Button type="primary" loading={resolving} disabled={!inputUrl.trim()} onClick={() => void resolve()}>
              解析
            </Button>
            {detectedKind === "user" && (
              <Checkbox checked={incremental} onChange={(event) => setIncremental(event.target.checked)}>
                增量导入（跳过已导入笔记）
              </Checkbox>
            )}
            {detectedKind && <Text type="secondary">识别为：{detectedKind === "user" ? "用户主页" : "笔记"}</Text>}
          </Space>

          {resolving && !notes.length ? (
            <Spin />
          ) : notes.length ? (
            <>
              <Space wrap>
                <Text type="secondary">已加载 {notes.length} 篇笔记，共 {totalImageCount} 张图片</Text>
                {hasMore && (
                  <Button size="small" loading={loadingMore} onClick={() => void loadNextPage()}>加载下一页</Button>
                )}
                <Button size="small" onClick={selectAll}>全选</Button>
                <Button size="small" onClick={() => setChecked(new Set())}>清除选择</Button>
              </Space>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(360px, 1fr)", gap: 12 }}>
                {notes.map((note) => {
                  const noteChecked = note.image_urls.length > 0 && note.image_urls.every((url) => checked.has(url));
                  return (
                    <Card key={note.note_id} size="small" title={
                      <Checkbox checked={noteChecked} onChange={(event) => setNoteChecked(note, event.target.checked)}>
                        <Text strong ellipsis={{ tooltip: note.title }} style={{ maxWidth: 220 }}>
                          {note.title || "(无标题)"}
                        </Text>
                      </Checkbox>
                    } extra={<Text type="secondary">{note.author_name}</Text>}>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6 }}>
                        {note.image_urls.map((url) => (
                          <div
                            key={url}
                            style={{
                              position: "relative",
                              border: checked.has(url) ? "2px solid #1677ff" : "2px solid transparent",
                              borderRadius: 6,
                              overflow: "hidden",
                              cursor: "pointer",
                            }}
                            onClick={() => toggleImage(url)}
                          >
                            <Image
                              src={url}
                              style={{ width: "100%", height: 110, objectFit: "cover" }}
                              preview={{ src: url }}
                              referrerPolicy="no-referrer"
                            />
                            <Checkbox
                              checked={checked.has(url)}
                              onClick={(event) => event.stopPropagation()}
                              onChange={() => toggleImage(url)}
                              style={{ position: "absolute", top: 4, right: 4 }}
                            />
                          </div>
                        ))}
                      </div>
                    </Card>
                  );
                })}
              </div>
              <Card size="small">
                <Space wrap>
                  <Select
                    style={{ width: 180 }}
                    value={albumMode}
                    onChange={setAlbumMode}
                    options={[
                      { label: "自动（博主名相册）", value: "auto" },
                      { label: "选择已有相册", value: "existing" },
                      { label: "新建相册", value: "new" },
                    ]}
                  />
                  {albumMode === "existing" && (
                    <Select
                      style={{ width: 200 }}
                      placeholder="选择相册"
                      value={albumId}
                      onChange={setAlbumId}
                      options={albums.map((album) => ({ label: album.name, value: album._id }))}
                    />
                  )}
                  {albumMode === "new" && (
                    <Input
                      style={{ width: 200 }}
                      placeholder="新相册名称（留空用博主名）"
                      value={albumName}
                      onChange={(event) => setAlbumName(event.target.value)}
                    />
                  )}
                  <Select
                    style={{ width: 160 }}
                    value={storageMode}
                    onChange={setStorageMode}
                    options={[
                      { label: "保存到 B2（推荐）", value: "link" },
                      { label: "指定 B2 存储源", value: "backup" },
                    ]}
                  />
                  {storageMode === "backup" && (
                    <Select
                      style={{ width: 200 }}
                      placeholder="选择 B2 存储源"
                      value={backupSourceId}
                      onChange={setBackupSourceId}
                      options={(config.storageSources || []).map((source) => ({
                        label: `${source.name} (${source.type})`,
                        value: source.id,
                      }))}
                    />
                  )}
                  <Button type="primary" loading={importing} disabled={checked.size === 0} onClick={() => void commit("select")}>
                    导入所选（{checked.size}）
                  </Button>
                  <Button loading={importing} disabled={totalImageCount === 0} onClick={() => void commit("all")}>
                    全部导入（{totalImageCount}）
                  </Button>
                </Space>
              </Card>
            </>
          ) : triedResolve ? (
            <Empty description="未解析到内容，请检查链接" />
          ) : null}
          </Space>
      ) : (
        <Empty description="请在服务端配置 XHS_API_BASE 与服务账号后使用" />
      )}

      <Modal title="导入结果" open={resultOpen} onCancel={() => setResultOpen(false)} footer={null}>
        <Space direction="vertical">
          <Text>相册：{result?.albumName}</Text>
          <Text type="success">成功：{result?.created ?? 0}</Text>
          <Text type="secondary">跳过（已存在/重复）：{result?.skipped ?? 0}</Text>
          <Text type={(result?.failed ?? 0) > 0 ? "warning" : "secondary"}>失败：{result?.failed ?? 0}</Text>
          {(result?.failures || []).slice(0, 5).map((failure, index) => (
            <Text key={index} type="secondary" style={{ fontSize: 12 }}>{failure.error}</Text>
          ))}
        </Space>
      </Modal>
    </Card>
  );
}
