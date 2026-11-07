import {
  AutoComplete,
  Button,
  Card,
  Empty,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import type { UploadProps } from "antd";
import {
  DeleteOutlined,
  EditOutlined,
  GiftOutlined,
  PlusOutlined,
  ReloadOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { useEffect, useMemo, useRef, useState } from "react";

import { PageHeader } from "../../components/layout/app-shell";
import {
  createWechatMiniFrame,
  createWechatMiniMedal,
  deleteWechatMiniFrame,
  deleteWechatMiniMedal,
  fetchWechatAccounts,
  fetchWechatMiniAccountUsers,
  fetchWechatMiniFrames,
  fetchWechatMiniMedals,
  grantWechatMiniMedal,
  updateWechatMiniFrame,
  updateWechatMiniMedal,
  uploadWechatMiniStyleAsset,
} from "../../lib/api";
import type {
  WechatAccount,
  WechatMiniFrameAdmin,
  WechatMiniFrameInput,
  WechatMiniFrameKind,
  WechatMiniFrameUnlockType,
  WechatMiniMedalAdmin,
  WechatMiniMedalInput,
  WechatMiniMedalRuleType,
  WechatMiniUserRow,
} from "../../types";

const { Text } = Typography;

const RULE_OPTIONS: { value: WechatMiniMedalRuleType; label: string; hint: string }[] = [
  { value: "manual", label: "手动/任务/商城获得", hint: "不自动解锁，由后台授予或活动发放" },
  { value: "birth_days", label: "注册天数达到", hint: "统计用户注册至今的自然日天数" },
  { value: "checkin_streak", label: "连续签到达到", hint: "统计当前连续签到天数" },
  { value: "checkin_total", label: "累计签到达到", hint: "统计历史签到总次数（含补签）" },
  { value: "points_earned", label: "累计获得积分达到", hint: "统计历史累计获得积分" },
  { value: "invite_count", label: "邀请好友达到", hint: "统计成功邀请的好友数量" },
  { value: "task_count", label: "完成任务达到", hint: "统计已领取奖励的任务次数" },
];

const ICON_OPTIONS = [
  { value: "medalfill", label: "勋章" },
  { value: "medal", label: "勋章线框" },
  { value: "crownfill", label: "皇冠" },
  { value: "vipcard", label: "会员卡" },
  { value: "presentfill", label: "礼盒" },
  { value: "calendarfill", label: "日历" },
  { value: "communityfill", label: "社群" },
  { value: "rankfill", label: "排行" },
  { value: "likefill", label: "点赞" },
  { value: "starfill", label: "星星" },
];

const UNLOCK_OPTIONS: { value: WechatMiniFrameUnlockType; label: string }[] = [
  { value: "free", label: "免费领取" },
  { value: "points", label: "积分兑换" },
  { value: "medal", label: "勋章解锁" },
];

const CSS_PRESET = [
  { value: "frame-classic", label: "经典白", ring: "#e2e8f0" },
  { value: "frame-gold", label: "鎏金", ring: "#f6b23f" },
  { value: "frame-neon", label: "霓虹", ring: "#8b5cf6" },
  { value: "frame-sakura", label: "樱花", ring: "#f472b6" },
  { value: "frame-ocean", label: "海洋", ring: "#22d3ee" },
  { value: "frame-star", label: "星耀", ring: "#facc15" },
];

const EMPTY_MEDAL: WechatMiniMedalInput = {
  code: "",
  name: "",
  description: "",
  icon: "medalfill",
  image_url: "",
  color: "#1878f3",
  rule_type: "manual",
  rule_value: 0,
  enabled: true,
  sort_order: 0,
};

const EMPTY_FRAME: WechatMiniFrameInput = {
  code: "",
  name: "",
  kind: "css",
  css_class: "frame-classic",
  image_url: "",
  price_points: 0,
  unlock_type: "free",
  unlock_medal_id: 0,
  enabled: true,
  sort_order: 0,
};

function FramePreview({ frame }: { frame: WechatMiniFrameAdmin }) {
  if (frame.kind === "image" && frame.image_url) {
    return (
      <img
        src={frame.image_url}
        alt={frame.name}
        style={{ width: 44, height: 44, borderRadius: "50%", objectFit: "cover" }}
      />
    );
  }
  const preset = CSS_PRESET.find((item) => item.value === frame.css_class);
  return (
    <div
      style={{
        width: 44,
        height: 44,
        borderRadius: "50%",
        border: `3px solid ${preset?.ring || "#94a3b8"}`,
        background: "#f1f5f9",
        boxShadow: `0 0 10px ${preset?.ring || "#94a3b8"}55`,
      }}
    />
  );
}

export function WechatMiniStylePage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [medals, setMedals] = useState<WechatMiniMedalAdmin[]>([]);
  const [frames, setFrames] = useState<WechatMiniFrameAdmin[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState("medals");

  const [medalModal, setMedalModal] = useState(false);
  const [editingMedal, setEditingMedal] = useState<WechatMiniMedalAdmin | null>(null);
  const [medalDraft, setMedalDraft] = useState<WechatMiniMedalInput>(EMPTY_MEDAL);

  const [frameModal, setFrameModal] = useState(false);
  const [editingFrame, setEditingFrame] = useState<WechatMiniFrameAdmin | null>(null);
  const [frameDraft, setFrameDraft] = useState<WechatMiniFrameInput>(EMPTY_FRAME);
  const [uploading, setUploading] = useState(false);

  const [grantTarget, setGrantTarget] = useState<WechatMiniMedalAdmin | null>(null);
  const [grantUserId, setGrantUserId] = useState<number | undefined>(undefined);
  const [userOptions, setUserOptions] = useState<WechatMiniUserRow[]>([]);
  const [userLoading, setUserLoading] = useState(false);
  const searchTimer = useRef<number | undefined>(undefined);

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
      const [medalItems, frameItems] = await Promise.all([
        fetchWechatMiniMedals(accountId),
        fetchWechatMiniFrames(accountId),
      ]);
      setMedals(medalItems);
      setFrames(frameItems);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载勋章与头像框失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [accountId]);

  const enabledMedals = useMemo(() => medals.filter((item) => item.enabled), [medals]);

  const ruleLabel = (type: WechatMiniMedalRuleType) =>
    RULE_OPTIONS.find((item) => item.value === type)?.label || type;

  const openCreateMedal = () => {
    setEditingMedal(null);
    setMedalDraft({ ...EMPTY_MEDAL });
    setMedalModal(true);
  };

  const openEditMedal = (medal: WechatMiniMedalAdmin) => {
    setEditingMedal(medal);
    setMedalDraft({
      code: medal.code,
      name: medal.name,
      description: medal.description,
      icon: medal.icon,
      image_url: medal.image_url,
      color: medal.color,
      rule_type: medal.rule_type,
      rule_value: medal.rule_value,
      enabled: medal.enabled,
      sort_order: medal.sort_order,
    });
    setMedalModal(true);
  };

  const submitMedal = async () => {
    if (!accountId) return;
    if (!medalDraft.name.trim()) {
      message.warning("请填写勋章名称");
      return;
    }
    setSaving(true);
    try {
      if (editingMedal) {
        await updateWechatMiniMedal(accountId, editingMedal.id, {
          ...medalDraft,
          name: medalDraft.name.trim(),
        });
        message.success("勋章已更新");
      } else {
        await createWechatMiniMedal(accountId, {
          ...medalDraft,
          name: medalDraft.name.trim(),
        });
        message.success("勋章已新增");
      }
      setMedalModal(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const removeMedal = (medal: WechatMiniMedalAdmin) => {
    if (!accountId) return;
    Modal.confirm({
      title: `删除勋章「${medal.name}」？`,
      content: "删除后已发放给用户的该勋章记录也会一并移除，相关头像框会改为免费领取。",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteWechatMiniMedal(accountId, medal.id);
          message.success("勋章已删除");
          await load();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除失败");
        }
      },
    });
  };

  const searchUsers = (keyword: string) => {
    if (!accountId) return;
    window.clearTimeout(searchTimer.current);
    searchTimer.current = window.setTimeout(async () => {
      setUserLoading(true);
      try {
        const result = await fetchWechatMiniAccountUsers(accountId, {
          keyword,
          page: 1,
          page_size: 20,
        });
        setUserOptions(result.items || []);
      } catch {
        setUserOptions([]);
      } finally {
        setUserLoading(false);
      }
    }, 300);
  };

  const openGrant = (medal: WechatMiniMedalAdmin) => {
    setGrantTarget(medal);
    setGrantUserId(undefined);
    void searchUsers("");
  };

  const submitGrant = async () => {
    if (!accountId || !grantTarget || !grantUserId) {
      message.warning("请选择要授予的用户");
      return;
    }
    setSaving(true);
    try {
      await grantWechatMiniMedal(accountId, grantTarget.id, grantUserId);
      message.success("勋章已授予");
      setGrantTarget(null);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "授予失败");
    } finally {
      setSaving(false);
    }
  };

  const openCreateFrame = () => {
    setEditingFrame(null);
    setFrameDraft({ ...EMPTY_FRAME });
    setFrameModal(true);
  };

  const openEditFrame = (frame: WechatMiniFrameAdmin) => {
    setEditingFrame(frame);
    setFrameDraft({
      code: frame.code,
      name: frame.name,
      kind: frame.kind,
      css_class: frame.css_class || "frame-classic",
      image_url: frame.image_url,
      price_points: frame.price_points,
      unlock_type: frame.unlock_type,
      unlock_medal_id: frame.unlock_medal_id,
      enabled: frame.enabled,
      sort_order: frame.sort_order,
    });
    setFrameModal(true);
  };

  const styleUpload = (apply: (url: string) => void, label: string): UploadProps => ({
    accept: "image/png,image/webp",
    showUploadList: false,
    beforeUpload: async (file) => {
      if (!accountId) return false;
      setUploading(true);
      try {
        const result = await uploadWechatMiniStyleAsset(accountId, file as File);
        apply(result.url);
        message.success(`${label}图片已上传`);
      } catch (error) {
        message.error(error instanceof Error ? error.message : "上传失败");
      } finally {
        setUploading(false);
      }
      return false;
    },
  });

  const submitFrame = async () => {
    if (!accountId) return;
    if (!frameDraft.name.trim()) {
      message.warning("请填写头像框名称");
      return;
    }
    if (frameDraft.kind === "css" && !String(frameDraft.css_class || "").trim()) {
      message.warning("请填写样式类名");
      return;
    }
    if (frameDraft.kind === "image" && !String(frameDraft.image_url || "").trim()) {
      message.warning("请上传头像框图片");
      return;
    }
    if (frameDraft.unlock_type === "medal" && !frameDraft.unlock_medal_id) {
      message.warning("请选择解锁所需勋章");
      return;
    }
    setSaving(true);
    try {
      const payload: WechatMiniFrameInput = {
        ...frameDraft,
        name: frameDraft.name.trim(),
        price_points: frameDraft.unlock_type === "points" ? frameDraft.price_points : 0,
        unlock_medal_id:
          frameDraft.unlock_type === "medal" ? frameDraft.unlock_medal_id : 0,
      };
      if (editingFrame) {
        await updateWechatMiniFrame(accountId, editingFrame.id, payload);
        message.success("头像框已更新");
      } else {
        await createWechatMiniFrame(accountId, payload);
        message.success("头像框已新增");
      }
      setFrameModal(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const removeFrame = (frame: WechatMiniFrameAdmin) => {
    if (!accountId) return;
    Modal.confirm({
      title: `删除头像框「${frame.name}」？`,
      content: "删除后已拥有该头像框的用户会自动恢复为无头像框状态。",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteWechatMiniFrame(accountId, frame.id);
          message.success("头像框已删除");
          await load();
        } catch (error) {
          message.error(error instanceof Error ? error.message : "删除失败");
        }
      },
    });
  };

  const patchMedal = (key: keyof WechatMiniMedalInput, value: unknown) => {
    setMedalDraft((prev) => ({ ...prev, [key]: value }));
  };

  const patchFrame = (key: keyof WechatMiniFrameInput, value: unknown) => {
    setFrameDraft((prev) => ({ ...prev, [key]: value }));
  };

  const medalTable = (
    <Table
      rowKey="id"
      loading={loading}
      dataSource={medals}
      pagination={false}
      locale={{ emptyText: <Empty description="还没有勋章，点击右上角新增" /> }}
      columns={[
        {
          title: "勋章",
          dataIndex: "name",
          render: (_: string, row) => (
            <Space size={10}>
              {row.image_url ? (
                <img
                  src={row.image_url}
                  alt={row.name}
                  style={{ width: 36, height: 36, objectFit: "contain" }}
                />
              ) : (
                <span
                  style={{
                    display: "inline-flex",
                    width: 34,
                    height: 34,
                    borderRadius: "50%",
                    alignItems: "center",
                    justifyContent: "center",
                    background: `${row.color}22`,
                    color: row.color,
                    fontWeight: 600,
                  }}
                >
                  {row.name.slice(0, 1)}
                </span>
              )}
              <Space direction="vertical" size={0}>
                <Space size={6}>
                  <Text strong>{row.name}</Text>
                  {!row.enabled && <Tag>已停用</Tag>}
                </Space>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {row.description || "—"}
                </Text>
              </Space>
            </Space>
          ),
        },
        { title: "标识", dataIndex: "code", width: 140 },
        {
          title: "解锁规则",
          dataIndex: "rule_type",
          width: 240,
          render: (value: WechatMiniMedalRuleType, row) => (
            <Space size={6}>
              <Tag color="blue">{ruleLabel(value)}</Tag>
              {value !== "manual" && <Text>{row.rule_value}</Text>}
            </Space>
          ),
        },
        {
          title: "已获得",
          dataIndex: "granted_count",
          width: 100,
          render: (value: number) => `${value} 人`,
        },
        { title: "排序", dataIndex: "sort_order", width: 80 },
        {
          title: "操作",
          width: 230,
          render: (_: unknown, row) => (
            <Space size={4}>
              <Button
                size="small"
                icon={<GiftOutlined />}
                onClick={() => openGrant(row)}
              >
                授予
              </Button>
              <Button size="small" icon={<EditOutlined />} onClick={() => openEditMedal(row)}>
                编辑
              </Button>
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={() => removeMedal(row)}
              />
            </Space>
          ),
        },
      ]}
    />
  );

  const frameTable = (
    <Table
      rowKey="id"
      loading={loading}
      dataSource={frames}
      pagination={false}
      locale={{ emptyText: <Empty description="还没有头像框，点击右上角新增" /> }}
      columns={[
        {
          title: "预览",
          dataIndex: "name",
          width: 90,
          render: (_: string, row) => <FramePreview frame={row} />,
        },
        {
          title: "名称",
          dataIndex: "name",
          render: (name: string, row) => (
            <Space size={6}>
              <Text strong>{name}</Text>
              {!row.enabled && <Tag>已停用</Tag>}
              <Tag color={row.kind === "css" ? "default" : "purple"}>
                {row.kind === "css" ? "内置样式" : "上传图片"}
              </Tag>
            </Space>
          ),
        },
        { title: "标识", dataIndex: "code", width: 140 },
        {
          title: "解锁方式",
          dataIndex: "unlock_type",
          width: 220,
          render: (value: WechatMiniFrameUnlockType, row) => {
            if (value === "points") return <Tag color="gold">{row.price_points} 积分</Tag>;
            if (value === "medal") return <Tag color="green">勋章「{row.unlock_medal_name}」</Tag>;
            return <Tag>免费</Tag>;
          },
        },
        {
          title: "已拥有",
          dataIndex: "owned_count",
          width: 100,
          render: (value: number) => `${value} 人`,
        },
        { title: "排序", dataIndex: "sort_order", width: 80 },
        {
          title: "操作",
          width: 170,
          render: (_: unknown, row) => (
            <Space size={4}>
              <Button size="small" icon={<EditOutlined />} onClick={() => openEditFrame(row)}>
                编辑
              </Button>
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={() => removeFrame(row)}
              />
            </Space>
          ),
        },
      ]}
    />
  );

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <PageHeader
        eyebrow="小程序成长"
        title="勋章与头像框"
        description="配置用户达成的勋章、头像框解锁方式与样式，支持后台手动授予"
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
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={tab === "medals" ? openCreateMedal : openCreateFrame}
            >
              {tab === "medals" ? "新增勋章" : "新增头像框"}
            </Button>
          </Space>
        }
      />
      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            { key: "medals", label: `勋章（${medals.length}）`, children: medalTable },
            { key: "frames", label: `头像框（${frames.length}）`, children: frameTable },
          ]}
        />
      </Card>

      <Modal
        title={editingMedal ? "编辑勋章" : "新增勋章"}
        open={medalModal}
        onCancel={() => setMedalModal(false)}
        onOk={() => void submitMedal()}
        confirmLoading={saving}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text type="secondary">勋章名称</Text>
            <Input
              value={medalDraft.name}
              maxLength={32}
              onChange={(event) => patchMedal("name", event.target.value)}
              placeholder="例如：签到新星"
            />
          </div>
          <div>
            <Text type="secondary">标识（留空自动生成）</Text>
            <Input
              value={medalDraft.code}
              onChange={(event) => patchMedal("code", event.target.value)}
              placeholder="仅小写字母、数字、下划线与连字符"
              disabled={Boolean(editingMedal)}
            />
          </div>
          <div>
            <Text type="secondary">描述</Text>
            <Input.TextArea
              value={medalDraft.description}
              maxLength={128}
              rows={2}
              onChange={(event) => patchMedal("description", event.target.value)}
            />
          </div>
          <div>
            <Text type="secondary">勋章图片（可选，PNG/WebP，最长边≤512，≤2MB）</Text>
            <Space size={12} align="center">
              <Upload {...styleUpload((url) => patchMedal("image_url", url), "勋章")}>
                <Button icon={<UploadOutlined />} loading={uploading}>
                  上传图片
                </Button>
              </Upload>
              {medalDraft.image_url && (
                <img
                  src={medalDraft.image_url}
                  alt="勋章"
                  style={{ width: 48, height: 48, objectFit: "contain" }}
                />
              )}
              {medalDraft.image_url && (
                <Button size="small" onClick={() => patchMedal("image_url", "")}>
                  移除
                </Button>
              )}
            </Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              上传后勋章墙展示整枚图片，留空则使用图标 + 主题色
            </Text>
          </div>
          <Space size={12} style={{ width: "100%" }}>
            <div style={{ flex: 1 }}>
              <Text type="secondary">图标</Text>
              <Select
                style={{ width: "100%" }}
                value={medalDraft.icon}
                options={ICON_OPTIONS}
                onChange={(value) => patchMedal("icon", value)}
              />
            </div>
            <div style={{ flex: 1 }}>
              <Text type="secondary">主题色</Text>
              <div style={{ display: "flex", gap: 8 }}>
                <Input
                  type="color"
                  style={{ width: 48, padding: 2 }}
                  value={medalDraft.color}
                  onChange={(event) => patchMedal("color", event.target.value)}
                />
                <Input
                  value={medalDraft.color}
                  onChange={(event) => patchMedal("color", event.target.value)}
                />
              </div>
            </div>
          </Space>
          <div>
            <Text type="secondary">解锁规则</Text>
            <Select
              style={{ width: "100%" }}
              value={medalDraft.rule_type}
              options={RULE_OPTIONS.map((item) => ({ value: item.value, label: item.label }))}
              onChange={(value) => patchMedal("rule_type", value)}
            />
            <Text type="secondary" style={{ fontSize: 12 }}>
              {RULE_OPTIONS.find((item) => item.value === medalDraft.rule_type)?.hint}
            </Text>
          </div>
          {medalDraft.rule_type !== "manual" && (
            <div>
              <Text type="secondary">达成阈值</Text>
              <InputNumber
                style={{ width: "100%" }}
                min={0}
                value={medalDraft.rule_value}
                onChange={(value) => patchMedal("rule_value", Number(value || 0))}
              />
            </div>
          )}
          <Space size={24}>
            <Space size={8}>
              <Text type="secondary">启用</Text>
              <Switch
                checked={medalDraft.enabled}
                onChange={(value) => patchMedal("enabled", value)}
              />
            </Space>
            <Space size={8}>
              <Text type="secondary">排序</Text>
              <InputNumber
                min={0}
                value={medalDraft.sort_order}
                onChange={(value) => patchMedal("sort_order", Number(value || 0))}
              />
            </Space>
          </Space>
        </Space>
      </Modal>

      <Modal
        title="手动授予勋章"
        open={Boolean(grantTarget)}
        onCancel={() => setGrantTarget(null)}
        onOk={() => void submitGrant()}
        confirmLoading={saving}
        okText="授予"
        cancelText="取消"
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Text>
            勋章：<Text strong>{grantTarget?.name}</Text>
          </Text>
          <div>
            <Text type="secondary">选择用户（按昵称或 UID 搜索）</Text>
            <Select
              style={{ width: "100%" }}
              showSearch
              filterOption={false}
              loading={userLoading}
              value={grantUserId}
              onSearch={searchUsers}
              onChange={(value) => setGrantUserId(value)}
              placeholder="输入昵称或 UID 搜索"
              notFoundContent={userLoading ? "搜索中…" : "没有匹配的用户"}
              options={userOptions.map((item) => ({
                value: item.id,
                label: `${item.nickname || item.uid || `用户 ${item.id}`}${
                  item.uid ? `（${item.uid}）` : ""
                }`,
              }))}
            />
          </div>
        </Space>
      </Modal>

      <Modal
        title={editingFrame ? "编辑头像框" : "新增头像框"}
        open={frameModal}
        onCancel={() => setFrameModal(false)}
        onOk={() => void submitFrame()}
        confirmLoading={saving}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
        width={560}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text type="secondary">头像框名称</Text>
            <Input
              value={frameDraft.name}
              maxLength={32}
              onChange={(event) => patchFrame("name", event.target.value)}
              placeholder="例如：鎏金"
            />
          </div>
          <div>
            <Text type="secondary">标识（留空自动生成）</Text>
            <Input
              value={frameDraft.code}
              onChange={(event) => patchFrame("code", event.target.value)}
              disabled={Boolean(editingFrame)}
            />
          </div>
          <div>
            <Text type="secondary">样式来源</Text>
            <Select
              style={{ width: "100%" }}
              value={frameDraft.kind}
              options={[
                { value: "css", label: "内置样式（无需素材）" },
                { value: "image", label: "上传图片" },
              ]}
              onChange={(value: WechatMiniFrameKind) => patchFrame("kind", value)}
            />
          </div>
          {frameDraft.kind === "css" ? (
            <div>
              <Text type="secondary">内置样式</Text>
              <AutoComplete
                style={{ width: "100%" }}
                value={frameDraft.css_class}
                options={CSS_PRESET.map((item) => ({ value: item.value }))}
                onChange={(value) => patchFrame("css_class", value)}
                placeholder="frame-xxx"
              />
              <Text type="secondary" style={{ fontSize: 12 }}>
                可填任意 frame-* 类名，需在小程序 wxss 中已存在，随版本发布生效
              </Text>
            </div>
          ) : (
            <div>
              <Text type="secondary">头像框图片（建议正方形透明 PNG）</Text>
              <Space size={12} align="center">
                <Upload {...styleUpload((url) => patchFrame("image_url", url), "头像框")}>
                  <Button icon={<UploadOutlined />} loading={uploading}>
                    上传图片
                  </Button>
                </Upload>
                {frameDraft.image_url && (
                  <img
                    src={frameDraft.image_url}
                    alt="头像框"
                    style={{ width: 48, height: 48, objectFit: "contain" }}
                  />
                )}
              </Space>
            </div>
          )}
          <div>
            <Text type="secondary">解锁方式</Text>
            <Select
              style={{ width: "100%" }}
              value={frameDraft.unlock_type}
              options={UNLOCK_OPTIONS}
              onChange={(value: WechatMiniFrameUnlockType) => patchFrame("unlock_type", value)}
            />
          </div>
          {frameDraft.unlock_type === "points" && (
            <div>
              <Text type="secondary">所需积分</Text>
              <InputNumber
                style={{ width: "100%" }}
                min={0}
                value={frameDraft.price_points}
                onChange={(value) => patchFrame("price_points", Number(value || 0))}
              />
            </div>
          )}
          {frameDraft.unlock_type === "medal" && (
            <div>
              <Text type="secondary">解锁所需勋章</Text>
              <Select
                style={{ width: "100%" }}
                value={frameDraft.unlock_medal_id || undefined}
                options={enabledMedals.map((item) => ({ value: item.id, label: item.name }))}
                onChange={(value) => patchFrame("unlock_medal_id", value)}
                placeholder="请选择勋章"
              />
            </div>
          )}
          <Space size={24}>
            <Space size={8}>
              <Text type="secondary">启用</Text>
              <Switch
                checked={frameDraft.enabled}
                onChange={(value) => patchFrame("enabled", value)}
              />
            </Space>
            <Space size={8}>
              <Text type="secondary">排序</Text>
              <InputNumber
                min={0}
                value={frameDraft.sort_order}
                onChange={(value) => patchFrame("sort_order", Number(value || 0))}
              />
            </Space>
          </Space>
        </Space>
      </Modal>
    </Space>
  );
}
