import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  DatePicker,
  Descriptions,
  Form,
  Image,
  Input,
  InputNumber,
  Modal,
  Pagination,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import {
  CloudUploadOutlined,
  LayoutOutlined,
  TeamOutlined,
  PlusOutlined,
  CodeOutlined,
  QrcodeOutlined,
  ReloadOutlined,
  SendOutlined,
  SyncOutlined,
} from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import dayjs from "dayjs";

import {
  fetchWechatAccounts,
  fetchWechatMiniOverview,
  fetchWechatMiniLive,
  fetchWechatMiniUnlocks,
  fetchWechatMiniUsers,
  fetchWechatMiniProgramStatus,
  fetchWechatMiniAds,
  createWechatMiniAd,
  updateWechatMiniAd,
  deleteWechatMiniAd,
  fetchWechatSubscribeTemplates,
  fetchWechatMiniProgramJob,
  previewWechatMiniProgram,
  syncWechatSubscribeTemplates,
  uploadWechatMiniProgram,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAccount,
  WechatMiniOverview,
  WechatMiniLive,
  WechatMiniUnlock,
  WechatMiniUser,
  WechatMiniProgramStatus,
  WechatMiniAd,
  WechatSubscribeTemplate,
} from "../../types";

const { Title, Text, Paragraph } = Typography;

const versionKey = (accountId: number) => `wechat_mini_version_${accountId}`;

const shanghaiDayKey = () =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());

