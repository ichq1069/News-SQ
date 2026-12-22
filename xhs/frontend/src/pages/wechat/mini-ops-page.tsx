import {
  Button,
  Card,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Slider,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import dayjs, { type Dayjs } from "dayjs";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  createMiniOpsBinding,
  createMiniOpsRule,
  deleteMiniOpsRule,
  fetchMiniOpsBindings,
  fetchMiniOpsGrants,
  fetchMiniOpsMeta,
  fetchMiniOpsRules,
  fetchWechatSubscribeTemplates,
  toggleMiniOpsBinding,
  toggleMiniOpsRule,
  updateMiniOpsBinding,
  updateMiniOpsRule,
  type MiniOpsAlbumOption,
  type MiniOpsBinding,
  type MiniOpsGrant,
  type MiniOpsGroupOption,
  type MiniOpsItemOption,
  type MiniOpsRewardOption,
  type MiniOpsRule,
  type MiniOpsSegmentOption,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text, Title } = Typography;
const { TextArea } = Input;

type RuleFormValues = {
  name: string;
  trigger_mode: "login" | "schedule";
  segments: string[];
  reward_type: string;
  amount?: number;
  unlock_validity?: "day" | "permanent";
  group_id?: number;
  days?: number;
  expires_days?: number;
  item_id?: string;
  quantity?: number;
  binding_id?: number;
  return_days: number;
  cooldown_days: number;
  daily_cap: number;
  notify_enabled: boolean;
  notify_button_key?: string;
  priority: number;
  enabled: boolean;
  start_at?: Dayjs | null;
  end_at?: Dayjs | null;
};

type BindingFormValues = {
  button_key: string;
  label: string;
  channel: "mini" | "official" | "both";
  mini_template_id?: string;
  official_template_id?: string;
  page?: string;
  title?: string;
  content?: string;
  data_json?: string;
  enabled: boolean;
  sort: number;
};

const REWARD_LABEL: Record<string, string> = {
  points: "积分",
  unlock: "解锁次数",
  makeup: "补签卡",
  group: "试用用户组",
  item: "积分商品",
  group_code: "用户组兑换码",
  album_code: "相册解锁码",
};

