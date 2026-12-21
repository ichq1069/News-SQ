import {
  Alert,
  Button,
  Card,
  Checkbox,
  DatePicker,
  Form,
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
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import dayjs, { type Dayjs } from "dayjs";
import { useCallback, useEffect, useMemo, useState } from "react";

import { NoticeAiAssist } from "../../components/notice-ai-assist";
import {
  createMiniNotice,
  deleteMiniNotice,
  fetchMiniNoticeTargets,
  fetchMiniNotices,
  fetchWechatMiniUsers,
  updateMiniNotice,
} from "../../lib/api";
import type { MiniNotice, MiniNoticePayload, MiniNoticeTargets, WechatMiniUser } from "../../types";

const { Text, Title } = Typography;

type NoticeForm = {
  title: string;
  body: string;
  level: string;
  scope: string;
  target_group_ids?: number[];
  target_segments?: string[];
  target_user_ids?: number[];
  binding_id?: number;
  channels: string[];
  popup_policy: string;
  action_type: string;
  action_value?: string;
  action_album_id?: number;
  enabled: boolean;
  range?: [Dayjs, Dayjs];
};

const scopeOptions = [
  { value: "all", label: "全体用户" },
  { value: "segment", label: "用户分群" },
  { value: "group", label: "指定用户组" },
  { value: "users", label: "指定用户" },
  { value: "album", label: "指定相册" },
];

const scopeLabel: Record<string, string> = {
  all: "全体用户",
  segment: "用户分群",
  group: "用户组",
  users: "指定用户",
  album: "指定相册",
};

const TODAY_SEGMENT_KEYS = ["new", "returning", "active", "dau"];

const levelLabel: Record<string, { label: string; color: string }> = {
  info: { label: "普通", color: "blue" },
  success: { label: "成功", color: "green" },
  warning: { label: "重要", color: "orange" },
};

const policyOptions = [
  { value: "once", label: "仅弹一次（关闭或已读后不再弹）" },
  { value: "until_read", label: "未读期间每次打开都弹" },
  { value: "always", label: "每次打开都弹" },
];

const policyLabel: Record<string, string> = {
  once: "仅一次",
  until_read: "未读重复",
  always: "每次",
};

function deliveryText(row: MiniNotice): string {
  const parts: string[] = [];
  if (row.show_inbox) parts.push("消息中心");
  if (row.show_popup) parts.push("弹窗");
  if (row.show_banner) parts.push("相册横幅");
  return parts.join(" / ") || "-";
}

function channelsOf(row: MiniNotice): string[] {
  const result: string[] = [];
  if (row.show_inbox) result.push("inbox");
  if (row.show_popup) result.push("popup");
  if (row.show_banner) result.push("banner");
  return result;
}

export function MiniNoticesPage() {
  const [items, setItems] = useState<MiniNotice[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [keyword, setKeyword] = useState("");
  const [scopeFilter, setScopeFilter] = useState<string>();
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<MiniNotice | null>(null);
  const [targets, setTargets] = useState<MiniNoticeTargets>({ segments: [], groups: [], albums: [] });
  const [userOptions, setUserOptions] = useState<{ value: number; label: string }[]>([]);
  const [form] = Form.useForm<NoticeForm>();
  const scope = Form.useWatch("scope", form);
  const channels = Form.useWatch("channels", form) ?? [];
  const actionType = Form.useWatch("action_type", form);
  const titleValue = Form.useWatch("title", form);
  const bodyValue = Form.useWatch("body", form);
  const selectedSegments = Form.useWatch("target_segments", form) ?? [];

  const load = useCallback(async (nextPage = page, nextSize = pageSize) => {
    setLoading(true);
    try {
      const data = await fetchMiniNotices({
        keyword: keyword.trim() || undefined,
        scope: scopeFilter,
        page: nextPage,
        page_size: nextSize,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.page_size);
    } finally {
      setLoading(false);
    }
  }, [keyword, page, pageSize, scopeFilter]);

  useEffect(() => {
    void fetchMiniNoticeTargets().then(setTargets).catch(() => undefined);
  }, []);

  useEffect(() => {
    void load(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scopeFilter]);

  useEffect(() => {
    if (!scope) return;
    const current = form.getFieldValue("channels") ?? [];
    if (scope === "album") {
      const next = current.filter((item: string) => item === "banner" || item === "popup");
      form.setFieldValue("channels", next.length ? next : ["banner"]);
    } else {
      const next = current.filter((item: string) => item === "inbox" || item === "popup");
      form.setFieldValue("channels", next.length ? next : ["inbox"]);
    }
  }, [scope, form]);

  const searchUsers = useCallback(async (value: string) => {
    try {
      const data = await fetchWechatMiniUsers({ keyword: value.trim(), page_size: 30 });
      setUserOptions(
        data.items.map((user: WechatMiniUser) => ({
          value: user.id,
          label: user.nickname || user.uid || user.subject || `用户 #${user.id}`,
        }))
      );
    } catch {
      /* ignore */
    }
  }, []);

  const groupOptions = useMemo(
    () =>
      targets.groups.map((group) => ({
        value: group.id,
        label: group.account_name ? `${group.name}（${group.account_name}）` : group.name,
      })),
    [targets.groups]
  );

  const albumOptions = useMemo(
    () =>
      targets.albums.map((album) => ({
        value: album.id,
        label: album.album_name ? `${album.album_name}（#${album.id}）` : `相册 #${album.id}`,
      })),
    [targets.albums]
  );

  const deliveryOptions = useMemo(() => {
    if (scope === "album") {
      return [
        { value: "banner", label: "相册内横幅" },
        { value: "popup", label: "进入相册时弹窗" },
      ];
    }
    return [
      { value: "inbox", label: "消息中心" },
      { value: "popup", label: "弹窗" },
    ];
  }, [scope]);

  const resetForm = () => {
    form.setFieldsValue({
      title: "",
      body: "",
      level: "info",
      scope: "all",
      target_group_ids: [],
      target_segments: [],
      target_user_ids: [],
      binding_id: undefined,
      channels: ["inbox"],
      popup_policy: "once",
      action_type: "none",
      action_value: "",
      action_album_id: undefined,
      enabled: true,
      range: undefined,
    });
  };

  const openCreate = () => {
    setEditing(null);
    resetForm();
    setOpen(true);
  };

  const openEdit = (row: MiniNotice) => {
    setEditing(row);
    const channelList = channelsOf(row);
    form.setFieldsValue({
      title: row.title,
      body: row.body,
      level: row.level,
      scope: row.scope,
      target_group_ids: row.target_group_ids ?? [],
      target_segments: row.target_segments ?? [],
      target_user_ids: row.target_user_ids ?? [],
      binding_id: row.binding_id ?? undefined,
      channels: channelList.length ? channelList : ["inbox"],
      popup_policy: row.popup_policy,
      action_type: row.action_type,
      action_value: row.action_type === "url" ? row.action_value : "",
      action_album_id: row.action_type === "album" ? Number(row.action_value) || undefined : undefined,
      enabled: row.enabled,
      range:
        row.start_at || row.end_at
          ? [row.start_at ? dayjs(row.start_at) : null, row.end_at ? dayjs(row.end_at) : null] as unknown as [Dayjs, Dayjs]
          : undefined,
    });
    if (row.target_user_ids?.length && !userOptions.length) {
      setUserOptions(row.target_user_ids.map((id) => ({ value: id, label: `用户 #${id}` })));
    }
    setOpen(true);
  };

  const handleSubmit = async () => {
    const values = await form.validateFields();
    const channelList = values.channels ?? [];
    const payload: MiniNoticePayload = {
      title: values.title.trim(),
      body: values.body.trim(),
      level: values.level,
      scope: values.scope,
      target_group_ids: values.scope === "group" ? values.target_group_ids ?? [] : null,
      target_segments: values.scope === "segment" ? values.target_segments ?? [] : null,
      target_user_ids: values.scope === "users" ? values.target_user_ids ?? [] : null,
      binding_id: values.scope === "album" ? values.binding_id ?? null : null,
      show_inbox: channelList.includes("inbox"),
      show_popup: channelList.includes("popup"),
      show_banner: channelList.includes("banner"),
      popup_policy: values.popup_policy,
      action_type: values.action_type,
      action_value:
        values.action_type === "album"
          ? String(values.action_album_id ?? "")
          : values.action_type === "url"
            ? (values.action_value ?? "").trim()
            : "",
      enabled: values.enabled,
      start_at: values.range?.[0] ? values.range[0].toISOString() : null,
      end_at: values.range?.[1] ? values.range[1].toISOString() : null,
    };
    setSaving(true);
    try {
      if (editing) {
        await updateMiniNotice(editing.id, payload);
        message.success("通知已更新");
      } else {
        await createMiniNotice(payload);
        message.success("通知已创建");
      }
      setOpen(false);
      await load(editing ? page : 1, pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = (row: MiniNotice) => {
    Modal.confirm({
      title: "删除通知",
      content: `确定删除「${row.title}」吗？用户已读记录也会一并清理。`,
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        await deleteMiniNotice(row.id);
        message.success("已删除");
        await load(page, pageSize);
      },
    });
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap>
          <Input.Search
            style={{ width: 260 }}
            placeholder="搜索标题或内容"
            allowClear
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={() => void load(1, pageSize)}
          />
          <Select
            style={{ width: 180 }}
            allowClear
            placeholder="全部范围"
            value={scopeFilter}
            onChange={setScopeFilter}
            options={scopeOptions}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void load(page, pageSize)}>
            刷新
          </Button>
        </Space>
      </Card>

      <Card
        title={<Title level={4} style={{ margin: 0 }}>小程序站内通知</Title>}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新建通知</Button>}
      >
        <Text type="secondary">
          支持全体用户、用户分群、用户组、指定用户与指定相册；用户分群按用户打开小程序时的最新状态实时判定（今日登录等分群会覆盖今天后续登录的用户）。相册通知展示在该相册页 hero 下方横幅，弹窗会在用户打开小程序（或进入相册）时展示。
        </Text>
        <Table<MiniNotice>
          style={{ marginTop: 16 }}
          rowKey="id"
          loading={loading}
          dataSource={items}
          columns={[
            {
              title: "标题 / 内容",
              dataIndex: "title",
              render: (_: string, row) => (
                <Space direction="vertical" size={2}>
                  <Text strong>{row.title}</Text>
                  <Text type="secondary" ellipsis style={{ maxWidth: 360 }}>
                    {row.body}
                  </Text>
                </Space>
              ),
            },
            {
              title: "级别",
              dataIndex: "level",
              width: 80,
              render: (value: string) => {
                const meta = levelLabel[value] ?? levelLabel.info;
                return <Tag color={meta.color}>{meta.label}</Tag>;
              },
            },
            {
              title: "范围",
              dataIndex: "scope",
              width: 140,
              render: (value: string, row) =>
                value === "album"
                  ? `相册：${row.album_name || `#${row.binding_id}`}`
                  : value === "segment"
                    ? `用户分群：${(row.target_segment_labels?.length
                        ? row.target_segment_labels
                        : row.target_segments ?? []
                      ).join("、") || "-"}`
                    : value === "group"
                      ? `用户组 × ${row.target_group_ids.length}`
                      : value === "users"
                        ? `用户 × ${row.target_user_ids.length}`
                        : scopeLabel[value] ?? value,
            },
            {
              title: "送达位置",
              key: "delivery",
              width: 160,
              render: (_: unknown, row) => deliveryText(row),
            },
            {
              title: "弹窗策略",
              dataIndex: "popup_policy",
              width: 100,
              render: (value: string, row) => (row.show_popup ? policyLabel[value] ?? value : "-"),
            },
            {
              title: "状态",
              dataIndex: "enabled",
              width: 150,
              render: (value: boolean, row) => (
                <Space direction="vertical" size={2}>
                  <Tag color={value ? "green" : "default"}>{value ? "启用" : "停用"}</Tag>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.start_at ? dayjs(row.start_at).format("MM-DD HH:mm") : "立即"}
                    {row.end_at ? ` ~ ${dayjs(row.end_at).format("MM-DD HH:mm")}` : ""}
                  </Text>
                </Space>
              ),
            },
            {
              title: "创建时间",
              dataIndex: "created_at",
              width: 140,
              render: (value: string | null) => (value ? dayjs(value).format("YYYY-MM-DD HH:mm") : "-"),
            },
            {
              title: "操作",
              key: "actions",
              width: 140,
              render: (_: unknown, row) => (
                <Space>
                  <Button size="small" onClick={() => openEdit(row)}>编辑</Button>
                  <Button size="small" danger onClick={() => handleDelete(row)}>删除</Button>
                </Space>
              ),
            },
          ]}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextSize) => void load(nextPage, nextSize),
          }}
        />
      </Card>

      <Modal
        title={editing ? "编辑通知" : "新建通知"}
        open={open}
        onOk={() => void handleSubmit()}
        onCancel={() => setOpen(false)}
        confirmLoading={saving}
        destroyOnClose
        width={640}
      >
        <Form form={form} layout="vertical">
          <NoticeAiAssist
            context={
              scope === "segment"
                ? `用户分群：${targets.segments
                    .filter((item) => (selectedSegments || []).includes(item.key))
                    .map((item) => item.label)
                    .join("、")}`
                : scope === "all"
                  ? "全体用户"
                  : scope === "group"
                    ? "指定用户组"
                    : scope === "users"
                      ? "指定用户"
                      : scope === "album"
                        ? "指定相册"
                        : undefined
            }
            currentTitle={titleValue}
            currentBody={bodyValue}
            onApply={(result) => form.setFieldsValue({ title: result.title, body: result.body })}
          />
          <Form.Item name="title" label="通知标题" rules={[{ required: true, message: "请填写通知标题" }]}>
            <Input maxLength={128} showCount />
          </Form.Item>
          <Form.Item name="body" label="通知内容" rules={[{ required: true, message: "请填写通知内容" }]}>
            <Input.TextArea rows={5} maxLength={2000} showCount />
          </Form.Item>
          <Space size="large" wrap>
            <Form.Item name="level" label="通知级别">
              <Select
                style={{ width: 140 }}
                options={[
                  { value: "info", label: "普通" },
                  { value: "success", label: "成功" },
                  { value: "warning", label: "重要" },
                ]}
              />
            </Form.Item>
            <Form.Item name="scope" label="通知范围">
              <Select style={{ width: 180 }} options={scopeOptions} />
            </Form.Item>
            <Form.Item name="enabled" label="启用" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space>

          {scope === "segment" && (
            <>
              <Form.Item
                name="target_segments"
                label="选择用户分群"
                rules={[{ required: true, message: "请选择用户分群" }]}
              >
                <Select
                  mode="multiple"
                  allowClear
                  placeholder="可多选"
                  options={targets.segments
                    .filter((item) => item.key !== "total")
                    .map((item) => ({
                      value: item.key,
                      label: `${item.label}（${item.count} 人）`,
                    }))}
                />
              </Form.Item>
              <Alert
                type="info"
                showIcon
                style={{ marginBottom: 16 }}
                message={
                  (selectedSegments || []).some((key: string) => TODAY_SEGMENT_KEYS.includes(key))
                    ? "今日分群动态覆盖：今天后续登录并进入该分群的小程序用户也会收到本通知。"
                    : "分群范围实时判定：通知生效期间，后续满足所选分群条件的小程序用户也会收到本通知。"
                }
                description="分群按用户打开小程序时的最新状态判断，无需重新发送。"
              />
            </>
          )}
          {scope === "group" && (
            <Form.Item name="target_group_ids" label="选择用户组" rules={[{ required: true, message: "请选择用户组" }]}>
              <Select mode="multiple" allowClear placeholder="可多选" options={groupOptions} />
            </Form.Item>
          )}
          {scope === "users" && (
            <Form.Item name="target_user_ids" label="选择用户" rules={[{ required: true, message: "请选择用户" }]}>
              <Select
                mode="multiple"
                allowClear
                showSearch
                filterOption={false}
                placeholder="输入昵称或 UID 搜索"
                options={userOptions}
                onSearch={(value) => void searchUsers(value)}
                onFocus={() => void searchUsers("")}
              />
            </Form.Item>
          )}
          {scope === "album" && (
            <Form.Item name="binding_id" label="选择相册" rules={[{ required: true, message: "请选择相册" }]}>
              <Select showSearch optionFilterProp="label" placeholder="选择相册绑定" options={albumOptions} />
            </Form.Item>
          )}

          <Form.Item name="channels" label="送达位置" rules={[{ required: true, message: "请选择送达位置" }]}>
            <Checkbox.Group options={deliveryOptions} />
          </Form.Item>

          {channels.includes("popup") && (
            <Form.Item name="popup_policy" label="弹窗策略">
              <Select options={policyOptions} />
            </Form.Item>
          )}

          <Form.Item name="range" label="生效时间（可留空表示立即生效 / 长期有效）">
            <DatePicker.RangePicker showTime style={{ width: "100%" }} />
          </Form.Item>

          <Space size="large" wrap>
            <Form.Item name="action_type" label="点击跳转">
              <Select
                style={{ width: 160 }}
                options={[
                  { value: "none", label: "无跳转" },
                  { value: "album", label: "相册详情" },
                  { value: "pickup", label: "在线取件" },
                  { value: "inbox", label: "消息中心" },
                  { value: "privileges", label: "我的权益" },
                  { value: "url", label: "网页链接" },
                ]}
              />
            </Form.Item>
            {actionType === "album" && (
              <Form.Item name="action_album_id" label="跳转相册" rules={[{ required: true, message: "请选择相册" }]}>
                <Select style={{ width: 260 }} showSearch optionFilterProp="label" options={albumOptions} />
              </Form.Item>
            )}
            {actionType === "url" && (
              <Form.Item name="action_value" label="跳转链接" rules={[{ required: true, message: "请填写链接" }]}>
                <Input style={{ width: 320 }} placeholder="https://" />
              </Form.Item>
            )}
          </Space>
        </Form>
      </Modal>
    </Space>
  );
}