export function WechatMiniPage() {
  const navigate = useNavigate();
  const [overview, setOverview] = useState<WechatMiniOverview | null>(null);
  const [live, setLive] = useState<WechatMiniLive | null>(null);
  const [users, setUsers] = useState<WechatMiniUser[]>([]);
  const [userTotal, setUserTotal] = useState(0);
  const [userPage, setUserPage] = useState(1);
  const [userKeyword, setUserKeyword] = useState("");
  const [unlocks, setUnlocks] = useState<WechatMiniUnlock[]>([]);
  const [unlockTotal, setUnlockTotal] = useState(0);
  const [unlockPage, setUnlockPage] = useState(1);
  const [unlockDay, setUnlockDay] = useState<string | undefined>(shanghaiDayKey);
  const [templates, setTemplates] = useState<WechatSubscribeTemplate[]>([]);
  const [ads, setAds] = useState<WechatMiniAd[]>([]);
  const [adOpen, setAdOpen] = useState(false);
  const [adEditing, setAdEditing] = useState<WechatMiniAd | null>(null);
  const [adSaving, setAdSaving] = useState(false);
  const [adForm] = Form.useForm<{ name: string; ad_unit_id: string; kind: string; weight: number; enabled: boolean; remark?: string }>();
  const [loading, setLoading] = useState(false);

  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [codeAccount, setCodeAccount] = useState<WechatAccount | null>(null);
  const [codeStatus, setCodeStatus] = useState<WechatMiniProgramStatus | null>(null);
  const [codeLoading, setCodeLoading] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadJob, setUploadJob] = useState<{ job_id: string; status: string } | null>(null);
  const [uploadResult, setUploadResult] = useState<{ version: string; output: string; uploaded_at: string } | null>(null);
  const [codeForm] = Form.useForm<{ version: string; desc: string; robot: number }>();

  const openCode = async (record: WechatAccount) => {
    setCodeAccount(record);
    setCodeStatus(null);
    setUploadResult(null);
    setUploadJob(null);
    setCodeLoading(true);
    try {
      const status = await fetchWechatMiniProgramStatus(record.id);
      setCodeStatus(status);
      const savedVersion = localStorage.getItem(versionKey(record.id));
      codeForm.setFieldsValue({ version: status.version || savedVersion || "0.1.0", desc: "", robot: 1 });
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载小程序信息失败");
    } finally {
      setCodeLoading(false);
    }
  };

  const handlePreview = async () => {
    if (!codeAccount) return;
    let values: { version: string };
    try {
      values = await codeForm.validateFields(["version"]);
    } catch {
      return;
    }
    setPreviewLoading(true);
    try {
      const preview = await previewWechatMiniProgram(codeAccount.id, values.version);
      localStorage.setItem(versionKey(codeAccount.id), values.version);
      setCodeStatus((current) => (current ? { ...current, latest_preview: preview } : current));
      message.success("预览二维码已生成");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "生成预览二维码失败");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!codeAccount) return;
    let values: { version: string; desc: string; robot: number };
    try {
      values = await codeForm.validateFields();
    } catch {
      return;
    }
    setUploadLoading(true);
    setUploadResult(null);
    setUploadJob(null);
    try {
      const job = await uploadWechatMiniProgram(codeAccount.id, values);
      setUploadJob({ job_id: job.job_id, status: "running" });
      const deadline = Date.now() + 600000;
      let result: { job_id: string; status: string; version: string; output: string; uploaded_at: string; error?: string } = {
        job_id: job.job_id,
        status: "running",
        version: "",
        output: "",
        uploaded_at: "",
      };
      while (Date.now() < deadline) {
        result = await fetchWechatMiniProgramJob(codeAccount.id, job.job_id);
        if (result.status !== "running") break;
        await new Promise((resolve) => setTimeout(resolve, 2000));
      }
      if (result.status === "success") {
        localStorage.setItem(versionKey(codeAccount.id), result.version);
        setUploadResult({ version: result.version, output: result.output, uploaded_at: result.uploaded_at });
        message.success(`代码 ${result.version} 上传成功`);
      } else {
        message.error(result.error || "上传失败");
      }
    } catch (error) {
      message.error(error instanceof Error ? error.message : "上传代码失败");
    } finally {
      setUploadLoading(false);
      setUploadJob(null);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true }).then(({ items }) => {
      setAccounts(items.filter((item) => item.account_type === "mini" && item.enabled));
    });
  }, []);

  const loadOverview = async () => {
    try {
      setOverview(await fetchWechatMiniOverview());
    } catch {
      // 拦截器已提示
    }
  };

  const loadLive = async () => {
    try {
      setLive(await fetchWechatMiniLive());
    } catch {
      // 保留上次数据
    }
  };

  const loadUsers = async (nextPage = userPage, keyword = userKeyword) => {
    setLoading(true);
    try {
      const data = await fetchWechatMiniUsers({ keyword, page: nextPage, page_size: 10 });
      setUsers(data.items);
      setUserTotal(data.total);
      setUserPage(data.page);
    } finally {
      setLoading(false);
    }
  };

  const loadUnlocks = async (nextPage = unlockPage, day = unlockDay) => {
    setLoading(true);
    try {
      const data = await fetchWechatMiniUnlocks({ day, page: nextPage, page_size: 10 });
      setUnlocks(data.items);
      setUnlockTotal(data.total);
      setUnlockPage(data.page);
    } finally {
      setLoading(false);
    }
  };

  const loadTemplates = async () => {
    const data = await fetchWechatSubscribeTemplates({ channel: "mini" });
    setTemplates(data.items);
  };

  const loadAds = async () => {
    const data = await fetchWechatMiniAds();
    setAds(data.items);
  };

  const openAd = (row?: WechatMiniAd) => {
    setAdEditing(row || null);
    adForm.setFieldsValue(row ? {
      name: row.name,
      ad_unit_id: row.ad_unit_id,
      kind: row.kind,
      weight: row.weight,
      enabled: row.enabled,
      remark: row.remark,
    } : {
      name: "",
      ad_unit_id: "",
      kind: "rewarded",
      weight: 10,
      enabled: true,
      remark: "",
    });
    setAdOpen(true);
  };

  const saveAd = async () => {
    let values: { name: string; ad_unit_id: string; kind: string; weight: number; enabled: boolean; remark?: string };
    try {
      values = await adForm.validateFields();
    } catch {
      return;
    }
    setAdSaving(true);
    try {
      if (adEditing) {
        await updateWechatMiniAd(adEditing.id, values);
        message.success("广告位已更新");
      } else {
        await createWechatMiniAd(values);
        message.success("广告位已添加");
      }
      setAdOpen(false);
      await loadAds();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存广告位失败");
    } finally {
      setAdSaving(false);
    }
  };

  const disableAd = async (row: WechatMiniAd) => {
    try {
      await deleteWechatMiniAd(row.id);
      message.success("广告位已停用");
      await loadAds();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "停用失败");
    }
  };

  useEffect(() => {
    void loadOverview();
    void loadLive();
    void loadUsers(1);
    void loadUnlocks(1);
    void loadTemplates();
    void loadAds();
    const timer = window.setInterval(() => {
      void loadLive();
    }, 30000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const syncTemplates = async () => {
    try {
      const data = await syncWechatSubscribeTemplates({ channel: "mini" });
      setTemplates(data.items);
      message.success(`已同步 ${data.items.length} 个订阅消息模板`);
      await loadOverview();
    } catch {
      // 拦截器已提示
    }
  };

  const overviewTab = (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type={overview?.enabled ? "success" : "warning"}
        showIcon
        message={overview?.enabled ? "小程序服务已启用" : "小程序服务未启用"}
        description="AppID、AppSecret 与广告位在服务器环境变量中配置；用户登录后自动进入消息订阅名单。"
      />
      <Card
        title="实时状态"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void loadLive()}>
            刷新
          </Button>
        }
      >
        <Row gutter={16}>
          <Col span={4}>
            <Statistic title="在线人数" value={live?.online_users ?? 0} suffix={<Text type="secondary" style={{ fontSize: 12 }}>近5分钟</Text>} />
          </Col>
          <Col span={4}>
            <Statistic title="今日相册浏览人数" value={live?.today_album_view_users ?? 0} />
          </Col>
          <Col span={4}>
            <Statistic title="今日广告播放人数" value={live?.today_ad_play_users ?? 0} />
          </Col>
          <Col span={4}>
            <Statistic title="今日完播率" value={live?.today_completion_rate ?? 0} suffix="%" />
          </Col>
          <Col span={4}>
            <Statistic title="今日广告点击率" value={live?.today_ad_ctr ?? 0} suffix="%" />
          </Col>
          <Col span={4}>
            <Statistic
              title="数据时间"
              value={live?.refreshed_at ? formatDateTime(live.refreshed_at) : "-"}
              valueStyle={{ fontSize: 14 }}
            />
          </Col>
        </Row>
        <Text type="secondary" style={{ fontSize: 12, display: "block", marginTop: 8 }}>
          在线按小程序心跳近 5 分钟去重；播放人数 = 当日完播并解锁的去重用户数；完播率 = 当日已用 nonce ÷ 当日新建 nonce；点击率 = 当日已点击 nonce ÷ 当日新建 nonce。按北京时间自然日统计，每 30 秒自动刷新。
        </Text>
      </Card>
      <Row gutter={16}>
        <Col span={6}><Card><Statistic title="今日新增用户" value={overview?.today_new_users || 0} /></Card></Col>
        <Col span={6}><Card><Statistic title="今日回流用户" value={overview?.today_returning_users || 0} suffix={<Text type="secondary" style={{ fontSize: 12 }}>沉默≥7天</Text>} /></Card></Col>
        <Col span={6}><Card><Statistic title="今日活跃用户" value={overview?.today_active_users || 0} suffix={<Text type="secondary" style={{ fontSize: 12 }}>近7天活跃</Text>} /></Card></Col>
        <Col span={6}><Card><Statistic title="小程序用户" value={overview?.users || 0} /></Card></Col>
      </Row>
      <Row gutter={16}>
        <Col span={4}><Card><Statistic title="订阅名单" value={overview?.subscribers || 0} /></Card></Col>
        <Col span={4}><Card><Statistic title="今日解锁" value={overview?.unlocks_today || 0} /></Card></Col>
        <Col span={4}><Card><Statistic title="累计解锁" value={overview?.unlocks_total || 0} /></Card></Col>
        <Col span={4}><Card><Statistic title="消息模板" value={overview?.templates || 0} /></Card></Col>
        <Col span={4}>
          <Card>
            <Space direction="vertical">
              <Text type="secondary">快捷操作</Text>
              <Button type="primary" icon={<SendOutlined />} onClick={() => navigate("/wechat/notifications?channel=mini")}>发通知</Button>
            </Space>
          </Card>
        </Col>
      </Row>
    </Space>
  );

  const usersTab = (
    <Card extra={<Button icon={<ReloadOutlined />} onClick={() => void loadUsers(1)}>刷新</Button>}>
      <Space style={{ marginBottom: 12 }}>
        <Input.Search
          style={{ width: 320 }}
          placeholder="按 unionid 或 openid 哈希搜索"
          onSearch={(value) => { setUserKeyword(value); void loadUsers(1, value); }}
        />
      </Space>
      <Table<WechatMiniUser>
        rowKey="id"
        loading={loading}
        dataSource={users}
        pagination={false}
        columns={[
          {
            title: "头像",
            dataIndex: "avatar",
            width: 70,
            render: (value: string, row) =>
              value ? (
                <Avatar src={value} size={32} />
              ) : (
                <Avatar size={32}>{(row.nickname || "微").slice(0, 1)}</Avatar>
              ),
          },
          { title: "昵称", dataIndex: "nickname", width: 120, render: (value?: string) => value || <Text type="secondary">-</Text> },
          { title: "备注", dataIndex: "remark", width: 120, render: (value?: string) => value || <Text type="secondary">-</Text> },
          { title: "用户", dataIndex: "subject", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.unionid_bound ? "unionid 已绑定" : "仅小程序 openid"}</Text></Space> },
          {
            title: "OpenID",
            dataIndex: "openid_masked",
            width: 160,
            render: (value?: string) =>
              value ? <Text copyable={{ text: value }}>{value}</Text> : <Text type="secondary">-</Text>,
          },
          { title: "公众号", dataIndex: "account_name", render: (value: string) => value || <Text type="secondary">-</Text> },
          { title: "登录次数", dataIndex: "login_count", width: 100 },
          { title: "解锁次数", dataIndex: "unlock_count", width: 100 },
          { title: "广告解锁", dataIndex: "ad_unlock_count", width: 100, render: (value?: number) => value ?? 0 },
          { title: "最近登录", dataIndex: "last_login_at", width: 180 },
        ]}
      />
      <Pagination style={{ marginTop: 12, textAlign: "right" }} current={userPage} total={userTotal} pageSize={10} onChange={(next) => void loadUsers(next)} />
    </Card>
  );

  const unlocksTab = (
    <Card extra={<Button icon={<ReloadOutlined />} onClick={() => void loadUnlocks(1)}>刷新</Button>}>
      <Space style={{ marginBottom: 12 }}>
        <DatePicker
          value={unlockDay ? dayjs(unlockDay) : null}
          placeholder="选择日期"
          onChange={(value) => { const day = value ? value.format("YYYY-MM-DD") : undefined; setUnlockDay(day); void loadUnlocks(1, day); }}
        />
        <Button onClick={() => { const day = shanghaiDayKey(); setUnlockDay(day); void loadUnlocks(1, day); }}>今天</Button>
        <Button onClick={() => { setUnlockDay(undefined); void loadUnlocks(1, undefined); }}>全部日期</Button>
      </Space>
      <Table<WechatMiniUnlock>
        rowKey="id"
        loading={loading}
        dataSource={unlocks}
        pagination={false}
        columns={[
          { title: "用户", dataIndex: "subject", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.unionid_bound ? "unionid" : "openid"}</Text></Space> },
          { title: "相册", dataIndex: "album_name", render: (value: string, row) => <Space direction="vertical" size={0}><Text>{value || row.binding_id}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.account_name}</Text></Space> },
          { title: "日期", dataIndex: "day_key", width: 120 },
          { title: "广告位", dataIndex: "ad_unit_id", width: 220 },
          { title: "时间", dataIndex: "created_at", width: 180 },
        ]}
      />
      <Pagination style={{ marginTop: 12, textAlign: "right" }} current={unlockPage} total={unlockTotal} pageSize={10} onChange={(next) => void loadUnlocks(next)} />
    </Card>
  );

  const adsTab = (
    <Card
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => void loadAds()}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openAd()}>新增广告位</Button>
        </Space>
      }
    >
      <Row gutter={[16, 16]} style={{ marginBottom: 12 }}>
        <Col xs={12} md={6}><Card size="small"><Statistic title="累计播放次数" value={live?.total_ad_play_count ?? 0} /></Card></Col>
        <Col xs={12} md={6}><Card size="small"><Statistic title="今日播放次数" value={live?.today_ad_play_count ?? 0} /></Card></Col>
        <Col xs={12} md={6}><Card size="small"><Statistic title="累计播放人数" value={live?.total_ad_play_users ?? 0} /></Card></Col>
        <Col xs={12} md={6}><Card size="small"><Statistic title="今日播放人数" value={live?.today_ad_play_users ?? 0} /></Card></Col>
      </Row>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="激励视频广告位会按权重轮询"
        description="播放次数按用户完播并成功解锁记账（每人每日上限 5 次）；同一用户当天多次完播计多次、只计 1 个播放人数。小程序解锁时会优先使用列表中权重最高的可用广告位；某个广告位加载失败时会自动切换到下一个，避免出现无广告可看的情况。"
      />
      <Table<WechatMiniAd>
        rowKey="id"
        dataSource={ads}
        pagination={false}
        columns={[
          { title: "名称", dataIndex: "name", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value || row.ad_unit_id}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.ad_unit_id}</Text></Space> },
          { title: "类型", dataIndex: "kind_label", width: 120, render: (value: string) => <Tag color={value === "激励视频" ? "green" : "blue"}>{value}</Tag> },
          { title: "权重", dataIndex: "weight", width: 90 },
          { title: "状态", dataIndex: "enabled", width: 100, render: (value: boolean) => value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag> },
          { title: "备注", dataIndex: "remark", render: (value: string) => value || <Text type="secondary">-</Text> },
          { title: "操作", key: "actions", width: 170, render: (_, row) => <Space><Button size="small" onClick={() => openAd(row)}>编辑</Button><Button size="small" danger disabled={!row.enabled} onClick={() => void disableAd(row)}>停用</Button></Space> },
        ]}
      />
    </Card>
  );

  const codeTab = (
    <Card>
      <Paragraph type="secondary">
        选择一个已启用的小程序账号，查看上传环境、生成预览二维码或上传代码。上传任务在后台执行，页面会自动轮询进度。
      </Paragraph>
      <Table<WechatAccount>
        rowKey="id"
        dataSource={accounts}
        pagination={false}
        columns={[
          { title: "小程序", dataIndex: "name", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value || row.app_id}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.app_id}</Text></Space> },
          { title: "状态", dataIndex: "enabled", width: 100, render: (value: boolean) => value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag> },
          { title: "密钥路径", dataIndex: "mini_private_key_path", render: (value: string) => value || <Text type="secondary">服务器默认</Text> },
          { title: "操作", key: "actions", width: 140, render: (_, row) => <Button type="primary" icon={<CodeOutlined />} onClick={() => void openCode(row)}>代码管理</Button> },
        ]}
      />
    </Card>
  );

  const templatesTab = (
    <Card extra={<Space><Button icon={<SyncOutlined />} onClick={() => void syncTemplates()}>同步模板</Button><Button type="primary" icon={<SendOutlined />} onClick={() => navigate("/wechat/notifications?channel=mini")}>发通知</Button></Space>}>
      <Paragraph type="secondary">
        在小程序后台「订阅消息」里选用模板后，点同步即可拉到后台。用户在小程序里点“开启通知”后才会记录授权。
      </Paragraph>
      <Table<WechatSubscribeTemplate>
        rowKey="id"
        dataSource={templates}
        pagination={false}
        columns={[
          { title: "标题", dataIndex: "title", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.template_id}</Text></Space> },
          { title: "字段", dataIndex: "fields", render: (value: string[]) => (value || []).map((field) => <Tag key={field}>{field}</Tag>) },
          { title: "同步时间", dataIndex: "synced_at", width: 180 },
        ]}
      />
    </Card>
  );

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <div>
            <Title level={4} style={{ marginTop: 0 }}>小程序</Title>
            <Paragraph type="secondary" style={{ marginBottom: 0 }}>
              登录、相册解锁、订阅消息与用户数据都汇总在这里。小程序代码通过 miniprogram-ci 上传，提审与发布仍在微信后台完成。
            </Paragraph>
          </div>
          <Button type="primary" icon={<LayoutOutlined />} onClick={() => navigate("/wechat/mini-pages")}>页面装修</Button>
          <Button icon={<TeamOutlined />} onClick={() => navigate("/wechat/mini-growth")} style={{ marginLeft: 8 }}>用户组与积分</Button>
        </Space>
      </Card>
      <Tabs
        items={[
          { key: "overview", label: "概览", children: overviewTab },
          { key: "users", label: "用户", children: usersTab },
          { key: "unlocks", label: "解锁记录", children: unlocksTab },
          { key: "ads", label: "广告管理", children: adsTab },
          { key: "templates", label: "订阅消息", children: templatesTab },
          { key: "code", label: "代码管理", children: codeTab },
        ]}
      />

      <Modal
        title={adEditing ? "编辑广告位" : "新增广告位"}
        open={adOpen}
        onCancel={() => setAdOpen(false)}
        onOk={() => void saveAd()}
        confirmLoading={adSaving}
        destroyOnClose
      >
        <Form form={adForm} layout="vertical">
          <Form.Item name="name" label="名称"><Input placeholder="例如 解锁广告位 A" maxLength={64} /></Form.Item>
          <Form.Item name="ad_unit_id" label="广告位 ID" rules={[{ required: true, message: "请填写广告位 ID" }]}>
            <Input placeholder="adunit-..." maxLength={64} />
          </Form.Item>
          <Space wrap>
            <Form.Item name="kind" label="类型">
              <Select style={{ width: 160 }} options={[
                { value: "rewarded", label: "激励视频" },
                { value: "banner", label: "Banner" },
                { value: "grid", label: "格子广告" },
                { value: "video", label: "视频贴片" },
              ]} />
            </Form.Item>
            <Form.Item name="weight" label="权重"><InputNumber min={0} max={100000} style={{ width: 120 }} /></Form.Item>
            <Form.Item name="enabled" label="启用" valuePropName="checked"><Switch /></Form.Item>
          </Space>
          <Form.Item name="remark" label="备注"><Input placeholder="选填" maxLength={255} /></Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`小程序代码管理 · ${codeAccount?.name || codeAccount?.app_id || ""}`}
        open={Boolean(codeAccount)}
        onCancel={() => { setCodeAccount(null); setCodeStatus(null); setUploadResult(null); setUploadJob(null); }}
        footer={null}
        width={760}
        destroyOnClose
      >
        {codeLoading ? (
          <div style={{ textAlign: "center", padding: 32 }}><Spin /></div>
        ) : codeStatus ? (
          <Space direction="vertical" size={14} style={{ width: "100%" }}>
            <Descriptions size="small" column={2}>
              <Descriptions.Item label="项目目录" span={2}>{codeStatus.project_root}</Descriptions.Item>
              <Descriptions.Item label="上传密钥">{codeStatus.configured ? <Tag color="green">已配置</Tag> : <Tag color="red">未配置</Tag>}</Descriptions.Item>
              <Descriptions.Item label="Node.js">{codeStatus.node_available ? <Tag color="green">可用</Tag> : <Tag color="red">未安装</Tag>}</Descriptions.Item>
              <Descriptions.Item label="密钥路径" span={2}>{codeStatus.key_path}</Descriptions.Item>
              <Descriptions.Item label="项目构建版本" span={2}>{codeStatus.version || "未设置"}</Descriptions.Item>
            </Descriptions>
            {!codeStatus.configured || !codeStatus.node_available ? (
              <Alert type="warning" showIcon message="暂时无法上传或生成预览" description="请先在小程序账号里填写正确的上传密钥路径，并确认服务器已安装 Node.js。" />
            ) : null}
            <Form form={codeForm} layout="vertical">
              <Space align="start" wrap>
                <Form.Item
                  name="version"
                  label="代码版本"
                  rules={[{ required: true, message: "请填写版本号" }]}
                  extra="上传和预览都会使用这里的版本号"
                >
                  <Input style={{ width: 160 }} placeholder="例如 2.0.0" />
                </Form.Item>
                <Form.Item name="robot" label="发布机器人"><InputNumber min={1} max={30} style={{ width: 120 }} /></Form.Item>
                <Form.Item name="desc" label="版本说明" style={{ minWidth: 280 }}><Input placeholder="选填" /></Form.Item>
              </Space>
              <Space>
                <Button icon={<QrcodeOutlined />} loading={previewLoading} disabled={!codeStatus.configured || !codeStatus.node_available} onClick={() => void handlePreview()}>生成预览二维码</Button>
                <Button type="primary" icon={<CloudUploadOutlined />} loading={uploadLoading} disabled={!codeStatus.configured || !codeStatus.node_available} onClick={() => void handleUpload()}>上传代码</Button>
                {uploadJob ? <Text type="secondary">上传任务 {uploadJob.job_id.slice(0, 8)}…</Text> : null}
              </Space>
            </Form>
            {codeStatus.latest_preview ? (
              <Card size="small" title="最新预览二维码">
                <Space align="start" size={16}>
                  <Image src={codeStatus.latest_preview.data_url} width={220} alt="小程序预览二维码" />
                  <Space direction="vertical" size={4}>
                    <Text>版本：{codeStatus.latest_preview.version || "未知"}</Text>
                    <Text type="secondary">生成时间：{formatDateTime(codeStatus.latest_preview.created_at)}</Text>
                  </Space>
                </Space>
              </Card>
            ) : null}
            <Alert
              type="info"
              showIcon
              message="上传与预览的区别"
              description="上传只会生成微信后台的开发版本，线上和体验版仍保持原版本；要去手机查看新代码，请在微信公众平台把该开发版本设为体验版，或直接扫描上方预览二维码。预览二维码使用服务器当前代码，并加载已发布的装修配置。"
            />
            {uploadResult ? (
              <Alert
                type="success"
                showIcon
                message={`代码 ${uploadResult.version} 上传成功`}
                description={<><pre style={{ margin: "8px 0 0", whiteSpace: "pre-wrap" }}>{uploadResult.output}</pre><Text type="secondary">接下来请到微信公众平台「版本管理」把 {uploadResult.version} 设为体验版。</Text></>}
              />
            ) : null}
          </Space>
        ) : (
          <Alert type="error" showIcon message="加载小程序信息失败" />
        )}
      </Modal>
    </Space>
  );
}
