import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import type { Key } from "react";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Checkbox,
  Col,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  List,
  message,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Spin,
  Statistic,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import {
  DatabaseOutlined,
  DeleteOutlined,
  EyeInvisibleOutlined,
  FilterOutlined,
  InboxOutlined,
  ReloadOutlined,
  SearchOutlined,
  ThunderboltOutlined,
  TrophyOutlined,
  UndoOutlined,
  UserOutlined,
} from "@ant-design/icons";

import type { BloggerNote, IgnoredNote, Paginated, PlatformAccount, UserHallAuthor, XhsSearchNote } from "../../../types";
import {
  addBloggerNotesToLibrary,
  collectAuthorNotes,
  collectAuthorToBlogger,
  crawlUserNotesPage,
  deleteBloggerNote,
  fetchAccounts,
  fetchBloggerNotes,
  fetchIgnoredNotes,
  fetchUserHall,
  ignoreNote,
  importUserNotes,
  setUserHallAutoTrack,
  unignoreNote,
} from "../../../lib/api";

const { Title, Text, Paragraph } = Typography;

type HubTab = "authors" | "snapshots" | "pickup";

const IMPORT_LIMIT = 200;

function buildAuthorProfileUrl(authorId: string): string {
  return `https://www.xiaohongshu.com/user/profile/${authorId}`;
}

