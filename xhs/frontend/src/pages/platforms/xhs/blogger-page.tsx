import { DeleteOutlined, ReloadOutlined, SearchOutlined, InboxOutlined, DatabaseOutlined, TrophyOutlined, UserOutlined } from "@ant-design/icons";
import {
  Alert, Avatar, Button, Card, Checkbox, Col, Empty, Form, Input, InputNumber, message, Popconfirm, Row, Select, Space, Table, Tag, Typography,
} from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Key } from "react";

import {
  addBloggerNotesToLibrary,
  collectAuthorToBlogger,
  deleteBloggerNote,
  fetchAccounts,
  fetchBloggerNotes,
  fetchUserHall,
} from "../../../lib/api";
import type { BloggerNote, Paginated, PlatformAccount, UserHallAuthor } from "../../../types";

const { Title, Text, Paragraph } = Typography;

export function XhsBloggerPage() {
  const navigate = useNavigate();
  const [rows, setRows] = useState<BloggerNote[]>([]);
  const [hallMap, setHallMap] = useState<Map<string, UserHallAuthor>>(new Map());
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
      const r: Paginated<BloggerNote> = await fetchBloggerNotes({ page: p, page_size: ps });
      setRows(r.items || []);
      setTotal(r.total || 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => {
    void load();
    fetchAccounts("xhs").then((list) => {
      setAccounts(list || []);
      const first = (list || []).find((a) => a.sub_type === "pc");
      setAccountId((c) => c ?? first?.id ?? null);
    }).catch(() => {});
    void (async () => {
      try {
        const map = new Map<string, UserHallAuthor>();
        for (let p = 1; p <= 3; p += 1) {
          const r = await fetchUserHall({ page: p, page_size: 100, platform: "xhs" });
          for (const a of r.items || []) map.set(a.author_name, a);
          if ((r.items || []).length < 100) break;
        }
        setHallMap(map);
      } catch { /* ignore */ }
    })();
  }, [load]);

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
        <Avatar shape="square" size={72} src={url || r.image_urls?.[0] || undefined}>
          图
        </Avatar>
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
            <Button size="small" href={`https://www.xiaohongshu.com/user/profile/${r.author_id}`} target="_blank">主页</Button>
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
      <Card title={<Space><Title level={5} style={{ margin: 0 }}>博主库</Title><Tag>{total} 条</Tag></Space>}>
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
        <Row gutter={12} align="bottom">
          <Col span={5}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>PC 账号</div>
            <Select
              style={{ width: "100%" }}
              placeholder="选择账号"
              value={accountId}
              options={pcAccountOptions}
              onChange={setAccountId}
            />
          </Col>
          <Col span={8}>
            <div style={{ marginBottom: 4, color: "#888", fontSize: 12 }}>作者主页链接</div>
            <Input
              placeholder="https://www.xiaohongshu.com/user/profile/..."
              value={userUrl}
              onChange={(e) => setUserUrl(e.target.value)}
            />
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
                采集到博主库
              </Button>
              <Button icon={<TrophyOutlined />} onClick={() => navigate("/platforms/xhs/user-hall")}>名人堂</Button>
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
          <Button
            type="primary"
            icon={<DatabaseOutlined />}
            disabled={!selectedIds.length}
            loading={adding}
            onClick={() => void addSelectedToLibrary()}
          >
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
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有博主笔记，粘贴作者主页链接采集" />
        ) : null}
      </Card>
    </Space>
  );
}
