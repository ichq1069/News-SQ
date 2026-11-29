import {
  Button,
  Card,
  Col,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { useCallback, useEffect, useState } from "react";
import {
  ImportOutlined,
  LinkOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";

import {
  createMatrixAccount,
  createMatrixBinding,
  deleteMatrixAccount,
  deleteMatrixBinding,
  extractMatrixSources,
  fetchMatrixAccounts,
  fetchMatrixBindings,
  fetchMatrixSources,
  fetchMatrixStats,
  importMatrixHomeUrl,
  updateMatrixAccount,
} from "../../lib/api";
import type { MatrixAccount, MatrixBinding, MatrixSource, MatrixStats } from "../../types";

const { Text, Title } = Typography;

const PLATFORM_OPTIONS = [
  { value: "wechat", label: "微信公众号" },
  { value: "mini", label: "小程序" },
  { value: "xhs", label: "小红书" },
  { value: "douyin", label: "抖音" },
  { value: "weibo", label: "微博" },
  { value: "ins", label: "Instagram" },
  { value: "x", label: "X" },
  { value: "bilibili", label: "B站" },
  { value: "zhihu", label: "知乎" },
  { value: "toutiao", label: "头条" },
  { value: "other", label: "其他" },
];

const PLATFORM_LABELS: Record<string, string> = Object.fromEntries(
  PLATFORM_OPTIONS.map((item) => [item.value, item.label])
);

type AccountFormValues = {
  platform: string;
  name: string;
  bio: string;
  avatar_url: string;
  home_url: string;
  qr_url: string;
  sort_order: number;
  enabled: boolean;
  external_id: string;
};

type BindingFormValues = {
  a_platform: string;
  a_ref_id: string;
  a_label: string;
  b_platform: string;
  b_ref_id: string;
  b_label: string;
};

export function MatrixAdminPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<MatrixAccount[]>([]);
  const [bindings, setBindings] = useState<MatrixBinding[]>([]);
  const [stats, setStats] = useState<MatrixStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [accountModalOpen, setAccountModalOpen] = useState(false);
  const [bindingModalOpen, setBindingModalOpen] = useState(false);
  const [extractModalOpen, setExtractModalOpen] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [accountForm] = Form.useForm<AccountFormValues>();
  const [bindingForm] = Form.useForm<BindingFormValues>();
  const [importForm] = Form.useForm<{ url: string; platform: string; name: string }>();
  const [days, setDays] = useState(30);
  const [sources, setSources] = useState<MatrixSource[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [selectedSourceKeys, setSelectedSourceKeys] = useState<string[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [importing, setImporting] = useState(false);

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchMatrixAccounts();
      setAccounts(res.items || []);
    } catch {
      message.error("加载矩阵账户失败");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadBindings = useCallback(async () => {
    try {
      const res = await fetchMatrixBindings();
      setBindings(res.items || []);
    } catch {
      message.error("加载互绑关系失败");
    }
  }, []);

  const loadStats = useCallback(async () => {
    setStatsLoading(true);
    try {
      const res = await fetchMatrixStats(days);
      setStats(res);
    } catch {
      message.error("加载矩阵统计失败");
    } finally {
      setStatsLoading(false);
    }
  }, [days]);

  const loadSources = useCallback(async () => {
    setSourcesLoading(true);
    try {
      const res = await fetchMatrixSources();
      setSources(res.items || []);
    } catch {
      message.error("加载可提取来源失败");
    } finally {
      setSourcesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAccounts();
    void loadBindings();
    void loadStats();
  }, [loadAccounts, loadBindings, loadStats]);

  const openExtract = () => {
    setSelectedSourceKeys([]);
    setExtractModalOpen(true);
    void loadSources();
  };

  const openImport = () => {
    importForm.resetFields();
    importForm.setFieldsValue({ url: "", platform: "", name: "" });
    setImportModalOpen(true);
  };

  const submitExtract = async () => {
    if (!selectedSourceKeys.length) {
      message.warning("请至少选择一个来源");
      return;
    }
    setExtracting(true);
    try {
      const res = await extractMatrixSources(selectedSourceKeys);
      const created = res.created?.length || 0;
      const skipped = res.skipped?.length || 0;
      const missing = res.missing?.length || 0;
      message.success(`提取完成：新建 ${created}，已存在跳过 ${skipped}${missing ? `，未找到 ${missing}` : ""}`);
      setExtractModalOpen(false);
      void loadAccounts();
      void loadStats();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "提取失败");
    } finally {
      setExtracting(false);
    }
  };

  const submitImport = async () => {
    const values = await importForm.validateFields();
    setImporting(true);
    try {
      const res = await importMatrixHomeUrl({
        url: values.url,
        platform: values.platform || "",
        name: values.name || "",
        enabled: true,
      });
      message.success(res.created ? `已从主页生成矩阵账户「${res.name}」` : "该主页链接已存在矩阵账户");
      setImportModalOpen(false);
      void loadAccounts();
      void loadStats();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "主页链接生成失败");
    } finally {
      setImporting(false);
    }
  };

  const openCreateAccount = () => {
    setEditingId(null);
    accountForm.resetFields();
    accountForm.setFieldsValue({
      platform: "xhs",
      enabled: true,
      sort_order: 0,
      name: "",
      bio: "",
      avatar_url: "",
      home_url: "",
      qr_url: "",
      external_id: "",
    });
    setAccountModalOpen(true);
  };

  const openEditAccount = (row: MatrixAccount) => {
    setEditingId(row.id);
    accountForm.setFieldsValue({
      platform: row.platform,
      name: row.name,
      bio: row.bio,
      avatar_url: row.avatar_url,
      home_url: row.home_url,
      qr_url: row.qr_url,
      sort_order: row.sort_order,
      enabled: row.enabled,
      external_id: row.external_id,
    });
    setAccountModalOpen(true);
  };

  const submitAccount = async () => {
    const values = await accountForm.validateFields();
    try {
      if (editingId) {
        await updateMatrixAccount(editingId, values);
        message.success("已更新矩阵账户");
      } else {
        await createMatrixAccount(values);
        message.success("已创建矩阵账户");
      }
      setAccountModalOpen(false);
      void loadAccounts();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "保存失败");
    }
  };

  const removeAccount = async (id: number) => {
    try {
      await deleteMatrixAccount(id);
      message.success("已删除矩阵账户");
      void loadAccounts();
      void loadBindings();
      void loadStats();
    } catch {
      message.error("删除失败");
    }
  };

  const submitBinding = async () => {
    const values = await bindingForm.validateFields();
    try {
      await createMatrixBinding(values);
      message.success("已创建互绑");
      setBindingModalOpen(false);
      bindingForm.resetFields();
      void loadBindings();
      void loadAccounts();
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(typeof detail === "string" ? detail : "创建互绑失败");
    }
  };

  const removeBinding = async (id: number) => {
    try {
      await deleteMatrixBinding(id);
      message.success("已删除互绑");
      void loadBindings();
      void loadAccounts();
    } catch {
      message.error("删除失败");
    }
  };

  const accountColumns = [
    {
      title: "ID",
      dataIndex: "id",
      width: 70,
    },
    {
      title: "平台",
      dataIndex: "platform",
      width: 110,
      render: (value: string) => PLATFORM_LABELS[value] || value,
    },
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string, row: MatrixAccount) => value || row.external_id || "-",
    },
    {
      title: "主页",
      dataIndex: "home_url",
      ellipsis: true,
      render: (value: string) =>
        value ? (
          <a href={value} target="_blank" rel="noreferrer">
            {value}
          </a>
        ) : (
          "-"
        ),
    },
    {
      title: "排序",
      dataIndex: "sort_order",
      width: 80,
    },
    {
      title: "启用",
      dataIndex: "enabled",
      width: 80,
      render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
    },
    {
      title: "操作",
      key: "actions",
      width: 160,
      render: (_: unknown, row: MatrixAccount) => (
        <Space size={4}>
          <Button size="small" onClick={() => openEditAccount(row)}>
            编辑
          </Button>
          <Popconfirm title="确认删除该账户？" onConfirm={() => void removeAccount(row.id)}>
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const bindingColumns = [
    {
      title: "ID",
      dataIndex: "id",
      width: 70,
    },
    {
      title: "对象 A",
      key: "a",
      render: (_: unknown, row: MatrixBinding) => (
        <Space size={4}>
          <Tag>{PLATFORM_LABELS[row.a_platform] || row.a_platform}</Tag>
          <Text>{row.a_label || row.a_ref_id}</Text>
        </Space>
      ),
    },
    {
      title: "对象 B",
      key: "b",
      render: (_: unknown, row: MatrixBinding) => (
        <Space size={4}>
          <Tag>{PLATFORM_LABELS[row.b_platform] || row.b_platform}</Tag>
          <Text>{row.b_label || row.b_ref_id}</Text>
        </Space>
      ),
    },
    {
      title: "状态",
      dataIndex: "enabled",
      width: 90,
      render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
    },
    {
      title: "操作",
      key: "actions",
      width: 100,
      render: (_: unknown, row: MatrixBinding) => (
        <Popconfirm title="确认删除该互绑？" onConfirm={() => void removeBinding(row.id)}>
          <Button size="small" danger>
            删除
          </Button>
        </Popconfirm>
      ),
    },
  ];

  const statColumns = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "平台",
      dataIndex: "platform",
      width: 110,
      render: (value: string) => PLATFORM_LABELS[value] || value,
    },
    { title: "名称", dataIndex: "name" },
    { title: "浏览", dataIndex: "page_view", width: 90 },
    { title: "点击", dataIndex: "card_click", width: 90 },
    { title: "二维码曝光", dataIndex: "qr_expose", width: 110 },
    { title: "扫码", dataIndex: "scan", width: 90 },
  ];

  return (
    <div style={{ padding: 24 }}>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }} wrap>
        <div>
          <Title level={4} style={{ margin: 0 }}>
            账号矩阵
          </Title>
          <Text type="secondary">公开矩阵页 /matrix · 统计与互绑</Text>
        </div>
        <Space>
          <Button icon={<ImportOutlined />} onClick={openExtract}>
            从现有平台提取
          </Button>
          <Button icon={<LinkOutlined />} onClick={openImport}>
            主页链接生成
          </Button>
          <Button icon={<LinkOutlined />} onClick={() => window.open("/matrix", "_blank")}>
            打开公开页
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => { void loadAccounts(); void loadBindings(); void loadStats(); }}>
            刷新
          </Button>
        </Space>
      </Space>

      <Tabs
        items={[
          {
            key: "accounts",
            label: `账户 (${accounts.length})`,
            children: (
              <Card
                extra={
                  <Space>
                    <Button icon={<ImportOutlined />} onClick={openExtract}>
                      提取来源
                    </Button>
                    <Button type="primary" icon={<PlusOutlined />} onClick={openCreateAccount}>
                      新建账户
                    </Button>
                  </Space>
                }
              >
                <Table
                  rowKey="id"
                  loading={loading}
                  dataSource={accounts}
                  columns={accountColumns}
                  pagination={{ pageSize: 20 }}
                />
              </Card>
            ),
          },
          {
            key: "bindings",
            label: `互绑 (${bindings.length})`,
            children: (
              <Card
                extra={
                  <Button
                    type="primary"
                    icon={<PlusOutlined />}
                    onClick={() => {
                      bindingForm.resetFields();
                      bindingForm.setFieldsValue({
                        a_platform: "matrix",
                        b_platform: "matrix",
                        a_label: "",
                        b_label: "",
                        a_ref_id: "",
                        b_ref_id: "",
                      });
                      setBindingModalOpen(true);
                    }}
                  >
                    新建互绑
                  </Button>
                }
              >
                <Table
                  rowKey="id"
                  dataSource={bindings}
                  columns={bindingColumns}
                  pagination={{ pageSize: 20 }}
                />
              </Card>
            ),
          },
          {
            key: "stats",
            label: "统计",
            children: (
              <Card
                extra={
                  <Space>
                    <Select
                      value={days}
                      style={{ width: 120 }}
                      onChange={(v) => setDays(v)}
                      options={[
                        { value: 7, label: "近 7 天" },
                        { value: 30, label: "近 30 天" },
                        { value: 90, label: "近 90 天" },
                      ]}
                    />
                    <Button icon={<ReloadOutlined />} onClick={() => void loadStats()}>
                      刷新
                    </Button>
                  </Space>
                }
              >
                <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
                  <Col xs={12} md={6}>
                    <Card size="small">
                      <Text type="secondary">浏览</Text>
                      <div style={{ fontSize: 28, fontWeight: 600 }}>{stats?.totals?.page_view ?? 0}</div>
                    </Card>
                  </Col>
                  <Col xs={12} md={6}>
                    <Card size="small">
                      <Text type="secondary">点击</Text>
                      <div style={{ fontSize: 28, fontWeight: 600 }}>{stats?.totals?.card_click ?? 0}</div>
                    </Card>
                  </Col>
                  <Col xs={12} md={6}>
                    <Card size="small">
                      <Text type="secondary">二维码曝光</Text>
                      <div style={{ fontSize: 28, fontWeight: 600 }}>{stats?.totals?.qr_expose ?? 0}</div>
                    </Card>
                  </Col>
                  <Col xs={12} md={6}>
                    <Card size="small">
                      <Text type="secondary">扫码</Text>
                      <div style={{ fontSize: 28, fontWeight: 600 }}>{stats?.totals?.scan ?? 0}</div>
                    </Card>
                  </Col>
                </Row>
                <Table
                  rowKey="id"
                  loading={statsLoading}
                  dataSource={stats?.items || []}
                  columns={statColumns}
                  pagination={false}
                />
              </Card>
            ),
          },
        ]}
      />

      <Modal
        title={editingId ? "编辑矩阵账户" : "新建矩阵账户"}
        open={accountModalOpen}
        onCancel={() => setAccountModalOpen(false)}
        onOk={() => void submitAccount()}
        width={640}
        destroyOnClose
      >
        <Form form={accountForm} layout="vertical">
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="platform" label="平台" rules={[{ required: true }]}>
                <Select options={PLATFORM_OPTIONS} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="name" label="名称">
                <Input maxLength={128} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="bio" label="简介">
            <Input.TextArea rows={2} maxLength={1000} />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="avatar_url" label="头像 URL">
                <Input />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="home_url" label="主页 URL">
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="qr_url" label="二维码 URL">
                <Input />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="external_id" label="平台侧 ID">
                <Input maxLength={64} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="sort_order" label="排序">
                <InputNumber style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="enabled" label="启用" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      <Modal
        title="从现有平台提取矩阵账户"
        open={extractModalOpen}
        onCancel={() => setExtractModalOpen(false)}
        onOk={() => void submitExtract()}
        okText={`提取所选（${selectedSourceKeys.length}）`}
        confirmLoading={extracting}
        width={760}
        destroyOnClose
      >
        <Space style={{ width: "100%", marginBottom: 12 }} wrap>
          <Button icon={<ReloadOutlined />} onClick={() => void loadSources()} loading={sourcesLoading}>
            刷新来源
          </Button>
          <Button
            onClick={() =>
              setSelectedSourceKeys(sources.filter((s) => !s.exists).map((s) => s.key))
            }
          >
            全选未入库
          </Button>
          <Button onClick={() => setSelectedSourceKeys([])}>清空选择</Button>
          <Text type="secondary">
            来源含微信公众号 / 小程序、小红书 / 抖音 / 微博等已登录平台账号；已入库将自动跳过
          </Text>
        </Space>
        <Table
          rowKey="key"
          size="small"
          loading={sourcesLoading}
          dataSource={sources}
          pagination={{ pageSize: 10 }}
          rowSelection={{
            selectedRowKeys: selectedSourceKeys,
            onChange: (keys) => setSelectedSourceKeys(keys as string[]),
            getCheckboxProps: (record) => ({ disabled: record.exists }),
          }}
          columns={[
            {
              title: "来源",
              dataIndex: "source_type",
              width: 130,
              render: (v: string) =>
                v === "wechat_account"
                  ? "微信账号库"
                  : v === "env_mini"
                    ? "环境小程序"
                    : v === "platform_account"
                      ? "平台账号"
                      : v,
            },
            {
              title: "平台",
              dataIndex: "platform",
              width: 90,
              render: (v: string) => PLATFORM_LABELS[v] || v,
            },
            { title: "名称", dataIndex: "name", ellipsis: true },
            {
              title: "外部 ID",
              dataIndex: "external_id",
              width: 140,
              ellipsis: true,
            },
            {
              title: "状态",
              dataIndex: "exists",
              width: 90,
              render: (exists: boolean) =>
                exists ? <Tag color="default">已入库</Tag> : <Tag color="green">可提取</Tag>,
            },
          ]}
        />
      </Modal>

      <Modal
        title="主页链接生成矩阵账户"
        open={importModalOpen}
        onCancel={() => setImportModalOpen(false)}
        onOk={() => void submitImport()}
        okText="抓取并生成"
        confirmLoading={importing}
        width={560}
        destroyOnClose
      >
        <Form form={importForm} layout="vertical">
          <Form.Item
            name="url"
            label="主页链接"
            rules={[{ required: true, message: "请输入主页链接" }]}
            extra="支持公众号文章/主页、小红书、抖音、微博、B站等；将抓取标题、简介与头像"
          >
            <Input placeholder="https://..." allowClear />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="platform" label="平台（可选，留空自动识别）">
                <Select allowClear options={PLATFORM_OPTIONS} placeholder="自动识别" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="name" label="名称（可选，留空用页面标题）">
                <Input maxLength={128} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      <Modal
        title="新建互绑"
        open={bindingModalOpen}
        onCancel={() => setBindingModalOpen(false)}
        onOk={() => void submitBinding()}
        width={640}
        destroyOnClose
      >
        <Form form={bindingForm} layout="vertical">
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="a_platform" label="A 平台" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: "matrix", label: "矩阵账户" },
                    { value: "wechat", label: "微信公众号" },
                    { value: "mini", label: "小程序" },
                    { value: "xhs", label: "小红书" },
                    { value: "douyin", label: "抖音" },
                    { value: "weibo", label: "微博" },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="a_ref_id" label="A 引用 ID" rules={[{ required: true }]}>
                <Input placeholder="matrix 账户 ID 或外部 ID" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="a_label" label="A 备注">
                <Input maxLength={128} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="b_platform" label="B 平台" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: "matrix", label: "矩阵账户" },
                    { value: "wechat", label: "微信公众号" },
                    { value: "mini", label: "小程序" },
                    { value: "xhs", label: "小红书" },
                    { value: "douyin", label: "抖音" },
                    { value: "weibo", label: "微博" },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="b_ref_id" label="B 引用 ID" rules={[{ required: true }]}>
                <Input placeholder="matrix 账户 ID 或外部 ID" />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="b_label" label="B 备注">
                <Input maxLength={128} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </div>
  );
}
