import { Button, Card, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, Typography, message } from "antd";
import { CopyOutlined, LineChartOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  createWechatQrcode,
  deleteWechatQrcode,
  fetchWechatAlbumBindings,
  fetchWechatAccounts,
  fetchWechatMiniGroups,
  fetchWechatMiniPages,
  fetchWechatQrcodes,
  rebuildWechatQrcode,
  updateWechatQrcode,
} from "../../lib/api";
import type { WechatAccount, WechatAlbumBinding, WechatQrcode } from "../../types";

const { Title, Text, Paragraph } = Typography;

type QrcodeForm = {
  account_id: number;
  name: string;
  channel: string;
  subscribe_reply: string;
  scan_reply: string;
  binding_id?: number | null;
  action_type: string;
  group_id?: number;
  page_key?: string;
  points?: number;
  once?: boolean;
};

export function WechatQrcodesPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [items, setItems] = useState<WechatQrcode[]>([]);
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [miniId, setMiniId] = useState<number>();
  const [groupOptions, setGroupOptions] = useState<{ value: number; label: string }[]>([]);
  const [pageOptions, setPageOptions] = useState<{ value: string; label: string }[]>([]);
  const [actionType, setActionType] = useState("album");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<WechatQrcode | null>(null);
  const [form] = Form.useForm<QrcodeForm>();
  const accountMap = useMemo(() => new Map(accounts.map((item) => [item.id, item])), [accounts]);
  const bindingMap = useMemo(() => new Map(bindings.map((item) => [item.id, item])), [bindings]);
  const groupMap = useMemo(() => new Map(groupOptions.map((item) => [item.value, item.label])), [groupOptions]);
  const pageMap = useMemo(() => new Map(pageOptions.map((item) => [item.value, item.label])), [pageOptions]);

  const actionMeta = (row: WechatQrcode) => {
    const config = row.action_config || {};
    const businessDay = String(config.business_day || "");
    if (row.action_type === "points") {
      return { label: "发放积分", color: "gold", detail: `+${Number(config.points || 0)} 积分 · ${config.once === false ? "每次扫码" : "每人一次"}` };
    }
    if (row.action_type === "group") {
      return { label: "加入用户组", color: "purple", detail: groupMap.get(Number(config.group_id || 0)) || "未选择用户组" };
    }
    if (row.action_type === "page") {
      const key = String(config.page_key || "");
      return { label: "打开小程序页面", color: "blue", detail: pageMap.get(key) || key || "未选择页面" };
    }
    const binding = row.binding_id ? bindingMap.get(row.binding_id) : undefined;
    const base = binding
      ? (binding.album_name || binding.album_id)
      : (businessDay ? "默认公共分享" : "未绑定相册");
    return {
      label: "打开相册",
      color: "cyan",
      detail: businessDay ? `${base} · ${businessDay}` : base,
    };
  };

  const load = async (nextAccountId = accountId) => {
    setLoading(true);
    try {
      const data = await fetchWechatQrcodes({ account_id: nextAccountId });
      setItems(data.items);
    } finally {
      setLoading(false);
    }
  };

  const loadBindings = async (nextAccountId = accountId) => {
    if (!nextAccountId) { setBindings([]); return; }
    try {
      const data = await fetchWechatAlbumBindings({ account_id: nextAccountId });
      setBindings(data.items);
    } catch {
      setBindings([]);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      const data = { items: items.filter((item) => item.enabled) };
      setAccounts(data.items);
      const mini = data.items.find((item) => item.account_type === "mini");
      if (mini) {
        setMiniId(mini.id);
        void fetchWechatMiniGroups(mini.id).then((result) => setGroupOptions(result.items.map((group) => ({ value: group.id, label: group.name })))).catch(() => setGroupOptions([]));
        void fetchWechatMiniPages(mini.id).then((result) => setPageOptions(result.items.filter((page) => page.page_key !== "app_home" && !page.page_key.startsWith("app_")).map((page) => ({ value: page.page_key, label: `${page.title}（${page.page_key}）` })))).catch(() => setPageOptions([]));
      }
      void load(undefined);
    });
  }, []);

  useEffect(() => { void loadBindings(accountId); }, [accountId]);

  const openCreate = () => {
    if (!accountId) {
      message.warning("请先绑定公众号");
      return;
    }
    setEditing(null);
    setActionType("album");
    form.setFieldsValue({ account_id: accountId, name: "", channel: "", subscribe_reply: "", scan_reply: "", binding_id: null, action_type: "album", once: true });
    setOpen(true);
  };

  const openEdit = (record: WechatQrcode) => {
    setEditing(record);
    void loadBindings(record.account_id);
    form.setFieldsValue({
      account_id: record.account_id,
      name: record.name,
      channel: record.channel,
      subscribe_reply: record.subscribe_reply,
      scan_reply: record.scan_reply,
      binding_id: record.binding_id ?? null,
      action_type: record.action_type || "album",
      group_id: Number((record.action_config || {}).group_id || 0) || undefined,
      page_key: String((record.action_config || {}).page_key || "") || undefined,
      points: Number((record.action_config || {}).points || 0) || undefined,
      once: (record.action_config || {}).once !== false,
    });
    setActionType(record.action_type || "album");
    setOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    const actionConfig: Record<string, unknown> = {};
    if (values.action_type === "group") actionConfig.group_id = values.group_id;
    if (values.action_type === "page") actionConfig.page_key = values.page_key;
    if (values.action_type === "points") {
      actionConfig.points = values.points;
      actionConfig.once = values.once !== false;
    }
    if (editing) {
      await updateWechatQrcode(editing.id, {
        name: values.name,
        subscribe_reply: values.subscribe_reply,
        scan_reply: values.scan_reply,
        binding_id: values.action_type === "album" ? (values.binding_id ?? 0) : undefined,
        action_type: values.action_type,
        action_config: actionConfig,
      });
      message.success("渠道已更新");
    } else {
      if (!accountId) {
        message.warning("请先绑定公众号");
        return;
      }
      await createWechatQrcode({
        ...values,
        account_id: accountId,
        binding_id: values.action_type === "album" ? values.binding_id ?? undefined : undefined,
        action_type: values.action_type,
        action_config: actionConfig,
      });
      message.success("二维码已生成");
    }
    setOpen(false);
    await load();
  };

  const disable = (record: WechatQrcode) => {
    Modal.confirm({
      title: "停用渠道二维码",
      content: `停用后，扫码进入「${record.name || record.channel}」不再计数与自动回复。`,
      onOk: async () => {
        await deleteWechatQrcode(record.id);
        message.success("已停用");
        await load();
      },
    });
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap>
          <Select
            style={{ width: 240 }}
            allowClear
            placeholder="全部公众号"
            value={accountId}
            onChange={(value) => { setAccountId(value); void load(value); void loadBindings(value); }}
            options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
        </Space>
      </Card>

      <Card
        title={<Title level={4} style={{ margin: 0 }}>渠道二维码</Title>}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>生成二维码</Button>}
      >
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          每个渠道使用独立场景值。粉丝扫码关注时自动记录来源，并可按渠道配置欢迎语。二维码为永久二维码；历史临时码过期后点“重建”换新码。
        </Paragraph>
        <Table<WechatQrcode>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={false}
          columns={[
            {
              title: "二维码",
              dataIndex: "qr_url",
              width: 110,
              render: (value: string, row) => value
                ? <img src={value} alt={row.channel} style={{ width: 84, height: 84, objectFit: "contain", border: "1px solid #f0f0f0", borderRadius: 8 }} />
                : <Text type="secondary">-</Text>,
            },
            { title: "渠道名称", dataIndex: "name", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value || row.channel}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.channel}</Text></Space> },
            {
              title: "来源公众号",
              dataIndex: "account_name",
              width: 150,
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Text>{value || accountMap.get(row.account_id)?.name || "-"}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>{accountMap.get(row.account_id)?.account_type || row.account_type || ""}</Text>
                </Space>
              ),
            },
            { title: "新增关注", dataIndex: "subscribe_count", width: 100, render: (value: number) => <Text strong>{value}</Text> },
            { title: "扫码次数", dataIndex: "scan_count", width: 100 },
            { title: "解锁次数", dataIndex: "unlock_count", width: 100, render: (value?: number) => value || 0 },
            {
              title: "扫码动作",
              dataIndex: "action_type",
              width: 190,
              render: (_, row) => {
                const meta = actionMeta(row);
                return (
                  <Space direction="vertical" size={0}>
                    <Tag color={meta.color} style={{ marginInlineEnd: 0 }}>{meta.label}</Tag>
                    <Text type="secondary" style={{ fontSize: 12 }}>{meta.detail}</Text>
                  </Space>
                );
              },
            },
            { title: "关注回复", dataIndex: "subscribe_reply", ellipsis: true, render: (value: string) => value || <Text type="secondary">未配置</Text> },
            { title: "状态", dataIndex: "enabled", width: 90, render: (value: boolean) => value ? <Tag color="green">启用</Tag> : <Tag>已停用</Tag> },
            {
              title: "操作",
              key: "actions",
              width: 330,
              render: (_, row) => (
                <Space>
                  <Button size="small" icon={<LineChartOutlined />} onClick={() => navigate(`/wechat/qrcodes/${row.id}/stats`)}>统计</Button>
                  <Button size="small" onClick={() => {
                    Modal.confirm({
                      title: "重建二维码",
                      content: `将按渠道标识「${row.channel}」重新生成永久二维码，旧图片随即失效，需重新分发。`,
                      onOk: async () => {
                        const next = await rebuildWechatQrcode(row.id);
                        message.success("已重建，请使用新二维码");
                        setItems((current) => current.map((item) => item.id === row.id ? next : item));
                      },
                    });
                  }}>重建</Button>
                  <Button size="small" icon={<CopyOutlined />} disabled={!row.qr_url} onClick={() => { void navigator.clipboard.writeText(row.qr_url); message.success("二维码链接已复制"); }}>复制</Button>
                  <Button size="small" onClick={() => openEdit(row)}>编辑</Button>
                  <Button size="small" danger disabled={!row.enabled} onClick={() => disable(row)}>停用</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal title={editing ? "编辑渠道二维码" : "生成渠道二维码"} open={open} onOk={() => void submit()} onCancel={() => setOpen(false)} destroyOnClose width={640}>
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="渠道名称" rules={[{ required: true, message: "请填写渠道名称" }]}>
            <Input placeholder="例如：安卓 App 用户" maxLength={64} />
          </Form.Item>
          <Form.Item
            name="channel"
            label="渠道标识"
            rules={editing ? [] : [{ required: true, message: "请填写渠道标识" }]}
            extra="仅支持字母、数字、下划线、短横线；生成后不可修改，用于扫码归因"
          >
            <Input placeholder="例如：android_app" disabled={Boolean(editing)} maxLength={64} />
          </Form.Item>
          <Form.Item name="subscribe_reply" label="关注欢迎语" extra="新粉丝扫码关注后自动回复，留空则不回复">
            <Input.TextArea rows={3} maxLength={600} showCount />
          </Form.Item>
          <Form.Item name="scan_reply" label="已关注扫码回复" extra="已关注粉丝扫码后自动回复，留空则不回复">
            <Input.TextArea rows={3} maxLength={600} showCount />
          </Form.Item>
          <Form.Item name="action_type" label="扫码动作" extra="相册直达、加入用户组、打开小程序页面或发放积分">
            <Select
              value={actionType}
              onChange={(value) => setActionType(value)}
              options={[
                { value: "album", label: "打开相册" },
                { value: "group", label: "加入用户组" },
                { value: "page", label: "打开小程序页面" },
                { value: "points", label: "发放积分" },
              ]}
            />
          </Form.Item>
          {actionType === "album" ? (
            <Form.Item name="binding_id" label="选择相册" extra="粉丝扫码后打开该相册；日期码未选时默认公共分享，可随时修改">
              <Select
                allowClear
                placeholder="选择相册（日期码默认公共分享）"
                options={bindings.map((item) => ({ value: item.id, label: item.album_name || item.album_id }))}
              />
            </Form.Item>
          ) : null}
          {actionType === "group" ? (
            <Form.Item name="group_id" label="加入用户组" rules={[{ required: true, message: "请选择用户组" }]}>
              <Select placeholder="选择用户组" options={groupOptions} />
            </Form.Item>
          ) : null}
          {actionType === "page" ? (
            <Form.Item name="page_key" label="小程序页面" rules={[{ required: true, message: "请选择页面" }]}>
              <Select placeholder="选择页面" optionFilterProp="label" options={pageOptions} />
            </Form.Item>
          ) : null}
          {actionType === "points" ? (
            <>
              <Form.Item name="points" label="发放积分" rules={[{ required: true, message: "请填写积分" }]}>
                <InputNumber min={1} max={1000} style={{ width: "100%" }} />
              </Form.Item>
              <Form.Item name="once" label="同一用户仅奖励一次" valuePropName="checked" extra="关闭后每次扫码都会发放积分，请谨慎使用">
                <Switch />
              </Form.Item>
            </>
          ) : null}
          {editing ? (
            <Form.Item label="启用">
              <Switch checked={editing.enabled} onChange={(checked) => { setEditing({ ...editing, enabled: checked }); void updateWechatQrcode(editing.id, { enabled: checked }).then(() => load()); }} />
            </Form.Item>
          ) : null}
        </Form>
      </Modal>
    </Space>
  );
}
