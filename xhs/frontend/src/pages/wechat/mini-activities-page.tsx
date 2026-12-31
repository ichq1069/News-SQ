import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  createMiniActivity,
  deleteMiniActivity,
  fetchMiniActivities,
  fetchMiniOpsMeta,
  toggleMiniActivity,
  updateMiniActivity,
  type MiniActivity,
  type MiniOpsAlbumOption,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text, Title } = Typography;
const { TextArea } = Input;

const STATUS_META: Record<string, { label: string; color: string }> = {
  active: { label: "进行中", color: "green" },
  pending: { label: "未开始", color: "blue" },
  ended: { label: "已结束", color: "default" },
  disabled: { label: "已停用", color: "red" },
};

type ActivityFormValues = {
  name: string;
  banner_text: string;
  description: string;
  album_ids: string[];
  start_at: string;
  end_at: string;
  enabled: boolean;
};

export function WechatMiniActivitiesPage() {
  const [items, setItems] = useState<MiniActivity[]>([]);
  const [albums, setAlbums] = useState<MiniOpsAlbumOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<MiniActivity | null>(null);
  const [form] = Form.useForm<ActivityFormValues>();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchMiniActivities();
      setItems(data.items || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    void fetchMiniOpsMeta()
      .then((meta) => setAlbums(meta.albums || []))
      .catch(() => setAlbums([]));
  }, [load]);

  const albumOptions = useMemo(() => {
    const seen = new Map<string, { value: string; label: string }>();
    for (const album of albums) {
      if (!album.album_id || seen.has(album.album_id)) continue;
      seen.set(album.album_id, {
        value: album.album_id,
        label: album.album_name || album.album_id,
      });
    }
    return Array.from(seen.values());
  }, [albums]);

  const openCreate = () => {
    setEditing(null);
    const today = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    const start = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())} 00:00:00`;
    const end = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())} 23:59:59`;
    form.setFieldsValue({
      name: "",
      banner_text: "",
      description: "",
      album_ids: [],
      start_at: start,
      end_at: end,
      enabled: true,
    });
    setModalOpen(true);
  };

  const openEdit = (row: MiniActivity) => {
    setEditing(row);
    form.setFieldsValue({
      name: row.name,
      banner_text: row.banner_text,
      description: row.description,
      album_ids: row.album_ids || [],
      start_at: (row.start_at || "").replace("T", " ").slice(0, 19),
      end_at: (row.end_at || "").replace("T", " ").slice(0, 19),
      enabled: row.enabled,
    });
    setModalOpen(true);
  };

  const handleSave = async () => {
    const values = await form.validateFields();
    const names = (values.album_ids || []).map(
      (id) => albumOptions.find((item) => item.value === id)?.label || ""
    );
    setSaving(true);
    try {
      const payload = {
        name: values.name.trim(),
        banner_text: (values.banner_text || "").trim(),
        description: (values.description || "").trim(),
        effect: "ad_free",
        album_ids: values.album_ids || [],
        album_names: names.filter(Boolean),
        start_at: values.start_at,
        end_at: values.end_at,
        enabled: values.enabled,
      };
      if (editing) {
        await updateMiniActivity(editing.id, payload);
        message.success("活动已更新");
      } else {
        await createMiniActivity(payload);
        message.success("活动已创建");
      }
      setModalOpen(false);
      await load();
    } finally {
      setSaving(false);
    }
  };

  const handleToggle = async (row: MiniActivity) => {
    try {
      await toggleMiniActivity(row.id);
      message.success(row.enabled ? "活动已停用" : "活动已启用");
      await load();
    } catch {
      /* interceptor shows error */
    }
  };

  const handleDelete = async (row: MiniActivity) => {
    try {
      await deleteMiniActivity(row.id);
      message.success("活动已删除");
      await load();
    } catch {
      /* interceptor shows error */
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
          <div>
            <Title level={5} style={{ margin: 0 }}>小程序活动</Title>
            <Text type="secondary">
              限时活动：活动期间用户打开覆盖相册无需观看广告，直接解锁进入（相册未指定时默认覆盖「公共分享」公共相册）。
            </Text>
          </div>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新建活动</Button>
          </Space>
        </Space>
      </Card>

      <Alert
        type="info"
        showIcon
        message="活动生效说明"
        description="活动到点自动生效、到期自动失效，无需手动开关；「停用」可随时提前结束。小程序端（3.0.10+）会在相册列表展示活动横幅，旧版本用户同样免广告直接进入。"
      />

      <Card bodyStyle={{ padding: 0 }}>
        <Table<MiniActivity>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={false}
          columns={[
            { title: "ID", dataIndex: "id", width: 70 },
            {
              title: "活动名称",
              dataIndex: "name",
              render: (value: string, row) => (
                <div>
                  <div>{value}</div>
                  {row.banner_text ? <Text type="secondary" style={{ fontSize: 12 }}>{row.banner_text}</Text> : null}
                </div>
              ),
            },
            {
              title: "权益",
              dataIndex: "effect_label",
              width: 120,
              render: (value: string) => <Tag color="gold">{value || "免广告查看"}</Tag>,
            },
            {
              title: "覆盖相册",
              dataIndex: "album_names",
              render: (names: string[], row) =>
                names && names.length ? names.join("、") : "公共分享（默认）",
            },
            {
              title: "开始时间",
              dataIndex: "start_at",
              width: 170,
              render: (value: string) => formatDateTime(value),
            },
            {
              title: "结束时间",
              dataIndex: "end_at",
              width: 170,
              render: (value: string) => formatDateTime(value),
            },
            {
              title: "状态",
              dataIndex: "status",
              width: 100,
              render: (value: string) => {
                const meta = STATUS_META[value] || { label: value, color: "default" };
                return <Tag color={meta.color}>{meta.label}</Tag>;
              },
            },
            {
              title: "启用",
              dataIndex: "enabled",
              width: 90,
              render: (value: boolean, row) => (
                <Switch checked={value} onChange={() => void handleToggle(row)} />
              ),
            },
            {
              title: "操作",
              key: "actions",
              width: 140,
              render: (_, row) => (
                <Space>
                  <Button size="small" onClick={() => openEdit(row)}>编辑</Button>
                  <Popconfirm title="确定删除该活动？" onConfirm={() => void handleDelete(row)}>
                    <Button size="small" danger>删除</Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        open={modalOpen}
        title={editing ? "编辑活动" : "新建活动"}
        onCancel={() => setModalOpen(false)}
        onOk={() => void handleSave()}
        confirmLoading={saving}
        okText="保存"
        width={640}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="活动名称" rules={[{ required: true, message: "请填写活动名称" }]}>
            <Input maxLength={64} placeholder="例如：元旦3天公共相册免广告" />
          </Form.Item>
          <Form.Item name="banner_text" label="小程序横幅文案">
            <Input maxLength={128} placeholder="例如：元旦活动：1月1日-1月3日 公共相册免广告" />
          </Form.Item>
          <Form.Item name="album_ids" label="覆盖相册（不选默认公共分享）">
            <Select
              mode="multiple"
              allowClear
              placeholder="默认公共分享相册"
              options={albumOptions}
              optionFilterProp="label"
            />
          </Form.Item>
          <Space size={12} style={{ width: "100%" }}>
            <Form.Item
              name="start_at"
              label="开始时间"
              rules={[{ required: true, message: "请填写开始时间" }]}
              style={{ width: 260 }}
            >
              <Input placeholder="2027-01-01 00:00:00" />
            </Form.Item>
            <Form.Item
              name="end_at"
              label="结束时间"
              rules={[{ required: true, message: "请填写结束时间" }]}
              style={{ width: 260 }}
            >
              <Input placeholder="2027-01-03 23:59:59" />
            </Form.Item>
          </Space>
          <Form.Item name="description" label="活动说明（内部备注/展示）">
            <TextArea rows={3} maxLength={2000} placeholder="活动期间公共相册免广告，直接解锁查看全部壁纸" />
          </Form.Item>
          <Form.Item name="enabled" label="启用活动" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
