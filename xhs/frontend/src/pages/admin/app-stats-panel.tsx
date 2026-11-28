import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Card,
  Col,
  Empty,
  Input,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";

import {
  fetchAppAnalyticsDictionary,
  fetchAppAnalyticsEvents,
  fetchAppAnalyticsOverview,
  fetchAppAnalyticsTrend,
} from "../../lib/api";
import type { AppAnalyticsEventRow, AppAnalyticsOverview, AppAnalyticsTrendDay } from "../../lib/api";

const { Text } = Typography;

type DayLike = { format: (f: string) => string; valueOf: () => number };

const APP_OPTIONS = [
  { value: "", label: "全部应用" },
  { value: "com.shequn.gallery", label: "用户端 APP" },
  { value: "com.shequn.quicksave", label: "管理端 APP" },
];

const CATEGORY_OPTIONS = [
  { value: "", label: "全部类别" },
  { value: "lifecycle", label: "生命周期" },
  { value: "album", label: "相册业务" },
  { value: "admin", label: "管理端操作" },
  { value: "other", label: "未登记" },
];

const categoryColor: Record<string, string> = {
  lifecycle: "blue",
  album: "green",
  admin: "purple",
  other: "default",
};

function toDate(value: DayLike | string): Date {
  if (typeof value === "string") return new Date(value);
  return new Date(value.valueOf());
}

function formatInput(date: Date): string {
  const y = date.getFullYear();
  const m = `${date.getMonth() + 1}`.padStart(2, "0");
  const d = `${date.getDate()}`.padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function defaultRange(): [DayLike, DayLike] {
  const end = new Date();
  const start = new Date(end.getTime() - 6 * 24 * 3600 * 1000);
  const wrap = (d: Date): DayLike => ({
    format: () => formatInput(d),
    valueOf: () => d.getTime(),
  });
  return [wrap(start), wrap(end)];
}

function formatDay(day: string): string {
  return day.slice(5);
}

function formatStamp(value: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("zh-CN", { hour12: false });
}

function TrendChart({ items, metric }: { items: AppAnalyticsTrendDay[]; metric: keyof AppAnalyticsTrendDay }) {
  const points = useMemo(() => {
    const values = items.map((item) => Number(item[metric] || 0));
    const max = Math.max(1, ...values);
    return values.map((value, index) => {
      const x = items.length <= 1 ? 50 : (index / (items.length - 1)) * 100;
      const y = 100 - (value / max) * 80 - 10;
      return { x, y, value, day: items[index].day };
    });
  }, [items, metric]);

  if (!items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无趋势数据" />;
  }

  const path = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");

  return (
    <div>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" style={{ width: "100%", height: 180 }}>
        <path d={path} fill="none" stroke="#72B6FF" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
        {points.map((p) => (
          <circle key={p.day} cx={p.x} cy={p.y} r="1.2" fill="#5FE3C0" />
        ))}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4 }}>
        {items.map((item) => (
          <Text key={item.day} type="secondary" style={{ fontSize: 11 }}>
            {formatDay(item.day)}
          </Text>
        ))}
      </div>
    </div>
  );
}

