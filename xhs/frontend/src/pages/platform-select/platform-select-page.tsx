import {
  ApartmentOutlined,
  CloudSyncOutlined,
  CrownOutlined,
  DatabaseOutlined,
  EditOutlined,
  LogoutOutlined,
  SendOutlined,
  ThunderboltOutlined,
  WechatOutlined,
} from "@ant-design/icons";
import { Button, Card, Col, Row, Space, Tag, Typography } from "antd";
import { useEffect, useState } from "react";

const SYSTEM_VERSION = "2.0.0";
const MODULE_VERSION = "1.0.0";

const HIDDEN_PLATFORM_IDS = new Set(["xianyu", "taobao", "kuaishou"]);
import { useNavigate } from "react-router-dom";

import { PlatformSelector } from "../../components/layout/platform-selector";
import { useAuth } from "../../hooks/use-auth";
import { fetchPlatforms } from "../../lib/api";
import { fallbackPlatforms } from "../../lib/platforms";
import type { PlatformId, PlatformMeta } from "../../types";

const { Title, Text } = Typography;

const APP_MODULE_META: PlatformMeta = {
  id: "app" as PlatformId,
  name_cn: "APP",
  name_en: "Mobile Apps",
  enabled: true,
  status: "enabled",
  accent_color: "#4f8cff",
  icon: "app",
};

function mergeAppModule(items: PlatformMeta[]): PlatformMeta[] {
  const rest = items.filter((item) => item.id !== "app");
  return [APP_MODULE_META, ...rest];
}

export function PlatformSelectPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [platforms, setPlatforms] = useState<PlatformMeta[]>(
    mergeAppModule(fallbackPlatforms.filter((item) => !HIDDEN_PLATFORM_IDS.has(item.id))),
  );

  useEffect(() => {
    fetchPlatforms().then((items) =>
      setPlatforms(mergeAppModule(items.filter((item) => !HIDDEN_PLATFORM_IDS.has(item.id)))),
    );
  }, []);

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "#0a0a0a",
        padding: "48px 40px",
      }}
    >
      <div
        style={{
          maxWidth: 960,
          margin: "0 auto",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            marginBottom: 40,
          }}
        >
          <div>
            <Text
              type="secondary"
              style={{
                fontSize: 12,
                textTransform: "uppercase",
                letterSpacing: 1,
                display: "block",
                marginBottom: 4,
              }}
            >
              Choose Workspace
            </Text>
            <Title level={2} style={{ margin: "0 0 8px" }}>
              选择平台工作区
            </Title>
            <Text type="secondary">
              选择需要进入的社媒工作区。
            </Text>
            <div style={{ marginTop: 10 }}>
              <Space size={8}>
                <Tag color="blue" style={{ marginInlineEnd: 0 }}>系统版本 v{SYSTEM_VERSION}</Tag>
                <Tag color="geekblue" style={{ marginInlineEnd: 0 }}>模块版本 v{MODULE_VERSION}</Tag>
              </Space>
            </div>
          </div>
          <Button
            icon={<LogoutOutlined />}
            onClick={() => void auth.logout()}
          >
            退出登录
          </Button>
        </div>

        <PlatformSelector platforms={platforms} />

        <Row gutter={[12, 12]} style={{ marginTop: 20 }}>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/unified-publish")}
            >
              <Space align="start">
                <SendOutlined style={{ color: "#72b6ff", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>统发中心</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    公众号 / 小红书 / 微博 / 抖音多平台同步发布
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/matrix/admin")}
            >
              <Space align="start">
                <ApartmentOutlined style={{ color: "#5fe3c0", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>跨平台账号矩阵</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    从现有平台提取账户、主页链接生成与互绑统计
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/wechat")}
            >
              <Space align="start">
                <WechatOutlined style={{ color: "#22c55e", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>微信服务</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    账号、粉丝、通知、二维码与相册链接总览
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/wechat/drafts")}
            >
              <Space align="start">
                <EditOutlined style={{ color: "#22c55e", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>公众号草稿</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    从内容库生成图文草稿、预览并提交发布
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/telegram/library")}
            >
              <Space align="start">
                <ThunderboltOutlined style={{ color: "#229ED9", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>Telegram 模块</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    群入库媒体与链接解析内容库、群组绑定与同步任务
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card
              size="small"
              hoverable
              style={{ cursor: "pointer", height: "100%" }}
              onClick={() => navigate("/yike/items")}
            >
              <Space align="start">
                <CloudSyncOutlined style={{ color: "#7c3aed", fontSize: 20, marginTop: 2 }} />
                <div>
                  <Text strong>一刻相册模块</Text>
                  <Text type="secondary" style={{ display: "block", fontSize: 12 }}>
                    SQ / STB 同步条目清单、原图回读与失败重试
                  </Text>
                </div>
              </Space>
            </Card>
          </Col>
        </Row>

        <Card
          size="small"
          style={{ marginTop: 20, cursor: "pointer" }}
          hoverable
          onClick={() => navigate("/hub")}
        >
          <Space>
            <DatabaseOutlined />
            <div>
              <Text strong>统管平台</Text>
              <Text type="secondary" style={{ marginLeft: 12, fontSize: 12 }}>
                跨平台汇总小红书与抖音的媒体素材与笔记
              </Text>
            </div>
          </Space>
        </Card>

        {(auth.user?.role ?? "user") === "admin" && (
          <Card
            size="small"
            style={{ marginTop: 12, cursor: "pointer" }}
            hoverable
            onClick={() => navigate("/admin")}
          >
            <Space>
              <CrownOutlined style={{ color: "#4f8cff" }} />
              <div>
                <Text strong>总管理后台</Text>
                <Text type="secondary" style={{ marginLeft: 12, fontSize: 12 }}>
                  独立管理端：用户、笔记与全站素材治理
                </Text>
              </div>
            </Space>
          </Card>
        )}
      </div>
    </div>
  );
}
