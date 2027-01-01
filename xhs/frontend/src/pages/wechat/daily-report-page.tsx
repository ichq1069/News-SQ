import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Input,
  message,
  Modal,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import axios from "axios";

import {
  fetchWechatDailyReportLogs,
  fetchWechatDailyStats,
  fetchWechatStatsTrend,
  previewWechatDailyReport,
  sendWechatDailyReport,
  syncWechatDailyStats,
} from "../../lib/api";
import type {
  WechatDailyArticle,
  WechatDailyStats,
  WechatStatsTrend,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

const errorText = (caught: unknown) => {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return "请求失败，请稍后重试";
};

type ReportLog = { id: number; report_date: string; to: string; ok: boolean; error: string; created_at?: string | null };

export function WechatDailyReportPage() {
  const [date, setDate] = useState("");
  const [data, setData] = useState<WechatDailyStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [sending, setSending] = useState(false);
  const [trendDays, setTrendDays] = useState(14);
  const [trend, setTrend] = useState<WechatStatsTrend | null>(null);
  const [trendLoading, setTrendLoading] = useState(false);
  const [logs, setLogs] = useState<ReportLog[]>([]);
  const [preview, setPreview] = useState<{ subject: string; text: string } | null>(null);

  const loadDaily = useCallback(async (targetDate: string, refresh = false) => {
    setLoading(true);
    try {
      const resp = await fetchWechatDailyStats({ date: targetDate, refresh });
      setData(resp);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTrend = useCallback(async (days: number) => {
    setTrendLoading(true);
    try {
      const resp = await fetchWechatStatsTrend({ days });
      setTrend(resp);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setTrendLoading(false);
    }
  }, []);

  const loadLogs = useCallback(async () => {
    try {
      const resp = await fetchWechatDailyReportLogs(14);
      setLogs(resp.items || []);
    } catch {
      // 忽略日志加载失败
    }
  }, []);

  useEffect(() => {
    void loadDaily(date);
  }, [date, loadDaily]);

  useEffect(() => {
    void loadTrend(trendDays);
  }, [trendDays, loadTrend]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const syncNow = async () => {
    setSyncing(true);
    try {
      const resp = await syncWechatDailyStats({ date, days: 1 });
      const failed = (resp.accounts || []).filter((a) => a.source === "error").length;
      message.success(failed ? `同步完成，${failed} 个账号失败` : "同步完成");
      await loadDaily(date);
      await loadTrend(trendDays);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setSyncing(false);
    }
  };

  const sendReport = async () => {
    setSending(true);
    try {
      const resp = await sendWechatDailyReport({ date });
      if (resp.ok) message.success(`日报已发送至 ${resp.to}`);
      else message.warning(`未发送成功：${resp.error || "SMTP 未配置或发送失败"}`);
      await loadLogs();
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setSending(false);
    }
  };

  const openPreview = async () => {
    try {
      const resp = await previewWechatDailyReport(date);
      setPreview(resp);
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const articleColumns: ColumnsType<WechatDailyArticle> = [
    { title: "标题", dataIndex: "title", render: (v: string) => v || "未命名" },
    { title: "阅读", dataIndex: "read_count", width: 90 },
    { title: "分享", dataIndex: "share_count", width: 80 },
    { title: "收藏", dataIndex: "fav_count", width: 80 },
    {
      title: "来源",
      dataIndex: "source",
      width: 90,
      render: (v: string) => (v === "datacube" ? <Tag color="blue">datacube</Tag> : <Tag>本地</Tag>),
    },
  ];

  const trendColumns: ColumnsType<WechatStatsTrend["items"][number]> = [
    { title: "日期", dataIndex: "date", width: 120 },
    { title: "总粉丝", dataIndex: "fans_total", width: 100 },
    { title: "新增", dataIndex: "new_fans", width: 80 },
    { title: "取关", dataIndex: "cancel_fans", width: 80 },
    { title: "净增", dataIndex: "net_fans", width: 80 },
    { title: "阅读", dataIndex: "read_count", width: 90 },
    { title: "分享", dataIndex: "share_count", width: 80 },
    { title: "收藏", dataIndex: "fav_count", width: 80 },
  ];

  const logColumns: ColumnsType<ReportLog> = [
    { title: "日期", dataIndex: "report_date", width: 120 },
    { title: "收件人", dataIndex: "to" },
    {
      title: "状态",
      dataIndex: "ok",
      width: 90,
      render: (v: boolean) => (v ? <Tag color="green">已发送</Tag> : <Tag color="red">失败</Tag>),
    },
    { title: "说明", dataIndex: "error" },
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (v: string | null) => (v ? formatDateTime(v) : "-"),
    },
  ];

  const totals = data?.totals;
  const accounts = useMemo(() => data?.accounts || [], [data]);

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title="公众号日报"
        extra={
          <Space wrap>
            <Input
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
              style={{ width: 150 }}
              allowClear
            />
            <Button onClick={() => void loadDaily(date, true)} loading={loading}>
              刷新
            </Button>
            <Button onClick={() => void syncNow()} loading={syncing}>
              同步微信数据
            </Button>
            <Button onClick={() => void openPreview()}>
              预览日报
            </Button>
            <Button type="primary" onClick={() => void sendReport()} loading={sending}>
              发送日报邮件
            </Button>
          </Space>
        }
      >
        <Spin spinning={loading}>
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Alert
              type="info"
              showIcon
              message={
                data
                  ? `统计日期：${data.date}（默认昨天，T+1）${data.synced ? "" : " · 当日尚未同步，可点击「同步微信数据」"}`
                  : "加载中…"
              }
              description="阅读/分享/收藏来自微信 datacube（需认证服务号的数据分析权限）；无权限的订阅号自动降级为本地数据（粉丝数来自本地订阅者、文章来自当日已发布草稿）。每天 07:30 自动同步并发送邮件日报。"
            />
            <Row gutter={16}>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="总粉丝" value={totals?.fans_total ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="新增" value={totals?.new_fans ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="取关" value={totals?.cancel_fans ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="净增" value={totals?.net_fans ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="文章阅读" value={totals?.read_count ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="分享" value={totals?.share_count ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="收藏" value={totals?.fav_count ?? 0} />
              </Col>
              <Col xs={12} md={6} lg={3}>
                <Statistic title="文章数" value={totals?.article_count ?? 0} />
              </Col>
            </Row>
          </Space>
        </Spin>
      </Card>

      <Card title="分账号明细" loading={loading && !data}>
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          {accounts.length === 0 ? (
            <Text type="secondary">暂无账号数据</Text>
          ) : (
            accounts.map((account) => (
              <Card
                key={account.account_id}
                size="small"
                title={
                  <Space>
                    <span>{account.name}</span>
                    {account.account_type ? <Tag>{account.account_type}</Tag> : null}
                    {account.source === "datacube" ? (
                      <Tag color="blue">datacube</Tag>
                    ) : account.source === "local" ? (
                      <Tag color="orange">本地降级</Tag>
                    ) : (
                      <Tag>未同步</Tag>
                    )}
                  </Space>
                }
              >
                <Space direction="vertical" size={10} style={{ width: "100%" }}>
                  {account.error ? <Alert type="warning" showIcon message={account.error} /> : null}
                  <Row gutter={16}>
                    <Col span={4}>
                      <Statistic title="总粉丝" value={account.fans_total} />
                    </Col>
                    <Col span={4}>
                      <Statistic title="新增" value={account.new_fans} />
                    </Col>
                    <Col span={4}>
                      <Statistic title="取关" value={account.cancel_fans} />
                    </Col>
                    <Col span={4}>
                      <Statistic title="净增" value={account.net_fans} />
                    </Col>
                    <Col span={4}>
                      <Statistic title="阅读" value={account.read_total} />
                    </Col>
                    <Col span={4}>
                      <Statistic title="分享" value={account.share_total} />
                    </Col>
                  </Row>
                  <Table
                    rowKey={(row) => row.msg_id || row.title}
                    size="small"
                    columns={articleColumns}
                    dataSource={account.articles || []}
                    pagination={false}
                    locale={{ emptyText: "当日无发布文章" }}
                  />
                </Space>
              </Card>
            ))
          )}
        </Space>
      </Card>

      <Card
        title="趋势"
        extra={
          <Segmented
            value={trendDays}
            options={[
              { label: "7 天", value: 7 },
              { label: "14 天", value: 14 },
              { label: "30 天", value: 30 },
            ]}
            onChange={(value) => setTrendDays(Number(value))}
          />
        }
      >
        <Spin spinning={trendLoading}>
          <Table
            rowKey="date"
            size="small"
            columns={trendColumns}
            dataSource={trend?.items || []}
            pagination={false}
            locale={{ emptyText: "暂无趋势数据" }}
          />
        </Spin>
      </Card>

      <Card title="日报发送记录">
        <Table
          rowKey="id"
          size="small"
          columns={logColumns}
          dataSource={logs}
          pagination={false}
          locale={{ emptyText: "暂无发送记录" }}
        />
      </Card>

      <Modal
        open={Boolean(preview)}
        title={preview?.subject || "日报预览"}
        footer={null}
        onCancel={() => setPreview(null)}
        width={640}
      >
        <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", margin: 0 }}>
          {preview?.text || ""}
        </pre>
      </Modal>
    </Space>
  );
}
