import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Input,
  message,
  Modal,
  Popconfirm,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  ApiOutlined,
  CopyOutlined,
  DeleteOutlined,
  KeyOutlined,
  PlusOutlined,
  ReloadOutlined,
  SyncOutlined,
} from "@ant-design/icons";
import axios from "axios";

import {
  createOpenApiKey,
  deleteOpenApiKey,
  fetchOpenApiKeys,
  fetchOpenApiScopes,
  fetchOpenApiUsage,
  updateOpenApiKey,
} from "../../lib/api";
import type { OpenApiKeyRecord, OpenApiUsageSummary } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;

const errorText = (caught: unknown) => {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return "请求失败，请稍后重试";
};

const formatBytes = (value: number) => {
  const num = Number(value || 0);
  if (num < 1024) return `${num} B`;
  if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
  if (num < 1024 * 1024 * 1024) return `${(num / 1024 / 1024).toFixed(2)} MB`;
  return `${(num / 1024 / 1024 / 1024).toFixed(2)} GB`;
};

export function OpenApiPage() {
  const [loading, setLoading] = useState(false);
  const [keys, setKeys] = useState<OpenApiKeyRecord[]>([]);
  const [scopes, setScopes] = useState<Record<string, string>>({});
  const [defaultScopes, setDefaultScopes] = useState<string[]>([]);
  const [usage, setUsage] = useState<OpenApiUsageSummary | null>(null);
  const [days, setDays] = useState(7);
  const [usageLoading, setUsageLoading] = useState(false);

  const [keyModalOpen, setKeyModalOpen] = useState(false);
  const [creatingKey, setCreatingKey] = useState(false);
  const [newKeyName, setNewKeyName] = useState("");
  const [newKeyNote, setNewKeyNote] = useState("");
  const [newKeyScopes, setNewKeyScopes] = useState<string[]>([]);
  const [newKeyQuota, setNewKeyQuota] = useState(1000);
  const [newKeyRate, setNewKeyRate] = useState(60);
  const [createdKey, setCreatedKey] = useState<OpenApiKeyRecord | null>(null);
  const [actingKeyId, setActingKeyId] = useState<number | null>(null);

  const base = useMemo(() => `${window.location.origin}/api/openapi/v1`, [window.location.origin]);

  const copyText = async (value: string, tip = "已复制") => {
    try {
      await navigator.clipboard.writeText(value);
      message.success(tip);
    } catch {
      message.error("复制失败，请手动选择文本");
    }
  };

  const loadKeys = useCallback(async () => {
    try {
      const data = await fetchOpenApiKeys();
      setKeys(data.items || []);
    } catch (error) {
      message.error(errorText(error));
    }
  }, []);

  const loadScopes = useCallback(async () => {
    try {
      const data = await fetchOpenApiScopes();
      setScopes(data.scopes || {});
      setDefaultScopes(data.defaults || []);
      setNewKeyScopes((current) => (current.length ? current : data.defaults || []));
    } catch {
      // 权限列表加载失败不影响主流程
    }
  }, []);

  const loadUsage = useCallback(async (nextDays: number) => {
    setUsageLoading(true);
    try {
      const data = await fetchOpenApiUsage({ days: nextDays });
      setUsage(data);
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setUsageLoading(false);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    try {
      await Promise.all([loadKeys(), loadUsage(days)]);
    } finally {
      setLoading(false);
    }
  }, [days, loadKeys, loadUsage]);

  useEffect(() => {
    void loadScopes();
  }, [loadScopes]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const openCreateModal = () => {
    setNewKeyName("");
    setNewKeyNote("");
    setNewKeyScopes(defaultScopes.length ? defaultScopes : []);
    setNewKeyQuota(1000);
    setNewKeyRate(60);
    setKeyModalOpen(true);
  };

  const submitCreateKey = async () => {
    setCreatingKey(true);
    try {
      const row = await createOpenApiKey({
        name: newKeyName,
        note: newKeyNote,
        scopes: newKeyScopes,
        quota_daily: newKeyQuota,
        rate_limit_per_min: newKeyRate,
      });
      setCreatedKey(row);
      setKeyModalOpen(false);
      await loadKeys();
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setCreatingKey(false);
    }
  };

  const patchKey = async (
    row: OpenApiKeyRecord,
    payload: { enabled?: boolean; rotate?: boolean }
  ) => {
    setActingKeyId(row.id);
    try {
      const updated = await updateOpenApiKey(row.id, payload);
      if (payload.rotate) setCreatedKey(updated);
      await loadKeys();
      message.success(payload.rotate ? "已轮换 Key" : "已更新");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setActingKeyId(null);
    }
  };

  const removeKey = async (row: OpenApiKeyRecord) => {
    setActingKeyId(row.id);
    try {
      await deleteOpenApiKey(row.id);
      await loadKeys();
      message.success("已删除");
    } catch (error) {
      message.error(errorText(error));
    } finally {
      setActingKeyId(null);
    }
  };

  const keyColumns: ColumnsType<OpenApiKeyRecord> = [
    {
      title: "名称",
      dataIndex: "name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value || "未命名"}</Text>
          {row.note ? (
            <Text type="secondary" style={{ fontSize: 12 }}>
              {row.note}
            </Text>
          ) : null}
        </Space>
      ),
    },
    {
      title: "Key",
      dataIndex: "masked",
      width: 170,
      render: (value: string) => <Text code>{value || "-"}</Text>,
    },
    {
      title: "权限",
      dataIndex: "scopes",
      width: 210,
      render: (value: string[]) => (
        <Space size={4} wrap>
          {(value || []).map((scope) => (
            <Tag key={scope} color="blue">
              {scope}
            </Tag>
          ))}
        </Space>
      ),
    },
    {
      title: "今日 / 配额",
      key: "quota",
      width: 120,
      render: (_, row) =>
        `${row.used_today || 0} / ${row.quota_daily > 0 ? row.quota_daily : "不限"}`,
    },
    {
      title: "每分钟",
      dataIndex: "rate_limit_per_min",
      width: 90,
      render: (value: number) => (value > 0 ? `${value} 次` : "不限"),
    },
    {
      title: "状态",
      dataIndex: "enabled",
      width: 90,
      render: (value: boolean, row) => (
        <Switch
          checked={value}
          loading={actingKeyId === row.id}
          onChange={(checked) => void patchKey(row, { enabled: checked })}
        />
      ),
    },
    {
      title: "累计调用",
      dataIndex: "request_count",
      width: 100,
    },
    {
      title: "最近调用",
      dataIndex: "last_used_at",
      width: 170,
      render: (value: string | null) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, row) => (
        <Space size={4}>
          <Button
            size="small"
            icon={<SyncOutlined />}
            loading={actingKeyId === row.id}
            onClick={() => void patchKey(row, { rotate: true })}
          >
            轮换
          </Button>
          <Popconfirm title="删除该 Key？调用方将立即失效" onConfirm={() => void removeKey(row)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const dayColumns: ColumnsType<{ date: string; count: number; errors: number; bytes: number }> = [
    { title: "日期", dataIndex: "date", width: 130 },
    { title: "调用", dataIndex: "count", width: 90 },
    { title: "错误", dataIndex: "errors", width: 90 },
    {
      title: "流量",
      dataIndex: "bytes",
      render: (value: number) => formatBytes(value),
    },
  ];

  const endpointColumns: ColumnsType<{
    endpoint: string;
    count: number;
    errors: number;
    avg_latency_ms: number;
  }> = [
    { title: "接口", dataIndex: "endpoint" },
    { title: "调用", dataIndex: "count", width: 90 },
    { title: "错误", dataIndex: "errors", width: 90 },
    {
      title: "平均延迟",
      dataIndex: "avg_latency_ms",
      width: 110,
      render: (value: number) => `${value || 0} ms`,
    },
  ];

  const errorColumns: ColumnsType<OpenApiUsageSummary["recent_errors"][number]> = [
    {
      title: "时间",
      dataIndex: "created_at",
      width: 170,
      render: (value: string | null) => (value ? formatDateTime(value) : "-"),
    },
    { title: "Key", dataIndex: "key_id", width: 70 },
    { title: "方法", dataIndex: "method", width: 70 },
    { title: "接口", dataIndex: "endpoint" },
    { title: "状态", dataIndex: "status_code", width: 80 },
    {
      title: "延迟",
      dataIndex: "latency_ms",
      width: 90,
      render: (value: number) => `${value || 0} ms`,
    },
    { title: "IP", dataIndex: "ip", width: 130 },
  ];

  const curlUpload = `curl -X POST "${base}/images" -H "X-API-Key: 你的KEY" -F "file=@photo.jpg"`;
  const curlFromUrl = `curl -X POST "${base}/images/from-url" -H "X-API-Key: 你的KEY" -H "Content-Type: application/json" -d '{"url":"https://example.com/a.jpg"}'`;
  const curlAlbums = `curl "${base}/albums" -H "X-API-Key: 你的KEY"`;

  return (
    <Spin spinning={loading}>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Card
          title={
            <Space>
              <ApiOutlined />
              <span>开放 API</span>
            </Space>
          }
          extra={
            <Button icon={<ReloadOutlined />} onClick={() => void refreshAll()}>
              刷新
            </Button>
          }
        >
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Alert
              type="info"
              showIcon
              message="鉴权方式：请求头 X-API-Key 或 Authorization: Bearer stb_xxx（也支持 ?key=）"
              description={
                <Space direction="vertical" size={6} style={{ width: "100%" }}>
                  <Text code>{base}</Text>
                  <Space wrap size={8}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {curlUpload}
                    </Text>
                    <Button size="small" icon={<CopyOutlined />} onClick={() => void copyText(curlUpload)} />
                  </Space>
                  <Space wrap size={8}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {curlFromUrl}
                    </Text>
                    <Button size="small" icon={<CopyOutlined />} onClick={() => void copyText(curlFromUrl)} />
                  </Space>
                  <Space wrap size={8}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {curlAlbums}
                    </Text>
                    <Button size="small" icon={<CopyOutlined />} onClick={() => void copyText(curlAlbums)} />
                  </Space>
                </Space>
              }
            />
            <Text type="secondary" style={{ fontSize: 12 }}>
              接口：POST /images（上传）、POST /images/from-url（远程抓取）、GET /images?album_id=（列表）、GET /albums、DELETE /images/&#123;id&#125;（仅本地文件）、GET /me（配额）。
            </Text>
          </Space>
        </Card>

        <Card
          title={
            <Space>
              <KeyOutlined />
              <span>API Key</span>
            </Space>
          }
          extra={
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
              新建 Key
            </Button>
          }
        >
          <Table
            rowKey="id"
            size="small"
            columns={keyColumns}
            dataSource={keys}
            pagination={false}
            locale={{ emptyText: "还没有 Key，点击右上角新建" }}
          />
        </Card>

        <Card
          title="用量统计"
          extra={
            <Segmented
              value={days}
              options={[
                { label: "7 天", value: 7 },
                { label: "14 天", value: 14 },
                { label: "30 天", value: 30 },
              ]}
              onChange={(value) => setDays(Number(value))}
            />
          }
        >
          <Spin spinning={usageLoading}>
            <Space direction="vertical" size={16} style={{ width: "100%" }}>
              <Row gutter={16}>
                <Col xs={12} md={6}>
                  <Statistic title="调用次数" value={usage?.total ?? 0} />
                </Col>
                <Col xs={12} md={6}>
                  <Statistic title="成功" value={usage?.success ?? 0} />
                </Col>
                <Col xs={12} md={6}>
                  <Statistic title="错误" value={usage?.errors ?? 0} />
                </Col>
                <Col xs={12} md={6}>
                  <Statistic title="平均延迟" value={usage?.avg_latency_ms ?? 0} suffix="ms" />
                </Col>
              </Row>
              <Text type="secondary">流量合计：{formatBytes(usage?.bytes ?? 0)}</Text>
              <Table
                rowKey="date"
                size="small"
                columns={dayColumns}
                dataSource={usage?.by_day || []}
                pagination={false}
                locale={{ emptyText: "暂无数据" }}
              />
              <Table
                rowKey="endpoint"
                size="small"
                columns={endpointColumns}
                dataSource={usage?.by_endpoint || []}
                pagination={false}
                locale={{ emptyText: "暂无数据" }}
              />
              <Table
                rowKey="id"
                size="small"
                columns={errorColumns}
                dataSource={usage?.recent_errors || []}
                pagination={false}
                locale={{ emptyText: "暂无错误" }}
              />
            </Space>
          </Spin>
        </Card>
      </Space>

      <Modal
        open={keyModalOpen}
        title="新建开放 API Key"
        okText="创建"
        cancelText="取消"
        confirmLoading={creatingKey}
        onOk={() => void submitCreateKey()}
        onCancel={() => setKeyModalOpen(false)}
        destroyOnClose
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Input
            placeholder="名称（例如：浏览器插件）"
            value={newKeyName}
            onChange={(event) => setNewKeyName(event.target.value)}
            maxLength={64}
          />
          <Input
            placeholder="备注（可选）"
            value={newKeyNote}
            onChange={(event) => setNewKeyNote(event.target.value)}
            maxLength={200}
          />
          <Space direction="vertical" size={6}>
            <Text type="secondary">权限范围</Text>
            <Space wrap>
              {Object.keys(scopes).map((scope) => (
                <Checkbox
                  key={scope}
                  checked={newKeyScopes.includes(scope)}
                  onChange={(event) => {
                    setNewKeyScopes((current) =>
                      event.target.checked
                        ? Array.from(new Set([...current, scope]))
                        : current.filter((item) => item !== scope)
                    );
                  }}
                >
                  {scope}（{scopes[scope]}）
                </Checkbox>
              ))}
            </Space>
          </Space>
          <Space>
            <span>每日配额：</span>
            <Input
              type="number"
              value={newKeyQuota}
              onChange={(event) => setNewKeyQuota(Number(event.target.value) || 0)}
              style={{ width: 120 }}
            />
            <span>每分钟：</span>
            <Input
              type="number"
              value={newKeyRate}
              onChange={(event) => setNewKeyRate(Number(event.target.value) || 0)}
              style={{ width: 100 }}
            />
          </Space>
        </Space>
      </Modal>

      <Modal
        open={Boolean(createdKey)}
        title="请保存好 Key（只显示一次）"
        footer={
          <Button type="primary" onClick={() => setCreatedKey(null)}>
            我已保存
          </Button>
        }
        onCancel={() => setCreatedKey(null)}
      >
        {createdKey ? (
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Text>{createdKey.name || "未命名"}</Text>
            <Space wrap>
              <Text code copyable>
                {createdKey.key || createdKey.masked}
              </Text>
              <Button
                size="small"
                icon={<CopyOutlined />}
                onClick={() => void copyText(createdKey.key || "", "Key 已复制")}
              />
            </Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              权限：{(createdKey.scopes || []).join("、") || "-"}；每日配额：
              {createdKey.quota_daily > 0 ? createdKey.quota_daily : "不限"}；每分钟：
              {createdKey.rate_limit_per_min > 0 ? createdKey.rate_limit_per_min : "不限"}
            </Text>
          </Space>
        ) : null}
      </Modal>
    </Spin>
  );
}
