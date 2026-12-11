import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Form,
  Image,
  Input,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { PlusOutlined, QrcodeOutlined, ReloadOutlined } from "@ant-design/icons";

import { stbErrorMessage, stbGet, stbPost, stbPut } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

type ChannelRow = {
  id: number;
  name: string;
  channel: string;
  accountName: string;
  enabled: boolean;
  scanCount: number;
  subscribeCount: number;
  todayScan: number;
  unlockCount: number;
  qrUrl: string;
  codeType: string;
  page: string;
  bindingName: string;
  createdAt: string;
};

export function StbMiniChannelsPage() {
  const [rows, setRows] = useState<ChannelRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createLoading, setCreateLoading] = useState(false);
  const [form] = Form.useForm();
  const [editRow, setEditRow] = useState<ChannelRow | null>(null);
  const [saving, setSaving] = useState(false);
  const [editForm] = Form.useForm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await stbGet<{ qrcodes: ChannelRow[] }>("/admin/mini-channels");
      setRows(data.qrcodes || []);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取渠道码失败"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const createChannel = async () => {
    const values = await form.validateFields();
    setCreateLoading(true);
    try {
      await stbPost("/admin/mini-channels", values);
      message.success("渠道码已创建");
      setCreating(false);
      form.resetFields();
      void load();
    } catch (error) {
      message.error(stbErrorMessage(error, "创建渠道码失败"));
    } finally {
      setCreateLoading(false);
    }
  };

  const openEdit = (row: ChannelRow) => {
    setEditRow(row);
    editForm.setFieldsValue({ name: row.name, qr_url: row.qrUrl, enabled: row.enabled });
  };

  const saveEdit = async () => {
    if (!editRow) return;
    const values = await editForm.validateFields();
    setSaving(true);
    try {
      await stbPut(`/admin/mini-channels/${editRow.id}`, values);
      message.success("渠道码已更新");
      setEditRow(null);
      void load();
    } catch (error) {
      message.error(stbErrorMessage(error, "更新渠道码失败"));
    } finally {
      setSaving(false);
    }
  };

  const columns: ColumnsType<ChannelRow> = [
    {
      title: "渠道码",
      width: 84,
      render: (_, row) =>
        row.qrUrl ? (
          <Image src={row.qrUrl} width={56} preview={{ src: row.qrUrl }} />
        ) : (
          <Text type="secondary">-</Text>
        ),
    },
    {
      title: "名称",
      render: (_, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{row.name}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>{row.channel}</Text>
        </Space>
      ),
    },
    { title: "账号", width: 120, render: (_, row) => row.accountName || "-" },
    {
      title: "类型",
      width: 90,
      render: (_, row) => (
        <Tag color={row.codeType === "official" ? "blue" : "green"}>{row.codeType}</Tag>
      ),
    },
    { title: "扫码 / 今日", width: 110, render: (_, row) => `${row.scanCount ?? 0} / ${row.todayScan ?? 0}` },
    { title: "关注 / 解锁", width: 110, render: (_, row) => `${row.subscribeCount ?? 0} / ${row.unlockCount ?? 0}` },
    {
      title: "启用",
      width: 80,
      render: (_, row) => <Tag color={row.enabled ? "green" : "default"}>{row.enabled ? "启用" : "停用"}</Tag>,
    },
    { title: "创建时间", width: 160, render: (_, row) => (row.createdAt ? formatDateTime(row.createdAt) : "-") },
    { title: "操作", width: 80, render: (_, row) => <Button size="small" onClick={() => openEdit(row)}>编辑</Button> },
  ];

  return (
    <Card
      title={
        <Space>
          <QrcodeOutlined />
          <span>小程序渠道码</span>
        </Space>
      }
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreating(true)}>新增渠道码</Button>
        </Space>
      }
    >
      <Table<ChannelRow>
        rowKey="id"
        size="small"
        loading={loading}
        columns={columns}
        dataSource={rows}
        pagination={false}
      />

      <Modal
        title="新增小程序渠道码"
        open={creating}
        onCancel={() => setCreating(false)}
        confirmLoading={createLoading}
        onOk={() => void createChannel()}
        okText="创建渠道码"
      >
        <Form form={form} layout="vertical" initialValues={{ code_type: "auto" }}>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入渠道名称" }]}>
            <Input maxLength={64} placeholder="渠道名称，如 抖音主页" />
          </Form.Item>
          <Form.Item name="channel" label="渠道标识" rules={[{ required: true, message: "请输入渠道标识" }]}>
            <Input maxLength={64} placeholder="字母/数字/_/-" />
          </Form.Item>
          <Form.Item name="code_type" label="二维码类型">
            <Select
              options={[
                { label: "自动（公众号优先，回退小程序码）", value: "auto" },
                { label: "公众号带参二维码", value: "official" },
                { label: "小程序码", value: "wxacode" },
              ]}
            />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(prev, next) => prev.code_type !== next.code_type}>
            {({ getFieldValue }) =>
              getFieldValue("code_type") !== "official" ? (
                <Form.Item name="page" label="落地页面（可选）">
                  <Input maxLength={128} placeholder="pages/index/index" />
                </Form.Item>
              ) : null
            }
          </Form.Item>
          <Form.Item name="qr_url" label="自定义二维码图（可选）">
            <Input maxLength={2048} placeholder="留空自动生成" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="编辑渠道码"
        open={Boolean(editRow)}
        onCancel={() => setEditRow(null)}
        confirmLoading={saving}
        onOk={() => void saveEdit()}
      >
        <Form form={editForm} layout="vertical">
          <Form.Item name="name" label="名称">
            <Input maxLength={64} />
          </Form.Item>
          <Form.Item name="qr_url" label="二维码图">
            <Input maxLength={2048} placeholder="留空自动生成，可替换为自定义图片链接" />
          </Form.Item>
          <Form.Item name="enabled" label="启用状态" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
