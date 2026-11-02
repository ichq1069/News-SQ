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
import { PlusOutlined, ReloadOutlined, SaveOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  fetchWechatAccounts,
  fetchWechatMiniGroups,
  fetchWechatMiniGrowthConfig,
  saveWechatMiniGrowthConfig,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatMiniCustomTask,
  WechatMiniGroup,
  WechatMiniGrowthConfig,
} from "../../types";

const { Text, Paragraph } = Typography;

type TaskConfig = WechatMiniGrowthConfig & {
  browse_points?: number;
  share_points?: number;
  ad_double?: number;
};

const POINT_FIELDS: Array<{ key: keyof TaskConfig; title: string; desc: string; max: number }> = [
  { key: "checkin_points", title: "每日签到积分", desc: "每天签到一次发放的积分", max: 100 },
  { key: "streak_bonus", title: "连签加成", desc: "连续签到额外增加的积分", max: 100 },
  { key: "streak_bonus_max_days", title: "连签加成上限天数", desc: "连续签到加成最多累计的天数", max: 60 },
  { key: "browse_points", title: "浏览相册积分", desc: "浏览 3 个不同相册后发放", max: 100 },
  { key: "share_points", title: "分享好友积分", desc: "分享小程序给好友后发放", max: 100 },
  { key: "upload_points", title: "上传素材积分", desc: "素材审核通过后发放", max: 100 },
  { key: "invite_points", title: "邀请好友积分", desc: "邀请新用户后发放", max: 100 },
  { key: "ad_double", title: "广告双倍次数", desc: "每日可翻倍领取的任务次数", max: 10 },
];

const EMPTY_TASK: WechatMiniCustomTask = {
  title: "",
  desc: "",
  points: 1,
  group_ids: [],
  enabled: true,
};

