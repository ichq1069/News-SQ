import {
  Avatar,
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Pagination,
  Row,
  Select,
  Space,
  Statistic,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { ReloadOutlined, SendOutlined, TeamOutlined, GiftOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  fetchWechatMiniSegments,
  fetchWechatMiniSegmentUsers,
  fetchWechatMiniSegmentGiftGroups,
  sendWechatMiniSegmentGift,
  sendWechatMiniSegmentNotice,
  type WechatMiniSegmentGiftGroup,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatMiniSegment,
  WechatMiniSegmentGiftPayload,
  WechatMiniSegmentGiftResult,
  WechatMiniSegmentNoticePayload,
  WechatMiniSegmentUser,
} from "../../types";

const { Text, Title } = Typography;

const SEGMENT_COLORS: Record<string, string> = {
  total: "#1677ff",
  new: "#52c41a",
  returning: "#fa8c16",
  active: "#13c2c2",
  dau: "#2f54eb",
  silent_7: "#8c8c8c",
  silent_14: "#8c8c8c",
  silent_30: "#8c8c8c",
  never_login: "#bfbfbf",
};

type NoticeForm = {
  title: string;
  body: string;
  level: string;
  show_popup: boolean;
  show_banner: boolean;
  popup_policy: string;
};

type GiftForm = {
  action: "points" | "item" | "code";
  amount: number;
  item_id: string;
  quantity: number;
  group_id: number;
  expires_days: number;
  max_uses: number;
  title: string;
  body: string;
};

export function WechatMiniSegmentsPage() {
  const navigate = useNavigate();
  const [segments, setSegments] = useState<WechatMiniSegment[]>([]);
  const [loading, setLoading] = useState(false);
  const [current, setCurrent] = useState<WechatMiniSegment | null>(null);
  const [users, setUsers] = useState<WechatMiniSegmentUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [noticeSegment, setNoticeSegment] = useState<WechatMiniSegment | null>(null);
  const [sending, setSending] = useState(false);
  const [form] = Form.useForm<NoticeForm>();
  const [giftSegment, setGiftSegment] = useState<WechatMiniSegment | null>(null);
  const [giftSending, setGiftSending] = useState(false);
  const [giftResult, setGiftResult] = useState<WechatMiniSegmentGiftResult | null>(null);
  const [giftGroups, setGiftGroups] = useState<WechatMiniSegmentGiftGroup[]>([]);
  const [giftForm] = Form.useForm<GiftForm>();
  const giftAction = Form.useWatch("action", giftForm);

  const loadSegments = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchWechatMiniSegments();
      setSegments(data.items || []);
    } catch {
      // 拦截器已提示
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSegments();
  }, [loadSegments]);

  const loadUsers = async (segment: WechatMiniSegment, nextPage = 1) => {
    setCurrent(segment);
    setUsersLoading(true);
    try {
      const data = await fetchWechatMiniSegmentUsers(segment.key, nextPage, 20);
      setUsers(data.users || []);
      setTotal(data.total || 0);
      setPage(data.page || nextPage);
    } catch {
      setUsers([]);
    } finally {
      setUsersLoading(false);
    }
  };

  const openNotice = (segment: WechatMiniSegment) => {
    setNoticeSegment(segment);
    form.setFieldsValue({
      title: "好久不见",
      body: "回来看看吧，今日签到可领取积分奖励。",
      level: "info",
      show_popup: true,
      show_banner: false,
      popup_policy: "once",
    });
  };

  const submitNotice = async () => {
    if (!noticeSegment) return;
    const values = await form.validateFields();
    const payload: WechatMiniSegmentNoticePayload = {
      title: values.title,
      body: values.body,
      level: values.level,
      show_inbox: true,
      show_popup: values.show_popup,
      show_banner: values.show_banner,
      popup_policy: values.popup_policy,
      action_type: "none",
      enabled: true,
    };
    setSending(true);
    try {
      const result = await sendWechatMiniSegmentNotice(noticeSegment.key, payload);
      message.success(`已向 ${result.recipients} 位用户发送站内通知`);
      setNoticeSegment(null);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发送失败");
    } finally {
      setSending(false);
    }
  };

  const openGift = async (segment: WechatMiniSegment) => {
    setGiftSegment(segment);
    setGiftResult(null);
    giftForm.setFieldsValue({
      action: "points",
      amount: 50,
      item_id: "extra_unlock",
      quantity: 1,
      group_id: 0,
      expires_days: 0,
      max_uses: segment.count,
      title: "",
      body: "",
    });
    if (!giftGroups.length) {
      try {
        const data = await fetchWechatMiniSegmentGiftGroups();
        setGiftGroups(data.items || []);
      } catch {
        setGiftGroups([]);
      }
    }
  };

  const submitGift = async () => {
    if (!giftSegment) return;
    const values = await giftForm.validateFields();
    const payload: WechatMiniSegmentGiftPayload = {
      action: values.action,
      title: values.title || undefined,
      body: values.body || undefined,
    };
    if (values.action === "points") {
      payload.amount = values.amount;
    } else if (values.action === "item") {
      payload.item_id = values.item_id;
      payload.quantity = values.quantity;
    } else {
      payload.group_id = values.group_id;
      payload.expires_days = values.expires_days;
      payload.max_uses = values.max_uses;
    }
    setGiftSending(true);
    try {
      const result = await sendWechatMiniSegmentGift(giftSegment.key, payload);
      setGiftResult(result);
      message.success(`已向 ${result.recipients} 位用户发放`);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发放失败");
    } finally {
      setGiftSending(false);
    }
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card
        title="用户分群"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void loadSegments()} loading={loading}>
            刷新
          </Button>
        }
      >
        <Row gutter={[16, 16]}>
          {segments.map((segment) => (
            <Col key={segment.key} xs={12} sm={8} md={6} lg={4}>
              <Card size="small" hoverable onClick={() => void loadUsers(segment)}>
                <Statistic
                  title={segment.label}
                  value={segment.count}
                  valueStyle={{ color: SEGMENT_COLORS[segment.key] || "#1677ff" }}
                />
              </Card>
            </Col>
          ))}
        </Row>
        <Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 12 }}>
          回流 = 今日登录且上次登录距今≥7天；活跃 = 今日登录、注册早于今日且非回流；沉默 = 距上次登录超过对应天数。
        </Text>
      </Card>

      <Card title="分群列表">
        <Table<WechatMiniSegment>
          rowKey="key"
          size="small"
          loading={loading}
          dataSource={segments}
          pagination={false}
          columns={[
            {
              title: "分群",
              dataIndex: "label",
              render: (value: string, row) => (
                <Space>
                  <Tag color={SEGMENT_COLORS[row.key] || "blue"}>{value}</Tag>
                  <Text type="secondary">{row.key}</Text>
                </Space>
              ),
            },
            { title: "用户数", dataIndex: "count", width: 120 },
            {
              title: "操作",
              width: 360,
              render: (_, row) =>
                row.key === "total" ? (
                  <Text type="secondary">-</Text>
                ) : (
                  <Space wrap>
                    <Button size="small" icon={<TeamOutlined />} onClick={() => void loadUsers(row)}>
                      查看用户
                    </Button>
                    <Button size="small" icon={<SendOutlined />} onClick={() => openNotice(row)}>
                      发站内通知
                    </Button>
                    <Button size="small" icon={<GiftOutlined />} onClick={() => void openGift(row)}>
                      发放奖励
                    </Button>
                    <Button
                      size="small"
                      type="primary"
                      ghost
                      onClick={() =>
                        navigate(
                          `/wechat/notifications?channel=mini&audience=${encodeURIComponent(row.key)}`
                        )
                      }
                    >
                      发订阅消息
                    </Button>
                  </Space>
                ),
            },
          ]}
        />
      </Card>

      <Modal
        width={900}
        open={Boolean(current)}
        title={current ? `${current.label} · ${total} 位用户` : "分群用户"}
        footer={null}
        onCancel={() => setCurrent(null)}
      >
        <Table<WechatMiniSegmentUser>
          rowKey="id"
          size="small"
          loading={usersLoading}
          dataSource={users}
          pagination={false}
          locale={{ emptyText: <Empty description="暂无用户" /> }}
          columns={[
            {
              title: "用户",
              dataIndex: "nickname",
              render: (value: string, row) => (
                <Space>
                  <Avatar src={row.avatar_url} size="small">
                    {(value || row.uid || "?").slice(0, 1)}
                  </Avatar>
                  <span>{value || "未设置昵称"}</span>
                </Space>
              ),
            },
            { title: "UID", dataIndex: "uid", width: 130, render: (value: string) => <Text code>{value}</Text> },
            { title: "登录次数", dataIndex: "login_count", width: 100 },
            {
              title: "上次登录",
              dataIndex: "last_login_at",
              width: 170,
              render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
            },
            {
              title: "注册时间",
              dataIndex: "created_at",
              width: 170,
              render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
            },
          ]}
        />
        <div style={{ marginTop: 12, textAlign: "right" }}>
          <Pagination
            size="small"
            current={page}
            pageSize={20}
            total={total}
            onChange={(next) => {
              if (current) void loadUsers(current, next);
            }}
          />
        </div>
      </Modal>

      <Modal
        open={Boolean(noticeSegment)}
        title={noticeSegment ? `向「${noticeSegment.label}」发送站内通知` : "发送站内通知"}
        confirmLoading={sending}
        onCancel={() => setNoticeSegment(null)}
        onOk={() => void submitNotice()}
        okText="发送"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="title" label="标题" rules={[{ required: true, message: "请填写标题" }]}>
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item name="body" label="内容" rules={[{ required: true, message: "请填写内容" }]}>
            <Input.TextArea rows={4} maxLength={2000} />
          </Form.Item>
          <Form.Item name="level" label="级别">
            <Select
              options={[
                { value: "info", label: "普通" },
                { value: "success", label: "通知" },
                { value: "warning", label: "提醒" },
              ]}
            />
          </Form.Item>
          <Space size="large">
            <Form.Item name="show_popup" label="进首页弹窗" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item name="show_banner" label="相册横幅" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space>
          <Form.Item name="popup_policy" label="弹窗策略">
            <Select
              options={[
                { value: "once", label: "已读/关闭后不再弹" },
                { value: "until_read", label: "已读前每次打开都弹" },
                { value: "always", label: "每次打开都弹" },
              ]}
            />
          </Form.Item>
          <Text type="secondary" style={{ fontSize: 12 }}>
            站内通知在用户下次打开小程序时展示；如需即时推送，请使用「发订阅消息」。
          </Text>
        </Form>
      </Modal>

      <Modal
        open={Boolean(giftSegment)}
        title={giftSegment ? `向「${giftSegment.label}」发放奖励` : "发放奖励"}
        confirmLoading={giftSending}
        onCancel={() => setGiftSegment(null)}
        onOk={() => void submitGift()}
        okText="确认发放"
        footer={
          giftResult
            ? [
                <Button key="close" type="primary" onClick={() => setGiftSegment(null)}>
                  完成
                </Button>,
              ]
            : undefined
        }
      >
        {giftResult ? (
          <Space direction="vertical" size="small" style={{ width: "100%" }}>
            <Text>已发放用户：{giftResult.recipients} 位</Text>
            {giftResult.action === "points" && (
              <Text>每人获得 {giftResult.amount} 积分</Text>
            )}
            {giftResult.action === "item" && (
              <Text>
                每人获得「{giftResult.item_name}」×{giftResult.quantity}
              </Text>
            )}
            {giftResult.action === "code" && (
              <Space direction="vertical" size="small">
                <Text>
                  兑换码 <Text code copyable>{giftResult.code}</Text>
                </Text>
                <Text type="secondary">
                  用户组「{giftResult.group_name}」，可兑换 {giftResult.max_uses} 次
                </Text>
              </Space>
            )}
            <Text type="secondary">已同步发送站内通知。</Text>
          </Space>
        ) : (
          <Form form={giftForm} layout="vertical">
            <Form.Item name="action" label="发放类型">
              <Select
                options={[
                  { value: "points", label: "积分" },
                  { value: "item", label: "商品（解锁次数 / 补签卡）" },
                  { value: "code", label: "用户组兑换码" },
                ]}
              />
            </Form.Item>
            {giftAction === "points" && (
              <Form.Item
                name="amount"
                label="每人发放积分"
                rules={[{ required: true, message: "请填写积分数量" }]}
              >
                <InputNumber min={1} max={100000} style={{ width: "100%" }} />
              </Form.Item>
            )}
            {giftAction === "item" && (
              <Space size="large" style={{ width: "100%" }} align="start">
                <Form.Item name="item_id" label="商品" rules={[{ required: true }]}>
                  <Select
                    style={{ width: 220 }}
                    options={[
                      { value: "extra_unlock", label: "解锁次数" },
                      { value: "makeup_card", label: "补签卡" },
                    ]}
                  />
                </Form.Item>
                <Form.Item name="quantity" label="每人数量" rules={[{ required: true }]}>
                  <InputNumber min={1} max={100} />
                </Form.Item>
              </Space>
            )}
            {giftAction === "code" && (
              <>
                <Form.Item
                  name="group_id"
                  label="兑换用户组"
                  rules={[{ required: true, message: "请选择用户组" }]}
                >
                  <Select
                    placeholder="选择用户组"
                    options={giftGroups.map((item) => ({
                      value: item.id,
                      label: `${item.name}（账号 ${item.account_id}）`,
                    }))}
                  />
                </Form.Item>
                <Space size="large">
                  <Form.Item name="max_uses" label="可兑换次数">
                    <InputNumber min={1} style={{ width: 140 }} />
                  </Form.Item>
                  <Form.Item name="expires_days" label="有效期（天，0=长期）">
                    <InputNumber min={0} max={3650} style={{ width: 160 }} />
                  </Form.Item>
                </Space>
              </>
            )}
            <Form.Item name="title" label="通知标题（可选）">
              <Input maxLength={128} placeholder="留空自动生成" />
            </Form.Item>
            <Form.Item name="body" label="通知内容（可选）">
              <Input.TextArea rows={3} maxLength={2000} placeholder="留空自动生成" />
            </Form.Item>
            <Text type="secondary" style={{ fontSize: 12 }}>
              兑换码为整批共享码，发放后同步发一条站内通知；积分/商品直接到账。
            </Text>
          </Form>
        )}
      </Modal>
    </Space>
  );
}
