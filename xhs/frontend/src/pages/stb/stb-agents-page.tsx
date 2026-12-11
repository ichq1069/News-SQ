import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { DeleteOutlined, EditOutlined, PlusOutlined, RobotOutlined, ReloadOutlined } from "@ant-design/icons";

import { stbDelete, stbErrorMessage, stbGet, stbPost, stbPut } from "../../lib/stb-api";

const { Text } = Typography;

const AGENT_SKILLS = [
  "image_audit",
  "tag_generate",
  "desc_translate",
  "ocr",
  "nsfw_check",
  "browser_navigate",
  "browser_screenshot",
  "browser_extract",
  "notion_query",
  "notion_update",
  "db_query",
];

type Agent = {
  _id: string;
  name: string;
  skills: string[];
  enabled: boolean;
  modelConfigId?: string | null;
  createdAt?: string;
  updatedAt?: string;
};

type AgentDetail = Agent & {
  apiConfig?: {
    endpoint?: string;
    model?: string;
    temperature?: number;
    maxTokens?: number;
    apiKeyMasked?: string;
  };
};

type ModelConfig = {
  _id: string;
  name: string;
  endpoint: string;
  protocol: string;
  modelId: string;
  apiKeyMasked?: string;
};

export function StbAgentsPage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [configs, setConfigs] = useState<ModelConfig[]>([]);
  const [loading, setLoading] = useState(false);
  const [agentForm] = Form.useForm();
  const [configForm] = Form.useForm();
  const [agentModal, setAgentModal] = useState<"create" | "edit" | null>(null);
  const [configModal, setConfigModal] = useState<"create" | "edit" | null>(null);
  const [editingAgent, setEditingAgent] = useState<AgentDetail | null>(null);
  const [editingConfig, setEditingConfig] = useState<ModelConfig | null>(null);

  const loadConfigs = useCallback(async () => {
    try {
      const data = await stbGet<{ configs: ModelConfig[] }>("/admin/model-configs");
      setConfigs(data.configs || []);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取模型配置失败"));
    }
  }, []);

  const loadAgents = useCallback(async () => {
    setLoading(true);
    try {
      const data = await stbGet<{ agents: Agent[] }>("/admin/agents", { limit: 50 });
      setAgents(data.agents || []);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取智能体失败"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAgents();
    void loadConfigs();
  }, [loadAgents, loadConfigs]);

  const openCreateAgent = () => {
    agentForm.resetFields();
    agentForm.setFieldsValue({
      enabled: true,
      skills: ["image_audit"],
      apiConfig: { model: "gpt-4o", temperature: 0.7, maxTokens: 1024 },
    });
    setEditingAgent(null);
    setAgentModal("create");
  };

  const openEditAgent = async (agent: Agent) => {
    try {
      const detail = await stbGet<AgentDetail>(`/admin/agents/${agent._id}`);
      setEditingAgent(detail);
      agentForm.setFieldsValue({
        name: detail.name,
        skills: detail.skills,
        enabled: detail.enabled,
        modelConfigId: detail.modelConfigId || undefined,
        apiConfig: {
          endpoint: detail.apiConfig?.endpoint || "",
          model: detail.apiConfig?.model || "gpt-4o",
          temperature: detail.apiConfig?.temperature ?? 0.7,
          maxTokens: detail.apiConfig?.maxTokens ?? 1024,
          apiKey: "",
        },
      });
      setAgentModal("edit");
    } catch (error) {
      message.error(stbErrorMessage(error, "读取智能体详情失败"));
    }
  };

  const submitAgent = async () => {
    const values = await agentForm.validateFields();
    try {
      if (agentModal === "edit" && editingAgent) {
        await stbPut(`/admin/agents/${editingAgent._id}`, values);
        message.success("智能体已更新");
      } else {
        await stbPost("/admin/agents", values);
        message.success("智能体已创建");
      }
      setAgentModal(null);
      void loadAgents();
    } catch (error) {
      message.error(stbErrorMessage(error, "保存智能体失败"));
    }
  };

  const removeAgent = async (agent: Agent) => {
    try {
      await stbDelete(`/admin/agents/${agent._id}`);
      message.success("智能体已删除");
      void loadAgents();
    } catch (error) {
      message.error(stbErrorMessage(error, "删除智能体失败"));
    }
  };

  const openCreateConfig = () => {
    configForm.resetFields();
    configForm.setFieldsValue({ protocol: "openai" });
    setEditingConfig(null);
    setConfigModal("create");
  };

  const openEditConfig = (config: ModelConfig) => {
    setEditingConfig(config);
    configForm.setFieldsValue({
      name: config.name,
      endpoint: config.endpoint,
      protocol: config.protocol,
      modelId: config.modelId,
      apiKey: "",
    });
    setConfigModal("edit");
  };

  const submitConfig = async () => {
    const values = await configForm.validateFields();
    try {
      if (configModal === "edit" && editingConfig) {
        await stbPut(`/admin/model-configs/${editingConfig._id}`, values);
        message.success("模型配置已更新");
      } else {
        await stbPost("/admin/model-configs", values);
        message.success("模型配置已创建");
      }
      setConfigModal(null);
      void loadConfigs();
    } catch (error) {
      message.error(stbErrorMessage(error, "保存模型配置失败"));
    }
  };

  const removeConfig = async (config: ModelConfig) => {
    try {
      await stbDelete(`/admin/model-configs/${config._id}`);
      message.success("模型配置已删除");
      void loadConfigs();
    } catch (error) {
      message.error(stbErrorMessage(error, "删除模型配置失败"));
    }
  };

  const configName = (id?: string | null) => configs.find((item) => item._id === id)?.name || "-";

  const agentColumns: ColumnsType<Agent> = [
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string) => <Text strong>{value}</Text>,
    },
    {
      title: "技能",
      render: (_, row) => (
        <Space size={[4, 4]} wrap>
          {(row.skills || []).map((skill) => (
            <Tag key={skill}>{skill}</Tag>
          ))}
        </Space>
      ),
    },
    { title: "模型配置", width: 180, render: (_, row) => configName(row.modelConfigId) },
    {
      title: "状态",
      width: 90,
      render: (_, row) => <Tag color={row.enabled ? "green" : "default"}>{row.enabled ? "启用" : "停用"}</Tag>,
    },
    {
      title: "操作",
      width: 150,
      render: (_, row) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} onClick={() => void openEditAgent(row)} />
          <Popconfirm title="删除该智能体？" onConfirm={() => void removeAgent(row)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const configColumns: ColumnsType<ModelConfig> = [
    { title: "名称", dataIndex: "name", render: (value: string) => <Text strong>{value}</Text> },
    { title: "接口", dataIndex: "endpoint", ellipsis: true },
    { title: "协议", dataIndex: "protocol", width: 100 },
    { title: "模型 ID", dataIndex: "modelId", width: 180 },
    { title: "密钥", dataIndex: "apiKeyMasked", width: 140, render: (value: string) => value || "-" },
    {
      title: "操作",
      width: 150,
      render: (_, row) => (
        <Space>
          <Button size="small" icon={<EditOutlined />} onClick={() => openEditConfig(row)} />
          <Popconfirm title="删除该模型配置？" onConfirm={() => void removeConfig(row)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <RobotOutlined />
          <span>STB 智能体与模型</span>
        </Space>
      }
      extra={
        <Button icon={<ReloadOutlined />} onClick={() => void (loadAgents(), loadConfigs())} loading={loading}>
          刷新
        </Button>
      }
    >
      <Tabs
        items={[
          {
            key: "agents",
            label: `智能体 (${agents.length})`,
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Button type="primary" icon={<PlusOutlined />} onClick={openCreateAgent}>
                  新建智能体
                </Button>
                <Table<Agent>
                  rowKey="_id"
                  size="small"
                  loading={loading}
                  columns={agentColumns}
                  dataSource={agents}
                  pagination={false}
                />
                <Text type="secondary">提示：原生 AI 对话尚未接入，当前可维护智能体与模型配置。</Text>
              </Space>
            ),
          },
          {
            key: "configs",
            label: `模型配置 (${configs.length})`,
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Button type="primary" icon={<PlusOutlined />} onClick={openCreateConfig}>
                  新建模型配置
                </Button>
                <Table<ModelConfig>
                  rowKey="_id"
                  size="small"
                  columns={configColumns}
                  dataSource={configs}
                  pagination={false}
                />
              </Space>
            ),
          },
        ]}
      />

      <Modal
        open={agentModal !== null}
        title={agentModal === "edit" ? "编辑智能体" : "新建智能体"}
        onCancel={() => setAgentModal(null)}
        onOk={() => void submitAgent()}
        okText="保存"
        width={640}
        destroyOnClose
      >
        <Form form={agentForm} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="skills" label="技能" rules={[{ required: true, message: "请选择技能" }]}>
            <Select mode="multiple" options={AGENT_SKILLS.map((skill) => ({ label: skill, value: skill }))} />
          </Form.Item>
          <Form.Item name="modelConfigId" label="模型配置">
            <Select
              allowClear
              options={configs.map((config) => ({ label: `${config.name} (${config.modelId})`, value: config._id }))}
            />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Space wrap>
            <Form.Item name={["apiConfig", "endpoint"]} label="自定义接口（可选）">
              <Input placeholder="https://api.openai.com/v1" style={{ width: 320 }} />
            </Form.Item>
            <Form.Item name={["apiConfig", "model"]} label="模型">
              <Input style={{ width: 180 }} />
            </Form.Item>
          </Space>
          <Space wrap>
            <Form.Item name={["apiConfig", "apiKey"]} label="API Key（留空不修改）">
              <Input.Password style={{ width: 300 }} />
            </Form.Item>
            <Form.Item name={["apiConfig", "temperature"]} label="温度">
              <InputNumber min={0} max={2} step={0.1} />
            </Form.Item>
            <Form.Item name={["apiConfig", "maxTokens"]} label="最大 Token">
              <InputNumber min={1} max={128000} />
            </Form.Item>
          </Space>
        </Form>
      </Modal>

      <Modal
        open={configModal !== null}
        title={configModal === "edit" ? "编辑模型配置" : "新建模型配置"}
        onCancel={() => setConfigModal(null)}
        onOk={() => void submitConfig()}
        okText="保存"
        destroyOnClose
      >
        <Form form={configForm} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item
            name="endpoint"
            label="接口地址"
            rules={[{ required: true, message: "请输入接口地址" }]}
          >
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item name="protocol" label="协议">
            <Select
              options={[
                { label: "OpenAI 兼容", value: "openai" },
                { label: "自定义", value: "custom" },
              ]}
            />
          </Form.Item>
          <Form.Item name="modelId" label="模型 ID" rules={[{ required: true, message: "请输入模型 ID" }]}>
            <Input placeholder="gpt-4o" />
          </Form.Item>
          <Form.Item name="apiKey" label="API Key（留空不修改）">
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
