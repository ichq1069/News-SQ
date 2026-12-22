import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, Form, Input, Modal, Popconfirm, Select, Space, Table, Tag, Typography, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import { CloudUploadOutlined, DatabaseOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";

import { fetchQtbStbStorageGroups } from "../../lib/api";
import type { QtbStbStorageGroup } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import { stbDelete, stbErrorMessage, stbGet, stbPatch, stbPost, stbPut } from "../../lib/stb-api";

const { Text } = Typography;

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

type StorageSource = {
  id: string;
  name: string;
  type: string;
  enabled?: boolean;
  b2?: {
    endpoint?: string;
    region?: string;
    keyID?: string;
    applicationKey?: string;
    bucket?: string;
    publicBase?: string;
    cdnProvider?: string;
    cdnBases?: Record<string, string>;
  };
};

type StorageConfig = {
  defaultSourceId?: string;
  sources?: StorageSource[];
};

const B2_FORM_DEFAULTS = {
  endpoint: "https://s3.us-west-004.backblazeb2.com",
  region: "us-west-004",
};

const B2_CDN_PROVIDERS = [
  { value: "gcore", label: "Gcore" },
  { value: "cf", label: "Cloudflare (CF)" },
  { value: "custom", label: "自定义" },
];

function b2CdnBase(provider: string, bucket: string) {
  const name = (bucket || "").trim();
  if (!name) return "";
  if (provider === "gcore") return "https://b2.gcore.dhso.top/file/" + name;
  if (provider === "cf") return "https://xhs-b2.wo58.cn/file/" + name;
  return "";
}

function inferB2Provider(source: StorageSource) {
  const bucket = (source.b2?.bucket || "").trim();
  const base = (source.b2?.publicBase || "").trim().replace(/\/+$/, "");
  if (source.b2?.cdnProvider) return source.b2.cdnProvider;
  if (bucket && base === b2CdnBase("gcore", bucket)) return "gcore";
  if (bucket && base === b2CdnBase("cf", bucket)) return "cf";
  return "custom";
}

function makeSourceId() {
  return `src_b2_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

export function StbStoragePage() {
  const [items, setItems] = useState<QtbStbStorageGroup[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [storage, setStorage] = useState<StorageConfig>({});
  const [storageLoading, setStorageLoading] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<StorageSource | null>(null);
  const [saving, setSaving] = useState(false);
  const [testingId, setTestingId] = useState("");
  const [toolLoading, setToolLoading] = useState("");
  const [form] = Form.useForm();
  const cdnProviderWatch = Form.useWatch("cdnProvider", form);
  const bucketWatch = Form.useWatch("bucket", form);

  const loadGroups = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchQtbStbStorageGroups();
      setItems(data.items || []);
      setError("");
    } catch {
      setError("读取存储组失败，请确认 STB MongoDB 可达");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadStorage = useCallback(async () => {
    setStorageLoading(true);
    try {
      const data = await stbPost<{ storage?: StorageConfig }>("/admin/config");
      setStorage(data.storage || {});
    } catch (err) {
      message.error(stbErrorMessage(err, "读取存储源配置失败"));
    } finally {
      setStorageLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadGroups();
    void loadStorage();
  }, [loadGroups, loadStorage]);

  const openCreate = () => {
    setEditing(null);
    form.setFieldsValue({ name: "", ...B2_FORM_DEFAULTS, keyID: "", applicationKey: "", bucket: "", cdnProvider: "gcore", publicBase: "" });
    setEditorOpen(true);
  };

  const openEdit = (source: StorageSource) => {
    setEditing(source);
    form.setFieldsValue({
      name: source.name || "",
      endpoint: source.b2?.endpoint || B2_FORM_DEFAULTS.endpoint,
      region: source.b2?.region || B2_FORM_DEFAULTS.region,
      keyID: source.b2?.keyID || "",
      applicationKey: source.b2?.applicationKey || "",
      bucket: source.b2?.bucket || "",
      cdnProvider: inferB2Provider(source),
      publicBase: source.b2?.publicBase || "",
    });
    setEditorOpen(true);
  };

  const persist = async (next: StorageConfig) => {
    setSaving(true);
    try {
      const saved = await stbPut<{ switchedImages?: number }>("/admin/config", { storage: next });
      message.success(saved.switchedImages ? "存储配置已保存，已同步切换 " + saved.switchedImages + " 条图片链接" : "存储配置已保存");
      setEditorOpen(false);
      await loadStorage();
    } catch (err) {
      message.error(stbErrorMessage(err, "保存存储配置失败"));
    } finally {
      setSaving(false);
    }
  };

  const runB2Tool = async (action: "test-native" | "create-key" | "set-public") => {
    const values = form.getFieldsValue();
    const bucket = (values.bucket || "").trim();
    const masterKeyId = (values.masterKeyId || "").trim();
    const masterKey = (values.masterKey || "").trim();
    if (!bucket) {
      message.warning("请先填写桶名");
      return;
    }
    if (!masterKeyId || !masterKey) {
      message.warning("请填写主密钥 keyID 与 applicationKey（主密钥仅本次请求使用，不保存）");
      return;
    }
    setToolLoading(action);
    try {
      const data = await stbPost<{ success?: boolean; message?: string; key?: { keyID: string; applicationKey: string } }>(
        "/admin/storage/b2/tools",
        { action, masterKeyId, masterKey, bucket, keyName: "qtb-s3" },
      );
      if (action === "create-key" && data.key) {
        form.setFieldsValue({ keyID: data.key.keyID, applicationKey: data.key.applicationKey });
        message.success("桶级密钥已创建并填充到表单（applicationKey 仅此次可见，请立即保存）");
      } else {
        message.success(data.message || "操作成功");
      }
    } catch (err) {
      message.error(stbErrorMessage(err, "B2 工具调用失败"));
    } finally {
      setToolLoading("");
    }
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    const bucket = (values.bucket || "").trim();
    const provider = values.cdnProvider || "gcore";
    const cdnBases: Record<string, string> = {};
    let publicBase = "";
    if (provider === "custom") {
      publicBase = (values.publicBase || "").trim().replace(/\/+$/, "");
      if (editing?.b2?.cdnBases) Object.assign(cdnBases, editing.b2.cdnBases);
    } else {
      cdnBases.gcore = b2CdnBase("gcore", bucket);
      cdnBases.cf = b2CdnBase("cf", bucket);
      publicBase = cdnBases[provider] || "";
    }
    const b2Cfg = {
      endpoint: (values.endpoint || B2_FORM_DEFAULTS.endpoint).trim(),
      region: (values.region || B2_FORM_DEFAULTS.region).trim(),
      keyID: (values.keyID || "").trim(),
      applicationKey: (values.applicationKey || "").trim(),
      bucket,
      publicBase,
      cdnProvider: provider,
      cdnBases,
    };
    if (!/^https?:\/\//.test(b2Cfg.publicBase)) {
      message.error("公开访问域名需以 http(s):// 开头");
      return;
    }
    const sources = [...(storage.sources || [])];
    if (editing) {
      const idx = sources.findIndex((s) => s.id === editing.id);
      if (idx >= 0) {
        sources[idx] = { ...sources[idx], name: values.name.trim(), b2: b2Cfg };
      }
    } else {
      sources.push({ id: makeSourceId(), name: values.name.trim(), type: "b2", enabled: true, b2: b2Cfg });
    }
    await persist({ ...storage, sources });
  };

  const toggleEnabled = async (source: StorageSource) => {
    const sources = (storage.sources || []).map((s) =>
      s.id === source.id ? { ...s, enabled: !s.enabled } : s
    );
    await persist({ ...storage, sources });
  };

  const removeSource = async (source: StorageSource) => {
    const sources = (storage.sources || []).filter((s) => s.id !== source.id);
    const next = { ...storage, sources };
    if (next.defaultSourceId === source.id) {
      next.defaultSourceId = sources.find((s) => s.enabled && s.type !== "notion")?.id;
    }
    await persist(next);
  };

  const setDefault = async (source: StorageSource) => {
    try {
      await stbPatch("/admin/config/default-source", { sourceId: source.id });
      message.success(`默认存储源已切换为「${source.name}」`);
      await loadStorage();
    } catch (err) {
      message.error(stbErrorMessage(err, "切换默认存储源失败"));
    }
  };

  const testSource = async (source: StorageSource) => {
    setTestingId(source.id);
    try {
      const data = await stbPost<{ message?: string }>("/admin/storage/test", { source });
      message.success(data.message || "连接正常");
    } catch (err) {
      message.error(stbErrorMessage(err, "连接测试失败"));
    } finally {
      setTestingId("");
    }
  };

  const sourceColumns: ColumnsType<StorageSource> = [
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string, record) => (
        <Space>
          <Text strong>{value || "(未命名)"}</Text>
          {storage.defaultSourceId === record.id && <Tag color="blue">默认</Tag>}
        </Space>
      ),
    },
    { title: "类型", dataIndex: "type", width: 90, render: (value: string) => <Tag>{value}</Tag> },
    {
      title: "桶 / 域名",
      width: 280,
      render: (_: unknown, record) => {
        if (record.type !== "b2") return <Text type="secondary">-</Text>;
        return (
          <Space direction="vertical" size={0}>
            <Text style={{ fontSize: 12 }}>{record.b2?.bucket || "-"}</Text>
            <Space size={4}>
              <Text type="secondary" style={{ fontSize: 12 }}>{record.b2?.publicBase || "-"}</Text>
              {record.b2?.cdnProvider && record.b2.cdnProvider !== "custom" && (
                <Tag color={record.b2.cdnProvider === "cf" ? "orange" : "purple"}>
                  {record.b2.cdnProvider === "cf" ? "CF" : "Gcore"}
                </Tag>
              )}
            </Space>
          </Space>
        );
      },
    },
    {
      title: "状态",
      dataIndex: "enabled",
      width: 90,
      render: (value: boolean) => (
        <Tag color={value ? "green" : "default"}>{value ? "已启用" : "停用"}</Tag>
      ),
    },
    {
      title: "操作",
      width: 300,
      render: (_: unknown, record) => (
        <Space size={4} wrap>
          <Button size="small" loading={testingId === record.id} onClick={() => void testSource(record)}>测试</Button>
          <Button size="small" onClick={() => void toggleEnabled(record)}>{record.enabled ? "停用" : "启用"}</Button>
          <Button
            size="small"
            disabled={storage.defaultSourceId === record.id || record.type === "notion"}
            onClick={() => void setDefault(record)}
          >
            设默认
          </Button>
          <Button size="small" disabled={record.type !== "b2"} onClick={() => openEdit(record)}>编辑</Button>
          <Popconfirm title="删除后不可恢复，确认删除？" onConfirm={() => void removeSource(record)}>
            <Button size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const groupColumns: ColumnsType<QtbStbStorageGroup> = [
    { title: "名称", dataIndex: "name", render: (value: string) => <Text strong>{value || "(未命名)"}</Text> },
    {
      title: "启用",
      dataIndex: "enabled",
      width: 100,
      render: (value: boolean) => (
        <Tag color={value ? "green" : "default"}>{value ? "已启用" : "停用"}</Tag>
      ),
    },
    { title: "存储源 ID", dataIndex: "storageSourceId", render: (value: string) => value || "-" },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value: string | null) => formatTime(value) },
    { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value: string | null) => formatTime(value) },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title={
          <Space>
            <CloudUploadOutlined />
            <span>存储源</span>
            <Text type="secondary" style={{ fontSize: 12 }}>
              共 {(storage.sources || []).length} 个
            </Text>
          </Space>
        }
        extra={
          <Space>
            <Button size="small" type="primary" icon={<PlusOutlined />} onClick={openCreate}>新增 B2 源</Button>
            <ReloadOutlined style={{ cursor: "pointer" }} onClick={() => void loadStorage()} />
          </Space>
        }
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="B2 源支持在 Gcore / Cloudflare 之间切换 CDN 线路；切换并保存后会同步改写现有图片 URL，上传走 S3 兼容 API。"
        />
        <Table<StorageSource>
          rowKey="id"
          size="middle"
          loading={storageLoading}
          columns={sourceColumns}
          dataSource={storage.sources || []}
          pagination={false}
        />
      </Card>

      <Card
        title={
          <Space>
            <DatabaseOutlined />
            <span>STB 存储组</span>
            <Text type="secondary" style={{ fontSize: 12 }}>
              共 {items.length} 个
            </Text>
          </Space>
        }
        extra={<ReloadOutlined style={{ cursor: "pointer" }} onClick={() => void loadGroups()} />}
      >
        {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}
        <Table<QtbStbStorageGroup>
          rowKey="_id"
          size="middle"
          loading={loading}
          columns={groupColumns}
          dataSource={items}
          pagination={false}
        />
      </Card>

      <Modal
        title={editing ? "编辑 B2 存储源" : "新增 B2 存储源"}
        open={editorOpen}
        confirmLoading={saving}
        onOk={() => void handleSave()}
        onCancel={() => setEditorOpen(false)}
        destroyOnHidden
        width={560}
      >
        <Form form={form} layout="vertical" style={{ marginTop: 12 }}>
          <Form.Item name="name" label="源名称" rules={[{ required: true, message: "请输入源名称" }]}>
            <Input placeholder="B2 图床" />
          </Form.Item>
          <Form.Item name="endpoint" label="S3 端点" rules={[{ required: true, message: "请输入 S3 端点" }]}>
            <Input placeholder={B2_FORM_DEFAULTS.endpoint} />
          </Form.Item>
          <Form.Item name="region" label="区域" rules={[{ required: true, message: "请输入区域" }]}>
            <Input placeholder={B2_FORM_DEFAULTS.region} />
          </Form.Item>
          <Form.Item name="keyID" label="keyID（applicationKeyId）" rules={[{ required: true, message: "请输入 keyID" }]}>
            <Input placeholder="0046..." autoComplete="off" />
          </Form.Item>
          <Form.Item name="applicationKey" label="applicationKey" rules={[{ required: true, message: "请输入 applicationKey" }]}>
            <Input.Password placeholder="K004..." autoComplete="new-password" />
          </Form.Item>
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
            message="B2 工具（可选）：网页复制的 keyID 格式与真实值差一位且主密钥不支持 S3 接口。填入主密钥可一键创建可用的桶级密钥或设置桶公开，主密钥不会保存。"
          />
          <Form.Item name="masterKeyId" label="主密钥 keyID（仅工具用，不保存）">
            <Input placeholder="主密钥 keyID" autoComplete="off" />
          </Form.Item>
          <Form.Item name="masterKey" label="主密钥 applicationKey（仅工具用，不保存）">
            <Input.Password placeholder="0046..." autoComplete="new-password" />
          </Form.Item>
          <Form.Item label="B2 管理操作">
            <Space wrap>
              <Button size="small" loading={toolLoading === "test-native"} onClick={() => void runB2Tool("test-native")}>
                测试主密钥授权
              </Button>
              <Button size="small" loading={toolLoading === "create-key"} onClick={() => void runB2Tool("create-key")}>
                创建桶级密钥并填充
              </Button>
              <Button size="small" loading={toolLoading === "set-public"} onClick={() => void runB2Tool("set-public")}>
                设桶为公开读
              </Button>
            </Space>
          </Form.Item>
          <Form.Item name="bucket" label="桶名" rules={[{ required: true, message: "请输入桶名" }]}>
            <Input placeholder="xhs-down" />
          </Form.Item>
          <Form.Item name="cdnProvider" label="CDN 线路" rules={[{ required: true, message: "请选择 CDN 线路" }]}>
            <Select options={B2_CDN_PROVIDERS} />
          </Form.Item>
          {cdnProviderWatch && cdnProviderWatch !== "custom" ? (
            <Form.Item label="公开访问域名（自动生成）">
              <Input value={b2CdnBase(cdnProviderWatch, bucketWatch || "")} readOnly />
            </Form.Item>
          ) : (
            <Form.Item
              name="publicBase"
              label="公开访问域名（自定义）"
              rules={[{ required: true, message: "请输入公开访问域名" }]}
            >
              <Input placeholder="https://xhs-b2.wo58.cn/file/桶名" />
            </Form.Item>
          )}
        </Form>
      </Modal>
    </Space>
  );
}
