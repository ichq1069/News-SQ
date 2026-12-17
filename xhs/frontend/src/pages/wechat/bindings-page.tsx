import { Alert, Button, Card, Form, Input, InputNumber, Modal, Select, Space, Switch, Table, Tag, Typography, message } from "antd";
import { BarChartOutlined, CopyOutlined, ExperimentOutlined, PlusOutlined, ReadOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  createWechatAlbumBinding,
  disableWechatAlbumBinding,
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatAlbumClients,
  fetchWechatAlbumScenes,
  fetchWechatMiniGroups,
  fetchWechatMiniReviewers,
  fetchWechatStbAlbums,
  testWechatAlbumBinding,
  updateWechatMiniReviewer,
  updateWechatAlbumBinding,
} from "../../lib/api";
import type { WechatAccount, WechatAlbumBinding } from "../../types";
import type { WechatMiniReviewer } from "../../lib/api";

const { Title, Text, Paragraph } = Typography;

const LINK_MODE_LABELS: Record<string, string> = {
  per_user_daily: "每人每天一条",
  daily_public: "每天一条公共链接",
  per_user_permanent: "每人一条长期链接",
};

const UNLOCK_OPEN_LABELS: Record<string, string> = {
  miniapp: "小程序内网页",
  browser: "复制链接到浏览器",
  both: "小程序 + 浏览器均可",
};

const DATE_MODE_LABELS: Record<string, string> = {
  before_today_keep: "今天之前可看（24 小时有效）",
  before_today_expire: "今天之前可看（次日 0 点失效）",
  before_issue_keep: "发行时刻之前可看",
  same_day_only: "仅看当天上传",
};

const STATUS_LABELS: Record<string, string> = {
  issued: "待访问",
  authorized: "已授权",
  consumed: "已打开",
  expired: "已过期",
  locked: "已锁定",
  revoked: "已撤销",
};

type BindingForm = {
  account_id: number;
  album_id: string;
  album_name?: string;
  keyword: string;
  match_type: "exact" | "contains";
  menu_key: string;
  priority: number;
  link_mode: string;
  date_mode: string;
  in_wechat_browsing: boolean;
  unlock_open_mode: "miniapp" | "browser" | "both";
  searchable: boolean;
  search_visible: boolean;
  account_scope: "single" | "all";
  entry_scenes: string[];
  clients: string[];
  access_mode: "any" | "qr_only";
  app_only: boolean;
  photo_api_base: string;
  photo_api_mode: "off" | "proxy" | "album";
  miniapp_reply: boolean;
  scene_cutoff_mode: "off" | "issue_day";
  stale_notice: string;
  group_ids: number[];
  ad_exempt_group_ids: number[];
  ad_enabled: boolean;
  code_enabled: boolean;
  share_enabled: boolean;
  enabled: boolean;
};

