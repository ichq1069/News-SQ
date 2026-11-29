import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Form,
  Input,
  InputNumber,
  Modal,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import {
  CopyOutlined,
  EyeOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SettingOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { useCallback, useEffect, useState } from "react";

import {
  createWechatDraftTemplate,
  deleteWechatDraftTemplate,
  fetchWechatAccounts,
  fetchWechatDraft,
  fetchWechatDraftSchedule,
  fetchWechatDraftTaskLogs,
  fetchWechatDraftTemplates,
  fetchWechatImagePlatforms,
  fetchWechatMaterials,
  fetchWechatQrcodes,
  fetchWechatStbAlbums,
  runWechatDraftSchedule,
  updateWechatDraftSchedule,
  uploadWechatMaterial,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAccount,
  WechatDraftSchedule,
  WechatDraftTaskLog,
  WechatDraftTemplate,
  WechatMaterial,
  WechatQrcode,
} from "../../types";
import { DraftPreviewDrawer, type DraftPreviewArticle } from "./draft-preview";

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

const MODE_LABELS: Record<string, string> = {
  news: "文章模式",
  newspic: "图集模式",
  single_multi: "单（多图）模式",
};

export function WechatDraftSchedulePanel({
  onOpenSettings,
}: {
  onOpenSettings?: (accountId?: number) => void;
}) {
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
  const [qrcodes, setQrcodes] = useState<WechatQrcode[]>([]);
  const [templates, setTemplates] = useState<WechatDraftTemplate[]>([]);
  const [materials, setMaterials] = useState<WechatMaterial[]>([]);
  const [uploadingQr, setUploadingQr] = useState(false);
  const [templateOpen, setTemplateOpen] = useState(false);
  const [templateSaving, setTemplateSaving] = useState(false);
  const [templateForm] = Form.useForm<{ name: string; title_template: string; layout: string; columns: number }>();
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewArticles, setPreviewArticles] = useState<DraftPreviewArticle[]>([]);
  const [previewMode, setPreviewMode] = useState("文章模式");

  const loadTemplates = useCallback(async () => {
    if (!accountId) return;
    try {
      const data = await fetchWechatDraftTemplates({ account_id: accountId });
      setTemplates(data.items || []);
    } catch {
      /* interceptor shows the error */
    }
  }, [accountId]);

  const loadQrcodes = useCallback(async () => {
    if (!accountId) return;
    try {
      const data = await fetchWechatQrcodes({ account_id: accountId });
      setQrcodes((data.items || []).filter((item) => item.enabled !== false));
    } catch {
      setQrcodes([]);
    }
  }, [accountId]);

  const loadMaterials = useCallback(async () => {
    if (!accountId) return;
    try {
      const data = await fetchWechatMaterials({ account_id: accountId, media_type: "image", page_size: 100 });
      setMaterials(data.items || []);
    } catch {
      setMaterials([]);
    }
  }, [accountId]);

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
        qrcode_id: data.qrcode_id ?? undefined,
        template_id: data.template_id ?? undefined,
        qr_mode: data.qr_mode || "auto",
        qr_material_id: data.qr_material_id ?? undefined,
      });
    });
    void loadLogs();
    void loadTemplates();
    void loadQrcodes();
    void loadMaterials();
  }, [accountId, form, loadLogs, loadTemplates, loadQrcodes, loadMaterials]);

  const handleSave = async () => {
    if (!accountId) {
      message.error("请先选择公众号");
      return;
    }
    const values = await form.validateFields();
    const qrMode = values.qr_mode === "manual" ? "manual" : "auto";
    if (qrMode === "manual" && !values.qr_material_id) {
      message.error("上传替换模式需要先上传小程序码图片");
      return;
    }
    setSaving(true);
    try {
      const data = await updateWechatDraftSchedule(accountId, {
        ...values,
        qrcode_id: values.qrcode_id ?? null,
        template_id: values.template_id ?? null,
        qr_mode: qrMode,
        qr_material_id: qrMode === "manual" ? values.qr_material_id ?? null : null,
      });
      setSchedule(data);
      message.success("定时任务已保存");
    } finally {
      setSaving(false);
    }
  };

  const handleUploadQr = async (file: File) => {
    if (!accountId) {
      message.warning("请先绑定公众号");
      return;
    }
    setUploadingQr(true);
    try {
      const created = await uploadWechatMaterial({
        account_id: accountId,
        usage: "cover",
        media_type: "image",
        title: "定时任务文末码",
        file,
      });
      await loadMaterials();
      form.setFieldsValue({ qr_mode: "manual", qr_material_id: created.id });
      message.success("替换图已上传到微信素材库");
    } finally {
      setUploadingQr(false);
    }
    return false;
  };

  const handleRun = async () => {
    if (!accountId) return;
    setRunning(true);
    const startedAt = Date.now();
    try {
      const result = await runWechatDraftSchedule(accountId);
      if (result.status === "started") {
        message.loading(result.message || "任务已在后台执行...", 0);
        let finished = false;
        for (let i = 0; i < 30 && !finished; i += 1) {
          await new Promise((resolve) => setTimeout(resolve, 4000));
          const data = await fetchWechatDraftTaskLogs({ account_id: accountId, page_size: 10 });
          const hit = (data.items || []).find((item) => {
            if (item.task_name !== "manual_draft" && item.task_name !== "http_trigger") return false;
            if (!item.execution_time) return false;
            return new Date(item.execution_time).getTime() >= startedAt - 1000;
          });
          if (hit) {
            message.destroy();
            if (hit.status === "success") message.success(hit.message || "草稿已生成");
            else message.error(hit.message || "生成失败");
            finished = true;
          }
        }
        if (!finished) {
          message.destroy();
          message.info("后台仍在生成，可稍后点击「刷新记录」查看结果");
        }
      } else if (result.status === "success") {
        message.success(result.message);
      } else {
        message.error(result.message);
      }
      const data = await fetchWechatDraftSchedule(accountId);
      setSchedule(data);
      await loadLogs();
    } catch {
      message.error("触发失败");
    } finally {
      setRunning(false);
    }
  };

  const openPreview = async (draftId: number) => {
    try {
      const draft = await fetchWechatDraft(draftId);
      setPreviewMode(MODE_LABELS[draft.article_type] || draft.article_type);
      setPreviewArticles(
        (draft.articles || []).map((article) => ({
          title: article.title,
          author: article.author,
          digest: article.digest,
          html: article.content_html || "",
          imageCount: (article.image_media_ids || []).length,
        }))
      );
      setPreviewOpen(true);
    } catch {
      message.error("加载草稿失败");
    }
  };

  const handleCreateTemplate = async () => {
    if (!accountId) return;
    const values = await templateForm.validateFields();
    setTemplateSaving(true);
    try {
      const blocks = [
        { id: "block_text_1", type: "text", text: values.title_template || "每日精选" },
        { id: "block_grid_1", type: "grid", images: [], columns: values.columns || 3 },
        { id: "block_divider_1", type: "divider" },
        { id: "block_text_2", type: "text", text: "长按识别二维码关注" },
      ];
      const created = await createWechatDraftTemplate(accountId, {
        name: values.name,
        layout: values.layout || "big_multi",
        columns: values.columns || 3,
        title_template: values.title_template || "",
        blocks,
      });
      setTemplates((current) => [created, ...current]);
      form.setFieldsValue({ template_id: created.id });
      setTemplateOpen(false);
      templateForm.resetFields();
      message.success("模板已创建，生成时将自动填入图片");
    } catch {
      /* interceptor shows the error */
    } finally {
      setTemplateSaving(false);
    }
  };

  const handleDeleteTemplate = async (templateId: number) => {
    try {
      await deleteWechatDraftTemplate(templateId);
      setTemplates((current) => current.filter((item) => item.id !== templateId));
      if (form.getFieldValue("template_id") === templateId) {
        form.setFieldsValue({ template_id: undefined });
      }
      message.success("模板已删除");
    } catch {
      /* interceptor shows the error */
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
              <Button
                icon={<SettingOutlined />}
                onClick={() => onOpenSettings?.(accountId)}
              >
                版权/套壳设置
              </Button>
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
              <Form.Item
                name="title_template"
                label="标题模板"
                tooltip="支持日期变数：{date}=1120、{date_dash}=11-20、{YYYY-MM-DD}=2026-11-20"
              >
                <Input
                  maxLength={64}
                  placeholder="例如：每日精选 {date} 或 每日图集 {date_dash}"
                />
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
              <Form.Item name="qrcode_id" label="文末渠道二维码（可选）" tooltip="仅在文末码来源=自动日期码时生效">
                <Select
                  allowClear
                  placeholder="不绑定"
                  options={qrcodes.map((item) => ({
                    value: item.id,
                    label: item.name || item.channel || `二维码 #${item.id}`,
                  }))}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                name="qr_mode"
                label="文末码来源"
                tooltip="自动=按业务日生成日期码；上传替换=使用管理员上传的固定图（微信素材库）"
              >
                <Select
                  options={[
                    { value: "auto", label: "自动：业务日期码" },
                    { value: "manual", label: "上传替换：固定图" },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                noStyle
                shouldUpdate={(prev, next) => prev.qr_mode !== next.qr_mode || prev.qr_material_id !== next.qr_material_id}
              >
                {({ getFieldValue }) =>
                  getFieldValue("qr_mode") === "manual" ? (
                    <Form.Item
                      name="qr_material_id"
                      label="替换图（微信素材库）"
                      rules={[{ required: true, message: "请选择或上传替换图" }]}
                    >
                      <Space.Compact block>
                        <Select
                          style={{ width: "calc(100% - 120px)" }}
                          showSearch
                          optionFilterProp="label"
                          placeholder="选择已有素材或上传"
                          options={materials.map((item) => ({
                            value: item.id,
                            label: item.filename || item.media_id || `素材 #${item.id}`,
                          }))}
                          notFoundContent="暂无素材，请先上传"
                        />
                        <Upload
                          showUploadList={false}
                          accept="image/*"
                          beforeUpload={(file) => {
                            void handleUploadQr(file);
                            return false;
                          }}
                        >
                          <Button icon={<UploadOutlined />} loading={uploadingQr} style={{ width: 120 }}>
                            上传覆盖
                          </Button>
                        </Upload>
                      </Space.Compact>
                    </Form.Item>
                  ) : null
                }
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                name="template_id"
                label="草稿模板（可选）"
                tooltip="绑定模板后，生成时只自动填入图片，文字/分割线等组件按模板结构保留"
              >
                <Select
                  allowClear
                  placeholder="使用默认布局"
                  options={templates.map((item) => ({
                    value: item.id,
                    label: item.name || `模板 #${item.id}`,
                  }))}
                  dropdownRender={(menu) => (
                    <>
                      {menu}
                      <div style={{ padding: 8, borderTop: "1px solid #f0f0f0" }}>
                        <Button
                          type="dashed"
                          block
                          icon={<PlusOutlined />}
                          onClick={() => setTemplateOpen(true)}
                        >
                          新建模板
                        </Button>
                      </div>
                    </>
                  )}
                />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item name="submit" label="生成后自动提交到微信草稿箱" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
          </Row>
        </Form>
        {templates.length > 0 ? (
          <Space wrap size={8}>
            <Text type="secondary">已保存模板：</Text>
            {templates.map((item) => (
              <Tag key={item.id} closable onClose={() => void handleDeleteTemplate(item.id)}>
                {item.name || `模板 #${item.id}`}
              </Tag>
            ))}
          </Space>
        ) : null}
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
            {
              title: "草稿",
              key: "draft",
              render: (_value, row) =>
                row.draft_id ? (
                  <Button
                    size="small"
                    type="link"
                    icon={<EyeOutlined />}
                    onClick={() => void openPreview(row.draft_id!)}
                  >
                    预览 #{row.draft_id}
                  </Button>
                ) : (
                  "-"
                ),
            },
          ]}
        />
      </Card>

      {!schedule?.enabled ? (
        <Alert type="info" showIcon message="启用并保存后，系统会在每天指定时间自动生成草稿。" />
      ) : null}

      <Modal
        title="新建草稿模板"
        open={templateOpen}
        onOk={() => void handleCreateTemplate()}
        onCancel={() => setTemplateOpen(false)}
        confirmLoading={templateSaving}
        destroyOnClose
      >
        <Form
          form={templateForm}
          layout="vertical"
          initialValues={{ name: "", title_template: "", layout: "big_multi", columns: 3 }}
        >
          <Form.Item name="name" label="模板名称" rules={[{ required: true, message: "请输入模板名称" }]}>
            <Input maxLength={64} placeholder="例如：每日图集模板" />
          </Form.Item>
          <Form.Item name="title_template" label="默认标题（可含日期变数）">
            <Input maxLength={64} placeholder="每日精选 {date}" />
          </Form.Item>
          <Form.Item name="layout" label="图片布局">
            <Select options={LAYOUT_OPTIONS.filter((item) => item.value !== "single_multi")} />
          </Form.Item>
          <Form.Item name="columns" label="宫格列数">
            <InputNumber min={2} max={4} style={{ width: "100%" }} />
          </Form.Item>
          <Alert
            type="info"
            showIcon
            message="模板包含标题文字、图片区、分割线与二维码提示文案；定时生成时自动把抽到的图片填入图片区。"
          />
        </Form>
      </Modal>

      <DraftPreviewDrawer
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        articles={previewArticles}
        modeLabel={previewMode}
      />
    </Space>
  );
}