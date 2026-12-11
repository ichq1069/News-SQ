import { useState } from "react";
import { Button, Space, Typography } from "antd";
import { ExportOutlined, HomeOutlined, ReloadOutlined } from "@ant-design/icons";

const { Text } = Typography;

const HOME_URL = "/stb-app/";

export function StbHomePage() {
  const [frameKey, setFrameKey] = useState(0);

  return (
    <div style={{ display: "flex", flexDirection: "column" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          padding: "8px 12px",
          marginBottom: 12,
          background: "#fff",
          borderRadius: 8,
          boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
        }}
      >
        <Space>
          <HomeOutlined />
          <Text strong>STB 首页</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            一代完整站（首页/画廊/上传/解析）
          </Text>
        </Space>
        <Space>
          <Button size="small" icon={<ReloadOutlined />} onClick={() => setFrameKey((k) => k + 1)}>
            刷新
          </Button>
          <Button
            size="small"
            type="primary"
            icon={<ExportOutlined />}
            onClick={() => window.open(HOME_URL, "_blank", "noopener,noreferrer")}
          >
            新窗口打开
          </Button>
        </Space>
      </div>
      <iframe
        key={frameKey}
        src={HOME_URL}
        title="STB 首页"
        style={{
          width: "100%",
          height: "calc(100vh - 120px)",
          border: 0,
          borderRadius: 8,
          background: "#fff",
        }}
      />
    </div>
  );
}
