import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, Col, Empty, List, Row, Space, Statistic, Tag, Typography, message } from "antd";
import { BellOutlined, DashboardOutlined, ReloadOutlined } from "@ant-design/icons";

import { stbErrorMessage, stbGet, stbPost } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

type StatItem = { name: string; value: string | number };
type StatsResponse = { stats: StatItem[]; system: StatItem[] };
type NotificationItem = {
  _id: string;
  title?: string;
  content?: string;
  createdAt?: string;
  readBy?: string[];
};

export function StbDashboardPage() {
  const [stats, setStats] = useState<StatItem[]>([]);
  const [system, setSystem] = useState<StatItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [statData, notifData] = await Promise.all([
        stbPost<StatsResponse>("/admin/stats"),
        stbGet<{ items: NotificationItem[]; unread: number }>("/admin/notifications", { limit: 10 }),
      ]);
      setStats(statData.stats || []);
      setSystem(statData.system || []);
      setNotifications(notifData.items || []);
      setUnread(notifData.unread || 0);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取 STB 运营数据失败"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const markAllRead = async () => {
    try {
      await stbPost("/admin/notifications/read-all");
      setUnread(0);
      setNotifications((prev) => prev.map((item) => ({ ...item, readBy: [...(item.readBy || []), "me"] })));
    } catch (error) {
      message.error(stbErrorMessage(error, "标记已读失败"));
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title={
          <Space>
            <DashboardOutlined />
            <span>STB 运营概览</span>
          </Space>
        }
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            刷新
          </Button>
        }
      >
        <Row gutter={[16, 16]}>
          {stats.map((item) => (
            <Col xs={12} sm={8} md={6} key={item.name}>
              <Card size="small">
                <Statistic title={item.name} value={item.value} />
              </Card>
            </Col>
          ))}
        </Row>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card
            title={
              <Space>
                <BellOutlined />
                <span>通知</span>
                {unread > 0 && <Badge count={unread} />}
              </Space>
            }
            extra={
              unread > 0 ? (
                <Button size="small" onClick={() => void markAllRead()}>
                  全部已读
                </Button>
              ) : null
            }
          >
            <List
              loading={loading}
              dataSource={notifications}
              locale={{ emptyText: <Empty description="暂无通知" /> }}
              renderItem={(item) => (
                <List.Item>
                  <List.Item.Meta
                    title={
                      <Space>
                        <Text strong>{item.title || "通知"}</Text>
                        {item.createdAt && (
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            {formatDateTime(item.createdAt)}
                          </Text>
                        )}
                      </Space>
                    }
                    description={item.content || "-"}
                  />
                </List.Item>
              )}
            />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="系统信息">
            <List
              dataSource={system}
              renderItem={(item) => (
                <List.Item>
                  <Text type="secondary">{item.name}</Text>
                  <Text>{String(item.value ?? "-")}</Text>
                </List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>

      <Card title="运行提示">
        <Space direction="vertical" size={4}>
          <Text type="secondary">数据来自 STB 生产库，与本页操作实时同步。</Text>
          <Tag color="blue">原生页面</Tag>
        </Space>
      </Card>
    </Space>
  );
}
