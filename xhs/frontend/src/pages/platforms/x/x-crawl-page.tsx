import { proxiedMediaUrl, thumbMediaUrl, thumbWidth } from "../../../lib/media";
import { CloudDownloadOutlined, InfoCircleOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Empty,
  Input,
  message,
  Modal,
  Pagination,
  Popconfirm,
  Progress,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useMemo, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import {
  cancelXJob,
  createXCrawl,
  fetchAccounts,
  fetchXJob,
  fetchXJobs,
  previewXProfile,
  retryXJob,
} from "../../../lib/api";
import type { PlatformAccount, XCrawlItem, XCrawlJob, XPreviewItem } from "../../../types";

const { Text, Paragraph } = Typography;
const { TextArea } = Input;
const PREVIEW_CACHE_KEY = "x-preview-cache";
const PREVIEW_PAGE_SIZE = 60;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    if (caught.response?.status === 524) {
      return "请求超时（源站 524），请稍后重试";
    }
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  if (caught instanceof Error && caught.message) {
    return caught.message;
  }
  return "请求失败，请稍后重试。";
}

function statusTag(status: string) {
  const map: Record<string, { color: string; label: string }> = {
    pending: { color: "default", label: "排队中" },
    running: { color: "processing", label: "采集中" },
    completed: { color: "green", label: "已完成" },
    partial: { color: "orange", label: "部分成功" },
    failed: { color: "red", label: "失败" },
    cancelled: { color: "purple", label: "已取消" },
    success: { color: "green", label: "成功" },
    skipped: { color: "blue", label: "已存在" },
  };
  const info = map[status] ?? { color: "default", label: status };
  return <Tag color={info.color}>{info.label}</Tag>;
}

function fmtTime(value?: string | null): string {
  return value ? value.replace("T", " ").slice(0, 19) : "-";
}

