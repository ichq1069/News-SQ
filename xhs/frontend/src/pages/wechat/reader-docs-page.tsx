import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  Upload,
  message,
} from "antd";
import { DeleteOutlined, PlusOutlined, ReloadOutlined, UploadOutlined } from "@ant-design/icons";

import {
  createAdminReaderDoc,
  deleteAdminReaderDoc,
  fetchAdminReaderDocs,
  updateAdminReaderDoc,
  uploadAdminReaderPdf,
  type ReaderDocItem,
} from "../../lib/api";
import { RichTextEditor } from "../../components/wechat/rich-text-editor";

const { Text, Paragraph } = Typography;

const EMPTY_DRAFT: ReaderDocItem = {
  id: 0,
  kind: "article",
  title: "",
  summary: "",
  cover_url: "",
  category: "",
  content_html: "",
  file_url: "",
  file_name: "",
  file_size: 0,
  enabled: true,
  sort_order: 0,
};

function formatSize(bytes: number): string {
  const value = Number(bytes || 0);
  if (!value) return "-";
  if (value >= 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`;
  if (value >= 1024) return `${(value / 1024).toFixed(0)} KB`;
  return `${value} B`;
}

export function ReaderDocsPage() {
  const [items, setItems] = useState<ReaderDocItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [draft, setDraft] = useState<ReaderDocItem>(EMPTY_DRAFT);
  const [editing, setEditing] = useState<ReaderDocItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminReaderDocs();
      setItems(data.items || []);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载在线阅读内容失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const patch = (value: Partial<ReaderDocItem>) => setDraft((prev) => ({ ...prev, ...value }));

  const openCreate = () => {
    setEditing(null);
    setDraft({ ...EMPTY_DRAFT });
    setOpen(true);
  };

  const openEdit = (row: ReaderDocItem) => {
    setEditing(row);
    setDraft({ ...EMPTY_DRAFT, ...row });
    setOpen(true);
  };

  const uploadPdf = async (file: File) => {
    setUploading(true);
    try {
      const data = await uploadAdminReaderPdf(file);
      patch({ file_url: data.url, file_name: data.file_name, file_size: data.file_size, kind: "pdf" });
      message.success("PDF 已加密上传");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "PDF 上传失败");
    } finally {
      setUploading(false);
    }
  };

  const save = async () => {
    if (!draft.title.trim()) {
      message.warning("请填写标题");
      return;
    }
    if (draft.kind === "pdf" && !draft.file_url.trim()) {
      message.warning("请上传 PDF 或填写文件地址");
      return;
    }
    if (draft.kind === "article" && !draft.content_html.replace(/<[^>]*>/g, "").trim()) {
      message.warning("请填写文章内容");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        kind: draft.kind,
        title: draft.title.trim(),
        summary: draft.summary.trim(),
        cover_url: draft.cover_url.trim(),
        category: draft.category.trim(),
        content_html: draft.kind === "article" ? draft.content_html : "",
        file_url: draft.kind === "pdf" ? draft.file_url.trim() : "",
        file_name: draft.kind === "pdf" ? draft.file_name : "",
        file_size: draft.kind === "pdf" ? draft.file_size : 0,
        enabled: draft.enabled,
        sort_order: draft.sort_order,
      };
      if (editing) await updateAdminReaderDoc(editing.id, payload);
      else await createAdminReaderDoc(payload);
      message.success(editing ? "已保存" : "已创建");
      setOpen(false);
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (row: ReaderDocItem) => {
    try {
      await deleteAdminReaderDoc(row.id);
      message.success("已删除");
      await load();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "删除失败");
    }
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="App 专区在线阅读"
        description="管理 App 专区「在线阅读」独立页面与 DIY「在线阅读」组件读取的内容，支持 PDF 文档和图文文章。上传的 PDF 会自动使用 APP 设置里的密码加密存储，App 在线阅读时由后端在线解密；停用后不再对 App 展示。"
      />
      <Card
        title="阅读内容"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              新建内容
            </Button>
          </Space>
        }
      >
        <Table<ReaderDocItem>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={{ pageSize: 10, hideOnSinglePage: true }}
          columns={[
            {
              title: "类型",
              dataIndex: "kind",
              width: 90,
              render: (value: string) =>
                value === "pdf" ? <Tag color="red">PDF</Tag> : <Tag color="blue">图文</Tag>,
            },
            {
              title: "标题",
              dataIndex: "title",
              render: (value: string, row) => (
                <Space direction="vertical" size={0}>
                  <Text strong>{value}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.summary || row.category || "-"}
                  </Text>
                </Space>
              ),
            },
            {
              title: "文件 / 内容",
              key: "content",
              width: 180,
              render: (_, row) =>
                row.kind === "pdf" ? (
                  <Space direction="vertical" size={0}>
                    <Text style={{ fontSize: 12 }}>{row.file_name || "PDF 文件"}</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {formatSize(row.file_size)}
                    </Text>
                  </Space>
                ) : (
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {row.content_html.replace(/<[^>]*>/g, "").slice(0, 40) || "图文文章"}
                  </Text>
                ),
            },
            {
              title: "状态",
              dataIndex: "enabled",
              width: 90,
              render: (value: boolean) => (value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
            },
            {
              title: "排序",
              dataIndex: "sort_order",
              width: 80,
            },
            {
              title: "操作",
              key: "actions",
              width: 150,
              render: (_, row) => (
                <Space>
                  <Button size="small" onClick={() => openEdit(row)}>
                    编辑
                  </Button>
                  <Popconfirm title="删除这份阅读内容？" onConfirm={() => void remove(row)}>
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

      <Modal
        title={editing ? "编辑阅读内容" : "新建阅读内容"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => void save()}
        confirmLoading={saving}
        width={820}
        destroyOnHidden
        styles={{ body: { maxHeight: "72vh", overflowY: "auto", paddingRight: 8 } }}
      >
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap>
            <Select
              style={{ width: 150 }}
              value={draft.kind}
              onChange={(kind) => patch({ kind })}
              options={[
                { value: "article", label: "图文文章" },
                { value: "pdf", label: "PDF 文档" },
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
          </Space>
          <Input placeholder="标题" maxLength={128} value={draft.title} onChange={(event) => patch({ title: event.target.value })} />
          <Input.TextArea
            rows={2}
            maxLength={500}
            placeholder="简介（列表展示）"
            value={draft.summary}
            onChange={(event) => patch({ summary: event.target.value })}
          />
          <Space wrap>
            <Input
              style={{ width: 220 }}
              placeholder="分类（可选，如 教程 / 公告）"
              maxLength={64}
              value={draft.category}
              onChange={(event) => patch({ category: event.target.value })}
            />
            <Input
              style={{ width: 360 }}
              placeholder="封面图 URL（可选）"
              value={draft.cover_url}
              onChange={(event) => patch({ cover_url: event.target.value })}
            />
          </Space>
          {draft.kind === "pdf" ? (
            <Card size="small" title="PDF 文件">
              <Space direction="vertical" size={8} style={{ width: "100%" }}>
                <Space wrap>
                  <Upload
                    accept=".pdf"
                    showUploadList={false}
                    beforeUpload={(file) => {
                      void uploadPdf(file as File);
                      return false;
                    }}
                  >
                    <Button icon={<UploadOutlined />} loading={uploading}>
                      上传 PDF
                    </Button>
                  </Upload>
                  {draft.file_url ? (
                    <a href={draft.file_url} target="_blank" rel="noreferrer">
                      {draft.file_name || "查看已上传 PDF"}
                    </a>
                  ) : null}
                </Space>
                <Input
                  placeholder="也可以直接填写 PDF 文件 URL"
                  value={draft.file_url}
                  onChange={(event) => patch({ file_url: event.target.value })}
                />
                {draft.file_url ? (
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    大小：{formatSize(draft.file_size)}
                  </Text>
                ) : null}
              </Space>
            </Card>
          ) : (
            <div>
              <Paragraph type="secondary" style={{ marginBottom: 6, fontSize: 12 }}>
                文章内容（App 内以网页排版阅读）
              </Paragraph>
              <RichTextEditor
                value={draft.content_html}
                onChange={(html) => patch({ content_html: html })}
                height={360}
              />
            </div>
          )}
        </Space>
      </Modal>
    </Space>
  );
}
