import { Button, Card, Form, Input, Modal, Select, Space, Switch, Table, Tag, Typography, message } from "antd";
import { CopyOutlined, PlusOutlined, ReloadOutlined, SettingOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  createWechatAccount,
  deleteWechatAccount,
  fetchWechatAccounts,
  fetchWechatCallbackConfig,
  testWechatAccount,
  saveWechatCallbackConfig,
} from "../../lib/api";
import type { WechatAccount, WechatCallbackConfig } from "../../types";

const { Title, Text } = Typography;

type AccountForm = {
  name: string;
  app_id: string;
  app_secret: string;
  account_type: string;
  original_id?: string;
};

export function WechatAccountsPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm<AccountForm>();
  const [callbackAccount, setCallbackAccount] = useState<WechatAccount | null>(null);
  const [callbackConfig, setCallbackConfig] = useState<WechatCallbackConfig | null>(null);
  const [callbackLoading, setCallbackLoading] = useState(false);
  const [callbackForm] = Form.useForm<{ token: string; enabled: boolean }>();

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatAccounts();
      setAccounts(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleCreate = async () => {
    const values = await form.validateFields();
    await createWechatAccount({ ...values, account_type: values.account_type || "service" });
    message.success("公众号已添加");
    setOpen(false);
    form.resetFields();
    await load();
  };

  const handleTest = async (id: number) => {
    await testWechatAccount(id);
    message.success("Token 获取成功");
    await load();
  };

  const openCallback = async (record: WechatAccount) => {
    setCallbackAccount(record);
    setCallbackLoading(true);
    try {
      const config = await fetchWechatCallbackConfig(record.id);
      setCallbackConfig(config);
      callbackForm.setFieldsValue({ token: config.token, enabled: config.enabled });
    } finally {
      setCallbackLoading(false);
    }
  };

  const saveCallback = async () => {
    if (!callbackAccount) return;
    const values = await callbackForm.validateFields();
    setCallbackLoading(true);
    try {
      const config = await saveWechatCallbackConfig(callbackAccount.id, values);
      setCallbackConfig(config);
      message.success("回调配置已保存");
    } finally {
      setCallbackLoading(false);
    }
  };

  const randomToken = () => {
    const chars = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let token = "";
    const values = new Uint32Array(24);
    crypto.getRandomValues(values);
    values.forEach((value) => { token += chars[value % chars.length]; });
    callbackForm.setFieldsValue({ token });
  };

  const callbackUrl = callbackConfig ? `${window.location.origin}${callbackConfig.callback_path}` : "";

  const handleDelete = (record: WechatAccount) => {
    Modal.confirm({
      title: "禁用公众号",
      content: `确认禁用 ${record.name || record.app_id}？禁用后不能再新建或发布草稿。`,
      onOk: async () => {
        await deleteWechatAccount(record.id);
        message.success("已禁用");
        await load();
      },
    });
  };

  return (
    <Card
      title={<Title level={4} style={{ margin: 0 }}>公众号账号</Title>}
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>添加公众号</Button>
        </Space>
      }
    >
      <Table<WechatAccount>
        rowKey="id"
        loading={loading}
        dataSource={accounts}
        pagination={false}
        columns={[
          { title: "名称", dataIndex: "name", render: (value: string, row) => value || row.app_id },
          { title: "AppID", dataIndex: "app_id" },
          { title: "类型", dataIndex: "account_type", render: (value: string) => (value === "subscription" ? "订阅号" : "服务号") },
          {
            title: "状态",
            dataIndex: "enabled",
            render: (value: boolean, row) =>
              !value ? <Tag>已禁用</Tag> : row.last_error ? <Tag color="red">异常</Tag> : <Tag color="green">正常</Tag>,
          },
          {
            title: "最近检查",
            dataIndex: "last_checked_at",
            render: (value?: string | null) => (value ? new Date(value).toLocaleString() : "-"),
          },
          {
            title: "错误",
            dataIndex: "last_error",
            render: (value: string) => (value ? <Text type="danger">{value}</Text> : "-"),
          },
          {
            title: "操作",
            key: "actions",
            render: (_, row) => (
              <Space>
                <Button size="small" onClick={() => void handleTest(row.id)}>测试</Button>
                <Button size="small" icon={<SettingOutlined />} onClick={() => void openCallback(row)}>回调</Button>
                <Button size="small" danger onClick={() => handleDelete(row)}>禁用</Button>
              </Space>
            ),
          },
        ]}
      />
      <Modal
        title={`消息回调 · ${callbackAccount?.name || callbackAccount?.app_id || ""}`}
        open={Boolean(callbackAccount)}
        onOk={() => void saveCallback()}
        confirmLoading={callbackLoading}
        onCancel={() => { setCallbackAccount(null); setCallbackConfig(null); }}
        width={640}
      >
        <Form form={callbackForm} layout="vertical">
          <Form.Item label="服务器地址（URL）" tooltip="在微信公众平台「开发 - 基本配置 - 服务器配置」中填写">
            <Space.Compact style={{ width: "100%" }}>
              <Input readOnly value={callbackUrl} placeholder="保存后生成" />
              <Button icon={<CopyOutlined />} disabled={!callbackUrl} onClick={() => { void navigator.clipboard.writeText(callbackUrl); message.success("已复制"); }}>复制</Button>
            </Space.Compact>
          </Form.Item>
          <Form.Item name="token" label="Token" rules={[{ required: true, message: "请填写 Token" }]} extra="需与微信公众平台服务器配置中的 Token 完全一致">
            <Input addonAfter={<Button size="small" type="link" onClick={randomToken}>随机生成</Button>} />
          </Form.Item>
          <Form.Item name="enabled" label="启用回调" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            消息回调用于接收粉丝文本消息与关注事件。微信要求服务器在 5 秒内响应，未命中关键词时只记录消息，不自动回复。
          </Typography.Paragraph>
        </Form>
      </Modal>
      <Modal title="添加公众号" open={open} onOk={() => void handleCreate()} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical" initialValues={{ account_type: "service" }}>
          <Form.Item name="name" label="名称"><Input placeholder="例如：主服务号" /></Form.Item>
          <Form.Item name="app_id" label="AppID" rules={[{ required: true, message: "请填写 AppID" }]}><Input /></Form.Item>
          <Form.Item name="app_secret" label="AppSecret" rules={[{ required: true, message: "请填写 AppSecret" }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item name="account_type" label="账号类型">
            <Select options={[{ value: "service", label: "服务号" }, { value: "subscription", label: "订阅号" }]} />
          </Form.Item>
          <Form.Item name="original_id" label="原始 ID"><Input placeholder="可选" /></Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
