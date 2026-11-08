import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Empty,
  Image,
  Input,
  message,
  Modal,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Spin,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  ApiOutlined,
  CopyOutlined,
  DeleteOutlined,
  ExperimentOutlined,
  KeyOutlined,
  PlusOutlined,
  ReloadOutlined,
  SyncOutlined,
} from "@ant-design/icons";
import axios from "axios";

import {
  createPublicApiKey,
  deletePublicApiKey,
  fetchPublicApiKeys,
  fetchPublicRandomImageAlbums,
  fetchPublicRandomImageConfig,
  testPublicRandomImage,
  updatePublicApiKey,
  updatePublicRandomImageConfig,
} from "../../lib/api";
import type {
  PublicApiKeyRecord,
  PublicRandomImageConfig,
  PublicRandomImageField,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text, Paragraph } = Typography;

const errorText = (caught: unknown) => {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return "请求失败，请稍后重试";
};

const mergeFields = (
  options: Record<string, string>,
  current: PublicRandomImageField[]
): PublicRandomImageField[] => {
  const map = new Map(current.map((field) => [field.source, field]));
  return Object.keys(options).map((source) => {
    const found = map.get(source);
    return found
      ? { ...found }
      : { source, target: source, enabled: false };
  });
};

export function RandomImagePage() {
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [enabled, setEnabled] = useState(true);
  const [albumId, setAlbumId] = useState("");
  const [defaultFormat, setDefaultFormat] = useState<"json" | "image">("json");
  const [fields, setFields] = useState<PublicRandomImageField[]>([]);
  const [fieldOptions, setFieldOptions] = useState<Record<string, string>>({});
  const [albums, setAlbums] = useState<Array<{ id: string; name: string }>>([]);
  const [albumLoading, setAlbumLoading] = useState(false);

  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    payload: Record<string, unknown>;
    image: string;
    thumb: string;
  } | null>(null);

  const [keys, setKeys] = useState<PublicApiKeyRecord[]>([]);
  const [keyLoading, setKeyLoading] = useState(false);
  const [keyModalOpen, setKeyModalOpen] = useState(false);
  const [newKeyName, setNewKeyName] = useState("");
  const [newKeyNote, setNewKeyNote] = useState("");
  const [creatingKey, setCreatingKey] = useState(false);
  const [createdKey, setCreatedKey] = useState<PublicApiKeyRecord | null>(null);
  const [actingKeyId, setActingKeyId] = useState<number | null>(null);

  const endpoint = `${window.location.origin}/api/public/random-image`;

  const applyConfig = useCallback((data: PublicRandomImageConfig) => {
    setEnabled(Boolean(data.enabled));
    setAlbumId(data.album_id || "");
    setDefaultFormat(data.default_format === "image" ? "image" : "json");
    const options = data.field_options || {};
    setFieldOptions(options);
    setFields(mergeFields(options, data.fields || []));
  }, []);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchPublicRandomImageConfig();
      applyConfig(data);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setLoading(false);
    }
  }, [applyConfig]);

  const loadAlbums = useCallback(async () => {
    setAlbumLoading(true);
    try {
      const data = await fetchPublicRandomImageAlbums();
      setAlbums(data.items || []);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setAlbumLoading(false);
    }
  }, []);

  const loadKeys = useCallback(async () => {
    setKeyLoading(true);
    try {
      const data = await fetchPublicApiKeys();
      setKeys(data.items || []);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setKeyLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadConfig();
    void loadAlbums();
    void loadKeys();
  }, [loadConfig, loadAlbums, loadKeys]);

  const albumOptions = useMemo(
    () =>
      albums.map((item) => ({
        value: item.id,
        label: item.name || item.id,
      })),
    [albums]
  );

  const selectedAlbumName = useMemo(
    () => albums.find((item) => item.id === albumId)?.name || "",
    [albums, albumId]
  );

  const patchField = (source: string, patch: Partial<PublicRandomImageField>) => {
    setFields((current) =>
      current.map((field) => (field.source === source ? { ...field, ...patch } : field))
    );
  };

  const saveConfig = async () => {
    setSaving(true);
    try {
      const data = await updatePublicRandomImageConfig({
        enabled,
        album_id: albumId,
        album_name: selectedAlbumName,
        default_format: defaultFormat,
        fields,
      });
      applyConfig(data);
      message.success("接口配置已保存");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setSaving(false);
    }
  };

  const runTest = async () => {
    if (!albumId) {
      message.warning("请先选择相册");
      return;
    }
    setTesting(true);
    try {
      const data = await testPublicRandomImage({ album_id: albumId, fields });
      setTestResult(data);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setTesting(false);
    }
  };

  const copyText = async (value: string, tip = "已复制") => {
    try {
      await navigator.clipboard.writeText(value);
      message.success(tip);
    } catch {
      message.error("复制失败，请手动选择文本");
    }
  };

  const createKey = async () => {
    setCreatingKey(true);
    try {
      const row = await createPublicApiKey({ name: newKeyName, note: newKeyNote });
      setCreatedKey(row);
      setKeyModalOpen(false);
      setNewKeyName("");
      setNewKeyNote("");
      await loadKeys();
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setCreatingKey(false);
    }
  };

  const patchKey = async (
    row: PublicApiKeyRecord,
    payload: { enabled?: boolean; rotate?: boolean }
  ) => {
    setActingKeyId(row.id);
    try {
      const updated = await updatePublicApiKey(row.id, payload);
      if (payload.rotate) {
        setCreatedKey(updated);
      }
      await loadKeys();
      message.success(payload.rotate ? "已轮换 Key" : "已更新");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setActingKeyId(null);
    }
  };

  const removeKey = async (row: PublicApiKeyRecord) => {
    setActingKeyId(row.id);
    try {
      await deletePublicApiKey(row.id);
      await loadKeys();
      message.success("已删除");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setActingKeyId(null);
    }
  };

  const keyColumns: ColumnsType<PublicApiKeyRecord> = [
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value || "未命名"}</Text>
          {row.note ? <Text type="secondary" style={{ fontSize: 12 }}>{row.note}</Text> : null}
        </Space>
      ),
    },
    {
      title: "Key",
      dataIndex: "masked",
      width: 240,
      render: (value: string, row) => (
        <Space size={6}>
          <Text code>{value}</Text>
          <Button
            size="small"
            type="text"
            icon={<CopyOutlined />}
            onClick={() => void copyText(row.key, "Key 已复制")}
          />
        </Space>
      ),
    },
    {
      title: "状态",
      dataIndex: "enabled",
      width: 100,
      render: (value: boolean, row) => (
        <Switch
          checked={value}
          loading={actingKeyId === row.id}
          onChange={(checked) => void patchKey(row, { enabled: checked })}
        />
      ),
    },
    {
      title: "调用次数",
      dataIndex: "request_count",
      width: 110,
    },
    {
      title: "最近调用",
      dataIndex: "last_used_at",
      width: 170,
      render: (value: string | null) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "操作",
      key: "actions",
      width: 190,
      render: (_, row) => (
        <Space size={4}>
          <Button
            size="small"
            icon={<SyncOutlined />}
            loading={actingKeyId === row.id}
            onClick={() => void patchKey(row, { rotate: true })}
          >
            轮换
          </Button>
          <Popconfirm title="删除该 Key？调用方将立即失效" onConfirm={() => void removeKey(row)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const fieldRows = fieldOptions
    ? Object.keys(fieldOptions).map((source) => ({
        source,
        label: fieldOptions[source],
      }))
    : [];

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Card
          title={
            <Space>
              <ApiOutlined />
              <span>随机图片接口</span>
              <Tag color={enabled ? "green" : "default"}>{enabled ? "已开启" : "已关闭"}</Tag>
            </Space>
          }
          extra={
            <Space>
              <Button icon={<ReloadOutlined />} onClick={() => void loadConfig()}>
                重新加载
              </Button>
              <Button type="primary" loading={saving} onClick={() => void saveConfig()}>
                保存配置
              </Button>
            </Space>
          }
        >
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Alert
              type="info"
              showIcon
              message="外部程序调用地址"
              description={
                <Space direction="vertical" size={6} style={{ width: "100%" }}>
                  <Space>
                    <Text code>{endpoint}</Text>
                    <Button
                      size="small"
                      icon={<CopyOutlined />}
                      onClick={() => void copyText(endpoint)}
                    />
                  </Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {`curl "${endpoint}?key=你的KEY"`}
                  </Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {`curl -L "${endpoint}?key=你的KEY&format=image"`}
                  </Text>
                </Space>
              }
            />

            <Row gutter={16}>
              <Col xs={24} md={6}>
                <Space direction="vertical" size={4}>
                  <Text>接口开关</Text>
                  <Switch checked={enabled} onChange={setEnabled} />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    关闭后所有调用返回 503
                  </Text>
                </Space>
              </Col>
              <Col xs={24} md={10}>
                <Space direction="vertical" size={4} style={{ width: "100%" }}>
                  <Text>取图相册</Text>
                  <Select
                    showSearch
                    loading={albumLoading}
                    value={albumId || undefined}
                    placeholder="选择 STB 相册"
                    optionFilterProp="label"
                    options={albumOptions}
                    onChange={setAlbumId}
                    style={{ width: "100%" }}
                  />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    每次请求从该相册随机取一张已审核图片
                  </Text>
                </Space>
              </Col>
              <Col xs={24} md={8}>
                <Space direction="vertical" size={4}>
                  <Text>默认返回格式</Text>
                  <Segmented
                    value={defaultFormat}
                    onChange={(value) => setDefaultFormat(value as "json" | "image")}
                    options={[
                      { label: "JSON", value: "json" },
                      { label: "图片跳转", value: "image" },
                    ]}
                  />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    请求带 format 参数时优先使用参数
                  </Text>
                </Space>
              </Col>
            </Row>

            <div>
              <Space align="center" style={{ marginBottom: 8 }}>
                <Text strong>返回字段</Text>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  勾选需要的字段，可自定义 JSON 键名
                </Text>
              </Space>
              <Table
                size="small"
                pagination={false}
                rowKey="source"
                dataSource={fieldRows}
                columns={[
                  {
                    title: "启用",
                    dataIndex: "source",
                    width: 80,
                    render: (source: string) => (
                      <Checkbox
                        checked={Boolean(fields.find((item) => item.source === source)?.enabled)}
                        onChange={(event) => patchField(source, { enabled: event.target.checked })}
                      />
                    ),
                  },
                  {
                    title: "字段",
                    dataIndex: "label",
                    render: (label: string, row) => (
                      <Space>
                        <Text>{label}</Text>
                        <Text type="secondary" code>{row.source}</Text>
                      </Space>
                    ),
                  },
                  {
                    title: "返回键名",
                    dataIndex: "source",
                    width: 240,
                    render: (source: string) => {
                      const field = fields.find((item) => item.source === source);
                      return (
                        <Input
                          size="small"
                          value={field?.target || source}
                          onChange={(event) => patchField(source, { target: event.target.value })}
                        />
                      );
                    },
                  },
                ]}
              />
            </div>
          </Space>
        </Card>

        <Card
          title={
            <Space>
              <ExperimentOutlined />
              <span>接口测试</span>
            </Space>
          }
          extra={
            <Button
              type="primary"
              ghost
              loading={testing}
              icon={<ExperimentOutlined />}
              onClick={() => void runTest()}
            >
              测试取图
            </Button>
          }
        >
          {testResult ? (
            <Row gutter={16}>
              <Col xs={24} md={8}>
                <Space direction="vertical" size={8} style={{ width: "100%" }}>
                  <Text strong>示例图片</Text>
                  <Image
                    src={testResult.thumb || testResult.image}
                    width="100%"
                    style={{ borderRadius: 12 }}
                  />
                  <Button
                    size="small"
                    icon={<CopyOutlined />}
                    onClick={() => void copyText(testResult.image, "图片链接已复制")}
                  >
                    复制图片链接
                  </Button>
                </Space>
              </Col>
              <Col xs={24} md={16}>
                <Space direction="vertical" size={8} style={{ width: "100%" }}>
                  <Text strong>返回数据</Text>
                  <pre
                    style={{
                      margin: 0,
                      padding: 12,
                      borderRadius: 10,
                      background: "rgba(127,127,127,0.08)",
                      fontSize: 12,
                      maxHeight: 280,
                      overflow: "auto",
                      whiteSpace: "pre-wrap",
                      wordBreak: "break-all",
                    }}
                  >
                    {JSON.stringify(testResult.payload, null, 2)}
                  </pre>
                </Space>
              </Col>
            </Row>
          ) : (
            <Empty description="点击右上角测试取图，按当前相册与字段生成示例返回" />
          )}
        </Card>

        <Card
          title={
            <Space>
              <KeyOutlined />
              <span>Key 管理</span>
            </Space>
          }
          extra={
            <Space>
              <Button icon={<ReloadOutlined />} onClick={() => void loadKeys()}>
                刷新
              </Button>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setKeyModalOpen(true)}
              >
                新建 Key
              </Button>
            </Space>
          }
        >
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Paragraph type="secondary" style={{ margin: 0 }}>
              每个 Key 独立统计调用次数，可随时禁用或轮换；禁用后调用立即返回 401。
            </Paragraph>
            <Table
              size="small"
              rowKey="id"
              loading={keyLoading}
              dataSource={keys}
              columns={keyColumns}
              pagination={false}
            />
          </Space>
        </Card>
      </Space>

      <Modal
        title="新建 API Key"
        open={keyModalOpen}
        confirmLoading={creatingKey}
        onCancel={() => setKeyModalOpen(false)}
        onOk={() => void createKey()}
        okText="生成"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Input
            placeholder="名称，如：博客随机图"
            value={newKeyName}
            onChange={(event) => setNewKeyName(event.target.value)}
          />
          <Input.TextArea
            placeholder="备注（可选）"
            rows={3}
            value={newKeyNote}
            onChange={(event) => setNewKeyNote(event.target.value)}
          />
        </Space>
      </Modal>

      <Modal
        title="Key 已生成"
        open={Boolean(createdKey)}
        footer={null}
        onCancel={() => setCreatedKey(null)}
      >
        {createdKey ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Alert
              type="warning"
              showIcon
              message="请立即复制保存，页面关闭后仍可在列表中查看"
            />
            <Text code style={{ wordBreak: "break-all" }}>
              {createdKey.key}
            </Text>
            <Space>
              <Button
                type="primary"
                icon={<CopyOutlined />}
                onClick={() => void copyText(createdKey.key, "Key 已复制")}
              >
                复制 Key
              </Button>
              <Button onClick={() => setCreatedKey(null)}>关闭</Button>
            </Space>
          </Space>
        ) : null}
      </Modal>
    </Spin>
  );
}