export function WechatBindingsPage() {
  const navigate = useNavigate();
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [albumOptions, setAlbumOptions] = useState<{ id: string; name: string }[]>([]);
  const [items, setItems] = useState<WechatAlbumBinding[]>([]);
  const [reviewers, setReviewers] = useState<WechatMiniReviewer[]>([]);
  const [searchResults, setSearchResults] = useState<WechatMiniReviewer[]>([]);
  const [sceneOptions, setSceneOptions] = useState<{ value: string; label: string }[]>([]);
  const [clientOptions, setClientOptions] = useState<{ value: string; label: string }[]>([]);
  const [groupOptions, setGroupOptions] = useState<{ value: number; label: string }[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<WechatAlbumBinding | null>(null);
  const [testResult, setTestResult] = useState<{ short_url: string; code: string; account_type: string } | null>(null);
  const [form] = Form.useForm<BindingForm>();
  const linkMode = Form.useWatch("link_mode", form);

  const sceneLabels = useMemo(
    () => Object.fromEntries(sceneOptions.map((item) => [item.value, item.label])) as Record<string, string>,
    [sceneOptions],
  );

  const clientLabels = useMemo(
    () => Object.fromEntries(clientOptions.map((item) => [item.value, item.label])) as Record<string, string>,
    [clientOptions],
  );

  const dateOptions = useMemo(() => {
    const entries = Object.entries(DATE_MODE_LABELS);
    if (linkMode === "per_user_permanent") {
      return entries.filter(([value]) => value === "before_today_keep" || value === "before_issue_keep");
    }
    return entries;
  }, [linkMode]);

  const load = async (nextAccountId = accountId) => {
    setLoading(true);
    try {
      const data = await fetchWechatAlbumBindings(nextAccountId ? { account_id: nextAccountId } : {});
      setItems(data.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items: rows }) => {
      const enabled = rows.filter((item) => item.enabled && item.account_type !== "mini");
      setAccounts(enabled);
      const first = enabled[0]?.id;
      if (first) {
        setAccountId(first);
        void load(first);
      }
      const miniAccounts = rows.filter((item) => item.enabled && item.account_type === "mini");
      if (miniAccounts.length) {
        void Promise.all(
          miniAccounts.map((account) =>
            fetchWechatMiniGroups(account.id).catch(() => ({ items: [] }))
          )
        )
          .then((results) => {
            const options = results.flatMap((data) =>
              (data.items || []).map((group) => ({
                value: group.id,
                label: group.name,
              }))
            );
            setGroupOptions(options);
          })
          .catch(() => setGroupOptions([]));
      }
    });
    void fetchWechatStbAlbums().then((rows) => setAlbumOptions(rows)).catch(() => setAlbumOptions([]));
    void fetchWechatAlbumScenes().then((data) => setSceneOptions(data.items)).catch(() => setSceneOptions([]));
    void fetchWechatAlbumClients().then((data) => setClientOptions(data.items)).catch(() => setClientOptions([]));
    void loadReviewers();
  }, []);

  const loadReviewers = async () => {
    try {
      const data = await fetchWechatMiniReviewers({ only_reviewers: true });
      setReviewers(data.items);
    } catch {
      setReviewers([]);
    }
  };

  const searchMiniUsers = async (keyword: string): Promise<WechatMiniReviewer[]> => {
    if (!keyword.trim()) return [];
    try {
      const data = await fetchWechatMiniReviewers({ keyword: keyword.trim() });
      return data.items;
    } catch {
      return [];
    }
  };

  const toggleReviewer = async (row: WechatMiniReviewer, checked: boolean) => {
    try {
      await updateWechatMiniReviewer(row.id, checked);
      message.success(checked ? "已授权小程序审核" : "已取消小程序审核");
      void loadReviewers();
    } catch {
      message.error("操作失败");
    }
  };

  const accountLabel = (id: number) => {
    const account = accounts.find((item) => item.id === id);
    return account ? (account.name || account.app_id) : `#${id}`;
  };

  const duplicateAlbums = useMemo(() => {
    const grouped = new Map<string, WechatAlbumBinding[]>();
    items.forEach((item) => {
      const list = grouped.get(item.album_id) || [];
      list.push(item);
      grouped.set(item.album_id, list);
    });
    return Array.from(grouped.entries()).filter(([, rows]) => rows.length > 1);
  }, [items]);

  const duplicateCounts = useMemo(
    () => new Map(duplicateAlbums.map(([albumId, rows]) => [albumId, rows.length])),
    [duplicateAlbums],
  );

  const openCreate = () => {
    if (!accountId) {
      message.warning("请先绑定公众号");
      return;
    }
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      account_id: accountId,
      album_id: "",
      keyword: "相册",
      match_type: "exact",
      menu_key: "",
      priority: 0,
      link_mode: "per_user_daily",
      date_mode: "before_today_keep",
      in_wechat_browsing: true,
      unlock_open_mode: "miniapp",
      searchable: true,
      search_visible: true,
      account_scope: "single",
      entry_scenes: [],
      clients: [],
      access_mode: "any",
      app_only: false,
      photo_api_base: "",
      photo_api_mode: "off",
      miniapp_reply: false,
      scene_cutoff_mode: "off",
      stale_notice: "",
      group_ids: [],
      ad_exempt_group_ids: [],
      ad_enabled: true,
      code_enabled: true,
      share_enabled: true,
      enabled: true,
    });
    setOpen(true);
  };

  const openEdit = (record: WechatAlbumBinding) => {
    setEditing(record);
    form.setFieldsValue({
      account_id: record.account_id,
      album_id: record.album_id,
      album_name: record.album_name,
      keyword: record.keyword,
      match_type: record.match_type,
      menu_key: record.menu_key,
      priority: record.priority,
      link_mode: record.link_mode,
      date_mode: record.date_mode,
      in_wechat_browsing: record.in_wechat_browsing,
      unlock_open_mode: record.unlock_open_mode || "miniapp",
      searchable: record.searchable !== false,
      search_visible: record.search_visible !== false,
      account_scope: record.account_scope === "all" ? "all" : "single",
      entry_scenes: (record.entry_scenes || "").split(",").filter(Boolean),
      clients: (record.clients || "").split(",").filter(Boolean),
      access_mode: record.access_mode === "qr_only" ? "qr_only" : "any",
      app_only: record.app_only === true,
      photo_api_base: record.photo_api_base || "",
      photo_api_mode: (record.photo_api_mode as "off" | "proxy" | "album") || "off",
      miniapp_reply: record.miniapp_reply === true,
      scene_cutoff_mode: record.scene_cutoff_mode === "issue_day" ? "issue_day" : "off",
      stale_notice: record.stale_notice || "",
      group_ids: record.group_ids || [],
      ad_exempt_group_ids: record.ad_exempt_group_ids || [],
      ad_enabled: record.ad_enabled !== false,
      code_enabled: record.code_enabled !== false,
      share_enabled: record.share_enabled !== false,
      enabled: record.enabled,
    });
    setOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    if (values.link_mode === "per_user_permanent" && !["before_today_keep", "before_issue_keep"].includes(values.date_mode)) {
      message.error("长期链接只支持“今天之前可看”或“发行时刻之前可看”");
      return;
    }
    const album = albumOptions.find((item) => item.id === values.album_id);
    const payload = {
      ...values,
      entry_scenes: (values.entry_scenes || []).join(","),
      clients: (values.clients || []).join(","),
    };
    if (editing) {
      const { account_id: _accountId, album_id, ...rest } = payload;
      await updateWechatAlbumBinding(editing.id, { ...rest, album_id, album_name: album?.name || editing.album_name });
      message.success("绑定已更新");
    } else {
      await createWechatAlbumBinding({ ...payload, album_name: album?.name || "" });
      message.success("相册已绑定");
    }
    setOpen(false);
    await load();
  };

  const disable = (record: WechatAlbumBinding) => {
    Modal.confirm({
      title: "停用相册绑定",
      content: `停用后，关键词「${record.keyword}」不再回复，已发出的链接立即失效。`,
      onOk: async () => {
        await disableWechatAlbumBinding(record.id);
        message.success("已停用");
        await load();
      },
    });
  };

  const test = async (record: WechatAlbumBinding) => {
    const result = await testWechatAlbumBinding(record.id);
    setTestResult(result);
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap>
          <Select
            style={{ width: 240 }}
            placeholder="选择公众号"
            value={accountId}
            onChange={(value) => { setAccountId(value); void load(value); }}
            options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
        </Space>
      </Card>

      <Card
        title="相册绑定管理员（小程序审核员）"
        extra={<Button size="small" icon={<ReloadOutlined />} onClick={() => void loadReviewers()}>刷新</Button>}
      >
        <Paragraph type="secondary" style={{ marginTop: 0 }}>
          搜索昵称或 UID 添加审核员；仅已授权的小程序用户可进入审核队列。
        </Paragraph>
        <Select
          showSearch
          allowClear
          placeholder="搜索昵称或 UID 添加审核员"
          style={{ width: 320, marginBottom: 12 }}
          filterOption={false}
          onSearch={(value) => void searchMiniUsers(value).then(setSearchResults)}
          onChange={(value, option) => {
            const opt = Array.isArray(option) ? option[0] : option;
            const userId = opt?.value as number;
            if (userId) {
              void updateWechatMiniReviewer(userId, true).then(() => {
                message.success("已授权小程序审核");
                setSearchResults([]);
                void loadReviewers();
              });
            }
          }}
          options={searchResults.filter((row) => !row.is_reviewer).map((row) => ({
            value: row.id,
            label: `${row.nickname}（${row.uid}）`,
          }))}
          notFoundContent="输入关键词搜索"
        />
        <Table<WechatMiniReviewer>
          rowKey="id"
          size="small"
          pagination={false}
          dataSource={reviewers}
          columns={[
            { title: "UID", dataIndex: "uid", width: 110, render: (value: string, row) => value ? (
              <Space size={4}>
                <Text code>{value}</Text>
                <Tag color={row.channel === "GZ" ? "green" : "blue"}>{row.channel}</Tag>
              </Space>
            ) : "-" },
            { title: "昵称", dataIndex: "nickname", render: (value: string) => value || "-" },
            {
              title: "最近登录",
              dataIndex: "last_login_at",
              width: 190,
              render: (value: string | null) => value ? value.replace("T", " ").slice(0, 16) : "-",
            },
            {
              title: "操作",
              dataIndex: "is_reviewer",
              width: 100,
              render: (_value: boolean, row) => (
                <Button
                  danger
                  size="small"
                  onClick={() => void toggleReviewer(row, false)}
                >
                  移除
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <Card
        title={<Title level={4} style={{ margin: 0 }}>相册专属链接</Title>}
        extra={
          <Space>
            <Button
              icon={<ReadOutlined />}
              onClick={() => {
                void navigator.clipboard.writeText(`${window.location.origin}/wechat/guide`);
                message.success("手册链接已复制");
              }}
            >
              复制手册链接
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>绑定相册</Button>
          </Space>
        }
      >
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          粉丝发送关键词或点击菜单后获取专属链接，按地址模式与日期模式限制可见内容。认证服务号使用网页授权绑定微信身份，订阅号使用一次性验证码。
        </Paragraph>
        {duplicateAlbums.length ? (
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 16 }}
            message={`检测到 ${duplicateAlbums.length} 个相册在多个公众号下重复绑定`}
            description={`${duplicateAlbums.map(([, rows]) => rows[0].album_name || rows[0].album_id).join("、")}。小程序相册列表会按相册自动合并展示；若各公众号配置一致，建议只保留一条并把生效范围设为「全部公众号」；若各公众号需要不同解锁方式、关键词或二维码，可保留多条并在后台按相册区分查看，历史二维码与统计仍按各自绑定保留。不要直接停用仍有公众号二维码或历史链接在用的绑定。`}
          />
        ) : null}
        <Table<WechatAlbumBinding>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={false}
          columns={[
            {
              title: "相册",
              dataIndex: "album_name",
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Space size={4} wrap>
                    <Text strong>{value || row.album_id}</Text>
                    {(duplicateCounts.get(row.album_id) || 0) > 1 ? (
                      <Tag color="gold">同相册 {duplicateCounts.get(row.album_id)} 个公众号绑定</Tag>
                    ) : null}
                  </Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>{row.album_id}</Text>
                </Space>
              ),
            },
            {
              title: "公众号",
              dataIndex: "account_id",
              width: 150,
              render: (value: number) => <Text>{accountLabel(value)}</Text>,
            },
            {
              title: "触发",
              key: "trigger",
              render: (_, row) => (
                <Space direction="vertical" size={0}>
                  <Text>{row.keyword}（{row.match_type === "exact" ? "精确" : "包含"}）</Text>
                  {row.menu_key ? <Text type="secondary" style={{ fontSize: 12 }}>菜单 {row.menu_key}</Text> : null}
                </Space>
              ),
            },
            {
              title: "模式",
              key: "mode",
              render: (_, row) => (
                <Space direction="vertical" size={0}>
                  <Text>{LINK_MODE_LABELS[row.link_mode] || row.link_mode}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>{DATE_MODE_LABELS[row.date_mode] || row.date_mode}</Text>
                </Space>
              ),
            },
            {
              title: "微信内打开",
              dataIndex: "in_wechat_browsing",
              width: 110,
              render: (value: boolean) => value ? <Tag color="green">直接进入</Tag> : <Tag color="orange">引导浏览器</Tag>,
            },
            {
              title: "解锁后打开",
              dataIndex: "unlock_open_mode",
              width: 130,
              render: (value: string) => UNLOCK_OPEN_LABELS[value] || UNLOCK_OPEN_LABELS.miniapp,
            },
            {
              title: "搜索",
              key: "search",
              width: 130,
              render: (_, row) => (
                <Space direction="vertical" size={2}>
                  {row.searchable === false ? <Tag>不参与搜索</Tag> : <Tag color="blue">可搜索</Tag>}
                  {row.search_visible === false ? <Text type="secondary" style={{ fontSize: 12 }}>搜索页隐藏</Text> : null}
                </Space>
              ),
            },
            {
              title: "入口与范围",
              key: "scope",
              width: 150,
              render: (_, row) => (
                <Space direction="vertical" size={2}>
                  <Text style={{ fontSize: 12 }}>{row.account_scope === "all" ? "全部公众号" : "仅当前公众号"}</Text>
                  {row.share_enabled === false ? <Tag color="red">禁止分享</Tag> : null}
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.access_mode === "qr_only"
                      ? "仅渠道二维码"
                      : row.entry_scenes
                        ? row.entry_scenes.split(",").map((value) => sceneLabels[value] || value).join("、")
                        : "全部入口"}
                  </Text>
                  {row.access_mode === "qr_only" ? <Tag color="purple">仅扫码进入</Tag> : null}
                  {row.clients ? <Tag color="geekblue">{row.clients.split(",").map((value) => clientLabels[value] || value).join("、")}</Tag> : null}
                  {row.app_only ? <Tag color="orange">仅 App</Tag> : null}
                  {row.ad_enabled === false ? <Tag>关闭广告</Tag> : null}
                  {row.code_enabled === false ? <Tag>关闭验证码</Tag> : null}
                  {row.miniapp_reply ? <Tag color="green">小程序卡片回复</Tag> : null}
                </Space>
              ),
            },
            {
              title: "状态",
              dataIndex: "enabled",
              width: 90,
              render: (value: boolean) => value ? <Tag color="green">启用</Tag> : <Tag>已停用</Tag>,
            },
            {
              title: "操作",
              key: "actions",
              width: 300,
              render: (_, row) => (
                <Space wrap>
                  <Button size="small" icon={<ExperimentOutlined />} onClick={() => void test(row)}>测试链接</Button>
                  <Button size="small" icon={<BarChartOutlined />} onClick={() => navigate(`/wechat/bindings/${row.id}/stats`)}>统计</Button>
                  <Button size="small" onClick={() => openEdit(row)}>编辑</Button>
                  <Button size="small" danger disabled={!row.enabled} onClick={() => disable(row)}>停用</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editing ? "编辑相册绑定" : "绑定相册"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => void submit()}
        width={760}
        destroyOnHidden
        styles={{ body: { maxHeight: "72vh", overflowY: "auto", paddingRight: 8 } }}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="account_id" label="公众号" rules={[{ required: true, message: "请选择公众号" }]}>
            <Select disabled={!!editing} options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))} />
          </Form.Item>
          <Form.Item name="album_id" label="STB 相册" rules={[{ required: true, message: "请选择相册" }]}>
            <Select
              showSearch
              optionFilterProp="label"
              disabled={!!editing}
              options={albumOptions.map((item) => ({ value: item.id, label: item.name || item.id }))}
            />
          </Form.Item>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item name="keyword" label="关键词" rules={[{ required: true, message: "请输入关键词" }]}>
              <Input maxLength={64} placeholder="如：相册" />
            </Form.Item>
            <Form.Item name="match_type" label="匹配方式">
              <Select options={[{ value: "exact", label: "精确匹配" }, { value: "contains", label: "包含关键词" }]} />
            </Form.Item>
            <Form.Item name="priority" label="优先级">
              <InputNumber min={0} max={100} style={{ width: "100%" }} />
            </Form.Item>
          </div>
          <Form.Item name="menu_key" label="菜单事件 key（可选）" extra="公众号自定义菜单设为「点击」时填写的 key">
            <Input maxLength={64} placeholder="如：ALBUM_DAILY" />
          </Form.Item>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item name="link_mode" label="地址模式" rules={[{ required: true }]}>
              <Select options={Object.entries(LINK_MODE_LABELS).map(([value, label]) => ({ value, label }))} />
            </Form.Item>
            <Form.Item name="date_mode" label="日期模式" rules={[{ required: true }]}>
              <Select options={dateOptions.map(([value, label]) => ({ value, label }))} />
            </Form.Item>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item
              name="scene_cutoff_mode"
              label="文章二维码截止"
              extra="开启后统一按日零点切日：带业务日的小程序码按业务日当天截止，其它入口按当天（次日 00:00）截止。"
            >
              <Select
                options={[
                  { value: "off", label: "关闭（沿用日期模式）" },
                  { value: "issue_day", label: "按文章业务日截止（当日及以前）" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="stale_notice"
              label="旧文章提示"
              extra="打开旧文章码时的弹窗文案，留空使用默认提示。"
            >
              <Input
                maxLength={255}
                placeholder="如需查看最新图片，请前往微信公众号获取最新一期文章的小程序码扫码查看。"
              />
            </Form.Item>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item
              name="in_wechat_browsing"
              label="微信内直接打开"
              valuePropName="checked"
              extra="开启后链接直接进入相册，关闭后先展示浏览器打开引导。"
            >
              <Switch checkedChildren="开启" unCheckedChildren="引导" />
            </Form.Item>
            <Form.Item
              name="unlock_open_mode"
              label="解锁后打开方式"
              extra="小程序看完视频后进入相册，或复制链接到浏览器。"
            >
              <Select options={Object.entries(UNLOCK_OPEN_LABELS).map(([value, label]) => ({ value, label }))} />
            </Form.Item>
            <Form.Item name="enabled" label="启用绑定" valuePropName="checked" extra="停用后该绑定不再生效。">
              <Switch />
            </Form.Item>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item
              name="searchable"
              label="支持搜索"
              valuePropName="checked"
              extra="关闭后该相册不参与小程序搜索。"
            >
              <Switch />
            </Form.Item>
            <Form.Item
              name="search_visible"
              label="搜索页显示"
              valuePropName="checked"
              extra="关闭后仅在输入关键词命中时出现。"
            >
              <Switch />
            </Form.Item>
            <Form.Item
              name="miniapp_reply"
              label="公众号回复小程序卡片"
              valuePropName="checked"
              extra="开启后关键词/菜单改发小程序卡片。"
            >
              <Switch />
            </Form.Item>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "0 16px" }}>
            <Form.Item
              name="account_scope"
              label="生效公众号"
              extra="选择「全部公众号」后任何公众号都可回复该相册。"
            >
              <Select
                options={[
                  { value: "single", label: "仅当前公众号" },
                  { value: "all", label: "全部公众号 / 服务号" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="group_ids"
              label="限定用户组"
              extra="留空表示所有用户可访问；选择后仅这些用户组成员可打开相册。"
            >
              <Select mode="multiple" allowClear placeholder="不限用户组" optionFilterProp="label" options={groupOptions} />
            </Form.Item>
            <Form.Item
              name="access_mode"
              label="访问模式"
              extra="「仅渠道二维码」开启后，关键词、菜单与直接链接都无法进入，必须扫码打开。"
            >
              <Select
                options={[
                  { value: "any", label: "全部入口" },
                  { value: "qr_only", label: "仅渠道二维码 / 带参小程序码" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="share_enabled"
              label="允许分享"
              valuePropName="checked"
              extra="关闭后隐藏相册页转发/朋友圈菜单，并拒绝通过分享卡片进入；公众号、小程序内正常入口和扫码仍可进入。同一相册多个公众号绑定共用此开关。"
            >
              <Switch checkedChildren="允许" unCheckedChildren="禁止" />
            </Form.Item>
            <Form.Item
              name="app_only"
              label="仅 App 查看"
              valuePropName="checked"
              extra="开启后小程序列表提示「请用 App 打开」，小程序内不展示图片；解锁配置由后台管理定义。"
            >
              <Switch checkedChildren="开启" unCheckedChildren="关闭" />
            </Form.Item>
            <Form.Item
              name="photo_api_mode"
              label="图片接口模式"
              extra="off=沿用 STB 地址；proxy=前缀+完整URL；album=前缀+albumId+img路径。"
            >
              <Select
                options={[
                  { value: "off", label: "关闭（原始地址）" },
                  { value: "proxy", label: "代理 ?url=" },
                  { value: "album", label: "图集 ?albumId=" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="photo_api_base"
              label="图片接口前缀"
              extra="例如 https://zomphoto.wo58.cn/?url= 或 https://zomphoto.wo58.cn/album?albumId="
            >
              <Input placeholder="留空不启用" allowClear />
            </Form.Item>
            <Form.Item
              name="ad_enabled"
              label="激励广告解锁"
              valuePropName="checked"
              extra="关闭后小程序内无需看广告（仍可配合验证码）。"
            >
              <Switch checkedChildren="开启" unCheckedChildren="关闭" />
            </Form.Item>
            <Form.Item
              name="code_enabled"
              label="验证码解锁"
              valuePropName="checked"
              extra="关闭后网页不再展示验证码；只开广告时网页引导去小程序观看。"
            >
              <Switch checkedChildren="开启" unCheckedChildren="关闭" />
            </Form.Item>
            <Form.Item
              name="ad_exempt_group_ids"
              label="免广告用户组"
              extra="这些用户组成员在小程序内可直接进入，不受广告/验证码限制。"
            >
              <Select mode="multiple" allowClear placeholder="不免广告" optionFilterProp="label" options={groupOptions} />
            </Form.Item>
            <Form.Item
              name="entry_scenes"
              label="允许进入的微信入口"
              style={{ gridColumn: "span 3" }}
              extra="不选表示全部入口均可进入；只勾选「专属链接」会导致小程序内直接打开被拦截。要让小程序内也能访问，请保持不选或补充其他入口场景。"
            >
              <Select
                mode="multiple"
                allowClear
                placeholder="全部入口"
                optionFilterProp="label"
                options={sceneOptions}
              />
            </Form.Item>
            <Form.Item
              name="clients"
              label="可见端"
              style={{ gridColumn: "span 3" }}
              extra="不选表示所有端可见；勾选后仅所选端能列出与打开该相册（公众号/小程序、用户 App、H5/网页链接）。"
            >
              <Select
                mode="multiple"
                allowClear
                placeholder="全部端可见"
                optionFilterProp="label"
                options={clientOptions}
              />
            </Form.Item>
          </div>
        </Form>
      </Modal>

      <Modal
        title="测试链接"
        open={!!testResult}
        onCancel={() => setTestResult(null)}
        footer={<Button onClick={() => setTestResult(null)}>关闭</Button>}
      >
        {testResult ? (
          <Space direction="vertical" style={{ width: "100%" }}>
            <Text>该链接不发送公众号消息，仅用于验证配置。</Text>
            <Input readOnly value={testResult.short_url} addonAfter={<Button type="text" size="small" icon={<CopyOutlined />} onClick={() => { void navigator.clipboard.writeText(testResult.short_url); message.success("已复制"); }} />} />
            {testResult.code ? <Text>验证码：<Text strong copyable>{testResult.code}</Text></Text> : <Text type="secondary">服务号无需验证码，打开后完成微信授权。</Text>}
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
