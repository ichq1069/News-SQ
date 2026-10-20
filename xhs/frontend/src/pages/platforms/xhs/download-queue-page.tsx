import { useCallback, useEffect, useState } from "react";
import { Button, Card, Col, message, Row, Select, Space, Table, Tag, Typography } from "antd";
import { RedoOutlined, ReloadOutlined } from "@ant-design/icons";
import { fetchDownloadJobs, retryDownloadJob } from "../../../lib/api";
import type { DownloadJobRecord } from "../../../types";

const { Title, Text } = Typography;

const statusColor = (s: string) =>
  s === "done" ? "green" : s === "running" ? "blue" : s === "partial" ? "orange" : s === "failed" ? "red" : s === "interrupted" ? "gold" : "default";

const statusLabel = (s: string) =>
  ({ pending: "排队中", running: "下载中", done: "完成", partial: "部分失败", failed: "失败", interrupted: "中断" }[s] || s);

const sourceLabel: Record<string, string> = {
  search: "搜索采集",
  note_url: "链接采集",
  user_crawl: "主页采集",
  data_crawl: "数据采集",
  keyword: "关键词采集",
  autotrack: "自动追踪",
  monitoring: "监控采集",
  batch_save: "批量保存",
  hall_save: "名人堂保存",
};

const sourceText = (s: string) => sourceLabel[s] || s || "-";

const sourceOptions = Object.entries(sourceLabel).map(([value, label]) => ({ value, label }));

const statusOptions = ["pending", "running", "done", "partial", "failed", "interrupted"].map((s) => ({
  value: s,
  label: statusLabel(s),
}));

const fmtTime = (v: string | null) => {
  if (!v) return "-";
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return "-";
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
};

export function XhsDownloadQueuePage({ platform }: { platform?: string }) {
  const [retryingId, setRetryingId] = useState<number | null>(null);
  const [rows, setRows] = useState<DownloadJobRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string | undefined>(undefined);
  const [sourceFilter, setSourceFilter] = useState<string | undefined>(undefined);

  const load = useCallback(async (p = page, ps = pageSize, status?: string, source?: string) => {
    setLoading(true);
    try {
      const r = await fetchDownloadJobs({
        page: p,
        page_size: ps,
        platform,
        ...(status ? { status } : {}),
        ...(source ? { source } : {}),
      });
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
  }, [page, pageSize, platform]);

  useEffect(() => { void load(page, pageSize, statusFilter, sourceFilter); }, [page, pageSize, statusFilter, sourceFilter, load]);

  const onRetry = async (id: number, force = false) => {
    setRetryingId(id);
    try {
      await retryDownloadJob(id, force);
      message.success("已重新入队");
      void load(page, pageSize, statusFilter, sourceFilter);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "重试失败");
    } finally {
      setRetryingId(null);
    }
  };

  const columns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "笔记", dataIndex: "note_title", ellipsis: true, render: (t: string, r: DownloadJobRecord) => t || `#${r.note_id}` },
    { title: "来源", dataIndex: "source", width: 110, render: (s: string, r: DownloadJobRecord) => <Tag>{sourceText(s)}</Tag> },
    { title: "状态", dataIndex: "status", width: 100, render: (s: string) => <Tag color={statusColor(s)}>{statusLabel(s)}</Tag> },
    { title: "进度", width: 160, render: (_: unknown, r: DownloadJobRecord) => `${r.downloaded}/${r.total_assets}${r.failed_count ? ` (失败 ${r.failed_count})` : ""}${r.attempt_count > 1 ? ` · 第${r.attempt_count}次` : ""}` },
    { title: "创建时间", dataIndex: "created_at", width: 150, render: (v: string | null) => <Text type="secondary" style={{ fontSize: 12 }}>{fmtTime(v)}</Text> },
    { title: "完成时间", dataIndex: "finished_at", width: 150, render: (v: string | null) => v ? <Text type="secondary" style={{ fontSize: 12 }}>{fmtTime(v)}</Text> : <Text type="secondary">-</Text> },
    { title: "错误", dataIndex: "error", ellipsis: true, render: (e: string) => e || "-" },
    {
      title: "操作", width: 90, render: (_: unknown, r: DownloadJobRecord) =>
        ["failed", "partial", "interrupted", "pending", "running"].includes(r.status) ? (
          <Button size="small" icon={<RedoOutlined />} loading={retryingId === r.id} onClick={() => void onRetry(r.id, r.status === "running")}>{r.status === "pending" ? "重入队" : r.status === "running" ? "强制重试" : "重试"}</Button>
        ) : null,
    },
  ];

  const onResetFilters = () => {
    setStatusFilter(undefined);
    setSourceFilter(undefined);
    setPage(1);
    void load(1, pageSize, undefined, undefined);
  };

  return (
    <Card>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>下载队列</Title>
          <Text type="secondary">素材下载任务状态；卡住无进展会自动重试，失败/中断也可手动重试</Text>
        </Col>
        <Col>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load(page, pageSize, statusFilter, sourceFilter)} loading={loading}>刷新</Button>
          </Space>
        </Col>
      </Row>
      <Row gutter={12} align="middle" style={{ marginBottom: 12 }}>
        <Col>
          <Text type="secondary" style={{ marginRight: 6 }}>状态</Text>
          <Select
            allowClear
            placeholder="全部状态"
            style={{ width: 120 }}
            value={statusFilter}
            onChange={(v) => { setStatusFilter(v); setPage(1); }}
            options={statusOptions}
          />
        </Col>
        <Col>
          <Text type="secondary" style={{ marginRight: 6 }}>来源</Text>
          <Select
            allowClear
            placeholder="全部来源"
            style={{ width: 130 }}
            value={sourceFilter}
            onChange={(v) => { setSourceFilter(v); setPage(1); }}
            options={sourceOptions}
          />
        </Col>
        <Col>
          <Button onClick={onResetFilters}>重置</Button>
        </Col>
      </Row>
      <Table
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={rows}
        columns={columns}
        pagination={{ current: page, pageSize, total, showSizeChanger: true, onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps, statusFilter, sourceFilter); } }}
      />
    </Card>
  );
}
