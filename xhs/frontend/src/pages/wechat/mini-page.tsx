import {
  Alert,
  Button,
  Card,
  Col,
  DatePicker,
  Input,
  Pagination,
  Row,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import { ReloadOutlined, SendOutlined, SyncOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  fetchWechatMiniOverview,
  fetchWechatMiniUnlocks,
  fetchWechatMiniUsers,
  fetchWechatSubscribeTemplates,
  syncWechatSubscribeTemplates,
} from "../../lib/api";
import type {
  WechatMiniOverview,
  WechatMiniUnlock,
  WechatMiniUser,
  WechatSubscribeTemplate,
} from "../../types";

const { Title, Text, Paragraph } = Typography;

export function WechatMiniPage() {
  const navigate = useNavigate();
  const [overview, setOverview] = useState<WechatMiniOverview | null>(null);
  const [users, setUsers] = useState<WechatMiniUser[]>([]);
  const [userTotal, setUserTotal] = useState(0);
  const [userPage, setUserPage] = useState(1);
  const [userKeyword, setUserKeyword] = useState("");
  const [unlocks, setUnlocks] = useState<WechatMiniUnlock[]>([]);
  const [unlockTotal, setUnlockTotal] = useState(0);
  const [unlockPage, setUnlockPage] = useState(1);
  const [unlockDay, setUnlockDay] = useState<string>();
  const [templates, setTemplates] = useState<WechatSubscribeTemplate[]>([]);
  const [loading, setLoading] = useState(false);

  const loadOverview = async () => {
    try {
      setOverview(await fetchWechatMiniOverview());
    } catch {
      // 拦截器已提示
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

  useEffect(() => {
    void loadOverview();
    void loadUsers(1);
    void loadUnlocks(1);
    void loadTemplates();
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
      <Row gutter={16}>
        <Col span={4}><Card><Statistic title="小程序用户" value={overview?.users || 0} /></Card></Col>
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
          { title: "用户", dataIndex: "subject", render: (value: string, row) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary" style={{ fontSize: 12 }}>{row.unionid_bound ? "unionid 已绑定" : "仅小程序 openid"}</Text></Space> },
          { title: "公众号", dataIndex: "account_name", render: (value: string) => value || <Text type="secondary">-</Text> },
          { title: "登录次数", dataIndex: "login_count", width: 100 },
          { title: "解锁次数", dataIndex: "unlock_count", width: 100 },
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
          placeholder="选择日期"
          onChange={(value) => { const day = value ? value.format("YYYY-MM-DD") : undefined; setUnlockDay(day); void loadUnlocks(1, day); }}
        />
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
        <Title level={4} style={{ marginTop: 0 }}>小程序</Title>
        <Paragraph type="secondary" style={{ marginBottom: 0 }}>
          登录、相册解锁、订阅消息与用户数据都汇总在这里。小程序代码通过 miniprogram-ci 上传，提审与发布仍在微信后台完成。
        </Paragraph>
      </Card>
      <Tabs
        items={[
          { key: "overview", label: "概览", children: overviewTab },
          { key: "users", label: "用户", children: usersTab },
          { key: "unlocks", label: "解锁记录", children: unlocksTab },
          { key: "templates", label: "订阅消息", children: templatesTab },
        ]}
      />
    </Space>
  );
}