export function XCrawlPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [username, setUsername] = useState("");
  const [urlsText, setUrlsText] = useState("");
  const [previewing, setPreviewing] = useState(false);
  const [previewItems, setPreviewItems] = useState<XPreviewItem[]>([]);
  const [previewName, setPreviewName] = useState("");
  const [previewWork, setPreviewWork] = useState<XPreviewItem | null>(null);
  const [previewPage, setPreviewPage] = useState(1);
  const [selectedUrls, setSelectedUrls] = useState<string[]>([]);
  const [jobs, setJobs] = useState<XCrawlJob[]>([]);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [detail, setDetail] = useState<XCrawlJob | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadAccounts = useCallback(async () => {
    try {
      const list = await fetchAccounts("x");
      setAccounts(list);
      if (list.length > 0) {
        setAccountId((current) => current ?? list[0].id);
      }
    } catch (caught) {
      message.error(errText(caught));
    }
  }, []);

  const loadJobs = useCallback(async (silent = false) => {
    if (!silent) setJobsLoading(true);
    try {
      const result = await fetchXJobs(1, 30);
      setJobs(result.items);
    } catch (caught) {
      if (!silent) message.error(errText(caught));
    } finally {
      if (!silent) setJobsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
    void loadJobs();
  }, [loadAccounts, loadJobs]);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(PREVIEW_CACHE_KEY);
      if (!raw) return;
      const cached = JSON.parse(raw) as {
        accountId?: number;
        username?: string;
        items?: XPreviewItem[];
        savedAt?: number;
      };
      if (!cached.savedAt || Date.now() - cached.savedAt > 6 * 60 * 60 * 1000) {
        localStorage.removeItem(PREVIEW_CACHE_KEY);
        return;
      }
      const items = Array.isArray(cached.items) ? cached.items.filter((item) => item.url) : [];
      if (items.length === 0) return;
      setPreviewItems(items);
      setPreviewName(cached.username || "");
      setUsername(cached.username || "");
      if (cached.accountId) setAccountId(cached.accountId);
      setSelectedUrls(items.map((item) => item.url));
      setPreviewPage(1);
    } catch {
      localStorage.removeItem(PREVIEW_CACHE_KEY);
    }
  }, []);

  const previewPageItems = useMemo(() => {
    const start = (previewPage - 1) * PREVIEW_PAGE_SIZE;
    return previewItems.slice(start, start + PREVIEW_PAGE_SIZE);
  }, [previewItems, previewPage]);

  const previewUrls = useMemo(
    () => previewItems.map((item) => item.url).filter(Boolean),
    [previewItems],
  );

  const toggleUrl = (url: string) => {
    setSelectedUrls((current) =>
      current.includes(url) ? current.filter((value) => value !== url) : [...current, url],
    );
  };

  const hasActiveJob = useMemo(
    () => jobs.some((job) => job.status === "pending" || job.status === "running"),
    [jobs],
  );

  useEffect(() => {
    if (!hasActiveJob) return;
    const timer = window.setInterval(() => void loadJobs(true), 4000);
    return () => window.clearInterval(timer);
  }, [hasActiveJob, loadJobs]);

  const handlePreview = async () => {
    if (!accountId) {
      message.warning("请先选择 X 账号");
      return;
    }
    if (!username.trim()) {
      message.warning("请输入用户名或主页链接");
      return;
    }
    setPreviewing(true);
    try {
      const result = await previewXProfile(accountId, username.trim());
      const items =
        result.items && result.items.length > 0
          ? result.items
          : result.urls.map((url) => ({ work_id: "", url, title: "", work_type: "", create_time: "" }));
      setPreviewItems(items);
      setPreviewName(result.username);
      setSelectedUrls(items.map((item) => item.url).filter(Boolean));
      setPreviewPage(1);
      try {
        localStorage.setItem(
          PREVIEW_CACHE_KEY,
          JSON.stringify({ accountId, username: result.username, items, savedAt: Date.now() }),
        );
      } catch {
        // 缓存失败不影响预览
      }
      if (result.total === 0) {
        message.info(
          result.duplicates
            ? `没有新作品，已忽略 ${result.duplicates} 条已采集作品`
            : "没有找到作品",
        );
      } else {
        message.success(
          result.duplicates
            ? `找到 ${result.total} 条新作品，已忽略 ${result.duplicates} 条已采集作品`
            : `找到 ${result.total} 条作品`,
        );
      }
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setPreviewing(false);
    }
  };

  const submitJob = async (payloadUrls: string[]) => {
    if (!accountId) {
      message.warning("请先选择 X 账号");
      return;
    }
    setSubmitting(true);
    try {
      const job = await createXCrawl({
        account_id: accountId,
        username: username.trim(),
        urls: payloadUrls,
      });
      const filteredNote = job.filtered ? `，已忽略 ${job.filtered} 条已采集作品` : "";
      if (job.batch_count && job.batch_count > 1) {
        const ids = (job.batch_jobs ?? []).map((item) => `#${item.id}`).join("、");
        message.success(
          `作品数量较多，已拆分为 ${job.batch_count} 个任务：${ids}，任务将依次执行${filteredNote}`,
        );
      } else {
        message.success(`已创建采集任务 #${job.id}，共 ${job.total} 条作品${filteredNote}`);
      }
      setPreviewItems([]);
      setSelectedUrls([]);
      setUrlsText("");
      setPreviewPage(1);
      localStorage.removeItem(PREVIEW_CACHE_KEY);
      await loadJobs();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmitAll = async () => {
    await submitJob([]);
  };

  const handleSubmitSelected = async () => {
    if (selectedUrls.length === 0) {
      message.warning("请勾选要采集的作品");
      return;
    }
    await submitJob(selectedUrls);
  };

  const handleSubmitUrls = async () => {
    const urls = urlsText
      .split(/\s+/)
      .map((value) => value.trim())
      .filter(Boolean);
    if (urls.length === 0) {
      message.warning("请粘贴作品链接，每行一个");
      return;
    }
    await submitJob(urls);
  };

  const openDetail = async (jobId: number) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const job = await fetchXJob(jobId);
      setDetail(job);
    } catch (caught) {
      message.error(errText(caught));
      setDetailOpen(false);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCancel = async (jobId: number) => {
    try {
      await cancelXJob(jobId);
      message.success("已请求取消");
      await loadJobs();
    } catch (caught) {
      message.error(errText(caught));
    }
  };

  const handleRetry = async (jobId: number, force = false) => {
    try {
      await retryXJob(jobId, force);
      message.success(force ? "已强制重启任务" : "已重新提交失败条目");
      await loadJobs();
    } catch (caught) {
      message.error(errText(caught));
    }
  };

  const columns = [
    { title: "任务", dataIndex: "id", key: "id", width: 80, render: (value: number) => `#${value}` },
    {
      title: "账号",
      key: "username",
      render: (_: unknown, record: XCrawlJob) => (
        <Text>{record.username || "-"}</Text>
      ),
    },
    {
      title: "作品",
      key: "media",
      width: 150,
      render: (_: unknown, record: XCrawlJob) =>
        record.cover_url || record.image_count ? (
          <Space size={8}>
            {record.cover_url ? (
              <img
                src={thumbMediaUrl(record.cover_url, "x", thumbWidth("cover"))}
                onError={(event) => {
                  const el = event.currentTarget;
                  if (el.dataset.originTried !== "1") {
                    el.dataset.originTried = "1";
                    el.src = proxiedMediaUrl(record.cover_url, "x");
                  }
                }}
                alt=""
                loading="lazy"
                referrerPolicy="no-referrer"
                style={{ width: 44, height: 44, objectFit: "cover", borderRadius: 6, display: "block" }}
              />
            ) : null}
            <Text type="secondary" style={{ fontSize: 12 }}>
              {record.image_count ? `图文 · ${record.image_count} 张图片` : "视频"}
            </Text>
          </Space>
        ) : (
          <Text type="secondary">-</Text>
        ),
    },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      render: (value: string) => statusTag(value),
    },
    {
      title: "进度",
      key: "progress",
      width: 220,
      render: (_: unknown, record: XCrawlJob) => {
        const done = record.succeeded + record.skipped + record.failed;
        const percent = record.total > 0 ? Math.round((done / record.total) * 100) : 0;
        return (
          <Space direction="vertical" size={2} style={{ width: 180 }}>
            <Progress percent={percent} size="small" status={record.status === "failed" ? "exception" : undefined} />
            <Text type="secondary" style={{ fontSize: 12 }}>
              成功 {record.succeeded} / 跳过 {record.skipped} / 失败 {record.failed} / 共 {record.total}
            </Text>
          </Space>
        );
      },
    },
    {
      title: "创建时间",
      dataIndex: "created_at",
      key: "created_at",
      render: (value: string | null) => <Text type="secondary">{fmtTime(value)}</Text>,
    },
    {
      title: "操作",
      key: "actions",
      render: (_: unknown, record: XCrawlJob) => (
        <Space>
          <Button size="small" icon={<InfoCircleOutlined />} onClick={() => void openDetail(record.id)}>
            详情
          </Button>
          {(record.status === "pending" || record.status === "running") && (
            <>
              <Popconfirm title="确定取消该采集任务？" onConfirm={() => void handleCancel(record.id)}>
                <Button size="small" danger>
                  取消
                </Button>
              </Popconfirm>
              <Popconfirm title="强制重启该任务？正在执行的条目会重新排队。" onConfirm={() => void handleRetry(record.id, true)}>
                <Button size="small" icon={<ReloadOutlined />}>
                  强制重试
                </Button>
              </Popconfirm>
            </>
          )}
          {record.status !== "running" && record.status !== "pending" && (record.status === "failed" || record.failed > 0) && (
            <Button size="small" icon={<ReloadOutlined />} onClick={() => void handleRetry(record.id)}>
              {record.failed > 0 ? "重试失败" : "重试"}
            </Button>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1200 }}>
      <PageHeader
        eyebrow="X"
        title="作品采集"
        description="按账号一键采集全部作品，或粘贴作品链接定向采集；采集后自动进入云存与 Telegram 同步流程"
        action={
          <Button icon={<ReloadOutlined />} onClick={() => void loadJobs()}>
            刷新任务
          </Button>
        }
      />

      <Card title="新建采集" style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <Space wrap>
            <Select
              style={{ minWidth: 260 }}
              placeholder="选择 X 账号"
              value={accountId}
              onChange={(value) => setAccountId(value)}
              options={accounts.map((account) => ({
                value: account.id,
                label: account.nickname || `UID ${account.external_user_id || account.id}`,
              }))}
            />
            <Input
              style={{ width: 320 }}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="用户名或主页链接，例如 natgeo"
            />
            <Button icon={<CloudDownloadOutlined />} loading={previewing} onClick={() => void handlePreview()}>
              预览作品
            </Button>
          </Space>

          {accounts.length === 0 && (
            <Alert type="warning" showIcon message="还没有 X 账号，请先到「账号」页添加 Cookie。" />
          )}

          <Space wrap>
            <Button type="primary" icon={<ThunderboltOutlined />} loading={submitting} disabled={!accountId || !username.trim()} onClick={() => void handleSubmitAll()}>
              整号采集全部作品
            </Button>
            <Text type="secondary">整号采集会自动翻页拉取该账号的原创作品</Text>
          </Space>

          {previewItems.length > 0 && (
            <Card size="small" title={`@${previewName} 共 ${previewItems.length} 条作品`} extra={
              <Space>
                <Checkbox
                  checked={selectedUrls.length === previewUrls.length}
                  indeterminate={selectedUrls.length > 0 && selectedUrls.length < previewUrls.length}
                  onChange={(event) => setSelectedUrls(event.target.checked ? previewUrls : [])}
                >
                  全选（{previewUrls.length}）
                </Checkbox>
                <Button type="primary" loading={submitting} disabled={selectedUrls.length === 0} onClick={() => void handleSubmitSelected()}>
                  采集选中（{selectedUrls.length}）
                </Button>
              </Space>
            }>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))",
                  gap: 12,
                  maxHeight: 520,
                  overflowY: "auto",
                  paddingRight: 4,
                }}
              >
                {previewPageItems.map((item) => {
                  const selected = selectedUrls.includes(item.url);
                  return (
                    <Card
                      key={item.url || item.work_id}
                      size="small"
                      hoverable
                      onClick={() => item.url && toggleUrl(item.url)}
                      style={{
                        borderColor: selected ? "#1677ff" : "#303030",
                        background: selected ? "rgba(22,119,255,0.08)" : undefined,
                      }}
                      styles={{ body: { padding: 10 } }}
                      cover={
                        item.cover_url ? (
                          <img
                            src={thumbMediaUrl(item.cover_url, "x", thumbWidth("cover"))}
                            onError={(e) => { const el = e.currentTarget; if (el.dataset.originTried !== "1") { el.dataset.originTried = "1"; el.src = proxiedMediaUrl(item.cover_url, "x"); } }}
                            alt={item.title || item.work_id}
                            loading="lazy"
                            referrerPolicy="no-referrer"
                            style={{ width: "100%", height: 150, objectFit: "cover", display: "block" }}
                          />
                        ) : (
                          <div
                            style={{
                              height: 150,
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              background: "#1a1a1a",
                              color: "#888",
                              fontSize: 12,
                            }}
                          >
                            {item.video_urls && item.video_urls.length > 0 ? "视频作品" : "无预览图"}
                          </div>
                        )
                      }
                    >
                      <Checkbox
                        checked={selected}
                        onClick={(event) => event.stopPropagation()}
                        onChange={() => item.url && toggleUrl(item.url)}
                        style={{ width: "100%" }}
                      >
                        <Text ellipsis style={{ maxWidth: 150 }} title={item.title}>
                          {item.title || item.work_id || "未命名作品"}
                        </Text>
                      </Checkbox>
                      <Space size={4} wrap style={{ marginTop: 6 }}>
                        {item.work_type ? <Tag>{item.work_type === "video" ? "视频" : item.work_type === "image" ? "图片" : "文字"}</Tag> : null}
                        {typeof item.like_count === "number" ? (
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            ♥ {item.like_count}
                          </Text>
                        ) : null}
                      </Space>
                      <div style={{ marginTop: 2 }}>
                        <Button
                          type="link"
                          size="small"
                          style={{ padding: 0 }}
                          onClick={(event) => {
                            event.stopPropagation();
                            setPreviewWork(item);
                          }}
                        >
                          查看
                        </Button>
                      </div>
                    </Card>
                  );
                })}
              </div>
              {previewItems.length > PREVIEW_PAGE_SIZE && (
                <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 12 }}>
                  <Pagination
                    size="small"
                    current={previewPage}
                    pageSize={PREVIEW_PAGE_SIZE}
                    total={previewItems.length}
                    showSizeChanger={false}
                    onChange={(page) => setPreviewPage(page)}
                  />
                </div>
              )}
            </Card>
          )}

          <div>
            <Paragraph type="secondary" style={{ marginBottom: 8 }}>
              也可以直接粘贴作品链接（每行一个），适合定向采集
            </Paragraph>
            <TextArea
              rows={4}
              value={urlsText}
              onChange={(event) => setUrlsText(event.target.value)}
              placeholder={"https://x.com/user/status/1234567890"}
            />
            <Button style={{ marginTop: 8 }} loading={submitting} disabled={!urlsText.trim()} onClick={() => void handleSubmitUrls()}>
              采集这些链接
            </Button>
          </div>
        </Space>
      </Card>

      <Card title="采集任务" style={{ borderColor: "#303030" }} extra={<Text type="secondary">运行中任务每 4 秒自动刷新</Text>}>
        {jobsLoading ? (
          <div style={{ textAlign: "center", padding: 48 }}>
            <Spin />
          </div>
        ) : jobs.length === 0 ? (
          <Empty description="还没有采集任务" />
        ) : (
          <Table rowKey="id" dataSource={jobs} columns={columns} pagination={{ pageSize: 10 }} />
        )}
      </Card>

      <Modal
        title={detail ? `任务 #${detail.id} · ${detail.username || "-"}` : "任务详情"}
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={800}
      >
        {detailLoading || !detail ? (
          <div style={{ textAlign: "center", padding: 24 }}>
            <Spin />
          </div>
        ) : (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Space wrap>
              {statusTag(detail.status)}
              <Text type="secondary">成功 {detail.succeeded}，跳过 {detail.skipped}，失败 {detail.failed}，共 {detail.total}</Text>
            </Space>
            {detail.error ? <Alert type="warning" showIcon message={detail.error} /> : null}
            <div style={{ maxHeight: 420, overflowY: "auto" }}>
              <Table
                rowKey="id"
                size="small"
                dataSource={detail.items ?? []}
                pagination={{ pageSize: 20 }}
                columns={[
                  {
                    title: "作品",
                    key: "url",
                    render: (_: unknown, record: XCrawlItem) => (
                      <a href={record.url} target="_blank" rel="noreferrer" style={{ wordBreak: "break-all" }}>
                        {record.shortcode || record.url}
                      </a>
                    ),
                  },
                  { title: "状态", dataIndex: "status", key: "status", width: 100, render: (value: string) => statusTag(value) },
                  {
                    title: "备注",
                    key: "error",
                    render: (_: unknown, record: XCrawlItem) => (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {record.error || (record.note_id ? `note #${record.note_id}` : "-")}
                      </Text>
                    ),
                  },
                ]}
              />
            </div>
          </Space>
        )}
      </Modal>

      <Modal
        title={previewWork?.title || previewWork?.work_id || "作品预览"}
        open={previewWork !== null}
        onCancel={() => setPreviewWork(null)}
        footer={null}
        width={760}
        destroyOnClose
      >
        {previewWork ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            {previewWork.video_urls && previewWork.video_urls.length > 0 ? (
              <video
                src={proxiedMediaUrl(previewWork.video_urls[0], "x")}
                controls
                playsInline
                style={{ width: "100%", maxHeight: 480, background: "#000" }}
              />
            ) : previewWork.image_urls && previewWork.image_urls.length > 0 ? (
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: previewWork.image_urls.length > 1 ? "repeat(2, 1fr)" : "1fr",
                  gap: 8,
                }}
              >
                {previewWork.image_urls.map((src) => (
                  <img
                    key={src}
                    src={proxiedMediaUrl(src, "x")}
                    alt=""
                    referrerPolicy="no-referrer"
                    style={{ width: "100%", borderRadius: 6, objectFit: "contain", background: "#000" }}
                  />
                ))}
              </div>
            ) : null}
            {previewWork.text ? (
              <Paragraph style={{ whiteSpace: "pre-wrap", marginBottom: 0 }}>{previewWork.text}</Paragraph>
            ) : null}
            <Space size={16} wrap>
              {typeof previewWork.like_count === "number" ? <Text type="secondary">点赞 {previewWork.like_count}</Text> : null}
              {typeof previewWork.reply_count === "number" ? <Text type="secondary">回复 {previewWork.reply_count}</Text> : null}
              {typeof previewWork.retweet_count === "number" ? <Text type="secondary">转发 {previewWork.retweet_count}</Text> : null}
              {previewWork.create_time ? <Text type="secondary">{previewWork.create_time}</Text> : null}
              {previewWork.url ? (
                <a href={previewWork.url} target="_blank" rel="noreferrer">
                  在 X 打开
                </a>
              ) : null}
            </Space>
          </Space>
        ) : null}
      </Modal>
    </div>
  );
}
