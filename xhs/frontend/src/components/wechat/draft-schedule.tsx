import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { CopyOutlined, PlayCircleOutlined, ReloadOutlined, SaveOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useState } from "react";

import {
  fetchWechatAccounts,
  fetchWechatDraftSchedule,
  fetchWechatDraftTaskLogs,
  fetchWechatImagePlatforms,
  fetchWechatStbAlbums,
  runWechatDraftSchedule,
  updateWechatDraftSchedule,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { WechatAccount, WechatDraftSchedule, WechatDraftTaskLog } from "../../types";

const { Text, Title } = Typography;

const PLATFORM_LABELS: Record<string, string> = {
  xhs: "小红书",
  douyin: "抖音",
  weibo: "微博",
  ins: "Instagram",
  x: "X",
};

const LAYOUT_OPTIONS = [
  { value: "grid", label: "宫格图" },
  { value: "sliding", label: "滑动图" },
  { value: "concatenated", label: "连体图" },
  { value: "big_multi", label: "大多图" },
  { value: "single", label: "单图" },
  { value: "newspic", label: "文章（一大图+多小图）" },
  { value: "single_multi", label: "单（多图）" },
];

const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

type ScheduleForm = Omit<
  WechatDraftSchedule,
  "account_id" | "token" | "last_run_date" | "last_status" | "last_message" | "next_run_at" | "updated_at"
>;

export function WechatDraftSchedulePanel() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [schedule, setSchedule] = useState<WechatDraftSchedule | null>(null);
  const [form] = Form.useForm<ScheduleForm>();
  const [platforms, setPlatforms] = useState<{ platform: string; image_count: number }[]>([]);
  const [albums, setAlbums] = useState<{ id: string; name: string }[]>([]);
  const [logs, setLogs] = useState<WechatDraftTaskLog[]>([]);
  const [logsLoading, setLogsLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [source, setSource] = useState("auto");

  useEffect(() => {
    void fetchWechatAccounts().then((data) => {
      const enabled = data.items.filter((item) => item.enabled);
      setAccounts(enabled);
      setAccountId((current) => current ?? enabled[0]?.id);
    });
    void fetchWechatImagePlatforms().then((items) =>
      setPlatforms(items.filter((item) => item.image_count > 0))
    );
    void fetchWechatStbAlbums().then(setAlbums);
  }, []);

  const loadLogs = useCallback(async () => {
    setLogsLoading(true);
    try {
      const data = await fetchWechatDraftTaskLogs({ account_id: accountId, page_size: 20 });
      setLogs(data.items);
    } finally {
      setLogsLoading(false);
    }
  }, [accountId]);

  useEffect(() => {
    if (!accountId) return;
    void fetchWechatDraftSchedule(accountId).then((data) => {
      setSchedule(data);
      setSource(data.source || "auto");
      form.setFieldsValue({
        enabled: data.enabled,
        generate_time: data.generate_time,
        layout: data.layout,
        columns: data.columns,
        min_images: data.min_images,
        max_images: data.max_images,
        source: data.source,
        platform: data.platform,
        album_id: data.album_id,
        title_template: data.title_template,
        submit: data.submit,
      });
    });
    void loadLogs();
  }, [accountId, form, loadLogs]);

  const handleSave = async () => {
    if (!accountId) {
      message.error("请先选择公众号");
      return;
    }
    const values = await form.validateFields();
    setSaving(true);
    try {
      const data = await updateWechatDraftSchedule(accountId, values);
      setSchedule(data);
      message.success("定时任务已保存");
    } finally {
      setSaving(false);
    }
  };

  const handleRun = async () => {
    if (!accountId) return;
    setRunning(true);
    try {
      const result = await runWechatDraftSchedule(accountId);
      if (result.status === "success") message.success(result.message);
      else message.error(result.message);
      const data = await fetchWechatDraftSchedule(accountId);
      setSchedule(data);
      await loadLogs();
    } catch {
      message.error("触发失败");
    } finally {
      setRunning(false);
    }
  };

  const triggerUrl = schedule?.token
    ? `${window.location.origin}/api/wechat/drafts/schedule/trigger?token=${schedule.token}`
    : "";

  const handleCopy = async () => {
    if (!triggerUrl) return;
    try {
      await navigator.clipboard.writeText(triggerUrl);
      message.success("触发地址已复制");
    } catch {
      message.info(triggerUrl);
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Row gutter={[12, 12]} align="middle">
          <Col>
            <Select
              style={{ minWidth: 180 }}
              placeholder="选择公众号"
              value={accountId}
              onChange={setAccountId}
              options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
            />
          </Col>
          <Col flex="auto">
            <Text type="secondary">每天在指定时间自动从素材来源抽图生成草稿，可用 HTTP 地址外部触发。</Text>
          </Col>
          <Col>
            <Space>
              <Button icon={<ReloadOutlined />} onClick={() => void loadLogs()}>刷新记录</Button>
              <Button icon={<PlayCircleOutlined />} loading={running} onClick={() => void handleRun()}>
                立即执行
              </Button>
              <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={() => void handleSave()}>
                保存
              </Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card title={<Title level={5} style={{ margin: 0 }}>任务配置</Title>}>
        <Form form={form} layout="vertical">
          <Row gutter={16}>
            <Col xs={24} md={6}>
              <Form.Item name="enabled" label="启用定时生成" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
            <Col xs={12} md={6}>
              <Form.Item
                name="generate_time"
                label="每日执行时间"
                rules={[
                  { required: true, message: "请输入时间" },
                  {
                    validator: async (_, value: string) => {
                      if (value && !TIME_PATTERN.test(value)) throw new Error("格式为 HH:MM");
                    },
                  },
                ]}
              >
                <Input placeholder="09:00" maxLength={5} style={{ width: 120 }} />
              </Form.Item>
            </Col>
            <Col xs={12} md={6}>
              <Form.Item name="layout" label="组件布局">
                <Select options={LAYOUT_OPTIONS} />
              </Form.Item>
            </Col>
            <Col xs={12} md={6}>
              <Form.Item name="columns" label="宫格列数">
                <InputNumber min={2} max={4} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col xs={12} md={6}>
              <Form.Item name="min_images" label="最少图片数">
                <InputNumber min={1} max={20} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col xs={12} md={6}>
              <Form.Item name="max_images" label="最多图片数">
                <InputNumber min={1} max={20} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="title_template" label="标题（可为空）">
                <Input maxLength={64} placeholder="例如：每日精选图集" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="source" label="素材来源">
                <Select
                  onChange={setSource}
                  options={[
                    { value: "auto", label: "自动：已绑定相册随机取图" },
                    { value: "platform", label: "平台图片随机取图" },
                    { value: "album", label: "指定相册随机取图" },
                  ]}
                />
              </Form.Item>
            </Col>
            {source === "platform" ? (
              <Col xs={24} md={12}>
                <Form.Item name="platform" label="图片平台">
                  <Select
                    allowClear
                    placeholder="全部平台"
                    options={platforms.map((item) => ({
                      value: item.platform,
                      label: `${PLATFORM_LABELS[item.platform] || item.platform}（${item.image_count}）`,
                    }))}
                  />
                </Form.Item>
              </Col>
            ) : null}
            {source === "album" ? (
              <Col xs={24} md={12}>
                <Form.Item name="album_id" label="指定相册">
                  <Select
                    allowClear
                    placeholder="选择相册"
                    options={albums.map((item) => ({ value: item.id, label: item.name }))}
                  />
                </Form.Item>
              </Col>
            ) : null}
            <Col xs={24} md={12}>
              <Form.Item name="submit" label="生成后自动提交到微信草稿箱" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Card>

      <Card title={<Title level={5} style={{ margin: 0 }}>运行状态</Title>}>
        <Descriptions column={2} size="small">
          <Descriptions.Item label="上次执行日期">{schedule?.last_run_date || "-"}</Descriptions.Item>
          <Descriptions.Item label="上次结果">
            {schedule?.last_status ? (
              <Tag color={schedule.last_status === "success" ? "green" : "red"}>
                {schedule.last_status === "success" ? "成功" : "失败"}
              </Tag>
            ) : (
              "-"
            )}
          </Descriptions.Item>
          <Descriptions.Item label="预计下次执行">
            {schedule?.enabled ? `每天 ${schedule.generate_time}` : "未启用"}
          </Descriptions.Item>
          <Descriptions.Item label="上次信息">{schedule?.last_message || "-"}</Descriptions.Item>
          <Descriptions.Item label="外部触发地址" span={2}>
            {triggerUrl ? (
              <Space>
                <Text code style={{ wordBreak: "break-all" }}>{triggerUrl}</Text>
                <Button size="small" icon={<CopyOutlined />} onClick={() => void handleCopy()}>复制</Button>
              </Space>
            ) : (
              <Text type="secondary">保存后生成</Text>
            )}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card title={<Title level={5} style={{ margin: 0 }}>任务记录</Title>}>
        <Table<WechatDraftTaskLog>
          rowKey="id"
          size="small"
          loading={logsLoading}
          dataSource={logs}
          pagination={false}
          columns={[
            { title: "时间", dataIndex: "execution_time", render: (value?: string | null) => (value ? formatDateTime(value) : "-") },
            { title: "公众号", dataIndex: "account_name" },
            { title: "任务", dataIndex: "task_name" },
            {
              title: "结果",
              dataIndex: "status",
              render: (value: string) => (
                <Tag color={value === "success" ? "green" : "red"}>{value === "success" ? "成功" : "失败"}</Tag>
              ),
            },
            { title: "耗时", dataIndex: "duration_ms", render: (value: number) => `${value} ms` },
            { title: "信息", dataIndex: "message" },
          ]}
        />
      </Card>

      {!schedule?.enabled ? (
        <Alert type="info" showIcon message="启用并保存后，系统会在每天指定时间自动生成草稿。" />
      ) : null}
    </Space>
  );
}
