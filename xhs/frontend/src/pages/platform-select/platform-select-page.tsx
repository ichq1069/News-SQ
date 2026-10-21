import { CrownOutlined, DatabaseOutlined, LogoutOutlined } from "@ant-design/icons";
import { Button, Card, Space, Tag, Typography } from "antd";
import { useEffect, useState } from "react";

const SYSTEM_VERSION = "2.0.0";
const MODULE_VERSION = "1.0.0";

const HIDDEN_PLATFORM_IDS = new Set(["xianyu", "taobao"]);
import { useNavigate } from "react-router-dom";

import { PlatformSelector } from "../../components/layout/platform-selector";
import { useAuth } from "../../hooks/use-auth";
import { fetchPlatforms } from "../../lib/api";
import { fallbackPlatforms } from "../../lib/platforms";
import type { PlatformMeta } from "../../types";

const { Title, Text } = Typography;

export function PlatformSelectPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [platforms, setPlatforms] = useState<PlatformMeta[]>(
    fallbackPlatforms.filter((item) => !HIDDEN_PLATFORM_IDS.has(item.id)),
  );

  useEffect(() => {
    fetchPlatforms().then((items) =>
      setPlatforms(items.filter((item) => !HIDDEN_PLATFORM_IDS.has(item.id))),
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
            style={{ marginTop: 12, cursor: "pointer", borderColor: "#d6e4ff", background: "linear-gradient(135deg, #f0f6ff 0%, #f7f2ff 100%)" }}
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
