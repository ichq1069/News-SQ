import { useCallback, useEffect, useState } from "react";
import { Alert, Card, Descriptions, Empty, Space, Tag, Typography, message } from "antd";
import { ReloadOutlined, SettingOutlined } from "@ant-design/icons";

import { fetchQtbStbConfig } from "../../lib/api";

const { Text } = Typography;

function renderValue(value: unknown) {
  if (value === null || value === undefined || value === "") return <Text type="secondary">-</Text>;
  if (typeof value === "boolean") {
    return <Tag color={value ? "green" : "default"}>{value ? "开启" : "关闭"}</Tag>;
  }
  if (typeof value === "string" || typeof value === "number") {
    return <Text>{String(value)}</Text>;
  }
  return (
    <pre
      style={{
        margin: 0,
        maxHeight: 220,
        overflow: "auto",
        fontSize: 12,
        whiteSpace: "pre-wrap",
        wordBreak: "break-all",
      }}
    >
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

const SECTION_LABELS: Record<string, string> = {
  site: "站点",
  storage: "存储",
  thumbnail: "缩略图",
  watermark: "水印",
  upload: "上传",
  parse: "解析",
  notify: "通知",
  oauth: "OAuth",
  smtp: "邮件",
  ai: "AI",
  proxy: "代理",
  registration: "注册",
  ip: "IP",
};

export function StbConfigPage() {
  const [config, setConfig] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchQtbStbConfig();
      setConfig(data.config || {});
      setError("");
    } catch {
      setError("读取 STB 配置失败，请确认 STB MongoDB 可达");
      message.error("读取 STB 配置失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const sections = config
    ? Object.entries(config).filter(([, value]) => value && typeof value === "object")
    : [];

  return (
    <Card
      loading={loading}
      title={
        <Space>
          <SettingOutlined />
          <span>STB 配置</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            只读视图，敏感字段已脱敏
          </Text>
        </Space>
      }
      extra={<ReloadOutlined style={{ cursor: "pointer" }} onClick={() => void load()} />}
    >
      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}
      {sections.length === 0 && !loading ? (
        <Empty description="暂无配置数据" />
      ) : (
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          {sections.map(([key, value]) => (
            <Card key={key} size="small" title={SECTION_LABELS[key] || key}>
              <Descriptions size="small" column={1} bordered>
                {Object.entries(value as Record<string, unknown>).map(([field, fieldValue]) => (
                  <Descriptions.Item key={field} label={field}>
                    {renderValue(fieldValue)}
                  </Descriptions.Item>
                ))}
              </Descriptions>
            </Card>
          ))}
        </Space>
      )}
    </Card>
  );
}