function AuthorsView({
  onFilterAuthor,
  onAuthorsChanged,
}: {
  onFilterAuthor: (authorId: string, authorName: string) => void;
  onAuthorsChanged: () => void;
}) {
  const navigate = useNavigate();
  const [authors, setAuthors] = useState<UserHallAuthor[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(24);
  const [loading, setLoading] = useState(false);
  const [collecting, setCollecting] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [autoTrackAccountId, setAutoTrackAccountId] = useState<number | null>(null);
  const [togglingAuthor, setTogglingAuthor] = useState<string | null>(null);

  const pcAccountOptions = useMemo(
    () => accounts.filter((a) => a.platform === "xhs" && a.sub_type === "pc").map((a) => ({
      value: a.id,
      label: `${a.nickname || `PC ${a.id}`} · ${a.status}`,
    })),
    [accounts],
  );

  useEffect(() => {
    fetchAccounts("xhs").then((list) => {
      setAccounts(list || []);
      const first = (list || []).find((a) => a.sub_type === "pc");
      setAutoTrackAccountId((c) => c ?? first?.id ?? null);
    }).catch(() => {});
  }, []);

  const toggleAutoTrack = async (author: UserHallAuthor, enabled: boolean) => {
    if (!author.author_name) return;
    if (enabled && !autoTrackAccountId) {
      message.warning("请先在上方选择自动追踪抓取账号");
      return;
    }
    setTogglingAuthor(author.author_name);
    try {
      const r = await setUserHallAutoTrack({
        author_name: author.author_name,
        enabled,
        account_id: enabled ? autoTrackAccountId ?? undefined : undefined,
      });
      setAuthors((prev) =>
        prev.map((x) =>
          x.author_name === author.author_name
            ? {
                ...x,
                tracked: enabled ? true : x.tracked,
                auto_track: r.auto_track,
                auto_track_account_id: r.auto_track_account_id,
                last_auto_pickup_at: r.last_auto_pickup_at,
                last_auto_error: r.last_auto_error,
              }
            : x,
        ),
      );
      if (enabled) {
        message.success(`已开启「${author.author_name}」自动追踪，每小时检查首页增量`);
        onAuthorsChanged();
      } else {
        message.success(`已关闭「${author.author_name}」自动追踪`);
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "设置自动追踪失败");
    } finally {
      setTogglingAuthor(null);
    }
  };

  const load = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    try {
      const r = await fetchUserHall({ page: p, page_size: ps, platform: "xhs" });
      setAuthors(r.items || []);
      setTotal(r.total || 0);
    } catch {
      message.error("加载名人堂失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => {
    void load(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const collect = async (author: UserHallAuthor) => {
    const name = author.author_name;
    if (!name) return;
    setCollecting(name);
    try {
      const r = await collectAuthorNotes(name, { max_notes: 80, time_sleep: 0.4 });
      if (r.error && r.fetched === 0) {
        message.error(`抓取失败：${r.error}${r.author_id ? "" : "（缺少作者 ID，请先搜索保存一条该作者笔记）"}`);
      } else {
        message.success(
          `已抓取 ${r.fetched} 篇并入库 ${r.saved_count} 篇（${r.pages} 页）${r.error ? `，部分失败：${r.error}` : ""}`,
        );
      }
      await load(page, pageSize);
      onAuthorsChanged();
      navigate(`/platforms/xhs/authors/${encodeURIComponent(name)}`);
    } catch (e: unknown) {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        (e instanceof Error ? e.message : "抓取失败");
      message.error(detail);
    } finally {
      setCollecting(null);
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row gutter={16}>
        <Col span={8}>
          <Card size="small">
            <Statistic title="作者数" value={total} />
          </Card>
        </Col>
        <Col span={10}>
          <Card size="small">
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>自动追踪抓取账号</div>
            <Select
              style={{ width: "100%" }}
              placeholder="选择 PC 账号"
              value={autoTrackAccountId}
              options={pcAccountOptions}
              onChange={setAutoTrackAccountId}
            />
          </Card>
        </Col>
      </Row>
      {authors.length === 0 && !loading ? (
        <Empty description="暂无作者。保存带作者名的笔记后会自动出现在这里。" />
      ) : (
        <List
          grid={{ gutter: 12, xs: 2, sm: 3, md: 4, lg: 6 }}
          dataSource={authors}
          loading={loading}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: false,
            onChange: (p, ps) => {
              setPage(p);
              setPageSize(ps);
              void load(p, ps);
            },
          }}
          renderItem={(a) => {
            const homeTotal = a.home_total;
            const recorded = a.note_count;
            const showProgress = typeof homeTotal === "number" && homeTotal > 0 && recorded < homeTotal;
            return (
              <List.Item>
                <Card
                  hoverable
                  size="small"
                  onClick={() => navigate(`/platforms/xhs/authors/${encodeURIComponent(a.author_name)}`)}
                  actions={[
                    <ThunderboltOutlined
                      key="collect"
                      title="自动抓取主页并入库"
                      spin={collecting === a.author_name}
                      onClick={(e) => {
                        e.stopPropagation();
                        void collect(a);
                      }}
                    />,
                    <FilterOutlined
                      key="filter"
                      title="按此作者过滤笔记快照"
                      disabled={!a.author_id}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (a.author_id) onFilterAuthor(a.author_id, a.author_name);
                      }}
                    />,
                    <Switch
                      key="autotrack"
                      size="small"
                      checked={Boolean(a.auto_track)}
                      loading={togglingAuthor === a.author_name}
                      title="每小时自动抓取首页增量并入库"
                      onClick={(_checked, event) => event.stopPropagation()}
                      onChange={(checked) => void toggleAutoTrack(a, checked)}
                    />,
                  ]}
                >
                  <Card.Meta
                    avatar={<Avatar src={a.author_avatar || undefined}>{(a.author_name || "?").slice(0, 1)}</Avatar>}
                    title={
                      <Space direction="vertical" size={0}>
                        <Text strong ellipsis style={{ maxWidth: 140 }}>
                          {a.author_name}
                        </Text>
                        {a.auto_track ? <Tag color="purple">自动追踪</Tag> : a.tracked ? <Tag color="green">已收录</Tag> : null}
                        {a.author_id ? (
                          <a href={buildAuthorProfileUrl(a.author_id)} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>
                            <Tag color="blue">主页 {a.author_id.slice(0, 8)}…</Tag>
                          </a>
                        ) : (
                          <Tag>缺少主页 ID</Tag>
                        )}
                      </Space>
                    }
                    description={
                      <Space direction="vertical" size={2}>
                        <Text type="secondary">
                          笔记数 {typeof homeTotal === "number" ? homeTotal : "-"} · 已收录 {recorded}
                        </Text>
                        {showProgress ? (
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            已收录 {recorded}/{homeTotal}
                          </Text>
                        ) : null}
                        {collecting === a.author_name ? (
                          <Text type="warning">抓取中…</Text>
                        ) : a.auto_track ? (
                          <Space size={4} wrap>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              上次抓取 {a.last_auto_pickup_at ? a.last_auto_pickup_at.slice(0, 16).replace("T", " ") : "—"}
                            </Text>
                            {a.last_auto_error ? (
                              <Tooltip title={a.last_auto_error}>
                                <Tag color="red" style={{ marginInlineEnd: 0 }}>上次失败</Tag>
                              </Tooltip>
                            ) : null}
                          </Space>
                        ) : (
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            进入作者页 · ⚡抓取 · 过滤快照
                          </Text>
                        )}
                      </Space>
                    }
                  />
                </Card>
              </List.Item>
            );
          }}
        />
      )}
      <div>
        <Button type="link" style={{ padding: 0 }} onClick={() => void load()}>
          重新加载作者列表
        </Button>
      </div>
    </Space>
  );
}

function SnapshotsView({
  authorFilter,
  onClearAuthorFilter,
  hallMap,
  refreshSignal,
  onChanged,
}: {
  authorFilter: { author_id: string; author_name: string } | null;
  onClearAuthorFilter: () => void;
  hallMap: Map<string, UserHallAuthor>;
  refreshSignal: number;
  onChanged: () => void;
}) {
  const navigate = useNavigate();
  const [rows, setRows] = useState<BloggerNote[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [authorName, setAuthorName] = useState("");
  const [userUrl, setUserUrl] = useState("");
  const [maxNotes, setMaxNotes] = useState(50);
  const [collecting, setCollecting] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pcAccounts = useMemo(() => accounts.filter((a) => a.platform === "xhs" && a.sub_type === "pc"), [accounts]);
  const pcAccountOptions = useMemo(
    () => pcAccounts.map((a) => ({ value: a.id, label: `${a.nickname || `PC ${a.id}`} · ${a.status}` })),
    [pcAccounts],
  );

  const load = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    setError(null);
    try {
      const r: Paginated<BloggerNote> = await fetchBloggerNotes({
        page: p,
        page_size: ps,
        author_id: authorFilter?.author_id || undefined,
      });
      setRows(r.items || []);
      setTotal(r.total || 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, authorFilter?.author_id]);

  useEffect(() => {
    void load(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshSignal, authorFilter?.author_id]);

  useEffect(() => {
    fetchAccounts("xhs").then((list) => {
      setAccounts(list || []);
      const first = (list || []).find((a) => a.sub_type === "pc");
      setAccountId((c) => c ?? first?.id ?? null);
    }).catch(() => {});
  }, []);

  async function collect() {
    if (!accountId) { message.error("请选择 PC 账号"); return; }
    if (!userUrl.trim()) { message.error("请填写作者主页链接"); return; }
    setCollecting(true);
    try {
      const r = await collectAuthorToBlogger({
        account_id: accountId,
        author_name: authorName.trim(),
        user_url: userUrl.trim(),
        max_notes: maxNotes,
      });
      message.success(`采集完成：新增 ${r.saved}，跳过 ${r.skipped}`);
      setSelectedIds([]);
      setPage(1);
      void load(1, pageSize);
      onChanged();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "采集失败");
    } finally {
      setCollecting(false);
    }
  }

  async function addSelectedToLibrary() {
    if (!selectedIds.length) { message.warning("请先勾选笔记"); return; }
    setAdding(true);
    try {
      const r = await addBloggerNotesToLibrary(selectedIds);
      message.success(`已复制到内容库：新增 ${r.created}，已存在 ${r.skipped}`);
      setSelectedIds([]);
      void load();
      onChanged();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "复制失败");
    } finally {
      setAdding(false);
    }
  }

  async function removeOne(id: number) {
    try {
      await deleteBloggerNote(id);
      message.success("已删除");
      setSelectedIds((s) => s.filter((x) => x !== id));
      void load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    }
  }

  const rowSelection = {
    selectedRowKeys: selectedIds,
    onChange: (keys: Key[]) => setSelectedIds(keys.map((k) => Number(k))),
  };

  const columns = [
    {
      title: "封面",
      dataIndex: "cover_url",
      width: 96,
      render: (url: string, r: BloggerNote) => (
        <Avatar shape="square" size={72} src={url || r.image_urls?.[0] || undefined}>图</Avatar>
      ),
    },
    {
      title: "标题 / 摘要",
      key: "title",
      render: (_: unknown, r: BloggerNote) => (
        <div style={{ maxWidth: 420 }}>
          <Text strong>{r.title || r.blogger_note_id}</Text>
          <Paragraph style={{ marginBottom: 0, color: "#888" }} ellipsis={{ rows: 2 }}>
            {r.content || "-"}
          </Paragraph>
          <Space size={4} wrap>
            {r.author_name ? (
              <a onClick={() => r.author_name && navigate(`/platforms/xhs/authors/${encodeURIComponent(r.author_name)}`)}>
                <Tag style={{ cursor: "pointer" }}>{r.author_name}</Tag>
              </a>
            ) : null}
            {(() => {
              const h = r.author_name ? hallMap.get(r.author_name) : undefined;
              if (!h) return null;
              return (
                <Space size={4} wrap>
                  {h.tracked ? <Tag color="green">名人堂·追踪</Tag> : <Tag color="cyan">名人堂</Tag>}
                  {h.author_id ? <Tag color="blue">主页已识别</Tag> : null}
                </Space>
              );
            })()}
            {r.in_content_library ? <Tag color="green">已在内容库</Tag> : <Tag>未入库</Tag>}
          </Space>
        </div>
      ),
    },
    {
      title: "媒体",
      key: "media",
      width: 120,
      render: (_: unknown, r: BloggerNote) => (
        <Space direction="vertical" size={4}>
          <Text type="secondary" style={{ fontSize: 12 }}>图 {r.image_urls?.length || 0}</Text>
          {r.video_url ? <Tag color="blue">视频</Tag> : null}
        </Space>
      ),
    },
    {
      title: "操作",
      key: "ops",
      width: 280,
      render: (_: unknown, r: BloggerNote) => (
        <Space>
          {r.author_name ? (
            <Button size="small" icon={<UserOutlined />} onClick={() => navigate(`/platforms/xhs/authors/${encodeURIComponent(r.author_name)}`)}>作者页</Button>
          ) : null}
          {r.author_id ? (
            <Button size="small" href={buildAuthorProfileUrl(r.author_id)} target="_blank">主页</Button>
          ) : null}
          {r.note_url ? (
            <Button size="small" href={r.note_url} target="_blank" icon={<SearchOutlined />}>原笔记</Button>
          ) : null}
          <Popconfirm title="删除该条博主笔记？" onConfirm={() => void removeOne(r.id)}>
            <Button size="small" danger icon={<DeleteOutlined />}>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {authorFilter ? (
        <Alert
          type="info"
          showIcon
          message={`已按作者过滤：${authorFilter.author_name || authorFilter.author_id}`}
          action={<Button size="small" onClick={onClearAuthorFilter}>清除</Button>}
        />
      ) : null}
      <Card title={<Space><Title level={5} style={{ margin: 0 }}>主页笔记快照采集</Title><Tag>{total} 条</Tag></Space>}>
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
        <Row gutter={12} align="bottom">
          <Col span={5}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>PC 账号</div>
            <Select style={{ width: "100%" }} placeholder="选择账号" value={accountId} options={pcAccountOptions} onChange={setAccountId} />
          </Col>
          <Col span={8}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>作者主页链接</div>
            <Input placeholder="https://www.xiaohongshu.com/user/profile/..." value={userUrl} onChange={(e) => setUserUrl(e.target.value)} />
          </Col>
          <Col span={3}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>作者名（可选）</div>
            <Input value={authorName} onChange={(e) => setAuthorName(e.target.value)} />
          </Col>
          <Col span={3}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>上限</div>
            <InputNumber min={1} max={200} value={maxNotes} onChange={(v) => setMaxNotes(Number(v || 50))} style={{ width: "100%" }} />
          </Col>
          <Col span={5}>
            <Space>
              <Button type="primary" icon={<InboxOutlined />} loading={collecting} onClick={() => void collect()}>
                采集到快照
              </Button>
              <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card
        title={
          <Space>
            <Checkbox
              checked={selectedIds.length > 0 && selectedIds.length === rows.length}
              indeterminate={selectedIds.length > 0 && selectedIds.length < rows.length}
              onChange={(e) => setSelectedIds(e.target.checked ? rows.map((r) => r.id) : [])}
            >
              全选本页
            </Checkbox>
            <Text type="secondary">已选 {selectedIds.length}</Text>
          </Space>
        }
        extra={
          <Button type="primary" icon={<DatabaseOutlined />} disabled={!selectedIds.length} loading={adding} onClick={() => void addSelectedToLibrary()}>
            复制到内容库
          </Button>
        }
      >
        <Table
          rowKey="id"
          loading={loading}
          rowSelection={rowSelection}
          dataSource={rows}
          columns={columns}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps); },
          }}
        />
        {rows.length === 0 && !loading ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有快照笔记，粘贴作者主页链接采集" />
        ) : null}
      </Card>
    </Space>
  );
}

