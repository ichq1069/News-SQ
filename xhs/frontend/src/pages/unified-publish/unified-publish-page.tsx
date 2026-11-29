import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Form,
  Input,
  Modal,
  Row,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";
import { LinkOutlined, PlusOutlined, ReloadOutlined, SendOutlined } from "@ant-design/icons";
import { useLocation, useNavigate } from "react-router-dom";

import {
  createUnifiedJob,
  fetchMatrixAccounts,
  fetchUnifiedCapabilities,
  fetchUnifiedJobs,
  prefillUnifiedFromDraft,
  retryUnifiedTarget,
} from "../../lib/api";
import type { MatrixAccount, UnifiedCapability, UnifiedCreatePayload, UnifiedJob } from "../../types";

const { Title, Text, Paragraph } = Typography;

const STATUS_COLOR: Record<string, string> = {
  pending: "default",
  running: "processing",
  success: "success",
  partial: "warning",
  failed: "error",
  skipped: "default",
};

type FormValues = {
  source_type: string;
  source_id: string;
  title: string;
  body_markdown: string;
  body_html: string;
  media_urls: string;
  platforms: string[];
  account_refs: Record<string, string>;
};

export function UnifiedPublishPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form] = Form.useForm<FormValues>();
  const [caps, setCaps] = useState<UnifiedCapability[]>([]);
  const [matrixAccounts, setMatrixAccounts] = useState<MatrixAccount[]>([]);
  const [jobs, setJobs] = useState<UnifiedJob[]>([]);
  const [loading, setLoading] = useState(false);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [prefillLoading, setPrefillLoading] = useState(false);

  const state = (location.state || {}) as {
    source_type?: string;
    source_id?: string;
    title?: string;
    body_html?: string;
    body_markdown?: string;
    media_urls?: string[];
  };

  const loadCaps = useCallback(async () => {
    try {
      const res = await fetchUnifiedCapabilities();
      setCaps(res.items || []);
    } catch {
      message.error("加载统发能力失败");
    }
  }, []);

  const loadAccounts = useCallback(async () => {
    try {
      const res = await fetchMatrixAccounts();
      setMatrixAccounts(res.items || []);
    } catch {
      message.error("加载平台账号失败");
    }
  }, []);

  const loadJobs = useCallback(async () => {
    setJobsLoading(true);
    try {
      const res = await fetchUnifiedJobs({ page: 1, page_size: 20 });
      setJobs(res.items || []);
    } catch {
      message.error("加载统发任务失败");
    } finally {
      setJobsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCaps();
    void loadAccounts();
    void loadJobs();
    if (state.source_type === "wechat_draft" && state.source_id) {
      form.setFieldsValue({
        source_type: "wechat_draft",
        source_id: String(state.source_id),
        title: state.title || "",
        body_html: state.body_html || "",
        body_markdown: state.body_markdown || "",
        media_urls: (state.media_urls || []).join("\n"),
        platforms: [],
        account_refs: {},
      });
    }
  }, [form, loadCaps, loadAccounts, loadJobs, state.source_id, state.source_type, state.title, state.body_html, state.body_markdown, state.media_urls]);

  const selectedPlatforms = Form.useWatch("platforms", form) as string[] | undefined;
  const selected = useMemo(() => selectedPlatforms || [], [selectedPlatforms]);

  const accountsFor = (platform: string) => {
    if (platform === "wechat") {
      return matrixAccounts.filter((a) => a.platform === "wechat" || a.platform === "mini");
    }
    if (platform === "xhs" || platform === "weibo" || platform === "douyin") {
      return matrixAccounts.filter((a) => a.platform === platform);
    }
    return matrixAccounts.filter((a) => a.platform === platform);
  };

  const doPrefill = async () => {
    const sourceType = form.getFieldValue("source_type");
    const sourceId = form.getFieldValue("source_id");
    if (!sourceType || !sourceId) {
      message.warning("请先填写统发源类型与 ID");
      return;
    }
    setPrefillLoading(true);
    try {
      const data = await prefillUnifiedFromDraft({ source_type: sourceType, source_id: sourceId });
      form.setFieldsValue({
        title: data.title,
        body_html: data.body_html,
        body_markdown: data.body_markdown,
        media_urls: (data.media_urls || []).join("\n"),
      });
      message.success("已从草稿预填内容");
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "预填失败");
    } finally {
      setPrefillLoading(false);
    }
  };

  const submit = async () => {
    const values = await form.validateFields();
    const platforms = values.platforms || [];
    if (!platforms.length) {
      message.warning("请至少选择一个统发平台");
      return;
    }
    const targets = platforms.map((platformName) => ({
      platform: platformName,
      account_id: String(values.account_refs?.[platformName] || ""),
      account_ref: String(values.account_refs?.[platformName] || ""),
    }));
    for (const t of targets) {
      if (!t.account_id) {
        message.warning(`请为 ${t.platform} 选择账号`);
        return;
      }
    }
    const payload: UnifiedCreatePayload = {
      source_type: values.source_type || "manual",
      source_id: values.source_id || "",
      title: values.title,
      body_html: values.body_html || "",
      body_markdown: values.body_markdown || "",
      media_urls: (values.media_urls || "")
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      targets,
    };
    setSubmitting(true);
    try {
      await createUnifiedJob(payload);
      message.success("统发任务已创建");
      form.setFieldsValue({ platforms: [], account_refs: {} });
      void loadJobs();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "创建统发任务失败");
    } finally {
      setSubmitting(false);
    }
  };

  const columns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "标题", dataIndex: "title", ellipsis: true },
    { title: "来源", dataIndex: "source_type", width: 120 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={STATUS_COLOR[value] || "default"}>{value}</Tag>,
    },
    {
      title: "目标",
      key: "targets",
      render: (_: unknown, row: UnifiedJob) => (
        <Space wrap size={4}>
          {(row.targets || []).map((t) => (
            <Tag
              key={t.id}
              color={STATUS_COLOR[t.status] || "default"}
              style={{ cursor: t.status === "failed" ? "pointer" : "default" }}
              onClick={
                t.status === "failed"
                  ? () => {
                      void retryUnifiedTarget(row.id, t.id).then(() => {
                        message.success("已重试");
                        void loadJobs();
                      });
                    }
                  : undefined
              }
            >
              {t.platform}
              {t.error ? ` · ${t.error.slice(0, 40)}` : ""}
            </Tag>
          ))}
        </Space>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      render: (_: unknown, row: UnifiedJob) => (
        <Button size="small" onClick={() => Modal.info({ title: `任务 #${row.id}`, content: <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(row, null, 2)}</pre> })}>
          详情
        </Button>
      ),
    },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }} wrap>
        <div>
          <Title level={4} style={{ margin: 0 }}>
            统发控制台
          </Title>
          <Text type="secondary">公众号 / 小红书 / 微博 / 抖音 多平台同步发布</Text>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => { void loadCaps(); void loadJobs(); void loadAccounts(); }}>
            刷新
          </Button>
          <Button icon={<LinkOutlined />} onClick={() => navigate("/wechat/drafts")}>
            草稿箱
          </Button>
        </Space>
      </Space>

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="引擎说明"
        description="抖音走 social-auto-upload；公众号/小红书/微博走原生适配。快手入口已屏蔽，不参与统发。"
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="创建统发任务">
            <Form
              form={form}
              layout="vertical"
              initialValues={{
                source_type: state.source_type || "manual",
                source_id: state.source_id || "",
                title: state.title || "",
                body_markdown: state.body_markdown || "",
                body_html: state.body_html || "",
                media_urls: (state.media_urls || []).join("\n"),
                platforms: [],
                account_refs: {},
              }}
            >
              <Row gutter={12}>
                <Col span={10}>
                  <Form.Item name="source_type" label="来源类型">
                    <Select
                      options={[
                        { value: "manual", label: "手动" },
                        { value: "wechat_draft", label: "微信草稿" },
                        { value: "sq_draft", label: "SQ 草稿" },
                      ]}
                    />
                  </Form.Item>
                </Col>
                <Col span={10}>
                  <Form.Item name="source_id" label="来源 ID">
                    <Input placeholder="草稿 ID（可选）" />
                  </Form.Item>
                </Col>
                <Col span={4}>
                  <Form.Item label=" " colon={false}>
                    <Button loading={prefillLoading} onClick={() => void doPrefill()}>
                      预填
                    </Button>
                  </Form.Item>
                </Col>
              </Row>
              <Form.Item name="title" label="标题" rules={[{ required: true, message: "请输入标题" }]}>
                <Input maxLength={256} />
              </Form.Item>
              <Form.Item name="body_markdown" label="正文（Markdown / 纯文本）">
                <Input.TextArea rows={5} />
              </Form.Item>
              <Form.Item name="body_html" label="正文 HTML（公众号优先）">
                <Input.TextArea rows={4} />
              </Form.Item>
              <Form.Item name="media_urls" label="媒体 URL（每行一条）">
                <Input.TextArea rows={3} placeholder={"https://...\nhttps://..."} />
              </Form.Item>
              <Form.Item
                name="platforms"
                label="统发平台"
                rules={[{ required: true, message: "请选择平台" }]}
              >
                <Checkbox.Group
                  options={caps.map((c) => ({
                    value: c.platform,
                    label: `${c.label}${c.available ? "" : "（不可用）"}`,
                    disabled: !c.available,
                  }))}
                />
              </Form.Item>
              {selected.map((platform) => {
                const options = accountsFor(platform).map((a) => ({
                  value: String(a.id),
                  label: a.name || `${a.platform}#${a.id}`,
                }));
                return (
                  <Form.Item
                    key={platform}
                    name={["account_refs", platform]}
                    label={`${platform} 账号`}
                    rules={[{ required: true, message: `请选择 ${platform} 账号` }]}
                  >
                    <Select
                      options={options}
                      placeholder={options.length ? "选择账号" : "暂无矩阵账号，请先在矩阵管理添加"}
                      showSearch
                      optionFilterProp="label"
                    />
                  </Form.Item>
                );
              })}
              <Space>
                <Button type="primary" icon={<SendOutlined />} loading={submitting} onClick={() => void submit()}>
                  创建并执行
                </Button>
                <Button onClick={() => form.resetFields()}>重置</Button>
              </Space>
            </Form>
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="能力注册表" style={{ marginBottom: 16 }}>
            <Table
              rowKey="platform"
              size="small"
              pagination={false}
              dataSource={caps}
              columns={[
                { title: "平台", dataIndex: "label" },
                { title: "适配", dataIndex: "adapter" },
                {
                  title: "状态",
                  dataIndex: "available",
                  render: (v: boolean) => (v ? <Tag color="green">可用</Tag> : <Tag color="red">未就绪</Tag>),
                },
              ]}
            />
          </Card>
          <Card title="最近任务">
            <Table
              rowKey="id"
              size="small"
              loading={jobsLoading}
              dataSource={jobs}
              columns={columns}
              pagination={{ pageSize: 8 }}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
}
