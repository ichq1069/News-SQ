import { useCallback, useEffect, useState } from "react";
import { Button, Card, Col, message, Row, Space, Table, Tag, Typography } from "antd";
import { RedoOutlined, ReloadOutlined } from "@ant-design/icons";
import { fetchDownloadJobs, retryDownloadJob } from "../../../lib/api";
import type { DownloadJobRecord } from "../../../types";

const { Title, Text } = Typography;

const statusColor = (s: string) =>
  s === "done" ? "green" : s === "running" ? "blue" : s === "partial" ? "orange" : s === "failed" ? "red" : s === "interrupted" ? "gold" : "default";

const statusLabel = (s: string) =>
  ({ pending: "排队中", running: "下载中", done: "完成", partial: "部分失败", failed: "失败", interrupted: "中断" }[s] || s);

export function XhsDownloadQueuePage() {
  const [retryingId, setRetryingId] = useState<number | null>(null);
  const [rows, setRows] = useState<DownloadJobRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    try {
      const r = await fetchDownloadJobs({ page: p, page_size: ps });
      let items = r.items;
      // 服务端若将 pending/running 残留标记为 interrupted（重启后），前端提示
      items = items.map((j) => (j.status === "pending" && j.created_at && Date.now() - new Date(j.created_at).getTime() > 3600_000 * 6 ? { ...j, status: "interrupted", error: j.error || "服务重启后任务中断，可重试" } : j));
      setRows(items);
      setTotal(r.total);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => { void load(); }, [load]);

  const onRetry = async (id: number) => {
    setRetryingId(id);
    try {
      await retryDownloadJob(id);
      message.success("已重新入队");
      void load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "重试失败");
    } finally {
      setRetryingId(null);
    }
  };

  const columns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "笔记", dataIndex: "note_title", ellipsis: true, render: (t: string, r: DownloadJobRecord) => t || `#${r.note_id}` },
    { title: "状态", dataIndex: "status", width: 100, render: (s: string) => <Tag color={statusColor(s)}>{statusLabel(s)}</Tag> },
    { title: "进度", width: 120, render: (_: unknown, r: DownloadJobRecord) => `${r.downloaded}/${r.total_assets}${r.failed_count ? ` (失败 ${r.failed_count})` : ""}` },
    { title: "错误", dataIndex: "error", ellipsis: true, render: (e: string) => e || "-" },
    {
      title: "操作", width: 90, render: (_: unknown, r: DownloadJobRecord) =>
        ["failed", "partial", "interrupted", "pending"].includes(r.status) ? (
          <Button size="small" icon={<RedoOutlined />} loading={retryingId === r.id} onClick={() => void onRetry(r.id)}>{r.status === "pending" ? "重入队" : "重试"}</Button>
        ) : null,
    },
  ];

  return (
    <Card>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>下载队列</Title>
          <Text type="secondary">素材下载任务状态；失败/中断可重试。重启后残留的排队任务会标记为中断</Text>
        </Col>
        <Col>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
          </Space>
        </Col>
      </Row>
      <Table
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={rows}
        columns={columns}
        pagination={{ current: page, pageSize, total, showSizeChanger: true, onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps); } }}
      />
    </Card>
  );
}