function PickupView({ onImported }: { onImported: () => void }) {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [userUrl, setUserUrl] = useState("");
  const [items, setItems] = useState<XhsSearchNote[]>([]);
  const [homeTotal, setHomeTotal] = useState<number | null>(null);
  const [nextCursor, setNextCursor] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [importing, setImporting] = useState(false);
  const loadedRef = useRef(0);
  const loadingMoreRef = useRef(false);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const [skipped, setSkipped] = useState({ inLibrary: 0, ignored: 0 });
  const [ignoredTotal, setIgnoredTotal] = useState(0);
  const [ignoredOpen, setIgnoredOpen] = useState(false);
  const [ignoredItems, setIgnoredItems] = useState<IgnoredNote[]>([]);
  const [ignoredPage, setIgnoredPage] = useState(1);
  const [ignoredLoading, setIgnoredLoading] = useState(false);

  const pcAccountOptions = useMemo(
    () => accounts.filter((a) => a.platform === "xhs" && a.sub_type === "pc").map((a) => ({
      value: a.id,
      label: `${a.nickname || `PC ${a.id}`} · ${a.status}`,
    })),
    [accounts],
  );

  useEffect(() => {
    fetchAccounts("xhs").then((list) => {
      setAccounts(list || []);
      const first = (list || []).find((a) => a.sub_type === "pc");
      setAccountId((c) => c ?? first?.id ?? null);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    fetchIgnoredNotes({ page: 1, page_size: 1 })
      .then((r) => setIgnoredTotal(r.total || 0))
      .catch(() => {});
  }, []);

  const loadIgnored = async (p = ignoredPage, ps = 24) => {
    setIgnoredLoading(true);
    try {
      const r = await fetchIgnoredNotes({ page: p, page_size: ps });
      setIgnoredItems(r.items || []);
      setIgnoredTotal(r.total || 0);
      setIgnoredPage(p);
    } catch {
      message.error("加载已忽略列表失败");
    } finally {
      setIgnoredLoading(false);
    }
  };

  const openIgnored = () => {
    setIgnoredOpen(true);
    void loadIgnored(1);
  };

  const restoreOne = async (noteId: string) => {
    try {
      await unignoreNote(noteId);
      setIgnoredItems((prev) => prev.filter((x) => x.note_id !== noteId));
      setIgnoredTotal((c) => Math.max(0, c - 1));
      message.success("已恢复该笔记");
    } catch (e) {
      message.error(e instanceof Error ? e.message : "恢复失败");
    }
  };

  const ignoreOne = async (noteId: string) => {
    try {
      await ignoreNote(noteId);
      setItems((prev) => prev.filter((i) => i.note_id !== noteId));
      setSelectedIds((prev) => prev.filter((x) => x !== noteId));
      setIgnoredTotal((c) => c + 1);
      message.success("已忽略，可在「已忽略」列表恢复");
    } catch (e) {
      message.error(e instanceof Error ? e.message : "忽略失败");
    }
  };

  const applyPage = (r: Awaited<ReturnType<typeof crawlUserNotesPage>>, append: boolean) => {
    setItems((prev) => (append ? [...prev, ...r.items] : r.items));
    setHomeTotal(r.home_note_total ?? null);
    setNextCursor(r.next_cursor || "");
    setHasMore(Boolean(r.has_more));
    setSkipped((prev) =>
      append
        ? {
            inLibrary: prev.inLibrary + (r.skipped_in_library || 0),
            ignored: prev.ignored + (r.skipped_ignored || 0),
          }
        : { inLibrary: r.skipped_in_library || 0, ignored: r.skipped_ignored || 0 },
    );
    loadedRef.current = append ? loadedRef.current + r.items.length : r.items.length;
  };

  const browse = async () => {
    if (!accountId) { message.error("请选择 PC 账号"); return; }
    if (!userUrl.trim()) { message.error("请填写作者主页链接"); return; }
    setLoading(true);
    try {
      const r = await crawlUserNotesPage({ account_id: accountId, user_url: userUrl.trim(), cursor: "" });
      applyPage(r, false);
      setSelectedIds([]);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "浏览主页笔记失败");
    } finally {
      setLoading(false);
    }
  };

  const loadMore = async () => {
    if (!accountId || !nextCursor || loadingMoreRef.current) return;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    try {
      const r = await crawlUserNotesPage({ account_id: accountId, user_url: userUrl.trim(), cursor: nextCursor });
      applyPage(r, true);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载更多失败");
    } finally {
      loadingMoreRef.current = false;
      setLoadingMore(false);
    }
  };

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el || !hasMore) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) void loadMore();
      },
      { rootMargin: "300px 0px" },
    );
    observer.observe(el);
    return () => observer.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasMore, loadingMore, nextCursor]);

  const selectedItems = useMemo(() => items.filter((i) => selectedIds.includes(i.note_id)), [items, selectedIds]);

  const toggleOne = (noteId: string, checked: boolean) => {
    setSelectedIds((prev) => {
      if (checked) {
        if (prev.length >= IMPORT_LIMIT) {
          message.warning(`单次最多选择 ${IMPORT_LIMIT} 篇`);
          return prev;
        }
        return prev.includes(noteId) ? prev : [...prev, noteId];
      }
      return prev.filter((x) => x !== noteId);
    });
  };

  const importSelected = async () => {
    if (!accountId) { message.error("请选择 PC 账号"); return; }
    if (!selectedItems.length) { message.warning("请先勾选笔记"); return; }
    if (selectedItems.length > IMPORT_LIMIT) {
      message.error(`单次最多抓取 ${IMPORT_LIMIT} 篇，当前已选 ${selectedItems.length} 篇`);
      return;
    }
    setImporting(true);
    try {
      const r = await importUserNotes({ account_id: accountId, items: selectedItems });
      message.success(`抓取完成：入库 ${r.created}，跳过已存在 ${r.skipped}${r.failed ? `，失败 ${r.failed}` : ""}`);
      if (r.errors?.length) {
        message.warning(`部分失败：${r.errors.slice(0, 3).map((x) => x.error).join("；")}`);
      }
      setSelectedIds([]);
      onImported();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "抓取所选失败");
    } finally {
      setImporting(false);
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card title={<Space><Title level={5} style={{ margin: 0 }}>主页笔记选择性抓取</Title><Tag>单次上限 {IMPORT_LIMIT}</Tag></Space>}>
        <Row gutter={12} align="bottom">
          <Col span={5}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>PC 账号</div>
            <Select style={{ width: "100%" }} placeholder="选择账号" value={accountId} options={pcAccountOptions} onChange={setAccountId} />
          </Col>
          <Col span={12}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>作者主页链接</div>
            <Input.Search
              placeholder="https://www.xiaohongshu.com/user/profile/..."
              value={userUrl}
              onChange={(e) => setUserUrl(e.target.value)}
              enterButton="浏览主页"
              loading={loading}
              onSearch={() => void browse()}
            />
          </Col>
          <Col span={7}>
            <Space wrap>
              {typeof homeTotal === "number" ? <Tag color="blue">主页笔记 {homeTotal}</Tag> : null}
              {skipped.inLibrary > 0 ? <Tag>已在库跳过 {skipped.inLibrary}</Tag> : null}
              {skipped.ignored > 0 ? <Tag color="orange">已忽略跳过 {skipped.ignored}</Tag> : null}
              <Button size="small" icon={<EyeInvisibleOutlined />} onClick={openIgnored}>
                已忽略 {ignoredTotal}
              </Button>
              <Text type="secondary">已加载 {items.length} 篇 · 已选 {selectedIds.length}</Text>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card
        title={
          <Space>
            <Checkbox
              checked={items.length > 0 && selectedIds.length === items.length}
              indeterminate={selectedIds.length > 0 && selectedIds.length < items.length}
              onChange={(e) => {
                if (e.target.checked) {
                  const next = items.slice(0, IMPORT_LIMIT).map((i) => i.note_id);
                  if (items.length > IMPORT_LIMIT) {
                    message.warning(`单次最多选择 ${IMPORT_LIMIT} 篇，已自动选择前 ${IMPORT_LIMIT} 篇`);
                  }
                  setSelectedIds(next);
                } else {
                  setSelectedIds([]);
                }
              }}
            >
              全选本页
            </Checkbox>
            <Text type="secondary">已选 {selectedIds.length}/{items.length}</Text>
          </Space>
        }
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void browse()} loading={loading}>
              重新浏览
            </Button>
            <Button type="primary" icon={<ThunderboltOutlined />} disabled={!selectedIds.length} loading={importing} onClick={() => void importSelected()}>
              抓取所选
            </Button>
          </Space>
        }
      >
        {items.length === 0 && !loading ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="粘贴作者主页链接后点击「浏览主页」，勾选需要的笔记再抓取" />
        ) : (
          <>
            <List
              grid={{ gutter: 12, xs: 1, sm: 2, md: 3, lg: 4 }}
              dataSource={items}
              renderItem={(note) => (
                <List.Item>
                  <Card
                    size="small"
                    cover={
                      note.cover_url ? (
                        <Avatar shape="square" size={120} style={{ width: "100%", objectFit: "cover" }} src={note.cover_url}>
                          图
                        </Avatar>
                      ) : null
                    }
                    actions={[
                      <Checkbox
                        key="pick"
                        checked={selectedIds.includes(note.note_id)}
                        onChange={(e) => toggleOne(note.note_id, e.target.checked)}
                      >
                        选择
                      </Checkbox>,
                      note.note_url ? (
                        <a key="open" href={note.note_url} target="_blank" rel="noreferrer">
                          <SearchOutlined /> 原文
                        </a>
                      ) : null,
                      <Button
                        key="ignore"
                        type="text"
                        size="small"
                        title="忽略该笔记，后续浏览不再展示"
                        icon={<EyeInvisibleOutlined />}
                        onClick={() => void ignoreOne(note.note_id)}
                      >
                        忽略
                      </Button>,
                    ]}
                  >
                    <Card.Meta
                      title={<Text strong ellipsis>{note.title || note.note_id}</Text>}
                      description={
                        <Space direction="vertical" size={0}>
                          <Text type="secondary" style={{ fontSize: 12 }}>{note.author_name || "-"}</Text>
                          <Paragraph style={{ marginBottom: 0, color: "#888" }} ellipsis={{ rows: 2 }}>
                            {note.content || "-"}
                          </Paragraph>
                        </Space>
                      }
                    />
                  </Card>
                </List.Item>
              )}
            />
            {hasMore ? (
              <div ref={sentinelRef} style={{ textAlign: "center", marginTop: 12, minHeight: 40 }}>
                {loadingMore ? (
                  <Spin />
                ) : (
                  <Button onClick={() => void loadMore()}>加载更多</Button>
                )}
              </div>
            ) : items.length > 0 ? (
              <div style={{ textAlign: "center", marginTop: 12, color: "#999" }}>
                已加载全部 {items.length} 篇
              </div>
            ) : null}
          </>
        )}
      </Card>

      <Drawer
        title={`已忽略笔记（${ignoredTotal}）`}
        open={ignoredOpen}
        onClose={() => setIgnoredOpen(false)}
        width={520}
      >
        {ignoredItems.length === 0 && !ignoredLoading ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无已忽略的笔记" />
        ) : (
          <List
            dataSource={ignoredItems}
            loading={ignoredLoading}
            pagination={{
              current: ignoredPage,
              pageSize: 24,
              total: ignoredTotal,
              showSizeChanger: false,
              onChange: (p, ps) => void loadIgnored(p, ps),
            }}
            renderItem={(n) => (
              <List.Item
                actions={[
                  <Button key="restore" size="small" icon={<UndoOutlined />} onClick={() => void restoreOne(n.note_id)}>
                    恢复
                  </Button>,
                ]}
              >
                <List.Item.Meta
                  avatar={
                    n.cover_url ? (
                      <Avatar shape="square" size={56} src={n.cover_url}>
                        图
                      </Avatar>
                    ) : (
                      <Avatar shape="square" size={56}>
                        <EyeInvisibleOutlined />
                      </Avatar>
                    )
                  }
                  title={
                    <Space size={4} wrap>
                      <Text ellipsis style={{ maxWidth: 300 }}>
                        {n.title || n.note_id}
                      </Text>
                      {n.in_library ? <Tag color="green">已在库</Tag> : <Tag>未入库</Tag>}
                    </Space>
                  }
                  description={
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {n.author_name || "-"}{n.created_at ? ` · ${n.created_at.slice(0, 10)}` : ""}
                    </Text>
                  }
                />
              </List.Item>
            )}
          />
        )}
      </Drawer>
    </Space>
  );
}

