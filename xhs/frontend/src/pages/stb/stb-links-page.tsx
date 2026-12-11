import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { DeleteOutlined, LinkOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";

import { stbDelete, stbErrorMessage, stbGet, stbPatch, stbPost } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

type LinkEntry = {
  _id?: string;
  url: string;
  title?: string;
  sourceListUrl?: string;
  status?: string;
  importedAt?: string | null;
  importedCount?: number;
  failedCount?: number;
  createdAt?: string | null;
};

type LinkSchedule = {
  _id: string;
  url: string;
  pageFrom?: number;
  pageTo?: number;
  pageUrlPattern?: string;
  selector?: string;
  intervalMinutes?: number;
  earlyStop?: boolean;
  enabled?: boolean;
  lastRunAt?: string | null;
  createdAt?: string | null;
};

export function StbLinksPage() {
  const [entries, setEntries] = useState<LinkEntry[]>([]);
  const [entryTotal, setEntryTotal] = useState(0);
  const [entryPage, setEntryPage] = useState(1);
  const [entryStatus, setEntryStatus] = useState<string | undefined>();
  const [entryKeyword, setEntryKeyword] = useState("");
  const [schedules, setSchedules] = useState<LinkSchedule[]>([]);
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();
  const [creating, setCreating] = useState(false);

  const loadEntries = useCallback(
    async (nextPage = entryPage) => {
      setLoading(true);
      try {
        const data = await stbGet<{ entries: LinkEntry[]; total: number }>("/admin/link-entries", {
          page: nextPage,
          limit: 20,
          status: entryStatus,
          q: entryKeyword || undefined,
        });
        setEntries(data.entries || []);
        setEntryTotal(data.total || 0);
        setEntryPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "读取链接库失败"));
      } finally {
        setLoading(false);
      }
    },
    [entryKeyword, entryPage, entryStatus]
  );

  const loadSchedules = useCallback(async () => {
    try {
      const data = await stbGet<{ schedules: LinkSchedule[] }>("/admin/link-schedules");
      setSchedules(data.schedules || []);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取收集计划失败"));
    }
  }, []);

  useEffect(() => {
    void loadEntries(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entryStatus]);

  useEffect(() => {
    void loadSchedules();
  }, [loadSchedules]);

  const removeEntry = async (row: LinkEntry) => {
    if (!row._id) return;
    try {
      await stbDelete(`/admin/link-entries/${row._id}`);
      message.success("条目已删除");
      void loadEntries(entryPage);
    } catch (error) {
      message.error(stbErrorMessage(error, "删除条目失败"));
    }
  };

  const createSchedule = async () => {
    const values = await form.validateFields();
    try {
      await stbPost("/admin/link-schedules", values);
      message.success("收集计划已创建");
      setCreating(false);
      form.resetFields();
      void loadSchedules();
    } catch (error) {
      message.error(stbErrorMessage(error, "创建收集计划失败"));
    }
  };

  const toggleSchedule = async (row: LinkSchedule, enabled: boolean) => {
    try {
      await stbPatch(`/admin/link-schedules/${row._id}`, { enabled });
      void loadSchedules();
    } catch (error) {
      message.error(stbErrorMessage(error, "更新计划失败"));
    }
  };

  const removeSchedule = async (row: LinkSchedule) => {
    try {
      await stbDelete(`/admin/link-schedules/${row._id}`);
      message.success("计划已删除");
      void loadSchedules();
    } catch (error) {
      message.error(stbErrorMessage(error, "删除计划失败"));
    }
  };

  const entryColumns: ColumnsType<LinkEntry> = [
    {
      title: "标题",
      render: (_, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{row.title || row.url}</Text>
          <Text type="secondary" ellipsis style={{ maxWidth: 460, fontSize: 12 }}>
            {row.url}
          </Text>
        </Space>
      ),
    },
    {
      title: "状态",
      width: 100,
      render: (_, row) => <Tag color={row.status === "imported" ? "green" : "orange"}>{row.status || "-"}</Tag>,
    },
    { title: "成功 / 失败", width: 130, render: (_, row) => `${row.importedCount ?? 0} / ${row.failedCount ?? 0}` },
    {
      title: "导入时间",
      width: 170,
      render: (_, row) => (row.importedAt ? formatDateTime(row.importedAt) : "-"),
    },
    {
      title: "创建时间",
      width: 170,
      render: (_, row) => (row.createdAt ? formatDateTime(row.createdAt) : "-"),
    },
    {
      title: "操作",
      width: 90,
      render: (_, row) => (
        <Popconfirm title="删除该条目？" onConfirm={() => void removeEntry(row)}>
          <Button size="small" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      ),
    },
  ];

  const scheduleColumns: ColumnsType<LinkSchedule> = [
    {
      title: "列表页",
      render: (_, row) => <Text copyable>{row.url}</Text>,
    },
    {
      title: "页码",
      width: 120,
      render: (_, row) => `${row.pageFrom ?? 1} - ${row.pageTo ?? 1}`,
    },
    { title: "间隔(分钟)", width: 110, render: (_, row) => row.intervalMinutes ?? "-" },
    {
      title: "启用",
      width: 90,
      render: (_, row) => (
        <Switch size="small" checked={Boolean(row.enabled)} onChange={(checked) => void toggleSchedule(row, checked)} />
      ),
    },
    {
      title: "上次运行",
      width: 170,
      render: (_, row) => (row.lastRunAt ? formatDateTime(row.lastRunAt) : "-"),
    },
    {
      title: "操作",
      width: 90,
      render: (_, row) => (
        <Popconfirm title="删除该计划？" onConfirm={() => void removeSchedule(row)}>
          <Button size="small" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <LinkOutlined />
          <span>STB 链接库</span>
        </Space>
      }
      extra={
        <Button icon={<ReloadOutlined />} onClick={() => void (loadEntries(entryPage), loadSchedules())} loading={loading}>
          刷新
        </Button>
      }
    >
      <Tabs
        items={[
          {
            key: "entries",
            label: `链接条目 (${entryTotal})`,
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Space wrap>
                  <Input.Search
                    allowClear
                    placeholder="搜索标题 / URL"
                    style={{ width: 260 }}
                    value={entryKeyword}
                    onChange={(event) => setEntryKeyword(event.target.value)}
                    onSearch={() => void loadEntries(1)}
                  />
                  <Select
                    allowClear
                    placeholder="导入状态"
                    style={{ width: 140 }}
                    value={entryStatus}
                    options={[
                      { label: "未导入", value: "unimported" },
                      { label: "已导入", value: "imported" },
                      { label: "部分导入", value: "partial" },
                    ]}
                    onChange={(value) => setEntryStatus(value)}
                  />
                </Space>
                <Table<LinkEntry>
                  rowKey={(row) => row._id || row.url}
                  size="small"
                  loading={loading}
                  columns={entryColumns}
                  dataSource={entries}
                  pagination={{
                    current: entryPage,
                    pageSize: 20,
                    total: entryTotal,
                    showSizeChanger: false,
                    onChange: (next) => void loadEntries(next),
                  }}
                />
              </Space>
            ),
          },
          {
            key: "schedules",
            label: `收集计划 (${schedules.length})`,
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreating(true)}>
                  新建收集计划
                </Button>
                <Table<LinkSchedule>
                  rowKey="_id"
                  size="small"
                  columns={scheduleColumns}
                  dataSource={schedules}
                  pagination={false}
                />
              </Space>
            ),
          },
        ]}
      />

      <Card
        size="small"
        style={{ display: creating ? "block" : "none", marginTop: 16 }}
        title="新建收集计划"
        extra={
          <Space>
            <Button onClick={() => setCreating(false)}>取消</Button>
            <Button type="primary" onClick={() => void createSchedule()}>
              创建
            </Button>
          </Space>
        }
      >
        <Form form={form} layout="vertical" initialValues={{ pageFrom: 1, pageTo: 1, intervalMinutes: 1440, enabled: true }}>
          <Form.Item name="url" label="列表页地址" rules={[{ required: true, message: "请输入列表页地址" }]}>
            <Input placeholder="https://example.com/list" />
          </Form.Item>
          <Space wrap>
            <Form.Item name="pageFrom" label="起始页">
              <InputNumber min={1} />
            </Form.Item>
            <Form.Item name="pageTo" label="结束页">
              <InputNumber min={1} />
            </Form.Item>
            <Form.Item name="intervalMinutes" label="间隔（分钟）">
              <InputNumber min={1} max={525600} />
            </Form.Item>
          </Space>
          <Form.Item name="pageUrlPattern" label="页码模板（可选，含 {page}）">
            <Input placeholder="https://example.com/list?page={page}" />
          </Form.Item>
          <Form.Item name="selector" label="选择器（可选）">
            <Input placeholder=".post-list a" />
          </Form.Item>
          <Space>
            <Form.Item name="earlyStop" label="提前停止" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item name="enabled" label="启用" valuePropName="checked">
              <Switch />
            </Form.Item>
          </Space>
        </Form>
      </Card>
    </Card>
  );
}
