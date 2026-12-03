import {
  Alert,
  Button,
  Card,
  Descriptions,
  Divider,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Pagination,
  Segmented,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { ReloadOutlined, SendOutlined, SyncOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import {
  fetchWechatAccounts,
  fetchWechatNotification,
  fetchWechatNotifications,
  fetchWechatSubscribers,
  fetchWechatSubscriberTags,
  fetchWechatSubscribeTemplates,
  previewWechatNotification,
  sendWechatNotification,
  syncWechatAccountSubscribers,
  setWechatSubscribeTemplatePrimary,
  syncWechatSubscribeTemplates,
  type WechatNotificationPayload,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatNotification,
  WechatSubscriber,
  WechatSubscribeTemplate,
} from "../../types";

const { Title, Text, Paragraph } = Typography;

type Channel = "official" | "mini";

const channelLabel: Record<Channel, string> = { official: "服务号", mini: "小程序" };

function templateFieldDefs(template?: WechatSubscribeTemplate) {
  if (!template) return [];
  if (template.field_defs?.length) return template.field_defs;
  return template.fields.map((key) => ({
    key,
    label: key,
    type: "",
    max_length: null,
    numeric: false,
  }));
}

const officialAudiences = [
  { value: "all", label: "全部粉丝" },
  { value: "tag", label: "按标签" },
  { value: "selected", label: "指定用户" },
];

const miniAudiences = [
  { value: "all", label: "全部已授权用户" },
  { value: "unlocked_today", label: "今日已解锁" },
  { value: "unlocked_ever", label: "曾解锁过" },
  { value: "new", label: "今日新增用户" },
  { value: "returning", label: "今日回流用户" },
  { value: "active", label: "今日活跃用户" },
  { value: "silent_7", label: "沉默≥7天" },
  { value: "silent_14", label: "沉默≥14天" },
  { value: "silent_30", label: "沉默≥30天" },
  { value: "selected", label: "指定用户" },
];

const AUDIENCE_LABELS: Record<string, string> = Object.fromEntries(
  [...officialAudiences, ...miniAudiences].map((item) => [item.value, item.label])
);

function errorMessage(error: unknown) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message?: string }).message || "操作失败");
  }
  return "操作失败";
}

