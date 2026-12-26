import {
  Avatar,
  Button,
  Card,
  Descriptions,
  Divider,
  Drawer,
  Input,
  InputNumber,
  List,
  Modal,
  Pagination,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { CopyOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  addWechatMiniGroupMembers,
  backfillWechatMiniGroupMembers,
  regroupWechatMiniGroupsBySource,
  updateWechatMiniGroupMember,
  adjustWechatMiniPoints,
  createWechatMiniGroup,
  createWechatMiniGroupCode,
  deleteWechatMiniGroup,
  fetchWechatAccounts,
  fetchWechatMiniAccountUsers,
  fetchWechatMiniCheckins,
  fetchWechatMiniGroupCodes,
  fetchWechatMiniGroupMembers,
  fetchWechatMiniGrowthConfig,
  fetchWechatMiniGroups,
  fetchWechatMiniPointLogs,
  fetchWechatMiniPoints,
  fetchWechatMiniUserDetail,
  fetchWechatMiniUsers,
  removeWechatMiniGroupMember,
  saveWechatMiniGrowthConfig,
  updateWechatMiniGroup,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import {
  ENTRY_LAUNCH_SCAN_VALUES,
  ENTRY_LAUNCH_SCENE_OPTIONS,
  ENTRY_LAUNCH_SEARCH_VALUES,
} from "./entry-launch-scenes";
import { WechatMiniTasksPage } from "./mini-tasks-page";
import type {
  WechatAccount,
  WechatMiniCustomTask,
  WechatMiniEntryGroupRule,
  WechatMiniEntryGroupSource,
  WechatMiniGroup,
  WechatMiniGroupCode,
  WechatMiniCheckinRow,
  WechatMiniGrowthConfig,
  WechatMiniGroupMember,
  WechatMiniPointLogRow,
  WechatMiniPointUser,
  WechatMiniUser,
  WechatMiniSpendItem,
  WechatMiniUserDetail,
  WechatMiniUserRow,
} from "../../types";

const { Text, Paragraph } = Typography;

const DURATION_OPTIONS = [
  { value: "hour", label: "1 小时" },
  { value: "day", label: "1 天" },
  { value: "week", label: "1 周" },
  { value: "month", label: "1 个月" },
  { value: "year", label: "1 年" },
  { value: "permanent", label: "永久" },
];

const defaultPrivileges = {
  skip_ad: false,
  daily_extra: 0,
  point_multiplier: 1,
  badge: "",
};

const SPEND_CATEGORY_OPTIONS = [
  { value: "unlock", label: "赠送解锁次数" },
  { value: "checkin", label: "补签卡" },
  { value: "mockup", label: "样机高清导出" },
  { value: "group", label: "用户组体验" },
];

const SPEND_CATEGORY_UNITS: Record<string, string> = {
  unlock: "次",
  checkin: "张",
  mockup: "次",
  group: "天",
};

const ENTRY_SOURCE_OPTIONS: { value: WechatMiniEntryGroupSource; label: string }[] = [
  { value: "scene", label: "参数码/场景码" },
  { value: "launch", label: "微信启动场景" },
  { value: "any", label: "兜底" },
];

const ENTRY_SOURCE_PLACEHOLDER: Record<WechatMiniEntryGroupSource, string> = {
  scene: "参数码，留空表示任意参数码；多个用逗号分隔",
  launch: "选择微信启动场景（可多选）",
  any: "兜底规则无需填写",
};

const splitEntryMatch = (value: string): string[] =>
  String(value || "")
    .replace(/，/g, ",")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

const emptyShopItem = (): WechatMiniSpendItem => ({
  id: "",
  name: "",
  desc: "",
  cost: 50,
  unit: "次",
  category: "unlock",
  group_id: 0,
  days: 7,
  unlock_validity: "permanent",
  enabled: true,
});

export function WechatMiniGrowthPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [tab, setTab] = useState("users");

  const [groups, setGroups] = useState<WechatMiniGroup[]>([]);
  const [groupsLoading, setGroupsLoading] = useState(false);
  const [groupModal, setGroupModal] = useState(false);
  const [groupName, setGroupName] = useState("");
  const [groupRemark, setGroupRemark] = useState("");
  const [groupEditing, setGroupEditing] = useState<WechatMiniGroup | null>(null);
  const [groupPrivileges, setGroupPrivileges] = useState({ ...defaultPrivileges });
  const [groupDuration, setGroupDuration] = useState("permanent");
  const [memberDuration, setMemberDuration] = useState("");

  const [memberGroup, setMemberGroup] = useState<WechatMiniGroup | null>(null);
  const [members, setMembers] = useState<WechatMiniGroupMember[]>([]);
  const [memberPick, setMemberPick] = useState(false);
  const [userOptions, setUserOptions] = useState<WechatMiniUser[]>([]);
  const [pickedUsers, setPickedUsers] = useState<number[]>([]);

  const [codes, setCodes] = useState<WechatMiniGroupCode[]>([]);
  const [codeGroup, setCodeGroup] = useState<number | undefined>(undefined);
  const [codeModal, setCodeModal] = useState(false);
  const [codeMaxUses, setCodeMaxUses] = useState(1);
  const [codeDays, setCodeDays] = useState(0);

  const [points, setPoints] = useState<WechatMiniPointUser[]>([]);
  const [pointTotal, setPointTotal] = useState(0);
  const [pointPage, setPointPage] = useState(1);
  const [pointKeyword, setPointKeyword] = useState("");
  const [adjustUser, setAdjustUser] = useState<WechatMiniPointUser | null>(null);
  const [adjustDelta, setAdjustDelta] = useState(1);
  const [adjustReason, setAdjustReason] = useState("");
  const [groupIsDefault, setGroupIsDefault] = useState(false);

  const [users, setUsers] = useState<WechatMiniUserRow[]>([]);
  const [userTotal, setUserTotal] = useState(0);
  const [userPage, setUserPage] = useState(1);
  const [userKeyword, setUserKeyword] = useState("");
  const [usersLoading, setUsersLoading] = useState(false);
  const [userDetail, setUserDetail] = useState<WechatMiniUserDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailExpanded, setDetailExpanded] = useState({ checkins: false, logs: false, unlocks: false });

  const [checkins, setCheckins] = useState<WechatMiniCheckinRow[]>([]);
  const [checkinTotal, setCheckinTotal] = useState(0);
  const [checkinPage, setCheckinPage] = useState(1);
  const [checkinKeyword, setCheckinKeyword] = useState("");

  const [pointLogs, setPointLogs] = useState<WechatMiniPointLogRow[]>([]);
  const [logTotal, setLogTotal] = useState(0);
  const [logPage, setLogPage] = useState(1);
  const [logKeyword, setLogKeyword] = useState("");

  const [growthRules, setGrowthRules] = useState<WechatMiniGrowthConfig | null>(null);
  const [rulesSaving, setRulesSaving] = useState(false);
  const [taskModal, setTaskModal] = useState(false);
  const [taskDraft, setTaskDraft] = useState<WechatMiniCustomTask>({ title: "", desc: "", icon: "🎯", points: 1, group_ids: [], enabled: true });
  const [shopModal, setShopModal] = useState(false);
  const [shopDraft, setShopDraft] = useState<WechatMiniSpendItem>(emptyShopItem());

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      const mini = items.filter((item) => item.account_type === "mini" && item.enabled);
      setAccounts(mini);
      if (mini[0]) setAccountId(mini[0].id);
    });
  }, []);

  const loadGrowthRules = async () => {
    if (!accountId) return;
    try {
      setGrowthRules(await fetchWechatMiniGrowthConfig(accountId));
    } catch {
      setGrowthRules(null);
    }
  };

  const saveGrowthRules = async () => {
    if (!accountId || !growthRules) return;
    setRulesSaving(true);
    try {
      setGrowthRules(await saveWechatMiniGrowthConfig(accountId, growthRules));
      message.success("积分规则已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setRulesSaving(false);
    }
  };

  const updateEntryRule = (id: string, patch: Partial<WechatMiniEntryGroupRule>) => {
    setGrowthRules((prev) =>
      prev
        ? {
            ...prev,
            entry_group_rules: (prev.entry_group_rules || []).map((rule) =>
              rule.id === id ? { ...rule, ...patch } : rule
            ),
          }
        : prev
    );
  };

  const addEntryRule = (rule: Partial<WechatMiniEntryGroupRule> = {}) => {
    setGrowthRules((prev) => {
      if (!prev) return prev;
      const next: WechatMiniEntryGroupRule = {
        id: `entry_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
        name: rule.name || "参数码进入",
        source: rule.source || "scene",
        match: rule.match ?? "",
        group_id: rule.group_id ?? groups[0]?.id ?? 0,
        enabled: rule.enabled ?? true,
      };
      return { ...prev, entry_group_rules: [...(prev.entry_group_rules || []), next] };
    });
  };

  const removeEntryRule = (id: string) => {
    setGrowthRules((prev) =>
      prev
        ? { ...prev, entry_group_rules: (prev.entry_group_rules || []).filter((rule) => rule.id !== id) }
        : prev
    );
  };

  const patchSpendItem = (id: string, patch: Partial<WechatMiniSpendItem>) => {
    setGrowthRules((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        spend_items: (prev.spend_items || []).map((item) =>
          item.id === id ? { ...item, ...patch } : item
        ),
      };
    });
  };

  const openShopItem = (item?: WechatMiniSpendItem) => {
    setShopDraft(
      item
        ? {
            ...item,
            group_id: item.group_id || 0,
            days: item.days || 7,
            unlock_validity: item.unlock_validity || "permanent",
          }
        : { ...emptyShopItem(), group_id: groups[0]?.id || 0 }
    );
    setShopModal(true);
  };

  const submitShopItem = () => {
    const name = shopDraft.name.trim();
    if (!name) {
      message.warning("请填写商品名称");
      return;
    }
    const category = shopDraft.category || "unlock";
    if (category === "group" && !shopDraft.group_id) {
      message.warning("请选择要绑定的用户组");
      return;
    }
    const next: WechatMiniSpendItem = {
      ...shopDraft,
      id: shopDraft.id || `custom_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
      name,
      desc: shopDraft.desc.trim(),
      cost: Math.max(0, Number(shopDraft.cost || 0)),
      unit: category === "group" ? "天" : shopDraft.unit || SPEND_CATEGORY_UNITS[category] || "次",
      group_id: category === "group" ? Number(shopDraft.group_id || 0) : 0,
      days: category === "group" ? Math.max(1, Number(shopDraft.days || 7)) : 0,
      unlock_validity: category === "unlock" ? shopDraft.unlock_validity || "permanent" : undefined,
    };
    setGrowthRules((prev) => {
      if (!prev) return prev;
      const list = [...(prev.spend_items || [])];
      const index = list.findIndex((item) => item.id === next.id);
      if (index >= 0) list[index] = next;
      else list.push(next);
      return { ...prev, spend_items: list };
    });
    setShopModal(false);
  };

  const removeShopItem = (id: string) => {
    setGrowthRules((prev) =>
      prev ? { ...prev, spend_items: (prev.spend_items || []).filter((item) => item.id !== id) } : prev
    );
  };

  const loadGroups = async () => {
    if (!accountId) return;
    setGroupsLoading(true);
    try {
      setGroups((await fetchWechatMiniGroups(accountId)).items);
    } finally {
      setGroupsLoading(false);
    }
  };

  const loadCodes = async (groupId = codeGroup) => {
    if (!accountId) return;
    setCodes((await fetchWechatMiniGroupCodes(accountId, groupId || 0)).items);
  };

  const loadPoints = async (page = pointPage, keyword = pointKeyword) => {
    if (!accountId) return;
    const data = await fetchWechatMiniPoints(accountId, { page, page_size: 10, keyword });
    setPoints(data.items);
    setPointTotal(data.total);
    setPointPage(page);
  };

  const loadUsers = async (page = userPage, keyword = userKeyword) => {
    if (!accountId) return;
    setUsersLoading(true);
    try {
      const data = await fetchWechatMiniAccountUsers(accountId, { page, page_size: 10, keyword });
      setUsers(data.items);
      setUserTotal(data.total);
      setUserPage(page);
    } finally {
      setUsersLoading(false);
    }
  };

  const loadCheckins = async (page = checkinPage, keyword = checkinKeyword) => {
    if (!accountId) return;
    const data = await fetchWechatMiniCheckins(accountId, { page, page_size: 10, keyword });
    setCheckins(data.items);
    setCheckinTotal(data.total);
    setCheckinPage(page);
  };

  const loadPointLogs = async (page = logPage, keyword = logKeyword) => {
    if (!accountId) return;
    const data = await fetchWechatMiniPointLogs(accountId, { page, page_size: 10, keyword });
    setPointLogs(data.items);
    setLogTotal(data.total);
    setLogPage(page);
  };

  const openUserDetail = async (userId: number) => {
    if (!accountId) return;
    setDetailExpanded({ checkins: false, logs: false, unlocks: false });
    setDetailLoading(true);
    try {
      setUserDetail(await fetchWechatMiniUserDetail(accountId, userId));
    } finally {
      setDetailLoading(false);
    }
  };

  useEffect(() => {
    if (!accountId) return;
    void loadGroups();
    void loadCodes();
    void loadPoints(1);
    void loadUsers(1);
    void loadCheckins(1);
    void loadPointLogs(1);
    void loadGrowthRules();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountId]);

  const openGroupModal = (group?: WechatMiniGroup) => {
    setGroupEditing(group || null);
    setGroupName(group?.name || "");
    setGroupRemark(group?.remark || "");
    setGroupPrivileges({ ...defaultPrivileges, ...(group?.privileges || {}) });
    setGroupDuration(group?.default_duration || "permanent");
    setGroupIsDefault(Boolean(group?.is_default));
    setGroupModal(true);
  };

  const submitGroup = async () => {
    if (!accountId) return;
    const payload = {
      name: groupName,
      remark: groupRemark,
      privileges: groupPrivileges,
      default_duration: groupDuration,
      is_default: groupIsDefault,
    };
    try {
      if (groupEditing) {
        await updateWechatMiniGroup(accountId, groupEditing.id, payload);
        message.success("用户组已更新");
      } else {
        await createWechatMiniGroup(accountId, payload);
        message.success("用户组已创建");
      }
      setGroupModal(false);
      setGroupEditing(null);
      setGroupName("");
      setGroupRemark("");
      setGroupPrivileges({ ...defaultPrivileges });
      setGroupDuration("permanent");
      setGroupIsDefault(false);
      await loadGroups();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    }
  };

  const openMembers = async (group: WechatMiniGroup) => {
    if (!accountId) return;
    setMemberGroup(group);
    setMembers((await fetchWechatMiniGroupMembers(accountId, group.id)).items);
  };

  const openMemberPicker = async () => {
    if (!accountId) return;
    setPickedUsers([]);
    const data = await fetchWechatMiniUsers({ page: 1, page_size: 50 });
    setUserOptions(data.items);
    setMemberPick(true);
  };

  const submitMembers = async () => {
    if (!accountId || !memberGroup) return;
    try {
      const result = await addWechatMiniGroupMembers(
        accountId,
        memberGroup.id,
        pickedUsers,
        memberDuration
      );
      const renewed = result.renewed ? `，续期 ${result.renewed} 位` : "";
      message.success(`已添加 ${result.added} 位用户${renewed}`);
      setMemberPick(false);
      setMemberDuration("");
      await openMembers(memberGroup);
      await loadGroups();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "添加失败");
    }
  };

  const submitCode = async () => {
    if (!accountId || !codeGroup) {
      message.warning("请先选择用户组");
      return;
    }
    try {
      const code = await createWechatMiniGroupCode(accountId, codeGroup, {
        max_uses: codeMaxUses,
        expires_days: codeDays,
      });
      message.success(`兑换码 ${code.code} 已生成`);
      setCodeModal(false);
      await loadCodes();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生成失败");
    }
  };

  const submitAdjust = async () => {
    if (!accountId || !adjustUser) return;
    try {
      await adjustWechatMiniPoints(accountId, adjustUser.user_id, {
        delta: adjustDelta,
        reason: adjustReason,
      });
      message.success("积分已调整");
      setAdjustUser(null);
      setAdjustReason("");
      await loadPoints();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "调整失败");
    }
  };

  const copy = async (value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      message.success("已复制");
    } catch {
      message.warning("复制失败，请手动选择");
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card size="small">
        <Space wrap align="center">
          <Text type="secondary">小程序账号</Text>
          <Select
            style={{ width: 220 }}
            value={accountId}
            placeholder="选择小程序账号"
            onChange={(value) => setAccountId(value)}
            options={accounts.map((item) => ({ value: item.id, label: item.name }))}
          />
          <Button icon={<ReloadOutlined />} onClick={() => { void loadGroups(); void loadCodes(); void loadPoints(1); void loadUsers(1); void loadCheckins(1); void loadPointLogs(1); void loadGrowthRules(); }}>
            刷新
          </Button>
          <Paragraph type="secondary" style={{ margin: 0, fontSize: 12 }}>
            用户组用于批量管理可访问页面的人群；兑换码支持一次性与多次使用。
          </Paragraph>
        </Space>
      </Card>

      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "users",
            label: "用户档案",
            children: (
              <Card size="small" title="小程序用户档案">
                <Space style={{ marginBottom: 12 }}>
                  <Input.Search
                    placeholder="按 UID / 昵称搜索"
                    allowClear
                    onSearch={(value) => { setUserKeyword(value); void loadUsers(1, value); }}
                    style={{ width: 260 }}
                  />
                  <Text type="secondary">UID 规则：两位渠道前缀 + 五位数字，XM 为小程序渠道，GZ 为公众号渠道</Text>
                </Space>
                <Table<WechatMiniUserRow>
                  rowKey="id"
                  size="small"
                  loading={usersLoading}
                  dataSource={users}
                  pagination={false}
                  columns={[
                    {
                      title: "UID",
                      dataIndex: "uid",
                      width: 110,
                      render: (value: string, row) => (
                        <Space size={4}>
                          <Text code>{value}</Text>
                          <Tag color={row.channel === "GZ" ? "green" : "blue"}>{row.channel}</Tag>
                        </Space>
                      ),
                    },
                    {
                      title: "用户",
                      render: (_, row) => (
                        <Space>
                          <Avatar src={row.avatar_url || undefined}>{row.nickname?.slice(0, 1) || "微"}</Avatar>
                          <Text>{row.nickname || "未设置昵称"}</Text>
                        </Space>
                      ),
                    },
                    { title: "积分", dataIndex: "balance", width: 80 },
                    { title: "连续签到", dataIndex: "streak", width: 90, render: (value: number) => `${value} 天` },
                    { title: "累计签到", dataIndex: "checkin_count", width: 90, render: (value: number) => `${value} 次` },
                    {
                      title: "用户组",
                      dataIndex: "groups",
                      render: (value: string[]) => (value.length ? value.map((name) => <Tag key={name}>{name}</Tag>) : <Text type="secondary">-</Text>),
                    },
                    {
                      title: "资料",
                      dataIndex: "profile_complete",
                      width: 90,
                      render: (value: boolean) => (value ? <Tag color="green">已完善</Tag> : <Tag>待完善</Tag>),
                    },
                    {
                      title: "小程序 OpenID",
                      dataIndex: "openid_masked",
                      width: 175,
                      render: (value: string) => (value ? <Text code>{value}</Text> : <Text type="secondary">-</Text>),
                    },
                    { title: "登录次数", dataIndex: "login_count", width: 90 },
                    {
                      title: "最近登录",
                      dataIndex: "last_login_at",
                      width: 165,
                      render: (value: string | null) => (value ? formatDateTime(value) : "-"),
                    },
                    {
                      title: "操作",
                      width: 90,
                      render: (_, row) => (
                        <Button size="small" onClick={() => void openUserDetail(row.id)}>档案</Button>
                      ),
                    },
                  ]}
                />
                <div style={{ marginTop: 12, textAlign: "right" }}>
                  <Pagination
                    size="small"
                    current={userPage}
                    pageSize={10}
                    total={userTotal}
                    onChange={(page) => void loadUsers(page)}
                  />
                </div>
              </Card>
            ),
          },
          {
            key: "checkins",
            label: "签到记录",
            children: (
              <Card size="small" title="签到记录">
                <Space style={{ marginBottom: 12 }}>
                  <Input.Search
                    placeholder="按 UID / 昵称搜索"
                    allowClear
                    onSearch={(value) => { setCheckinKeyword(value); void loadCheckins(1, value); }}
                    style={{ width: 260 }}
                  />
                </Space>
                <Table<WechatMiniCheckinRow>
                  rowKey="id"
                  size="small"
                  dataSource={checkins}
                  pagination={false}
                  columns={[
                    { title: "UID", dataIndex: "uid", width: 110, render: (value: string) => <Text code>{value}</Text> },
                    { title: "用户", dataIndex: "nickname", render: (value: string) => value || "未设置昵称" },
                    {
                      title: "签到日期",
                      dataIndex: "date",
                      width: 140,
                      render: (value: string, row) => (
                        <Space size={6}>
                          <span>{value}</span>
                          {row.makeup ? <Tag color="orange">补签</Tag> : null}
                        </Space>
                      ),
                    },
                    { title: "积分", dataIndex: "points", width: 80 },
                    { title: "签到时间", dataIndex: "created_at", width: 170, render: (value: string | null) => (value ? formatDateTime(value) : "-") },
                  ]}
                />
                <div style={{ marginTop: 12, textAlign: "right" }}>
                  <Pagination
                    size="small"
                    current={checkinPage}
                    pageSize={10}
                    total={checkinTotal}
                    onChange={(page) => void loadCheckins(page)}
                  />
                </div>
              </Card>
            ),
          },
          {
            key: "point-logs",
            label: "积分流水",
            children: (
              <Card size="small" title="积分流水">
                <Space style={{ marginBottom: 12 }}>
                  <Input.Search
                    placeholder="按 UID / 昵称搜索"
                    allowClear
                    onSearch={(value) => { setLogKeyword(value); void loadPointLogs(1, value); }}
                    style={{ width: 260 }}
                  />
                </Space>
                <Table<WechatMiniPointLogRow>
                  rowKey="id"
                  size="small"
                  dataSource={pointLogs}
                  pagination={false}
                  columns={[
                    { title: "UID", dataIndex: "uid", width: 110, render: (value: string) => <Text code>{value}</Text> },
                    { title: "用户", dataIndex: "nickname", render: (value: string) => value || "未设置昵称" },
                    {
                      title: "变动",
                      dataIndex: "delta",
                      width: 90,
                      render: (value: number) => <Text type={value >= 0 ? "success" : "danger"}>{value > 0 ? `+${value}` : value}</Text>,
                    },
                    { title: "变动后余额", dataIndex: "balance_after", width: 110 },
                    { title: "原因", dataIndex: "reason", render: (value: string) => value || "-" },
                    { title: "时间", dataIndex: "created_at", width: 170, render: (value: string | null) => (value ? formatDateTime(value) : "-") },
                  ]}
                />
                <div style={{ marginTop: 12, textAlign: "right" }}>
                  <Pagination
                    size="small"
                    current={logPage}
                    pageSize={10}
                    total={logTotal}
                    onChange={(page) => void loadPointLogs(page)}
                  />
                </div>
              </Card>
            ),
          },
          {
            key: "groups",
            label: `用户组 (${groups.length})`,
            children: (
              <Card size="small">
                <Space style={{ marginBottom: 12 }}>
                  <Button type="primary" icon={<PlusOutlined />} onClick={() => openGroupModal()}>
                    新建用户组
                  </Button>
                  <Button
                    onClick={async () => {
                      if (!accountId) return;
                      try {
                        const result = await backfillWechatMiniGroupMembers(accountId);
                        message.success(`已补入 ${result.added} 位用户，修正 ${result.active_fixed} 个生效组`);
                        await loadGroups();
                      } catch (error) {
                        message.error(error instanceof Error ? error.message : "补入失败");
                      }
                    }}
                  >
                    补入未分组用户
                  </Button>
                  <Button
                    onClick={() => {
                      if (!accountId) return;
                      Modal.confirm({
                        title: "按扫码来源重新分组？",
                        content:
                          "将依据用户最近一次扫码渠道套用进入来源规则，重新设置其生效用户组。无扫码记录或未命中规则的用户保持不变。",
                        onOk: async () => {
                          try {
                            const result = await regroupWechatMiniGroupsBySource(accountId);
                            message.success(
                              `匹配 ${result.matched} 人，切换 ${result.switched} 人，跳过 ${result.skipped} 人`
                            );
                            await loadGroups();
                          } catch (error) {
                            message.error(error instanceof Error ? error.message : "重新分组失败");
                          }
                        },
                      });
                    }}
                  >
                    按扫码来源重新分组
                  </Button>
                </Space>
                <Table<WechatMiniGroup>
                  rowKey="id"
                  size="small"
                  loading={groupsLoading}
                  dataSource={groups}
                  pagination={false}
                  columns={[
                    {
                      title: "名称",
                      dataIndex: "name",
                      render: (value: string, row) => (
                        <Space size={4}>
                          <span>{value}</span>
                          {row.is_default ? <Tag color="green">默认</Tag> : null}
                        </Space>
                      ),
                    },
                    { title: "备注", dataIndex: "remark" },
                    {
                      title: "特权",
                      width: 220,
                      render: (_, row) => (
                        <Space wrap size={4}>
                          {row.privileges?.skip_ad ? <Tag color="purple">免广告</Tag> : null}
                          {Number(row.privileges?.point_multiplier || 1) > 1 ? (
                            <Tag color="gold">积分 ×{row.privileges.point_multiplier}</Tag>
                          ) : null}
                          {row.privileges?.badge ? <Tag color="magenta">{row.privileges.badge}</Tag> : null}
                          {!row.privileges?.skip_ad &&
                          Number(row.privileges?.point_multiplier || 1) <= 1 &&
                          !row.privileges?.badge ? (
                            <Text type="secondary">-</Text>
                          ) : null}
                        </Space>
                      ),
                    },
                    {
                      title: "默认时效",
                      dataIndex: "default_duration",
                      width: 100,
                      render: (value: string) =>
                        DURATION_OPTIONS.find((item) => item.value === value)?.label || "永久",
                    },
                    { title: "成员", dataIndex: "member_count", width: 90 },
                    { title: "创建时间", dataIndex: "created_at", render: (value: string | null) => (value ? formatDateTime(value) : "-") },
                    {
                      title: "操作",
                      width: 260,
                      render: (_, row) => (
                        <Space>
                          <Button size="small" onClick={() => openGroupModal(row)}>编辑</Button>
                          <Button size="small" onClick={() => void openMembers(row)}>成员</Button>
                          <Button size="small" onClick={() => { setCodeGroup(row.id); setTab("codes"); void loadCodes(row.id); }}>兑换码</Button>
                          <Button
                            size="small"
                            danger
                            onClick={() => {
                              Modal.confirm({
                                title: `删除用户组「${row.name}」？`,
                                content: "成员与兑换码会一并删除。",
                                onOk: async () => {
                                  if (!accountId) return;
                                  await deleteWechatMiniGroup(accountId, row.id);
                                  await loadGroups();
                                },
                              });
                            }}
                          >
                            删除
                          </Button>
                        </Space>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          },
          {
            key: "codes",
            label: "兑换码",
            children: (
              <Card size="small">
                <Space wrap style={{ marginBottom: 12 }}>
                  <Select
                    style={{ width: 220 }}
                    placeholder="全部用户组"
                    allowClear
                    value={codeGroup}
                    onChange={(value) => { setCodeGroup(value); void loadCodes(value); }}
                    options={groups.map((item) => ({ value: item.id, label: item.name }))}
                  />
                  <Button type="primary" icon={<PlusOutlined />} disabled={!codeGroup} onClick={() => setCodeModal(true)}>
                    生成兑换码
                  </Button>
                </Space>
                <Table<WechatMiniGroupCode>
                  rowKey="id"
                  size="small"
                  dataSource={codes}
                  pagination={false}
                  columns={[
                    {
                      title: "兑换码",
                      dataIndex: "code",
                      render: (value: string) => (
                        <Space>
                          <Text code>{value}</Text>
                          <Button size="small" type="text" icon={<CopyOutlined />} onClick={() => void copy(value)} />
                        </Space>
                      ),
                    },
                    { title: "用户组", dataIndex: "group_name" },
                    { title: "已用/上限", render: (_, row) => `${row.used_count} / ${row.max_uses}`, width: 110 },
                    {
                      title: "过期时间",
                      dataIndex: "expires_at",
                      render: (value: string | null) => (value ? formatDateTime(value) : "永久"),
                    },
                    {
                      title: "状态",
                      width: 100,
                      render: (_, row) => (
                        <Tag color={row.used_count >= row.max_uses ? "default" : "green"}>
                          {row.used_count >= row.max_uses ? "已用完" : "可用"}
                        </Tag>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          },
          {
            key: "points",
            label: "积分",
            children: (
              <Card size="small">
                <Space style={{ marginBottom: 12 }}>
                  <Input.Search
                    placeholder="按昵称搜索"
                    allowClear
                    onSearch={(value) => { setPointKeyword(value); void loadPoints(1, value); }}
                    style={{ width: 240 }}
                  />
                </Space>
                <Table<WechatMiniPointUser>
                  rowKey="user_id"
                  size="small"
                  dataSource={points}
                  pagination={false}
                  columns={[
                    {
                      title: "用户",
                      render: (_, row) => (
                        <Space>
                          <Avatar src={row.avatar_url || undefined}>{row.nickname?.slice(0, 1) || "微"}</Avatar>
                          <Space direction="vertical" size={0}>
                            <Text>{row.nickname || row.subject}</Text>
                            <Text type="secondary" style={{ fontSize: 11 }}>{row.subject}</Text>
                          </Space>
                        </Space>
                      ),
                    },
                    { title: "积分", dataIndex: "balance", width: 100 },
                    { title: "累计获得", dataIndex: "total_earned", width: 110 },
                    {
                      title: "操作",
                      width: 120,
                      render: (_, row) => (
                        <Button size="small" onClick={() => { setAdjustUser(row); setAdjustDelta(1); }}>调整</Button>
                      ),
                    },
                  ]}
                />
                <div style={{ marginTop: 12, textAlign: "right" }}>
                  <Pagination
                    size="small"
                    current={pointPage}
                    pageSize={10}
                    total={pointTotal}
                    onChange={(page) => void loadPoints(page)}
                  />
                </div>
              </Card>
            ),
          },
          {
            key: "rules",
            label: "积分规则",
            children: (
              <Card size="small" title="签到与奖励规则">
                <Space direction="vertical" size={12} style={{ maxWidth: 560 }}>
                  <Space>
                    <Text style={{ width: 140 }}>每日签到积分</Text>
                    <InputNumber
                      min={0}
                      max={1000}
                      value={growthRules?.checkin_points}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, checkin_points: Number(value || 0) } : prev))}
                    />
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>连续签到额外积分</Text>
                    <InputNumber
                      min={0}
                      max={1000}
                      value={growthRules?.streak_bonus}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, streak_bonus: Number(value || 0) } : prev))}
                    />
                    <Text type="secondary">每多连续一天增加的积分</Text>
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>连签加成上限天数</Text>
                    <InputNumber
                      min={1}
                      max={365}
                      value={growthRules?.streak_bonus_max_days}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, streak_bonus_max_days: Number(value || 1) } : prev))}
                    />
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>上传审核通过积分</Text>
                    <InputNumber
                      min={0}
                      max={1000}
                      value={growthRules?.upload_points}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, upload_points: Number(value || 0) } : prev))}
                    />
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>在线取件奖励积分</Text>
                    <InputNumber
                      min={0}
                      max={1000}
                      value={growthRules?.pickup_points}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, pickup_points: Number(value || 0) } : prev))}
                    />
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>在线取件每日奖励次数</Text>
                    <InputNumber
                      min={1}
                      max={100}
                      value={growthRules?.pickup_limit}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, pickup_limit: Number(value || 1) } : prev))}
                    />
                    <Text type="secondary">每次取件自动到账</Text>
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>邀请好友积分</Text>
                    <InputNumber
                      min={0}
                      max={1000}
                      value={growthRules?.invite_points}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, invite_points: Number(value || 0) } : prev))}
                    />
                    <Text type="secondary">每位好友仅奖励一次</Text>
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>可补签天数</Text>
                    <InputNumber
                      min={1}
                      max={31}
                      value={growthRules?.makeup_days}
                      onChange={(value) => setGrowthRules((prev) => (prev ? { ...prev, makeup_days: Number(value || 7) } : prev))}
                    />
                    <Text type="secondary">用户可补签最近多少天内的漏签</Text>
                  </Space>
                  <Space>
                    <Text style={{ width: 140 }}>积分体验用户组</Text>
                    <Select
                      allowClear
                      placeholder="未配置"
                      style={{ width: 220 }}
                      value={(growthRules as { trial_group_id?: number } | null)?.trial_group_id || undefined}
                      onChange={(value) =>
                        setGrowthRules((prev) =>
                          prev ? ({ ...prev, trial_group_id: Number(value || 0) } as typeof prev) : prev
                        )
                      }
                      options={groups.map((group) => ({ value: group.id, label: group.name }))}
                    />
                    <Text type="secondary">兑换「用户组体验 7 天」时授予该组</Text>
                  </Space>
                  <Button type="primary" loading={rulesSaving} onClick={() => void saveGrowthRules()}>
                    保存规则
                  </Button>
                </Space>
                <Divider />
                <Space style={{ marginBottom: 12 }} wrap>
                  <Text strong>进入来源绑定用户组</Text>
                  <Button size="small" icon={<PlusOutlined />} onClick={() => addEntryRule()}>
                    新增规则
                  </Button>
                  <Button size="small" onClick={() => addEntryRule({ name: "参数码进入", source: "scene", match: "" })}>
                    参数码进入
                  </Button>
                  <Button size="small" onClick={() => addEntryRule({ name: "搜索进入", source: "launch", match: ENTRY_LAUNCH_SEARCH_VALUES.join(",") })}>
                    搜索进入
                  </Button>
                  <Button size="small" onClick={() => addEntryRule({ name: "扫码进入", source: "launch", match: ENTRY_LAUNCH_SCAN_VALUES.join(",") })}>
                    扫码进入
                  </Button>
                  <Button size="small" onClick={() => addEntryRule({ name: "兜底进入", source: "any", match: "" })}>
                    兜底
                  </Button>
                </Space>
                <Text type="secondary">
                  按顺序匹配小程序进入来源，命中后自动把用户加入指定用户组；未命中则加入默认用户组。
                </Text>
                <Table<WechatMiniEntryGroupRule>
                  rowKey="id"
                  size="small"
                  pagination={false}
                  style={{ marginTop: 12, maxWidth: 960 }}
                  dataSource={growthRules?.entry_group_rules || []}
                  locale={{ emptyText: "尚未配置进入来源规则" }}
                  columns={[
                    {
                      title: "规则名",
                      dataIndex: "name",
                      width: 160,
                      render: (value: string, row) => (
                        <Input
                          size="small"
                          value={value}
                          onChange={(event) => updateEntryRule(row.id, { name: event.target.value })}
                        />
                      ),
                    },
                    {
                      title: "来源",
                      dataIndex: "source",
                      width: 150,
                      render: (value: WechatMiniEntryGroupSource, row) => (
                        <Select
                          size="small"
                          value={value}
                          style={{ width: 132 }}
                          options={ENTRY_SOURCE_OPTIONS}
                          onChange={(next) =>
                            updateEntryRule(row.id, {
                              source: next as WechatMiniEntryGroupSource,
                              match: "",
                            })
                          }
                        />
                      ),
                    },
                    {
                      title: "匹配值",
                      dataIndex: "match",
                      render: (value: string, row) => {
                        if (row.source === "launch") {
                          return (
                            <Select
                              mode="multiple"
                              size="small"
                              value={splitEntryMatch(value)}
                              options={ENTRY_LAUNCH_SCENE_OPTIONS}
                              placeholder={ENTRY_SOURCE_PLACEHOLDER.launch}
                              style={{ minWidth: 260 }}
                              maxTagCount="responsive"
                              allowClear
                              showSearch
                              optionFilterProp="label"
                              onChange={(next) =>
                                updateEntryRule(row.id, { match: (next as string[]).join(",") })
                              }
                            />
                          );
                        }
                        return (
                          <Input
                            size="small"
                            value={row.source === "any" ? "" : value}
                            disabled={row.source === "any"}
                            placeholder={ENTRY_SOURCE_PLACEHOLDER[row.source]}
                            onChange={(event) => updateEntryRule(row.id, { match: event.target.value })}
                          />
                        );
                      },
                    },
                    {
                      title: "绑定用户组",
                      dataIndex: "group_id",
                      width: 170,
                      render: (value: number, row) => (
                        <Select
                          size="small"
                          style={{ width: 150 }}
                          placeholder="选择用户组"
                          value={value || undefined}
                          options={groups.map((group) => ({ value: group.id, label: group.name }))}
                          onChange={(next) => updateEntryRule(row.id, { group_id: Number(next || 0) })}
                        />
                      ),
                    },
                    {
                      title: "启用",
                      dataIndex: "enabled",
                      width: 70,
                      render: (value: boolean, row) => (
                        <Switch
                          size="small"
                          checked={value}
                          onChange={(checked) => updateEntryRule(row.id, { enabled: checked })}
                        />
                      ),
                    },
                    {
                      title: "",
                      width: 60,
                      render: (_: unknown, row) => (
                        <Button type="link" danger size="small" onClick={() => removeEntryRule(row.id)}>
                          删除
                        </Button>
                      ),
                    },
                  ]}
                />
                <Button type="primary" style={{ marginTop: 12 }} loading={rulesSaving} onClick={() => void saveGrowthRules()}>
                  保存进入绑定规则
                </Button>
                <Divider />
                <Space style={{ marginBottom: 12 }}>
                  <Text strong>自定义任务</Text>
                  <Button
                    size="small"
                    icon={<PlusOutlined />}
                    onClick={() => {
                      setTaskDraft({ title: "", desc: "", icon: "🎯", points: 1, group_ids: [], enabled: true });
                      setTaskModal(true);
                    }}
                  >
                    新增任务
                  </Button>
                  <Text type="secondary">任务仅在勾选的用户组内展示；不选表示所有用户可见</Text>
                </Space>
                <Table<WechatMiniCustomTask>
                  rowKey={(row) => row.id || row.title}
                  size="small"
                  pagination={false}
                  dataSource={growthRules?.custom_tasks || []}
                  columns={[
                    {
                      title: "图标",
                      dataIndex: "icon",
                      width: 70,
                      render: (value: string) => <span style={{ fontSize: 18 }}>{value || "🎯"}</span>,
                    },
                    { title: "标题", dataIndex: "title" },
                    { title: "描述", dataIndex: "desc" },
                    { title: "积分", dataIndex: "points", width: 80 },
                    {
                      title: "限定用户组",
                      width: 200,
                      render: (_, row) =>
                        (row.group_ids || [])
                          .map((id) => groups.find((group) => group.id === id)?.name || `#${id}`)
                          .join("、") || "全部",
                    },
                    {
                      title: "状态",
                      dataIndex: "enabled",
                      width: 80,
                      render: (value: boolean) => (value === false ? <Tag>停用</Tag> : <Tag color="green">启用</Tag>),
                    },
                    {
                      title: "操作",
                      width: 120,
                      render: (_, row) => (
                        <Space>
                          <Button
                            size="small"
                            onClick={() => {
                              setTaskDraft({ ...row, group_ids: [...(row.group_ids || [])] });
                              setTaskModal(true);
                            }}
                          >
                            编辑
                          </Button>
                          <Button
                            size="small"
                            danger
                            onClick={() =>
                              setGrowthRules((prev) =>
                                prev
                                  ? {
                                      ...prev,
                                      custom_tasks: (prev.custom_tasks || []).filter((item) => item.id !== row.id),
                                    }
                                  : prev
                              )
                            }
                          >
                            删除
                          </Button>
                        </Space>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          },
          {
            key: "tasks",
            label: "任务策略",
            children: <WechatMiniTasksPage embedded />,
          },
          {
            key: "shop",
            label: "兑换商城",
            children: (
              <Card
                size="small"
                title="积分兑换商城"
                extra={
                  <Space>
                    <Button icon={<PlusOutlined />} onClick={() => openShopItem()}>
                      新增商品
                    </Button>
                    <Button type="primary" loading={rulesSaving} onClick={() => void saveGrowthRules()}>
                      保存商城
                    </Button>
                  </Space>
                }
              >
                <Paragraph type="secondary">
                  可新增商品并绑定兑换能力；用户组体验商品需绑定具体用户组。积分兑换后会记录在用户积分流水中。
                </Paragraph>
                <Table<WechatMiniSpendItem>
                  rowKey="id"
                  size="small"
                  pagination={false}
                  scroll={{ x: 1080 }}
                  dataSource={growthRules?.spend_items || []}
                  columns={[
                    {
                      title: "商品",
                      width: 170,
                      render: (_, row) => (
                        <Input
                          value={row.name}
                          maxLength={32}
                          onChange={(event) => patchSpendItem(row.id, { name: event.target.value })}
                        />
                      ),
                    },
                    {
                      title: "类型",
                      width: 130,
                      render: (_, row) => (
                        <Tag>{SPEND_CATEGORY_OPTIONS.find((item) => item.value === row.category)?.label || row.category}</Tag>
                      ),
                    },
                    {
                      title: "绑定用户组",
                      width: 150,
                      render: (_, row) =>
                        row.category === "group" ? (
                          <Text>{groups.find((group) => group.id === row.group_id)?.name || "未绑定"}</Text>
                        ) : (
                          <Text type="secondary">-</Text>
                        ),
                    },
                    {
                      title: "说明",
                      width: 200,
                      render: (_, row) => (
                        <Input
                          value={row.desc}
                          maxLength={80}
                          onChange={(event) => patchSpendItem(row.id, { desc: event.target.value })}
                        />
                      ),
                    },
                    {
                      title: "积分",
                      width: 110,
                      render: (_, row) => (
                        <InputNumber
                          min={0}
                          max={100000}
                          style={{ width: 90 }}
                          value={row.cost}
                          onChange={(value) => patchSpendItem(row.id, { cost: Number(value || 0) })}
                        />
                      ),
                    },
                    {
                      title: "单位",
                      width: 70,
                      render: (_, row) => <Text type="secondary">{row.unit}</Text>,
                    },
                    {
                      title: "上架",
                      width: 70,
                      render: (_, row) => (
                        <Switch
                          checked={row.enabled !== false}
                          onChange={(checked) => patchSpendItem(row.id, { enabled: checked })}
                        />
                      ),
                    },
                    {
                      title: "操作",
                      width: 140,
                      render: (_, row) => (
                        <Space>
                          <Button size="small" onClick={() => openShopItem(row)}>
                            编辑
                          </Button>
                          <Button size="small" danger onClick={() => removeShopItem(row.id)}>
                            删除
                          </Button>
                        </Space>
                      ),
                    },
                  ]}
                />
              </Card>
            ),
          },
        ]}
      />

      <Modal
        title={taskDraft.id ? "编辑任务" : "新增任务"}
        open={taskModal}
        onCancel={() => setTaskModal(false)}
        onOk={() => {
          if (!taskDraft.title.trim()) {
            message.warning("请填写任务标题");
            return;
          }
          setGrowthRules((prev) => {
            if (!prev) return prev;
            const list = [...(prev.custom_tasks || [])];
            const index = taskDraft.id ? list.findIndex((item) => item.id === taskDraft.id) : -1;
            if (index >= 0) list[index] = { ...taskDraft };
            else list.push({ ...taskDraft });
            return { ...prev, custom_tasks: list };
          });
          setTaskModal(false);
        }}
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
            <Text>任务图标</Text>
            <Input
              placeholder="如 🎯"
              maxLength={4}
              style={{ width: 96 }}
              value={taskDraft.icon}
              onChange={(event) => setTaskDraft((prev) => ({ ...prev, icon: event.target.value }))}
            />
            <Text type="secondary">支持 Emoji，显示在任务列表左侧</Text>
          </Space>
          <Space>
            <Text>奖励积分</Text>
            <InputNumber
              min={0}
              max={1000}
              value={taskDraft.points}
              onChange={(value) => setTaskDraft((prev) => ({ ...prev, points: Number(value || 0) }))}
            />
            <Text>启用</Text>
            <Switch
              checked={taskDraft.enabled !== false}
              onChange={(checked) => setTaskDraft((prev) => ({ ...prev, enabled: checked }))}
            />
          </Space>
          <Select
            mode="multiple"
            allowClear
            style={{ width: "100%" }}
            placeholder="限定用户组（不选表示全部用户）"
            value={taskDraft.group_ids || []}
            onChange={(value: number[]) => setTaskDraft((prev) => ({ ...prev, group_ids: value }))}
            options={groups.map((group) => ({ value: group.id, label: group.name }))}
          />
          <Text type="secondary">保存任务后需要点击上方「保存规则」生效</Text>
        </Space>
      </Modal>

      <Modal
        title={shopDraft.id ? "编辑商品" : "新增商品"}
        open={shopModal}
        onCancel={() => setShopModal(false)}
        onOk={submitShopItem}
        okText="确定"
        width={560}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <div>
            <Text strong>兑换类型</Text>
            <Select
              style={{ width: "100%", marginTop: 6 }}
              value={shopDraft.category}
              options={SPEND_CATEGORY_OPTIONS}
              onChange={(value) =>
                setShopDraft((prev) => ({
                  ...prev,
                  category: value,
                  unit: SPEND_CATEGORY_UNITS[value] || prev.unit,
                  group_id: value === "group" ? prev.group_id || groups[0]?.id || 0 : 0,
                  days: value === "group" ? prev.days || 7 : 0,
                  unlock_validity: value === "unlock" ? prev.unlock_validity || "permanent" : undefined,
                }))
              }
            />
          </div>
          <Input
            placeholder="商品名称"
            maxLength={32}
            value={shopDraft.name}
            onChange={(event) => setShopDraft((prev) => ({ ...prev, name: event.target.value }))}
          />
          <Input
            placeholder="商品说明（可选）"
            maxLength={80}
            value={shopDraft.desc}
            onChange={(event) => setShopDraft((prev) => ({ ...prev, desc: event.target.value }))}
          />
          <Space>
            <Text>所需积分</Text>
            <InputNumber
              min={0}
              max={100000}
              value={shopDraft.cost}
              onChange={(value) => setShopDraft((prev) => ({ ...prev, cost: Number(value || 0) }))}
            />
            <Text>单位</Text>
            <Input
              style={{ width: 80 }}
              maxLength={8}
              disabled={shopDraft.category === "group"}
              value={shopDraft.unit}
              onChange={(event) => setShopDraft((prev) => ({ ...prev, unit: event.target.value }))}
            />
            <Text>上架</Text>
            <Switch
              checked={shopDraft.enabled !== false}
              onChange={(checked) => setShopDraft((prev) => ({ ...prev, enabled: checked }))}
            />
          </Space>
          {shopDraft.category === "unlock" ? (
            <div>
              <Text strong>解锁次数有效期</Text>
              <Select
                style={{ width: "100%", marginTop: 6 }}
                value={shopDraft.unlock_validity || "permanent"}
                options={[
                  { value: "permanent", label: "永久有效" },
                  { value: "day", label: "仅限当日（次日 00:00 失效）" },
                ]}
                onChange={(value) => setShopDraft((prev) => ({ ...prev, unlock_validity: value }))}
              />
            </div>
          ) : null}
          {shopDraft.category === "group" ? (
            <Space wrap>
              <Text>绑定用户组</Text>
              <Select
                style={{ width: 220 }}
                value={shopDraft.group_id || undefined}
                placeholder="选择用户组"
                options={groups.map((group) => ({ value: group.id, label: group.name }))}
                onChange={(value: number) => setShopDraft((prev) => ({ ...prev, group_id: value }))}
              />
              <Text>体验天数</Text>
              <InputNumber
                min={1}
                max={365}
                value={shopDraft.days || 7}
                onChange={(value) => setShopDraft((prev) => ({ ...prev, days: Number(value || 7) }))}
              />
            </Space>
          ) : null}
          <Text type="secondary">保存商品后需要点击上方「保存商城」生效</Text>
        </Space>
      </Modal>

      <Modal
        title={groupEditing ? `编辑用户组 · ${groupEditing.name}` : "新建用户组"}
        open={groupModal}
        width={560}
        onCancel={() => setGroupModal(false)}
        onOk={() => void submitGroup()}
        okText={groupEditing ? "保存" : "创建"}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Input placeholder="用户组名称" value={groupName} maxLength={64} onChange={(event) => setGroupName(event.target.value)} />
          <Input placeholder="备注（可选）" value={groupRemark} maxLength={255} onChange={(event) => setGroupRemark(event.target.value)} />
          <Space wrap>
            <Text>默认时效</Text>
            <Select
              style={{ width: 140 }}
              value={groupDuration}
              onChange={setGroupDuration}
              options={DURATION_OPTIONS}
            />
            <Text type="secondary">新成员与兑换码默认有效期</Text>
          </Space>
          <Space wrap>
            <Switch checked={groupIsDefault} onChange={setGroupIsDefault} />
            <Text>设为默认组</Text>
            <Text type="secondary">新用户登录后自动加入该组</Text>
          </Space>
          <Space wrap>
            <Switch
              checked={groupPrivileges.skip_ad}
              onChange={(checked) => setGroupPrivileges((prev) => ({ ...prev, skip_ad: checked }))}
            />
            <Text>免广告解锁</Text>
            <Text type="secondary">开启后组成员解锁无需观看激励视频</Text>
          </Space>
          <Space wrap>
            <Text>积分倍率</Text>
            <InputNumber
              min={1}
              max={5}
              step={0.1}
              value={groupPrivileges.point_multiplier}
              onChange={(value) => setGroupPrivileges((prev) => ({ ...prev, point_multiplier: Number(value || 1) }))}
            />
            <Text type="secondary">签到与任务积分按倍率发放</Text>
          </Space>
          <Input
            placeholder="专属徽章文字（可选，最多 16 字）"
            value={groupPrivileges.badge}
            maxLength={16}
            onChange={(event) => setGroupPrivileges((prev) => ({ ...prev, badge: event.target.value }))}
          />
        </Space>
      </Modal>

      <Modal
        title="生成兑换码"
        open={codeModal}
        onCancel={() => setCodeModal(false)}
        onOk={() => void submitCode()}
        okText="生成"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space>
            <Text>可用次数</Text>
            <InputNumber min={1} max={100000} value={codeMaxUses} onChange={(value) => setCodeMaxUses(value || 1)} />
            <Text type="secondary">1 为一次性码，大于 1 为多人可用</Text>
          </Space>
          <Space>
            <Text>有效天数</Text>
            <InputNumber min={0} max={3650} value={codeDays} onChange={(value) => setCodeDays(value || 0)} />
            <Text type="secondary">0 表示永久有效</Text>
          </Space>
        </Space>
      </Modal>

      <Modal
        title={`调整积分 · ${adjustUser?.nickname || adjustUser?.subject || ""}`}
        open={Boolean(adjustUser)}
        onCancel={() => setAdjustUser(null)}
        onOk={() => void submitAdjust()}
        okText="保存"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space>
            <Text>变更值</Text>
            <InputNumber value={adjustDelta} onChange={(value) => setAdjustDelta(Number(value || 0))} />
            <Text type="secondary">正数增加，负数扣减</Text>
          </Space>
          <Input placeholder="原因（可选）" value={adjustReason} maxLength={64} onChange={(event) => setAdjustReason(event.target.value)} />
        </Space>
      </Modal>

      <Drawer
        width={440}
        title={`成员 · ${memberGroup?.name || ""}`}
        open={Boolean(memberGroup)}
        onClose={() => setMemberGroup(null)}
        extra={<Button type="primary" onClick={() => void openMemberPicker()}>添加成员</Button>}
      >
        <Descriptions size="small" column={1} items={[{ key: "count", label: "成员数", children: members.length }]} />
        <List
          style={{ marginTop: 12 }}
          dataSource={members}
          locale={{ emptyText: "暂无成员" }}
          renderItem={(item) => (
            <List.Item
              actions={[
                <Select
                  key="duration"
                  size="small"
                  style={{ width: 104 }}
                  value={item.permanent ? "permanent" : undefined}
                  placeholder="设置时限"
                  options={DURATION_OPTIONS}
                  onChange={async (value: string) => {
                    if (!accountId || !memberGroup) return;
                    try {
                      await updateWechatMiniGroupMember(accountId, memberGroup.id, item.id, value);
                      message.success("成员时限已更新");
                      await openMembers(memberGroup);
                    } catch (error) {
                      message.error(error instanceof Error ? error.message : "更新失败");
                    }
                  }}
                />,
                <Button
                  key="remove"
                  size="small"
                  danger
                  onClick={async () => {
                    if (!accountId || !memberGroup) return;
                    await removeWechatMiniGroupMember(accountId, memberGroup.id, item.id);
                    await openMembers(memberGroup);
                    await loadGroups();
                  }}
                >
                  移除
                </Button>,
              ]}
            >
              <List.Item.Meta
                avatar={<Avatar src={item.avatar_url || undefined}>{item.nickname?.slice(0, 1) || "微"}</Avatar>}
                title={item.nickname || item.subject}
                description={`加入于 ${item.joined_at ? formatDateTime(item.joined_at) : "-"} · ${
                  item.permanent ? "永久" : item.expires_at ? `至 ${item.expires_at}` : "永久"
                }`}
              />
            </List.Item>
          )}
        />
      </Drawer>

      <Drawer
        width={520}
        title={userDetail ? `用户档案 · ${userDetail.uid}` : "用户档案"}
        open={Boolean(userDetail) || detailLoading}
        onClose={() => setUserDetail(null)}
      >
        {userDetail ? (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Space size={12}>
              <Avatar size={48} src={userDetail.avatar_url || undefined}>
                {userDetail.nickname?.slice(0, 1) || "微"}
              </Avatar>
              <Space direction="vertical" size={2}>
                <Space>
                  <Text strong>{userDetail.nickname || "未设置昵称"}</Text>
                  <Tag color={userDetail.channel === "GZ" ? "green" : "blue"}>{userDetail.channel === "GZ" ? "公众号渠道" : "小程序渠道"}</Tag>
                  {userDetail.is_reviewer ? <Tag color="orange">审核员</Tag> : null}
                </Space>
                <Text type="secondary">注册 {formatDateTime(userDetail.created_at || "")} · 最近登录 {formatDateTime(userDetail.last_login_at || "")}</Text>
              </Space>
            </Space>
            <Descriptions
              size="small"
              column={2}
              bordered
              items={[
                { key: "uid", label: "UID", children: <Text code>{userDetail.uid}</Text> },
                { key: "login", label: "登录次数", children: userDetail.login_count },
                { key: "balance", label: "当前积分", children: userDetail.points.balance },
                { key: "earned", label: "累计获得", children: userDetail.points.total_earned },
                { key: "streak", label: "连续签到", children: `${userDetail.points.streak} 天` },
                { key: "today", label: "今日签到", children: userDetail.points.today_checked ? <Tag color="green">已签到</Tag> : <Tag>未签到</Tag> },
                {
                  key: "groups",
                  label: "用户组",
                  span: 2,
                  children: userDetail.groups.length
                    ? userDetail.groups.map((group) => (
                        <Tag key={group.id} color={group.id === userDetail.active_group_id ? "blue" : undefined}>
                          {group.name}
                          {group.id === userDetail.active_group_id ? " · 当前" : ""}
                        </Tag>
                      ))
                    : <Text type="secondary">未加入用户组</Text>,
                },
                {
                  key: "mini-openid",
                  label: "小程序 OpenID",
                  children: userDetail.openid_masked ? <Text code>{userDetail.openid_masked}</Text> : <Text type="secondary">-</Text>,
                },
                {
                  key: "unionid",
                  label: "UnionID",
                  children: userDetail.unionid_masked ? <Text code>{userDetail.unionid_masked}</Text> : <Text type="secondary">-</Text>,
                },
                {
                  key: "official",
                  label: "公众号关注与 OpenID",
                  span: 2,
                  children: userDetail.official_follow?.length ? (
                    <Space wrap size={4}>
                      {userDetail.official_follow.map((item) => (
                        <Tag key={item.account_id} color={item.subscribed ? "green" : undefined}>
                          {item.name} · {item.subscribed ? "已关注" : "未关注"}
                          {item.openid_masked ? ` · ${item.openid_masked}` : ""}
                        </Tag>
                      ))}
                    </Space>
                  ) : (
                    <Text type="secondary">暂无绑定公众号</Text>
                  ),
                },
              ]}
            />
            {userDetail.custom_fields?.length ? (
              <Card size="small" title={`自定义资料${userDetail.profile_complete ? " · 已完善" : ""}`}>
                <Descriptions
                  size="small"
                  column={1}
                  bordered
                  items={userDetail.custom_fields.map((field) => ({
                    key: field.key,
                    label: field.label,
                    children: field.value || <Text type="secondary">未填写</Text>,
                  }))}
                />
              </Card>
            ) : null}
            <Card size="small" title={`签到记录 (${userDetail.checkins.length})`}>
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={detailExpanded.checkins ? userDetail.checkins : userDetail.checkins.slice(0, 15)}
                columns={[
                  {
                    title: "日期",
                    dataIndex: "date",
                    width: 140,
                    render: (value: string, row) => (
                      <Space size={6}>
                        <span>{value}</span>
                        {row.makeup ? <Tag color="orange">补签</Tag> : null}
                      </Space>
                    ),
                  },
                  { title: "积分", dataIndex: "points", width: 70 },
                  { title: "时间", dataIndex: "created_at", render: (value: string | null) => (value ? formatDateTime(value) : "-") },
                ]}
              />
              {userDetail.checkins.length > 15 ? (
                <Button type="link" size="small" onClick={() => setDetailExpanded((prev) => ({ ...prev, checkins: !prev.checkins }))}>
                  {detailExpanded.checkins ? "收起" : `查看更多（共 ${userDetail.checkins.length} 条）`}
                </Button>
              ) : null}
            </Card>
            <Card size="small" title={`积分流水 (${userDetail.logs.length})`}>
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={detailExpanded.logs ? userDetail.logs : userDetail.logs.slice(0, 15)}
                columns={[
                  {
                    title: "变动",
                    dataIndex: "delta",
                    width: 80,
                    render: (value: number) => <Text type={value >= 0 ? "success" : "danger"}>{value > 0 ? `+${value}` : value}</Text>,
                  },
                  { title: "余额", dataIndex: "balance_after", width: 70 },
                  { title: "原因", dataIndex: "reason" },
                  { title: "时间", dataIndex: "created_at", width: 150, render: (value: string | null) => (value ? formatDateTime(value) : "-") },
                ]}
              />
              {userDetail.logs.length > 15 ? (
                <Button type="link" size="small" onClick={() => setDetailExpanded((prev) => ({ ...prev, logs: !prev.logs }))}>
                  {detailExpanded.logs ? "收起" : `查看更多（共 ${userDetail.logs.length} 条）`}
                </Button>
              ) : null}
            </Card>
            <Card size="small" title="相册停留时长">
              <Descriptions
                size="small"
                column={2}
                bordered
                items={[
                  { key: "mini-stay", label: "小程序累计", children: `${Math.round((userDetail.stay?.miniapp_seconds || 0) / 60)} 分钟` },
                  { key: "web-stay", label: "网页累计", children: `${Math.round((userDetail.stay?.web_seconds || 0) / 60)} 分钟` },
                ]}
              />
              {userDetail.stay?.days?.length ? (
                <List
                  size="small"
                  style={{ marginTop: 8 }}
                  dataSource={userDetail.stay.days}
                  renderItem={(item) => (
                    <List.Item>
                      <Space>
                        <Text>{item.day_key}</Text>
                        <Text type="secondary">小程序 {item.miniapp_seconds} 秒</Text>
                        <Text type="secondary">网页 {item.web_seconds} 秒</Text>
                      </Space>
                    </List.Item>
                  )}
                />
              ) : null}
            </Card>
            <Card size="small" title={`相册访问 (${userDetail.unlocks.length})`}>
              <List
                size="small"
                dataSource={detailExpanded.unlocks ? userDetail.unlocks : userDetail.unlocks.slice(0, 15)}
                locale={{ emptyText: "暂无访问记录" }}
                renderItem={(item) => (
                  <List.Item>
                    <Space>
                      <Text>{item.album_name || "未知相册"}</Text>
                      <Text type="secondary">{item.day_key}</Text>
                      <Text type="secondary">{item.created_at ? formatDateTime(item.created_at) : ""}</Text>
                    </Space>
                  </List.Item>
                )}
              />
              {userDetail.unlocks.length > 15 ? (
                <Button type="link" size="small" onClick={() => setDetailExpanded((prev) => ({ ...prev, unlocks: !prev.unlocks }))}>
                  {detailExpanded.unlocks ? "收起" : `查看更多（共 ${userDetail.unlocks.length} 条）`}
                </Button>
              ) : null}
            </Card>
          </Space>
        ) : null}
      </Drawer>

      <Modal
        title="添加成员"
        open={memberPick}
        onCancel={() => setMemberPick(false)}
        onOk={() => void submitMembers()}
        okText="添加"
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap>
            <Text>成员时效</Text>
            <Select
              style={{ width: 140 }}
              value={memberDuration || memberGroup?.default_duration || "permanent"}
              onChange={setMemberDuration}
              options={DURATION_OPTIONS}
            />
            <Text type="secondary">留空使用用户组默认时效</Text>
          </Space>
          <Select
            mode="multiple"
            style={{ width: "100%" }}
            placeholder="选择用户"
            value={pickedUsers}
            onChange={setPickedUsers}
            optionFilterProp="label"
            options={userOptions.map((user) => ({
              value: user.id,
              label: `${user.nickname || "微信用户"} · ${user.id}`,
            }))}
          />
        </Space>
      </Modal>
    </Space>
  );
}
