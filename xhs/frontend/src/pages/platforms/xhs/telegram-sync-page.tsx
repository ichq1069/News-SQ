import { ReloadOutlined, SendOutlined, SettingOutlined, ThunderboltOutlined } from "@ant-design/icons";
import {
  Alert, AutoComplete, Badge, Button, Card, Col, Drawer, Form, Input, InputNumber, message, Modal, Popconfirm, Row, Space, Switch, Table, Tag, Typography,
} from "antd";
import { useCallback, useEffect, useState } from "react";

import {
  cancelTelegramBatch,
  fetchTelegramBatch,
  fetchTelegramConfig,
  resolveTelegramChat,
  fetchTelegramHistory,
  retryTelegramBatch,
  runTelegramSync,
  runTelegramVideoSync,
  testTelegramConfig,
  updateTelegramConfig,
} from "../../../lib/api";
import type { TelegramConfig, TelegramSyncBatch, TelegramSyncItem } from "../../../types";

const { Title, Text } = Typography;

const CHAT_PLATFORMS = [
  { key: "xhs", label: "小红书" },
  { key: "douyin", label: "抖音" },
  { key: "ins", label: "Instagram" },
  { key: "x", label: "X" },
  { key: "weibo", label: "微博" },
];

export function TelegramSyncPage() {
  const [cfg, setCfg] = useState<TelegramConfig | null>(null);
  const [loadingCfg, setLoadingCfg] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [chatOptions, setChatOptions] = useState<{ value: string; label: string }[]>([]);
  const [loadingChats, setLoadingChats] = useState(false);
  const [form] = Form.useForm();
  const [rows, setRows] = useState<TelegramSyncBatch[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncingVideo, setSyncingVideo] = useState<"server" | "direct" | null>(null);
  const [noteIdsText, setNoteIdsText] = useState("");
  const [detail, setDetail] = useState<{ open: boolean; batchId: number | null; items: TelegramSyncItem[]; batch: TelegramSyncBatch | null }>({
    open: false,
    batchId: null,
    items: [],
    batch: null,
  });

  const loadStoredChatOptions = useCallback(() => {
    try {
      const raw = localStorage.getItem("xhs-tg-chat-candidates");
      const list = raw ? (JSON.parse(raw) as { id: string; title: string; type: string }[]) : [];
      setChatOptions(list.map((c) => ({ value: c.id, label: `${c.title || "未命名群"}（${c.type} ${c.id}）` })));
    } catch {
      setChatOptions([]);
    }
  }, []);

  useEffect(() => { loadStoredChatOptions(); }, [loadStoredChatOptions]);

  const verifyAndAddChat = async (platform: string) => {
    const chatId = String(form.getFieldValue(["chat_ids", platform]) || "").trim();
    if (!chatId) {
      message.warning("请先输入群/频道 ID");
      return;
    }
    setLoadingChats(true);
    try {
      const chat = await resolveTelegramChat(chatId);
      let list: { id: string; title: string; type: string }[] = [];
      try {
        const raw = localStorage.getItem("xhs-tg-chat-candidates");
        list = raw ? (JSON.parse(raw) as { id: string; title: string; type: string }[]) : [];
      } catch { list = []; }
      list = [chat, ...list.filter((c) => c.id !== chat.id)].slice(0, 20);
      localStorage.setItem("xhs-tg-chat-candidates", JSON.stringify(list));
      loadStoredChatOptions();
      const current = (form.getFieldValue("chat_ids") || {}) as Record<string, string>;
      form.setFieldsValue({ chat_ids: { ...current, [platform]: chat.id } });
      message.success(`已验证并加入候选：${chat.title || chat.id}（${chat.type}）`);
    } catch (e) {
      message.error(`验证失败：${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setLoadingChats(false);
    }
  };

  const loadCfg = useCallback(async () => {
    setLoadingCfg(true);
    try {
      const c = await fetchTelegramConfig();
      setCfg(c);
      form.setFieldsValue({
        enabled: c.enabled,
        auto_sync: c.auto_sync,
        video_auto_sync: c.video_auto_sync ?? true,
        ins_auto_sync: c.ins_auto_sync ?? false,
        x_auto_sync: c.x_auto_sync ?? false,
        chat_id: c.chat_id,
        chat_ids: {
          xhs: c.chat_ids?.xhs || c.chat_id || "",
          douyin: c.chat_ids?.douyin || "",
          ins: c.chat_ids?.ins || "",
          x: c.chat_ids?.x || "",
          weibo: c.chat_ids?.weibo || "",
        },
        proxy: c.proxy,
        timeout: c.timeout,
        base_api_url: c.base_api_url,
        file_proxy_url: c.file_proxy_url,
        ingest_enabled: c.ingest_enabled ?? false,
        ingest_chat_ids: (c.ingest_chat_ids || []).join("\n"),
        bot_token: "",
      });
    } catch (e) {
      message.error(e instanceof Error ? e.message : "配置加载失败");
    } finally {
      setLoadingCfg(false);
    }
  }, [form]);

  const loadHistory = useCallback(async (p = page, ps = pageSize) => {
    setLoading(true);
    try {
      const r = await fetchTelegramHistory({ page: p, page_size: ps });
      setRows(r.items || []);
      setTotal(r.total || 0);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "历史加载失败");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => {
    void loadCfg();
    void loadHistory();
  }, [loadCfg, loadHistory]);

  async function saveCfg() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: Parameters<typeof updateTelegramConfig>[0] = {
        enabled: !!values.enabled,
        auto_sync: !!values.auto_sync,
        video_auto_sync: values.video_auto_sync !== false,
        ins_auto_sync: !!values.ins_auto_sync,
        x_auto_sync: !!values.x_auto_sync,
        chat_id: values.chat_id,
        chat_ids: values.chat_ids || {},
        proxy: values.proxy,
        timeout: values.timeout,
        base_api_url: values.base_api_url,
        file_proxy_url: values.file_proxy_url,
        ingest_enabled: !!values.ingest_enabled,
        ingest_chat_ids: String(values.ingest_chat_ids || "")
          .split(/[\s,，;；]+/)
          .map((s) => s.trim())
          .filter(Boolean),
      };
      if (values.bot_token && String(values.bot_token).trim()) {
        payload.bot_token = String(values.bot_token).trim();
      }
      const c = await updateTelegramConfig(payload);
      setCfg(c);
      message.success("配置已保存");
      void loadCfg();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function test() {
    setTesting(true);
    try {
      const r = await testTelegramConfig();
      if (r.ok) {
        const chats = Object.entries(r.chats || {})
          .map(([platform, title]) => `${platform}:${title}`)
          .join(" / ");
        const errors = Object.entries(r.chat_errors || {})
          .map(([platform, detail]) => `${platform}:${detail}`)
          .join(" / ");
        message.success(
          `连接成功：bot @${r.bot || "?"}${chats ? ` / 群 ${chats}` : ""}${errors ? `（${errors}）` : ""}`
        );
      } else {
        message.error(`测试失败：${r.error || "unknown"}`);
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "测试失败");
    } finally {
      setTesting(false);
    }
  }

  async function runAll() {
    setSyncing(true);
    try {
      const note_ids = parseNoteIds();
      const r = await runTelegramSync({
        note_ids: note_ids.length ? note_ids : undefined,
      });
      message.success(`已入队全量核查批次 #${r.batch_id}，待同步资产 ${r.queued} 个`);
      setTimeout(() => void loadHistory(), 800);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "同步失败");
    } finally {
      setSyncing(false);
    }
  }

  function parseNoteIds(): number[] {
    return noteIdsText
      .split(/[\s,，]+/)
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isFinite(n) && n > 0);
  }

  async function runVideos(delivery: "server" | "direct") {
    const note_ids = parseNoteIds();
    if (!note_ids.length) {
      message.warning("请先填写 note_id 列表");
      return;
    }
    setSyncingVideo(delivery);
    try {
      const r = await runTelegramVideoSync({ note_ids, delivery });
      const mode = delivery === "direct" ? "Telegram 直传" : "下载到服务器后上传";
      message.success(`${mode}：批次 #${r.batch_id}，待同步视频 ${r.queued} 个`);
      setTimeout(() => void loadHistory(), 800);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "视频同步失败");
    } finally {
      setSyncingVideo(null);
    }
  }

  async function cancelRunning(id: number) {
    try {
      const r = await cancelTelegramBatch(id);
      if (r.ok) {
        message.success(`批次 #${id} 已取消`);
        void loadHistory();
      } else {
        message.warning(r.error || "取消失败");
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "取消失败");
    }
  }

  async function openDetail(id: number) {
    try {
      const d = await fetchTelegramBatch(id, { page: 1, page_size: 100 });
      setDetail({ open: true, batchId: id, items: d.items || [], batch: d.batch });
    } catch (e) {
      message.error(e instanceof Error ? e.message : "详情加载失败");
    }
  }

  async function retryFailed(id: number) {
    try {
      const r = await retryTelegramBatch(id);
      if (r.ok) {
        message.success(`已重试，新批次 #${r.batch_id}`);
        void loadHistory();
      } else {
        message.warning(r.error || "无失败项");
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "重试失败");
    }
  }

  const statusColor = (s: string) =>
    s === "success" ? "green" : s === "partial" || s === "running" ? "orange" : s === "failed" ? "red" : s === "cancelled" ? "purple" : "default";

  const columns = [
    { title: "ID", dataIndex: "id", width: 70 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={statusColor(v)}>{v}</Tag>,
    },
    { title: "触发", dataIndex: "trigger", width: 80 },
    { title: "总数", dataIndex: "total", width: 70 },
    { title: "成功", dataIndex: "success", width: 70 },
    { title: "失败", dataIndex: "failed", width: 70 },
    { title: "跳过", dataIndex: "skipped", width: 70 },
    {
      title: "开始时间",
      dataIndex: "started_at",
      width: 180,
      render: (v: string | null) => (v ? v.replace("T", " ").slice(0, 19) : "-"),
    },
    {
      title: "操作",
      key: "ops",
      width: 160,
      render: (_: unknown, r: TelegramSyncBatch) => (
        <Space>
          <Button size="small" onClick={() => void openDetail(r.id)}>详情</Button>
          {r.failed > 0 ? (
            <Button size="small" onClick={() => void retryFailed(r.id)}>重试失败</Button>
          ) : null}
          {r.status === "running" ? (
            <Popconfirm title={`取消批次 #${r.id}？当前素材完成后停止`} onConfirm={() => void cancelRunning(r.id)}>
              <Button size="small" danger>取消</Button>
            </Popconfirm>
          ) : null}
        </Space>
      ),
    },
  ];

  const itemColumns = [
    { title: "Item", dataIndex: "id", width: 70 },
    { title: "asset_id", dataIndex: "asset_id", width: 90 },
    { title: "note_id", dataIndex: "note_id", width: 90 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (v: string) => <Tag color={statusColor(v)}>{v}</Tag>,
    },
    {
      title: "message_id",
      dataIndex: "message_id",
      width: 100,
      render: (v: string | null) => v || "-",
    },
    {
      title: "错误",
      dataIndex: "error",
      ellipsis: true,
      render: (v: string | null) => (v ? <Text type="danger">{v}</Text> : "-"),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card
        title={
          <Space>
            <SettingOutlined />
            <Title level={5} style={{ margin: 0 }}>Telegram 配置</Title>
            {cfg ? (
              <Badge status={cfg.enabled ? "success" : "default"} text={cfg.enabled ? "已启用" : "已停用"} />
            ) : null}
          </Space>
        }
        loading={loadingCfg}
        extra={
          <Space>
            <Button icon={<ThunderboltOutlined />} loading={testing} onClick={() => void test()}>测试连接</Button>
            <Button type="primary" loading={saving} onClick={() => void saveCfg()}>保存配置</Button>
          </Space>
        }
      >
        <Form form={form} layout="vertical">
          <Row gutter={16}>
            <Col span={6}>
              <Form.Item name="enabled" label="启用同步" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="auto_sync" label="云存后自动同步图片" valuePropName="checked">
                <Switch />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="video_auto_sync" label="云存后自动同步视频" valuePropName="checked" initialValue>
                <Switch />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item
                name="ins_auto_sync"
                label="Instagram 云存后自动同步"
                valuePropName="checked"
                extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>图片与视频均自动同步到 Telegram</Typography.Text>}
              >
                <Switch />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item
                name="x_auto_sync"
                label="X 云存后自动同步"
                valuePropName="checked"
                extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>图片与视频均自动同步到 Telegram</Typography.Text>}
              >
                <Switch />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item
                name="ingest_enabled"
                label="群消息入库"
                valuePropName="checked"
                extra={<Typography.Text type="secondary" style={{ fontSize: 12 }}>轮询 Bot 所在群/频道：链接识别后存入内容库；群内图片/视频直接下载入库，视频同时直达 STB 公共分享，图片仍按每日额度补入</Typography.Text>}
              >
                <Switch />
              </Form.Item>
            </Col>
            <Col span={18}>
              <Form.Item
                name="ingest_chat_ids"
                label="入库群/频道 ID（每行一个）"
                extra={
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    需将 Bot 加入目标群；群聊需关闭隐私模式（/setprivacy Disable）才能收到全部消息
                  </Typography.Text>
                }
              >
                <Input.TextArea rows={2} placeholder={"-1001234567890\n-1009876543210"} />
              </Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="timeout" label="超时（秒）">
                <InputNumber min={5} max={120} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            {CHAT_PLATFORMS.map((platform) => (
              <Col span={12} key={platform.key}>
                <Form.Item
                  name={["chat_ids", platform.key]}
                  label={`${platform.label} 群组 ID`}
                  extra={
                    <Space size={6} wrap>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        粘贴群 ID 点右侧验证，成功后进候选下拉单选；留空表示该平台不同步
                      </Typography.Text>
                      <Button size="small" loading={loadingChats} onClick={() => void verifyAndAddChat(platform.key)}>
                        验证并加入
                      </Button>
                    </Space>
                  }
                >
                  <AutoComplete
                    options={chatOptions}
                    placeholder="-100xxxxxxxxxx"
                    allowClear
                    filterOption={(input, option) =>
                      String(option?.label ?? "").toLowerCase().includes(input.toLowerCase())
                    }
                  />
                </Form.Item>
              </Col>
            ))}
            <Col span={12}>
              <Form.Item name="bot_token" label="Bot Token" tooltip="留空则保持现有 token">
                <Input.Password placeholder={cfg?.has_bot_token ? `当前：${cfg.bot_token_masked}` : "输入 Bot Token"} autoComplete="off" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="proxy" label="代理（http/https，可空）">
                <Input placeholder="http://127.0.0.1:7890" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="base_api_url" label="Base API">
                <Input placeholder="https://api.telegram.org" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="file_proxy_url" label="File Proxy URL（可空）">
                <Input placeholder="https://tele-proxy.example.com" />
              </Form.Item>
            </Col>
          </Row>
        </Form>
        <Alert
          type="info"
          showIcon
          message="按平台分别配置群组后可把不同平台素材投递到不同群；未单独配置的平台回退到默认 Chat ID。配置按当前账号隔离保存。"
        />
      </Card>

      <Card
        title={
          <Space>
            <SendOutlined />
            <Title level={5} style={{ margin: 0 }}>手动同步</Title>
          </Space>
        }
      >
        <Space.Compact style={{ width: "100%" }}>
          <Input
            placeholder="可选：note_id 列表，逗号分隔；留空则核查全部云存素材，未同步的继续同步，已同步的跳过"
            value={noteIdsText}
            onChange={(e) => setNoteIdsText(e.target.value)}
          />
          <Button type="primary" loading={syncing} onClick={() => void runAll()}>
            全量核查并同步
          </Button>
        </Space.Compact>
        <div style={{ marginTop: 8, display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <Text type="secondary" style={{ fontSize: 12 }}>视频专用（不受云存状态限制）：</Text>
          <Button loading={syncingVideo === "server"} disabled={!!syncingVideo} onClick={() => void runVideos("server")}>
            下载到服务器后上传
          </Button>
          <Button loading={syncingVideo === "direct"} disabled={!!syncingVideo} onClick={() => void runVideos("direct")}>
            Telegram 直传
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void loadHistory()}>刷新历史</Button>
        </div>
        <Alert
          style={{ marginTop: 8 }}
          type="info"
          showIcon
          message="视频专用同步会把所选笔记中的视频按当前顺序加入批次；服务器模式先下载视频再上传，直传模式把公网视频地址交给 Telegram 拉取。"
        />
      </Card>

      <Card
        title={
          <Space>
            <Title level={5} style={{ margin: 0 }}>同步历史</Title>
            <Tag>{total}</Tag>
          </Space>
        }
      >
        <Table
          rowKey="id"
          loading={loading}
          dataSource={rows}
          columns={columns}
          size="small"
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (p, ps) => {
              setPage(p);
              setPageSize(ps);
              void loadHistory(p, ps);
            },
          }}
        />
      </Card>

      <Drawer
        title={`批次 #${detail.batchId}${detail.batch ? ` · ${detail.batch.status} · 成功 ${detail.batch.success} / 失败 ${detail.batch.failed}` : ""}`}
        width={720}
        open={detail.open}
        onClose={() => setDetail((d) => ({ ...d, open: false }))}
      >
        <Table rowKey="id" dataSource={detail.items} columns={itemColumns} size="small" pagination={false} />
      </Drawer>
    </Space>
  );
}
