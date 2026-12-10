import { useCallback, useEffect, useState } from "react";
import { Card, Input, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { TeamOutlined } from "@ant-design/icons";

import { queryQtbStbUsers } from "../../lib/api";
import type { QtbStbUser } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;
const PAGE_SIZE = 20;

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

export function StbUsersPage() {
  const [items, setItems] = useState<QtbStbUser[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (nextPage = page, nextKeyword = keyword) => {
    setLoading(true);
    try {
      const data = await queryQtbStbUsers({
        page: nextPage,
        page_size: PAGE_SIZE,
        keyword: nextKeyword || undefined,
      });
      setItems(data.items || []);
      setTotal(data.total || 0);
      setPage(nextPage);
    } catch {
      message.error("读取 STB 用户失败");
    } finally {
      setLoading(false);
    }
  }, [page, keyword]);

  useEffect(() => {
    void load(1, "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const columns: ColumnsType<QtbStbUser> = [
    {
      title: "用户名",
      dataIndex: "username",
      render: (value: string, record) => (
        <Space>
          <Text strong>{value || "(未命名)"}</Text>
          {record.founder && <Tag color="gold">创始人</Tag>}
        </Space>
      ),
    },
    { title: "邮箱", dataIndex: "email", render: (value: string) => value || "-" },
    { title: "角色", dataIndex: "role", width: 100, render: (value: string) => value || "-" },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag color={value === "active" || value === "normal" ? "green" : "default"}>{value || "-"}</Tag>
      ),
    },
    { title: "存储组", dataIndex: "storageGroupId", width: 160, render: (value: string) => value || "-" },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value: string | null) => formatTime(value) },
    { title: "最后登录", dataIndex: "lastLogin", width: 170, render: (value: string | null) => formatTime(value) },
  ];

  return (
    <Card
      title={
        <Space>
          <TeamOutlined />
          <span>STB 用户</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {total} 个账号（密码字段不下发）
          </Text>
        </Space>
      }
      extra={
        <Input.Search
          allowClear
          placeholder="搜索用户名或邮箱"
          style={{ width: 240 }}
          onSearch={(value) => {
            setKeyword(value.trim());
            void load(1, value.trim());
          }}
        />
      }
    >
      <Table<QtbStbUser>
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
          onChange: (nextPage) => void load(nextPage, keyword),
          showTotal: (count) => `共 ${count} 个用户`,
        }}
      />
    </Card>
  );
}
