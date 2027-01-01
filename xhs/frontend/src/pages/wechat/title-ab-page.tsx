import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Input,
  InputNumber,
  message,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import axios from "axios";

import {
  addTitleVariant,
  createTitleExperiment,
  deleteTitleExperiment,
  deleteTitleVariant,
  fetchTitleExperiment,
  fetchTitleExperiments,
  fetchWechatDrafts,
  finishTitleExperiment,
  generateTitleOptions,
  refreshTitleExperiment,
  updateTitleExperiment,
} from "../../lib/api";
import type { WechatTitleExperiment, WechatTitleVariant } from "../../lib/api";
import type { WechatDraft } from "../../types";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

const errorText = (caught: unknown) => {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return "请求失败，请稍后重试";
};

const METRIC_LABELS: Record<string, string> = { read: "阅读数", read_rate: "阅读率（阅读/粉丝）" };

const pct = (value: number) => `${(Number(value || 0) * 100).toFixed(2)}%`;

const liftText = (value?: number | null) => {
  if (value === null || value === undefined) return "-";
  const percent = (Number(value) * 100).toFixed(1);
  return `${value > 0 ? "+" : ""}${percent}%`;
};

export function WechatTitleAbPage() {
  const [items, setItems] = useState<WechatTitleExperiment[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<WechatTitleExperiment | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [acting, setActing] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newNote, setNewNote] = useState("");
  const [newMetric, setNewMetric] = useState("read");

  const [variantOpen, setVariantOpen] = useState(false);
  const [draftKeyword, setDraftKeyword] = useState("");
  const [draftOptions, setDraftOptions] = useState<WechatDraft[]>([]);
  const [draftLoading, setDraftLoading] = useState(false);
  const [pickedDraftId, setPickedDraftId] = useState<number | undefined>(undefined);
  const [manualTitle, setManualTitle] = useState("");
  const [isControl, setIsControl] = useState(false);
  const [adding, setAdding] = useState(false);

  const [aiTopic, setAiTopic] = useState("");
  const [aiBody, setAiBody] = useState("");
  const [aiCount, setAiCount] = useState(5);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiCandidates, setAiCandidates] = useState<string[]>([]);

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await fetchTitleExperiments();
      setItems(resp.items || []);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDetail = useCallback(async (id: number) => {
    setDetailLoading(true);
    try {
      const resp = await fetchTitleExperiment(id);
      setDetail(resp);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const selectExperiment = (id: number) => {
    setSelectedId(id);
    setAiCandidates([]);
  };

  const submitCreate = async () => {
    if (!newName.trim()) {
      message.warning("请填写实验名称");
      return;
    }
    try {
      const row = await createTitleExperiment({ name: newName, note: newNote, metric: newMetric });
      setCreateOpen(false);
      setNewName("");
      setNewNote("");
      setNewMetric("read");
      await loadList();
      selectExperiment(row.id);
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const removeExperiment = async (id: number) => {
    try {
      await deleteTitleExperiment(id);
      message.success("已删除实验");
      if (selectedId === id) {
        setSelectedId(null);
        setDetail(null);
      }
      await loadList();
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const searchDrafts = async (keyword: string) => {
    setDraftLoading(true);
    try {
      const resp = await fetchWechatDrafts({ keyword, page: 1, page_size: 50 });
      setDraftOptions(resp.items || []);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setDraftLoading(false);
    }
  };

  const openVariantModal = () => {
    setVariantOpen(true);
    setPickedDraftId(undefined);
    setManualTitle("");
    setIsControl(false);
    setDraftKeyword("");
    void searchDrafts("");
  };

  const submitVariant = async () => {
    if (!selectedId) return;
    if (!pickedDraftId && !manualTitle.trim()) {
      message.warning("请选择草稿或填写标题");
      return;
    }
    setAdding(true);
    try {
      const resp = await addTitleVariant(selectedId, {
        draft_id: pickedDraftId,
        title: manualTitle.trim(),
        is_control: isControl,
      });
      setDetail(resp);
      setVariantOpen(false);
      await loadList();
      message.success("已添加变体");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setAdding(false);
    }
  };

  const removeVariant = async (variantId: number) => {
    if (!selectedId) return;
    try {
      const resp = await deleteTitleVariant(selectedId, variantId);
      setDetail(resp);
      await loadList();
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const runAction = async (fn: () => Promise<WechatTitleExperiment>, tip: string) => {
    if (!selectedId) return;
    setActing(true);
    try {
      const resp = await fn();
      setDetail(resp);
      await loadList();
      message.success(tip);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setActing(false);
    }
  };

  const suggestTitles = async () => {
    if (!aiBody.trim()) {
      message.warning("请填写正文或内容摘要");
      return;
    }
    setAiLoading(true);
    try {
      const resp = await generateTitleOptions({ title: aiTopic, body: aiBody, count: aiCount });
      setAiCandidates(resp.items || []);
      if (!(resp.items || []).length) message.info("未生成候选标题");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setAiLoading(false);
    }
  };

  const addCandidate = async (title: string) => {
    if (!selectedId) return;
    try {
      const resp = await addTitleVariant(selectedId, { title });
      setDetail(resp);
      await loadList();
      message.success("已加入实验");
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const experimentColumns: ColumnsType<WechatTitleExperiment> = [
    {
      title: "实验名称",
      dataIndex: "name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value || "未命名实验"}</Text>
          {row.note ? (
            <Text type="secondary" style={{ fontSize: 12 }}>
              {row.note}
            </Text>
          ) : null}
        </Space>
      ),
    },
    {
      title: "指标",
      dataIndex: "metric",
      width: 170,
      render: (value: string) => METRIC_LABELS[value] || value,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) =>
        value === "finished" ? <Tag color="green">已结束</Tag> : <Tag color="blue">进行中</Tag>,
    },
    { title: "变体数", dataIndex: "variant_count", width: 90 },
    {
      title: "创建时间",
      dataIndex: "created_at",
      width: 170,
      render: (value: string | null) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "操作",
      key: "actions",
      width: 160,
      render: (_, row) => (
        <Space size={4}>
          <Button size="small" onClick={() => selectExperiment(row.id)}>
            查看
          </Button>
          <Popconfirm title="删除该实验及全部变体？" onConfirm={() => void removeExperiment(row.id)}>
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const variantColumns: ColumnsType<WechatTitleVariant> = [
    {
      title: "标题",
      dataIndex: "title",
      render: (value: string, row) => (
        <Space wrap size={4}>
          <span>{value || "-"}</span>
          {row.is_control ? <Tag>对照</Tag> : null}
          {row.is_winner ? <Tag color="green">胜出</Tag> : null}
        </Space>
      ),
    },
    {
      title: "草稿",
      key: "draft",
      width: 220,
      render: (_, row) =>
        row.draft_id ? (
          <Space direction="vertical" size={0}>
            <Text style={{ fontSize: 12 }}>
              #{row.draft_id} {row.draft_title || ""}
            </Text>
            <Text type="secondary" style={{ fontSize: 11 }}>
              {row.draft_status || "-"}
              {row.published_at ? ` · ${formatDateTime(row.published_at)}` : ""}
            </Text>
          </Space>
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>
            手动标题
          </Text>
        ),
    },
    { title: "阅读", dataIndex: "read_count", width: 80 },
    { title: "分享", dataIndex: "share_count", width: 70 },
    { title: "收藏", dataIndex: "fav_count", width: 70 },
    { title: "粉丝", dataIndex: "fans_total", width: 80 },
    {
      title: "阅读率",
      dataIndex: "read_rate",
      width: 100,
      render: (value: number) => pct(value),
    },
    {
      title: "相对对照",
      dataIndex: "lift_vs_control",
      width: 100,
      render: (value: number | null) => liftText(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 80,
      render: (_, row) => (
        <Popconfirm title="删除该变体？" onConfirm={() => void removeVariant(row.id)}>
          <Button size="small" danger>
            删除
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title="标题 A/B 实验"
        extra={
          <Button type="primary" onClick={() => setCreateOpen(true)}>
            新建实验
          </Button>
        }
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="用法：同内容发布不同标题的草稿（或不同账号），把草稿加入同一实验并标记一个对照组；点击「刷新数据」从公众号日数据里汇总阅读/分享/收藏，计算阅读率（阅读/粉丝）与相对对照提升，最后「结束并评选」出胜出标题。"
        />
        <Table
          rowKey="id"
          size="small"
          loading={loading}
          columns={experimentColumns}
          dataSource={items}
          pagination={false}
          locale={{ emptyText: "还没有实验，点击右上角新建" }}
        />
      </Card>

      {selectedId ? (
        <Card
          loading={detailLoading && !detail}
          title={
            <Space>
              <span>{detail?.name || "实验详情"}</span>
              {detail ? (
                detail.status === "finished" ? (
                  <Tag color="green">已结束</Tag>
                ) : (
                  <Tag color="blue">进行中</Tag>
                )
              ) : null}
              {detail?.winner ? (
                <Tag color="gold">胜出：{detail.winner.title}</Tag>
              ) : null}
            </Space>
          }
          extra={
            <Space wrap>
              <Button onClick={openVariantModal}>添加变体</Button>
              <Button
                loading={acting}
                onClick={() => void runAction(() => refreshTitleExperiment(selectedId), "已刷新数据")}
              >
                刷新数据
              </Button>
              {detail?.status === "finished" ? (
                <Button
                  loading={acting}
                  onClick={() =>
                    void runAction(() => updateTitleExperiment(selectedId, { status: "running" }), "已重新开启")
                  }
                >
                  重新开启
                </Button>
              ) : (
                <Button
                  type="primary"
                  loading={acting}
                  onClick={() => void runAction(() => finishTitleExperiment(selectedId), "已结束并评选")}
                >
                  结束并评选
                </Button>
              )}
            </Space>
          }
        >
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Table
              rowKey="id"
              size="small"
              columns={variantColumns}
              dataSource={detail?.variants || []}
              pagination={false}
              locale={{ emptyText: "还没有变体，点击「添加变体」绑定草稿或手动输入标题" }}
            />
            <Card size="small" title="AI 生成候选标题">
              <Space direction="vertical" size={10} style={{ width: "100%" }}>
                <Space wrap>
                  <Input
                    placeholder="主题（可选）"
                    value={aiTopic}
                    onChange={(event) => setAiTopic(event.target.value)}
                    style={{ width: 220 }}
                  />
                  <InputNumber min={1} max={10} value={aiCount} onChange={(value) => setAiCount(Number(value) || 5)} />
                  <Button loading={aiLoading} onClick={() => void suggestTitles()}>
                    生成候选标题
                  </Button>
                </Space>
                <Input.TextArea
                  rows={2}
                  placeholder="正文或内容摘要（必填）"
                  value={aiBody}
                  onChange={(event) => setAiBody(event.target.value)}
                />
                {aiCandidates.length ? (
                  <Space direction="vertical" size={6} style={{ width: "100%" }}>
                    {aiCandidates.map((title) => (
                      <Space key={title} wrap>
                        <Text>{title}</Text>
                        <Button size="small" onClick={() => void addCandidate(title)}>
                          加入实验
                        </Button>
                      </Space>
                    ))}
                  </Space>
                ) : null}
              </Space>
            </Card>
          </Space>
        </Card>
      ) : null}

      <Modal
        open={createOpen}
        title="新建标题实验"
        okText="创建"
        cancelText="取消"
        onOk={() => void submitCreate()}
        onCancel={() => setCreateOpen(false)}
        destroyOnClose
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Input
            placeholder="实验名称（例如：元旦活动标题）"
            value={newName}
            onChange={(event) => setNewName(event.target.value)}
            maxLength={128}
          />
          <Input
            placeholder="备注（可选）"
            value={newNote}
            onChange={(event) => setNewNote(event.target.value)}
            maxLength={500}
          />
          <Select
            value={newMetric}
            onChange={setNewMetric}
            style={{ width: "100%" }}
            options={[
              { value: "read", label: "指标：阅读数" },
              { value: "read_rate", label: "指标：阅读率（阅读/粉丝）" },
            ]}
          />
        </Space>
      </Modal>

      <Modal
        open={variantOpen}
        title="添加变体"
        okText="添加"
        cancelText="取消"
        confirmLoading={adding}
        onOk={() => void submitVariant()}
        onCancel={() => setVariantOpen(false)}
        destroyOnClose
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Select
            showSearch
            allowClear
            placeholder="选择草稿（搜索标题）"
            loading={draftLoading}
            value={pickedDraftId}
            onSearch={(value) => {
              setDraftKeyword(value);
              void searchDrafts(value);
            }}
            onChange={(value) => setPickedDraftId(value as number | undefined)}
            style={{ width: "100%" }}
            options={draftOptions.map((draft) => ({
              value: draft.id,
              label: `#${draft.id} ${draft.title || "未命名"}（${draft.status || "-"}）`,
            }))}
            notFoundContent={draftLoading ? "搜索中…" : draftKeyword ? "无匹配草稿" : "暂无草稿"}
          />
          <Input
            placeholder="或手动输入标题（不绑定草稿时用于文案对比）"
            value={manualTitle}
            onChange={(event) => setManualTitle(event.target.value)}
            maxLength={255}
          />
          <Space>
            <Switch checked={isControl} onChange={setIsControl} />
            <Text>设为对照组（实验内唯一）</Text>
          </Space>
        </Space>
      </Modal>
    </Space>
  );
}
