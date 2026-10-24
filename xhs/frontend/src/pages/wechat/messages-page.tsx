import { Button, Card, Descriptions, Input, Modal, Select, Space, Table, Tag, Typography, message } from "antd";
import { ReloadOutlined, SendOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import { fetchWechatAccounts, fetchWechatMessages, replyWechatMessage } from "../../lib/api";
import type { WechatAccount, WechatMessage } from "../../types";

const { Title, Text, Paragraph } = Typography;

const directionLabels: Record<string, { label: string; color: string }> = {
  in: { label: "粉丝消息", color: "blue" },
  out: { label: "客服回复", color: "green" },
};

export function WechatMessagesPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [direction, setDirection] = useState<string>("");
  const [keyword, setKeyword] = useState("");
  const [items, setItems] = useState<WechatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [replying, setReplying] = useState<WechatMessage | null>(null);
  const [replyContent, setReplyContent] = useState("");

  const load = async (nextAccountId = accountId, nextDirection = direction, nextKeyword = keyword) => {
    setLoading(true);
    try {
      const data = await fetchWechatMessages({
        account_id: nextAccountId,
        direction: nextDirection || undefined,
        keyword: nextKeyword || undefined,
        page_size: 100,
      });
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

  const openReply = (record: WechatMessage) => {
    setReplying(record);
    setReplyContent("");
  };

  const submitReply = async () => {
    if (!replying) return;
    if (!replyContent.trim()) {
      message.warning("请输入回复内容");
      return;
    }
    await replyWechatMessage(replying.id, replyContent.trim());
    message.success("回复已发送");
    setReplying(null);
    await load();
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
          <Select
            style={{ width: 150 }}
            placeholder="全部方向"
            allowClear
            value={direction || undefined}
            onChange={(value) => { const next = value || ""; setDirection(next); void load(accountId, next); }}
            options={[{ value: "in", label: "粉丝消息" }, { value: "out", label: "客服回复" }]}
          />
          <Input.Search
            style={{ width: 260 }}
            placeholder="搜索 openid 或内容"
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => void load(accountId, direction, value)}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
        </Space>
      </Card>

      <Card title={<Title level={4} style={{ margin: 0 }}>消息中心</Title>}>
        <Table<WechatMessage>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={{ pageSize: 20 }}
          columns={[
            {
              title: "方向",
              dataIndex: "direction",
              width: 110,
              render: (value: string) => {
                const meta = directionLabels[value] || { label: value, color: "default" };
                return <Tag color={meta.color}>{meta.label}</Tag>;
              },
            },
            { title: "OpenID", dataIndex: "openid", width: 220, ellipsis: true },
            { title: "类型", dataIndex: "msg_type", width: 90 },
            { title: "内容", dataIndex: "content", ellipsis: true, render: (value: string) => <Text ellipsis style={{ maxWidth: 380 }}>{value}</Text> },
            { title: "事件", dataIndex: "event", width: 110, render: (value: string) => value || "-" },
            { title: "状态", dataIndex: "status", width: 90, render: (value: string) => value === "failed" ? <Tag color="red">失败</Tag> : value === "replied" ? <Tag color="green">已回复</Tag> : <Tag>{value || "记录"}</Tag> },
            { title: "时间", dataIndex: "created_at", width: 180, render: (value?: string | null) => (value ? new Date(value).toLocaleString() : "-") },
            {
              title: "操作",
              key: "actions",
              width: 100,
              render: (_, row) => (
                <Button size="small" icon={<SendOutlined />} disabled={row.direction !== "in"} onClick={() => openReply(row)}>回复</Button>
              ),
            },
          ]}
          expandable={{
            expandedRowRender: (record) => (
              <Descriptions size="small" column={2}>
                <Descriptions.Item label="消息 ID" span={2}>{record.msg_id || "-"}</Descriptions.Item>
                <Descriptions.Item label="命中规则" span={2}>{record.reply_keyword_id || "-"}</Descriptions.Item>
                <Descriptions.Item label="完整内容" span={2}><Paragraph style={{ margin: 0, whiteSpace: "pre-wrap" }}>{record.content || "-"}</Paragraph></Descriptions.Item>
              </Descriptions>
            ),
          }}
        />
      </Card>

      <Modal
        title="发送客服回复"
        open={Boolean(replying)}
        onOk={() => void submitReply()}
        onCancel={() => setReplying(null)}
        okText="发送"
      >
        <Space direction="vertical" style={{ width: "100%" }}>
          <Text type="secondary">接收人：{replying?.openid}</Text>
          <Input.TextArea rows={5} maxLength={600} showCount value={replyContent} onChange={(event) => setReplyContent(event.target.value)} />
        </Space>
      </Modal>
    </Space>
  );
}
