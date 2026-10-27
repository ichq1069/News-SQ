import {
  ApiOutlined,
  DeleteOutlined,
  GlobalOutlined,
  MobileOutlined,
  PlusOutlined,
  QrcodeOutlined,
  ReloadOutlined,
  UserOutlined,
} from "@ant-design/icons";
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
  Tabs,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { PageHeader } from "../../../components/layout/app-shell";
import {
  createDouyinAccount,
  deleteDouyinAccount,
  fetchDouyinAccounts,
  fetchDouyinQrStatus,
  loginDouyinSms,
  sendDouyinSms,
  startDouyinQrLogin,
  testDouyinAccount,
} from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { DouyinAccount, DouyinQrStatus } from "../../../types";

const { Text, Paragraph } = Typography;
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
  if (status === "active") {
    return "green";
  }
  if (status === "error") {
    return "red";
  }
  if (status === "pending") {
    return "orange";
  }
  return "default";
}

export function DouyinAccountsPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<DouyinAccount[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [activeTab, setActiveTab] = useState("cookie");

  // Cookie
  const [cookieText, setCookieText] = useState("");
  const [cookieSaving, setCookieSaving] = useState(false);

  // QR
  const [qrSessionId, setQrSessionId] = useState("");
  const [qrStatus, setQrStatus] = useState<DouyinQrStatus | null>(null);
  const [qrStarting, setQrStarting] = useState(false);
  const [qrLabel, setQrLabel] = useState("准备生成二维码");
  const qrConfirmedRef = useRef(false);

  // SMS
  const [smsForm] = Form.useForm();
  const [smsSending, setSmsSending] = useState(false);
  const [smsLogging, setSmsLogging] = useState(false);
  const [smsSessionId, setSmsSessionId] = useState("");

  // test
  const [testingId, setTestingId] = useState<number | null>(null);

  const loadAccounts = useCallback(async () => {
    setIsLoading(true);
    try {
      const list = await fetchDouyinAccounts();
      setAccounts(list);
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  useEffect(() => {
    if (!qrSessionId || qrStatus?.status === "confirmed" || qrStatus?.status === "expired" || qrStatus?.status === "error") {
      return;
    }
    const interval = window.setInterval(async () => {
      try {
        const polled = await fetchDouyinQrStatus(qrSessionId);
        setQrStatus(polled);
        if (polled.status === "scanned") {
          setQrLabel("已扫码，请在手机端确认登录");
        } else if (polled.status === "expired") {
          setQrLabel("二维码已过期，请刷新");
        } else if (polled.status === "confirmed" && !qrConfirmedRef.current) {
          qrConfirmedRef.current = true;
          setQrLabel("账号绑定成功");
          void loadAccounts();
        } else if (polled.status === "error") {
          setQrLabel(polled.error || "登录失败，请重试");
        }
      } catch {
        // ignore transient polling errors
      }
    }, 2000);
    return () => window.clearInterval(interval);
  }, [qrSessionId, qrStatus?.status, loadAccounts]);

  async function submitCookie() {
    const trimmed = cookieText.trim();
    if (!trimmed) {
      message.warning("请粘贴 Cookie 字符串");
      return;
    }
    setCookieSaving(true);
    try {
      await createDouyinAccount(trimmed);
      message.success("账号添加成功");
      setCookieText("");
      setAddOpen(false);
      void loadAccounts();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setCookieSaving(false);
    }
  }

  async function startQr() {
    setQrStarting(true);
    setQrStatus(null);
    setQrLabel("正在生成二维码…");
    qrConfirmedRef.current = false;
    try {
      const started = await startDouyinQrLogin();
      setQrSessionId(started.session_id);
      setQrLabel("请使用抖音 App 扫描二维码");
    } catch (caught) {
      setQrLabel(errText(caught));
    } finally {
      setQrStarting(false);
    }
  }

  async function submitSms() {
    const values = await smsForm.validateFields();
    if (!smsSessionId) {
      setSmsSending(true);
      try {
        const started = await sendDouyinSms(values.phone);
        setSmsSessionId(started.session_id);
        message.success("验证码已发送，请查收短信");
      } catch (caught) {
        message.error(errText(caught));
      } finally {
        setSmsSending(false);
      }
      return;
    }
    setSmsLogging(true);
    try {
      await loginDouyinSms({ phone: values.phone, code: values.code, session_id: smsSessionId });
      message.success("账号添加成功");
      setSmsSessionId("");
      smsForm.resetFields();
      setAddOpen(false);
      void loadAccounts();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setSmsLogging(false);
    }
  }

  async function onTest(account: DouyinAccount) {
    setTestingId(account.id);
    try {
      await testDouyinAccount(account.id);
      message.success(`「${account.nickname || account.external_user_id || account.id}」登录态有效`);
      void loadAccounts();
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setTestingId(null);
    }
  }

  async function onDelete(account: DouyinAccount) {
    try {
      await deleteDouyinAccount(account.id);
      message.success("已删除");
      void loadAccounts();
    } catch (caught) {
      message.error(errText(caught));
    }
  }

  function openAdd() {
    setActiveTab("cookie");
    setQrSessionId("");
    setQrStatus(null);
    setQrLabel("准备生成二维码");
    qrConfirmedRef.current = false;
    setSmsSessionId("");
    smsForm.resetFields();
    setAddOpen(true);
  }

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="抖音账号"
        description="管理用于采集的抖音登录态。支持 Cookie、扫码、手机验证码三种方式。"
        action={
          <Button type="primary" icon={<PlusOutlined />} onClick={openAdd}>
            添加账号
          </Button>
        }
      />

      <Button icon={<ReloadOutlined />} onClick={() => void loadAccounts()} style={{ marginBottom: 16 }}>
        刷新
      </Button>

      {isLoading ? (
        <Spin />
      ) : accounts.length === 0 ? (
        <Empty description="还没有抖音账号，点击右上角「添加账号」" />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: 16 }}>
          {accounts.map((account) => (
            <Card
              key={account.id}
              size="small"
              style={{ borderColor: "#303030" }}
              styles={{ body: { padding: 16 } }}
              title={
                <Space align="center">
                  <Avatar size={36} src={account.avatar_url || undefined} icon={<UserOutlined />} style={{ background: "#111111" }}>
                    {(account.nickname || "?")[0]}
                  </Avatar>
                  <div>
                    <div style={{ fontWeight: 600 }}>{account.nickname || "未命名账号"}</div>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {account.external_user_id || "未获取 sec_uid"}
                    </Text>
                  </div>
                </Space>
              }
              extra={<Tag color={statusColor(account.status)}>{account.status}</Tag>}
              actions={[
                <Button key="test" size="small" icon={<ApiOutlined />} loading={testingId === account.id} onClick={() => void onTest(account)}>
                  检测
                </Button>,
                <Button
                  key="crawl"
                  size="small"
                  icon={<GlobalOutlined />}
                  onClick={() => navigate(`/platforms/douyin/crawl?account_id=${account.id}`)}
                >
                  去采集
                </Button>,
                <Popconfirm key="del" title="确定删除该账号？" onConfirm={() => void onDelete(account)}>
                  <Button size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>,
              ]}
            >
              {account.status_message ? (
                <Paragraph type={account.status === "error" ? "danger" : "secondary"} ellipsis={{ rows: 2 }} style={{ marginBottom: 0, fontSize: 12 }}>
                  {account.status_message}
                </Paragraph>
              ) : (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  创建于 {account.created_at ? formatDateTime(account.created_at) : "—"}
                </Text>
              )}
            </Card>
          ))}
        </div>
      )}

      <Modal
        title="添加抖音账号"
        open={addOpen}
        onCancel={() => setAddOpen(false)}
        footer={null}
        width={560}
        destroyOnHidden
      >
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: "cookie",
              label: (
                <span>
                  <ApiOutlined /> Cookie
                </span>
              ),
              children: (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Alert
                    type="info"
                    showIcon
                    message="在浏览器登录抖音后复制 Cookie 字符串粘贴到下方。"
                    description="Cookie 需包含 UIFID，否则接口会被风控拦截。"
                  />
                  <TextArea rows={6} value={cookieText} onChange={(e) => setCookieText(e.target.value)} placeholder="aid=...; msToken=...; ttwid=...; UIFID=...;" />
                  <Button type="primary" block loading={cookieSaving} onClick={() => void submitCookie()}>
                    保存并校验
                  </Button>
                </Space>
              ),
            },
            {
              key: "qr",
              label: (
                <span>
                  <QrcodeOutlined /> 扫码
                </span>
              ),
              children: (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Card
                    styles={{ body: { display: "flex", alignItems: "center", justifyContent: "center", padding: 24, minHeight: 220, background: "#1f1f1f" } }}
                    style={{ borderColor: "#303030" }}
                  >
                    {qrStatus?.qr_image_data_url ? (
                      <img src={qrStatus.qr_image_data_url} alt="抖音登录二维码" style={{ width: 180, height: 180, borderRadius: 8, background: "#fff", padding: 8 }} />
                    ) : (
                      <div
                        style={{
                          width: 180,
                          height: 180,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          background: "#262626",
                          borderRadius: 8,
                          color: "rgba(255,255,255,0.3)",
                          fontSize: 28,
                          fontWeight: 700,
                        }}
                      >
                        QR
                      </div>
                    )}
                  </Card>
                  <div style={{ textAlign: "center" }}>
                    <Text strong style={{ display: "block", marginBottom: 4 }}>
                      {qrLabel}
                    </Text>
                    {qrStatus?.qr_url ? (
                      <a href={qrStatus.qr_url} target="_blank" rel="noreferrer">
                        打开二维码链接
                      </a>
                    ) : null}
                  </div>
                  <Button block icon={<QrcodeOutlined />} loading={qrStarting} onClick={() => void startQr()}>
                    {qrSessionId ? "刷新二维码" : "生成二维码"}
                  </Button>
                </Space>
              ),
            },
            {
              key: "sms",
              label: (
                <span>
                  <MobileOutlined /> 短信
                </span>
              ),
              children: (
                <Form form={smsForm} layout="vertical">
                  <Form.Item name="phone" label="手机号" rules={[{ required: true, message: "请输入手机号" }]}>
                    <Input placeholder="请输入抖音账号手机号" />
                  </Form.Item>
                  <Form.Item name="code" label="短信验证码" rules={[{ required: smsSessionId !== "", message: "请输入验证码" }]}>
                    <Input placeholder={smsSessionId ? "请输入收到的验证码" : "先发送验证码"} disabled={!smsSessionId} />
                  </Form.Item>
                  <Space.Compact style={{ width: "100%" }}>
                    <Button
                      block
                      loading={smsSending || smsLogging}
                      onClick={() => void submitSms().catch(() => undefined)}
                      style={{ flex: smsSessionId ? 1 : "unset" }}
                    >
                      {smsSessionId ? "登录" : "发送验证码"}
                    </Button>
                    {smsSessionId ? (
                      <Button
                        onClick={() => {
                          setSmsSessionId("");
                          smsForm.resetFields(["code"]);
                        }}
                      >
                        重置
                      </Button>
                    ) : null}
                  </Space.Compact>
                </Form>
              ),
            },
          ]}
        />
      </Modal>
    </div>
  );
}
