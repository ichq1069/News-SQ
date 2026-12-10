import { useCallback, useEffect, useState } from "react";
import { Card, Image, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { FileTextOutlined, ReloadOutlined } from "@ant-design/icons";

import { queryQtbStbUploadLogs } from "../../lib/api";
import type { QtbStbUploadLog } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;
const PAGE_SIZE = 20;

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

function formatBytes(value: number): string {
  if (!value || value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let size = value;
  let idx = 0;
  while (size >= 1024 && idx < units.length - 1) {
    size /= 1024;
    idx += 1;
  }
  return `${size.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function StbLogsPage() {
  const [items, setItems] = useState<QtbStbUploadLog[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (nextPage = page) => {
    setLoading(true);
    try {
      const data = await queryQtbStbUploadLogs({ page: nextPage, page_size: PAGE_SIZE });
      setItems(data.items || []);
      setTotal(data.total || 0);
      setPage(nextPage);
    } catch {
      message.error("读取上传日志失败");
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const columns: ColumnsType<QtbStbUploadLog> = [
    {
      title: "预览",
      dataIndex: "imageUrl",
      width: 72,
      render: (value: string) =>
        value ? (
          <Image src={value} width={40} height={40} style={{ objectFit: "cover", borderRadius: 4 }} preview={false} />
        ) : (
          <Tag>无</Tag>
        ),
    },
    { title: "文件名", dataIndex: "originalName", ellipsis: true, render: (value: string) => value || "-" },
    { title: "格式", dataIndex: "format", width: 80, render: (value: string) => value || "-" },
    { title: "尺寸", width: 110, render: (_value, record) => (record.width && record.height ? `${record.width}×${record.height}` : "-") },
    { title: "大小", dataIndex: "size", width: 100, render: (value: number) => formatBytes(value) },
    { title: "使用者", dataIndex: "owner", width: 130, render: (value: string) => value || "-" },
    { title: "IP", dataIndex: "ip", width: 140, render: (value: string) => value || "-" },
    { title: "时间", dataIndex: "createdAt", width: 170, render: (value: string | null) => formatTime(value) },
  ];

  return (
    <Card
      title={
        <Space>
          <FileTextOutlined />
          <span>STB 上传日志</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {total} 条
          </Text>
        </Space>
      }
      extra={<ReloadOutlined style={{ cursor: "pointer" }} onClick={() => void load(page)} />}
    >
      <Table<QtbStbUploadLog>
        rowKey="_id"
        size="middle"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={{
          current: page,
          pageSize: PAGE_SIZE,
          total,
          showSizeChanger: false,
          onChange: (nextPage) => void load(nextPage),
          showTotal: (count) => `共 ${count} 条`,
        }}
      />
    </Card>
  );
}
