import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Image,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { CloudUploadOutlined, ReloadOutlined } from "@ant-design/icons";

import {
  deleteStbIntermediate,
  fetchStbIntermediate,
  retryStbIntermediate,
  supplementStbIntermediate,
} from "../../lib/api";
import type { StbIntermediateItem } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import { thumbMediaUrl } from "../../lib/media";

const { Text } = Typography;

const STATUS_OPTIONS = [
  { value: "", label: "全部状态" },
  { value: "pending", label: "待补入" },
  { value: "published", label: "已补入" },
  { value: "failed", label: "补入失败" },
];

const statusMeta: Record<string, { label: string; color: string }> = {
  pending: { label: "待补入", color: "gold" },
  published: { label: "已补入", color: "green" },
  failed: { label: "失败", color: "red" },
};

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

export function IntermediatePage() {
  const [rows, setRows] = useState<StbIntermediateItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(20);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchStbIntermediate({ status, page, limit });
      setRows(data.items || []);
      setTotal(Number(data.total || 0));
    } catch {
      /* interceptor shows the error */
    } finally {
      setLoading(false);
    }
  }, [status, page, limit]);

  useEffect(() => {
    void load();
  }, [load]);

  const supplement = async () => {
    setRunning(true);
    try {
      const result = await supplementStbIntermediate(30);
      if (result.errors?.length) {
        message.warning(`已补入 ${result.published} 张，失败 ${result.failed} 张：${result.errors[0]}`);
      } else {
        message.success(`已补入 ${result.published} 张，失败 ${result.failed} 张`);
      }
      setPage(1);
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setRunning(false);
    }
  };

  const remove = async (row: StbIntermediateItem) => {
    try {
      await deleteStbIntermediate(row.id);
      message.success("已删除");
      await load();
    } catch {
      /* interceptor shows the error */
    }
  };

  const retry = async (row: StbIntermediateItem) => {
    try {
      await retryStbIntermediate([row.id]);
      message.success("已重新加入待补入");
      await load();
    } catch {
      /* interceptor shows the error */
    }
  };

  const columns: ColumnsType<StbIntermediateItem> = [
    {
      title: "预览",
      dataIndex: "thumb",
      width: 88,
      render: (_value, row) => (
        <Image
          src={thumbMediaUrl(row.thumb || row.url, null, 240)}
          fallback={row.url}
          width={56}
          height={56}
          style={{ objectFit: "cover", borderRadius: 8 }}
          preview={{ src: row.url }}
        />
      ),
    },
    {
      title: "来源",
      key: "source",
      render: (_value, row) => (
        <Space direction="vertical" size={2}>
          <Text strong style={{ maxWidth: 260 }} ellipsis={{ tooltip: row.title || row.note_id }}>
            {row.title || row.note_id || "-"}
          </Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {row.author_name || "未知作者"} · {row.note_id || "-"}
          </Text>
        </Space>
      ),
    },
    {
      title: "类型",
      dataIndex: "media_type",
      width: 80,
      render: (value: string) => (value === "video" ? <Tag>视频</Tag> : <Tag color="blue">图片</Tag>),
    },
    {
      title: "目标相册",
      dataIndex: "album_name",
      width: 140,
      render: (value: string) => value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (value: string, row) => {
        const meta = statusMeta[value] ?? { label: value || "-", color: "default" };
        return (
          <Space direction="vertical" size={2}>
            <Tag color={meta.color}>{meta.label}</Tag>
            {value === "failed" && row.last_error ? (
              <Text type="danger" style={{ fontSize: 12, maxWidth: 180 }} ellipsis={{ tooltip: row.last_error }}>
                {row.last_error}
              </Text>
            ) : null}
          </Space>
        );
      },
    },
    {
      title: "计划日期",
      dataIndex: "scheduled_day",
      width: 120,
      render: (value: string | null) => value || "按入队顺序",
    },
    {
      title: "入队 / 补入",
      key: "time",
      width: 180,
      render: (_value, row) => (
        <Space direction="vertical" size={2}>
          <Text style={{ fontSize: 12 }}>入队 {formatTime(row.created_at)}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            补入 {formatTime(row.published_at)}
          </Text>
        </Space>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      render: (_value, row) => (
        <Space>
          {row.status === "failed" ? (
            <Button size="small" onClick={() => void retry(row)}>
              重试
            </Button>
          ) : null}
          <Popconfirm
            title="删除这条中间库记录？"
            description="删除后不会再自动补入公共分享。"
            okText="删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => void remove(row)}
          >
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="中间库"
        description="推送到「公共分享」的图片会先进入中间库，每天 03:00 随机抽取 30 张补入相册；同一笔记的图片会优先一起补入。"
      />
      <Card
        title="中间库内容"
        extra={
          <Space wrap>
            <Select
              style={{ width: 140 }}
              value={status}
              options={STATUS_OPTIONS}
              onChange={(value) => {
                setStatus(value);
                setPage(1);
              }}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<CloudUploadOutlined />}
              loading={running}
              onClick={() => void supplement()}
            >
              立即补充 30 张
            </Button>
          </Space>
        }
      >
        <Table<StbIntermediateItem>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={rows}
          scroll={{ x: 1100 }}
          pagination={{
            current: page,
            pageSize: limit,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextSize) => {
              setPage(nextPage);
              setLimit(nextSize);
            },
          }}
        />
      </Card>
    </Space>
  );
}
