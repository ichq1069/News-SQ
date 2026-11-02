import {
  Button,
  Card,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  createWechatMiniProfileField,
  deleteWechatMiniProfileField,
  fetchWechatAccounts,
  fetchWechatMiniProfileFields,
  updateWechatMiniProfileField,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatMiniProfileField,
  WechatMiniProfileFieldInput,
} from "../../types";

const { Text } = Typography;

const TYPE_OPTIONS = [
  { value: "text", label: "单行文本" },
  { value: "textarea", label: "多行文本" },
  { value: "number", label: "数字" },
  { value: "date", label: "日期" },
  { value: "select", label: "下拉选择" },
];

const EMPTY_FIELD: WechatMiniProfileFieldInput = {
  key: "",
  label: "",
  field_type: "text",
  options: [],
  required: false,
  enabled: true,
  sort_order: 0,
};

export function WechatMiniProfilePage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [items, setItems] = useState<WechatMiniProfileField[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<WechatMiniProfileField | null>(null);
  const [draft, setDraft] = useState<WechatMiniProfileFieldInput>(EMPTY_FIELD);
  const [optionsText, setOptionsText] = useState("");

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items: list }) => {
      const mini = list.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(mini);
      if (mini[0]) setAccountId(mini[0].id);
    });
  }, []);

  const load = async () => {
    if (!accountId) return;
    setLoading(true);
    try {
      setItems(await fetchWechatMiniProfileFields(accountId));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载资料字段失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [accountId]);

  const openCreate = () => {
    setEditing(null);
    setDraft({ ...EMPTY_FIELD });
    setOptionsText("");
    setModalOpen(true);
  };

  const openEdit = (item: WechatMiniProfileField) => {
    setEditing(item);
    setDraft({
      key: item.key,
      label: item.label,
      field_type: item.field_type,
      options: item.options,
      required: item.required,
      enabled: item.enabled,
      sort_order: item.sort_order,
    });
    setOptionsText((item.options || []).join("\n"));
    setModalOpen(true);
  };

  const submit = async () => {
    if (!accountId) return;
    if (!draft.label.trim()) {
      message.warning("请填写字段名称");
      return;
    }
    const options = optionsText
      .split("\n")
      .map((value) => value.trim())
      .filter(Boolean);
    const payload: WechatMiniProfileFieldInput = {
      ...draft,
      label: draft.label.trim(),
      options,
    };
    setSaving(true);
    try {
      if (editing) {
        await updateWechatMiniProfileField(accountId, editing.id, payload);
        message.success("字段已更新");
      } else {
        await createWechatMiniProfileField(accountId, payload);
        message.success("字段已新增");
      }
      setModalOpen(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const remove = (item: WechatMiniProfileField) => {
    if (!accountId) return;
    Modal.confirm({
      title: `删除字段「${item.label}」？`,
      content: "删除后用户已填写的该字段资料会一并清除。",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteWechatMiniProfileField(accountId, item.id);
          message.success("字段已删除");
          await load();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除失败");
        }
      },
    });
  };

  const patchDraft = (key: keyof WechatMiniProfileFieldInput, value: unknown) => {
    setDraft((prev) => ({ ...prev, [key]: value }));
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <PageHeader
        eyebrow="小程序资料"
        title="资料字段"
        description="配置小程序设置页展示的自定义资料项，用户填写后可在用户详情中查看"
        action={
          <Space>
            <Select
              style={{ width: 200 }}
              value={accountId}
              options={accounts.map((item) => ({ value: item.id, label: item.name }))}
              onChange={setAccountId}
              placeholder="选择小程序"
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              新增字段
            </Button>
          </Space>
        }
      />
      <Card loading={loading}>
        <Table
          rowKey="id"
          dataSource={items}
          pagination={false}
          columns={[
            {
              title: "字段名称",
              dataIndex: "label",
              render: (label: string, row) => (
                <Space size={6}>
                  <Text strong>{label}</Text>
                  {row.required && <Tag color="red">必填</Tag>}
                  {!row.enabled && <Tag>已停用</Tag>}
                </Space>
              ),
            },
            { title: "标识", dataIndex: "key", width: 140 },
            {
              title: "类型",
              dataIndex: "field_type",
              width: 120,
              render: (value: string) =>
                TYPE_OPTIONS.find((item) => item.value === value)?.label || value,
            },
            {
              title: "选项",
              dataIndex: "options",
              render: (options: string[]) =>
                options.length ? options.join(" / ") : <Text type="secondary">-</Text>,
            },
            { title: "排序", dataIndex: "sort_order", width: 80 },
            {
              title: "操作",
              width: 150,
              render: (_: unknown, row) => (
                <Space size={4}>
                  <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)}>
                    编辑
                  </Button>
                  <Button size="small" danger icon={<DeleteOutlined />} onClick={() => remove(row)}>
                    删除
                  </Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>
      <Modal
        open={modalOpen}
        title={editing ? "编辑资料字段" : "新增资料字段"}
        onCancel={() => setModalOpen(false)}
        onOk={() => void submit()}
        confirmLoading={saving}
        destroyOnClose
      >
        <Space direction="vertical" size={14} style={{ width: "100%" }}>
          <div>
            <Text type="secondary">字段名称</Text>
            <Input
              value={draft.label}
              maxLength={32}
              placeholder="例如：微信号、地区、年龄段"
              onChange={(event) => patchDraft("label", event.target.value)}
            />
          </div>
          <div>
            <Text type="secondary">字段标识（留空自动生成）</Text>
            <Input
              value={draft.key}
              maxLength={32}
              placeholder="例如：wechat_id"
              disabled={Boolean(editing)}
              onChange={(event) => patchDraft("key", event.target.value)}
            />
          </div>
          <div>
            <Text type="secondary">字段类型</Text>
            <Select
              style={{ width: "100%" }}
              value={draft.field_type}
              options={TYPE_OPTIONS}
              onChange={(value) => patchDraft("field_type", value)}
            />
          </div>
          {draft.field_type === "select" && (
            <div>
              <Text type="secondary">下拉选项（每行一个）</Text>
              <Input.TextArea
                rows={4}
                value={optionsText}
                placeholder={"男\n女\n其他"}
                onChange={(event) => setOptionsText(event.target.value)}
              />
            </div>
          )}
          <Space size={24}>
            <Space size={8}>
              <Text type="secondary">必填</Text>
              <Switch
                checked={Boolean(draft.required)}
                onChange={(checked) => patchDraft("required", checked)}
              />
            </Space>
            <Space size={8}>
              <Text type="secondary">启用</Text>
              <Switch
                checked={draft.enabled !== false}
                onChange={(checked) => patchDraft("enabled", checked)}
              />
            </Space>
          </Space>
          <div>
            <Text type="secondary">排序（数字越小越靠前）</Text>
            <InputNumber
              style={{ width: "100%" }}
              value={draft.sort_order}
              onChange={(value) => patchDraft("sort_order", value || 0)}
            />
          </div>
        </Space>
      </Modal>
    </Space>
  );
}
