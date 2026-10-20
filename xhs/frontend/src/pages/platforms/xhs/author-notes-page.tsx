import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  Empty,
  Image,
  List,
  message,
  Row,
  Space,
  Statistic,
  Tag,
  Typography,
} from "antd";
import {
  CloudUploadOutlined,
  DatabaseOutlined,
  LeftOutlined,
  ReloadOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";

import { collectAuthorNotes, fetchAuthorNotes, fetchUserHall } from "../../../lib/api";
import type { SavedNote } from "../../../types";

const { Title, Text } = Typography;

export function AuthorNotesPage() {
  const navigate = useNavigate();
  const { authorName = "" } = useParams<{ authorName: string }>();
  const author = decodeURIComponent(authorName);

  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(24);
  const [loading, setLoading] = useState(false);
  const [collecting, setCollecting] = useState(false);
  const [authorId, setAuthorId] = useState("");
  const [avatar, setAvatar] = useState("");
  const [cloudCount, setCloudCount] = useState(0);

  const load = useCallback(
    async (p = page, ps = pageSize, opts?: { silent?: boolean }) => {
      const silent = opts?.silent ?? false;
      if (!author) return;
      if (!silent) setLoading(true);
      try {
        const r = await fetchAuthorNotes(author, { page: p, page_size: ps });
        setNotes(r.items || []);
        setTotal(r.total || 0);
        setCloudCount((r.items || []).filter((n) => n.cloud_marked).length);
        const fromNote = (r.items || []).map((n) => n.author_id || "").find((x) => !!x);
        if (fromNote) setAuthorId(fromNote);
      } catch {
        if (!silent) message.error("加载该作者笔记失败");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [author, page, pageSize],
  );

  useEffect(() => {
    void load(1, pageSize);
    // resolve author meta from user hall
    void (async () => {
      try {
        const r = await fetchUserHall({ page: 1, page_size: 100, q: author, platform: "xhs" });
        const hit = (r.items || []).find((a) => a.author_name === author) || (r.items || [])[0];
        if (hit) {
          setAuthorId(hit.author_id || "");
          setAvatar(hit.author_avatar || "");
        }
      } catch {
        /* ignore */
      }
    })();
  }, [author, pageSize]);

  // poll every 15s to pick up newly saved notes; skip when tab hidden
  useEffect(() => {
    const tick = () => {
      if (document.hidden) return;
      void load(page, pageSize, { silent: true });
    };
    const onVisibility = () => {
      if (!document.hidden) tick();
    };
    const timer = window.setInterval(tick, 15000);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [load, page, pageSize]);

  const collect = async () => {
    if (!author) return;
    setCollecting(true);
    try {
      const r = await collectAuthorNotes(author, { max_notes: 100, time_sleep: 0.4 });
      if (r.error && r.fetched === 0) {
        message.error(
          `抓取失败：${r.error}${r.author_id ? "" : "（缺少作者 ID，请先在发现页搜索并保存一条该作者笔记）"}`,
        );
      } else {
        message.success(
          `已抓取 ${r.fetched} 篇并入库 ${r.saved_count} 篇（${r.pages} 页）${r.error ? `，部分失败：${r.error}` : ""}`,
        );
        if (r.author_id) setAuthorId(r.author_id);
      }
      await load(page, pageSize);
    } catch (e: unknown) {
      const detail =
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        (e instanceof Error ? e.message : "抓取失败");
      message.error(detail);
    } finally {
      setCollecting(false);
    }
  };

  return (
    <div style={{ padding: 24 }}>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Space align="center" size={12}>
            <Button icon={<LeftOutlined />} onClick={() => navigate("/platforms/xhs/user-hall")}>
              名人堂
            </Button>
            <Avatar src={avatar || undefined} size={40}>
              {author.slice(0, 1)}
            </Avatar>
            <div>
              <Title level={4} style={{ margin: 0 }}>
                {author || "作者"}
              </Title>
              <Space size={8}>
                <Text type="secondary">已入库 {total} 篇</Text>
                {authorId ? (
                  <Typography.Link
                    href={`https://www.xiaohongshu.com/user/profile/${authorId}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Tag color="blue" style={{ cursor: "pointer" }}>主页 ID {authorId}</Tag>
                  </Typography.Link>
                ) : (
                  <Tag>缺少主页 ID</Tag>
                )}
                <Tag color="green">云存储 {cloudCount}</Tag>
              </Space>
            </div>
          </Space>
        </Col>
        <Col>
          <Space>
            <Button
              type="primary"
              icon={<ThunderboltOutlined spin={collecting} />}
              loading={collecting}
              onClick={() => void collect()}
            >
              抓取该作者主页笔记
            </Button>
            <Button icon={<DatabaseOutlined />} onClick={() => navigate(`/platforms/xhs/library?author=${encodeURIComponent(author)}`)}>
              内容库筛选
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading} />
          </Space>
        </Col>
      </Row>

      {!authorId && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="尚未识别该作者主页 ID"
          description="请先在「笔记发现」搜索该作者并保存一条笔记（详情含 user.user_id），或直接点上方「抓取」尝试从已入库笔记回溯 ID。"
        />
      )}

      <Card loading={loading}>
        {notes.length === 0 && !loading ? (
          <Empty description="该作者名下暂无已入库笔记。点上方「抓取该作者主页笔记」开始采集。" />
        ) : (
          <List
            grid={{ gutter: 16, xs: 1, sm: 2, md: 3, lg: 4 }}
            dataSource={notes}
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
            renderItem={(n) => {
              const cover = n.cover_url || n.asset_urls?.[0] || "";
              return (
                <List.Item>
                  <Card
                    size="small"
                    cover={
                      cover ? (
                        <Image
                          src={cover}
                          alt={n.title}
                          referrerPolicy="no-referrer"
                          style={{ aspectRatio: "1/1", objectFit: "cover", width: "100%" }}
                          preview={false}
                        />
                      ) : (
                        <div
                          style={{
                            aspectRatio: "1/1",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            background: "#141414",
                            color: "rgba(255,255,255,.25)",
                          }}
                        >
                          无封面
                        </div>
                      )
                    }
                    actions={[
                      n.cloud_marked ? (
                        <Tag key="c" color="green" style={{ border: "none" }}>
                          云存储
                        </Tag>
                      ) : (
                        <Tag key="c" style={{ border: "none" }}>
                          未云转存
                        </Tag>
                      ),
                      n.stb_pushed ? (
                        <Tag key="s" color="purple" style={{ border: "none" }}>
                          STB
                        </Tag>
                      ) : (
                        <span key="s" style={{ fontSize: 12, color: "rgba(255,255,255,.45)" }}>
                          未推 STB
                        </span>
                      ),
                    ]}
                  >
                    <Card.Meta
                      title={
                        <Text ellipsis style={{ fontSize: 13 }}>
                          {n.title || n.note_id}
                        </Text>
                      }
                      description={
                        <Space direction="vertical" size={2}>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            {n.author_name || author}
                          </Text>
                          <Space size={8}>
                            <CloudUploadOutlined style={{ fontSize: 12 }} />
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {(n.asset_urls || []).length} 素材
                            </Text>
                          </Space>
                        </Space>
                      }
                    />
                  </Card>
                </List.Item>
              );
            }}
          />
        )}
      </Card>
    </div>
  );
}

export default AuthorNotesPage;
