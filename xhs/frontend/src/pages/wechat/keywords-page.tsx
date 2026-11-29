import { Button, Card, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, Typography, message } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  createWechatKeyword,
  deleteWechatKeyword,
  fetchWechatAccounts,
  fetchWechatKeywords,
  updateWechatKeyword,
} from "../../lib/api";
import type { WechatAccount, WechatKeyword } from "../../types";

const { Title, Text } = Typography;

type KeywordForm = {
  account_id: number;
  keyword: string;
  match_type: "exact" | "contains";
  reply_content: string;
  reply_image_url?: string;
  priority: number;
  enabled: boolean;
};

export function WechatKeywordsPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [items, setItems] = useState<WechatKeyword[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<WechatKeyword | null>(null);
  const [form] = Form.useForm<KeywordForm>();

  const load = async (nextAccountId = accountId) => {
    setLoading(true);
    try {
      const data = await fetchWechatKeywords({ account_id: nextAccountId, page_size: 100 });
      setItems(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts().then(({ items }) => {
      const data = { items: items.filter((item) => item.enabled) };
      setAccounts(data.items);
      const first = data.items[0]?.id;
      if (first) {
        setAccountId(first);
        void load(first);
      }
    });
  }, []);

  const openCreate = () => {
    if (!accountId) {
      message.warning("请先绑定公众号");
      return;
    }
    setEditing(null);
    form.setFieldsValue({ account_id: accountId, keyword: "", match_type: "exact", reply_content: "", reply_image_url: "", priority: 0, enabled: true });
    setOpen(true);
  };

  const openEdit = (record: WechatKeyword) => {
    setEditing(record);
    form.setFieldsValue({
      account_id: record.account_id,
      keyword: record.keyword,
      match_type: record.match_type,
      reply_content: record.reply_content,
      reply_image_url: record.reply_image_url || "",
      priority: record.priority,
      enabled: record.enabled,
    });
    setOpen(true);
  };

  const handleSubmit = async () => {
    const values = await form.validateFields();
    if (editing) {
      await updateWechatKeyword(editing.id, {
        keyword: values.keyword,
        match_type: values.match_type,
        reply_content: values.reply_content,
        reply_image_url: values.reply_image_url || "",
        priority: values.priority,
        enabled: values.enabled,
      });
      message.success("规则已更新");
    } else {
      if (!accountId) {
        message.warning("请先绑定公众号");
        return;
      }
      await createWechatKeyword({
        account_id: accountId,
        keyword: values.keyword,
        match_type: values.match_type,
        reply_content: values.reply_content,
        reply_image_url: values.reply_image_url || "",
        priority: values.priority,
        enabled: values.enabled,
      });
      message.success("规则已创建");
    }
    setOpen(false);
    await load();
  };

  const handleDelete = (record: WechatKeyword) => {
    Modal.confirm({
      title: "删除关键词规则",
      content: `确认删除「${record.keyword}」？`,
      onOk: async () => {
        await deleteWechatKeyword(record.id);
        message.success("已删除");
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
            placeholder="选择公众号"
            value={accountId}
            onChange={(value) => { setAccountId(value); void load(value); }}
            options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
        </Space>
      </Card>
      <Card
        title={<Title level={4} style={{ margin: 0 }}>关键词回复</Title>}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新增规则</Button>}
      >
        <Text type="secondary">精确匹配优先于包含匹配，同类型按优先级从高到低命中；可配文本+图片。未命中时仅记录消息。</Text>
        <Table<WechatKeyword>
          style={{ marginTop: 16 }}
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={false}
          columns={[
            { title: "关键词", dataIndex: "keyword" },
            { title: "匹配方式", dataIndex: "match_type", render: (value: string) => (value === "exact" ? <Tag color="blue">精确</Tag> : <Tag>包含</Tag>) },
            { title: "回复内容", dataIndex: "reply_content", ellipsis: true, render: (value: string) => <Text ellipsis style={{ maxWidth: 280 }}>{value}</Text> },
            {
              title: "回复图片",
              dataIndex: "reply_image_url",
              width: 100,
              render: (value: string) => (value ? <Tag color="green">已配图</Tag> : <Text type="secondary">无</Text>),
            },
            { title: "优先级", dataIndex: "priority", width: 90 },
            { title: "命中", dataIndex: "hit_count", width: 80 },
            { title: "启用", dataIndex: "enabled", width: 90, render: (value: boolean, row) => <Switch size="small" checked={value} onChange={(checked) => { void updateWechatKeyword(row.id, { enabled: checked }).then(() => load()); }} /> },
            {
              title: "操作",
              key: "actions",
              width: 140,
              render: (_, row) => (
                <Space>
                  <Button size="small" onClick={() => openEdit(row)}>编辑</Button>
                  <Button size="small" danger onClick={() => handleDelete(row)}>删除</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal title={editing ? "编辑关键词规则" : "新增关键词规则"} open={open} onOk={() => void handleSubmit()} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical">
          <Form.Item name="keyword" label="关键词" rules={[{ required: true, message: "请填写关键词" }]}><Input maxLength={64} /></Form.Item>
          <Form.Item name="match_type" label="匹配方式">
            <Select options={[{ value: "exact", label: "精确匹配" }, { value: "contains", label: "包含匹配" }]} />
          </Form.Item>
          <Form.Item name="reply_content" label="回复内容" rules={[{ required: true, message: "请填写回复内容" }]}>
            <Input.TextArea rows={5} maxLength={600} showCount />
          </Form.Item>
          <Form.Item
            name="reply_image_url"
            label="回复图片地址"
            extra="可选。命中关键词后通过客服消息额外发送的图片（png/jpg）。留空则只回文本。"
          >
            <Input placeholder="https://..." />
          </Form.Item>
          <Space size="large">
            <Form.Item name="priority" label="优先级" extra="0-100，数值越大越优先"><InputNumber min={0} max={100} /></Form.Item>
            <Form.Item name="enabled" label="启用" valuePropName="checked"><Switch /></Form.Item>
          </Space>
        </Form>
      </Modal>
    </Space>
  );
}
