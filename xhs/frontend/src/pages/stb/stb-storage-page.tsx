import { useCallback, useEffect, useState } from "react";
import { Alert, Card, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { DatabaseOutlined, ReloadOutlined } from "@ant-design/icons";

import { fetchQtbStbStorageGroups } from "../../lib/api";
import type { QtbStbStorageGroup } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

export function StbStoragePage() {
  const [items, setItems] = useState<QtbStbStorageGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchQtbStbStorageGroups();
      setItems(data.items || []);
      setError("");
    } catch {
      setError("读取存储组失败，请确认 STB MongoDB 可达");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const columns: ColumnsType<QtbStbStorageGroup> = [
    { title: "名称", dataIndex: "name", render: (value: string) => <Text strong>{value || "(未命名)"}</Text> },
    {
      title: "启用",
      dataIndex: "enabled",
      width: 100,
      render: (value: boolean) => (
        <Tag color={value ? "green" : "default"}>{value ? "已启用" : "停用"}</Tag>
      ),
    },
    { title: "存储源 ID", dataIndex: "storageSourceId", render: (value: string) => value || "-" },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value: string | null) => formatTime(value) },
    { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value: string | null) => formatTime(value) },
  ];

  return (
    <Card
      title={
        <Space>
          <DatabaseOutlined />
          <span>STB 存储组</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {items.length} 个
          </Text>
        </Space>
      }
      extra={<ReloadOutlined style={{ cursor: "pointer" }} onClick={() => void load()} />}
    >
      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}
      <Table<QtbStbStorageGroup>
        rowKey="_id"
        size="middle"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={false}
      />
    </Card>
  );
}
