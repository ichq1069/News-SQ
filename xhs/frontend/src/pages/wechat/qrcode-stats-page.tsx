import { Button, Card, DatePicker, Space, Statistic, Table, Tag, Tooltip as AntTooltip, Typography } from "antd";
import { ArrowLeftOutlined, FileSearchOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import dayjs from "dayjs";
import type { Dayjs } from "dayjs";

import { fetchWechatQrcodeStats } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { WechatQrcodeEvent, WechatQrcodeStats } from "../../types";

const { Title, Text, Paragraph } = Typography;
const { RangePicker } = DatePicker;

const EVENT_LABELS: Record<string, string> = {
  scan: "扫码",
  subscribe: "新增关注",
};

const EVENT_COLORS: Record<string, string> = {
  scan: "blue",
  subscribe: "green",
};

export function WechatQrcodeStatsPage() {
  const navigate = useNavigate();
  const { qrcodeId } = useParams();
  const id = Number(qrcodeId);
  const [stats, setStats] = useState<WechatQrcodeStats | null>(null);
  const [range, setRange] = useState<[Dayjs, Dayjs]>([dayjs().subtract(29, "day"), dayjs()]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);

  const dateParams = useMemo(() => ({
    date_from: range[0].format("YYYY-MM-DD"),
    date_to: range[1].format("YYYY-MM-DD"),
  }), [range]);

  const load = async (nextPage = page, nextSize = pageSize) => {
    if (!Number.isFinite(id)) return;
    setLoading(true);
    try {
      const data = await fetchWechatQrcodeStats(id, {
        ...dateParams,
        page: nextPage,
        page_size: nextSize,
      });
      setStats(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(1, pageSize);
  }, [id, dateParams]);

  const qrcode = stats?.qrcode;

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/qrcodes")}>返回</Button>
            <div>
              <Title level={4} style={{ margin: 0 }}>{qrcode?.name || "渠道统计"}</Title>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {qrcode ? `${qrcode.account_name || "未知公众号"} · 渠道 ${qrcode.channel}` : "加载中"}
              </Text>
            </div>
          </Space>
          <Space>
            <RangePicker
              value={range}
              allowClear={false}
              onChange={(value) => {
                if (value?.[0] && value?.[1]) setRange([value[0], value[1]]);
              }}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
          </Space>
        </Space>
      </Card>

      <Space size="middle" style={{ width: "100%" }} wrap>
        <Card style={{ minWidth: 160 }}><Statistic title="累计扫码" value={stats?.summary.scan_count || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="累计新增关注" value={stats?.summary.subscribe_count || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="独立扫码人" value={stats?.summary.unique_scanners || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="关注转化率" value={stats?.summary.conversion_rate || 0} suffix="%" /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="区间扫码" value={stats?.summary.range_scan || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="区间新增关注" value={stats?.summary.range_subscribe || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="区间独立扫码人" value={stats?.summary.range_unique || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="累计解锁" value={stats?.summary.unlock_count || 0} /></Card>
        <Card style={{ minWidth: 160 }}><Statistic title="区间解锁" value={stats?.summary.range_unlock || 0} /></Card>
      </Space>

      <Card title="按日趋势">
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          按上海时区自然日统计。扫码包含已关注用户扫码，新增关注为首次通过该二维码关注。
        </Paragraph>
        <div style={{ width: "100%", height: 300 }}>
          <ResponsiveContainer>
            <LineChart data={stats?.trend || []}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="date" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="scan" name="扫码" stroke="#1677ff" strokeWidth={2} />
              <Line type="monotone" dataKey="subscribe" name="新增关注" stroke="#52c41a" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card title="扫码明细">
        <Table<WechatQrcodeEvent>
          rowKey="id"
          loading={loading}
          dataSource={stats?.events.items || []}
          pagination={{
            current: page,
            pageSize,
            total: stats?.events.total || 0,
            showSizeChanger: true,
            onChange: (nextPage, nextSize) => {
              setPage(nextPage);
              setPageSize(nextSize);
              void load(nextPage, nextSize);
            },
          }}
          columns={[
            {
              title: "事件",
              dataIndex: "event_type",
              width: 120,
              render: (value: string) => (
                <Tag color={EVENT_COLORS[value] || "default"}>{EVENT_LABELS[value] || value}</Tag>
              ),
            },
            {
              title: "扫码人",
              dataIndex: "openid_masked",
              width: 220,
              render: (value: string, row) => {
                const uidText = row.uid || value || "";
                if (row.nickname && uidText) {
                  return (
                    <Space direction="vertical" size={0}>
                      <Text>{row.nickname}</Text>
                      <Text type="secondary" style={{ fontSize: 11 }}>{uidText}</Text>
                    </Space>
                  );
                }
                const label = uidText;
                return row.nickname || label || <Text type="secondary">未知</Text>;
              },
            },
            {
              title: "时间",
              dataIndex: "created_at",
              render: (value: string) => value ? formatDateTime(value) : "-",
            },
            {
              title: "操作",
              key: "actions",
              width: 110,
              render: (_, row) => (
                <AntTooltip title={row.uid ? "查看统一观众档案" : "未建档"}>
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
                </AntTooltip>
              ),
            },
          ]}
        />
      </Card>
    </Space>
  );
}
