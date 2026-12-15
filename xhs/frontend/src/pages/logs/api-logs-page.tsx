import { ReloadOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Col, Input, Select, Space, Table, Tag, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";

import { fetchApiLogs } from "../../lib/api";
import type { ApiLogItem } from "../../types";

const { Title, Text } = Typography;

export function ApiLogsPage() {
  const [rows, setRows] = useState<ApiLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [status, setStatus] = useState<string | undefined>(undefined);
  const [endpoint, setEndpoint] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    setError(null);
    try {
      const r = await fetchApiLogs({ page: p, page_size: ps, status, endpoint: endpoint.trim() || undefined });
      setRows(r.items || []);
      setTotal(r.total || 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, status, endpoint]);

  useEffect(() => {
    void load();
  }, [load]);

  const columns = [
    {
      title: "时间",
      dataIndex: "created_at",
      width: 200,
      render: (v: string | null) => (v ? v.replace("T", " ").slice(0, 19) : "-"),
    },
    {
      title: "接口",
      dataIndex: "endpoint",
      render: (v: string, r: ApiLogItem) => (
        <Space size={6} wrap>
          <Text code>{v}</Text>
          {r.status_code != null ? (
            <Tag color={r.status_code < 400 ? "green" : "red"}>{r.status_code}</Tag>
          ) : null}
          {r.duration_ms != null ? <Text type="secondary">{r.duration_ms}ms</Text> : null}
        </Space>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={v === "success" ? "green" : "red"}>{v}</Tag>,
    },
    {
      title: "IP / UA",
      key: "meta",
      width: 220,
      render: (_: unknown, r: ApiLogItem) => (
        <Space direction="vertical" size={0}>
          <Text type="secondary" style={{ fontSize: 12 }}>{r.ip || "-"}</Text>
          <Text type="secondary" style={{ fontSize: 12 }} ellipsis={{ tooltip: r.user_agent }}>{r.user_agent || "-"}</Text>
        </Space>
      ),
    },
    {
      title: "错误",
      dataIndex: "error",
      ellipsis: true,
      render: (v: string) => (v ? <Text type="danger">{v}</Text> : "-"),
    },
  ];

  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      <Card
        title={
          <Space>
            <Title level={5} style={{ margin: 0 }}>操作日志</Title>
            <Tag>{total}</Tag>
          </Space>
        }
        extra={
          <Space>
            <Select
              allowClear
              placeholder="状态"
              style={{ width: 120 }}
              value={status}
              onChange={setStatus}
              options={[
                { value: "success", label: "success" },
                { value: "error", label: "error" },
              ]}
            />
            <Input.Search
              allowClear
              placeholder="接口路径包含"
              style={{ width: 220 }}
              value={endpoint}
              onChange={(e) => setEndpoint(e.target.value)}
              onSearch={() => { setPage(1); void load(1, pageSize); }}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          </Space>
        }
      >
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} /> : null}
        <Table
          rowKey="id"
          loading={loading}
          dataSource={rows}
          columns={columns}
          size="small"
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps); },
          }}
        />
      </Card>
    </Space>
  );
}
