import { DatabaseOutlined, SendOutlined, ThunderboltOutlined, UserOutlined } from "@ant-design/icons";
import { Button, Card, Col, Row, Space, Statistic, Table, Tag, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchAccounts, fetchInsJobs, fetchSavedNotes } from "../../../lib/api";
import type { InsCrawlJob, PlatformAccount } from "../../../types";

const { Text } = Typography;

function statusTag(status: string) {
  const map: Record<string, { color: string; label: string }> = {
    pending: { color: "default", label: "排队中" },
    running: { color: "processing", label: "采集中" },
    completed: { color: "green", label: "已完成" },
    partial: { color: "orange", label: "部分成功" },
    failed: { color: "red", label: "失败" },
    cancelled: { color: "purple", label: "已取消" },
  };
  const info = map[status] ?? { color: "default", label: status };
  return <Tag color={info.color}>{info.label}</Tag>;
}

export function InsDashboardPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [jobs, setJobs] = useState<InsCrawlJob[]>([]);
  const [worksTotal, setWorksTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [accountList, jobResult, works] = await Promise.all([
        fetchAccounts("ins"),
        fetchInsJobs(1, 8),
        fetchSavedNotes({ platform: "ins", page: 1, page_size: 1 }),
      ]);
      setAccounts(accountList);
      setJobs(jobResult.items);
      setWorksTotal(works.total);
    } catch {
      // Keep the page usable; individual sections render their empty states.
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const activeJobs = jobs.filter((job) => job.status === "running" || job.status === "pending").length;
  const totalCollected = jobs.reduce((sum, job) => sum + job.succeeded, 0);

  return (
    <div style={{ maxWidth: 1200 }}>
      <PageHeader
        eyebrow="INSTAGRAM"
        title="Instagram 总览"
        description="账号、采集任务与作品入库情况一览"
        action={
          <Button loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic title="账号数" value={accounts.length} prefix={<UserOutlined />} suffix="个" />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic title="已入库作品" value={worksTotal} prefix={<DatabaseOutlined />} suffix="条" />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic title="运行中采集" value={activeJobs} prefix={<ThunderboltOutlined />} suffix="个" />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic title="近期新增" value={totalCollected} prefix={<SendOutlined />} suffix="条" />
          </Card>
        </Col>
      </Row>

      <Card
        title="最近采集任务"
        style={{ marginTop: 16 }}
        extra={<Link to="/platforms/ins/crawl">进入采集页</Link>}
      >
        <Table
          rowKey="id"
          loading={loading}
          dataSource={jobs}
          pagination={false}
          columns={[
            { title: "任务", dataIndex: "id", key: "id", width: 80, render: (value: number) => `#${value}` },
            { title: "账号", dataIndex: "username", key: "username", render: (value: string) => value || "-" },
            { title: "状态", dataIndex: "status", key: "status", render: (value: string) => statusTag(value) },
            {
              title: "结果",
              key: "result",
              render: (_: unknown, record: InsCrawlJob) => (
                <Text type="secondary">
                  成功 {record.succeeded} / 跳过 {record.skipped} / 失败 {record.failed} / 共 {record.total}
                </Text>
              ),
            },
            {
              title: "创建时间",
              dataIndex: "created_at",
              key: "created_at",
              render: (value: string | null) => <Text type="secondary">{value ? value.replace("T", " ").slice(0, 19) : "-"}</Text>,
            },
          ]}
        />
        {accounts.length === 0 && !loading ? (
          <Space style={{ marginTop: 12 }}>
            <Text type="secondary">还没有账号，先去添加 Instagram Cookie。</Text>
            <Link to="/platforms/ins/accounts">前往账号页</Link>
          </Space>
        ) : null}
      </Card>
    </div>
  );
}
