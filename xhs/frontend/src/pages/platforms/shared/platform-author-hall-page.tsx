import { SearchOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { Card, Col, Empty, Input, List, Progress, Row, Space, Spin, Tag, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchUserHall } from "../../../lib/api";
import { formatDate } from "../../../lib/datetime";
import type { Paginated, UserHallAuthor } from "../../../types";

const { Text } = Typography;

type Props = {
  platform: "ins" | "x" | "weibo";
  eyebrow: string;
  title: string;
  description: string;
  emptyText: string;
  accent: string;
};

export function PlatformAuthorHallPage({ platform, eyebrow, title, description, emptyText, accent }: Props) {
  const [authors, setAuthors] = useState<UserHallAuthor[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 24;

  const load = useCallback(
    async (nextPage: number, q: string) => {
      setLoading(true);
      try {
        const data: Paginated<UserHallAuthor> = await fetchUserHall({
          page: nextPage,
          page_size: pageSize,
          platform,
          ...(q ? { q } : {}),
        });
        setAuthors(data.items);
        setTotal(data.total);
      } catch {
        setAuthors([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
    },
    [platform],
  );

  useEffect(() => {
    void load(page, search);
  }, [page, load, search]);

  return (
    <div>
      <PageHeader eyebrow={eyebrow} title={title} description={description} />

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={24} sm={12} md={8}>
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder="搜索作者名"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </Col>
        <Col xs={24} sm={12} md={4}>
          <Space>
            <ThunderboltOutlined />
            <Text type="secondary">共 {total} 位作者</Text>
          </Space>
        </Col>
      </Row>

      <Spin spinning={loading}>
        {authors.length === 0 && !loading ? (
          <Empty description={emptyText} />
        ) : (
          <List
            grid={{ gutter: 12, xs: 2, sm: 3, md: 4, lg: 6 }}
            dataSource={authors}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: false,
              onChange: (next) => setPage(next),
            }}
            renderItem={(author) => {
              const homeTotal = author.home_total;
              const recorded = author.note_count;
              const showProgress = typeof homeTotal === "number" && homeTotal > 0 && recorded < homeTotal;
              return (
                <List.Item>
                  <Card hoverable size="small">
                    <Card.Meta
                      title={
                        <Space direction="vertical" size={2} style={{ width: "100%" }}>
                          <Text strong ellipsis title={author.author_name}>
                            {author.author_name}
                          </Text>
                          <Space size={4} wrap>
                            <Tag color={accent}>{recorded} 篇已入库</Tag>
                            {typeof homeTotal === "number" && homeTotal > 0 && <Tag>主页 {homeTotal}</Tag>}
                          </Space>
                        </Space>
                      }
                      description={
                        <Space direction="vertical" size={4} style={{ width: "100%" }}>
                          {showProgress && (
                            <Progress
                              size="small"
                              percent={Math.min(100, Math.round((recorded / (homeTotal || 1)) * 100))}
                              format={() => `${recorded}/${homeTotal}`}
                            />
                          )}
                          <Text type="secondary" style={{ fontSize: 11 }}>
                            最近作品：
                            {author.last_note_at ? formatDate(author.last_note_at) : "—"}
                          </Text>
                        </Space>
                      }
                    />
                  </Card>
                </List.Item>
              );
            }}
          />
        )}
      </Spin>
    </div>
  );
}
