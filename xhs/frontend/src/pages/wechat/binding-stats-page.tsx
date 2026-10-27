import { Button, Card, DatePicker, Drawer, Descriptions, Space, Statistic, Table, Tag, Tooltip, Typography, message } from "antd";
import { ArrowLeftOutlined, FileSearchOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import type { Dayjs } from "dayjs";

import {
  fetchWechatAlbumBindings,
  fetchWechatAlbumLinkDetail,
  fetchWechatAlbumLinks,
  fetchWechatAlbumStats,
  revokeWechatAlbumLink,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { WechatAlbumBinding, WechatAlbumLink, WechatAlbumLinkEvent, WechatAlbumStats } from "../../types";

const { Title, Text, Paragraph } = Typography;
const { RangePicker } = DatePicker;

const LINK_MODE_LABELS: Record<string, string> = {
  per_user_daily: "每人每天一条",
  daily_public: "每天一条公共链接",
  per_user_permanent: "每人一条长期链接",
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

const STATUS_COLORS: Record<string, string> = {
  issued: "blue",
  authorized: "cyan",
  consumed: "green",
  expired: "default",
  locked: "orange",
  revoked: "red",
};

const EVENT_LABELS: Record<string, string> = {
  issue: "发行链接",
  open: "打开链接",
  wechat_guide: "微信内引导",
  browser_ticket_issue: "签发浏览器凭证",
  browser_ticket_use: "兑换浏览器凭证",
  browser_ticket_fail: "浏览器凭证失败",
  oauth_ok: "网页授权成功",
  oauth_denied: "网页授权失败",
  code_ok: "验证码成功",
  code_fail: "验证码失败",
  session_exchange: "相册会话交换",
  revoke: "撤销链接",
};

export function WechatBindingStatsPage() {
  const navigate = useNavigate();
  const { bindingId } = useParams();
  const id = Number(bindingId);
  const [binding, setBinding] = useState<WechatAlbumBinding | null>(null);
  const [stats, setStats] = useState<WechatAlbumStats | null>(null);
  const [links, setLinks] = useState<WechatAlbumLink[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<{ link: WechatAlbumLink; events: WechatAlbumLinkEvent[] } | null>(null);

  const dateParams = useMemo(() => {
    if (!range) return {};
    return { date_from: range[0].format("YYYY-MM-DD"), date_to: range[1].format("YYYY-MM-DD") };
  }, [range]);

  const load = async (nextPage = page, nextSize = pageSize) => {
    if (!Number.isFinite(id)) return;
    setLoading(true);
    try {
      const [bindingData, statsData, linkData] = await Promise.all([
        fetchWechatAlbumBindings().then(({ items }) => items.find((item) => item.id === id) || null),
        fetchWechatAlbumStats({ binding_id: id, ...dateParams }),
        fetchWechatAlbumLinks(id, { page: nextPage, page_size: nextSize }),
      ]);
      setBinding(bindingData);
      setStats(statsData);
      setLinks(linkData.items);
      setTotal(linkData.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(1, pageSize);
  }, [id, dateParams]);

  const openDetail = async (row: WechatAlbumLink) => {
    const data = await fetchWechatAlbumLinkDetail(row.id);
    setDetail(data);
  };

  const revoke = (row: WechatAlbumLink) => {
    if (row.status === "revoked") return;
    void (async () => {
      await revokeWechatAlbumLink(row.id);
      message.success("链接已撤销");
      await load();
    })();
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/bindings")}>返回</Button>
            <div>
              <Title level={4} style={{ margin: 0 }}>{binding?.album_name || "相册统计"}</Title>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {binding ? `${LINK_MODE_LABELS[binding.link_mode] || binding.link_mode} · ${DATE_MODE_LABELS[binding.date_mode] || binding.date_mode}` : "加载中"}
              </Text>
            </div>
          </Space>
          <Space>
            <RangePicker value={range} onChange={(value) => setRange(value as [Dayjs, Dayjs] | null)} />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          </Space>
        </Space>
      </Card>

      <Space size="middle" style={{ width: "100%" }} wrap>
        <Card style={{ minWidth: 160 }}><Statistic title="发行链接" value={stats?.issued || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="已打开链接" value={stats?.opened || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="独立访客" value={stats?.unique_viewers || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="累计打开" value={stats?.total_opens || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="失败次数" value={stats?.failed || 0} valueStyle={{ color: "#d4380d" }} /></Card>
      </Space>

      <Card title="按日趋势">
        <Paragraph type="secondary" style={{ marginTop: -8 }}>发行与打开按上海时区自然日统计。</Paragraph>
        <div style={{ width: "100%", height: 280 }}>
          <ResponsiveContainer>
            <LineChart data={stats?.trend || []}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="date" />
              <YAxis allowDecimals={false} />
              <ChartTooltip />
              <Legend />
              <Line type="monotone" dataKey="issued" name="发行" stroke="#1677ff" strokeWidth={2} />
              <Line type="monotone" dataKey="opens" name="打开" stroke="#52c41a" strokeWidth={2} />
              <Line type="monotone" dataKey="failed" name="失败" stroke="#ff4d4f" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card title="发行明细">
        <Table<WechatAlbumLink>
          rowKey="id"
          loading={loading}
          dataSource={links}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextSize) => { setPage(nextPage); setPageSize(nextSize); void load(nextPage, nextSize); },
          }}
          columns={[
            { title: "ID", dataIndex: "id", width: 80 },
            { title: "周期", dataIndex: "period_key", width: 110 },
            { title: "访客", dataIndex: "openid_masked", width: 160, render: (value: string) => value || <Text type="secondary">公共访客</Text> },
            { title: "状态", dataIndex: "status", width: 100, render: (value: string) => <Tag color={STATUS_COLORS[value] || "default"}>{STATUS_LABELS[value] || value}</Tag> },
            { title: "打开次数", dataIndex: "open_count", width: 100 },
            { title: "最近打开", dataIndex: "last_open_at", width: 180, render: (value: string) => value ? formatDateTime(value) : "-" },
            { title: "创建时间", dataIndex: "created_at", width: 180, render: (value: string) => value ? formatDateTime(value) : "-" },
            {
              title: "操作",
              key: "actions",
              width: 230,
              render: (_, row) => (
                <Space>
                  <Button size="small" onClick={() => void openDetail(row)}>事件</Button>
                  <Tooltip title={row.uid ? "查看统一观众档案" : "未建档"}>
                    <span>
                      <Button
                        size="small"
                        icon={<FileSearchOutlined />}
                        disabled={!row.uid}
                        onClick={() => row.uid && navigate(`/wechat/archive/${row.uid}`)}
                      >
                        档案
                      </Button>
                    </span>
                  </Tooltip>
                  <Button size="small" danger disabled={row.status === "revoked"} onClick={() => revoke(row)}>撤销</Button>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Drawer title="链接事件" open={!!detail} onClose={() => setDetail(null)} width={640}>
        {detail ? (
          <Space direction="vertical" size="middle" style={{ width: "100%" }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="链接 ID">{detail.link.id}</Descriptions.Item>
              <Descriptions.Item label="状态">{STATUS_LABELS[detail.link.status] || detail.link.status}</Descriptions.Item>
              <Descriptions.Item label="访客">{detail.link.openid_masked || "公共访客"}</Descriptions.Item>
              <Descriptions.Item label="打开次数">{detail.link.open_count}</Descriptions.Item>
              <Descriptions.Item label="截止时间" span={2}>{detail.link.cutoff_at ? formatDateTime(detail.link.cutoff_at) : "永久链接每次打开重新计算"}</Descriptions.Item>
            </Descriptions>
            <Table<WechatAlbumLinkEvent>
              rowKey="id"
              dataSource={detail.events}
              pagination={false}
              size="small"
              columns={[
                { title: "事件", dataIndex: "event_type", render: (value: string) => EVENT_LABELS[value] || value },
                { title: "IP", dataIndex: "ip", render: (value: string) => value || "-" },
                { title: "时间", dataIndex: "created_at", render: (value: string) => value ? formatDateTime(value) : "-" },
              ]}
              expandable={{
                expandedRowRender: (row) => <pre style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap" }}>{JSON.stringify(row.detail || {}, null, 2)}</pre>,
              }}
            />
          </Space>
        ) : null}
      </Drawer>
    </Space>
  );
}
