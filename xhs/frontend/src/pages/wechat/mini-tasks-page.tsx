import {
  Button,
  Card,
  Checkbox,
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

type TaskRow = {
  key: string;
  source: "system" | "custom";
  index: number;
  title: string;
  desc: string;
  icon: string;
  behavior: string;
  limit: string;
  points: number;
  pointsKey?: keyof TaskConfig;
  groupIds: number[];
  enabled: boolean;
};

const SYSTEM_TASKS: Array<{
  id: string;
  title: string;
  desc: string;
  icon: string;
  behavior: string;
  limit: string;
  pointsKey: keyof TaskConfig;
}> = [
  { id: "checkin", title: "每日签到", desc: "每天签到一次，连签有额外加成", icon: "📅", behavior: "每日签到", limit: "1 次", pointsKey: "checkin_points" },
  { id: "browse", title: "逛逛相册", desc: "浏览 3 个不同的相册", icon: "🖼", behavior: "浏览相册", limit: "3 个相册", pointsKey: "browse_points" },
  { id: "share", title: "分享给好友", desc: "把小程序分享给 1 位好友", icon: "🔗", behavior: "分享好友", limit: "1 次", pointsKey: "share_points" },
  { id: "upload", title: "上传素材", desc: "素材审核通过后自动到账", icon: "⬆", behavior: "上传素材", limit: "审核通过", pointsKey: "upload_points" },
];

const BEHAVIOR_OPTIONS = [
  { value: "manual", label: "手动领取", desc: "成员在小程序任务页直接领取奖励" },
  { value: "checkin", label: "每日签到", desc: "当天完成签到后可领取" },
  { value: "browse", label: "浏览相册", desc: "完成「逛逛相册」任务后可领取" },
  { value: "share", label: "分享好友", desc: "完成「分享给好友」任务后可领取" },
  { value: "upload", label: "上传素材", desc: "当天有素材审核通过后可领取" },
  { value: "invite", label: "邀请好友", desc: "当天成功邀请新用户后可领取" },
];

const EXTRA_FIELDS: Array<{ key: keyof TaskConfig; title: string; desc: string; max: number }> = [
  { key: "streak_bonus", title: "连签加成", desc: "连续签到额外增加的积分", max: 100 },
  { key: "streak_bonus_max_days", title: "连签加成上限天数", desc: "连续签到加成最多累计的天数", max: 60 },
  { key: "invite_points", title: "邀请好友积分", desc: "邀请新用户后发放", max: 100 },
  { key: "ad_double", title: "广告双倍次数", desc: "每日可翻倍领取的任务次数", max: 10 },
];

const EMPTY_TASK: WechatMiniCustomTask = {
  title: "",
  desc: "",
  points: 1,
  behavior: "manual",
  group_ids: [],
  enabled: true,
};

function GroupPicker({
  groups,
  value,
  onChange,
}: {
  groups: WechatMiniGroup[];
  value: number[];
  onChange: (value: number[]) => void;
}) {
  return (
    <div
      style={{
        border: "1px solid rgba(127, 127, 127, 0.24)",
        borderRadius: 10,
        padding: "8px 12px",
        maxHeight: 180,
        overflowY: "auto",
        background: "rgba(127, 127, 127, 0.05)",
      }}
    >
      {groups.length === 0 ? (
        <Text type="secondary">暂无可选用户组</Text>
      ) : (
        <Space direction="vertical" size={6} style={{ width: "100%" }}>
          {groups.map((group) => {
            const checked = value.includes(group.id);
            return (
              <div
                key={group.id}
                onClick={() =>
                  onChange(
                    checked ? value.filter((id) => id !== group.id) : [...value, group.id]
                  )
                }
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  padding: "6px 8px",
                  borderRadius: 8,
                  cursor: "pointer",
                  background: checked ? "rgba(99, 102, 241, 0.12)" : "transparent",
                }}
              >
                <Checkbox
                  checked={checked}
                  onClick={(event) => event.stopPropagation()}
                  onChange={() =>
                    onChange(
                      checked ? value.filter((id) => id !== group.id) : [...value, group.id]
                    )
                  }
                />
                <span style={{ flex: 1 }}>{group.name}</span>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {group.member_count} 人
                </Text>
                {group.is_default && <Tag color="blue">默认</Tag>}
                {group.privileges?.badge && <Tag color="purple">{group.privileges.badge}</Tag>}
              </div>
            );
          })}
        </Space>
      )}
    </div>
  );
}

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
    const next = {
      ...taskDraft,
      title: taskDraft.title.trim(),
      desc: taskDraft.desc?.trim() || "",
      behavior: taskDraft.behavior || "manual",
    };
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

  const behaviorLabel = (behavior?: string) =>
    BEHAVIOR_OPTIONS.find((item) => item.value === (behavior || "manual"))?.label || "手动领取";

  const rows: TaskRow[] = [
    ...SYSTEM_TASKS.map((task) => ({
      key: `system-${task.id}`,
      source: "system" as const,
      index: -1,
      title: task.title,
      desc: task.desc,
      icon: task.icon,
      behavior: task.behavior,
      limit: task.limit,
      points: Number(config?.[task.pointsKey] ?? 0),
      pointsKey: task.pointsKey,
      groupIds: [],
      enabled: true,
    })),
    ...(config?.custom_tasks || []).map((task, index) => ({
      key: task.id || `custom-${index}`,
      source: "custom" as const,
      index,
      title: task.title,
      desc: task.desc || "",
      icon: task.icon || "🎯",
      behavior: behaviorLabel(task.behavior),
      limit: "1 次",
      points: Number(task.points || 0),
      groupIds: task.group_ids || [],
      enabled: task.enabled !== false,
    })),
  ];

  return (
    <div>
      <PageHeader
        eyebrow="小程序"
        title="任务策略"
        description="系统默认任务与自定义任务统一管理，自定义任务可绑定真实的小程序用户行为。"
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

      <Card
        title="任务列表"
        extra={
          <Button icon={<PlusOutlined />} onClick={() => openTask()}>
            新增任务
          </Button>
        }
      >
        <Paragraph type="secondary">
          系统默认任务内置于小程序，积分可直接在列表中调整；自定义任务按用户组投放，完成绑定的行为后当天可领取一次奖励。
        </Paragraph>
        <Table<TaskRow>
          rowKey={(row) => row.key}
          size="small"
          pagination={false}
          dataSource={rows}
          columns={[
            {
              title: "任务",
              width: 280,
              render: (_, row) => (
                <Space>
                  <span style={{ fontSize: 18 }}>{row.icon}</span>
                  <span>
                    <div>{row.title}</div>
                    <Text type="secondary" style={{ fontSize: 12 }}>{row.desc}</Text>
                  </span>
                </Space>
              ),
            },
            {
              title: "关联行为",
              width: 130,
              render: (_, row) => <Tag color={row.source === "system" ? "blue" : "geekblue"}>{row.behavior}</Tag>,
            },
            { title: "每日上限", dataIndex: "limit", width: 100 },
            {
              title: "奖励积分",
              width: 120,
              render: (_, row) =>
                row.source === "system" && row.pointsKey ? (
                  <InputNumber
                    size="small"
                    min={0}
                    max={100}
                    style={{ width: 88 }}
                    value={row.points}
                    onChange={(value) => patchConfig(row.pointsKey as keyof TaskConfig, Number(value || 0))}
                  />
                ) : (
                  row.points
                ),
            },
            {
              title: "限定用户组",
              width: 220,
              render: (_, row) =>
                row.source === "system" || row.groupIds.length === 0
                  ? "全部用户"
                  : row.groupIds
                      .map((id) => groups.find((group) => group.id === id)?.name || `#${id}`)
                      .join("、"),
            },
            {
              title: "来源",
              width: 100,
              render: (_, row) =>
                row.source === "system" ? <Tag>系统默认</Tag> : <Tag color="purple">自定义</Tag>,
            },
            {
              title: "状态",
              width: 80,
              render: (_, row) => (row.enabled ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
            },
            {
              title: "操作",
              width: 140,
              render: (_, row) =>
                row.source === "system" ? (
                  <Text type="secondary">内置</Text>
                ) : (
                  <Space>
                    <Button size="small" onClick={() => openTask(row.index)}>编辑</Button>
                    <Button size="small" danger onClick={() => removeTask(row.index)}>删除</Button>
                  </Space>
                ),
            },
          ]}
        />
      </Card>

      <Card title="连签与广告策略" style={{ marginTop: 16 }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 16 }}>
          {EXTRA_FIELDS.map((field) => (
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

      <Modal
        title={editingIndex >= 0 ? "编辑任务" : "新增任务"}
        open={taskModal}
        onCancel={() => setTaskModal(false)}
        onOk={submitTask}
        okText="确定"
        width={560}
      >
        <Space direction="vertical" size={14} style={{ width: "100%" }}>
          <div>
            <Text strong>关联用户行为</Text>
            <Select
              style={{ width: "100%", marginTop: 6 }}
              value={taskDraft.behavior || "manual"}
              options={BEHAVIOR_OPTIONS.map((item) => ({ value: item.value, label: item.label }))}
              onChange={(value) => {
                const option = BEHAVIOR_OPTIONS.find((item) => item.value === value);
                setTaskDraft((prev) => ({
                  ...prev,
                  behavior: value,
                  title: prev.title.trim() ? prev.title : option?.label || prev.title,
                }));
              }}
            />
            <Text type="secondary" style={{ fontSize: 12 }}>
              {BEHAVIOR_OPTIONS.find((item) => item.value === (taskDraft.behavior || "manual"))?.desc}
            </Text>
          </div>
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
          <div>
            <Text strong>限定用户组</Text>
            <div style={{ marginTop: 6 }}>
              <GroupPicker
                groups={groups}
                value={taskDraft.group_ids || []}
                onChange={(value) => setTaskDraft((prev) => ({ ...prev, group_ids: value }))}
              />
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              不勾选表示全部用户可见；勾选后仅所选用户组的成员可领取。
            </Text>
          </div>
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