export function AuthorHubPage({ defaultTab = "authors" }: { defaultTab?: HubTab }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const [tab, setTab] = useState<HubTab>(
    tabParam === "snapshots" || tabParam === "pickup" || tabParam === "authors" ? tabParam : defaultTab,
  );
  const [authorFilter, setAuthorFilter] = useState<{ author_id: string; author_name: string } | null>(null);
  const [hallMap, setHallMap] = useState<Map<string, UserHallAuthor>>(new Map());
  const [snapshotRefresh, setSnapshotRefresh] = useState(0);
  const [authorsRefresh, setAuthorsRefresh] = useState(0);

  const loadHallMap = useCallback(async () => {
    try {
      const map = new Map<string, UserHallAuthor>();
      for (let p = 1; p <= 3; p += 1) {
        const r = await fetchUserHall({ page: p, page_size: 100, platform: "xhs" });
        for (const a of r.items || []) map.set(a.author_name, a);
        if ((r.items || []).length < 100) break;
      }
      setHallMap(map);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    void loadHallMap();
  }, [loadHallMap, authorsRefresh]);

  const changeTab = (next: HubTab) => {
    setTab(next);
    setSearchParams(next === "authors" ? {} : { tab: next }, { replace: true });
  };

  const onFilterAuthor = (authorId: string, authorName: string) => {
    setAuthorFilter({ author_id: authorId, author_name: authorName });
    changeTab("snapshots");
  };

  const onLibraryChanged = useCallback(() => {
    setSnapshotRefresh((s) => s + 1);
    setAuthorsRefresh((s) => s + 1);
  }, []);

  return (
    <div style={{ padding: 24 }}>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>
            作者资产中心
          </Title>
          <Text type="secondary">名人堂作者卡片、主页笔记快照与选择性抓取统一入口</Text>
        </Col>
        <Col>
          <Segmented
            value={tab}
            onChange={(v) => changeTab(v as HubTab)}
            options={[
              { label: "作者卡片（名人堂）", value: "authors" },
              { label: "主页笔记快照（博主库）", value: "snapshots" },
              { label: "主页抓取", value: "pickup" },
            ]}
          />
        </Col>
      </Row>

      {tab === "authors" ? (
        <AuthorsView key={authorsRefresh} onFilterAuthor={onFilterAuthor} onAuthorsChanged={() => setAuthorsRefresh((s) => s + 1)} />
      ) : null}
      {tab === "snapshots" ? (
        <SnapshotsView
          authorFilter={authorFilter}
          onClearAuthorFilter={() => setAuthorFilter(null)}
          hallMap={hallMap}
          refreshSignal={snapshotRefresh}
          onChanged={onLibraryChanged}
        />
      ) : null}
      {tab === "pickup" ? <PickupView onImported={onLibraryChanged} /> : null}
    </div>
  );
}

export { AuthorHubPage as XhsAuthorHubPage };
export default AuthorHubPage;
