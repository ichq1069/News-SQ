import { Alert, Button, Card, Col, Row, Segmented, Space, Statistic, Table, Tag, Typography } from "antd";
import { ReloadOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";

import { fetchWechatAccounts, fetchWechatMiniImageDetailStats, fetchWechatStatsOverview } from "../../lib/api";
import { formatDate } from "../../lib/datetime";
import type { WechatMiniImageDetailStats, WechatStatsOverview } from "../../types";

const { Title, Text, Paragraph } = Typography;

type RangeDays = 7 | 30;

const CHART_SERIES: { key: keyof WechatStatsOverview["daily"][number]; name: string; color: string }[] = [
  { key: "messages", name: "消息", color: "#1677ff" },
  { key: "scans", name: "扫码", color: "#13c2c2" },
  { key: "unlocks", name: "解锁", color: "#fa8c16" },
  { key: "album_opens", name: "相册打开", color: "#eb2f96" },
  { key: "sq_notes", name: "SQ 笔记", color: "#52c41a" },
  { key: "stb_uploads", name: "STB 上传", color: "#722ed1" },
  { key: "ad_exposures", name: "广告触达", color: "#faad14" },
  { key: "ad_clicks", name: "广告点击", color: "#f5222d" },
];

function formatBytes(value: number): string {
  if (!Number.isFinite(value) || value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${size >= 10 || index === 0 ? size.toFixed(0) : size.toFixed(1)} ${units[index]}`;
}

export function WechatStatsPage() {
  const [days, setDays] = useState<RangeDays>(7);
  const [data, setData] = useState<WechatStatsOverview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [miniAccountId, setMiniAccountId] = useState<number | null>(null);
  const [downloads, setDownloads] = useState<WechatMiniImageDetailStats | null>(null);
  const [downloadsLoading, setDownloadsLoading] = useState(false);
  const [downloadsError, setDownloadsError] = useState<string | null>(null);
  const requestSeq = useRef(0);
  const downloadSeq = useRef(0);

  const load = async (nextDays: RangeDays, refresh = false) => {
    const seq = ++requestSeq.current;
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchWechatStatsOverview({ days: nextDays, refresh });
      if (seq !== requestSeq.current) return;
      setData(payload);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error && err.message ? err.message : "统计数据加载失败，请稍后重试。");
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true })
      .then(({ items }) => {
        const mini = items.find((item) => item.account_type === "mini" && item.enabled);
        setMiniAccountId(mini ? mini.id : null);
      })
      .catch(() => setMiniAccountId(null));
  }, []);

  const loadDownloads = async (accountId: number, nextDays: RangeDays) => {
    const seq = ++downloadSeq.current;
    setDownloadsLoading(true);
    setDownloadsError(null);
    try {
      const payload = await fetchWechatMiniImageDetailStats(accountId, { days: nextDays });
      if (seq !== downloadSeq.current) return;
      setDownloads(payload);
    } catch (err) {
      if (seq !== downloadSeq.current) return;
      setDownloadsError(err instanceof Error && err.message ? err.message : "原图下载记录加载失败，请稍后重试。");
    } finally {
      if (seq === downloadSeq.current) setDownloadsLoading(false);
    }
  };

  useEffect(() => {
    if (!miniAccountId) {
      setDownloads(null);
      return;
    }
    setDownloads(null);
    void loadDownloads(miniAccountId, days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [miniAccountId, days]);

  useEffect(() => {
    // 切换区间时清空旧数据，避免新区间选择器配旧区间数值。
    setData(null);
    void load(days);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days]);

  const audience = data?.audience;
  const sq = data?.sq;
  const stb = data?.stb;
  const ad = data?.ad;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <div>
            <Title level={4} style={{ margin: 0 }}>统一统计</Title>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {data
                ? `${formatDate(data.range.start)} 至 ${formatDate(data.range.end)} · ${data.range.timezone}`
                : "微信观众、SQ 内容与 STB 素材的统一口径"}
            </Text>
          </div>
          <Space>
            <Segmented<RangeDays>
              value={days}
              onChange={(value) => setDays(value)}
              options={[
                { label: "近 7 天", value: 7 },
                { label: "近 30 天", value: 30 },
              ]}
            />
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load(days, true)}>刷新</Button>
          </Space>
        </Space>
      </Card>

      {error ? <Alert type="error" showIcon message={error} /> : null}

      <Card title="微信观众" loading={loading && !data}>
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          统一观众按 UnionID 与渠道身份合并；新增观众、消息、扫码、关注与解锁均按上海时区自然日统计。
        </Paragraph>
        <Row gutter={[16, 16]}>
          <Col xs={12} md={8} lg={4}><Statistic title="统一观众" value={audience?.unified ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="新增观众" value={audience?.new ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="公众号粉丝" value={audience?.official_fans ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="小程序用户" value={audience?.mini_users ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="双端用户" value={audience?.dual_channel ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="区间消息" value={audience?.messages ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="区间扫码" value={audience?.scans ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="区间关注" value={audience?.follows ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="区间解锁" value={audience?.unlocks ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="区间授权" value={audience?.consents ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="相册打开" value={audience?.album_opens ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="草稿 / 发布" value={audience?.drafts ?? 0} suffix={`/ ${audience?.publishes ?? 0}`} /></Col>
        </Row>
      </Card>

      <Card title="SQ 内容" loading={loading && !data}>
        <Row gutter={[16, 16]}>
          <Col xs={12} md={8} lg={4}><Statistic title="笔记" value={sq?.notes ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="图片素材" value={sq?.image_assets ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="视频素材" value={sq?.video_assets ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="采集任务" value={sq?.collect_tasks ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="下载完成" value={sq?.downloads_done ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="下载失败" value={sq?.downloads_failed ?? 0} /></Col>
        </Row>
      </Card>

      <Card
        title="原图下载"
        loading={downloadsLoading && !downloads}
        extra={
          <Button
            icon={<ReloadOutlined />}
            loading={downloadsLoading}
            disabled={!miniAccountId}
            onClick={() => { if (miniAccountId) void loadDownloads(miniAccountId, days); }}
          >
            刷新
          </Button>
        }
      >
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          小程序用户保存原图时即时记录，按当前统计区间展示下载次数、用户、图片与用户组。
        </Paragraph>
        {downloadsError ? <Alert type="error" showIcon message={downloadsError} style={{ marginBottom: 12 }} /> : null}
        {!miniAccountId ? (
          <Text type="secondary">暂无启用的小程序账号</Text>
        ) : downloads ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Row gutter={[16, 16]}>
              <Col xs={12} md={6}><Statistic title="下载次数" value={downloads.total} /></Col>
              <Col xs={12} md={6}><Statistic title="下载用户" value={downloads.user_total} /></Col>
              <Col xs={12} md={6}><Statistic title="涉及图片" value={downloads.by_image.length} /></Col>
              <Col xs={12} md={6}><Statistic title="记录条数" value={downloads.records.length} suffix="/ 最近 100 条" /></Col>
            </Row>
            <div>
              <Text type="secondary">按用户组：</Text>
              {downloads.by_group.length ? (
                <Space wrap style={{ marginLeft: 8 }}>
                  {downloads.by_group.map((row) => (
                    <Tag key={row.group_id} color="blue">{row.name} · {row.count}</Tag>
                  ))}
                </Space>
              ) : (
                <Text type="secondary">暂无数据</Text>
              )}
            </div>
            <div>
              <Text type="secondary">下载最多的图片：</Text>
              {downloads.by_image.length ? (
                <Space wrap style={{ marginLeft: 8 }}>
                  {downloads.by_image.slice(0, 8).map((row) => (
                    <Tag key={row.image_id}>{row.image_id} · {row.count}</Tag>
                  ))}
                </Space>
              ) : (
                <Text type="secondary">暂无数据</Text>
              )}
            </div>
            <Table
              size="small"
              rowKey="id"
              dataSource={downloads.records}
              pagination={{ pageSize: 10, size: "small" }}
              scroll={{ x: 720 }}
              locale={{ emptyText: "暂无下载记录" }}
              columns={[
                { title: "时间", dataIndex: "created_at", width: 150 },
                {
                  title: "用户",
                  dataIndex: "user_uid",
                  width: 160,
                  render: (value: string, row) => value || (row.uid ? `#${row.uid}` : "-"),
                },
                { title: "图片ID", dataIndex: "image_id", width: 220 },
                { title: "相册ID", dataIndex: "album_id", width: 200 },
                {
                  title: "用户组",
                  dataIndex: "groups",
                  render: (value: string[]) => (value.length ? value.join(" / ") : "未分组"),
                },
              ]}
            />
          </Space>
        ) : (
          <Text type="secondary">暂无下载数据</Text>
        )}
      </Card>

      <Card title="STB 相册" loading={loading && !data}>
        {stb && !stb.available ? (
          <Alert type="warning" showIcon message="STB 服务暂不可用" description={stb.error} />
        ) : stb && stb.available ? (
          <Row gutter={[16, 16]}>
            <Col xs={12} md={6}><Statistic title="相册数" value={stb.albums} /></Col>
            <Col xs={12} md={6}><Statistic title="图片数" value={stb.images} /></Col>
            <Col xs={12} md={6}><Statistic title="存储占用" value={formatBytes(stb.storage_bytes)} /></Col>
            <Col xs={12} md={6}><Statistic title="区间上传" value={stb.uploads} /></Col>
          </Row>
        ) : (
          <Text type="secondary">暂无数据</Text>
        )}
      </Card>

      <Card title="广告数据" loading={loading && !data}>
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          广告触达按小程序发放的激励凭证统计，广告点击按用户完成广告观看后的点击回传统计；解锁数为同期相册解锁次数。
        </Paragraph>
        <Row gutter={[16, 16]}>
          <Col xs={12} md={8} lg={4}><Statistic title="广告触达" value={ad?.exposures ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="广告点击" value={ad?.clicks ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="点击率" value={ad?.ctr ?? 0} suffix="%" precision={1} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="广告解锁" value={ad?.unlocks ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="启用广告位" value={ad?.units ?? 0} /></Col>
          <Col xs={12} md={8} lg={4}><Statistic title="激励视频位" value={ad?.rewarded_units ?? 0} /></Col>
        </Row>
      </Card>

      <Card title="按日趋势" loading={loading && !data}>
        <Paragraph type="secondary" style={{ marginTop: -8 }}>
          按上海时区自然日统计；STB 不可用时上传趋势显示为 0。
        </Paragraph>
        <div style={{ width: "100%", height: 320 }}>
          <ResponsiveContainer>
            <LineChart data={data?.daily ?? []}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="day" />
              <YAxis allowDecimals={false} />
              <ChartTooltip />
              <Legend />
              {CHART_SERIES.map((series) => (
                <Line
                  key={series.key}
                  type="monotone"
                  dataKey={series.key}
                  name={series.name}
                  stroke={series.color}
                  strokeWidth={2}
                  dot={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </Space>
  );
}