export function AppStatsPanel() {
  const [range, setRange] = useState<[DayLike, DayLike]>(defaultRange);
  const [appId, setAppId] = useState("");
  const [category, setCategory] = useState("");
  const [eventName, setEventName] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [overview, setOverview] = useState<AppAnalyticsOverview | null>(null);
  const [trend, setTrend] = useState<AppAnalyticsTrendDay[]>([]);
  const [events, setEvents] = useState<AppAnalyticsEventRow[]>([]);
  const [total, setTotal] = useState(0);
  const [dictionary, setDictionary] = useState<{ event_name: string; label: string; category: string }[]>([]);
  const [error, setError] = useState<string | null>(null);

  const start = range[0].format("YYYY-MM-DD");
  const end = range[1].format("YYYY-MM-DD");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, tr, ev, dict] = await Promise.all([
        fetchAppAnalyticsOverview({ start, end }),
        fetchAppAnalyticsTrend({ start, end, app_id: appId || undefined }),
        fetchAppAnalyticsEvents({
          start,
          end,
          app_id: appId || undefined,
          category: category || undefined,
          event_name: eventName || undefined,
          page,
          page_size: pageSize,
        }),
        fetchAppAnalyticsDictionary(),
      ]);
      setOverview(ov);
      setTrend(tr.items || []);
      setEvents(ev.items || []);
      setTotal(ev.total || 0);
      setDictionary(dict.items || []);
    } catch {
      setError("APP 统计加载失败，请确认当前账号具备管理员权限。");
    } finally {
      setLoading(false);
    }
  }, [start, end, appId, category, eventName, page, pageSize]);

  useEffect(() => {
    void load();
  }, [load]);

  const eventOptions = useMemo(
    () => [
      { value: "", label: "全部事件" },
      ...dictionary.map((item) => ({ value: item.event_name, label: `${item.label} (${item.event_name})` })),
    ],
    [dictionary],
  );

  const columns: ColumnsType<AppAnalyticsEventRow> = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "应用",
      dataIndex: "app_id",
      width: 150,
      render: (value: string) => (
        <Tag color={value === "com.shequn.gallery" ? "blue" : "purple"}>
          {value === "com.shequn.gallery" ? "用户端" : "管理端"}
        </Tag>
      ),
    },
    {
      title: "事件",
      dataIndex: "event_name",
      width: 220,
      render: (value: string, row) => (
        <Space size={4}>
          <Text>{row.event_label || value}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {value}
          </Text>
          {!row.is_registered && <Tag color="orange">未登记</Tag>}
        </Space>
      ),
    },
    {
      title: "类别",
      dataIndex: "category",
      width: 110,
      render: (value: string) => <Tag color={categoryColor[value] || "default"}>{value || "-"}</Tag>,
    },
    {
      title: "身份",
      dataIndex: "person_key",
      width: 140,
      render: (value: string, row) => value || row.device_id || "-",
    },
    {
      title: "属性",
      dataIndex: "props",
      render: (value: Record<string, unknown>) => (
        <Text ellipsis style={{ display: "block", maxWidth: 260 }} title={JSON.stringify(value)}>
          {Object.keys(value || {}).length ? JSON.stringify(value) : "-"}
        </Text>
      ),
    },
    {
      title: "时间",
      dataIndex: "occurred_at",
      width: 180,
      render: (value: string | null) => formatStamp(value),
    },
  ];

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        {error && <Text type="danger">{error}</Text>}

        <Card size="small" title="筛选">
          <Space wrap>
            <RangeField
              start={start}
              end={end}
              onChange={(nextStart, nextEnd) => {
                setRange([
                  { format: () => nextStart, valueOf: () => new Date(nextStart).getTime() },
                  { format: () => nextEnd, valueOf: () => new Date(nextEnd).getTime() },
                ]);
                setPage(1);
              }}
            />
            <Select
              style={{ width: 180 }}
              value={appId}
              options={APP_OPTIONS}
              onChange={(value) => {
                setAppId(value);
                setPage(1);
              }}
            />
            <Select
              style={{ width: 160 }}
              value={category}
              options={CATEGORY_OPTIONS}
              onChange={(value) => {
                setCategory(value);
                setPage(1);
              }}
            />
            <Select
              style={{ width: 240 }}
              showSearch
              value={eventName}
              options={eventOptions}
              onChange={(value) => {
                setEventName(value);
                setPage(1);
              }}
            />
          </Space>
        </Card>

        <Row gutter={[16, 16]}>
          {(overview?.apps || []).map((app) => (
            <Col xs={24} md={12} key={app.app_id}>
              <Card size="small" title={app.label}>
                <Row gutter={12}>
                  <Col span={8}>
                    <Statistic title="DAU" value={app.dau} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="区间新增" value={app.new_users} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="今日新增" value={app.new_users_today} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="启动" value={app.launches} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="页面浏览" value={app.screen_views} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="事件总数" value={app.total_events} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="登录" value={app.key_events?.login || 0} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="解锁" value={app.key_events?.unlock || 0} />
                  </Col>
                  <Col span={8}>
                    <Statistic title="打开相册" value={app.key_events?.album_open || 0} />
                  </Col>
                </Row>
              </Card>
            </Col>
          ))}
          {!overview?.apps?.length && (
            <Col span={24}>
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无概览数据" />
            </Col>
          )}
        </Row>

        <Row gutter={[16, 16]}>
          <Col xs={24} md={12}>
            <Card size="small" title="DAU 趋势">
              <TrendChart items={trend} metric="dau" />
            </Card>
          </Col>
          <Col xs={24} md={12}>
            <Card size="small" title="启动 / 页面浏览趋势">
              <TrendChart items={trend} metric="launches" />
            </Card>
          </Col>
        </Row>

        <Card size="small" title="事件明细">
          <Table
            rowKey="id"
            size="small"
            columns={columns}
            dataSource={events}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              showTotal: (value) => `共 ${value} 条`,
              onChange: (nextPage, nextSize) => {
                setPage(nextPage);
                setPageSize(nextSize);
              },
            }}
          />
        </Card>

        <Card size="small" title="事件字典">
          <Space wrap>
            {dictionary.map((item) => (
              <Tag key={item.event_name} color={categoryColor[item.category] || "default"}>
                {item.label} · {item.event_name}
              </Tag>
            ))}
          </Space>
        </Card>
      </Space>
    </Spin>
  );
}

function RangeField(props: {
  start: string;
  end: string;
  onChange: (start: string, end: string) => void;
}) {
  return (
    <Space size={8}>
      <Input
        type="date"
        style={{ width: 150 }}
        value={props.start}
        onChange={(event) => props.onChange(event.target.value || props.start, props.end)}
      />
      <Text type="secondary">至</Text>
      <Input
        type="date"
        style={{ width: 150 }}
        value={props.end}
        onChange={(event) => props.onChange(props.start, event.target.value || props.end)}
      />
    </Space>
  );
}
