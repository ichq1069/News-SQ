import { ArrowRightOutlined, LinkOutlined, SearchOutlined, ShareAltOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Row, Typography } from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { fetchAccounts } from "../../../lib/api";

const { Title, Paragraph, Text } = Typography;

const entries = [
  { key: "/platforms/weibo/accounts", icon: <UserOutlined />, title: "账号管理", description: "粘贴微博登录 Cookie，采集与发布均需有效登录态" },
  { key: "/platforms/weibo/crawl", icon: <ArrowRightOutlined />, title: "主页采集", description: "按作者主页链接或 uid 翻页抓取博文入库" },
  { key: "/platforms/weibo/search", icon: <SearchOutlined />, title: "关键词采集", description: "关键词搜索微博作品，勾选后入库" },
  { key: "/platforms/weibo/link", icon: <LinkOutlined />, title: "链接采集", description: "粘贴单条微博链接或 ID，访客态即可采集" },
  { key: "/platforms/weibo/works", icon: <ArrowRightOutlined />, title: "微博作品", description: "浏览已入库的微博图文与视频作品" },
  { key: "/platforms/weibo/publish", icon: <ShareAltOutlined />, title: "发布", description: "图文与视频发布到微博账号" },
];

export function WeiboDashboardPage() {
  const navigate = useNavigate();
  const [hasAccounts, setHasAccounts] = useState<boolean | null>(null);

  useEffect(() => {
    let cancelled = false;
    void fetchAccounts("weibo")
      .then((accounts) => {
        if (!cancelled) setHasAccounts(accounts.length > 0);
      })
      .catch(() => {
        if (!cancelled) setHasAccounts(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div style={{ maxWidth: 1100 }}>
      <Title level={4} style={{ marginTop: 0 }}>微博工作区</Title>
      <Paragraph type="secondary">
        微博平台支持账号管理、主页/关键词/链接三类采集、作品浏览与图文/视频发布。搜索与主页翻页需要登录 Cookie；链接采集与热搜支持访客态。
      </Paragraph>
      {hasAccounts === false && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="尚未配置微博账号"
          description="请先在账号页粘贴微博登录 Cookie（需包含 SUB 与 XSRF-TOKEN 字段），搜索、主页采集与发布才能使用。"
          action={
            <Button size="small" type="primary" onClick={() => navigate("/platforms/weibo/accounts")}>
              去配置账号
            </Button>
          }
        />
      )}
      <Row gutter={[16, 16]}>
        {entries.map((entry) => (
          <Col key={entry.key} xs={24} sm={12} md={8}>
            <Card
              hoverable
              style={{ borderColor: "#303030" }}
              onClick={() => navigate(entry.key)}
            >
              <Card.Meta
                avatar={<div style={{ width: 36, height: 36, borderRadius: 8, background: "#e6162d22", color: "#e6162d", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18 }}>{entry.icon}</div>}
                title={entry.title}
                description={<Text type="secondary" style={{ fontSize: 12 }}>{entry.description}</Text>}
              />
            </Card>
          </Col>
        ))}
      </Row>
    </div>
  );
}
