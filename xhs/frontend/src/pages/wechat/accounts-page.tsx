import { Alert, Button, Card, Descriptions, Form, Image, Input, InputNumber, Modal, Select, Space, Spin, Switch, Table, Tag, Typography, Upload, message } from "antd";
import { CloudUploadOutlined, CodeOutlined, CopyOutlined, EditOutlined, PlusOutlined, QrcodeOutlined, ReloadOutlined, SettingOutlined, UploadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  createWechatAccount,
  deleteWechatAccount,
  fetchWechatAccounts,
  fetchWechatCallbackConfig,
  fetchWechatMiniProgramStatus,
  fetchWechatMiniProgramJob,
  previewWechatMiniProgram,
  testWechatAccount,
  saveWechatCallbackConfig,
  updateWechatAccount,
  uploadWechatFollowQr,
  uploadWechatMiniProgram,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAccount,
  WechatCallbackConfig,
  WechatMiniProgramStatus,
  WechatMiniProgramUploadResult,
} from "../../types";

const { Title, Text } = Typography;

type AccountForm = {
  name: string;
  app_id: string;
  app_secret?: string;
  account_type: string;
  original_id?: string;
  mini_private_key_path?: string;
  follow_qr_url?: string;
  subscribe_reply?: string;
  subscribe_image_url?: string;
  enabled?: boolean;
};