export function WechatNotificationsPage() {
  const [searchParams] = useSearchParams();
  const initialAudience = searchParams.get("audience") || "all";
  const audienceInitRef = useRef(false);
  const [channel, setChannel] = useState<Channel>(searchParams.get("channel") === "mini" ? "mini" : "official");
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [templates, setTemplates] = useState<WechatSubscribeTemplate[]>([]);
  const [templateId, setTemplateId] = useState<string>();
  const [title, setTitle] = useState("");
  const [audienceType, setAudienceType] = useState("all");
  const [tagId, setTagId] = useState<string>();
  const [tags, setTags] = useState<string[]>([]);
  const [page, setPage] = useState("pages/index/index");
  const [dataValues, setDataValues] = useState<Record<string, string>>({});
  const [subscribers, setSubscribers] = useState<WechatSubscriber[]>([]);
  const [subscriberTotal, setSubscriberTotal] = useState(0);
  const [subscriberPage, setSubscriberPage] = useState(1);
  const [subscriberKeyword, setSubscriberKeyword] = useState("");
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [preview, setPreview] = useState<{ count: number; sample: Array<{ id: number; nickname: string; openid_masked: string }> } | null>(null);
  const [records, setRecords] = useState<WechatNotification[]>([]);
  const [recordTotal, setRecordTotal] = useState(0);
  const [recordPage, setRecordPage] = useState(1);
  const [recordSource, setRecordSource] = useState("");
  const [detail, setDetail] = useState<WechatNotification | null>(null);
  const [sending, setSending] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [primarySaving, setPrimarySaving] = useState<number>();
  const [tab, setTab] = useState("send");

  const effectiveAccountId = channel === "official" ? accountId : 0;

  const loadTemplates = async (nextChannel = channel, nextAccountId = effectiveAccountId) => {
    const data = await fetchWechatSubscribeTemplates({ channel: nextChannel, account_id: nextAccountId || 0 });
    setTemplates(data.items);
    if (data.items.length && !data.items.some((item) => item.template_id === templateId)) {
      const first = data.items.find((item) => item.is_primary) || data.items[0];
      setTemplateId(first.template_id);
      setTitle(first.title);
      setDataValues(Object.fromEntries(templateFieldDefs(first).map((field) => [field.key, ""])));
    }
    if (!data.items.length) {
      setTemplateId(undefined);
      setDataValues({});
    }
  };

  const loadTags = async (nextChannel = channel, nextAccountId = effectiveAccountId) => {
    const data = await fetchWechatSubscriberTags({ channel: nextChannel, account_id: nextAccountId || 0 });
    setTags(data.items);
    if (!data.items.includes(tagId || "")) setTagId(undefined);
  };

  const loadSubscribers = async (
    nextPage = subscriberPage,
    nextChannel = channel,
    nextAccountId = effectiveAccountId,
    keyword = subscriberKeyword
  ) => {
    const data = await fetchWechatSubscribers({
      channel: nextChannel,
      account_id: nextAccountId || 0,
      keyword,
      page: nextPage,
      page_size: 10,
    });
    setSubscribers(data.items);
    setSubscriberTotal(data.total);
    setSubscriberPage(data.page);
  };

  const loadRecords = async (nextPage = recordPage, source = recordSource) => {
    const data = await fetchWechatNotifications({ source: source || undefined, page: nextPage, page_size: 10 });
    setRecords(data.items);
    setRecordTotal(data.total);
    setRecordPage(data.page);
  };

  useEffect(() => {
    void fetchWechatAccounts().then(({ items }) => {
      setAccounts(items);
      const first = items.find((item) => item.enabled)?.id || items[0]?.id;
      if (first) setAccountId(first);
    });
    void loadRecords(1);
  }, []);

  useEffect(() => {
    if (channel === "official" && !accountId) return;
    void loadTemplates(channel, channel === "official" ? accountId : 0);
    void loadTags(channel, channel === "official" ? accountId : 0);
    setSelectedIds([]);
    setPreview(null);
    setAudienceType(
      !audienceInitRef.current && channel === "mini" ? initialAudience : "all"
    );
    audienceInitRef.current = true;
    setPage(channel === "mini" ? "pages/index/index" : "");
  }, [channel, accountId, initialAudience]);

  useEffect(() => {
    if (audienceType === "selected") {
      void loadSubscribers(1);
    }
  }, [audienceType, channel, accountId]);

  const currentTemplate = useMemo(
    () => templates.find((item) => item.template_id === templateId),
    [templates, templateId]
  );

  const audienceOptions = channel === "official" ? officialAudiences : miniAudiences;

  const buildPayload = (): WechatNotificationPayload => ({
    channel,
    account_id: effectiveAccountId || 0,
    template_id: templateId || "",
    title,
    audience_type: audienceType,
    audience:
      audienceType === "selected"
        ? { subscriber_ids: selectedIds }
        : audienceType === "tag"
          ? { tag_id: tagId }
          : {},
    data: Object.fromEntries(
      templateFieldDefs(currentTemplate).map((field) => [field.key, dataValues[field.key] || ""])
    ),
    page,
  });

  const handlePreview = async () => {
    if (!templateId) {
      message.warning("请先同步并选择模板");
      return;
    }
    try {
      const data = await previewWechatNotification(buildPayload());
      setPreview(data);
    } catch (error) {
      message.error(errorMessage(error));
    }
  };

  const handleSend = async () => {
    if (!templateId) {
      message.warning("请先同步并选择模板");
      return;
    }
    if (channel === "official" && !accountId) {
      message.warning("请先选择公众号");
      return;
    }
    setSending(true);
    try {
      const result = await sendWechatNotification(buildPayload());
      message.success(`发送完成：成功 ${result.sent}，失败 ${result.failed}`);
      setDetail(result);
      setTab("records");
      await loadRecords(1);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setSending(false);
    }
  };

  const handleSyncTemplates = async () => {
    setSyncing(true);
    try {
      const data = await syncWechatSubscribeTemplates({
        channel,
        account_id: effectiveAccountId || 0,
      });
      setTemplates(data.items);
      message.success(`已同步 ${data.items.length} 个模板`);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setSyncing(false);
    }
  };

  const handleSyncSubscribers = async () => {
    if (!accountId) return;
    setSyncing(true);
    try {
      const result = await syncWechatAccountSubscribers(accountId);
      message.success(`已同步 ${result.synced} / ${result.total} 个粉丝`);
      await loadSubscribers(1);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setSyncing(false);
    }
  };

  const handleTogglePrimary = async (row: WechatSubscribeTemplate, checked: boolean) => {
    setPrimarySaving(row.id);
    try {
      await setWechatSubscribeTemplatePrimary(row.id, checked);
      await loadTemplates();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "设置失败");
    } finally {
      setPrimarySaving(undefined);
    }
  };

  const selectTemplate = (value: string) => {
    setTemplateId(value);
    const template = templates.find((item) => item.template_id === value);
    if (template) {
      setTitle(template.title);
      setDataValues(Object.fromEntries(templateFieldDefs(template).map((field) => [field.key, ""])));
    }
    setPreview(null);
  };

  const sendTab = (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="warning"
        showIcon
        message="订阅通知按次消耗授权"
        description="用户每同意一次，只能接收一条对应模板的消息；发送成功后需用户再次授权。发送前会按当前模板的授权状态自动过滤。"
      />
      <Card>
        <Form layout="vertical">
          <Space wrap size="middle" align="start">
            <Form.Item label="渠道">
              <Segmented
                value={channel}
                onChange={(value) => setChannel(value as Channel)}
                options={[
                  { value: "official", label: "服务号" },
                  { value: "mini", label: "小程序" },
                ]}
              />
            </Form.Item>
            {channel === "official" ? (
              <Form.Item label="公众号">
                <Select
                  style={{ width: 240 }}
                  value={accountId}
                  placeholder="选择公众号"
                  onChange={setAccountId}
                  options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
                />
              </Form.Item>
            ) : null}
            <Form.Item label="模板">
              <Select
                style={{ width: 320 }}
                value={templateId}
                placeholder="先同步模板"
                onChange={selectTemplate}
                options={templates.map((item) => ({ value: item.template_id, label: item.title || item.template_id }))}
              />
            </Form.Item>
            <Form.Item label=" ">
              <Space>
                <Button icon={<SyncOutlined />} loading={syncing} onClick={() => void handleSyncTemplates()}>同步模板</Button>
                {channel === "official" ? (
                  <Button icon={<ReloadOutlined />} loading={syncing} onClick={() => void handleSyncSubscribers()}>同步粉丝</Button>
                ) : null}
              </Space>
            </Form.Item>
          </Space>
          {currentTemplate ? (
            <Alert
              type="info"
              showIcon
              style={{ marginBottom: 12 }}
              message={currentTemplate.title}
              description={<Text type="secondary">{currentTemplate.content}</Text>}
            />
          ) : null}
          <Form.Item label="通知标题">
            <Input value={title} maxLength={64} onChange={(event) => setTitle(event.target.value)} placeholder="仅用于后台记录" />
          </Form.Item>
          <Form.Item label="用户范围">
            <Space wrap>
              <Select
                style={{ width: 180 }}
                value={audienceType}
                onChange={setAudienceType}
                options={audienceOptions}
              />
              {audienceType === "tag" ? (
                <Select
                  style={{ width: 220 }}
                  value={tagId}
                  placeholder="选择标签"
                  onChange={setTagId}
                  options={tags.map((item) => ({ value: item, label: `标签 ${item}` }))}
                />
              ) : null}
              <Button onClick={() => void handlePreview()}>预览人数</Button>
              {preview ? <Tag color="blue">预计 {preview.count} 人</Tag> : null}
            </Space>
          </Form.Item>
          {audienceType === "selected" ? (
            <Card size="small" title="选择用户" extra={<Input.Search style={{ width: 240 }} placeholder="昵称或 OpenID" onSearch={(value) => { setSubscriberKeyword(value); void loadSubscribers(1, channel, effectiveAccountId, value); }} />}>
              <Table<WechatSubscriber>
                rowKey="id"
                size="small"
                dataSource={subscribers}
                pagination={false}
                rowSelection={{
                  selectedRowKeys: selectedIds,
                  onChange: (keys) => setSelectedIds(keys as number[]),
                }}
                columns={[
                  { title: "昵称", dataIndex: "nickname", render: (value: string, row) => value || row.openid_masked },
                  { title: "OpenID", dataIndex: "openid_masked", width: 180 },
                  { title: "标签", dataIndex: "tags", render: (value: Array<number | string>) => (value || []).map((tag) => <Tag key={String(tag)}>{tag}</Tag>) },
                ]}
              />
              <Pagination
                style={{ marginTop: 12, textAlign: "right" }}
                size="small"
                current={subscriberPage}
                total={subscriberTotal}
                pageSize={10}
                onChange={(next) => void loadSubscribers(next)}
              />
            </Card>
          ) : null}
          <Divider>模板字段</Divider>
          {templateFieldDefs(currentTemplate).length ? (
            templateFieldDefs(currentTemplate).map((field) => (
              <Form.Item
                key={field.key}
                label={field.label}
                extra={
                  field.max_length
                    ? `最多 ${field.max_length} 个字符${field.numeric ? "，仅支持数字" : ""}`
                    : field.numeric
                      ? "仅支持数字"
                      : undefined
                }
              >
                {field.numeric && field.type !== "amount" ? (
                  <InputNumber
                    stringMode
                    style={{ width: "100%" }}
                    value={dataValues[field.key] || null}
                    placeholder={`请输入${field.label}`}
                    onChange={(value) =>
                      setDataValues((current) => ({ ...current, [field.key]: value == null ? "" : String(value) }))
                    }
                  />
                ) : (
                  <Input
                    value={dataValues[field.key] || ""}
                    maxLength={field.max_length || undefined}
                    showCount={Boolean(field.max_length)}
                    placeholder={`请输入${field.label}${field.numeric ? "（数字）" : ""}`}
                    onChange={(event) =>
                      setDataValues((current) => ({ ...current, [field.key]: event.target.value }))
                    }
                  />
                )}
              </Form.Item>
            ))
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="模板没有可填字段" />
          )}
          <Form.Item label="跳转页面">
            <Input value={page} onChange={(event) => setPage(event.target.value)} placeholder={channel === "mini" ? "pages/index/index" : "https://..."} />
          </Form.Item>
          <Space>
            <Button type="primary" icon={<SendOutlined />} loading={sending} onClick={() => void handleSend()}>立即发送</Button>
            <Text type="secondary">一次最多发送 200 人；小程序只发给已授权该模板的用户。</Text>
          </Space>
        </Form>
      </Card>
      {preview ? (
        <Card size="small" title="预览名单">
          {preview.sample.length ? preview.sample.map((item) => (
            <Tag key={item.id}>{item.nickname || item.openid_masked}</Tag>
          )) : <Text type="secondary">没有符合条件的用户</Text>}
        </Card>
      ) : null}
    </Space>
  );

  const templatesTab = (
    <Card extra={<Button icon={<SyncOutlined />} loading={syncing} onClick={() => void handleSyncTemplates()}>同步模板</Button>}>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="「授权模板」最多 3 个"
        description="用户在小程序点击「开启通知提醒」时只会申请这些模板的订阅授权。后台发送其他模板时，用户不会收到消息。"
      />
      <Table<WechatSubscribeTemplate>
        rowKey="id"
        dataSource={templates}
        pagination={false}
        columns={[
          { title: "标题", dataIndex: "title", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.template_id}</Text></Space> },
          { title: "字段", dataIndex: "fields", render: (value: string[]) => (value || []).map((field) => <Tag key={field}>{field}</Tag>) },
          { title: "类型", dataIndex: "kind", width: 100 },
          {
            title: "授权模板",
            dataIndex: "is_primary",
            width: 110,
            render: (value: boolean, row) => (
              <Switch
                size="small"
                checked={value}
                loading={primarySaving === row.id}
                onChange={(checked) => void handleTogglePrimary(row, checked)}
              />
            ),
          },
          { title: "同步时间", dataIndex: "synced_at", width: 180 },
          {
            title: "操作",
            key: "action",
            width: 100,
            render: (_, row) => (
              <Button size="small" onClick={() => { selectTemplate(row.template_id); setTab("send"); }}>去发送</Button>
            ),
          },
        ]}
      />
    </Card>
  );

  const recordsTab = (
    <Card
      extra={
        <Select
          allowClear
          style={{ width: 150 }}
          placeholder="全部来源"
          value={recordSource || undefined}
          onChange={(value) => { const next = value || ""; setRecordSource(next); void loadRecords(1, next); }}
          options={[
            { value: "manual", label: "手动通知" },
            { value: "auto", label: "自动通知" },
          ]}
        />
      }
    >
      <Table<WechatNotification>
        rowKey="id"
        dataSource={records}
        pagination={{ current: recordPage, total: recordTotal, pageSize: 10, onChange: (next) => void loadRecords(next) }}
        columns={[
          { title: "标题", dataIndex: "title", render: (value: string, row) => value || row.template_id },
          { title: "来源", dataIndex: "source", width: 110, render: (value: string) => <Tag color={value === "auto" ? "purple" : "geekblue"}>{value === "auto" ? "自动通知" : "手动通知"}</Tag> },
          { title: "渠道", dataIndex: "channel", width: 100, render: (value: Channel) => <Tag color={value === "mini" ? "green" : "blue"}>{channelLabel[value]}</Tag> },
          { title: "范围", dataIndex: "audience_type", width: 140, render: (value: string) => AUDIENCE_LABELS[value] || value },
          { title: "成功/失败", key: "result", width: 120, render: (_, row) => `${row.sent} / ${row.failed}` },
          { title: "状态", dataIndex: "status", width: 100, render: (value: string) => <Tag color={value === "done" ? "green" : value === "partial" ? "orange" : value === "failed" ? "red" : "default"}>{value}</Tag> },
          { title: "时间", dataIndex: "created_at", width: 180 },
          {
            title: "操作",
            key: "action",
            width: 100,
            render: (_, row) => (
              <Button size="small" onClick={() => void fetchWechatNotification(row.id).then(setDetail)}>详情</Button>
            ),
          },
        ]}
      />
    </Card>
  );

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Title level={4} style={{ marginTop: 0 }}>通知中心</Title>
        <Paragraph type="secondary" style={{ marginBottom: 0 }}>
          服务号走订阅通知，小程序走订阅消息。小程序用户需要先在页面上点击授权，后台才能发送。
        </Paragraph>
      </Card>
      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          { key: "send", label: "发送通知", children: sendTab },
          { key: "templates", label: "模板", children: templatesTab },
          { key: "records", label: "发送记录", children: recordsTab },
        ]}
      />
      <Modal open={Boolean(detail)} title="发送详情" footer={null} width={900} onCancel={() => setDetail(null)}>
        {detail ? (
          <Space direction="vertical" size="middle" style={{ width: "100%" }}>
            <Descriptions size="small" column={4}>
              <Descriptions.Item label="来源">{detail.source_label || (detail.source === "auto" ? "自动通知" : "手动通知")}</Descriptions.Item>
              <Descriptions.Item label="渠道">{channelLabel[detail.channel]}</Descriptions.Item>
              <Descriptions.Item label="状态">{detail.status}</Descriptions.Item>
              <Descriptions.Item label="成功/失败">{detail.sent} / {detail.failed}</Descriptions.Item>
            </Descriptions>
            <Table
              rowKey="id"
              size="small"
              dataSource={detail.deliveries || []}
              pagination={false}
              columns={[
                { title: "用户", dataIndex: "openid_masked" },
                { title: "状态", dataIndex: "status", width: 100, render: (value: string) => <Tag color={value === "sent" ? "green" : "red"}>{value}</Tag> },
                { title: "错误码", dataIndex: "errcode", width: 100 },
                { title: "错误信息", dataIndex: "errmsg" },
              ]}
            />
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
