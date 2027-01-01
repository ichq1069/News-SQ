import { useCallback, useEffect, useState } from "react";
import {
  Alert, Button, Card, Col, Collapse, Drawer, Form, Input, InputNumber, message, Modal, Popconfirm, Row, Select, Space, Switch, Table, Tag, Typography,
} from "antd";
import { InfoCircleOutlined, PlusOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import {
  createKeywordCollectTask, deleteKeywordCollectTask, fetchAccounts, fetchCollectPreference, fetchKeywordCollectHomefeedChannels, fetchKeywordCollectTask, fetchKeywordCollectTasks, refreshCollectPreference, runKeywordCollectTask, updateCollectPreference, updateKeywordCollectTask,
} from "../../../lib/api";
import type { CollectPreference, KeywordCollectRun, KeywordCollectTask, PlatformAccount } from "../../../types";

const { Title, Text } = Typography;

const SKIP_REASON_LABELS: Record<string, string> = {
  already_exists: "内容库已存在",
  duplicate: "本页重复",
  invalid_item: "非笔记卡片",
  missing_note_id: "缺少笔记 ID",
  save_conflict: "入库唯一键冲突",
  save_error: "入库失败",
  preference_blocked: "偏好过滤（规则：作者/负向词）",
  low_relevance: "偏好过滤（AI 判定低相关）",
  ai_budget: "偏好过滤（AI 配额用尽）",
  keyword_mismatch: "与关键词不相关",
};

const STOP_REASON_LABELS: Record<string, { label: string; color: string }> = {
  completed: { label: "采集完成", color: "green" },
  no_more: { label: "已无更多结果", color: "green" },
  page_limit: { label: "达到翻页上限", color: "blue" },
  limit_reached: { label: "达到数量上限", color: "blue" },
  empty_result: { label: "搜索无结果", color: "orange" },
  filtered_out: { label: "无有效笔记", color: "orange" },
  search_failed: { label: "搜索失败", color: "red" },
  exception: { label: "执行异常", color: "red" },
  all_accounts_expired: { label: "全部账号过期", color: "red" },
};

function accountStatusTag(status: string) {
  if (status === "active") return <Tag color="green">正常</Tag>;
  if (status === "expired") return <Tag color="red">登录已过期</Tag>;
  if (!status) return <Tag>未知</Tag>;
  return <Tag color="orange">{status}</Tag>;
}

export function XhsKeywordCollectPage() {
  const [rows, setRows] = useState<KeywordCollectTask[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<KeywordCollectTask | null>(null);
  const [form] = Form.useForm();
  const [runningId, setRunningId] = useState<number | null>(null);
  const [detailTask, setDetailTask] = useState<KeywordCollectTask | null>(null);
  const [channels, setChannels] = useState<{ id: string; name: string }[]>([{ id: "homefeed_recommend", name: "推荐" }]);
  const [channelsLoading, setChannelsLoading] = useState(false);
  const [pref, setPref] = useState<CollectPreference | null>(null);
  const [prefLoading, setPrefLoading] = useState(false);
  const [prefSaving, setPrefSaving] = useState(false);
  const [prefRefreshing, setPrefRefreshing] = useState(false);
  const navigate = useNavigate();
  const collectMode = Form.useWatch("collect_mode", form) || "keyword";
  const needKeywords = collectMode === "keyword" || collectMode === "both";

  const loadChannels = useCallback(async (accountId?: number) => {
    if (!accountId) return;
    setChannelsLoading(true);
    try {
      const data = await fetchKeywordCollectHomefeedChannels(accountId);
      if (data.items && data.items.length) setChannels(data.items);
    } catch {
      /* 频道列表失败时保留兜底频道 */
    } finally {
      setChannelsLoading(false);
    }
  }, []);

  const load = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    try {
      const r = await fetchKeywordCollectTasks({ page: p, page_size: ps });
      setRows(r.items);
      setTotal(r.total);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  const loadPref = useCallback(async () => {
    setPrefLoading(true);
    try {
      setPref(await fetchCollectPreference());
    } catch {
      /* interceptor shows the error */
    } finally {
      setPrefLoading(false);
    }
  }, []);

  const savePref = async () => {
    if (!pref) return;
    setPrefSaving(true);
    try {
      const saved = await updateCollectPreference({
        enabled: pref.enabled,
        rule_enabled: pref.rule_enabled,
        ai_enabled: pref.ai_enabled,
        min_score: pref.min_score,
        ai_max_calls_per_run: pref.ai_max_calls_per_run,
        manual_blocked_authors: pref.manual_blocked_authors,
        manual_negative_terms: pref.manual_negative_terms,
        manual_positive_terms: pref.manual_positive_terms,
      });
      setPref(saved);
      message.success("采集偏好设置已保存");
    } catch {
      /* interceptor shows the error */
    } finally {
      setPrefSaving(false);
    }
  };

  const refreshPref = async () => {
    setPrefRefreshing(true);
    try {
      const refreshed = await refreshCollectPreference();
      setPref(refreshed);
      message.success("已重新学习规则并重建偏好画像");
    } catch {
      /* interceptor shows the error */
    } finally {
      setPrefRefreshing(false);
    }
  };

  useEffect(() => {
    void load();
    void loadPref();
    fetchAccounts("xhs").then((list) => setAccounts(list || [])).catch(() => {});
  }, [load, loadPref]);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      interval_minutes: 60,
      max_notes_per_keyword: 20,
      enabled: true,
      fetch_comments: false,
      collect_mode: "keyword",
      homefeed_category: "homefeed_recommend",
    });
    setChannels([{ id: "homefeed_recommend", name: "推荐" }]);
    setModalOpen(true);
  };

  const openEdit = (t: KeywordCollectTask) => {
    setEditing(t);
    form.setFieldsValue({
      name: t.name,
      platform_account_id: t.platform_account_id,
      keywords: t.keywords,
      collect_mode: t.collect_mode || "keyword",
      homefeed_category: t.homefeed_category || "homefeed_recommend",
      interval_minutes: t.interval_minutes,
      max_notes_per_keyword: t.max_notes_per_keyword,
      enabled: t.enabled,
      fetch_comments: t.fetch_comments,
    });
    void loadChannels(t.platform_account_id);
    setModalOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    const mode = values.collect_mode || "keyword";
    const keywords = String(values.keywords || "").split(/[\n,]/).map((s: string) => s.trim()).filter(Boolean);
    if ((mode === "keyword" || mode === "both") && !keywords.length) {
      message.error("请输入至少一个关键词");
      return;
    }
    const payload = {
      name: values.name || "",
      platform_account_id: values.platform_account_id,
      keywords,
      collect_mode: mode,
      homefeed_category: values.homefeed_category || "homefeed_recommend",
      interval_minutes: values.interval_minutes,
      max_notes_per_keyword: values.max_notes_per_keyword,
      fetch_comments: !!values.fetch_comments,
      enabled: !!values.enabled,
    };
    try {
      if (editing) await updateKeywordCollectTask(editing.id, payload);
      else await createKeywordCollectTask(payload);
      message.success(editing ? "已更新" : "已创建");
      setModalOpen(false);
      void load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "保存失败");
    }
  };

  const runNow = async (id: number) => {
    setRunningId(id);
    try {
      const before = rows.find((t) => t.id === id);
      const beforeLastRunAt = before?.last_run_at ?? null;
      const beforeRunCount = before?.runs?.length ?? 0;
      const r = await runKeywordCollectTask(id);
      if (r.task) setDetailTask(r.task);
      if (!r.started) {
        message.info(r.message || "任务正在执行中，请稍后刷新详情");
        return;
      }
      message.success(r.message || "已开始执行，后台采集运行中…");
      for (let i = 0; i < 120; i += 1) {
        await new Promise((resolve) => setTimeout(resolve, 3000));
        try {
          const latest = await fetchKeywordCollectTask(id);
          const done = (latest.last_run_at ?? null) !== beforeLastRunAt || (latest.runs?.length ?? 0) > beforeRunCount;
          if (!done) continue;
          setDetailTask(latest);
          void load();
          const lr = latest.last_result as { added?: number; skipped?: number; failed?: number } | null;
          const added = lr?.added ?? 0;
          const skipped = lr?.skipped ?? 0;
          const failed = lr?.failed ?? 0;
          if (failed > 0) {
            message.error(`执行完成：新增 ${added}，跳过 ${skipped}，失败 ${failed}`);
          } else if (added === 0) {
            message.warning(`本次没有新增内容：跳过 ${skipped} 条，点击「详情」查看跳过原因`);
          } else {
            message.success(`执行完成：新增 ${added}，跳过 ${skipped}，失败 ${failed}`);
          }
          return;
        } catch {
          /* 单次轮询失败继续重试 */
        }
      }
      message.info("任务仍在后台执行，可稍后点击「刷新」查看结果");
    } catch (e) {
      message.error(e instanceof Error ? e.message : "执行失败");
    } finally {
      setRunningId(null);
    }
  };

  const columns = [
    { title: "ID", dataIndex: "id", width: 60 },
    { title: "名称", dataIndex: "name", ellipsis: true },
    {
      title: "账号", width: 170,
      render: (_: unknown, t: KeywordCollectTask) => {
        const used = t.runs?.[0]?.details;
        return (
          <Space direction="vertical" size={0}>
            <Space size={4} wrap>
              <Text>{t.account?.nickname || `#${t.platform_account_id}`}</Text>
              {accountStatusTag(t.account?.status || "")}
            </Space>
            {used?.fallback_used && used.account_nickname ? (
              <Text type="secondary" style={{ fontSize: 12 }}>已切换：{used.account_nickname}</Text>
            ) : null}
          </Space>
        );
      },
    },
    {
      title: "采集来源 / 关键词",
      dataIndex: "keywords",
      render: (ks: string[], t: KeywordCollectTask) => {
        const mode = t.collect_mode || "keyword";
        const channelName = channels.find((c) => c.id === (t.homefeed_category || "homefeed_recommend"))?.name
          || (t.homefeed_category === "homefeed_recommend" || !t.homefeed_category ? "推荐" : t.homefeed_category);
        return (
          <Space wrap size={4}>
            {mode === "homefeed" || mode === "both" ? <Tag color="purple">首页推荐·{channelName}</Tag> : null}
            {mode === "keyword" || mode === "both" ? (ks || []).slice(0, 5).map((k) => <Tag key={k}>{k}</Tag>) : null}
            {(ks || []).length > 5 && <Tag>+{ks.length - 5}</Tag>}
          </Space>
        );
      },
    },
    { title: "间隔", dataIndex: "interval_minutes", width: 90, render: (v: number) => `${v} 分钟` },
    {
      title: "启用", dataIndex: "enabled", width: 70,
      render: (v: boolean) => <Tag color={v ? "green" : "default"}>{v ? "是" : "否"}</Tag>,
    },
    { title: "上次执行", dataIndex: "last_run_at", width: 140, render: (v: string | null) => (v ? v.slice(0, 16).replace("T", " ") : "-") },
    {
      title: "最近结果", width: 150,
      render: (_: unknown, t: KeywordCollectTask) => {
        const lr = t.last_result as { added?: number; skipped?: number; failed?: number } | null;
        if (!lr) return "-";
        return <Text type={lr.failed ? "warning" : "secondary"}>新增 {lr.added ?? 0} / 跳过 {lr.skipped ?? 0} / 失败 {lr.failed ?? 0}</Text>;
      },
    },
    {
      title: "操作", width: 230,
      render: (_: unknown, t: KeywordCollectTask) => (
        <Space size={4}>
          <Button size="small" icon={<ThunderboltOutlined />} loading={runningId === t.id} onClick={() => void runNow(t.id)}>立即执行</Button>
          <Button size="small" icon={<InfoCircleOutlined />} onClick={() => setDetailTask(t)}>详情</Button>
          <Button size="small" onClick={() => openEdit(t)}>编辑</Button>
          <Popconfirm title="删除该任务？" onConfirm={async () => { await deleteKeywordCollectTask(t.id); void load(); }}>
            <Button size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const pcAccounts = accounts.filter((a) => a.sub_type === "pc" || true);
  const latestRun = detailTask?.runs?.[0];
  const latestDetails = latestRun?.details || {};
  const primaryExpired = detailTask?.account?.status === "expired";
  const usedFallback = Boolean(latestDetails.fallback_used && latestDetails.account_nickname);

  const renderRun = (r: KeywordCollectRun) => {
    const d = r.details || {};
    const skipEntries = Object.entries(d.skip_reasons || {}).filter(([, v]) => Number(v) > 0);
    const stop = d.stop_reason ? STOP_REASON_LABELS[d.stop_reason] : undefined;
    return (
      <div>
        {r.error ? <Alert type="error" showIcon message={r.error} style={{ marginBottom: 8 }} /> : null}
        {!r.error && d.message ? <Alert type="warning" showIcon message={d.message} style={{ marginBottom: 8 }} /> : null}
        <Space wrap size={[8, 4]} style={{ marginBottom: 8 }}>
          <Tag color="blue">新增 {r.added}</Tag>
          <Tag color={r.skipped ? "orange" : "default"}>跳过 {r.skipped}</Tag>
          <Tag color={r.failed ? "red" : "default"}>失败 {r.failed}</Tag>
          {stop ? <Tag color={stop.color}>{stop.label}</Tag> : null}
          {typeof d.fetched === "number" ? <Text type="secondary">有效笔记 {d.fetched} 条</Text> : null}
          {typeof d.raw_total === "number" ? <Text type="secondary">接口返回 {d.raw_total} 条</Text> : null}
          {typeof d.pages === "number" ? <Text type="secondary">{d.pages} 页</Text> : null}
          {d.account_nickname ? (
            <Text type="secondary">
              使用账号：{d.account_nickname}{d.fallback_used ? "（自动切换）" : ""}
            </Text>
          ) : null}
        </Space>
        {d.accounts_tried && d.accounts_tried.length > 0 ? (
          <div style={{ marginBottom: 8 }}>
            <Text type="secondary" style={{ marginRight: 8 }}>尝试过：</Text>
            {d.accounts_tried.map((a) => <Tag key={a.id} color="red">{a.nickname || `#${a.id}`} 失效</Tag>)}
          </div>
        ) : null}
        <div style={{ marginBottom: skipEntries.length ? 8 : 0 }}>
          <Text type="secondary" style={{ marginRight: 8 }}>跳过/过滤明细：</Text>
          {skipEntries.length ? skipEntries.map(([key, value]) => (
            <Tag key={key} color="orange" style={{ marginBottom: 4 }}>
              {SKIP_REASON_LABELS[key] || key} × {value}
            </Tag>
          )) : <Text type="secondary">无</Text>}
        </div>
        {d.added_samples && d.added_samples.length > 0 ? (
          <div style={{ marginBottom: 8 }}>
            <Text type="secondary" style={{ display: "block", marginBottom: 4 }}>新增笔记：</Text>
            <Table
              size="small"
              pagination={false}
              rowKey={(row) => `added-${row.note_id}`}
              dataSource={d.added_samples}
              columns={[
                { title: "笔记 ID", dataIndex: "note_id", width: 150, ellipsis: true },
                { title: "标题", dataIndex: "title", ellipsis: true },
                { title: "作者", dataIndex: "author_name", width: 120, ellipsis: true, render: (v?: string) => v || "-" },
              ]}
            />
          </div>
        ) : null}
        {d.samples && d.samples.length > 0 ? (
          <Table
            size="small"
            pagination={false}
            rowKey={(row) => `${row.note_id}-${row.reason}-${row.title}`}
            dataSource={d.samples}
            columns={[
              { title: "笔记 ID", dataIndex: "note_id", width: 150, ellipsis: true },
              { title: "标题", dataIndex: "title", ellipsis: true },
              { title: "原因", dataIndex: "reason", width: 130, render: (v: string) => SKIP_REASON_LABELS[v] || v },
            ]}
          />
        ) : null}
        {!r.details ? <Text type="secondary">该历史记录没有诊断信息，重新执行后可查看跳过原因。</Text> : null}
      </div>
    );
  };

  return (
    <Card>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>关键词采集任务</Title>
          <Text type="secondary">按周期自动采集：支持搜索关键词与账号首页推荐（两者都采时首页推荐只保留与关键词相关的笔记）；最小间隔 30 分钟；不自动推 STB</Text>
        </Col>
        <Col>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>刷新</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>新建任务</Button>
          </Space>
        </Col>
      </Row>
      <Table
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={rows}
        columns={columns}
        scroll={{ x: 1150 }}
        pagination={{ current: page, pageSize, total, onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps); } }}
      />
      <Card
        size="small"
        title="采集偏好学习（规则 + AI 文本判别）"
        style={{ marginTop: 16 }}
        extra={
          <Space wrap>
            <Button size="small" loading={prefLoading} onClick={() => void loadPref()}>刷新</Button>
            <Button size="small" type="primary" loading={prefSaving} disabled={!pref} onClick={() => void savePref()}>保存设置</Button>
            <Button size="small" loading={prefRefreshing} disabled={!pref} onClick={() => void refreshPref()}>重新学习规则并重建画像</Button>
          </Space>
        }
      >
        {!pref ? <Text type="secondary">加载中…</Text> : (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Space wrap size={16}>
              <Space><Text>启用偏好过滤</Text><Switch checked={pref.enabled} onChange={(v) => setPref({ ...pref, enabled: v })} /></Space>
              <Space><Text>规则学习（作者/负向词）</Text><Switch checked={pref.rule_enabled} onChange={(v) => setPref({ ...pref, rule_enabled: v })} /></Space>
              <Space><Text>AI 文本判别</Text><Switch checked={pref.ai_enabled} onChange={(v) => setPref({ ...pref, ai_enabled: v })} /></Space>
              <Space><Text>AI 匹配度阈值（低于则跳过）</Text><InputNumber min={0} max={100} value={pref.min_score} onChange={(v) => setPref({ ...pref, min_score: Number(v || 0) })} /></Space>
              <Space><Text>每轮最多 AI 判定</Text><InputNumber min={1} max={200} value={pref.ai_max_calls_per_run} onChange={(v) => setPref({ ...pref, ai_max_calls_per_run: Number(v || 25) })} /></Space>
            </Space>
            <Text type="secondary">
              学习样本：小红书笔记 {pref.stats?.xhs_notes ?? 0} 篇（保留 {pref.stats?.kept ?? 0} / 删除 {pref.stats?.deleted ?? 0}）；反馈计数 {pref.feedback_count}（画像生成后新增 {pref.pending_feedback}）；规则更新 {pref.rules_updated_at ? pref.rules_updated_at.slice(0, 16).replace("T", " ") : "-"}
            </Text>
            <Text type="secondary">
              首页推荐开启 AI 判别后，超过「每轮最多 AI 判定」的候选会按「AI 配额用尽」跳过，不再默认入库；需要覆盖更多可调大该值。关键词搜索超出配额时仍会保留。
            </Text>
            <Row gutter={[16, 12]}>
              <Col xs={24} md={8}>
                <Text strong>学到的屏蔽作者（{pref.blocked_authors?.length ?? 0}）</Text>
                <div style={{ marginTop: 6 }}>
                  <Space wrap size={4}>
                    {(pref.blocked_authors || []).map((a) => <Tag key={a.name} color="red">{a.name}（删{a.deleted}/留{a.kept}）</Tag>)}
                    {!(pref.blocked_authors || []).length ? <Text type="secondary">暂无</Text> : null}
                  </Space>
                </div>
              </Col>
              <Col xs={24} md={8}>
                <Text strong>学到的负向词（{pref.negative_terms?.length ?? 0}）</Text>
                <div style={{ marginTop: 6 }}>
                  <Space wrap size={4}>
                    {(pref.negative_terms || []).map((t) => <Tag key={t.term} color="volcano">{t.term}（删{t.deleted}/留{t.kept}）</Tag>)}
                    {!(pref.negative_terms || []).length ? <Text type="secondary">暂无</Text> : null}
                  </Space>
                </div>
              </Col>
              <Col xs={24} md={8}>
                <Text strong>学到的正向词（{pref.positive_terms?.length ?? 0}）</Text>
                <div style={{ marginTop: 6 }}>
                  <Space wrap size={4}>
                    {(pref.positive_terms || []).slice(0, 15).map((t) => <Tag key={t.term} color="green">{t.term}</Tag>)}
                    {!(pref.positive_terms || []).length ? <Text type="secondary">暂无</Text> : null}
                  </Space>
                </div>
              </Col>
            </Row>
            <Row gutter={[16, 12]}>
              <Col xs={24} md={8}>
                <Text strong>手动屏蔽作者</Text>
                <Select mode="tags" style={{ width: "100%", marginTop: 6 }} placeholder="输入作者名回车" value={pref.manual_blocked_authors} onChange={(v: string[]) => setPref({ ...pref, manual_blocked_authors: v })} tokenSeparators={[",", "，", "\n"]} />
              </Col>
              <Col xs={24} md={8}>
                <Text strong>手动负向词</Text>
                <Select mode="tags" style={{ width: "100%", marginTop: 6 }} placeholder="输入词回车" value={pref.manual_negative_terms} onChange={(v: string[]) => setPref({ ...pref, manual_negative_terms: v })} tokenSeparators={[",", "，", "\n"]} />
              </Col>
              <Col xs={24} md={8}>
                <Text strong>手动正向词</Text>
                <Select mode="tags" style={{ width: "100%", marginTop: 6 }} placeholder="输入词回车" value={pref.manual_positive_terms} onChange={(v: string[]) => setPref({ ...pref, manual_positive_terms: v })} tokenSeparators={[",", "，", "\n"]} />
              </Col>
            </Row>
            <div>
              <Text strong>AI 偏好画像（版本 {pref.profile_version}，更新 {pref.profile_updated_at ? pref.profile_updated_at.slice(0, 16).replace("T", " ") : "-"}）</Text>
              <div style={{ marginTop: 6 }}>
                {pref.profile_text ? <Text style={{ whiteSpace: "pre-wrap" }}>{pref.profile_text}</Text> : <Text type="secondary">尚未生成，点击「重新学习规则并重建画像」或下一轮采集时自动生成</Text>}
              </div>
            </div>
          </Space>
        )}
      </Card>
      <Modal
        title={editing ? "编辑采集任务" : "新建采集任务"}
        open={modalOpen}
        onOk={() => void submit()}
        onCancel={() => setModalOpen(false)}
        width={520}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="任务名称"><Input placeholder="默认取第一个关键词" maxLength={128} /></Form.Item>
          <Form.Item name="platform_account_id" label="PC 账号" rules={[{ required: true, message: "请选择账号" }]}>
            <Select
              placeholder="选择小红书账号"
              onChange={(value: number) => void loadChannels(value)}
              options={pcAccounts.map((a) => ({
                value: a.id,
                label: `${a.nickname || `#${a.id}`}${a.status === "expired" ? "（已过期）" : ""}`,
              }))}
            />
          </Form.Item>
          <Form.Item
            name="collect_mode"
            label="采集来源"
            rules={[{ required: true }]}
            extra={collectMode === "both" ? "两者都采时，首页推荐只保留标题/正文/标签/作者与关键词相关的笔记，避免通用推荐流混入内容库" : undefined}
          >
            <Select
              options={[
                { value: "keyword", label: "关键词搜索" },
                { value: "homefeed", label: "账号首页推荐" },
                { value: "both", label: "两者都采（首页推荐 + 关键词）" },
              ]}
            />
          </Form.Item>
          {collectMode === "homefeed" || collectMode === "both" ? (
            <Form.Item name="homefeed_category" label="首页推荐频道" extra="「推荐」为账号个性化首页（受账号兴趣影响）；体育/健身可选「健身」，写真/穿搭可选「穿搭」等">
              <Select loading={channelsLoading} options={channels.map((c) => ({ value: c.id, label: c.name }))} />
            </Form.Item>
          ) : null}
          <Form.Item
            name="keywords"
            label={collectMode === "homefeed" ? "关键词列表（首页推荐模式不使用）" : "关键词列表"}
            rules={needKeywords ? [{ required: true, message: "请输入至少一个关键词" }] : []}
          >
            <Input.TextArea rows={3} placeholder="每行一个，或用逗号分隔" disabled={collectMode === "homefeed"} />
          </Form.Item>
          <Form.Item name="interval_minutes" label="采集间隔（分钟，最小 30）" rules={[{ required: true }]}>
            <InputNumber min={30} max={1440} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="max_notes_per_keyword" label="每轮每个来源最多笔记数" rules={[{ required: true }]}>
            <InputNumber min={1} max={100} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="fetch_comments" label="保存时抓取评论" valuePropName="checked"><Switch /></Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked"><Switch /></Form.Item>
        </Form>
      </Modal>
      <Drawer
        title="采集详情"
        width={760}
        open={Boolean(detailTask)}
        onClose={() => setDetailTask(null)}
        extra={detailTask ? (
          <Button onClick={() => { const t = detailTask; setDetailTask(null); openEdit(t); }}>编辑任务</Button>
        ) : null}
      >
        {detailTask ? (
          <Space direction="vertical" size={12} style={{ width: "100%" }}>
            <Space wrap>
              <Text strong>{detailTask.name || `任务 #${detailTask.id}`}</Text>
              <Text type="secondary">账号：{detailTask.account?.nickname || `#${detailTask.platform_account_id}`}</Text>
              {accountStatusTag(detailTask.account?.status || "")}
            </Space>
            {primaryExpired ? (
              usedFallback ? (
                <Alert
                  type="info"
                  showIcon
                  message={`任务绑定的账号已过期，已自动切换到「${latestDetails.account_nickname}」采集`}
                  description="可点「编辑任务」把绑定账号改为当前可用账号，避免每轮都走回退。"
                  action={<Button size="small" onClick={() => { const t = detailTask; setDetailTask(null); openEdit(t); }}>编辑任务</Button>}
                />
              ) : (
                <Alert
                  type="error"
                  showIcon
                  message="该任务绑定的小红书账号登录已过期"
                  description={detailTask.account?.status_message || "请到账号管理重新登录，或编辑任务改绑到其它可用账号。"}
                  action={<Button size="small" onClick={() => navigate("/platforms/xhs/accounts")}>去账号管理</Button>}
                />
              )
            ) : null}
            {latestDetails.stop_reason === "all_accounts_expired" ? (
              <Alert
                type="error"
                showIcon
                message="所有小红书账号均已过期，采集已停止"
                description={latestDetails.message || "请在账号管理重新登录任意一个小红书账号后再执行。"}
                action={<Button size="small" onClick={() => navigate("/platforms/xhs/accounts")}>去账号管理</Button>}
              />
            ) : null}
            {latestRun && latestRun.added === 0 && latestRun.skipped === 0 && latestRun.failed === 0 ? (
              <Alert type="warning" showIcon message="最近一轮没有采集到任何笔记" description={latestRun.details?.message || "可查看下方跳过原因与返回条数。"} />
            ) : null}
            {detailTask.runs.length === 0 ? (
              <Text type="secondary">暂无执行记录，点击「立即执行」运行一次。</Text>
            ) : (
              <Collapse
                size="small"
                defaultActiveKey={detailTask.runs.slice(0, 3).map((r) => String(r.id))}
                items={detailTask.runs.map((r) => ({
                  key: String(r.id),
                  label: (
                    <Space wrap size={4}>
                      <Text strong>{r.keyword}</Text>
                      {r.details?.collect_kind === "homefeed" ? <Tag color="purple">首页推荐</Tag> : null}
                      <Tag color="blue">+{r.added}</Tag>
                      <Tag color="orange">跳过 {r.skipped}</Tag>
                      <Tag color={r.failed ? "red" : "default"}>失败 {r.failed}</Tag>
                      <Text type="secondary">{r.created_at ? r.created_at.slice(0, 16).replace("T", " ") : ""}</Text>
                    </Space>
                  ),
                  children: renderRun(r),
                }))}
              />
            )}
          </Space>
        ) : null}
      </Drawer>
    </Card>
  );
}
