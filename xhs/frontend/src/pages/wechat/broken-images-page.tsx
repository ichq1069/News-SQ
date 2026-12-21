import {
  Alert,
  Button,
  Card,
  Col,
  Drawer,
  Image,
  Modal,
  Pagination,
  Progress,
  Row,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import { DeleteOutlined, PictureOutlined, ReloadOutlined, SyncOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useRef, useState } from "react";

import {
  deleteAllWechatBindingBrokenImages,
  deleteWechatBrokenImage,
  fetchWechatBindingBrokenImages,
  fetchWechatBrokenOverview,
  refreshWechatBrokenImage,
  startWechatBindingBrokenRefresh,
  startWechatBrokenScan,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatBackgroundTask,
  WechatBrokenImageItem,
  WechatBrokenScan,
  WechatBrokenScanItem,
} from "../../types";

const { Text, Title } = Typography;

const TASK_KIND_LABEL: Record<string, string> = {
  broken_scan: "失效检测",
  broken_refresh: "批量恢复",
};

const TASK_STATE_META: Record<string, { label: string; color: string }> = {
  running: { label: "运行中", color: "processing" },
  done: { label: "已完成", color: "green" },
  failed: { label: "失败", color: "red" },
};

type DetailState = {
  binding_id: number;
  album_id: string;
  album_name: string;
  total: number;
  page: number;
  limit: number;
  items: WechatBrokenImageItem[];
};

type SelectedBinding = { binding_id: number; album_id: string; album_name: string };

function taskPercent(task: WechatBackgroundTask): number {
  if (task.state === "done") return 100;
  if (!task.total) return 0;
  return Math.min(100, Math.round((task.processed / task.total) * 100));
}

function progressText(task: WechatBackgroundTask): string {
  return `${task.processed}/${task.total}（成功 ${task.success}，失败 ${task.failed}）`;
}

function imageKey(row: WechatBrokenImageItem): string {
  return String(row._id || row.id || "");
}

export function WechatBrokenImagesPage() {
  const [overview, setOverview] = useState<{
    scan: WechatBrokenScan;
    running_scan: WechatBackgroundTask | null;
    tasks: WechatBackgroundTask[];
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [scanLoading, setScanLoading] = useState(false);
  const [selected, setSelected] = useState<SelectedBinding | null>(null);
  const [detail, setDetail] = useState<DetailState | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailPage, setDetailPage] = useState(1);
  const [itemBusy, setItemBusy] = useState<Record<string, string>>({});
  const autoScanRef = useRef(false);
  const prevRefreshRunningRef = useRef(false);
  const selectedRef = useRef<SelectedBinding | null>(null);
  const detailPageRef = useRef(1);
  selectedRef.current = selected;
  detailPageRef.current = detailPage;

  const loadOverview = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await fetchWechatBrokenOverview();
      setOverview(data);
    } catch (error) {
      if (!silent) {
        message.error(error instanceof Error && error.message ? error.message : "加载失效图片概览失败");
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const loadBrokenList = useCallback(
    async (bindingId: number, page = 1, silent = false) => {
      if (!silent) setDetailLoading(true);
      try {
        const data = await fetchWechatBindingBrokenImages(bindingId, { page, limit: 20 });
        setDetail(data);
        setDetailPage(data.page || page);
      } catch (error) {
        if (!silent) {
          message.error(error instanceof Error && error.message ? error.message : "加载失效图片失败");
        }
      } finally {
        if (!silent) setDetailLoading(false);
      }
    },
    []
  );

  const handleScan = useCallback(async () => {
    setScanLoading(true);
    try {
      const result = await startWechatBrokenScan();
      message.success(result.already_running ? "后台检测正在进行中" : "已启动后台检测任务");
      await loadOverview(true);
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "启动检测失败");
    } finally {
      setScanLoading(false);
    }
  }, [loadOverview]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (!overview || autoScanRef.current) return;
    if (!overview.scan.finished_at && !overview.running_scan) {
      autoScanRef.current = true;
      void handleScan();
    }
  }, [overview, handleScan]);

  const refreshRunning = Boolean(
    selected &&
      (overview?.tasks || []).some(
        (task) => task.kind === "broken_refresh" && task.state === "running" && String(task.key) === String(selected.binding_id)
      )
  );
  const hasRunning = Boolean(overview?.running_scan) || Boolean((overview?.tasks || []).some((task) => task.state === "running"));

  useEffect(() => {
    if (!hasRunning) return;
    const timer = window.setInterval(() => {
      void loadOverview(true);
      const current = selectedRef.current;
      if (current) {
        const running = (overview?.tasks || []).some(
          (task) => task.kind === "broken_refresh" && task.state === "running" && String(task.key) === String(current.binding_id)
        );
        if (running) void loadBrokenList(current.binding_id, detailPageRef.current, true);
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [hasRunning, loadOverview, loadBrokenList, overview?.tasks]);

  useEffect(() => {
    const previous = prevRefreshRunningRef.current;
    prevRefreshRunningRef.current = refreshRunning;
    if (previous && !refreshRunning && selected) {
      void loadBrokenList(selected.binding_id, detailPageRef.current, true);
      void loadOverview(true);
      const latestTask = (overview?.tasks || []).find(
        (task) => task.kind === "broken_refresh" && String(task.key) === String(selected.binding_id)
      );
      if (latestTask?.state === "done") {
        message.success(latestTask.message || "失效图片恢复完成");
      } else if (latestTask?.state === "failed") {
        message.error(latestTask.error || latestTask.message || "失效图片恢复失败");
      }
    }
  }, [refreshRunning, selected, overview?.tasks, loadBrokenList, loadOverview]);

  const openDetail = (row: WechatBrokenScanItem) => {
    setSelected({ binding_id: row.binding_id, album_id: row.album_id, album_name: row.album_name });
    setDetail(null);
    setDetailPage(1);
    void loadBrokenList(row.binding_id, 1);
  };

  const closeDetail = () => {
    setSelected(null);
    setDetail(null);
    setDetailPage(1);
  };

  const handleRefreshOne = async (row: WechatBrokenImageItem) => {
    if (!selected) return;
    const key = imageKey(row);
    if (!key) return;
    setItemBusy((prev) => ({ ...prev, [key]: "refresh" }));
    try {
      await refreshWechatBrokenImage(selected.binding_id, key);
      message.success("已重新拉取");
      await loadBrokenList(selected.binding_id, detailPage, true);
      void loadOverview(true);
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "重新拉取失败");
    } finally {
      setItemBusy((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const handleDeleteOne = (row: WechatBrokenImageItem) => {
    if (!selected) return;
    const key = imageKey(row);
    if (!key) return;
    Modal.confirm({
      title: "删除失效图片",
      content: "删除后不可恢复，确认删除这张失效图片？",
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        setItemBusy((prev) => ({ ...prev, [key]: "delete" }));
        try {
          await deleteWechatBrokenImage(selected.binding_id, key);
          message.success("已删除");
          await loadBrokenList(selected.binding_id, detailPage, true);
          void loadOverview(true);
        } catch (error) {
          message.error(error instanceof Error && error.message ? error.message : "删除失败");
        } finally {
          setItemBusy((prev) => {
            const next = { ...prev };
            delete next[key];
            return next;
          });
        }
      },
    });
  };

  const handleRefreshAll = async () => {
    if (!selected) return;
    try {
      const result = await startWechatBindingBrokenRefresh(selected.binding_id);
      message.success(result.already_running ? "该相册正在批量恢复中" : "已启动后台批量恢复任务");
      await loadOverview(true);
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "启动批量恢复失败");
    }
  };

  const handleDeleteAll = () => {
    if (!selected) return;
    const total = detail?.total || 0;
    if (!total) {
      message.info("暂无失效图片");
      return;
    }
    Modal.confirm({
      title: "清理全部失效图片",
      content: `确认永久删除「${selected.album_name || selected.album_id}」内全部 ${total} 张失效图片？删除后不可恢复，建议先「一键恢复」。`,
      okText: "清理全部",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          const result = await deleteAllWechatBindingBrokenImages(selected.binding_id);
          message.success(`已清理 ${result.deleted}/${result.total} 张失效图片`);
          await loadBrokenList(selected.binding_id, 1, true);
          void loadOverview(true);
        } catch (error) {
          message.error(error instanceof Error && error.message ? error.message : "清理失败");
        }
      },
    });
  };

  const scan = overview?.scan;
  const scanItems = scan?.items || [];
  const tasks = overview?.tasks || [];
  const runningScan = overview?.running_scan || null;
  const bindingTask = selected
    ? tasks.find((task) => task.kind === "broken_refresh" && String(task.key) === String(selected.binding_id))
    : undefined;
  const bindingTaskRunning = bindingTask?.state === "running";

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card loading={loading && !overview}>
        <Space
          wrap
          style={{ justifyContent: "space-between", width: "100%", alignItems: "flex-start" }}
        >
          <div>
            <Title level={4} style={{ margin: 0 }}>
              <PictureOutlined /> 失效图片检测
            </Title>
            <Text type="secondary" style={{ fontSize: 12 }}>
              由后台定时检测各相册失效图片（默认每 6 小时一次），也可手动触发；检测与批量恢复均在后台任务中执行。
            </Text>
          </div>
          <Space wrap>
            <Button
              type="primary"
              icon={<SyncOutlined />}
              loading={scanLoading || Boolean(runningScan)}
              onClick={() => void handleScan()}
            >
              {runningScan ? "检测中…" : "开始检测"}
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void loadOverview()}>
              刷新
            </Button>
          </Space>
        </Space>
        {runningScan ? (
          <Alert
            style={{ marginTop: 12 }}
            type="info"
            showIcon
            message={`后台检测进行中：${progressText(runningScan)}`}
            description={<Progress percent={taskPercent(runningScan)} size="small" />}
          />
        ) : null}
        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          <Col xs={12} md={6}>
            <Statistic title="失效图片" value={scan?.total ?? 0} />
          </Col>
          <Col xs={12} md={6}>
            <Statistic title="涉及相册" value={scanItems.length} />
          </Col>
          <Col xs={12} md={6}>
            <Statistic
              title="上次检测"
              value={scan?.finished_at ? formatDateTime(scan.finished_at) : "尚未检测"}
              valueStyle={{ fontSize: 16 }}
            />
          </Col>
          <Col xs={12} md={6}>
            <Statistic title="检测失败相册" value={scan?.failed_bindings ?? 0} />
          </Col>
        </Row>
      </Card>

      <Card title="检测结果" size="small">
        <Table<WechatBrokenScanItem>
          rowKey="binding_id"
          size="small"
          loading={loading && !overview}
          dataSource={scanItems}
          pagination={false}
          locale={{ emptyText: scan?.finished_at ? "未检测到失效图片" : "尚未完成检测" }}
          columns={[
            {
              title: "相册",
              dataIndex: "album_name",
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Text strong>{value || row.album_id}</Text>
                  <Text type="secondary" style={{ fontSize: 11 }}>
                    {row.album_id}
                  </Text>
                </Space>
              ),
            },
            { title: "绑定 ID", dataIndex: "binding_id", width: 100 },
            {
              title: "失效数量",
              dataIndex: "count",
              width: 120,
              render: (value: number) => <Tag color="red">{value} 张</Tag>,
            },
            {
              title: "操作",
              key: "actions",
              width: 160,
              render: (_, row) => (
                <Button
                  size="small"
                  type="primary"
                  ghost
                  onClick={() => openDetail(row)}
                >
                  查看并处理
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <Card title="后台任务" size="small">
        <Table<WechatBackgroundTask>
          rowKey="id"
          size="small"
          loading={loading && !overview}
          dataSource={tasks}
          pagination={{ pageSize: 8, hideOnSinglePage: true }}
          locale={{ emptyText: "暂无后台任务" }}
          columns={[
            {
              title: "任务",
              dataIndex: "title",
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Text>{value}</Text>
                  {row.message ? (
                    <Text type="secondary" style={{ fontSize: 11 }}>
                      {row.message}
                    </Text>
                  ) : null}
                  {row.last_error && row.state === "running" ? (
                    <Text type="warning" style={{ fontSize: 11 }}>
                      最近错误：{row.last_error}
                    </Text>
                  ) : null}
                </Space>
              ),
            },
            {
              title: "类型",
              dataIndex: "kind",
              width: 110,
              render: (value: string) => <Tag>{TASK_KIND_LABEL[value] || value}</Tag>,
            },
            {
              title: "状态",
              dataIndex: "state",
              width: 100,
              render: (value: string, row) => {
                const meta = TASK_STATE_META[value] || { label: value, color: "default" };
                return (
                  <Space direction="vertical" size={2}>
                    <Tag color={meta.color}>{meta.label}</Tag>
                    {row.error ? (
                      <Text type="danger" style={{ fontSize: 11 }}>
                        {row.error}
                      </Text>
                    ) : null}
                  </Space>
                );
              },
            },
            {
              title: "进度",
              key: "progress",
              width: 220,
              render: (_, row) => (
                <Space direction="vertical" size={2} style={{ width: "100%" }}>
                  <Text type="secondary" style={{ fontSize: 11 }}>
                    {progressText(row)}
                  </Text>
                  <Progress percent={taskPercent(row)} size="small" showInfo={false} status={row.state === "failed" ? "exception" : undefined} />
                </Space>
              ),
            },
            {
              title: "时间",
              key: "time",
              width: 180,
              render: (_, row) => (
                <Space direction="vertical" size={0}>
                  <Text style={{ fontSize: 12 }}>开始 {row.started_at ? formatDateTime(row.started_at) : "-"}</Text>
                  <Text type="secondary" style={{ fontSize: 11 }}>
                    结束 {row.finished_at ? formatDateTime(row.finished_at) : "-"}
                  </Text>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Drawer
        open={Boolean(selected)}
        onClose={closeDetail}
        width={860}
        title={
          selected
            ? `失效图片 · ${selected.album_name || selected.album_id}`
            : "失效图片"
        }
        extra={
          <Space wrap>
            <Button
              type="primary"
              icon={<SyncOutlined />}
              loading={Boolean(bindingTaskRunning)}
              onClick={() => void handleRefreshAll()}
            >
              {bindingTaskRunning ? "恢复中…" : "一键恢复全部"}
            </Button>
            <Button
              danger
              icon={<DeleteOutlined />}
              disabled={Boolean(bindingTaskRunning) || !detail?.total}
              onClick={handleDeleteAll}
            >
              清理全部
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => selected && void loadBrokenList(selected.binding_id, detailPage)}
            >
              刷新
            </Button>
          </Space>
        }
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          {bindingTask ? (
            <Alert
              type={bindingTask.state === "failed" ? "error" : bindingTask.state === "done" ? "success" : "info"}
              showIcon
              message={
                bindingTask.state === "running"
                  ? `批量恢复进行中：${progressText(bindingTask)}`
                  : bindingTask.message || (bindingTask.state === "failed" ? "批量恢复失败" : "批量恢复完成")
              }
              description={
                bindingTask.state === "running" ? (
                  <Progress percent={taskPercent(bindingTask)} size="small" />
                ) : undefined
              }
            />
          ) : null}
          <Text type="secondary" style={{ fontSize: 12 }}>
            单张可重新拉取或删除；「一键恢复全部」会在后台尝试重新解析所有失效图片，完成后仍失败的再清理。
          </Text>
          <Table<WechatBrokenImageItem>
            rowKey={(row) => imageKey(row) || String(row.url || Math.random())}
            size="small"
            loading={detailLoading}
            dataSource={detail?.items || []}
            pagination={false}
            locale={{ emptyText: "暂无失效图片" }}
            scroll={{ x: 760 }}
            columns={[
              {
                title: "图片",
                key: "image",
                width: 90,
                render: (_, row) => {
                  const src = String(row.thumb || row.url || "");
                  return src ? (
                    <Image
                      src={src}
                      width={56}
                      height={56}
                      style={{ objectFit: "cover", borderRadius: 6 }}
                      fallback="data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='56' height='56'><rect width='56' height='56' fill='%23f5f5f5'/></svg>"
                    />
                  ) : (
                    "-"
                  );
                },
              },
              {
                title: "名称 / ID",
                key: "name",
                render: (_, row) => (
                  <Space direction="vertical" size={0}>
                    <Text>{String(row.name || row.filename || "未命名图片")}</Text>
                    <Text type="secondary" style={{ fontSize: 11 }}>
                      {imageKey(row)}
                    </Text>
                  </Space>
                ),
              },
              {
                title: "失效时间",
                dataIndex: "brokenAt",
                width: 160,
                render: (value?: string) => (value ? formatDateTime(value) : "-"),
              },
              {
                title: "原因",
                dataIndex: "brokenReason",
                width: 90,
                render: (value?: string) => value || "-",
              },
              {
                title: "操作",
                key: "actions",
                width: 190,
                render: (_, row) => {
                  const key = imageKey(row);
                  const busy = itemBusy[key];
                  return (
                    <Space size={4}>
                      <Button
                        size="small"
                        loading={busy === "refresh"}
                        disabled={Boolean(bindingTaskRunning) || Boolean(busy && busy !== "refresh")}
                        onClick={() => void handleRefreshOne(row)}
                      >
                        重新拉取
                      </Button>
                      <Button
                        size="small"
                        danger
                        loading={busy === "delete"}
                        disabled={Boolean(bindingTaskRunning) || Boolean(busy && busy !== "delete")}
                        onClick={() => handleDeleteOne(row)}
                      >
                        删除
                      </Button>
                    </Space>
                  );
                },
              },
            ]}
          />
          {detail && detail.total > detail.limit ? (
            <div style={{ textAlign: "right" }}>
              <Pagination
                size="small"
                current={detailPage}
                pageSize={detail.limit}
                total={detail.total}
                showTotal={(value) => `共 ${value} 张失效图片`}
                onChange={(next) => {
                  if (selected) void loadBrokenList(selected.binding_id, next);
                }}
              />
            </div>
          ) : null}
        </Space>
      </Drawer>
    </Space>
  );
}
