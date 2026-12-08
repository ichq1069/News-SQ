import {
  CloudSyncOutlined,
  LinkOutlined,
  ReloadOutlined,
  RotateLeftOutlined,
} from "@ant-design/icons";
import {
  Button,
  Card,
  Segmented,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";

import { fetchYikeItems, fetchYikeStatus, retryYikeFailed, runYikeSync } from "../../lib/api";
import type { YikeSyncConfig, YikeSyncItemRow } from "../../types";

const { Text, Title } = Typography;

const PAGE_SIZE = 20;

const STATUS_META: Record<string, { color: string; label: string }> = {
  synced: { color: "green", label: "已同步" },
  pending: { color: "blue", label: "待同步" },
  failed: { color: "red", label: "失败" },
};

type StatusFilter = "" | "pending" | "synced" | "failed";

function sourceLabel(item: YikeSyncItemRow): string {
  if (item.source_type === "note") {
    if (item.title) return item.title;
    if (item.source_key.startsWith("asset:")) return `笔记素材 #${item.source_key.split(":")[1]}`;
    return item.source_key;
  }
  try {
    const host = item.source_url ? new URL(item.source_url).host : "";
    return host ? `${host}…${item.source_key.slice(-8)}` : item.source_key;
  } catch {
    return item.source_key;
  }
}

export function YikeItemsPage() {
  const [cfg, setCfg] = useState<YikeSyncConfig | null>(null);
  const [status, setStatus] = useState<StatusFilter>("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<YikeSyncItemRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [retrying, setRetrying] = useState(false);

  const loadCfg = useCallback(async () => {
    try {
      setCfg(await fetchYikeStatus());
    } catch {
      /* 配置读取失败时保持上次数据 */
    }
  }, []);

  const loadItems = useCallback(
    async (p = page, s = status) => {
      setLoading(true);
      try {
        const r = await fetchYikeItems({
          status: s || undefined,
          page: p,
          page_size: PAGE_SIZE,
        });
        setItems(r.items || []);
        setTotal(r.total || 0);
      } catch (e) {
        message.error(e instanceof Error ? e.message : "条目加载失败");
      } finally {
        setLoading(false);
      }
    },
    [page, status]
  );

  useEffect(() => {
    void loadCfg();
    void loadItems();
  }, [loadCfg, loadItems]);

  const runNow = async () => {
    setRunning(true);
    try {
      const r = await runYikeSync({ force: false, limit: 30 });
      if (r.ok) {
        message.success(`同步完成：成功 ${r.synced}，跳过 ${r.skipped}，失败 ${r.failed}`);
      } else {
        message.warning(r.last_error || "同步未完成");
      }
      await Promise.all([loadCfg(), loadItems()]);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "同步失败");
    } finally {
      setRunning(false);
    }
  };

  const retryFailed = async () => {
    setRetrying(true);
    try {
      const r = await retryYikeFailed();
      const remaining = r.failed_remaining ?? 0;
      message.success(
        `重试完成：成功 ${r.synced}，仍失败 ${remaining}${r.last_error ? `（${r.last_error}）` : ""}`
      );
      await Promise.all([loadCfg(), loadItems()]);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "重试失败");
    } finally {
      setRetrying(false);
    }
  };

  const counts = cfg?.counts;

  const columns: ColumnsType<YikeSyncItemRow> = [
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (v: string) => {
        const meta = STATUS_META[v] || { color: "default", label: v };
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: "来源类型",
      dataIndex: "source_type",
      width: 100,
      render: (v: string) => (v === "note" ? "内容库" : "STB 相册"),
    },
    {
      title: "来源",
      key: "source",
      ellipsis: true,
      render: (_: unknown, row) => {
        const label = sourceLabel(row);
        if (row.platform) {
          return (
            <Space size={6}>
              <Text ellipsis style={{ maxWidth: 260 }} title={label}>
                {label}
              </Text>
              <Tag color="blue" style={{ marginInlineEnd: 0 }}>
                {row.platform}
              </Tag>
            </Space>
          );
        }
        return (
          <Text ellipsis style={{ maxWidth: 320 }} title={label}>
            {label}
          </Text>
        );
      },
    },
    {
      title: "fsid",
      dataIndex: "fsid",
      width: 170,
      render: (v: number | null) => (v ? String(v) : "-"),
    },
    {
      title: "尝试",
      dataIndex: "attempts",
      width: 70,
      render: (v: number) => v || 0,
    },
    {
      title: "错误",
      dataIndex: "error",
      ellipsis: true,
      width: 220,
      render: (v: string) => (v ? <Text type="danger">{v}</Text> : "-"),
    },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      width: 160,
      render: (v: string | null) => (v ? v.replace("T", " ").slice(0, 19) : "-"),
    },
    {
      title: "操作",
      key: "ops",
      width: 110,
      render: (_: unknown, row) =>
        row.status === "synced" && row.original_url ? (
          <Button
            size="small"
            icon={<LinkOutlined />}
            onClick={() => window.open(row.original_url, "_blank", "noopener")}
          >
            取原图
          </Button>
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>
            —
          </Text>
        ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <div>
        <Title level={4} style={{ margin: 0 }}>
          一刻相册同步条目
        </Title>
        <Text type="secondary">
          SQ / STB 推送到一刻相册的逐条记录：查看状态、回读原图、批量重试失败项。
        </Text>
      </div>

      <Card size="small">
        <Space wrap size={12}>
          <Tag color="green">已同步 {counts?.synced ?? 0}</Tag>
          <Tag color="blue">待同步 {counts?.pending ?? 0}</Tag>
          <Tag color="red">失败 {counts?.failed ?? 0}</Tag>
          <Text type="secondary">
            上次同步：{cfg?.last_sync_at ? cfg.last_sync_at.replace("T", " ") : "—"}
          </Text>
          <Button
            type="primary"
            icon={<CloudSyncOutlined />}
            loading={running}
            disabled={!cfg?.enabled}
            onClick={() => void runNow()}
          >
            立即同步
          </Button>
          <Button
            icon={<RotateLeftOutlined />}
            loading={retrying}
            disabled={!counts?.failed}
            onClick={() => void retryFailed()}
          >
            批量重试失败
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void loadItems()}>
            刷新
          </Button>
          <Segmented
            value={status}
            onChange={(v) => {
              setStatus(v as StatusFilter);
              setPage(1);
            }}
            options={[
              { label: "全部", value: "" },
              { label: "已同步", value: "synced" },
              { label: "待同步", value: "pending" },
              { label: "失败", value: "failed" },
            ]}
          />
        </Space>
        {cfg?.last_error ? (
          <div style={{ marginTop: 8 }}>
            <Text type="danger" style={{ fontSize: 12 }}>
              最近错误：{cfg.last_error}
            </Text>
          </div>
        ) : null}
      </Card>

      <Card size="small">
        <Table<YikeSyncItemRow>
          rowKey="id"
          size="small"
          loading={loading}
          dataSource={items}
          columns={columns}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total,
            showSizeChanger: false,
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p) => setPage(p),
          }}
        />
      </Card>
    </Space>
  );
}
