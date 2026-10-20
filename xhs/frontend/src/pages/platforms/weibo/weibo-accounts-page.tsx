import { CheckOutlined, DeleteOutlined, LoginOutlined, PlusOutlined, ReloadOutlined, UserOutlined } from "@ant-design/icons";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Empty,
  Form,
  Input,
  message,
  Modal,
  Popconfirm,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import { checkWeiboAccount, deleteAccount, fetchAccounts, importWeiboAccount } from "../../../lib/api";
import type { PlatformAccount } from "../../../types";
import { WeiboBrowserLoginModal } from "./weibo-browser-login-modal";

const { Text } = Typography;
const { TextArea } = Input;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

function statusColor(status: string): string {
  if (status === "active") return "green";
  if (status === "expired") return "red";
  return "default";
}

export function WeiboAccountsPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [cookieText, setCookieText] = useState("");
  const [saving, setSaving] = useState(false);
  const [checkingId, setCheckingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setIsLoading(true);
    try {
      setAccounts(await fetchAccounts("weibo"));
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleImport = async () => {
    if (!cookieText.trim()) {
      message.warning("请粘贴微博 Cookie");
      return;
    }
    setSaving(true);
    try {
      const account = await importWeiboAccount(cookieText.trim());
      message.success(account.action === "updated" ? "账号已更新" : "账号已添加");
      setAddOpen(false);
      setCookieText("");
      await load();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setSaving(false);
    }
  };

  const handleCheck = async (accountId: number) => {
    setCheckingId(accountId);
    try {
      const updated = await checkWeiboAccount(accountId);
      if (updated.status === "active") {
        message.success("账号状态正常");
      } else if (updated.status === "expired") {
        message.warning(`账号已过期：${updated.status_message || "请更新 Cookie"}`);
      } else {
        message.info(updated.status_message || "检查未完成");
      }
      await load();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setCheckingId(null);
    }
  };

  const handleDelete = async (accountId: number) => {
    try {
      await deleteAccount(accountId);
      message.success("账号已删除");
      await load();
    } catch (caught) {
      message.error(errText(caught));
    }
  };

  const columns = [
    {
      title: "账号",
      key: "account",
      render: (_: unknown, record: PlatformAccount) => (
        <Space>
          <Avatar size={36} icon={<UserOutlined />} src={record.avatar_url || undefined} style={{ background: "#e6162d" }}>
            {(record.nickname ?? "W")[0]?.toUpperCase()}
          </Avatar>
          <div>
            <div style={{ fontWeight: 600 }}>{record.nickname || `UID ${record.external_user_id || "-"}`}</div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {record.external_user_id ? `uid: ${record.external_user_id}` : "uid 未知"}
            </Text>
          </div>
        </Space>
      ),
    },
    {
      title: "状态",
      key: "status",
      render: (_: unknown, record: PlatformAccount) => (
        <Space direction="vertical" size={2}>
          <Tag color={statusColor(record.status)}>{record.status.toUpperCase()}</Tag>
          {record.status_message ? (
            <Text type="secondary" style={{ fontSize: 12, maxWidth: 320 }} ellipsis={{ tooltip: record.status_message }}>
              {record.status_message}
            </Text>
          ) : null}
        </Space>
      ),
    },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      key: "updated_at",
      render: (value: string | null) => <Text type="secondary">{value ? value.replace("T", " ").slice(0, 19) : "-"}</Text>,
    },
    {
      title: "操作",
      key: "actions",
      render: (_: unknown, record: PlatformAccount) => (
        <Space>
          <Button
            size="small"
            icon={<CheckOutlined />}
            loading={checkingId === record.id}
            onClick={() => void handleCheck(record.id)}
          >
            连通性测试
          </Button>
          <Popconfirm title="确定删除该账号？" onConfirm={() => void handleDelete(record.id)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1100 }}>
      <PageHeader
        eyebrow="WEIBO"
        title="微博账号"
        description="在弹窗浏览器里登录微博自动获取 Cookie，也可以手动粘贴 Cookie（需包含 SUB 与 XSRF-TOKEN 字段）"
        action={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button icon={<PlusOutlined />} onClick={() => setAddOpen(true)}>
              粘贴 Cookie
            </Button>
            <Button type="primary" icon={<LoginOutlined />} onClick={() => setBrowserOpen(true)}>
              浏览器登录
            </Button>
          </Space>
        }
      />

      <Card style={{ borderColor: "#303030" }}>
        {isLoading ? (
          <div style={{ textAlign: "center", padding: 48 }}>
            <Spin />
          </div>
        ) : accounts.length === 0 ? (
          <Empty description="尚未配置微博账号">
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setAddOpen(true)}>
              添加账号
            </Button>
          </Empty>
        ) : (
          <Table rowKey="id" columns={columns} dataSource={accounts} pagination={false} />
        )}
      </Card>

      <WeiboBrowserLoginModal
        open={browserOpen}
        proxy=""
        onClose={() => setBrowserOpen(false)}
        onImported={() => {
          setBrowserOpen(false);
          void load();
        }}
      />

      <Modal
        title="添加微博账号"
        open={addOpen}
        onCancel={() => setAddOpen(false)}
        onOk={() => void handleImport()}
        confirmLoading={saving}
        okText="保存"
        width={640}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="如何获取 Cookie"
          description="在浏览器登录 weibo.com 后，打开开发者工具 Network 面板，复制任意请求的 Cookie 请求头内容粘贴到下方。缺少 SUB 或 XSRF-TOKEN 会被拒绝。"
        />
        <Form layout="vertical">
          <Form.Item label="Cookie 字符串" required>
            <TextArea
              rows={6}
              value={cookieText}
              onChange={(e) => setCookieText(e.target.value)}
              placeholder="SUB=...; XSRF-TOKEN=...; WBPSESS=..."
/>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