export function WechatMiniOpsPage() {
  const [meta, setMeta] = useState<{
    login_segments: MiniOpsSegmentOption[];
    schedule_segments: MiniOpsSegmentOption[];
    reward_types: MiniOpsRewardOption[];
    groups: MiniOpsGroupOption[];
    items: MiniOpsItemOption[];
    albums: MiniOpsAlbumOption[];
    bindings: MiniOpsBinding[];
  }>({
    login_segments: [],
    schedule_segments: [],
    reward_types: [],
    groups: [],
    items: [],
    albums: [],
    bindings: [],
  });
  const [rules, setRules] = useState<MiniOpsRule[]>([]);
  const [grants, setGrants] = useState<MiniOpsGrant[]>([]);
  const [grantTotal, setGrantTotal] = useState(0);
  const [grantPage, setGrantPage] = useState(1);
  const [bindings, setBindings] = useState<MiniOpsBinding[]>([]);
  const [loading, setLoading] = useState(false);

  const [ruleOpen, setRuleOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<MiniOpsRule | null>(null);
  const [ruleSaving, setRuleSaving] = useState(false);
  const [ruleForm] = Form.useForm<RuleFormValues>();
  const triggerMode = Form.useWatch("trigger_mode", ruleForm);
  const rewardType = Form.useWatch("reward_type", ruleForm);

  const [bindingOpen, setBindingOpen] = useState(false);
  const [editingBinding, setEditingBinding] = useState<MiniOpsBinding | null>(null);
  const [bindingSaving, setBindingSaving] = useState(false);
  const [bindingForm] = Form.useForm<BindingFormValues>();
  const [miniTemplates, setMiniTemplates] = useState<{ template_id: string; title?: string }[]>([]);
  const [officialTemplates, setOfficialTemplates] = useState<{ template_id: string; title?: string }[]>([]);

  const segmentOptions = useMemo(
    () => (triggerMode === "schedule" ? meta.schedule_segments : meta.login_segments),
    [triggerMode, meta]
  );

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [metaData, ruleData, bindingData] = await Promise.all([
        fetchMiniOpsMeta(),
        fetchMiniOpsRules(),
        fetchMiniOpsBindings(),
      ]);
      setMeta(metaData);
      setRules(ruleData.items || []);
      setBindings(bindingData.items || []);
    } catch {
      // 拦截器已提示
    } finally {
      setLoading(false);
    }
  }, []);

  const loadGrants = useCallback(async (page = 1) => {
    try {
      const data = await fetchMiniOpsGrants({ page, page_size: 20 });
      setGrants(data.items || []);
      setGrantTotal(data.total || 0);
      setGrantPage(data.page || page);
    } catch {
      // 拦截器已提示
    }
  }, []);

  useEffect(() => {
    void loadAll();
    void loadGrants(1);
  }, [loadAll, loadGrants]);

  const loadTemplates = async () => {
    try {
      const [mini, official] = await Promise.all([
        fetchWechatSubscribeTemplates({ channel: "mini", account_id: 0 }),
        fetchWechatSubscribeTemplates({ channel: "official", account_id: 0 }),
      ]);
      setMiniTemplates(mini.items || []);
      setOfficialTemplates(official.items || []);
    } catch {
      // 拦截器已提示
    }
  };

  const openCreateRule = () => {
    setEditingRule(null);
    ruleForm.resetFields();
    ruleForm.setFieldsValue({
      trigger_mode: "login",
      reward_type: "points",
      amount: 10,
      unlock_validity: "permanent",
      return_days: 7,
      cooldown_days: 0,
      daily_cap: 0,
      notify_enabled: false,
      priority: 0,
      enabled: true,
    });
    setRuleOpen(true);
  };

  const openEditRule = (row: MiniOpsRule) => {
    setEditingRule(row);
    ruleForm.resetFields();
    ruleForm.setFieldsValue({
      name: row.name,
      trigger_mode: row.trigger_mode,
      segments: row.segments,
      reward_type: row.reward_type,
      amount: Number(row.reward_payload?.amount || 0) || undefined,
      unlock_validity: row.reward_payload?.unlock_validity === "day" ? "day" : "permanent",
      group_id: Number(row.reward_payload?.group_id || 0) || undefined,
      days: Number(row.reward_payload?.days || 0) || undefined,
      expires_days: Number(row.reward_payload?.expires_days || 0) || undefined,
      item_id: String(row.reward_payload?.item_id || "") || undefined,
      quantity: Number(row.reward_payload?.quantity || 0) || undefined,
      binding_id: Number(row.reward_payload?.binding_id || 0) || undefined,
      return_days: row.return_days,
      cooldown_days: row.cooldown_days,
      daily_cap: row.daily_cap,
      notify_enabled: row.notify_enabled,
      notify_button_key: row.notify_button_key || undefined,
      priority: row.priority,
      enabled: row.enabled,
      start_at: row.start_at ? dayjs(row.start_at) : undefined,
      end_at: row.end_at ? dayjs(row.end_at) : undefined,
    });
    setRuleOpen(true);
  };

  const buildRewardPayload = (values: RuleFormValues) => {
    const type = values.reward_type;
    if (type === "points" || type === "unlock" || type === "makeup") {
      const payload: Record<string, unknown> = { amount: Number(values.amount || 0) };
      if (type === "unlock") payload.unlock_validity = values.unlock_validity || "permanent";
      return payload;
    }
    if (type === "group") {
      return { group_id: Number(values.group_id || 0), days: Number(values.days || 7) };
    }
    if (type === "item") {
      return { item_id: values.item_id || "", quantity: Number(values.quantity || 1) };
    }
    if (type === "group_code") {
      return { group_id: Number(values.group_id || 0), expires_days: Number(values.expires_days || 0) };
    }
    if (type === "album_code") {
      return { binding_id: Number(values.binding_id || 0), expires_days: Number(values.expires_days || 0) };
    }
    return {};
  };

  const submitRule = async () => {
    const values = await ruleForm.validateFields();
    setRuleSaving(true);
    try {
      const payload: Partial<MiniOpsRule> = {
        name: values.name,
        trigger_mode: values.trigger_mode,
        segments: values.segments,
        reward_type: values.reward_type,
        reward_payload: buildRewardPayload(values),
        return_days: values.return_days,
        cooldown_days: values.cooldown_days,
        daily_cap: values.daily_cap,
        notify_enabled: values.notify_enabled,
        notify_button_key: values.notify_button_key || "",
        priority: values.priority,
        enabled: values.enabled,
        start_at: values.start_at ? values.start_at.format("YYYY-MM-DD HH:mm") : null,
        end_at: values.end_at ? values.end_at.format("YYYY-MM-DD HH:mm") : null,
      };
      if (editingRule) {
        await updateMiniOpsRule(editingRule.id, payload);
        message.success("规则已更新");
      } else {
        await createMiniOpsRule(payload);
        message.success("规则已创建");
      }
      setRuleOpen(false);
      await loadAll();
    } catch {
      // 拦截器已提示
    } finally {
      setRuleSaving(false);
    }
  };

  const toggleRule = async (row: MiniOpsRule) => {
    try {
      await toggleMiniOpsRule(row.id);
      await loadAll();
    } catch {
      // 拦截器已提示
    }
  };

  const removeRule = async (row: MiniOpsRule) => {
    try {
      await deleteMiniOpsRule(row.id);
      message.success("规则已删除");
      await loadAll();
    } catch {
      // 拦截器已提示
    }
  };

  const openBinding = async (row: MiniOpsBinding) => {
    setEditingBinding(row);
    bindingForm.resetFields();
    bindingForm.setFieldsValue({
      button_key: row.button_key,
      label: row.label,
      channel: row.channel,
      mini_template_id: row.mini_template_id || undefined,
      official_template_id: row.official_template_id || undefined,
      page: row.page || undefined,
      title: row.title || undefined,
      content: row.content || undefined,
      data_json: Object.keys(row.data_json || {}).length ? JSON.stringify(row.data_json, null, 2) : "",
      enabled: row.enabled,
      sort: row.sort,
    });
    setBindingOpen(true);
    if (!miniTemplates.length && !officialTemplates.length) {
      await loadTemplates();
    }
  };

  const submitBinding = async () => {
    const values = await bindingForm.validateFields();
    let dataJson: Record<string, string> = {};
    if (values.data_json?.trim()) {
      try {
        dataJson = JSON.parse(values.data_json);
      } catch {
        message.error("默认字段值需为合法 JSON");
        return;
      }
    }
    setBindingSaving(true);
    try {
      if (editingBinding) {
        await updateMiniOpsBinding(editingBinding.id, { ...values, data_json: dataJson });
      } else {
        await createMiniOpsBinding({ ...values, data_json: dataJson });
      }
      message.success("绑定已保存");
      setBindingOpen(false);
      await loadAll();
    } catch {
      // 拦截器已提示
    } finally {
      setBindingSaving(false);
    }
  };

  const toggleBinding = async (row: MiniOpsBinding) => {
    try {
      await toggleMiniOpsBinding(row.id);
      await loadAll();
    } catch {
      // 拦截器已提示
    }
  };

  const ruleColumns = [
    { title: "规则", dataIndex: "name", render: (value: string, row: MiniOpsRule) => (
      <Space direction="vertical" size={0}>
        <Text strong>{value}</Text>
        <Text type="secondary">{REWARD_LABEL[row.reward_type] || row.reward_type}</Text>
      </Space>
    ) },
    {
      title: "分群 / 触发",
      render: (_: unknown, row: MiniOpsRule) => (
        <Space wrap size={4}>
          <Tag color={row.trigger_mode === "login" ? "blue" : "orange"}>
            {row.trigger_mode === "login" ? "登录触发" : "定时触发"}
          </Tag>
          {row.segments.map((item) => (
            <Tag key={item}>{item}</Tag>
          ))}
        </Space>
      ),
    },
    {
      title: "频控",
      render: (_: unknown, row: MiniOpsRule) => (
        <Text type="secondary">
          冷却 {row.cooldown_days} 天 / 上限 {row.daily_cap || "不限"}
        </Text>
      ),
    },
    {
      title: "通知",
      render: (_: unknown, row: MiniOpsRule) =>
        row.notify_enabled ? <Tag color="green">召回通知</Tag> : <Text type="secondary">关闭</Text>,
    },
    {
      title: "状态",
      render: (_: unknown, row: MiniOpsRule) => (
        <Switch checked={row.enabled} onChange={() => void toggleRule(row)} />
      ),
    },
    {
      title: "操作",
      render: (_: unknown, row: MiniOpsRule) => (
        <Space>
          <Button size="small" onClick={() => openEditRule(row)}>编辑</Button>
          <Popconfirm title="删除该规则？" onConfirm={() => void removeRule(row)}>
            <Button size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const grantColumns = [
    { title: "规则", dataIndex: "rule_name" },
    {
      title: "用户",
      dataIndex: "user_id",
      render: (value: number, row: MiniOpsGrant) => {
        const uidText = row.user_uid || (value ? `#${value}` : "");
        if (row.user_nickname && uidText) {
          return (
            <Space direction="vertical" size={0}>
              <Text>{row.user_nickname}</Text>
              <Text type="secondary" style={{ fontSize: 11 }}>{uidText}</Text>
            </Space>
          );
        }
        return row.user_nickname || uidText || "-";
      },
    },
    { title: "分群", dataIndex: "segment" },
    { title: "奖励", dataIndex: "reward_type", render: (value: string) => REWARD_LABEL[value] || value },
    { title: "日期", dataIndex: "grant_date" },
    {
      title: "状态",
      dataIndex: "status",
      render: (value: string, row: MiniOpsGrant) => (
        <Space direction="vertical" size={0}>
          <Tag color={value === "granted" ? "green" : value === "failed" ? "red" : "default"}>{value}</Tag>
          {row.note ? <Text type="secondary">{row.note}</Text> : null}
        </Space>
      ),
    },
    { title: "时间", render: (_: unknown, row: MiniOpsGrant) => formatDateTime(row.created_at) },
  ];

  const bindingColumns = [
    { title: "按钮", dataIndex: "button_key", render: (value: string, row: MiniOpsBinding) => (
      <Space direction="vertical" size={0}>
        <Text strong>{row.label || value}</Text>
        <Text type="secondary">{value}</Text>
      </Space>
    ) },
    { title: "渠道", dataIndex: "channel", render: (value: string) => <Tag>{value}</Tag> },
    {
      title: "小程序模板",
      dataIndex: "mini_template_id",
      render: (value: string) => value || <Text type="secondary">未配置</Text>,
    },
    {
      title: "服务号模板",
      dataIndex: "official_template_id",
      render: (value: string) => value || <Text type="secondary">未配置</Text>,
    },
    { title: "落地页", dataIndex: "page", render: (value: string) => value || "-" },
    {
      title: "状态",
      render: (_: unknown, row: MiniOpsBinding) => (
        <Switch checked={row.enabled} onChange={() => void toggleBinding(row)} />
      ),
    },
    {
      title: "操作",
      render: (_: unknown, row: MiniOpsBinding) => (
        <Button size="small" onClick={() => void openBinding(row)}>配置</Button>
      ),
    },
  ];

  return (
    <div className="page">
      <Card>
        <Space style={{ width: "100%", justifyContent: "space-between" }} align="start">
          <div>
            <Title level={4} style={{ marginBottom: 4 }}>自动运营</Title>
            <Text type="secondary">
              按分群自动发放奖励，并把小程序按钮绑定到不同的订阅消息模板。
            </Text>
          </div>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => { void loadAll(); void loadGrants(1); }}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreateRule}>
              新建规则
            </Button>
          </Space>
        </Space>
      </Card>

      <Card style={{ marginTop: 16 }}>
        <Tabs
          items={[
            {
              key: "rules",
              label: "自动奖励规则",
              children: (
                <Table
                  rowKey="id"
                  loading={loading}
                  columns={ruleColumns}
                  dataSource={rules}
                  pagination={false}
                  scroll={{ x: 900 }}
                />
              ),
            },
            {
              key: "grants",
              label: "发放台账",
              children: (
                <Table
                  rowKey="id"
                  columns={grantColumns}
                  dataSource={grants}
                  pagination={{
                    current: grantPage,
                    total: grantTotal,
                    pageSize: 20,
                    onChange: (page) => void loadGrants(page),
                  }}
                  scroll={{ x: 800 }}
                />
              ),
            },
            {
              key: "bindings",
              label: "按钮订阅绑定",
              children: (
                <Table
                  rowKey="id"
                  columns={bindingColumns}
                  dataSource={bindings}
                  pagination={false}
                  scroll={{ x: 900 }}
                />
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editingRule ? "编辑规则" : "新建规则"}
        open={ruleOpen}
        onCancel={() => setRuleOpen(false)}
        onOk={() => void submitRule()}
        confirmLoading={ruleSaving}
        width={640}
        destroyOnClose
      >
        <Form form={ruleForm} layout="vertical">
          <Form.Item name="name" label="规则名称" rules={[{ required: true, message: "请填写规则名称" }]}>
            <Input maxLength={64} placeholder="如：沉默 30 天召回奖励" />
          </Form.Item>
          <Form.Item name="trigger_mode" label="触发模式" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "login", label: "登录事件触发" },
                { value: "schedule", label: "每天 09:00 定时触发" },
              ]}
            />
          </Form.Item>
          <Form.Item name="segments" label="分群（可多选）" rules={[{ required: true, message: "请选择分群" }]}>
            <Select mode="multiple" options={segmentOptions.map((item) => ({ value: item.key, label: item.label }))} />
          </Form.Item>
          <Form.Item name="reward_type" label="奖励类型" rules={[{ required: true }]}>
            <Select options={meta.reward_types?.length ? meta.reward_types.map((item) => ({ value: item.key, label: item.label })) : Object.entries(REWARD_LABEL).map(([value, label]) => ({ value, label }))} />
          </Form.Item>
          {["points", "unlock", "makeup"].includes(rewardType) ? (
            <Form.Item name="amount" label="数量" rules={[{ required: true, message: "请填写数量" }]}>
              <InputNumber min={1} max={100000} style={{ width: "100%" }} />
            </Form.Item>
          ) : null}
          {rewardType === "unlock" ? (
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
          ) : null}
          {["group", "group_code"].includes(rewardType) ? (
            <Form.Item name="group_id" label="用户组" rules={[{ required: true, message: "请选择用户组" }]}>
              <Select options={meta.groups.map((item) => ({ value: item.id, label: item.name }))} />
            </Form.Item>
          ) : null}
          {rewardType === "group" ? (
            <Form.Item name="days" label="试用天数" rules={[{ required: true }]}>
              <InputNumber min={1} max={3650} style={{ width: "100%" }} />
            </Form.Item>
          ) : null}
          {["group_code", "album_code"].includes(rewardType) ? (
            <Form.Item name="expires_days" label="有效期（天，0 为长期）">
              <InputNumber min={0} max={3650} style={{ width: "100%" }} />
            </Form.Item>
          ) : null}
          {rewardType === "item" ? (
            <>
              <Form.Item name="item_id" label="积分商品" rules={[{ required: true, message: "请选择商品" }]}>
                <Select options={meta.items.map((item) => ({ value: item.id, label: item.name }))} />
              </Form.Item>
              <Form.Item name="quantity" label="数量" rules={[{ required: true }]}>
                <InputNumber min={1} max={100} style={{ width: "100%" }} />
              </Form.Item>
            </>
          ) : null}
          {rewardType === "album_code" ? (
            <Form.Item name="binding_id" label="相册" rules={[{ required: true, message: "请选择相册" }]}>
              <Select
                showSearch
                optionFilterProp="label"
                options={meta.albums.map((item) => ({ value: item.id, label: item.album_name }))}
              />
            </Form.Item>
          ) : null}
          {triggerMode === "login" ? (
            <Form.Item name="return_days" label="回流阈值（天）">
              <InputNumber min={1} max={3650} style={{ width: "100%" }} />
            </Form.Item>
          ) : null}
          <Form.Item name="cooldown_days" label="规则冷却（天，0 为不限制）">
            <InputNumber min={0} max={3650} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="daily_cap" label="每日上限（0 为不限）">
            <InputNumber min={0} max={100000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="notify_enabled" label="发放后发送召回通知" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="notify_button_key" label="通知按钮绑定">
            <Select
              allowClear
              options={bindings.map((item) => ({ value: item.button_key, label: `${item.label}（${item.button_key}）` }))}
            />
          </Form.Item>
          <Form.Item name="priority" label="优先级（数值越大越优先）">
            <InputNumber min={0} max={1000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="start_at" label="开始时间">
            <DatePicker
              showTime={{ format: "HH:mm" }}
              format="YYYY-MM-DD HH:mm"
              style={{ width: "100%" }}
              placeholder="选择开始日期时间（可留空）"
            />
          </Form.Item>
          <Form.Item name="end_at" label="结束时间">
            <DatePicker
              showTime={{ format: "HH:mm" }}
              format="YYYY-MM-DD HH:mm"
              style={{ width: "100%" }}
              placeholder="选择结束日期时间（可留空）"
            />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={editingBinding ? "配置按钮绑定" : "新增按钮绑定"}
        open={bindingOpen}
        onCancel={() => setBindingOpen(false)}
        onOk={() => void submitBinding()}
        confirmLoading={bindingSaving}
        width={620}
        destroyOnClose
      >
        <Form form={bindingForm} layout="vertical">
          <Form.Item name="button_key" label="按钮标识" rules={[{ required: true, message: "请填写按钮标识" }]}>
            <Input maxLength={32} placeholder="unlock_ad" />
          </Form.Item>
          <Form.Item name="label" label="展示名称">
            <Input maxLength={64} />
          </Form.Item>
          <Form.Item name="channel" label="渠道" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "mini", label: "小程序" },
                { value: "official", label: "服务号" },
                { value: "both", label: "小程序 + 服务号" },
              ]}
            />
          </Form.Item>
          <Form.Item name="mini_template_id" label="小程序通知模板">
            <Select
              allowClear
              showSearch
              optionFilterProp="label"
              options={miniTemplates.map((item) => ({ value: item.template_id, label: `${item.title || item.template_id}` }))}
            />
          </Form.Item>
          <Form.Item name="official_template_id" label="服务号通知模板">
            <Select
              allowClear
              showSearch
              optionFilterProp="label"
              options={officialTemplates.map((item) => ({ value: item.template_id, label: `${item.title || item.template_id}` }))}
            />
          </Form.Item>
          <Form.Item name="page" label="点击跳转页面">
            <Input placeholder="pages/index/index" />
          </Form.Item>
          <Form.Item name="title" label="通知标题">
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item name="content" label="通知内容">
            <TextArea rows={2} />
          </Form.Item>
          <Form.Item name="data_json" label="默认字段值（JSON）" tooltip='如 {"thing1":"新相册","time2":"2026-12-04"}'>
            <TextArea rows={3} placeholder='{"thing1":"新相册"}' />
          </Form.Item>
          <Form.Item name="sort" label="排序">
            <Slider min={0} max={1000} />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