export function WechatAccountsPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<WechatAccount | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm<AccountForm>();
  const [callbackAccount, setCallbackAccount] = useState<WechatAccount | null>(null);
  const [callbackConfig, setCallbackConfig] = useState<WechatCallbackConfig | null>(null);
  const [callbackLoading, setCallbackLoading] = useState(false);
  const [callbackForm] = Form.useForm<{ token: string; enabled: boolean }>();
  const [codeAccount, setCodeAccount] = useState<WechatAccount | null>(null);
  const [codeStatus, setCodeStatus] = useState<WechatMiniProgramStatus | null>(null);
  const [codeLoading, setCodeLoading] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadJob, setUploadJob] = useState<{ job_id: string; status: string } | null>(null);
  const [uploadResult, setUploadResult] = useState<WechatMiniProgramUploadResult | null>(null);
  const [codeForm] = Form.useForm<{ version: string; desc: string; robot: number }>();

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatAccounts({ include_mini: true });
      setAccounts(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ account_type: "service" });
    setOpen(true);
  };

  const openEdit = (record: WechatAccount) => {
    setEditing(record);
    form.resetFields();
    form.setFieldsValue({
      name: record.name,
      app_id: record.app_id,
      app_secret: "",
      account_type: record.account_type,
      original_id: record.original_id,
      mini_private_key_path: record.mini_private_key_path,
      follow_qr_url: record.follow_qr_url,
      subscribe_reply: record.subscribe_reply,
      subscribe_image_url: record.subscribe_image_url,
      enabled: record.enabled,
    });
    setOpen(true);
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      if (editing) {
        await updateWechatAccount(editing.id, {
          name: values.name,
          app_secret: values.app_secret || undefined,
          account_type: values.account_type,
          original_id: values.original_id,
          mini_private_key_path: values.mini_private_key_path,
          follow_qr_url: values.follow_qr_url,
          subscribe_reply: values.subscribe_reply,
          subscribe_image_url: values.subscribe_image_url,
          enabled: values.enabled,
        });
        message.success("账号已更新");
      } else {
        await createWechatAccount({
          name: values.name,
          app_id: values.app_id,
          app_secret: values.app_secret || "",
          account_type: values.account_type || "service",
          original_id: values.original_id,
          mini_private_key_path: values.mini_private_key_path,
          follow_qr_url: values.follow_qr_url,
          subscribe_reply: values.subscribe_reply,
          subscribe_image_url: values.subscribe_image_url,
        });
        message.success("账号已添加");
      }
      setOpen(false);
      setEditing(null);
      form.resetFields();
      await load();
    } finally {
      setSaving(false);
    }
  };

  const handleQrUpload = async (file: File) => {
    if (!editing) {
      message.warning("请先保存账号后再上传二维码");
      return;
    }
    const result = await uploadWechatFollowQr(editing.id, file);
    form.setFieldValue("follow_qr_url", result.url);
    message.success("二维码已上传");
  };

  const handleTest = async (id: number) => {
    await testWechatAccount(id);
    message.success("Token 获取成功");
    await load();
  };

  const openCallback = async (record: WechatAccount) => {
    setCallbackAccount(record);
    setCallbackLoading(true);
    try {
      const config = await fetchWechatCallbackConfig(record.id);
      setCallbackConfig(config);
      callbackForm.setFieldsValue({ token: config.token, enabled: config.enabled });
    } finally {
      setCallbackLoading(false);
    }
  };

  const saveCallback = async () => {
    if (!callbackAccount) return;
    const values = await callbackForm.validateFields();
    setCallbackLoading(true);
    try {
      const config = await saveWechatCallbackConfig(callbackAccount.id, values);
      setCallbackConfig(config);
      message.success("回调配置已保存");
    } finally {
      setCallbackLoading(false);
    }
  };

  const randomToken = () => {
    const chars = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let token = "";
    const values = new Uint32Array(24);
    crypto.getRandomValues(values);
    values.forEach((value) => { token += chars[value % chars.length]; });
    callbackForm.setFieldsValue({ token });
  };

  const callbackUrl = callbackConfig ? `${window.location.origin}${callbackConfig.callback_path}` : "";

  const openCode = async (record: WechatAccount) => {
    setCodeAccount(record);
    setCodeStatus(null);
    setUploadResult(null);
    setCodeLoading(true);
    try {
      const status = await fetchWechatMiniProgramStatus(record.id);
      setCodeStatus(status);
      codeForm.setFieldsValue({ version: status.version || "0.1.0", desc: "", robot: 1 });
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载小程序信息失败");
    } finally {
      setCodeLoading(false);
    }
  };

  const handlePreview = async () => {
    if (!codeAccount) return;
    let values: { version: string };
    try {
      values = await codeForm.validateFields(["version"]);
    } catch {
      return;
    }
    setPreviewLoading(true);
    try {
      const preview = await previewWechatMiniProgram(codeAccount.id, values.version);
      setCodeStatus((current) => (current ? { ...current, latest_preview: preview } : current));
      message.success("预览二维码已生成");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生成预览二维码失败");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!codeAccount) return;
    let values: { version: string; desc: string; robot: number };
    try {
      values = await codeForm.validateFields();
    } catch {
      return;
    }
    setUploadLoading(true);
    setUploadResult(null);
    setUploadJob(null);
    try {
      const job = await uploadWechatMiniProgram(codeAccount.id, values);
      setUploadJob({ job_id: job.job_id, status: "running" });
      const deadline = Date.now() + 600000;
      let result: WechatMiniProgramUploadResult & { job_id: string; status: string; error?: string } = {
        job_id: job.job_id,
        status: "running",
        version: "",
        output: "",
        uploaded_at: "",
      };
      while (Date.now() < deadline) {
        result = await fetchWechatMiniProgramJob(codeAccount.id, job.job_id);
        if (result.status !== "running") break;
        await new Promise((resolve) => setTimeout(resolve, 2000));
      }
      if (result.status === "success") {
        setUploadResult({
          version: result.version,
          output: result.output,
          uploaded_at: result.uploaded_at,
        });
        message.success(`代码 ${result.version} 上传成功`);
      } else {
        message.error(result.error || "上传失败");
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "上传代码失败");
    } finally {
      setUploadLoading(false);
      setUploadJob(null);
    }
  };

  const handleDelete = (record: WechatAccount) => {
    Modal.confirm({
      title: "禁用账号",
      content: `确认禁用 ${record.name || record.app_id}？禁用后不能再使用该账号。`,
      onOk: async () => {
        await deleteWechatAccount(record.id);
        message.success("已禁用");
        await load();
      },
    });
  };

  return (
    <Card
      title={<Title level={4} style={{ margin: 0 }}>账号管理</Title>}
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>添加账号</Button>
        </Space>
      }
    >
      <Table<WechatAccount>
        rowKey="id"
        loading={loading}
        dataSource={accounts}
        pagination={false}
        columns={[
          { title: "名称", dataIndex: "name", render: (value: string, row) => value || row.app_id },
          { title: "AppID", dataIndex: "app_id" },
          {
            title: "类型",
            dataIndex: "account_type",
            render: (value: string) =>
              value === "mini" ? <Tag color="blue">小程序</Tag> : value === "subscription" ? "订阅号" : "服务号",
          },
          {
            title: "状态",
            dataIndex: "enabled",
            render: (value: boolean, row) =>
              !value ? <Tag>已禁用</Tag> : row.last_error ? <Tag color="red">异常</Tag> : <Tag color="green">正常</Tag>,
          },
          {
            title: "最近检查",
            dataIndex: "last_checked_at",
            render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
          },
          {
            title: "错误",
            dataIndex: "last_error",
            render: (value: string) => (value ? <Text type="danger">{value}</Text> : "-"),
          },
          {
            title: "操作",
            key: "actions",
            render: (_, row) => (
              <Space>
                <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)}>编辑</Button>
                <Button size="small" onClick={() => void handleTest(row.id)}>测试</Button>
                {row.account_type === "mini" ? (
                  <Button size="small" icon={<CodeOutlined />} onClick={() => void openCode(row)}>代码</Button>
                ) : (
                  <Button size="small" icon={<SettingOutlined />} onClick={() => void openCallback(row)}>回调</Button>
                )}
                <Button size="small" danger onClick={() => handleDelete(row)}>禁用</Button>
              </Space>
            ),
          },
        ]}
      />
      <Modal
        title={`消息回调 · ${callbackAccount?.name || callbackAccount?.app_id || ""}`}
        open={Boolean(callbackAccount)}
        onOk={() => void saveCallback()}
        confirmLoading={callbackLoading}
        onCancel={() => { setCallbackAccount(null); setCallbackConfig(null); }}
        width={640}
      >
        <Form form={callbackForm} layout="vertical">
          <Form.Item label="服务器地址（URL）" tooltip="在微信公众平台「开发 - 基本配置 - 服务器配置」中填写">
            <Space.Compact style={{ width: "100%" }}>
              <Input readOnly value={callbackUrl} placeholder="保存后生成" />
              <Button icon={<CopyOutlined />} disabled={!callbackUrl} onClick={() => { void navigator.clipboard.writeText(callbackUrl); message.success("已复制"); }}>复制</Button>
            </Space.Compact>
          </Form.Item>
          <Form.Item name="token" label="Token" rules={[{ required: true, message: "请填写 Token" }]} extra="需与微信公众平台服务器配置中的 Token 完全一致">
            <Input addonAfter={<Button size="small" type="link" onClick={randomToken}>随机生成</Button>} />
          </Form.Item>
          <Form.Item name="enabled" label="启用回调" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            消息回调用于接收粉丝文本消息与关注事件。微信要求服务器在 5 秒内响应。未命中关键词时默认只记录；可在账号编辑里配置「关注后自动回复」。
          </Typography.Paragraph>
        </Form>
      </Modal>
      <Modal
        title={editing ? "编辑账号" : "添加账号"}
        open={open}
        onOk={() => void handleSave()}
        confirmLoading={saving}
        onCancel={() => { setOpen(false); setEditing(null); }}
        destroyOnClose
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称"><Input placeholder="例如：主服务号" /></Form.Item>
          <Form.Item name="app_id" label="AppID" rules={editing ? [] : [{ required: true, message: "请填写 AppID" }]} extra={editing ? "AppID 绑定后不可修改" : undefined}>
            <Input disabled={Boolean(editing)} />
          </Form.Item>
          <Form.Item
            name="app_secret"
            label="AppSecret"
            rules={editing ? [] : [{ required: true, message: "请填写 AppSecret" }]}
            extra={editing ? "留空表示不修改；填写后将清除缓存并重新获取 access_token" : undefined}
          >
            <Input.Password placeholder={editing ? "留空保持不变" : undefined} />
          </Form.Item>
          <Form.Item name="account_type" label="账号类型" extra="小程序账号用于小程序登录、订阅消息与广告解锁">
            <Select options={[{ value: "service", label: "服务号" }, { value: "subscription", label: "订阅号" }, { value: "mini", label: "小程序" }]} />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.account_type !== cur.account_type}>
            {({ getFieldValue }) =>
              getFieldValue("account_type") === "mini" ? (
                <Form.Item
                  name="mini_private_key_path"
                  label="代码上传密钥路径"
                  extra="留空使用服务器默认 /opt/xhs/secrets/miniprogram/private.key"
                >
                  <Input placeholder="/opt/xhs/secrets/miniprogram/private.key" />
                </Form.Item>
              ) : (
                <>
                  <Form.Item name="original_id" label="原始 ID"><Input placeholder="可选" /></Form.Item>
                  <Form.Item
                    label="关注二维码"
                    extra="未认证订阅号无法生成带参二维码时，小程序会展示这张静态码引导关注；可直接粘贴图片地址或上传图片"
                  >
                    <Space direction="vertical" style={{ width: "100%" }}>
                      <Form.Item name="follow_qr_url" noStyle>
                        <Input placeholder="https://..." />
                      </Form.Item>
                      <Space>
                        <Upload
                          accept="image/*"
                          showUploadList={false}
                          customRequest={(options) => { void handleQrUpload(options.file as File); }}
                        >
                          <Button icon={<UploadOutlined />} disabled={!editing}>上传图片</Button>
                        </Upload>
                  <Form.Item noStyle shouldUpdate={(prev, cur) => prev.follow_qr_url !== cur.follow_qr_url}>
                    {({ getFieldValue }) => {
                      const url = getFieldValue("follow_qr_url");
                      return url ? <Image src={url} width={88} height={88} style={{ objectFit: "contain" }} /> : null;
                    }}
                  </Form.Item>
                      </Space>
                    </Space>
                  </Form.Item>
                  <Form.Item
                    name="subscribe_reply"
                    label="关注后自动回复"
                    extra="新粉丝关注时自动回复的文本；扫码渠道码已有独立关注回复时优先用渠道码文案。留空则关注时不回文本。"
                  >
                    <Input.TextArea rows={3} maxLength={500} showCount placeholder="例如：欢迎关注！发送「目录」查看内容" />
                  </Form.Item>
                  <Form.Item
                    name="subscribe_image_url"
                    label="关注后自动回复图片"
                    extra="可选。关注后额外通过客服消息发送的图片地址（png/jpg，建议 1MB 内）。留空则不发图。"
                  >
                    <Input placeholder="https://..." />
                  </Form.Item>
                </>
              )
            }
          </Form.Item>
          {editing ? (
            <Form.Item name="enabled" label="启用" valuePropName="checked" extra="禁用后该账号不再可用；重新启用无需重新填写密钥">
              <Switch />
            </Form.Item>
          ) : null}
        </Form>
      </Modal>
      <Modal
        title={`小程序代码管理 · ${codeAccount?.name || codeAccount?.app_id || ""}`}
        open={Boolean(codeAccount)}
        onCancel={() => { setCodeAccount(null); setCodeStatus(null); setUploadResult(null); }}
        footer={null}
        width={760}
        destroyOnClose
      >
        {codeLoading ? (
          <div style={{ textAlign: "center", padding: 32 }}><Spin /></div>
        ) : codeStatus ? (
          <Space direction="vertical" size={14} style={{ width: "100%" }}>
            <Descriptions size="small" column={2}>
              <Descriptions.Item label="项目目录" span={2}>{codeStatus.project_root}</Descriptions.Item>
              <Descriptions.Item label="上传密钥">
                {codeStatus.configured ? <Tag color="green">已配置</Tag> : <Tag color="red">未配置</Tag>}
              </Descriptions.Item>
              <Descriptions.Item label="Node.js">
                {codeStatus.node_available ? <Tag color="green">可用</Tag> : <Tag color="red">未安装</Tag>}
              </Descriptions.Item>
              <Descriptions.Item label="密钥路径" span={2}>{codeStatus.key_path}</Descriptions.Item>
            </Descriptions>
            {!codeStatus.configured || !codeStatus.node_available ? (
              <Alert
                type="warning"
                showIcon
                message="暂时无法上传或生成预览"
                description="请先在小程序账号里填写正确的上传密钥路径，并确认服务器已安装 Node.js。"
              />
            ) : null}
            <Form form={codeForm} layout="vertical">
              <Space align="start" wrap>
                <Form.Item name="version" label="代码版本" rules={[{ required: true, message: "请填写版本号" }]}>
                  <Input style={{ width: 160 }} placeholder="例如 0.1.4" />
                </Form.Item>
                <Form.Item name="robot" label="发布机器人">
                  <InputNumber min={1} max={30} style={{ width: 120 }} />
                </Form.Item>
                <Form.Item name="desc" label="版本说明" style={{ minWidth: 280 }}>
                  <Input placeholder="选填，例如：新增用户中心" />
                </Form.Item>
              </Space>
              <Space>
                <Button
                  icon={<QrcodeOutlined />}
                  loading={previewLoading}
                  disabled={!codeStatus.configured || !codeStatus.node_available}
                  onClick={() => void handlePreview()}
                >
                  生成预览二维码
                </Button>
                <Button
                  type="primary"
                  icon={<CloudUploadOutlined />}
                  loading={uploadLoading}
                  disabled={!codeStatus.configured || !codeStatus.node_available}
                  onClick={() => void handleUpload()}
                >
                  上传代码
                </Button>
                {uploadJob ? <Text type="secondary">上传任务 {uploadJob.job_id.slice(0, 8)}…</Text> : null}
              </Space>
            </Form>
            {codeStatus.latest_preview ? (
              <Card size="small" title="最新预览二维码">
                <Space align="start" size={16}>
                  <Image src={codeStatus.latest_preview.data_url} width={220} alt="小程序预览二维码" />
                  <Space direction="vertical" size={4}>
                    <Text>版本：{codeStatus.latest_preview.version || "未知"}</Text>
                    <Text type="secondary">生成时间：{formatDateTime(codeStatus.latest_preview.created_at)}</Text>
                    <Text type="secondary">用微信扫码体验对应版本</Text>
                  </Space>
                </Space>
              </Card>
            ) : null}
            {uploadResult ? (
              <Alert
                type="success"
                showIcon
                message={`代码 ${uploadResult.version} 上传成功`}
                description={<pre style={{ margin: 0, whiteSpace: "pre-wrap" }}>{uploadResult.output}</pre>}
              />
            ) : null}
          </Space>
        ) : (
          <Alert type="error" showIcon message="加载小程序信息失败" />
        )}
      </Modal>
    </Card>
  );
}
