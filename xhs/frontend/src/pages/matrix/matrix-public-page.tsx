import { Avatar, Button, Card, Col, Empty, Image, Row, Space, Spin, Tag, Typography } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { LinkOutlined, QrcodeOutlined } from "@ant-design/icons";

import { fetchMatrixPublic, pushMatrixEvent } from "../../lib/api";
import type { MatrixAccount, MatrixPublicPayload } from "../../types";

const { Title, Paragraph, Text } = Typography;

const PLATFORM_LABELS: Record<string, string> = {
  wechat: "微信公众号",
  mini: "小程序",
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
  bilibili: "B站",
  zhihu: "知乎",
  toutiao: "头条",
  other: "其他",
};

export function MatrixPublicPage() {
  const [data, setData] = useState<MatrixPublicPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const visitorRef = useRef("");

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const payload = await fetchMatrixPublic();
        if (cancelled) return;
        setData(payload);
        visitorRef.current = payload.visitor_key || "";
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const groups = useMemo(() => {
    if (!data) return [];
    return Object.entries(data.groups || {}).map(([platform, items]) => ({
      platform,
      label: PLATFORM_LABELS[platform] || platform,
      items,
    }));
  }, [data]);

  const track = (event_type: string, account_id?: number) => {
    void pushMatrixEvent({
      event_type,
      account_id,
      visitor_key: visitorRef.current,
    }).catch(() => undefined);
  };

  if (loading) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", background: "#0a101c" }}>
        <Spin size="large" />
      </div>
    );
  }

  const items = data?.items || [];

  return (
    <div style={{ minHeight: "100vh", background: "linear-gradient(180deg,#0a101c 0%,#141f31 100%)", padding: "40px 16px 64px" }}>
      <div style={{ maxWidth: 1100, margin: "0 auto" }}>
        <div style={{ textAlign: "center", marginBottom: 36 }}>
          <Title level={2} style={{ color: "#fff", marginBottom: 8 }}>
            账号矩阵
          </Title>
          <Paragraph style={{ color: "rgba(255,255,255,0.55)", maxWidth: 560, margin: "0 auto" }}>
            关注我们的各平台账号，获取最新内容与互动入口。
          </Paragraph>
        </div>

        {items.length === 0 ? (
          <Empty description="矩阵内容整理中" style={{ color: "rgba(255,255,255,0.45)" }} />
        ) : (
          groups.map((group) => (
            <div key={group.platform} style={{ marginBottom: 32 }}>
              <Text style={{ color: "#72b6ff", fontSize: 14, letterSpacing: 1 }}>{group.label}</Text>
              <Row gutter={[16, 16]} style={{ marginTop: 12 }}>
                {group.items.map((item) => (
                  <Col xs={24} sm={12} md={8} lg={6} key={item.id}>
                    <Card
                      hoverable
                      onClick={() => track("card_click", item.id)}
                      style={{
                        background: "rgba(20,31,49,0.9)",
                        border: "1px solid rgba(114,182,255,0.15)",
                        borderRadius: 12,
                      }}
                      styles={{ body: { padding: 16 } }}
                    >
                      <Space direction="vertical" style={{ width: "100%" }} size={12}>
                        <Space align="center" size={12}>
                          {item.avatar_url ? (
                            <Avatar src={item.avatar_url} size={48} />
                          ) : (
                            <Avatar size={48} style={{ background: "#4f8cff" }}>
                              {(item.name || "M")[0].toUpperCase()}
                            </Avatar>
                          )}
                          <div style={{ minWidth: 0 }}>
                            <Text strong style={{ color: "#fff", display: "block" }}>
                              {item.name || "未命名账号"}
                            </Text>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {PLATFORM_LABELS[item.platform] || item.platform}
                            </Text>
                          </div>
                        </Space>
                        {item.bio ? (
                          <Text style={{ color: "rgba(255,255,255,0.55)", fontSize: 12 }}>
                            {item.bio.length > 48 ? `${item.bio.slice(0, 48)}…` : item.bio}
                          </Text>
                        ) : null}
                        {item.related && item.related.length > 0 ? (
                          <Space wrap size={6}>
                            {item.related.map((rel) => (
                              <Tag key={`${rel.binding_id}-${rel.platform}`} color="blue" style={{ marginRight: 0 }}>
                                {rel.label || rel.name || rel.platform}
                              </Tag>
                            ))}
                          </Space>
                        ) : null}
                        <Space size={8} wrap>
                          {item.home_url ? (
                            <Button
                              type="primary"
                              size="small"
                              icon={<LinkOutlined />}
                              href={item.home_url}
                              target="_blank"
                              onClick={(e) => e.stopPropagation()}
                            >
                              主页
                            </Button>
                          ) : null}
                          {item.qr_url ? (
                            <Button
                              size="small"
                              icon={<QrcodeOutlined />}
                              onClick={(e) => {
                                e.stopPropagation();
                                track("qr_expose", item.id);
                              }}
                            >
                              二维码
                            </Button>
                          ) : null}
                        </Space>
                        {item.qr_url ? (
                          <div style={{ textAlign: "center" }} onClick={(e) => e.stopPropagation()}>
                            <Image
                              src={item.qr_url}
                              alt={`${item.name} 二维码`}
                              width={140}
                              preview={{ mask: "查看二维码" }}
                              onLoad={() => track("qr_expose", item.id)}
                            />
                          </div>
                        ) : null}
                      </Space>
                    </Card>
                  </Col>
                ))}
              </Row>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
