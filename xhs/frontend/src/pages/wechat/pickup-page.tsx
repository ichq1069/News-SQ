import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  AutoComplete,
  Button,
  Card,
  DatePicker,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Spin,
  Switch,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import {
  DeleteOutlined,
  DownloadOutlined,
  PlusOutlined,
  QrcodeOutlined,
  ReloadOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import dayjs from "dayjs";

import {
  createAdminPickupItem,
  deleteAdminPickupItem,
  fetchAdminPickupItems,
  fetchAdminPickupShare,
  fetchAdminPickupUnlocks,
  updateAdminPickupItem,
  uploadAdminPickupFile,
  type PickupItem,
  type PickupShareInfo,
  type PickupUnlockRecord,
} from "../../lib/api";

const { Text } = Typography;

const EMPTY_DRAFT: PickupItem = {
  id: 0,
  title: "",
  description: "",
  cover_url: "",
  category: "",
  is_public: true,
  pickup_code: "",
  valid_hours: 0,
  expires_at: "",
  expired: false,
  methods: [],
  pickup_mode: "",
  delivery_type: "file",
  file_url: "",
  file_name: "",
  file_size: 0,
  link_url: "",
  extract_code: "",
  pickup_tip: "",
  ad_enabled: true,
  points_cost: 0,
  pay_enabled: false,
  price_fen: 0,
  free: false,
  enabled: true,
  sort_order: 0,
  unlock_count: 0,
};

const DELIVERY_LABELS: Record<string, string> = {
  file: "文件",
  link: "链接",
  code: "提取码",
};

const METHOD_LABELS: Record<string, string> = {
  ad: "看激励视频",
  points: "积分兑换",
  free: "免费取件",
  code: "取件码取件",
  admin: "后台发放",
};

function formatSize(bytes: number): string {
  const value = Number(bytes || 0);
  if (!value) return "-";
  if (value >= 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`;
  if (value >= 1024) return `${(value / 1024).toFixed(0)} KB`;
  return `${value} B`;
}

function formatTime(value?: string): string {
  return value ? String(value).replace("T", " ").slice(0, 16) : "-";
}

function isExpiredValue(value?: string): boolean {
  if (!value) return false;
  const parsed = dayjs(value);
  return parsed.isValid() && parsed.isBefore(dayjs());
}

function modeLabel(item: Pick<PickupItem, "is_public" | "ad_enabled" | "points_cost">): string {
  const ad = Boolean(item.ad_enabled);
  const cost = Number(item.points_cost || 0);
  if (item.is_public) {
    if (ad && cost > 0) return "公开取件 · 激励视频 / 积分";
    if (ad) return "直接激励视频取件";
    if (cost > 0) return "公开积分取件";
    return "公开免费取件";
  }
  if (ad && cost > 0) return "取件码 + 激励视频 / 积分";
  if (ad) return "取件码 + 激励视频取件";
  if (cost > 0) return "取件码 + 积分取件";
  return "取件码直接取件";
}

export function PickupPage() {
  const [items, setItems] = useState<PickupItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [draft, setDraft] = useState<PickupItem>(EMPTY_DRAFT);
  const [editing, setEditing] = useState<PickupItem | null>(null);
  const [unlockRecords, setUnlockRecords] = useState<PickupUnlockRecord[]>([]);
  const [unlockTotal, setUnlockTotal] = useState(0);
  const [unlockPage, setUnlockPage] = useState(1);
  const [unlockLoading, setUnlockLoading] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [shareLoading, setShareLoading] = useState(false);
  const [shareError, setShareError] = useState("");
  const [shareData, setShareData] = useState<PickupShareInfo | null>(null);

  const loadUnlocks = useCallback(async (page = unlockPage) => {
    setUnlockLoading(true);
    try {
      const data = await fetchAdminPickupUnlocks({ page, page_size: 10 });
      setUnlockRecords(data.items || []);
      setUnlockTotal(Number(data.total || 0));
      setUnlockPage(Number(data.page || page));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载取件记录失败");
    } finally {
      setUnlockLoading(false);
    }
  }, [unlockPage]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminPickupItems();
      setItems(data.items || []);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载取件内容失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    void loadUnlocks(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const categoryOptions = useMemo(() => {
    const names = Array.from(
      new Set(items.map((item) => (item.category || "").trim()).filter(Boolean))
    );
    return names.map((value) => ({ value }));
  }, [items]);

  const patch = (value: Partial<PickupItem>) => setDraft((prev) => ({ ...prev, ...value }));

  const openCreate = () => {
    setEditing(null);
    setDraft({ ...EMPTY_DRAFT });
    setOpen(true);
  };

  const openEdit = (row: PickupItem) => {
    setEditing(row);
    setDraft({ ...EMPTY_DRAFT, ...row });
    setOpen(true);
  };

  const uploadFile = async (file: File) => {
    setUploading(true);
    try {
      const data = await uploadAdminPickupFile(file);
      patch({ file_url: data.url, file_name: data.file_name, file_size: data.file_size, delivery_type: "file" });
      message.success("文件已上传");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "文件上传失败");
    } finally {
      setUploading(false);
    }
  };

  const save = async () => {
    if (!draft.title.trim()) {
      message.warning("请填写取件标题");
      return;
    }
    if (!draft.is_public && !draft.pickup_code.trim()) {
      message.warning("私下取件请填写取件码");
      return;
    }
    if (draft.delivery_type === "file" && !draft.file_url.trim()) {
      message.warning("请上传取件文件或填写文件地址");
      return;
    }
    if (draft.delivery_type === "link" && !draft.link_url.trim()) {
      message.warning("请填写取件链接");
      return;
    }
    if (draft.delivery_type === "code" && !draft.extract_code.trim()) {
      message.warning("请填写提取码或取件内容");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        title: draft.title.trim(),
        description: draft.description.trim(),
        cover_url: draft.cover_url.trim(),
        category: draft.category.trim(),
        is_public: draft.is_public,
        pickup_code: draft.is_public ? "" : draft.pickup_code.trim(),
        valid_hours: Number(draft.valid_hours || 0),
        expires_at: draft.expires_at || "",
        delivery_type: draft.delivery_type,
        file_url: draft.file_url.trim(),
        file_name: draft.file_name,
        file_size: draft.file_size,
        link_url: draft.link_url.trim(),
        extract_code: draft.extract_code.trim(),
        pickup_tip: draft.pickup_tip.trim(),
        ad_enabled: draft.ad_enabled,
        points_cost: draft.points_cost,
        pay_enabled: draft.pay_enabled,
        price_fen: draft.price_fen,
        enabled: draft.enabled,
        sort_order: draft.sort_order,
      };
      if (editing) await updateAdminPickupItem(editing.id, payload);
      else await createAdminPickupItem(payload);
      message.success(editing ? "已保存" : "已创建");
      setOpen(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (row: PickupItem) => {
    try {
      await deleteAdminPickupItem(row.id);
      message.success("已删除");
      await load();
      await loadUnlocks(1);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "删除失败");
    }
  };

  const openShare = async (row: PickupItem) => {
    setShareOpen(true);
    setShareData(null);
    setShareError("");
    setShareLoading(true);
    try {
      const data = await fetchAdminPickupShare(row.id);
      setShareData(data);
    } catch (error) {
      setShareError(error instanceof Error && error.message ? error.message : "生成小程序直达信息失败");
    } finally {
      setShareLoading(false);
    }
  };

  const copyShareText = async (value?: string) => {
    const text = String(value || "").trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      message.success("已复制");
    } catch {
      message.error("复制失败，请手动选择复制");
    }
  };

  const downloadShareQr = async () => {
    const path = shareData?.qr_path;
    if (!path) return;
    try {
      const response = await fetch(path, { credentials: "include" });
      if (!response.ok) throw new Error("小程序码下载失败");
      const blob = await response.blob();
      const ext = blob.type.includes("png") ? "png" : blob.type.includes("jpeg") ? "jpg" : "img";
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `pickup-${shareData?.item_id || "item"}-qrcode.${ext}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      message.error(error instanceof Error && error.message ? error.message : "小程序码下载失败");
    }
  };

  const expiresPickerValue =
    draft.expires_at && dayjs(draft.expires_at).isValid() ? dayjs(draft.expires_at) : null;

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="小程序在线取件管理"
        description="支持公开取件与私下取件：公开取件可直接激励视频、积分或免费取件；私下取件需先输入取件码，再按配置进行激励视频、积分取件，或取件码直接取件。支持取件分类、解锁后有效时长和限时截止；付费字段已预留，暂未接入微信支付。"
      />
      <Card
        title="取件内容"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              新建取件
            </Button>
          </Space>
        }
      >
        <Table<PickupItem>
          rowKey="id"
          loading={loading}
          dataSource={items}
          scroll={{ x: 1120 }}
          pagination={{ pageSize: 10, hideOnSinglePage: true }}
          columns={[
            {
              title: "标题",
              dataIndex: "title",
              width: 220,
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Space size={6} wrap>
                    <Text strong>{value}</Text>
                    {row.category ? <Tag color="purple">{row.category}</Tag> : null}
                  </Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.description || "-"}
                  </Text>
                </Space>
              ),
            },
            {
              title: "交付内容",
              key: "delivery",
              width: 180,
              render: (_, row) => (
                <Space direction="vertical" size={0}>
                  <Tag color="blue">{DELIVERY_LABELS[row.delivery_type] || row.delivery_type}</Tag>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.delivery_type === "file"
                      ? `${row.file_name || "文件"} · ${formatSize(row.file_size)}`
                      : row.delivery_type === "link"
                        ? row.link_url.slice(0, 28)
                        : row.extract_code.slice(0, 24)}
                  </Text>
                </Space>
              ),
            },
            {
              title: "取件策略",
              key: "methods",
              width: 260,
              render: (_, row) => (
                <Space direction="vertical" size={4}>
                  <Space wrap size={4}>
                    {row.is_public ? <Tag color="blue">公开</Tag> : <Tag color="orange">取件码</Tag>}
                    {row.ad_enabled ? <Tag color="green">看视频</Tag> : null}
                    {row.points_cost > 0 ? <Tag color="gold">{row.points_cost} 积分</Tag> : null}
                    {!row.is_public && !row.ad_enabled && row.points_cost <= 0 ? (
                      <Tag color="cyan">取件码直接取件</Tag>
                    ) : null}
                    {row.is_public && !row.ad_enabled && row.points_cost <= 0 ? (
                      <Tag color="cyan">免费</Tag>
                    ) : null}
                    {row.pay_enabled ? <Tag>付费预留</Tag> : null}
                  </Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {modeLabel(row)}
                  </Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.valid_hours > 0 ? `取件后 ${row.valid_hours} 小时内有效` : "永久有效"}
                    {row.expires_at ? ` · 限时至 ${formatTime(row.expires_at)}` : ""}
                  </Text>
                  {row.expired || isExpiredValue(row.expires_at) ? <Tag color="red">已过期</Tag> : null}
                </Space>
              ),
            },
            {
              title: "已取件",
              dataIndex: "unlock_count",
              width: 80,
            },
            {
              title: "状态",
              dataIndex: "enabled",
              width: 80,
              render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
            },
            {
              title: "操作",
              key: "actions",
              width: 240,
              render: (_, row) => (
                <Space wrap>
                  <Button size="small" icon={<QrcodeOutlined />} onClick={() => void openShare(row)}>
                    直达
                  </Button>
                  <Button size="small" onClick={() => openEdit(row)}>
                    编辑
                  </Button>
                  <Popconfirm title="删除该取件内容？" onConfirm={() => void remove(row)}>
                    <Button size="small" danger>
                      删除
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Card
        title="取件记录"
        extra={
          <Button size="small" icon={<ReloadOutlined />} onClick={() => void loadUnlocks(unlockPage)}>
            刷新
          </Button>
        }
      >
        <Table<PickupUnlockRecord>
          rowKey="id"
          size="small"
          loading={unlockLoading}
          dataSource={unlockRecords}
          pagination={{
            current: unlockPage,
            pageSize: 10,
            total: unlockTotal,
            onChange: (page) => void loadUnlocks(page),
            hideOnSinglePage: true,
          }}
          columns={[
            { title: "时间", dataIndex: "created_at", width: 150, render: (value: string) => formatTime(value) },
            { title: "取件内容", dataIndex: "item_title" },
            {
              title: "用户",
              key: "user",
              render: (_, row) => (
                <Text>
                  {row.nickname || "未设置昵称"} {row.uid ? `(${row.uid})` : ""}
                </Text>
              ),
            },
            {
              title: "方式",
              dataIndex: "method",
              width: 110,
              render: (value: string) => METHOD_LABELS[value] || value,
            },
            {
              title: "有效期至",
              key: "expires",
              width: 160,
              render: (_, row) =>
                row.expired || isExpiredValue(row.expires_at) ? (
                  <Tag color="red">已过期</Tag>
                ) : row.expires_at ? (
                  formatTime(row.expires_at)
                ) : (
                  "永久"
                ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editing ? "编辑取件内容" : "新建取件内容"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => void save()}
        confirmLoading={saving}
        width={860}
        destroyOnHidden
        styles={{ body: { maxHeight: "72vh", overflowY: "auto", paddingRight: 8 } }}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap>
            <Select
              style={{ width: 150 }}
              value={draft.delivery_type}
              onChange={(delivery_type) => patch({ delivery_type })}
              options={[
                { value: "file", label: "文件" },
                { value: "link", label: "链接" },
                { value: "code", label: "提取码 / 内容" },
              ]}
            />
            <Switch checked={draft.enabled} onChange={(enabled) => patch({ enabled })} checkedChildren="启用" unCheckedChildren="停用" />
            <InputNumber
              addonBefore="排序"
              min={-1000}
              max={1000}
              value={draft.sort_order}
              onChange={(value) => patch({ sort_order: Number(value ?? 0) })}
            />
            <AutoComplete
              style={{ width: 200 }}
              placeholder="分类（如：教程 / 素材）"
              value={draft.category}
              onChange={(category) => patch({ category })}
              options={categoryOptions}
              allowClear
            />
          </Space>
          <Input placeholder="标题" maxLength={128} value={draft.title} onChange={(event) => patch({ title: event.target.value })} />
          <Input.TextArea
            rows={3}
            maxLength={2000}
            placeholder="说明（取件前展示）"
            value={draft.description}
            onChange={(event) => patch({ description: event.target.value })}
          />
          <Input
            placeholder="封面图 URL（可选）"
            value={draft.cover_url}
            onChange={(event) => patch({ cover_url: event.target.value })}
          />

          <Card size="small" title="取件策略">
            <Space direction="vertical" size={12} style={{ width: "100%" }}>
              <Space wrap size={16}>
                <Space size={6}>
                  <Switch
                    checked={draft.is_public}
                    checkedChildren="公开取件"
                    unCheckedChildren="私下取件"
                    onChange={(is_public) => patch({ is_public })}
                  />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {draft.is_public
                      ? "公开取件：列表直接展示取件内容，可直接观看视频、积分或免费取件"
                      : "私下取件：需先输入正确取件码，再按下方配置取件"}
                  </Text>
                </Space>
              </Space>
              {!draft.is_public ? (
                <Input
                  addonBefore="取件码"
                  placeholder="必填，用户凭此码进入取件"
                  maxLength={64}
                  autoComplete="off"
                  value={draft.pickup_code}
                  onChange={(event) => patch({ pickup_code: event.target.value })}
                />
              ) : null}
              <Space wrap size={16}>
                <Space size={6}>
                  <Switch checked={draft.ad_enabled} onChange={(ad_enabled) => patch({ ad_enabled })} />
                  <Text>观看激励视频</Text>
                </Space>
                <Space size={6}>
                  <Text>积分兑换</Text>
                  <InputNumber
                    min={0}
                    max={1000000}
                    value={draft.points_cost}
                    onChange={(value) => patch({ points_cost: Number(value ?? 0) })}
                  />
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    0 表示关闭
                  </Text>
                </Space>
              </Space>
              <Text type="secondary" style={{ fontSize: 12 }}>
                当前模式：{modeLabel(draft)}。{!draft.is_public && !draft.ad_enabled && Number(draft.points_cost || 0) <= 0 ? "取件码验证通过后直接解锁，无需看视频或扣积分。" : ""}付费取件字段已预留，暂未开放。
              </Text>
              <Space wrap size={16}>
                <InputNumber
                  addonBefore="取件有效期（小时）"
                  min={0}
                  max={87600}
                  value={draft.valid_hours}
                  onChange={(value) => patch({ valid_hours: Number(value ?? 0) })}
                />
                <DatePicker
                  showTime
                  format="YYYY-MM-DD HH:mm"
                  style={{ width: 230 }}
                  placeholder="限时取件截止（留空长期有效）"
                  value={expiresPickerValue}
                  onChange={(value) =>
                    patch({ expires_at: value ? value.format("YYYY-MM-DDTHH:mm:ss") : "" })
                  }
                />
              </Space>
              <Text type="secondary" style={{ fontSize: 12 }}>
                取件有效期 0 表示解锁后永久有效；超时后需重新取件。限时截止后该内容将从列表隐藏且无法取件。
              </Text>
            </Space>
          </Card>

          {draft.delivery_type === "file" ? (
            <Card size="small" title="取件文件">
              <Space direction="vertical" size={8} style={{ width: "100%" }}>
                <Space wrap>
                  <Upload
                    accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.zip,.rar,.7z,.epub"
                    showUploadList={false}
                    beforeUpload={(file) => {
                      void uploadFile(file as File);
                      return false;
                    }}
                  >
                    <Button icon={<UploadOutlined />} loading={uploading}>
                      上传文件
                    </Button>
                  </Upload>
                  {draft.file_url ? (
                    <a href={draft.file_url} target="_blank" rel="noreferrer">
                      {draft.file_name || "已上传文件"}（{formatSize(draft.file_size)}）
                    </a>
                  ) : null}
                </Space>
                <Input
                  placeholder="也可以直接填写文件地址 https://..."
                  value={draft.file_url}
                  onChange={(event) => patch({ file_url: event.target.value })}
                />
                <Input
                  placeholder="文件名（可选）"
                  value={draft.file_name}
                  onChange={(event) => patch({ file_name: event.target.value })}
                />
              </Space>
            </Card>
          ) : (
            <Space direction="vertical" size={8} style={{ width: "100%" }}>
              <Input
                placeholder={draft.delivery_type === "link" ? "取件链接（必填）" : "取件链接（可选）"}
                value={draft.link_url}
                onChange={(event) => patch({ link_url: event.target.value })}
              />
              <Input.TextArea
                rows={2}
                placeholder={draft.delivery_type === "code" ? "提取码 / 取件内容（必填）" : "提取码（可选）"}
                value={draft.extract_code}
                onChange={(event) => patch({ extract_code: event.target.value })}
              />
            </Space>
          )}
          <Input.TextArea
            rows={2}
            maxLength={500}
            placeholder="取件后提示（可选，如解压密码、使用说明）"
            value={draft.pickup_tip}
            onChange={(event) => patch({ pickup_tip: event.target.value })}
          />
        </Space>
      </Modal>

      <Modal
        title="小程序直达"
        open={shareOpen}
        onCancel={() => setShareOpen(false)}
        footer={<Button onClick={() => setShareOpen(false)}>关闭</Button>}
        width={720}
        destroyOnHidden
      >
        {shareLoading ? (
          <div style={{ display: "flex", justifyContent: "center", padding: "48px 0" }}>
            <Spin />
          </div>
        ) : shareError ? (
          <Alert type="error" showIcon message="生成失败" description={shareError} />
        ) : shareData ? (
          <Space direction="vertical" size={14} style={{ width: "100%" }}>
            <Text>
              取件内容：<Text strong>{shareData.title}</Text>
            </Text>
            {shareData.expired ? (
              <Alert type="warning" showIcon message="该取件内容已过期，扫码或打开后可能无法取件" />
            ) : null}
            {!shareData.enabled ? (
              <Alert type="warning" showIcon message="该取件内容已停用" />
            ) : null}
            <div style={{ display: "flex", gap: 20, flexWrap: "wrap", alignItems: "flex-start" }}>
              <div style={{ textAlign: "center" }}>
                <img
                  src={shareData.qr_path || shareData.qr_url}
                  alt="小程序码"
                  style={{
                    width: 200,
                    height: 200,
                    objectFit: "contain",
                    border: "1px solid #f0f0f0",
                    borderRadius: 8,
                    background: "#fff",
                  }}
                />
                <div style={{ marginTop: 8 }}>
                  <Button size="small" icon={<DownloadOutlined />} onClick={() => void downloadShareQr()}>
                    下载小程序码
                  </Button>
                </div>
              </div>
              <Space direction="vertical" size={12} style={{ flex: 1, minWidth: 300 }}>
                <Text type="secondary">微信扫码可直接打开该取件详情页</Text>
                <div>
                  <Text type="secondary">小程序链接（URL Link）</Text>
                  <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                    <Input readOnly value={shareData.url_link || "暂未生成"} />
                    <Button disabled={!shareData.url_link} onClick={() => void copyShareText(shareData.url_link)}>
                      复制
                    </Button>
                  </div>
                  {!shareData.url_link ? (
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {shareData.url_link_error || "小程序链接生成失败"}
                    </Text>
                  ) : null}
                </div>
                <div>
                  <Text type="secondary">页面路径</Text>
                  <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                    <Input readOnly value={shareData.path} />
                    <Button onClick={() => void copyShareText(shareData.path)}>复制</Button>
                  </div>
                </div>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  小程序码 scene：{shareData.scene}；打开后自动进入该取件详情。需使用已发布的小程序版本。
                </Text>
              </Space>
            </div>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
