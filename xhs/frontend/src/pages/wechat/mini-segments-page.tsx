import {
  Alert,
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

import { NoticeAiAssist } from "../../components/notice-ai-assist";
import {
  fetchWechatMiniSegments,
  fetchWechatMiniSegmentUsers,
  disableWechatMiniSegmentCampaign,
  fetchWechatMiniMaintenanceUsers,
  ignoreWechatMiniMaintenanceUsers,
  fetchWechatMiniSegmentCampaigns,
  fetchWechatMiniSegmentGiftGroups,
  sendWechatMiniSegmentGift,
  sendWechatMiniSegmentNotice,
  sendWechatMiniUsersGift,
  type WechatMiniSegmentGiftGroup,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatMiniSegment,
  WechatMiniSegmentCampaign,
  WechatMiniMaintenanceUser,
  WechatMiniSegmentGiftPayload,
  WechatMiniSegmentGiftResult,
  WechatMiniSegmentNoticePayload,
  WechatMiniSegmentUser,
} from "../../types";

const { Text, Title } = Typography;

const AUTO_REPEAT_SEGMENTS = ["new", "returning", "active", "dau"];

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
  auto_repeat: boolean;
};

type GiftForm = {
  action: "points" | "unlock" | "makeup" | "item" | "code";
  amount: number;
  item_id: string;
  quantity: number;
  unlock_validity: "day" | "permanent";
  group_id: number;
  expires_days: number;
  max_uses: number;
  title: string;
  body: string;
  show_popup: boolean;
  show_banner: boolean;
  popup_policy: string;
  auto_repeat: boolean;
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
  const noticeTitle = Form.useWatch("title", form);
  const noticeBody = Form.useWatch("body", form);
  const [giftSegment, setGiftSegment] = useState<WechatMiniSegment | null>(null);
  const [giftOpen, setGiftOpen] = useState(false);
  const [giftMode, setGiftMode] = useState<"segment" | "users" | "uids">("segment");
  const [giftUsers, setGiftUsers] = useState<WechatMiniSegmentUser[]>([]);
  const [giftUids, setGiftUids] = useState<string[]>([]);
  const [selectedUserKeys, setSelectedUserKeys] = useState<number[]>([]);
  const [selectedUsers, setSelectedUsers] = useState<WechatMiniSegmentUser[]>([]);
  const [giftSending, setGiftSending] = useState(false);
  const [giftResult, setGiftResult] = useState<WechatMiniSegmentGiftResult | null>(null);
  const [giftGroups, setGiftGroups] = useState<WechatMiniSegmentGiftGroup[]>([]);
  const [campaigns, setCampaigns] = useState<WechatMiniSegmentCampaign[]>([]);
  const [maintenanceUsers, setMaintenanceUsers] = useState<WechatMiniMaintenanceUser[]>([]);
  const [maintenanceLoading, setMaintenanceLoading] = useState(false);
  const [selectedMaintKeys, setSelectedMaintKeys] = useState<string[]>([]);
  const [selectedMaintUsers, setSelectedMaintUsers] = useState<WechatMiniMaintenanceUser[]>([]);
  const [maintFilter, setMaintFilter] = useState<"all" | "pending" | "issued" | "ignored">("all");
  const [maintCounts, setMaintCounts] = useState({ pending: 0, issued: 0, ignored: 0 });
  const [ignoringMaint, setIgnoringMaint] = useState(false);
  const [maintenanceGift, setMaintenanceGift] = useState(false);
  const [giftForm] = Form.useForm<GiftForm>();
  const giftAction = Form.useWatch("action", giftForm);
  const giftItemId = Form.useWatch("item_id", giftForm);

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

  const loadCampaigns = useCallback(async () => {
    try {
      const data = await fetchWechatMiniSegmentCampaigns();
      setCampaigns(data.items || []);
    } catch {
      // 拦截器已提示
    }
  }, []);

  const loadMaintenanceUsers = useCallback(async () => {
    setMaintenanceLoading(true);
    try {
      const data = await fetchWechatMiniMaintenanceUsers({ days: 7, limit: 200 });
      const items = data.items || [];
      setMaintenanceUsers(items);
      const computed = items.reduce(
        (acc, item) => {
          const status = item.status || "pending";
          if (status === "issued") acc.issued += 1;
          else if (status === "ignored") acc.ignored += 1;
          else acc.pending += 1;
          return acc;
        },
        { pending: 0, issued: 0, ignored: 0 }
      );
      setMaintCounts(data.status_counts || computed);
      setSelectedMaintKeys([]);
      setSelectedMaintUsers([]);
    } catch {
      // 拦截器已提示
    } finally {
      setMaintenanceLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSegments();
    void loadCampaigns();
    void loadMaintenanceUsers();
  }, [loadSegments, loadCampaigns, loadMaintenanceUsers]);

  const loadUsers = async (segment: WechatMiniSegment, nextPage = 1) => {
    setCurrent(segment);
    setSelectedUserKeys([]);
    setSelectedUsers([]);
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
      auto_repeat: AUTO_REPEAT_SEGMENTS.includes(segment.key),
    });
  };

  const submitNotice = async () => {
    if (!noticeSegment) return;
    const values = await form.validateFields();
    const todaySegment = AUTO_REPEAT_SEGMENTS.includes(noticeSegment.key);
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
      auto_repeat: todaySegment ? Boolean(values.auto_repeat) : false,
    };
    setSending(true);
    try {
      const result = await sendWechatMiniSegmentNotice(noticeSegment.key, payload);
      message.success(
        result.covers_later_today || result.auto_repeat
          ? `已向当前 ${result.recipients} 位用户发送站内通知，今天后续登录的用户也会收到`
          : `已向 ${result.recipients} 位用户发送站内通知`
      );
      setNoticeSegment(null);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发送失败");
    } finally {
      setSending(false);
    }
  };

  const ensureGiftGroups = async () => {
    if (giftGroups.length) return;
    try {
      const data = await fetchWechatMiniSegmentGiftGroups();
      setGiftGroups(data.items || []);
    } catch {
      setGiftGroups([]);
    }
  };

  const resetGiftForm = (maxUses: number) => {
    setGiftResult(null);
    giftForm.setFieldsValue({
      action: "points",
      amount: 50,
      item_id: "extra_unlock",
      quantity: 1,
      unlock_validity: "permanent",
      group_id: 0,
      expires_days: 0,
      max_uses: maxUses,
      title: "",
      body: "",
      show_popup: true,
      show_banner: false,
      popup_policy: "once",
      auto_repeat: false,
    });
  };

  const closeGift = () => {
    setGiftOpen(false);
    setGiftSegment(null);
    setGiftMode("segment");
    setGiftUsers([]);
    setGiftUids([]);
    setGiftResult(null);
    setMaintenanceGift(false);
  };

  const openGift = async (segment: WechatMiniSegment) => {
    setGiftSegment(segment);
    setGiftMode("segment");
    setGiftUsers([]);
    setGiftUids([]);
    setMaintenanceGift(false);
    setGiftOpen(true);
    resetGiftForm(segment.count);
    await ensureGiftGroups();
  };

  const openGiftForUsers = async (
    users: WechatMiniSegmentUser[],
    preset?: {
      action?: GiftForm["action"];
      quantity?: number;
      amount?: number;
      title?: string;
      body?: string;
    },
    maintenance = false
  ) => {
    if (!users.length) return;
    setGiftSegment(null);
    setGiftMode("users");
    setGiftUsers(users);
    setGiftUids([]);
    setMaintenanceGift(maintenance);
    setGiftOpen(true);
    resetGiftForm(users.length);
    if (preset) {
      giftForm.setFieldsValue({
        action: preset.action || "points",
        amount: preset.amount || 50,
        quantity: preset.quantity || 1,
        title: preset.title || "",
        body: preset.body || "",
      });
    }
    await ensureGiftGroups();
  };

  const openCompensation = async (rows: WechatMiniMaintenanceUser[]) => {
    const users: WechatMiniSegmentUser[] = rows
      .filter((row) => row.user_id > 0 || row.uid)
      .map((row) => ({
        id: row.user_id,
        uid: row.uid,
        nickname: row.nickname,
        avatar_url: "",
        account_id: null,
        login_count: 0,
        created_at: null,
        last_login_at: null,
        prev_login_at: null,
      }));
    if (!users.length) {
      message.warning("没有可发放的已登录用户");
      return;
    }
    await openGiftForUsers(
      users,
      {
        action: "unlock",
        quantity: 1,
        title: "系统升级补偿",
        body: "因系统升级维护给你带来不便，补偿 1 次解锁次数，请查收。",
      },
      true
    );
  };

  const openGiftForUids = async () => {
    setGiftSegment(null);
    setGiftMode("uids");
    setGiftUsers([]);
    setGiftUids([]);
    setMaintenanceGift(false);
    setGiftOpen(true);
    resetGiftForm(1);
    await ensureGiftGroups();
  };

  const submitGift = async () => {
    const values = await giftForm.validateFields();
    if (!giftSegment && giftMode === "uids" && !giftUids.length) {
      message.error("请填写至少一个用户 UID");
      return;
    }
    if (!giftSegment && giftMode === "users" && !giftUsers.length) {
      message.error("请选择要发放的用户");
      return;
    }
    const payload: WechatMiniSegmentGiftPayload = {
      action: values.action,
      title: values.title || undefined,
      body: values.body || undefined,
      show_popup: values.show_popup !== false,
      show_banner: !!values.show_banner,
      popup_policy: values.popup_policy || "once",
      auto_repeat:
        values.auto_repeat === true &&
        !!giftSegment &&
        AUTO_REPEAT_SEGMENTS.includes(giftSegment.key),
    };
    if (maintenanceGift) payload.maintenance_compensation = true;
    if (values.action === "points") {
      payload.amount = values.amount;
    } else if (values.action === "unlock" || values.action === "makeup") {
      payload.quantity = values.quantity || 1;
      if (values.action === "unlock") payload.unlock_validity = values.unlock_validity || "permanent";
    } else if (values.action === "item") {
      payload.item_id = values.item_id;
      payload.quantity = values.quantity;
      if (values.item_id === "extra_unlock") payload.unlock_validity = values.unlock_validity || "permanent";
    } else {
      payload.group_id = values.group_id;
      payload.expires_days = values.expires_days;
      payload.max_uses = values.max_uses;
    }
    setGiftSending(true);
    try {
      let result: WechatMiniSegmentGiftResult;
      if (giftSegment) {
        result = await sendWechatMiniSegmentGift(giftSegment.key, payload);
      } else {
        result = await sendWechatMiniUsersGift({
          ...payload,
          uids:
            giftMode === "uids"
              ? giftUids
              : giftUsers.map((user) => user.uid).filter(Boolean),
          user_ids:
            giftMode === "users"
              ? giftUsers.map((user) => user.id).filter((id) => id > 0)
              : [],
        });
      }
      setGiftResult(result);
      const missing =
        result.missing && result.missing.length
          ? "（未找到 UID：" + result.missing.join("、") + "）"
          : "";
      const repeatTip = result.auto_repeat ? "，已开启今日后续登录自动补发" : "";
      message.success("已向 " + result.recipients + " 位用户发放" + repeatTip + missing);
      if (result.auto_repeat) void loadCampaigns();
      if (maintenanceGift) await loadMaintenanceUsers();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "发放失败");
    } finally {
      setGiftSending(false);
    }
  };

  const disableCampaign = async (campaignId: number) => {
    try {
      await disableWechatMiniSegmentCampaign(campaignId);
      message.success("已停止自动补发");
      await loadCampaigns();
    } catch {
      // 拦截器已提示
    }
  };

  const ignoreMaintenance = async (rows: WechatMiniMaintenanceUser[]) => {
    const targets = rows.filter(
      (row) => (row.status || "pending") === "pending" && (row.user_id > 0 || row.uid)
    );
    if (!targets.length) {
      message.warning("没有未发放用户可忽略");
      return;
    }
    setIgnoringMaint(true);
    try {
      const result = await ignoreWechatMiniMaintenanceUsers({
        targets: targets.map((row) => ({
          user_id: row.user_id,
          uid: row.uid,
          nickname: row.nickname,
        })),
      });
      message.success(`已忽略 ${result.ignored} 位受影响用户`);
      await loadMaintenanceUsers();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "忽略失败");
    } finally {
      setIgnoringMaint(false);
    }
  };

  const maintStatus = (row: WechatMiniMaintenanceUser) => row.status || "pending";
  const visibleMaintenanceUsers = maintenanceUsers.filter(
    (row) => maintFilter === "all" || maintStatus(row) === maintFilter
  );
  const selectedPendingMaint = selectedMaintUsers.filter(
    (row) => maintStatus(row) === "pending"
  );
  const selectedCompensableMaint = selectedMaintUsers.filter(
    (row) => maintStatus(row) !== "issued"
  );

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

      <Card
        title="分群列表"
        extra={
          <Button icon={<GiftOutlined />} onClick={() => void openGiftForUids()}>
            指定用户发放
          </Button>
        }
      >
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
        {campaigns.filter((item) => item.enabled).length ? (
          <div style={{ marginTop: 14 }}>
            <Text type="secondary">进行中的今日自动补发：</Text>
            <Space direction="vertical" size={4} style={{ display: "block", marginTop: 6 }}>
              {campaigns
                .filter((item) => item.enabled)
                .map((item) => (
                  <Space key={item.id} wrap>
                    <Tag color="green">进行中</Tag>
                    <Text>
                      {item.segment_label} · {item.action_label} · 截至{" "}
                      {item.end_at ? formatDateTime(item.end_at) : "-"} · 已补发 {item.granted_count} 人
                    </Text>
                    <Button size="small" onClick={() => void disableCampaign(item.id)}>
                      停止
                    </Button>
                  </Space>
                ))}
            </Space>
          </div>
        ) : null}
      </Card>

      <Card
        title="升级维护受影响用户"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void loadMaintenanceUsers()}>
            刷新
          </Button>
        }
      >
        <Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 10 }}>
          最近 7 天系统升级/维护期间请求失败的小程序用户（小程序恢复联网后自动上报）；可勾选后发放补偿或标记忽略，发放后状态自动更新为已发放。
        </Text>
        <div style={{ marginBottom: 10, display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <Select
            value={maintFilter}
            onChange={(value) => {
              setMaintFilter(value as "all" | "pending" | "issued" | "ignored");
              setSelectedMaintKeys([]);
              setSelectedMaintUsers([]);
            }}
            style={{ width: 180 }}
            options={[
              { value: "all", label: `全部 (${maintenanceUsers.length})` },
              { value: "pending", label: `未发放 (${maintCounts.pending})` },
              { value: "issued", label: `已发放 (${maintCounts.issued})` },
              { value: "ignored", label: `已忽略 (${maintCounts.ignored})` },
            ]}
          />
          <Button
            type="primary"
            icon={<GiftOutlined />}
            disabled={!selectedCompensableMaint.length}
            onClick={() => void openCompensation(selectedCompensableMaint)}
          >
            {"为选中受影响用户发放补偿（" + selectedCompensableMaint.length + "）"}
          </Button>
          <Button
            danger
            loading={ignoringMaint}
            disabled={!selectedPendingMaint.length}
            onClick={() => void ignoreMaintenance(selectedPendingMaint)}
          >
            {"忽略选中未发放（" + selectedPendingMaint.length + "）"}
          </Button>
        </div>
        <Table<WechatMiniMaintenanceUser>
          rowKey={(row) => String(row.user_id || "0") + "-" + String(row.uid || "")}
          size="small"
          loading={maintenanceLoading}
          dataSource={visibleMaintenanceUsers}
          pagination={false}
          rowSelection={{
            selectedRowKeys: selectedMaintKeys,
            onChange: (keys, rows) => {
              setSelectedMaintKeys(keys.map((key) => String(key)));
              setSelectedMaintUsers(rows as WechatMiniMaintenanceUser[]);
            },
            getCheckboxProps: (row) => ({ disabled: maintStatus(row) === "issued" }),
          }}
          locale={{ emptyText: <Empty description="暂无受影响用户" /> }}
          columns={[
            {
              title: "用户",
              dataIndex: "nickname",
              render: (value: string, row: WechatMiniMaintenanceUser) => (
                <Space>
                  <span>{value || "未设置昵称"}</span>
                  {row.uid ? <Text code>{row.uid}</Text> : null}
                </Space>
              ),
            },
            {
              title: "状态",
              dataIndex: "status",
              width: 120,
              render: (value: string | undefined, row: WechatMiniMaintenanceUser) => {
                const status = value || "pending";
                const color = status === "issued" ? "green" : status === "ignored" ? "default" : "orange";
                const label = row.status_label || (status === "issued" ? "已发放" : status === "ignored" ? "已忽略" : "未发放");
                return (
                  <Space direction="vertical" size={0}>
                    <Tag color={color} style={{ marginInlineEnd: 0 }}>{label}</Tag>
                    {row.handled_at ? (
                      <Text type="secondary" style={{ fontSize: 11 }}>{formatDateTime(row.handled_at)}</Text>
                    ) : null}
                  </Space>
                );
              },
            },
            { title: "受影响次数", dataIndex: "hit_count", width: 110 },
            {
              title: "最近受影响",
              dataIndex: "last_at",
              width: 170,
              render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
            },
            {
              title: "涉及页面/接口",
              dataIndex: "pages",
              render: (value: string[]) => (value && value.length ? value.slice(0, 4).join("、") : "-"),
            },
            {
              title: "操作",
              width: 190,
              render: (_: unknown, row: WechatMiniMaintenanceUser) => {
                const status = maintStatus(row);
                return (
                  <Space size={4}>
                    {status !== "issued" ? (
                      <Button size="small" icon={<GiftOutlined />} onClick={() => void openCompensation([row])}>
                        发放补偿
                      </Button>
                    ) : (
                      <Button size="small" disabled>已发放</Button>
                    )}
                    {status === "pending" ? (
                      <Button
                        size="small"
                        type="text"
                        danger
                        loading={ignoringMaint}
                        onClick={() => void ignoreMaintenance([row])}
                      >
                        忽略
                      </Button>
                    ) : null}
                  </Space>
                );
              },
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
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <Text type="secondary">可勾选多位用户批量发放，或点右侧按钮单独发放</Text>
          <Button
            size="small"
            type="primary"
            icon={<GiftOutlined />}
            disabled={!selectedUsers.length}
            onClick={() => void openGiftForUsers(selectedUsers)}
          >
            {"为选中用户发放（" + selectedUsers.length + "）"}
          </Button>
        </div>
        <Table<WechatMiniSegmentUser>
          rowKey="id"
          size="small"
          loading={usersLoading}
          dataSource={users}
          pagination={false}
          rowSelection={{
            selectedRowKeys: selectedUserKeys,
            onChange: (keys, rows) => {
              setSelectedUserKeys(keys.map((key) => Number(key)).filter(Boolean));
              setSelectedUsers(rows as WechatMiniSegmentUser[]);
            },
          }}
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
            {
              title: "操作",
              width: 120,
              render: (_: unknown, row: WechatMiniSegmentUser) => (
                <Button size="small" icon={<GiftOutlined />} onClick={() => void openGiftForUsers([row])}>
                  发放奖励
                </Button>
              ),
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
          <NoticeAiAssist
            context={noticeSegment?.label}
            currentTitle={noticeTitle}
            currentBody={noticeBody}
            onApply={(result) => form.setFieldsValue({ title: result.title, body: result.body })}
          />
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
          {noticeSegment && AUTO_REPEAT_SEGMENTS.includes(noticeSegment.key) ? (
            <>
              <Form.Item
                name="auto_repeat"
                label="覆盖后续登录用户"
                valuePropName="checked"
                extra="开启后，今天稍后登录并进入该分群的用户也会收到这条通知；关闭则只发给发送时该分群内的当前用户。"
              >
                <Switch />
              </Form.Item>
              <Alert
                type="info"
                showIcon
                style={{ marginBottom: 8 }}
                message={`「${noticeSegment.label}」属于今日动态分群：开启覆盖后，今天后续登录的用户同样符合通知范围。`}
              />
            </>
          ) : null}
          <Text type="secondary" style={{ fontSize: 12 }}>
            站内通知在用户下次打开小程序时展示；如需即时推送，请使用「发订阅消息」。
          </Text>
        </Form>
      </Modal>

      <Modal
        open={giftOpen}
        title={
          giftSegment
            ? "向「" + giftSegment.label + "」发放奖励"
            : giftMode === "uids"
              ? "向指定用户发放奖励"
              : "向 " +
                (giftUsers.length === 1
                  ? giftUsers[0].uid || giftUsers[0].nickname || "用户"
                  : String(giftUsers.length) + " 位用户") +
                " 发放奖励"
        }
        confirmLoading={giftSending}
        onCancel={closeGift}
        onOk={() => void submitGift()}
        okText="确认发放"
        footer={
          giftResult
            ? [
                <Button key="close" type="primary" onClick={closeGift}>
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
            {giftResult.action === "unlock" && (
              <Text>
                每人获得 {giftResult.quantity || 1} 次解锁次数（
                {giftResult.unlock_validity === "day" ? "仅限当日" : "永久有效"}）
              </Text>
            )}
            {giftResult.action === "item" && (
              <Text>
                每人获得「{giftResult.item_name}」×{giftResult.quantity}
                {giftResult.item_id === "extra_unlock"
                  ? `（${giftResult.unlock_validity === "day" ? "仅限当日" : "永久有效"}）`
                  : ""}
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
            {giftResult.auto_repeat ? (
              <Text type="success">
                已开启今日后续登录自动补发（截至{" "}
                {giftResult.auto_repeat_until ? formatDateTime(giftResult.auto_repeat_until) : "今日 23:59"}
                ，已发放用户不会重复发放）。
              </Text>
            ) : null}
            {giftResult.missing && giftResult.missing.length ? (
              <Text type="warning">未找到 UID：{giftResult.missing.join("、")}</Text>
            ) : null}
            <Text type="secondary">已同步发送站内通知。</Text>
          </Space>
        ) : (
          <Form form={giftForm} layout="vertical">
            {giftMode === "uids" ? (
              <Form.Item label="用户 UID" required extra="输入用户 UID 后回车添加，可多个（如 GZ19559）">
                <Select
                  mode="tags"
                  value={giftUids}
                  onChange={(value) => {
                    const list = (value || [])
                      .map((item: string) => String(item || "").trim().toUpperCase())
                      .filter(Boolean);
                    setGiftUids(Array.from(new Set(list)));
                  }}
                  tokenSeparators={[",", "，", " ", "\n"]}
                  placeholder="输入 UID 后回车添加"
                />
              </Form.Item>
            ) : null}
            <Form.Item name="action" label="发放类型">
              <Select
                options={[
                  { value: "points", label: "积分" },
                  { value: "unlock", label: "解锁次数" },
                  { value: "makeup", label: "补签卡" },
                  { value: "item", label: "其他商品" },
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
            {(giftAction === "unlock" || giftAction === "makeup") && (
              <Form.Item
                name="quantity"
                label={giftAction === "unlock" ? "每人解锁次数" : "每人补签卡数量"}
                rules={[{ required: true, message: "请填写数量" }]}
              >
                <InputNumber min={1} max={100} style={{ width: "100%" }} />
              </Form.Item>
            )}
            {(giftAction === "unlock" || (giftAction === "item" && giftItemId === "extra_unlock")) && (
              <Form.Item
                name="unlock_validity"
                label="解锁次数有效期"
                extra="永久有效不会过期；仅限当日会在次日 00:00 自动失效"
              >
                <Select
                  options={[
                    { value: "permanent", label: "永久有效" },
                    { value: "day", label: "仅限当日" },
                  ]}
                />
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
            {giftSegment && AUTO_REPEAT_SEGMENTS.includes(giftSegment.key) ? (
              <Form.Item
                name="auto_repeat"
                label="今日后续登录用户自动补发"
                valuePropName="checked"
                extra="开启后，今天后续登录并进入该分群的用户会自动收到同样奖励和弹窗通知（截至今天 23:59）；当前已发放用户不会重复发放。"
              >
                <Switch />
              </Form.Item>
            ) : null}
            <Form.Item name="title" label="通知标题（可选）">
              <Input maxLength={128} placeholder="留空自动生成" />
            </Form.Item>
            <Form.Item name="body" label="通知内容（可选）">
              <Input.TextArea rows={3} maxLength={2000} placeholder="留空自动生成" />
            </Form.Item>
            <Space size="large">
              <Form.Item name="show_popup" label="打开小程序弹窗通知" valuePropName="checked">
                <Switch />
              </Form.Item>
              <Form.Item name="show_banner" label="相册横幅通知" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Space>
            <Form.Item name="popup_policy" label="弹窗策略">
              <Select
                options={[
                  { value: "once", label: "关闭/已读后不再弹" },
                  { value: "until_read", label: "已读前每次打开都弹" },
                  { value: "always", label: "每次打开都弹" },
                ]}
              />
            </Form.Item>
            <Text type="secondary" style={{ fontSize: 12 }}>
              积分/解锁次数/补签卡直接到账；站内通知默认进消息中心，并可按上方开关在打开小程序时弹窗提醒；即时推送可另用「发订阅消息」。
            </Text>
          </Form>
        )}
      </Modal>
    </Space>
  );
}
