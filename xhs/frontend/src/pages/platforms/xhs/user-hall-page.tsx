import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Button,
  Card,
  Col,
  Empty,
  List,
  message,
  Row,
  Space,
  Statistic,
  Tag,
  Typography,
} from "antd";
import { DatabaseOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";
import type { UserHallAuthor } from "../../../types";
import { collectAuthorNotes, fetchUserHall } from "../../../lib/api";

const { Title, Text } = Typography;

export function UserHallPage() {
  const navigate = useNavigate();
  const [authors, setAuthors] = useState<UserHallAuthor[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(24);
  const [loading, setLoading] = useState(false);
  const [collecting, setCollecting] = useState<string | null>(null);

  const load = async (p = page, ps = pageSize) => {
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
  };

  useEffect(() => {
    void load(1, pageSize);
  }, []);

  const openAuthorPage = (author: string) => {
    navigate(`/platforms/xhs/authors/${encodeURIComponent(author)}`);
  };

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
    <div style={{ padding: 24 }}>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>
            采集用户名人堂
          </Title>
          <Text type="secondary">
            点击作者进入该用户名下笔记；「⚡」一键抓取主页全部笔记并入库
          </Text>
        </Col>
        <Col>
          <Space>
            <Button icon={<DatabaseOutlined />} onClick={() => navigate("/platforms/xhs/blogger")}>
              博主库
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
          </Space>
        </Col>
      </Row>

      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={8}>
          <Card size="small">
            <Statistic title="作者数" value={total} />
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
          renderItem={(a) => (
            <List.Item>
              <Card
                hoverable
                size="small"
                onClick={() => openAuthorPage(a.author_name)}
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
                ]}
              >
                <Card.Meta
                  title={
                    <Space direction="vertical" size={0}>
                      <Text strong ellipsis style={{ maxWidth: 140 }}>
                        {a.author_name}
                      </Text>
                      {a.tracked ? <Tag color="green">自动追踪</Tag> : null}
                      {a.author_id ? (
                        <a
                          href={`https://www.xiaohongshu.com/user/profile/${a.author_id}`}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(e) => e.stopPropagation()}
                        >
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
                        {a.home_total != null ? `主页共 ${a.home_total} 篇` : "主页总笔记数未采集"}
                        <Text type="secondary" style={{ marginLeft: 8, fontSize: 12 }}>
                          已入库 {a.note_count} 篇
                        </Text>
                      </Text>
                      {collecting === a.author_name ? (
                        <Text type="warning">抓取中…</Text>
                      ) : (
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          进入作者页 · ⚡抓取
                        </Text>
                      )}
                    </Space>
                  }
                />
              </Card>
            </List.Item>
          )}
        />
      )}
    </div>
  );
}

export { UserHallPage as XhsUserHallPage };
export default UserHallPage;
