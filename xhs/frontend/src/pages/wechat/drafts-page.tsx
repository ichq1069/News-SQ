import { Button, Card, Form, Input, InputNumber, Modal, Select, Space, Table, Tag, Typography, message } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  createWechatDraftFromNotes,
  deleteWechatDraft,
  fetchWechatAccounts,
  fetchWechatDrafts,
} from "../../lib/api";
import type { WechatAccount, WechatDraft } from "../../types";

const { Title } = Typography;

type FromNotesForm = {
  account_id: number;
  note_ids: string;
  article_type: "news" | "newspic";
  limit: number;
};

const statusColor: Record<string, string> = {
  local: "default",
  submitted: "blue",
  published: "green",
  failed: "red",
};

export function WechatDraftsPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<WechatDraft[]>([]);
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [keyword, setKeyword] = useState("");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm<FromNotesForm>();

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatDrafts({ keyword, page_size: 50 });
      setItems(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    void fetchWechatAccounts().then((data) => setAccounts(data.items));
  }, []);

  const handleFromNotes = async () => {
    const values = await form.validateFields();
    const noteIds = values.note_ids
      .split(/[\s,，]+/)
      .map((value) => Number(value.trim()))
      .filter((value) => Number.isFinite(value) && value > 0);
    if (!noteIds.length) {
      message.error("请填写有效的笔记 ID");
      return;
    }
    const draft = await createWechatDraftFromNotes({
      account_id: values.account_id,
      note_ids: noteIds,
      article_type: values.article_type,
      limit: values.limit,
    });
    message.success("草稿已生成");
    setOpen(false);
    navigate(`/wechat/drafts/${draft.id}`);
  };

  return (
    <Card
      title={<Title level={4} style={{ margin: 0 }}>公众号草稿</Title>}
      extra={
        <Space>
          <Input.Search placeholder="搜索标题" allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} onSearch={() => void load()} />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>从内容库生成</Button>
        </Space>
      }
    >
      <Table<WechatDraft>
        rowKey="id"
        loading={loading}
        dataSource={items}
        pagination={false}
        columns={[
          { title: "ID", dataIndex: "id", width: 70 },
          { title: "标题", dataIndex: "title", render: (value: string) => value || "未命名" },
          { title: "类型", dataIndex: "article_type", render: (value: string) => (value === "newspic" ? "小多图" : "图文") },
          { title: "篇数", dataIndex: "article_count", width: 80 },
          {
            title: "状态",
            dataIndex: "status",
            render: (value: string) => <Tag color={statusColor[value] || "default"}>{value}</Tag>,
          },
          {
            title: "错误",
            dataIndex: "wx_error_message",
            render: (value: string) => value || "-",
          },
          {
            title: "更新时间",
            dataIndex: "updated_at",
            render: (value?: string | null) => (value ? new Date(value).toLocaleString() : "-"),
          },
          {
            title: "操作",
            key: "actions",
            render: (_, row) => (
              <Space>
                <Button size="small" onClick={() => navigate(`/wechat/drafts/${row.id}`)}>编辑</Button>
                {row.published_url ? (
                  <Button size="small" href={row.published_url} target="_blank">查看</Button>
                ) : null}
                <Button
                  size="small"
                  danger
                  onClick={() =>
                    Modal.confirm({
                      title: "删除草稿",
                      content: "将同时删除微信后台草稿，确认继续？",
                      onOk: async () => {
                        await deleteWechatDraft(row.id);
                        message.success("已删除");
                        await load();
                      },
                    })
                  }
                >
                  删除
                </Button>
              </Space>
            ),
          },
        ]}
      />
      <Modal title="从内容库生成草稿" open={open} onOk={() => void handleFromNotes()} onCancel={() => setOpen(false)} destroyOnClose>
        <Form form={form} layout="vertical" initialValues={{ article_type: "news", limit: 8 }}>
          <Form.Item name="account_id" label="公众号" rules={[{ required: true, message: "请选择公众号" }]}>
            <Select options={accounts.filter((item) => item.enabled).map((item) => ({ value: item.id, label: item.name || item.app_id }))} />
          </Form.Item>
          <Form.Item name="article_type" label="草稿类型">
            <Select
              options={[
                { value: "news", label: "图文（每篇笔记一篇文章，最多 8 篇）" },
                { value: "newspic", label: "小多图（合并为一条，最多 20 张）" },
              ]}
            />
          </Form.Item>
          <Form.Item name="limit" label="数量上限"><InputNumber min={1} max={20} style={{ width: "100%" }} /></Form.Item>
          <Form.Item name="note_ids" label="笔记 ID" rules={[{ required: true, message: "请填写笔记 ID" }]} extra="多个 ID 用空格或逗号分隔。图片会自动上传到微信素材库。">
            <Input.TextArea rows={4} placeholder="例如：1024 2048 4096" />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
