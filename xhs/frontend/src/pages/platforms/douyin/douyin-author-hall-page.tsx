import { SearchOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { Card, Col, Empty, Input, List, Progress, Row, Space, Spin, Tag, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchUserHall } from "../../../lib/api";
import { formatDate } from "../../../lib/datetime";
import type { Paginated, UserHallAuthor } from "../../../types";

const { Text } = Typography;

export function DouyinAuthorHallPage() {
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
          platform: "douyin",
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
    [],
  );

  useEffect(() => {
    void load(page, search);
  }, [page, load, search]);

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="抖音名人堂"
        description="按已入库作品数聚合的抖音作者榜，点击作者查看其全部作品。"
      />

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
          <Empty description="暂无抖音作者。采集带作者名的作品后会自动出现在这里。" />
        ) : (
          <List
            grid={{ gutter: 12, xs: 2, sm: 3, md: 4, lg: 6 }}
            dataSource={authors}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: false,
              onChange: (p, ps) => {
                setPage(p);
                void load(p, search);
                if (ps !== pageSize) setPage(p);
              },
            }}
            renderItem={(a) => {
              const homeTotal = a.home_total;
              const recorded = a.note_count;
              const showProgress =
                typeof homeTotal === "number" && homeTotal > 0 && recorded < homeTotal;
              return (
                <List.Item>
                  <Card hoverable size="small">
                    <Card.Meta
                      title={
                        <Space direction="vertical" size={2} style={{ width: "100%" }}>
                          <Text strong ellipsis title={a.author_name}>
                            {a.author_name}
                          </Text>
                          <Space size={4} wrap>
                            <Tag color="blue">{recorded} 篇已入库</Tag>
                            {typeof homeTotal === "number" && homeTotal > 0 && (
                              <Tag>主页 {homeTotal}</Tag>
                            )}
                          </Space>
                        </Space>
                      }
                      description={
                        <Space direction="vertical" size={4} style={{ width: "100%" }}>
                          {showProgress && (
                            <Progress
                              size="small"
                              percent={Math.min(
                                100,
                                Math.round((recorded / (homeTotal || 1)) * 100),
                              )}
                              format={() => `${recorded}/${homeTotal}`}
                            />
                          )}
                          <Text type="secondary" style={{ fontSize: 11 }}>
                            最近作品：{a.last_note_at ? formatDate(a.last_note_at) : "—"}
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
