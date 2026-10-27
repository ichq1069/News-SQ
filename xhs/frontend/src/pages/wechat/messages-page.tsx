import { Button, Card, Descriptions, Input, Modal, Select, Space, Table, Tag, Tooltip, Typography, message } from "antd";
import { FileSearchOutlined, ReloadOutlined, SendOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { fetchWechatAccounts, fetchWechatMessages, replyWechatMessage } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { WechatAccount, WechatMessage } from "../../types";

const { Title, Text, Paragraph } = Typography;

const directionLabels: Record<string, { label: string; color: string }> = {
  in: { label: "粉丝消息", color: "blue" },
  out: { label: "客服回复", color: "green" },
};

const msgTypeLabels: Record<string, string> = {
  text: "文本",
  image: "图片",
  voice: "语音",
  video: "视频",
  shortvideo: "小视频",
  location: "位置",
  link: "链接",
  event: "事件",
  music: "音乐",
  news: "图文",
  file: "文件",
  miniprogrampage: "小程序卡片",
  transfer: "转账",
  redpacket: "红包",
  card: "卡券",
  unknown: "未知",
};

const eventLabels: Record<string, string> = {
  subscribe: "关注",
  unsubscribe: "取消关注",
  scan: "扫码",
  location: "上报位置",
  click: "点击菜单",
  view: "访问菜单链接",
  subscribe_msg_popup_event: "订阅通知弹窗",
  subscribe_msg_change_event: "订阅通知变更",
  templatesendjobfinish: "模板消息发送完成",
  masssendjobfinish: "群发发送完成",
  user_get_card: "领取卡券",
  card_pass_check: "卡券审核通过",
  card_not_pass_check: "卡券审核未通过",
  wxa_media_check: "小程序内容安全",
  weapp_audit_success: "小程序审核通过",
  weapp_audit_fail: "小程序审核未通过",
  weapp_audit_delay: "小程序审核延时",
  open_product_order: "商品订单",
  publish_product: "发布商品",
  channels_ec_order_confirm: "视频号订单确认",
};

function labelOf(labels: Record<string, string>, value?: string | null, fallback = "-") {
  if (!value) return fallback;
  return labels[value.toLowerCase()] || labels[value] || value;
}

const msgTypeOptions = Object.entries(msgTypeLabels)
  .filter(([value]) => value !== "unknown")
  .map(([value, label]) => ({ value, label }));

const eventOptions = Object.entries(eventLabels).map(([value, label]) => ({ value, label }));

export function WechatMessagesPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [direction, setDirection] = useState<string>("");
  const [msgType, setMsgType] = useState<string>("");
  const [eventValue, setEventValue] = useState<string>("");
  const [keyword, setKeyword] = useState("");
  const [items, setItems] = useState<WechatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [replying, setReplying] = useState<WechatMessage | null>(null);
  const [replyContent, setReplyContent] = useState("");

  const load = async (
    nextAccountId = accountId,
    nextDirection = direction,
    nextMsgType = msgType,
    nextEvent = eventValue,
    nextKeyword = keyword,
  ) => {
    setLoading(true);
    try {
      const data = await fetchWechatMessages({
        account_id: nextAccountId,
        direction: nextDirection || undefined,
        msg_type: nextMsgType || undefined,
        event: nextEvent || undefined,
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
        void load(first, "", "", "", "");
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
            onChange={(value) => { setAccountId(value); void load(value, direction, msgType, eventValue, keyword); }}
            options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
          />
          <Select
            style={{ width: 150 }}
            placeholder="全部方向"
            allowClear
            value={direction || undefined}
            onChange={(value) => { const next = value || ""; setDirection(next); void load(accountId, next, msgType, eventValue, keyword); }}
            options={[{ value: "in", label: "粉丝消息" }, { value: "out", label: "客服回复" }]}
          />
          <Select
            style={{ width: 140 }}
            placeholder="全部类型"
            allowClear
            value={msgType || undefined}
            onChange={(value) => { const next = value || ""; setMsgType(next); void load(accountId, direction, next, eventValue, keyword); }}
            options={msgTypeOptions}
          />
          <Select
            style={{ width: 180 }}
            placeholder="全部事件"
            allowClear
            value={eventValue || undefined}
            onChange={(value) => { const next = value || ""; setEventValue(next); void load(accountId, direction, msgType, next, keyword); }}
            options={eventOptions}
          />
          <Input.Search
            style={{ width: 240 }}
            placeholder="搜索 openid、内容或类型"
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => void load(accountId, direction, msgType, eventValue, value)}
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
            {
              title: "类型",
              dataIndex: "msg_type",
              width: 110,
              render: (value: string) => <Tag>{labelOf(msgTypeLabels, value)}</Tag>,
            },
            { title: "内容", dataIndex: "content", ellipsis: true, render: (value: string) => <Text ellipsis style={{ maxWidth: 340 }}>{value}</Text> },
            {
              title: "事件",
              dataIndex: "event",
              width: 150,
              render: (value: string) => value ? <Tag color="purple">{labelOf(eventLabels, value)}</Tag> : "-",
            },
            { title: "状态", dataIndex: "status", width: 90, render: (value: string) => value === "failed" ? <Tag color="red">失败</Tag> : value === "replied" ? <Tag color="green">已回复</Tag> : <Tag>{value || "记录"}</Tag> },
            { title: "时间", dataIndex: "created_at", width: 180, render: (value?: string | null) => (value ? formatDateTime(value) : "-") },
            {
              title: "操作",
              key: "actions",
              width: 190,
              render: (_, row) => (
                <Space size={4}>
                  <Button size="small" icon={<SendOutlined />} disabled={row.direction !== "in"} onClick={() => openReply(row)}>回复</Button>
                  <Tooltip title={row.uid ? "查看统一观众档案" : "未建档"}>
                    <span>
                      <Button
                        size="small"
                        icon={<FileSearchOutlined />}
                        disabled={!row.uid}
                        onClick={() => row.uid && navigate(`/wechat/archive/${row.uid}`)}
                      >
                        档案
                      </Button>
                    </span>
                  </Tooltip>
                </Space>
              ),
            },
          ]}
          expandable={{
            expandedRowRender: (record) => (
              <Descriptions size="small" column={2}>
                <Descriptions.Item label="消息 ID" span={2}>{record.msg_id || "-"}</Descriptions.Item>
                <Descriptions.Item label="命中规则" span={2}>{record.reply_keyword_id || "-"}</Descriptions.Item>
                <Descriptions.Item label="原始类型" span={2}>{record.msg_type || "-"}</Descriptions.Item>
                <Descriptions.Item label="原始事件" span={2}>{record.event || "-"}</Descriptions.Item>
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
