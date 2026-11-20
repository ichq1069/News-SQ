import { useCallback, useEffect, useState } from "react";
import { Alert, Breadcrumb, Button, Card, Empty, message, Space, Spin, Table, Tag, Typography } from "antd";
import { FolderOutlined, FileOutlined, ReloadOutlined, HomeOutlined } from "@ant-design/icons";
import { fetchR2Directory, fetchR2Stats } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { R2DirectoryResult, R2FolderStat, R2StatsResult } from "../../types";

const { Text, Title } = Typography;

function formatBytes(n: number): string {
  if (!Number.isFinite(n) || n < 0) return "-";
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB", "TB", "PB"];
  let v = n / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 100 ? 0 : v >= 10 ? 1 : 2)} ${units[i]}`;
}

type FileRow = R2DirectoryResult["files"][number];

export function R2DirectoryPage() {
  const [prefix, setPrefix] = useState("");
  const [dir, setDir] = useState<R2DirectoryResult | null>(null);
  const [moreFiles, setMoreFiles] = useState<FileRow[]>([]);
  const [nextToken, setNextToken] = useState<string | null>(null);
  const [stats, setStats] = useState<R2StatsResult | null>(null);
  const [loadingDir, setLoadingDir] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadingStats, setLoadingStats] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDirectory = useCallback(async (p: string) => {
    setLoadingDir(true);
    setError(null);
    try {
      const r = await fetchR2Directory({ prefix: p });
      setDir(r);
      setMoreFiles([]);
      setNextToken(r.next_token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "目录加载失败");
      setDir(null);
      setNextToken(null);
    } finally {
      setLoadingDir(false);
    }
  }, []);

  const loadMoreFiles = useCallback(async () => {
    if (!nextToken || !dir) return;
    setLoadingMore(true);
    try {
      const r = await fetchR2Directory({ prefix: dir.prefix, continuation_token: nextToken });
      setMoreFiles((prev) => [...prev, ...r.files]);
      setNextToken(r.next_token);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载更多失败");
    } finally {
      setLoadingMore(false);
    }
  }, [dir, nextToken]);

  const loadStats = useCallback(async (p: string) => {
    setLoadingStats(true);
    try {
      let attempts = 0;
      for (;;) {
        const data = await fetchR2Stats({ prefix: p });
        setStats(data);
        if (!data.refreshing || attempts >= 40) break;
        attempts += 1;
        await new Promise((resolve) => setTimeout(resolve, 2000));
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "统计加载失败");
      setStats(null);
    } finally {
      setLoadingStats(false);
    }
  }, []);

  useEffect(() => {
    void loadDirectory(prefix);
    void loadStats(prefix);
  }, [prefix, loadDirectory, loadStats]);

  const pathParts = prefix.split("/").filter(Boolean);
  const breadcrumbItems = [
    {
      title: (
        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
          <HomeOutlined /> 根目录
        </span>
      ),
      onClick: () => setPrefix(""),
    },
    ...pathParts.map((part, idx) => {
      const target = `${pathParts.slice(0, idx + 1).join("/")}/`;
      const isLast = idx === pathParts.length - 1;
      return {
        title: isLast ? <Text strong>{part}</Text> : part,
        ...(isLast ? {} : { onClick: () => setPrefix(target) }),
      };
    }),
  ];

  const allFiles = [...(dir?.files || []), ...moreFiles];

  const folderColumns = [
    {
      title: "文件夹",
      dataIndex: "name",
      key: "name",
      render: (name: string, row: R2FolderStat) => (
        <a onClick={() => setPrefix(row.prefix)}>
          <FolderOutlined style={{ marginRight: 6, color: "#faad14" }} />
          {name}
        </a>
      ),
    },
    {
      title: "文件数",
      dataIndex: "objects",
      key: "objects",
      width: 120,
      align: "right" as const,
      render: (v: number) => v.toLocaleString(),
    },
    {
      title: "存储量",
      dataIndex: "size",
      key: "size",
      width: 140,
      align: "right" as const,
      render: (v: number) => formatBytes(v),
    },
    {
      title: "操作",
      key: "action",
      width: 90,
      render: (_: unknown, row: R2FolderStat) => (
        <Button size="small" onClick={() => setPrefix(row.prefix)}>
          进入
        </Button>
      ),
    },
  ];

  const fileColumns = [
    {
      title: "文件",
      dataIndex: "name",
      key: "name",
      render: (name: string) => (
        <span>
          <FileOutlined style={{ marginRight: 6, color: "#1677ff" }} />
          {name}
        </span>
      ),
    },
    {
      title: "大小",
      dataIndex: "size",
      key: "size",
      width: 120,
      align: "right" as const,
      render: (v: number) => formatBytes(v),
    },
    {
      title: "修改时间",
      dataIndex: "last_modified",
      key: "last_modified",
      width: 180,
      render: (v: string) => (v ? formatDateTime(v) : "-"),
    },
    {
      title: "链接",
      key: "url",
      width: 80,
      render: (_: unknown, row: FileRow) => (
        <a href={row.url} target="_blank" rel="noreferrer">
          打开
        </a>
      ),
    },
  ];

  return (
    <div>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }}>
        <Space>
          <Title level={4} style={{ margin: 0 }}>
            R2 文件目录
          </Title>
          {dir?.bucket && <Tag>{dir.bucket}</Tag>}
          {stats?.truncated && <Tag color="orange">统计已截断</Tag>}
        </Space>
        <Button
          icon={<ReloadOutlined />}
          loading={loadingDir || loadingStats}
          onClick={() => {
            void loadDirectory(prefix);
            void loadStats(prefix);
          }}
        >
          刷新
        </Button>
      </Space>

      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}

      <Card size="small" style={{ marginBottom: 16 }}>
        <Breadcrumb items={breadcrumbItems} />
      </Card>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginBottom: 16 }}>
        <Card size="small">
          <Text type="secondary">文件总数</Text>
          <div style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>
            {loadingStats && !stats ? <Spin size="small" /> : (stats?.total_objects ?? 0).toLocaleString()}
          </div>
          {stats && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              当前目录直下 {stats.direct_objects.toLocaleString()} 个
              {stats.truncated ? "（扫描截断）" : ""}
            </Text>
          )}
        </Card>
        <Card size="small">
          <Text type="secondary">存储量</Text>
          <div style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>
            {loadingStats && !stats ? <Spin size="small" /> : formatBytes(stats?.total_size ?? 0)}
          </div>
          {stats && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              直下文件 {formatBytes(stats.direct_size)}
            </Text>
          )}
        </Card>
        <Card size="small">
          <Text type="secondary">下级文件夹</Text>
          <div style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>
            {loadingStats && !stats ? <Spin size="small" /> : (stats?.folders.length ?? 0).toLocaleString()}
          </div>
          {stats && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              扫描耗时 {stats.elapsed_ms}ms
            </Text>
          )}
        </Card>
        <Card size="small">
          <Text type="secondary">本级列出</Text>
          <div style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>
            {(stats?.folders.length ?? dir?.folders.length ?? 0).toLocaleString()} 夹 / {allFiles.length.toLocaleString()} 文件
          </div>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {dir?.is_truncated ? "文件列表可继续加载" : "本级已列完"}
            {stats?.refreshing ? " · 统计计算中" : stats?.stale ? " · 旧数据后台刷新" : stats?.cached ? " · 统计缓存" : ""}
          </Text>
        </Card>
      </div>

      <Card
        size="small"
        title={`下级文件夹（${stats?.folders.length ?? 0}）`}
        style={{ marginBottom: 16 }}
        extra={loadingStats ? <Spin size="small" /> : null}
      >
        {!stats && loadingStats ? (
          <div style={{ textAlign: "center", padding: 32 }}>
            <Spin />
          </div>
        ) : (stats?.folders.length ?? 0) === 0 ? (
          <Empty description="无下级文件夹" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <Table<R2FolderStat>
            size="small"
            rowKey="prefix"
            loading={loadingStats}
            dataSource={stats?.folders || []}
            columns={folderColumns}
            pagination={stats && stats.folders.length > 50 ? { pageSize: 50, showSizeChanger: false } : false}
            scroll={{ y: 360 }}
          />
        )}
      </Card>

      <Card
        size="small"
        title={`本级文件（${allFiles.length}${dir?.is_truncated ? "+" : ""}）`}
        extra={
          <Space>
            {dir?.is_truncated && nextToken && (
              <Button size="small" loading={loadingMore} onClick={() => void loadMoreFiles()}>
                加载更多
              </Button>
            )}
            {loadingDir && <Spin size="small" />}
          </Space>
        }
      >
        {!dir && loadingDir ? (
          <div style={{ textAlign: "center", padding: 32 }}>
            <Spin />
          </div>
        ) : allFiles.length === 0 ? (
          <Empty description="本级无文件" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        ) : (
          <Table size="small" rowKey="key" loading={loadingDir} dataSource={allFiles} columns={fileColumns} pagination={{ pageSize: 50, showSizeChanger: false }} />
        )}
      </Card>
    </div>
  );
}
