import {
  DatabaseOutlined,
  HeartOutlined,
  PlaySquareOutlined,
  SafetyCertificateOutlined,
  TeamOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { Button, Card, Col, Empty, List, Row, Statistic, Typography } from "antd";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchDouyinOverview, type DouyinOverview } from "../../../lib/api";

const { Text } = Typography;

const fallbackOverview: DouyinOverview = {
  platform: "douyin",
  today_crawls: 0,
  saved_notes: 0,
  video_count: 0,
  image_count: 0,
  healthy_accounts: 0,
  at_risk_accounts: 0,
  total_engagement: 0,
  top_authors: [],
  recent_activity: [],
};

export function DouyinDashboardPage() {
  const [overview, setOverview] = useState<DouyinOverview>(fallbackOverview);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDouyinOverview()
      .then(setOverview)
      .catch(() => setOverview(fallbackOverview))
      .finally(() => setLoading(false));
  }, []);

  const metrics = [
    { label: "今日采集", value: overview.today_crawls, icon: <DatabaseOutlined /> },
    { label: "已入库作品", value: overview.saved_notes, icon: <HeartOutlined /> },
    {
      label: "视频 / 图文",
      value: `${overview.video_count} / ${overview.image_count}`,
      icon: <PlaySquareOutlined />,
    },
    { label: "健康账号", value: overview.healthy_accounts, icon: <SafetyCertificateOutlined /> },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="抖音运营总览"
        description="采集、入库与互动数据集中在一张操作台上。"
        action={
          <Link to="/platforms/douyin/search">
            <Button type="primary" icon={<ThunderboltOutlined />}>
              去搜索
            </Button>
          </Link>
        }
      />

      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        {metrics.map((metric) => (
          <Col xs={12} sm={12} md={6} key={metric.label}>
            <Card size="small" loading={loading} style={{ background: "#1f1f1f", borderColor: "#303030" }}>
              <Statistic title={metric.label} value={metric.value} prefix={metric.icon} />
            </Card>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} md={14}>
          <Card
            title="高产作者"
            extra={<Link to="/platforms/douyin/author-hall">名人堂</Link>}
            loading={loading}
            style={{ background: "#1f1f1f", borderColor: "#303030" }}
          >
            {overview.top_authors.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无作者数据" />
            ) : (
              <List
                dataSource={overview.top_authors}
                renderItem={(author) => (
                  <List.Item extra={<Text strong>{author.note_count} 篇</Text>}>
                    <List.Item.Meta
                      title={author.author_name}
                      description={`已入库 ${author.note_count} 个作品`}
                    />
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>
        <Col xs={24} md={10}>
          <Card
            title="互动概览"
            extra={<TeamOutlined />}
            loading={loading}
            style={{ background: "#1f1f1f", borderColor: "#303030" }}
          >
            <Row gutter={[8, 16]}>
              <Col span={12}>
                <Statistic title="总互动" value={overview.total_engagement} />
              </Col>
              <Col span={12}>
                <Statistic title="风险账号" value={overview.at_risk_accounts} />
              </Col>
            </Row>
          </Card>
          <Card
            title="最近入库"
            loading={loading}
            style={{ background: "#1f1f1f", borderColor: "#303030", marginTop: 16 }}
          >
            {overview.recent_activity.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无最近活动" />
            ) : (
              <List
                dataSource={overview.recent_activity}
                renderItem={(item) => (
                  <List.Item>
                    <List.Item.Meta title={item.title} description={item.status} />
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
