import { useCallback, useEffect, useState } from "react";
import {
  Button, Card, Col, Form, Input, InputNumber, message, Modal, Popconfirm, Row, Select, Space, Switch, Table, Tag, Typography,
} from "antd";
import { PlusOutlined, ReloadOutlined, ThunderboltOutlined } from "@ant-design/icons";
import {
  createKeywordCollectTask, deleteKeywordCollectTask, fetchAccounts, fetchKeywordCollectTasks, runKeywordCollectTask, updateKeywordCollectTask,
} from "../../../lib/api";
import type { KeywordCollectTask, PlatformAccount } from "../../../types";

const { Title, Text } = Typography;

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

  useEffect(() => {
    void load();
    fetchAccounts("xhs").then((list) => setAccounts(list || [])).catch(() => {});
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ interval_minutes: 60, max_notes_per_keyword: 20, enabled: true, fetch_comments: false });
    setModalOpen(true);
  };

  const openEdit = (t: KeywordCollectTask) => {
    setEditing(t);
    form.setFieldsValue({
      name: t.name,
      platform_account_id: t.platform_account_id,
      keywords: t.keywords,
      interval_minutes: t.interval_minutes,
      max_notes_per_keyword: t.max_notes_per_keyword,
      enabled: t.enabled,
      fetch_comments: t.fetch_comments,
    });
    setModalOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    const payload = {
      name: values.name || "",
      platform_account_id: values.platform_account_id,
      keywords: String(values.keywords || "").split(/[\n,]/).map((s: string) => s.trim()).filter(Boolean),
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
      const r = await runKeywordCollectTask(id);
      const s = r.summary as { added?: number; skipped?: number; failed?: number };
      message.success(`执行完成：新增 ${s.added ?? 0}，跳过 ${s.skipped ?? 0}，失败 ${s.failed ?? 0}`);
      void load();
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
      title: "关键词", dataIndex: "keywords", render: (ks: string[]) => (
        <Space wrap size={4}>{(ks || []).slice(0, 5).map((k) => <Tag key={k}>{k}</Tag>)}{(ks || []).length > 5 && <Tag>+{ks.length - 5}</Tag>}</Space>
      ),
    },
    { title: "间隔", dataIndex: "interval_minutes", width: 90, render: (v: number) => `${v} 分钟` },
    {
      title: "启用", dataIndex: "enabled", width: 70,
      render: (v: boolean) => <Tag color={v ? "green" : "default"}>{v ? "是" : "否"}</Tag>,
    },
    { title: "上次执行", dataIndex: "last_run_at", width: 140, render: (v: string | null) => (v ? v.slice(0, 16).replace("T", " ") : "-") },
    {
      title: "最近结果", width: 140,
      render: (_: unknown, t: KeywordCollectTask) => {
        const lr = t.last_result as { added?: number; skipped?: number; failed?: number } | null;
        if (!lr) return "-";
        return <Text type={lr.failed ? "warning" : "secondary"}>新增 {lr.added ?? 0} / 跳过 {lr.skipped ?? 0} / 失败 {lr.failed ?? 0}</Text>;
      },
    },
    {
      title: "操作", width: 180,
      render: (_: unknown, t: KeywordCollectTask) => (
        <Space size={4}>
          <Button size="small" icon={<ThunderboltOutlined />} loading={runningId === t.id} onClick={() => void runNow(t.id)}>立即执行</Button>
          <Button size="small" onClick={() => openEdit(t)}>编辑</Button>
          <Popconfirm title="删除该任务？" onConfirm={async () => { await deleteKeywordCollectTask(t.id); void load(); }}>
            <Button size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const pcAccounts = accounts.filter((a) => a.sub_type === "pc" || true);

  return (
    <Card>
      <Row justify="space-between" align="middle" style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>关键词采集任务</Title>
          <Text type="secondary">按周期自动搜索关键词并保存新笔记到内容库；最小间隔 30 分钟；不自动推 STB</Text>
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
        pagination={{ current: page, pageSize, total, onChange: (p, ps) => { setPage(p); setPageSize(ps); void load(p, ps); } }}
      />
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
            <Select placeholder="选择小红书账号" options={pcAccounts.map((a) => ({ value: a.id, label: a.nickname || `#${a.id}` }))} />
          </Form.Item>
          <Form.Item name="keywords" label="关键词列表" rules={[{ required: true, message: "请输入至少一个关键词" }]}>
            <Input.TextArea rows={3} placeholder="每行一个，或用逗号分隔" />
          </Form.Item>
          <Form.Item name="interval_minutes" label="采集间隔（分钟，最小 30）" rules={[{ required: true }]}>
            <InputNumber min={30} max={1440} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="max_notes_per_keyword" label="每轮每关键词最多笔记数" rules={[{ required: true }]}>
            <InputNumber min={1} max={100} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="fetch_comments" label="保存时抓取评论" valuePropName="checked"><Switch /></Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked"><Switch /></Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
