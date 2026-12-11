import axios from "axios";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  Checkbox,
  Input,
  Modal,
  Progress,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import { CloudUploadOutlined, CopyOutlined, InboxOutlined, LinkOutlined, ReloadOutlined } from "@ant-design/icons";
import { stbHttp } from "../../lib/stb-api";

const { Text, Title } = Typography;
const { Dragger } = Upload;

type Album = { _id: string; name: string };

type UploadResult = {
  _id: string;
  name?: string;
  url?: string;
  thumb?: string;
  dedup?: string;
};

type QueueItem = {
  uid: string;
  file: File;
  status: "waiting" | "uploading" | "success" | "error";
  percent: number;
  error?: string;
  result?: UploadResult;
};

type ParseResult = {
  platform?: string;
  title?: string;
  author?: string;
  videoUrl?: string;
  coverUrl?: string;
  coverOrigin?: string;
  images?: string[];
  musicUrl?: string;
};

const UPLOAD_CONCURRENCY = 4;

function resolveImageUrl(base: string | undefined | null, url: string | undefined | null): string {
  if (!url) return "";
  const value = String(url).trim();
  if (/^https?:\/\//i.test(value)) return value;
  if (/^(https?)(\/\/)/i.test(value)) return value.replace(/^(https?)(\/\/)/i, "$1://");
  if (/^\/\//.test(value)) return `https:${value}`;
  const origin = String(base || "").replace(/\/+$/, "");
  const path = value.replace(/^\/+/, "");
  if (!origin) return `/${path}`;
  return `${origin}/${path}`;
}

function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}

export function StbUploadPage() {
  const [siteUrl, setSiteUrl] = useState("");
  const [albums, setAlbums] = useState<Album[]>([]);
  const [albumId, setAlbumId] = useState<string | undefined>();
  const [tags, setTags] = useState<string[]>([]);
  const [isPublic, setIsPublic] = useState(false);
  const [newAlbumOpen, setNewAlbumOpen] = useState(false);
  const [newAlbumName, setNewAlbumName] = useState("");
  const [creatingAlbum, setCreatingAlbum] = useState(false);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const uploadingRef = useRef(false);
  const queueRef = useRef<QueueItem[]>([]);
  queueRef.current = queue;

  const [parseUrl, setParseUrl] = useState("");
  const [parseLoading, setParseLoading] = useState(false);
  const [parseResult, setParseResult] = useState<ParseResult | null>(null);
  const [parseSelected, setParseSelected] = useState<string[]>([]);
  const [storing, setStoring] = useState(false);
  const [storeFailed, setStoreFailed] = useState<{ index?: number; type?: string; error?: string }[]>([]);

  const [zipUploading, setZipUploading] = useState(false);
  const [zipUploadPercent, setZipUploadPercent] = useState(0);
  const [zipJob, setZipJob] = useState<{
    token: string;
    status: string;
    total: number;
    processed: number;
    counts?: Record<string, number>;
    failureReason?: string;
  } | null>(null);
  const zipTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  const loadConfig = useCallback(async () => {
    try {
      const { data } = await stbHttp.post("/auth/config");
      setSiteUrl(data?.site?.url || "");
    } catch {
      // 配置读取失败时使用相对地址
    }
  }, []);

  const loadAlbums = useCallback(async () => {
    try {
      const { data } = await stbHttp.post("/auth/albums/my", {});
      setAlbums(data?.albums || []);
    } catch {
      message.error("读取相册列表失败");
    }
  }, []);

  useEffect(() => {
    void loadConfig();
    void loadAlbums();
  }, [loadConfig, loadAlbums]);

  const copyText = async (text: string) => {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      message.success("已复制");
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
      message.success("已复制");
    }
  };

  const uploadOne = (item: QueueItem) =>
    new Promise<void>((resolve) => {
      const formData = new FormData();
      formData.append("image", item.file);
      formData.append("ip", "");
      formData.append("isPublic", String(isPublic));
      if (tags.length) {
        formData.append("tags", JSON.stringify(tags));
      }
      if (albumId) {
        formData.append("albumId", albumId);
      }
      setQueue((prev) => prev.map((entry) => (entry.uid === item.uid ? { ...entry, status: "uploading", percent: 0 } : entry)));
      stbHttp.post("/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 120000,
        onUploadProgress: (event) => {
          if (event.total) {
            const percent = Math.round((event.loaded / event.total) * 100);
            setQueue((prev) => prev.map((entry) => (entry.uid === item.uid ? { ...entry, percent } : entry)));
          }
        },
      })
        .then(({ data }) => {
          setQueue((prev) =>
            prev.map((entry) => (entry.uid === item.uid ? { ...entry, status: "success", percent: 100, result: data } : entry))
          );
          if (data?.dedup === "phash") {
            message.info("检测到相似图片已存在，已复用既有图片");
          }
        })
        .catch((error) => {
          const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
          setQueue((prev) =>
            prev.map((entry) =>
              entry.uid === item.uid ? { ...entry, status: "error", error: typeof detail === "string" ? detail : "上传失败" } : entry
            )
          );
        })
        .finally(resolve);
    });

  const runQueue = async () => {
    if (uploadingRef.current) return;
    uploadingRef.current = true;
    try {
      while (true) {
        const waiting = queueRef.current.filter((entry) => entry.status === "waiting" || entry.status === "error");
        if (!waiting.length) break;
        const batch = waiting.slice(0, UPLOAD_CONCURRENCY);
        await Promise.all(batch.map(uploadOne));
      }
    } finally {
      uploadingRef.current = false;
    }
  };

  const acceptFiles = (files: File[]) => {
    const media = files.filter((file) => file.type.startsWith("image/") || file.type.startsWith("video/"));
    if (!media.length) {
      message.warning("仅支持图片与视频文件");
      return;
    }
    const items: QueueItem[] = media.map((file, index) => ({
      uid: `${Date.now()}-${index}-${file.name}`,
      file,
      status: "waiting",
      percent: 0,
    }));
    setQueue((prev) => [...prev, ...items]);
    setTimeout(() => {
      void runQueue();
    }, 0);
  };

  useEffect(() => {
    const onPaste = (event: ClipboardEvent) => {
      const items = event.clipboardData?.items || [];
      const files: File[] = [];
      for (let index = 0; index < items.length; index += 1) {
        const item = items[index];
        if (item.kind === "file" && (item.type.startsWith("image/") || item.type.startsWith("video/"))) {
          const file = item.getAsFile();
          if (file) files.push(file);
        }
      }
      if (files.length) {
        acceptFiles(files);
      }
    };
    document.addEventListener("paste", onPaste);
    return () => document.removeEventListener("paste", onPaste);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [albumId, tags, isPublic]);

  const createAlbum = async () => {
    const name = newAlbumName.trim();
    if (!name) return;
    setCreatingAlbum(true);
    try {
      const { data } = await stbHttp.post("/auth/albums", { name });
      setNewAlbumOpen(false);
      setNewAlbumName("");
      await loadAlbums();
      if (data?._id || data?.album?._id) {
        setAlbumId(data._id || data.album._id);
      }
      message.success("相册已创建");
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "创建相册失败");
    } finally {
      setCreatingAlbum(false);
    }
  };

  const retryItem = (uid: string) => {
    setQueue((prev) => prev.map((entry) => (entry.uid === uid ? { ...entry, status: "waiting", percent: 0, error: undefined } : entry)));
    setTimeout(() => {
      void runQueue();
    }, 0);
  };

  const removeItem = (uid: string) => {
    setQueue((prev) => prev.filter((entry) => entry.uid !== uid));
  };

  const clearDone = () => {
    setQueue((prev) => prev.filter((entry) => entry.status !== "success"));
  };

  const results = queue.filter((entry) => entry.status === "success" && entry.result);
  const fullUrl = (item: UploadResult) => resolveImageUrl(siteUrl, item.url);
  const thumbUrl = (item: UploadResult) => resolveImageUrl(siteUrl, item.thumb || item.url);

  const copyAs = (item: UploadResult, format: "url" | "html" | "bbcode" | "markdown") => {
    const url = fullUrl(item);
    if (!url) return;
    if (format === "url") void copyText(url);
    if (format === "html") void copyText(`<img src="${url}" />`);
    if (format === "bbcode") void copyText(`[img]${url}[/img]`);
    if (format === "markdown") void copyText(`![](${url})`);
  };

  const copyAll = (format: "url" | "html" | "bbcode" | "markdown") => {
    if (!results.length) return;
    const lines = results.map((entry) => {
      const url = fullUrl(entry.result as UploadResult);
      if (format === "html") return `<img src="${url}" />`;
      if (format === "bbcode") return `[img]${url}[/img]`;
      if (format === "markdown") return `![](${url})`;
      return url;
    });
    void copyText(lines.join("\n"));
  };

  const stopZipPolling = () => {
    if (zipTimer.current) {
      clearInterval(zipTimer.current);
      zipTimer.current = null;
    }
  };

  const pollZipJob = async (token: string) => {
    try {
      const { data } = await stbHttp.get(`/upload/zip/${token}`);
      setZipJob((prev) => (prev ? { ...prev, ...data, token } : data));
      if (data.status === "done" || data.status === "failed") {
        stopZipPolling();
      }
    } catch {
      // 轮询失败不中断，等待终态
    }
  };

  const submitZip = async (file: File) => {
    if (!/\.zip$/i.test(file.name)) {
      message.error("请选择 .zip 压缩包");
      return;
    }
    stopZipPolling();
    setZipUploading(true);
    setZipUploadPercent(0);
    setZipJob(null);
    const formData = new FormData();
    formData.append("zip", file);
    if (albumId) formData.append("albumId", albumId);
    formData.append("isPublic", String(isPublic));
    try {
      const { data } = await stbHttp.post("/upload/zip", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 1800000,
        onUploadProgress: (event) => {
          if (event.total) {
            setZipUploadPercent(Math.min(99, Math.round((event.loaded / event.total) * 100)));
          }
        },
      });
      setZipUploadPercent(100);
      setZipJob({ token: data.token, status: data.status, total: data.total, processed: 0 });
      zipTimer.current = setInterval(() => void pollZipJob(data.token), 1500);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "压缩包提交失败");
    } finally {
      setZipUploading(false);
    }
  };

  useEffect(() => () => stopZipPolling(), []);

  const doParse = async () => {
    const text = parseUrl.trim();
    if (!text) {
      message.warning("请粘贴分享链接");
      return;
    }
    setParseLoading(true);
    setParseResult(null);
    setParseSelected([]);
    setStoreFailed([]);
    try {
      const { data } = await stbHttp.post("/parse/", { url: text });
      setParseResult(data);
      const keys: string[] = [];
      if (data?.videoUrl) keys.push("video");
      if (data?.coverUrl) keys.push("cover");
      (data?.images || []).forEach((_: string, index: number) => keys.push(`image:${index}`));
      setParseSelected(keys);
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "解析失败");
    } finally {
      setParseLoading(false);
    }
  };

  const toggleParseSelect = (key: string) => {
    setParseSelected((prev) => (prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]));
  };

  const doStore = async () => {
    if (!parseResult) return;
    const items = parseSelected.map((key) => {
      const [type, index] = key.split(":");
      return { type, index: index === undefined ? 0 : Number(index) };
    });
    if (!items.length) {
      message.warning("请勾选要存入的媒体");
      return;
    }
    setStoring(true);
    setStoreFailed([]);
    try {
      const { data } = await stbHttp.post("/parse/store", {
        url: parseUrl.trim(),
        items,
        albumId: albumId || undefined,
        isPublic,
      });
      const succeeded = data?.succeeded || [];
      setStoreFailed(data?.failed || []);
      if (succeeded.length > 0 && !(data?.failed || []).length) {
        message.success(`已存入 ${succeeded.length} 个媒体`);
      } else if (succeeded.length > 0) {
        message.warning(`已存入 ${succeeded.length} 个，${(data?.failed || []).length} 个失败`);
      } else {
        message.error("存入失败");
      }
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "存入失败");
    } finally {
      setStoring(false);
    }
  };

  const uploadPanel = (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Card>
        <Dragger
          multiple
          showUploadList={false}
          beforeUpload={() => false}
          onChange={({ fileList }) => {
            const files = fileList.map((item) => item.originFileObj as File).filter(Boolean);
            if (files.length) {
              acceptFiles(files);
            }
          }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">点击、拖拽或 Ctrl+V 粘贴上传图片与视频</p>
          <p className="ant-upload-hint">单次最多 4 个文件并行上传，上传成功后可复制链接</p>
        </Dragger>
      </Card>

      <Card title="上传选项" size="small">
        <Space wrap size={16}>
          <Space>
            <Text>相册</Text>
            <Select
              allowClear
              placeholder="不放入相册"
              style={{ width: 200 }}
              value={albumId}
              onChange={(value) => setAlbumId(value)}
              options={albums.map((album) => ({ label: album.name, value: album._id }))}
              dropdownRender={(menu) => (
                <>
                  {menu}
                  <div style={{ padding: 8 }}>
                    <Button block type="dashed" icon={<CloudUploadOutlined />} onClick={() => setNewAlbumOpen(true)}>
                      新建相册
                    </Button>
                  </div>
                </>
              )}
            />
          </Space>
          <Space>
            <Text>标签</Text>
            <Select
              mode="tags"
              placeholder="回车添加标签"
              style={{ minWidth: 240 }}
              value={tags}
              onChange={(value) => setTags(value)}
              maxTagCount={4}
            />
          </Space>
          <Space>
            <Text>公开</Text>
            <Switch checked={isPublic} onChange={setIsPublic} />
          </Space>
        </Space>
      </Card>

      <Card title="压缩包导入" size="small">
        <Space direction="vertical" style={{ width: "100%" }}>
          <Upload
            accept=".zip"
            showUploadList={false}
            beforeUpload={() => false}
            onChange={({ fileList }) => {
              const file = fileList[fileList.length - 1]?.originFileObj as File | undefined;
              if (file) void submitZip(file);
            }}
          >
            <Button icon={<InboxOutlined />} loading={zipUploading}>
              选择 .zip 压缩包（图片批量导入）
            </Button>
          </Upload>
          {zipUploading ? <Progress percent={zipUploadPercent} size="small" /> : null}
          {zipJob ? (
            <Space direction="vertical" style={{ width: "100%" }}>
              <Space wrap>
                <Tag color={zipJob.status === "done" ? "green" : zipJob.status === "failed" ? "red" : "blue"}>
                  {zipJob.status === "done" ? "已完成" : zipJob.status === "failed" ? "失败" : zipJob.status === "processing" ? "导入中" : "排队中"}
                </Tag>
                <Text>
                  {zipJob.processed}/{zipJob.total}
                </Text>
                {zipJob.counts?.imported ? <Text type="secondary">新增 {zipJob.counts.imported}</Text> : null}
                {zipJob.counts?.md5Hits ? <Text type="secondary">去重 {zipJob.counts.md5Hits}</Text> : null}
                {zipJob.counts?.failed ? <Text type="danger">失败 {zipJob.counts.failed}</Text> : null}
                {zipJob.counts?.skippedNonImage ? <Text type="secondary">跳过 {zipJob.counts.skippedNonImage}</Text> : null}
              </Space>
              {zipJob.status === "processing" || (zipJob.status === "pending" && zipJob.total === 0) ? (
                <Progress
                  percent={zipJob.total ? Math.round((zipJob.processed / zipJob.total) * 100) : 0}
                  size="small"
                  status="active"
                />
              ) : null}
              {zipJob.failureReason ? <Text type="danger">{zipJob.failureReason}</Text> : null}
            </Space>
          ) : null}
          <Text type="secondary">导入规则与单图上传一致（格式/大小/去重）；同名任务进行中时不可重复提交</Text>
        </Space>
      </Card>

      {queue.length ? (
        <Card
          title={`上传队列（${queue.length}）`}
          size="small"
          extra={
            <Button size="small" onClick={clearDone}>
              清除已完成
            </Button>
          }
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            {queue.map((entry) => (
              <div key={entry.uid} style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <div style={{ width: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={entry.file.name}>
                  {entry.file.name}
                </div>
                <Tag>{formatFileSize(entry.file.size)}</Tag>
                {entry.status === "uploading" ? <Progress percent={entry.percent} size="small" style={{ width: 140 }} /> : null}
                {entry.status === "waiting" ? <Tag>等待中</Tag> : null}
                {entry.status === "success" ? <Tag color="green">成功</Tag> : null}
                {entry.status === "error" ? <Tag color="red">{entry.error || "失败"}</Tag> : null}
                <div style={{ flex: 1 }} />
                {entry.status === "error" ? (
                  <Button size="small" icon={<ReloadOutlined />} onClick={() => retryItem(entry.uid)}>
                    重试
                  </Button>
                ) : null}
                <Button size="small" type="text" onClick={() => removeItem(entry.uid)}>
                  移除
                </Button>
              </div>
            ))}
          </Space>
        </Card>
      ) : null}

      {results.length ? (
        <Card
          title={`上传结果（${results.length}）`}
          size="small"
          extra={
            <Space>
              <Button size="small" onClick={() => copyAll("url")}>
                复制全部链接
              </Button>
              <Button size="small" onClick={() => copyAll("markdown")}>
                复制 Markdown
              </Button>
            </Space>
          }
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            {results.map((entry) => {
              const item = entry.result as UploadResult;
              return (
                <div key={entry.uid} style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                  <img
                    src={thumbUrl(item)}
                    alt={item.name || ""}
                    style={{ width: 64, height: 48, objectFit: "cover", borderRadius: 4, background: "#eef2f7" }}
                  />
                  <div style={{ width: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={fullUrl(item)}>
                    <Text copyable={{ text: fullUrl(item) }}>{fullUrl(item)}</Text>
                  </div>
                  <Space size={4}>
                    <Button size="small" icon={<CopyOutlined />} onClick={() => copyAs(item, "url")}>
                      URL
                    </Button>
                    <Button size="small" onClick={() => copyAs(item, "html")}>
                      HTML
                    </Button>
                    <Button size="small" onClick={() => copyAs(item, "bbcode")}>
                      BBCode
                    </Button>
                    <Button size="small" onClick={() => copyAs(item, "markdown")}>
                      Markdown
                    </Button>
                  </Space>
                </div>
              );
            })}
          </Space>
        </Card>
      ) : null}

      <Modal
        open={newAlbumOpen}
        title="新建相册"
        onOk={() => void createAlbum()}
        confirmLoading={creatingAlbum}
        onCancel={() => setNewAlbumOpen(false)}
        okText="创建"
      >
        <Input
          value={newAlbumName}
          onChange={(event) => setNewAlbumName(event.target.value)}
          placeholder="相册名称"
          onPressEnter={() => void createAlbum()}
        />
      </Modal>
    </div>
  );

  const parsePanel = (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Card title="粘贴分享链接" size="small">
        <Space direction="vertical" style={{ width: "100%" }}>
          <Input.TextArea
            value={parseUrl}
            onChange={(event) => setParseUrl(event.target.value)}
            placeholder="粘贴小红书 / 抖音 / B站等分享链接或文案，自动提取链接"
            rows={3}
          />
          <Space>
            <Button type="primary" icon={<LinkOutlined />} loading={parseLoading} onClick={() => void doParse()}>
              解析
            </Button>
            {parseResult ? (
              <>
                <Tag>{parseResult.platform || "other"}</Tag>
                {parseResult.title ? <Text ellipsis style={{ maxWidth: 320 }}>{parseResult.title}</Text> : null}
                {parseResult.author ? <Text type="secondary">{parseResult.author}</Text> : null}
              </>
            ) : null}
          </Space>
        </Space>
      </Card>

      {parseResult ? (
        <Card
          title={`解析结果（已选 ${parseSelected.length}）`}
          size="small"
          extra={
            <Space>
              <Button size="small" type="primary" loading={storing} onClick={() => void doStore()}>
                存入{albumId ? "所选相册" : "图片库"}
              </Button>
              <Button
                size="small"
                onClick={() => {
                  const keys: string[] = [];
                  if (parseResult.videoUrl) keys.push("video");
                  if (parseResult.coverUrl) keys.push("cover");
                  (parseResult.images || []).forEach((_: string, index: number) => keys.push(`image:${index}`));
                  setParseSelected(keys);
                }}
              >
                全选
              </Button>
            </Space>
          }
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            {parseResult.videoUrl ? (
              <Checkbox
                checked={parseSelected.includes("video")}
                onChange={() => toggleParseSelect("video")}
              >
                视频（QTB 暂不支持视频入库）
              </Checkbox>
            ) : null}
            {parseResult.coverUrl ? (
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <Checkbox checked={parseSelected.includes("cover")} onChange={() => toggleParseSelect("cover")}>
                  封面
                </Checkbox>
                <img src={parseResult.coverUrl} alt="cover" style={{ height: 64, borderRadius: 4 }} />
              </div>
            ) : null}
            {(parseResult.images || []).length ? (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
                {(parseResult.images || []).map((image, index) => (
                  <div
                    key={`image:${index}`}
                    onClick={() => toggleParseSelect(`image:${index}`)}
                    style={{
                      border: parseSelected.includes(`image:${index}`) ? "2px solid #1677ff" : "2px solid transparent",
                      borderRadius: 6,
                      cursor: "pointer",
                      padding: 2,
                    }}
                  >
                    <img src={image} alt={`image-${index}`} style={{ width: 128, height: 96, objectFit: "cover", borderRadius: 4 }} />
                  </div>
                ))}
              </div>
            ) : null}
            {storeFailed.length ? (
              <Space direction="vertical">
                {storeFailed.map((item, index) => (
                  <Text key={index} type="danger">
                    {item.type === "image" ? `图片${(item.index ?? 0) + 1}` : item.type}: {item.error}
                  </Text>
                ))}
              </Space>
            ) : null}
          </Space>
        </Card>
      ) : null}
    </div>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Tabs
        defaultActiveKey="upload"
        items={[
          {
            key: "upload",
            label: "文件上传",
            children: uploadPanel,
          },
          {
            key: "parse",
            label: "链接解析",
            children: parsePanel,
          },
        ]}
      />
    </div>
  );
}
