import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Image,
  InputNumber,
  Modal,
  Pagination,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { CloudUploadOutlined, ReloadOutlined } from "@ant-design/icons";

import {
  autoPlanStbIntermediate,
  deleteStbIntermediate,
  fetchStbIntermediate,
  fetchStbIntermediatePlan,
  fetchStbIntermediatePlanPool,
  fetchStbIntermediateSettings,
  rescheduleStbIntermediatePlanItem,
  retryStbIntermediate,
  saveStbIntermediateSettings,
  supplementStbIntermediate,
  swapStbIntermediatePlanItem,
  unscheduleStbIntermediatePlanItem,
} from "../../lib/api";
import type {
  StbIntermediateItem,
  StbIntermediatePlan,
  StbIntermediateSettings,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import { thumbMediaUrl } from "../../lib/media";

const { Text } = Typography;

const STATUS_OPTIONS = [
  { value: "", label: "全部状态" },
  { value: "pending", label: "待补入" },
  { value: "published", label: "已补入" },
  { value: "failed", label: "补入失败" },
  { value: "duplicate", label: "重复跳过" },
];

const statusMeta: Record<string, { label: string; color: string }> = {
  pending: { label: "待补入", color: "gold" },
  published: { label: "已补入", color: "green" },
  failed: { label: "失败", color: "red" },
  duplicate: { label: "重复跳过", color: "default" },
};

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

export function IntermediatePage() {
  const [rows, setRows] = useState<StbIntermediateItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(20);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [settings, setSettings] = useState<StbIntermediateSettings | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);
  const [viewMode, setViewMode] = useState<string>("grid");
  const [plan, setPlan] = useState<StbIntermediatePlan | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [planBusy, setPlanBusy] = useState(false);
  const [planDay, setPlanDay] = useState("");
  const [swapTarget, setSwapTarget] = useState<StbIntermediateItem | null>(null);
  const [pool, setPool] = useState<StbIntermediateItem[]>([]);
  const [poolLoading, setPoolLoading] = useState(false);
  const [rescheduleTarget, setRescheduleTarget] = useState<StbIntermediateItem | null>(null);
  const [rescheduleDay, setRescheduleDay] = useState("");

  const loadPlan = useCallback(async () => {
    setPlanLoading(true);
    try {
      const data = await fetchStbIntermediatePlan();
      setPlan(data);
      setPlanDay((current) => {
        if (current && data.days?.some((d) => d.day === current)) return current;
        return data.days?.[0]?.day || "";
      });
    } catch {
      /* interceptor shows the error */
    } finally {
      setPlanLoading(false);
    }
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchStbIntermediate({ status, page, limit });
      setRows(data.items || []);
      setTotal(Number(data.total || 0));
    } catch {
      /* interceptor shows the error */
    } finally {
      setLoading(false);
    }
  }, [status, page, limit]);

  const loadSettings = useCallback(async () => {
    try {
      setSettings(await fetchStbIntermediateSettings());
    } catch {
      /* interceptor shows the error */
    }
  }, []);

  useEffect(() => {
    void load();
    void loadSettings();
    void loadPlan();
  }, [load, loadSettings, loadPlan]);

  const saveSettings = async () => {
    if (!settings) return;
    setSavingSettings(true);
    try {
      setSettings(
        await saveStbIntermediateSettings({
          publish_hour: settings.publish_hour,
          publish_minute: settings.publish_minute,
          batch_size: settings.batch_size,
          auto_plan_enabled: settings.auto_plan_enabled ?? 1,
        })
      );
      message.success("中间库抽取设置已保存");
    } catch {
      /* interceptor shows the error */
    } finally {
      setSavingSettings(false);
    }
  };

  const runAutoPlan = async () => {
    setPlanBusy(true);
    try {
      const result = await autoPlanStbIntermediate(settings?.batch_size);
      message.success(`已规划 ${result.assigned} 张到未来 7 天`);
      await loadPlan();
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setPlanBusy(false);
    }
  };

  const openSwap = async (item: StbIntermediateItem) => {
    setSwapTarget(item);
    setPoolLoading(true);
    try {
      const data = await fetchStbIntermediatePlanPool({ page: 1, limit: 48 });
      setPool(data.items || []);
    } catch {
      setSwapTarget(null);
    } finally {
      setPoolLoading(false);
    }
  };

  const doSwap = async (replacementId: number) => {
    if (!swapTarget) return;
    setPlanBusy(true);
    try {
      const result = await swapStbIntermediatePlanItem({
        item_id: swapTarget.id,
        replacement_id: replacementId,
      });
      message.success(`已更换到 ${result.day}`);
      setSwapTarget(null);
      setPool([]);
      await loadPlan();
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setPlanBusy(false);
    }
  };

  const doUnschedule = async (item: StbIntermediateItem) => {
    setPlanBusy(true);
    try {
      await unscheduleStbIntermediatePlanItem(item.id);
      message.success("已移出规划");
      await loadPlan();
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setPlanBusy(false);
    }
  };

  const doReschedule = async () => {
    if (!rescheduleTarget || !rescheduleDay) return;
    setPlanBusy(true);
    try {
      await rescheduleStbIntermediatePlanItem({
        item_id: rescheduleTarget.id,
        day: rescheduleDay,
      });
      message.success(`已改到 ${rescheduleDay}`);
      setRescheduleTarget(null);
      setRescheduleDay("");
      await loadPlan();
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setPlanBusy(false);
    }
  };

  const supplement = async () => {
    setRunning(true);
    try {
      const result = await supplementStbIntermediate();
      if (result.errors?.length) {
        message.warning(`已补入 ${result.published} 张，失败 ${result.failed} 张：${result.errors[0]}`);
      } else {
        message.success(`已补入 ${result.published} 张，失败 ${result.failed} 张`);
      }
      setPage(1);
      await load();
    } catch {
      /* interceptor shows the error */
    } finally {
      setRunning(false);
    }
  };

  const remove = async (row: StbIntermediateItem) => {
    try {
      await deleteStbIntermediate(row.id);
      message.success("已删除");
      await load();
    } catch {
      /* interceptor shows the error */
    }
  };

  const retry = async (row: StbIntermediateItem) => {
    try {
      await retryStbIntermediate([row.id]);
      message.success("已重新加入待补入");
      await load();
    } catch {
      /* interceptor shows the error */
    }
  };

  const columns: ColumnsType<StbIntermediateItem> = [
    {
      title: "预览",
      dataIndex: "thumb",
      width: 88,
      render: (_value, row) => (
        <Image
          src={thumbMediaUrl(row.thumb || row.url, null, 240)}
          fallback={row.url}
          width={56}
          height={56}
          style={{ objectFit: "cover", borderRadius: 8 }}
          preview={{ src: row.url }}
        />
      ),
    },
    {
      title: "来源",
      key: "source",
      render: (_value, row) => (
        <Space direction="vertical" size={2}>
          <Text strong style={{ maxWidth: 260 }} ellipsis={{ tooltip: row.title || row.note_id }}>
            {row.title || row.note_id || "-"}
          </Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {row.author_name || "未知作者"} · {row.note_id || "-"}
          </Text>
        </Space>
      ),
    },
    {
      title: "类型",
      dataIndex: "media_type",
      width: 80,
      render: (value: string) => (value === "video" ? <Tag>视频</Tag> : <Tag color="blue">图片</Tag>),
    },
    {
      title: "目标相册",
      dataIndex: "album_name",
      width: 140,
      render: (value: string) => value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (value: string, row) => {
        const meta = statusMeta[value] ?? { label: value || "-", color: "default" };
        return (
          <Space direction="vertical" size={2}>
            <Tag color={meta.color}>{meta.label}</Tag>
            {value === "failed" && row.last_error ? (
              <Text type="danger" style={{ fontSize: 12, maxWidth: 180 }} ellipsis={{ tooltip: row.last_error }}>
                {row.last_error}
              </Text>
            ) : null}
          </Space>
        );
      },
    },
    {
      title: "计划日期",
      dataIndex: "scheduled_day",
      width: 120,
      render: (value: string | null) => value || "按入队顺序",
    },
    {
      title: "入队 / 补入",
      key: "time",
      width: 180,
      render: (_value, row) => (
        <Space direction="vertical" size={2}>
          <Text style={{ fontSize: 12 }}>入队 {formatTime(row.created_at)}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            补入 {formatTime(row.published_at)}
          </Text>
        </Space>
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      render: (_value, row) => (
        <Space>
          {row.status === "failed" ? (
            <Button size="small" onClick={() => void retry(row)}>
              重试
            </Button>
          ) : null}
          <Popconfirm
            title="删除这条中间库记录？"
            description="删除后不会再自动补入公共分享。"
            okText="删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => void remove(row)}
          >
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="中间库"
        description="推送到「公共分享」的图片会先进入中间库，按下方设置的时间与数量随机补入相册；同一笔记的图片会优先一起补入。"
      />
      <Card title="抽取设置" size="small">
        <Space wrap align="center" size={16}>
          <Space>
            <Text>补入时间</Text>
            <Select
              style={{ width: 90 }}
              value={settings?.publish_hour ?? 3}
              options={Array.from({ length: 24 }, (_, hour) => ({ value: hour, label: `${String(hour).padStart(2, "0")} 时` }))}
              onChange={(value) => setSettings((current) => (current ? { ...current, publish_hour: value } : current))}
            />
            <Select
              style={{ width: 90 }}
              value={settings?.publish_minute ?? 0}
              options={Array.from({ length: 60 }, (_, minute) => ({ value: minute, label: `${String(minute).padStart(2, "0")} 分` }))}
              onChange={(value) => setSettings((current) => (current ? { ...current, publish_minute: value } : current))}
            />
          </Space>
          <Space>
            <Text>每次随机抽取</Text>
            <InputNumber
              min={1}
              max={200}
              value={settings?.batch_size ?? 30}
              onChange={(value) => setSettings((current) => (current ? { ...current, batch_size: Number(value || 30) } : current))}
            />
            <Text>张</Text>
          </Space>
          <Space>
            <Text>补入前自动规划</Text>
            <Switch
              checked={(settings?.auto_plan_enabled ?? 1) !== 0}
              onChange={(checked) =>
                setSettings((current) =>
                  current ? { ...current, auto_plan_enabled: checked ? 1 : 0 } : current
                )
              }
            />
          </Space>
          <Button type="primary" loading={savingSettings} disabled={!settings} onClick={() => void saveSettings()}>
            保存设置
          </Button>
          <Text type="secondary" style={{ fontSize: 12 }}>
            同一笔记的图片会优先成组补入；每天到点自动执行一次。
          </Text>
        </Space>
      </Card>
      <Card
        title="未来 7 天规划"
        extra={
          <Space wrap>
            <Text type="secondary" style={{ fontSize: 12 }}>
              未排期 {plan?.unscheduled_count ?? 0} 张
            </Text>
            <Button size="small" loading={planLoading} onClick={() => void loadPlan()}>
              刷新
            </Button>
            <Button
              type="primary"
              size="small"
              loading={planBusy}
              disabled={planLoading}
              onClick={() => void runAutoPlan()}
            >
              自动规划
            </Button>
          </Space>
        }
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap>
            {(plan?.days || []).map((day) => (
              <Button
                key={day.day}
                size="small"
                type={day.day === planDay ? "primary" : "default"}
                onClick={() => setPlanDay(day.day)}
              >
                {day.label} · {day.count}
              </Button>
            ))}
          </Space>
          {(() => {
            const active = plan?.days?.find((d) => d.day === planDay);
            if (planLoading && !plan) return <Text type="secondary">加载中…</Text>;
            if (!active) return <Text type="secondary">暂无规划数据</Text>;
            if (!active.items.length) return <Text type="secondary">{active.label} 暂无计划条目</Text>;
            return (
              <Row gutter={[12, 12]}>
                {active.items.map((item) => (
                  <Col xs={12} sm={8} md={6} lg={4} key={item.id}>
                    <Card size="small" style={{ overflow: "hidden" }}>
                      <div style={{ position: "relative", background: "#262626" }}>
                        <Image
                          src={thumbMediaUrl(item.thumb || item.url, null, 320)}
                          fallback={item.url}
                          width="100%"
                          height={140}
                          style={{ objectFit: "cover", display: "block" }}
                          preview={{ src: item.url }}
                        />
                      </div>
                      <Card.Meta
                        title={
                          <Text ellipsis style={{ fontSize: 13 }} title={item.title || item.note_id}>
                            {item.title || item.note_id || "未命名"}
                          </Text>
                        }
                        description={
                          <Space size={4} wrap>
                            <Tag style={{ margin: 0 }}>
                              {item.media_type === "video" ? "视频" : "图片"}
                            </Tag>
                            <Text type="secondary" style={{ fontSize: 11 }}>
                              {item.author_name || "-"}
                            </Text>
                          </Space>
                        }
                      />
                      <Space size={4} style={{ marginTop: 8 }}>
                        <Button
                          type="link"
                          size="small"
                          disabled={planBusy}
                          onClick={() => void openSwap(item)}
                        >
                          换图
                        </Button>
                        <Button
                          type="link"
                          size="small"
                          disabled={planBusy}
                          onClick={() => {
                            setRescheduleTarget(item);
                            setRescheduleDay(item.scheduled_day || planDay);
                          }}
                        >
                          改期
                        </Button>
                        <Button
                          type="link"
                          size="small"
                          danger
                          disabled={planBusy}
                          onClick={() => void doUnschedule(item)}
                        >
                          移出
                        </Button>
                      </Space>
                    </Card>
                  </Col>
                ))}
              </Row>
            );
          })()}
        </Space>
      </Card>
      <Card
        title="中间库内容"
        extra={
          <Space wrap>
            <Segmented
              value={viewMode}
              onChange={(value) => setViewMode(String(value))}
              options={[
                { label: "网格", value: "grid" },
                { label: "表格", value: "table" },
              ]}
            />
            <Select
              style={{ width: 140 }}
              value={status}
              options={STATUS_OPTIONS}
              onChange={(value) => {
                setStatus(value);
                setPage(1);
              }}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<CloudUploadOutlined />}
              loading={running}
              onClick={() => void supplement()}
            >
              立即补充 {settings?.batch_size ?? 30} 张
            </Button>
          </Space>
        }
      >
        {viewMode === "grid" ? (
          <>
            <Row gutter={[12, 12]}>
              {rows.map((row) => {
                const meta = statusMeta[row.status] ?? { label: row.status || "-", color: "default" };
                return (
                  <Col xs={12} sm={8} md={6} lg={4} key={row.id}>
                    <Card
                      size="small"
                      style={{ overflow: "hidden" }}
                      cover={
                        <div style={{ position: "relative", background: "#262626" }}>
                          <Image
                            src={thumbMediaUrl(row.thumb || row.url, null, 320)}
                            fallback={row.url}
                            width="100%"
                            height={160}
                            style={{ objectFit: "cover", display: "block" }}
                            preview={{ src: row.url }}
                          />
                          <Tag
                            color={meta.color}
                            style={{ position: "absolute", top: 8, right: 8, margin: 0 }}
                          >
                            {meta.label}
                          </Tag>
                        </div>
                      }
                      actions={[
                        row.status === "failed" ? (
                          <Button key="retry" type="link" size="small" onClick={() => void retry(row)}>
                            重试
                          </Button>
                        ) : null,
                        <Popconfirm
                          key="del"
                          title="删除这条中间库记录？"
                          okText="删除"
                          cancelText="取消"
                          okButtonProps={{ danger: true }}
                          onConfirm={() => void remove(row)}
                        >
                          <Button type="link" size="small" danger>
                            删除
                          </Button>
                        </Popconfirm>,
                      ]}
                    >
                      <Card.Meta
                        title={
                          <Text ellipsis style={{ fontSize: 13 }} title={row.title || row.note_id}>
                            {row.title || row.note_id || "未命名"}
                          </Text>
                        }
                        description={
                          <Space direction="vertical" size={2} style={{ width: "100%" }}>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {row.author_name || "未知作者"}
                            </Text>
                            <Space size={4} wrap>
                              <Tag style={{ margin: 0 }}>
                                {row.media_type === "video" ? "视频" : "图片"}
                              </Tag>
                              <Text type="secondary" style={{ fontSize: 12 }}>
                                {row.album_name || "-"}
                              </Text>
                            </Space>
                            <Text type="secondary" style={{ fontSize: 11 }}>
                              入队 {formatTime(row.created_at)}
                            </Text>
                            {row.status === "failed" && row.last_error ? (
                              <Text type="danger" style={{ fontSize: 11 }} ellipsis={{ tooltip: row.last_error }}>
                                {row.last_error}
                              </Text>
                            ) : null}
                          </Space>
                        }
                      />
                    </Card>
                  </Col>
                );
              })}
            </Row>
            <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 16 }}>
              <Pagination
                current={page}
                pageSize={limit}
                total={total}
                showSizeChanger
                showTotal={(value) => `共 ${value} 条`}
                onChange={(nextPage, nextSize) => {
                  setPage(nextPage);
                  setLimit(nextSize);
                }}
              />
            </div>
          </>
        ) : (
          <Table<StbIntermediateItem>
            rowKey="id"
            loading={loading}
            columns={columns}
            dataSource={rows}
            scroll={{ x: 1100 }}
            pagination={{
              current: page,
              pageSize: limit,
              total,
              showSizeChanger: true,
              showTotal: (value) => `共 ${value} 条`,
              onChange: (nextPage, nextSize) => {
                setPage(nextPage);
                setLimit(nextSize);
              },
            }}
          />
        )}
      </Card>

      <Modal
        open={!!swapTarget}
        title="更换图片"
        footer={null}
        onCancel={() => {
          setSwapTarget(null);
          setPool([]);
        }}
        width={720}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Text type="secondary">
            选择未排期的待补入图片，顶替「{swapTarget?.title || swapTarget?.note_id || "当前计划条目"}」。
          </Text>
          {poolLoading ? (
            <Text type="secondary">加载候选…</Text>
          ) : pool.length === 0 ? (
            <Text type="secondary">未排期池为空</Text>
          ) : (
            <Row gutter={[8, 8]}>
              {pool.map((item) => (
                <Col span={4} key={item.id}>
                  <Card
                    size="small"
                    hoverable={!planBusy}
                    onClick={() => {
                      if (!planBusy) void doSwap(item.id);
                    }}
                    cover={
                      <Image
                        src={thumbMediaUrl(item.thumb || item.url, null, 240)}
                        fallback={item.url}
                        width="100%"
                        height={96}
                        style={{ objectFit: "cover" }}
                        preview={false}
                      />
                    }
                  >
                    <Text ellipsis style={{ fontSize: 12 }} title={item.title || item.note_id}>
                      {item.title || item.note_id || "未命名"}
                    </Text>
                  </Card>
                </Col>
              ))}
            </Row>
          )}
        </Space>
      </Modal>

      <Modal
        open={!!rescheduleTarget}
        title="改期"
        okText="保存"
        cancelText="取消"
        confirmLoading={planBusy}
        onOk={() => void doReschedule()}
        onCancel={() => {
          setRescheduleTarget(null);
          setRescheduleDay("");
        }}
      >
        <Space direction="vertical" size={8} style={{ width: "100%" }}>
          <Text type="secondary">目标日期须在今天起 7 天内。</Text>
          <Select
            style={{ width: "100%" }}
            value={rescheduleDay || undefined}
            placeholder="选择日期"
            onChange={setRescheduleDay}
            options={(plan?.days || []).map((d) => ({ value: d.day, label: `${d.label}（${d.day}）` }))}
          />
        </Space>
      </Modal>
    </Space>
  );
}