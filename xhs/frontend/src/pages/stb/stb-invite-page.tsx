import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  InputNumber,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { DownloadOutlined, PlusOutlined, ReloadOutlined, SafetyOutlined } from "@ant-design/icons";

import { stbDelete, stbErrorMessage, stbHttp, stbPost } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;
const PAGE_SIZE = 20;

type InviteCode = {
  _id: string;
  code: string;
  status: string;
  usedBy?: { username?: string; email?: string } | string | null;
  usedAt?: string | null;
  createdAt?: string | null;
};

function usedByLabel(value?: InviteCode["usedBy"]): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  if (value.username) return value.email ? `${value.username} (${value.email})` : value.username;
  return "-";
}

export function StbInvitePage() {
  const [rows, setRows] = useState<InviteCode[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [count, setCount] = useState(5);

  const load = useCallback(async (nextPage = page) => {
    setLoading(true);
    try {
      const data = await stbPost<{ codes: InviteCode[]; total: number }>("/admin/invite-codes", {
        page: nextPage,
        limit: PAGE_SIZE,
      });
      setRows(data.codes || []);
      setTotal(data.total || 0);
      setPage(nextPage);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取邀请码失败"));
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const generate = async () => {
    try {
      await stbPost("/admin/invite-codes/generate", { count });
      message.success(`已生成 ${count} 个邀请码`);
      void load(1);
    } catch (error) {
      message.error(stbErrorMessage(error, "生成邀请码失败"));
    }
  };

  const remove = async (row: InviteCode) => {
    try {
      await stbDelete(`/admin/invite-codes/${row._id}`);
      message.success("邀请码已删除");
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "删除邀请码失败"));
    }
  };

  const exportCsv = async () => {
    try {
      const response = await stbHttp.get("/admin/invite-codes/export", { responseType: "blob" });
      const url = URL.createObjectURL(response.data as Blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "stb-invite-codes.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      message.error(stbErrorMessage(error, "导出邀请码失败"));
    }
  };

  const columns: ColumnsType<InviteCode> = [
    {
      title: "邀请码",
      dataIndex: "code",
      render: (value: string) => <Text copyable code>{value}</Text>,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (value: string) => (
        <Tag color={value === "unused" ? "green" : "default"}>{value === "unused" ? "未使用" : "已使用"}</Tag>
      ),
    },
    { title: "使用人", width: 220, render: (_, row) => usedByLabel(row.usedBy) },
    {
      title: "使用时间",
      width: 170,
      render: (_, row) => (row.usedAt ? formatDateTime(row.usedAt) : "-"),
    },
    {
      title: "生成时间",
      width: 170,
      render: (_, row) => (row.createdAt ? formatDateTime(row.createdAt) : "-"),
    },
    {
      title: "操作",
      width: 90,
      render: (_, row) => (
        <Popconfirm title="删除该邀请码？" onConfirm={() => void remove(row)}>
          <Button size="small" danger>
            删除
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <SafetyOutlined />
          <span>STB 邀请码</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {total} 个
          </Text>
        </Space>
      }
      extra={
        <Space>
          <InputNumber min={1} max={100} value={count} onChange={(value) => setCount(value || 1)} />
          <Button type="primary" icon={<PlusOutlined />} onClick={() => void generate()}>
            生成
          </Button>
          <Button icon={<DownloadOutlined />} onClick={() => void exportCsv()}>
            导出 CSV
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void load(page)} loading={loading}>
            刷新
          </Button>
        </Space>
      }
    >
      <Table<InviteCode>
        rowKey="_id"
        size="small"
        loading={loading}
        columns={columns}
        dataSource={rows}
        pagination={{
          current: page,
          pageSize: PAGE_SIZE,
          total,
          showSizeChanger: false,
          onChange: (next) => void load(next),
        }}
      />
    </Card>
  );
}