export function WechatMiniTasksPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [groups, setGroups] = useState<WechatMiniGroup[]>([]);
  const [config, setConfig] = useState<TaskConfig | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [taskModal, setTaskModal] = useState(false);
  const [taskDraft, setTaskDraft] = useState<WechatMiniCustomTask>(EMPTY_TASK);
  const [editingIndex, setEditingIndex] = useState(-1);

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      const mini = items.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(mini);
      if (mini[0]) setAccountId(mini[0].id);
    });
  }, []);

  const load = async () => {
    if (!accountId) return;
    setLoading(true);
    try {
      const [growth, groupResult] = await Promise.all([
        fetchWechatMiniGrowthConfig(accountId),
        fetchWechatMiniGroups(accountId),
      ]);
      setConfig(growth as TaskConfig);
      setGroups(groupResult.items);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载任务策略失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [accountId]);

  const patchConfig = (key: keyof TaskConfig, value: number) => {
    setConfig((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  const save = async () => {
    if (!accountId || !config) return;
    setSaving(true);
    try {
      const saved = await saveWechatMiniGrowthConfig(accountId, config);
      setConfig(saved as TaskConfig);
      message.success("任务策略已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const openTask = (index = -1) => {
    setEditingIndex(index);
    setTaskDraft(index >= 0 ? { ...(config?.custom_tasks || [])[index] } : { ...EMPTY_TASK });
    setTaskModal(true);
  };

  const submitTask = () => {
    if (!config) return;
    if (!taskDraft.title.trim()) {
      message.warning("请填写任务标题");
      return;
    }
    const list = [...(config.custom_tasks || [])];
    const next = { ...taskDraft, title: taskDraft.title.trim(), desc: taskDraft.desc?.trim() || "" };
    if (editingIndex >= 0) list[editingIndex] = next;
    else list.push(next);
    setConfig({ ...config, custom_tasks: list });
    setTaskModal(false);
  };

  const removeTask = (index: number) => {
    if (!config) return;
    const list = [...(config.custom_tasks || [])];
    list.splice(index, 1);
    setConfig({ ...config, custom_tasks: list });
  };

  return (
    <div>
      <PageHeader
        eyebrow="小程序"
        title="任务策略"
        description="配置小程序每日任务奖励、连签加成与按用户组投放的自定义任务。"
        action={
          <Space>
            <Select
              style={{ width: 220 }}
              placeholder="选择小程序"
              value={accountId}
              loading={loading}
              onChange={setAccountId}
              options={accounts.map((item) => ({ value: item.id, label: item.name || `小程序 #${item.id}` }))}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={() => void save()}>
              保存策略
            </Button>
          </Space>
        }
      />

      <Card title="每日任务奖励" style={{ marginBottom: 16 }}>
        <Paragraph type="secondary">
          积分在任务完成后即时到账；连签加成按连续签到天数累加，超过上限后不再增加。
        </Paragraph>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 16 }}>
          {POINT_FIELDS.map((field) => (
            <Card key={String(field.key)} size="small">
              <Space direction="vertical" size={4} style={{ width: "100%" }}>
                <Text strong>{field.title}</Text>
                <InputNumber
                  min={0}
                  max={field.max}
                  style={{ width: "100%" }}
                  value={Number(config?.[field.key] ?? 0)}
                  onChange={(value) => patchConfig(field.key, Number(value || 0))}
                />
                <Text type="secondary" style={{ fontSize: 12 }}>{field.desc}</Text>
              </Space>
            </Card>
          ))}
        </div>
      </Card>

      <Card
        title="自定义任务"
        extra={
          <Button icon={<PlusOutlined />} onClick={() => openTask()}>
            新增任务
          </Button>
        }
      >
        <Paragraph type="secondary">
          自定义任务按用户组投放，成员在小程序任务页手动领取；同一任务每天只能领取一次。
        </Paragraph>
        <Table<WechatMiniCustomTask>
          rowKey={(row, index) => row.id || `${row.title}-${index}`}
          size="small"
          pagination={false}
          dataSource={config?.custom_tasks || []}
          columns={[
            { title: "标题", dataIndex: "title" },
            { title: "描述", dataIndex: "desc" },
            { title: "积分", dataIndex: "points", width: 90 },
            {
              title: "限定用户组",
              width: 220,
              render: (_, row) =>
                (row.group_ids || [])
                  .map((id) => groups.find((group) => group.id === id)?.name || `#${id}`)
                  .join("、") || "全部用户",
            },
            {
              title: "状态",
              dataIndex: "enabled",
              width: 90,
              render: (value: boolean) => (value === false ? <Tag>停用</Tag> : <Tag color="green">启用</Tag>),
            },
            {
              title: "操作",
              width: 150,
              render: (_, __, index) => (
                <Space>
                  <Button size="small" onClick={() => openTask(index)}>编辑</Button>
                  <Button size="small" danger onClick={() => removeTask(index)}>删除</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editingIndex >= 0 ? "编辑任务" : "新增任务"}
        open={taskModal}
        onCancel={() => setTaskModal(false)}
        onOk={submitTask}
        okText="确定"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Input
            placeholder="任务标题"
            maxLength={32}
            value={taskDraft.title}
            onChange={(event) => setTaskDraft((prev) => ({ ...prev, title: event.target.value }))}
          />
          <Input
            placeholder="任务描述（可选）"
            maxLength={64}
            value={taskDraft.desc}
            onChange={(event) => setTaskDraft((prev) => ({ ...prev, desc: event.target.value }))}
          />
          <Space>
            <Text>奖励积分</Text>
            <InputNumber
              min={0}
              max={100}
              value={taskDraft.points}
              onChange={(value) => setTaskDraft((prev) => ({ ...prev, points: Number(value || 0) }))}
            />
          </Space>
          <Select
            mode="multiple"
            allowClear
            placeholder="限定用户组（留空表示全部用户）"
            value={taskDraft.group_ids || []}
            onChange={(value) => setTaskDraft((prev) => ({ ...prev, group_ids: value }))}
            options={groups.map((group) => ({ value: group.id, label: group.name }))}
          />
          <Space>
            <Switch
              checked={taskDraft.enabled !== false}
              onChange={(checked) => setTaskDraft((prev) => ({ ...prev, enabled: checked }))}
            />
            <Text>启用任务</Text>
          </Space>
        </Space>
      </Modal>
    </div>
  );
}
