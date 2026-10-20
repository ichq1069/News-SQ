import { CheckOutlined, DeleteOutlined, LoginOutlined, PlusOutlined, ReloadOutlined, SaveOutlined, UserOutlined } from "@ant-design/icons";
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
import { ProxyGuide } from "../../../components/proxy-guide";
import {
  checkXAccount,
  deleteAccount,
  fetchAccounts,
  fetchXSettings,
  importXAccount,
  saveXSettings,
} from "../../../lib/api";
import type { PlatformAccount } from "../../../types";
import { XBrowserLoginModal } from "./x-browser-login-modal";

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

export function XAccountsPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [cookieText, setCookieText] = useState("");
  const [username, setUsername] = useState("");
  const [saving, setSaving] = useState(false);
  const [checkingId, setCheckingId] = useState<number | null>(null);
  const [proxy, setProxy] = useState("");
  const [proxySaving, setProxySaving] = useState(false);

  const load = useCallback(async () => {
    setIsLoading(true);
    try {
      const [list, setting] = await Promise.all([fetchAccounts("x"), fetchXSettings()]);
      setAccounts(list);
      setProxy(setting.proxy || "");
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
      message.warning("请粘贴 X Cookie");
      return;
    }
    setSaving(true);
    try {
      const account = await importXAccount(cookieText.trim(), username.trim());
      message.success(account.action === "updated" ? "账号已更新" : "账号已添加");
      setAddOpen(false);
      setCookieText("");
      setUsername("");
      await load();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setSaving(false);
    }
  };

  const handleSaveProxy = async () => {
    setProxySaving(true);
    try {
      await saveXSettings(proxy.trim());
      message.success("代理配置已保存");
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setProxySaving(false);
    }
  };

  const handleCheck = async (accountId: number) => {
    setCheckingId(accountId);
    try {
      const updated = await checkXAccount(accountId);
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
          <Avatar size={36} icon={<UserOutlined />} src={record.avatar_url || undefined} style={{ background: "#111111" }}>
            {(record.nickname ?? "I")[0]?.toUpperCase()}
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
        eyebrow="X"
        title="X 账号"
        description="在弹窗浏览器里登录 X 自动获取 Cookie，也可以手动粘贴 Cookie（需包含 auth_token 与 ct0）"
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

      <Card title="全局代理" size="small" style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space.Compact style={{ width: "100%", maxWidth: 560 }}>
          <Input
            value={proxy}
            onChange={(event) => setProxy(event.target.value)}
            placeholder="例如 http://127.0.0.1:7890 或 socks5://127.0.0.1:7891"
          />
          <Button type="primary" icon={<SaveOutlined />} loading={proxySaving} onClick={() => void handleSaveProxy()}>
            保存
          </Button>
        </Space.Compact>
        <Alert
          style={{ marginTop: 12 }}
          type="info"
          showIcon
          message="服务器无法直连 X 时需配置代理；代理不可用会导致采集任务整体失败。"
        />
        <ProxyGuide />
      </Card>

      <Card style={{ borderColor: "#303030" }}>
        {isLoading ? (
          <div style={{ textAlign: "center", padding: 48 }}>
            <Spin />
          </div>
        ) : accounts.length === 0 ? (
          <Empty description="还没有 X 账号" />
        ) : (
          <Table rowKey="id" dataSource={accounts} columns={columns} pagination={false} />
        )}
      </Card>

      <XBrowserLoginModal
        open={browserOpen}
        proxy={proxy}
        onClose={() => setBrowserOpen(false)}
        onImported={() => {
          setBrowserOpen(false);
          void load();
        }}
      />

      <Modal
        title="添加 X 账号"
        open={addOpen}
        onCancel={() => setAddOpen(false)}
        onOk={() => void handleImport()}
        confirmLoading={saving}
        okText="导入"
        width={640}
      >
        <Form layout="vertical">
          <Form.Item label="Cookie" required extra="从浏览器开发者工具复制 Request Headers 中的 Cookie 整串">
            <TextArea rows={6} value={cookieText} onChange={(event) => setCookieText(event.target.value)} placeholder="auth_token=...; ct0=...; twid=u%3D..." />
          </Form.Item>
          <Form.Item label="用户名（可选）" extra="自动识别失败时填写，例如 natgeo 或 https://x.com/natgeo">
            <Input value={username} onChange={(event) => setUsername(event.target.value)} placeholder="X 用户名" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
