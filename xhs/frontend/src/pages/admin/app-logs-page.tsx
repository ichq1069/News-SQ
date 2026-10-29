import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { ReloadOutlined, DownloadOutlined } from "@ant-design/icons";

import {
  fetchAdminAppLogs,
  exportAdminAppLogs,
} from "../../lib/api";

const { Text } = Typography;

const categoryOptions = [
  { value: "", label: "全部类别" },
  { value: "operation", label: "操作日志" },
  { value: "runtime", label: "运行日志" },
  { value: "crash", label: "崩溃日志" },
];

const categoryColor: Record<string, string> = {
  operation: "blue",
  runtime: "default",
  crash: "red",
};

export function AppLogsPage() {
  const [logWindow, setLogWindow] = useState("recent_1m");
  const [category, setCategory] = useState("");
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminAppLogs({
        page: page,
        page_size: pageSize,
        window: logWindow,
        category,
      });
      setItems(data.items);
      setTotal(data.total);
    } catch {
      alert("APP 日志加载失败，请确认当前账号具备管理员权限。");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, logWindow, category]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const text = await exportAdminAppLogs({ window: logWindow, category });
      const blob = new Blob([text], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `app-logs-${Date.now()}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(url);
    } catch {
      alert("导出失败，请确认当前账号具备管理员权限。");
    } finally {
      setExporting(false);
    }
  };

  const logColumns: ColumnsType<Record<string, unknown>> = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "APP",
      dataIndex: "app_id",
      width: 180,
      render: (value: unknown) => <Text ellipsis>{value != null ? String(value) : "-"}</Text>,
    },
    {
      title: "类别",
      dataIndex: "category",
      width: 110,
      render: (value: unknown) =>
        value ? <Tag color={categoryColor[String(value)] ?? "default"}>{String(value)}</Tag> : <Text type="secondary">-</Text>,
    },
    {
      title: "内容",
      dataIndex: "content",
      render: (value: unknown) => (
        <div>
          <Text ellipsis style={{ display: "block", maxWidth: 420 }} title={value as string}>
            {value as string || "-"}
          </Text>
        </div>
      ),
    },
    {
      title: "时间",
      dataIndex: "created_at",
      width: 190,
      render: (value: unknown) =>
        value ? new Date(String(value)).toLocaleString("zh-CN", { hour12: false }) : "-",
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card size="small">
        <Space wrap>
          <Select
            style={{ width: 220 }}
            value={logWindow}
            options={[
              { value: "recent_1m", label: "最近 1 分钟" },
              { value: "recent_5m", label: "最近 5 分钟" },
              { value: "recent_1h", label: "最近 1 小时" },
              { value: "recent_1d", label: "最近 1 天" },
              { value: "recent_3d", label: "最近 3 天" },
            ]}
            onChange={(value) => {
              setLogWindow(value);
              setPage(1);
            }}
          />
          <Select
            style={{ width: 180 }}
            value={category}
            options={categoryOptions}
            onChange={(value) => {
              setCategory(value);
              setPage(1);
            }}
          />
          <Button type="primary" size="small" icon={<ReloadOutlined />} onClick={() => void load()}>
            刷新
          </Button>
          <Button size="small" icon={<DownloadOutlined />} loading={exporting} onClick={() => void handleExport()}>
            导出
          </Button>
        </Space>
        <Text type="secondary" style={{ fontSize: 12 }}>
          采集窗口：{logWindow}；共 {total} 条
        </Text>
      </Card>
      <Card size="small" title="APP 运行日志（含闪退）">
        <Spin spinning={loading}>
          <Table
            rowKey="id"
            size="small"
            loading={loading}
            dataSource={items}
            columns={logColumns}
            pagination={{
              current: page,
              pageSize,
              total,
              showTotal: (total) => `共 ${total} 条`,
              onChange: (current, next) => {
                setPage(current);
                setPageSize(next);
              },
            }}
          />
        </Spin>
      </Card>
    </Space>
  );
}
