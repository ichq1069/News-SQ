import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Form,
  Image,
  Input,
  Modal,
  Popconfirm,
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { DeleteOutlined, EditOutlined, PictureOutlined, ReloadOutlined, StarOutlined } from "@ant-design/icons";

import {
  deleteQtbStbAlbum,
  fetchQtbStbAlbumImages,
  fetchQtbStbOverview,
  queryQtbStbAlbums,
  updateQtbStbAlbum,
} from "../../lib/api";
import type { QtbStbAlbum, QtbStbAlbumUpdate, QtbStbImage, QtbStbOverview } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";

const { Text, Paragraph } = Typography;

const PERMISSION_LABEL: Record<string, string> = {
  public: "公开",
  private: "私密",
  restricted: "受限",
};

const PERMISSION_COLOR: Record<string, string> = {
  public: "green",
  private: "default",
  restricted: "orange",
};

const PAGE_SIZE = 12;

function formatBytes(value: number): string {
  if (!value || value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let idx = 0;
  while (size >= 1024 && idx < units.length - 1) {
    size /= 1024;
    idx += 1;
  }
  return `${size.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

const formatTime = (value?: string | null) => (value ? formatDateTime(value) : "-");

export function StbFusionPage() {
  const [overview, setOverview] = useState<QtbStbOverview | null>(null);
  const [overviewError, setOverviewError] = useState("");

  const [albums, setAlbums] = useState<QtbStbAlbum[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [permission, setPermission] = useState("");
  const [loading, setLoading] = useState(false);

  const [activeAlbum, setActiveAlbum] = useState<QtbStbAlbum | null>(null);
  const [images, setImages] = useState<QtbStbImage[]>([]);
  const [imageTotal, setImageTotal] = useState(0);
  const [imagePage, setImagePage] = useState(1);
  const [imageLoading, setImageLoading] = useState(false);

  const [editForm] = Form.useForm<QtbStbAlbumUpdate>();
  const [editingAlbum, setEditingAlbum] = useState<QtbStbAlbum | null>(null);
  const [saving, setSaving] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const data = await fetchQtbStbOverview();
      setOverview(data);
      setOverviewError("");
    } catch {
      setOverviewError("读取融合总览失败，请确认 STB MongoDB 可达且当前账号为管理员");
    }
  }, []);

  const loadAlbums = useCallback(
    async (nextPage = page, nextKeyword = keyword, nextPermission = permission) => {
      setLoading(true);
      try {
        const data = await queryQtbStbAlbums({
          page: nextPage,
          page_size: PAGE_SIZE,
          keyword: nextKeyword || undefined,
          permission: nextPermission || undefined,
        });
        setAlbums(data.items || []);
        setTotal(data.total || 0);
        setPage(nextPage);
      } catch {
        message.error("读取相册列表失败");
      } finally {
        setLoading(false);
      }
    },
    [page, keyword, permission]
  );

  useEffect(() => {
    void loadOverview();
    void loadAlbums(1, "", "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openAlbum = useCallback(async (album: QtbStbAlbum, nextPage = 1) => {
    setActiveAlbum(album);
    setImagePage(nextPage);
    setImageLoading(true);
    try {
      const data = await fetchQtbStbAlbumImages(album._id, { page: nextPage, page_size: 24 });
      setImages(data.items || []);
      setImageTotal(data.total || 0);
    } catch {
      message.error("读取相册图片失败");
      setImages([]);
      setImageTotal(0);
    } finally {
      setImageLoading(false);
    }
  }, []);

  const openEdit = useCallback((album: QtbStbAlbum) => {
    setEditingAlbum(album);
    editForm.setFieldsValue({
      name: album.name,
      permission: album.permission || "public",
      domainSlug: album.domainSlug || "",
      allowTouristUpload: Boolean(album.allowTouristUpload),
    });
  }, [editForm]);

  const submitEdit = useCallback(async () => {
    if (!editingAlbum) return;
    let values: QtbStbAlbumUpdate;
    try {
      values = await editForm.validateFields();
    } catch {
      return;
    }
    setSaving(true);
    try {
      const result = await updateQtbStbAlbum(editingAlbum._id, values);
      message.success(result.message || "相册更新成功");
      setEditingAlbum(null);
      setActiveAlbum((current) =>
        current && current._id === result.album._id ? { ...current, ...result.album } : current
      );
      await loadAlbums(page, keyword, permission);
    } catch (error: any) {
      message.error(error?.response?.data?.detail || "相册更新失败");
    } finally {
      setSaving(false);
    }
  }, [editForm, editingAlbum, loadAlbums, page, keyword, permission]);

  const removeAlbum = useCallback(
    async (album: QtbStbAlbum) => {
      try {
        await deleteQtbStbAlbum(album._id);
        message.success("相册删除成功");
        if (activeAlbum?._id === album._id) {
          setActiveAlbum(null);
          setImages([]);
          setImageTotal(0);
        }
        await loadAlbums(page, keyword, permission);
      } catch (error: any) {
        message.error(error?.response?.data?.detail || "相册删除失败");
      }
    },
    [activeAlbum, loadAlbums, page, keyword, permission]
  );

  const setCover = useCallback(
    async (img: QtbStbImage) => {
      if (!activeAlbum) return;
      try {
        await updateQtbStbAlbum(activeAlbum._id, { coverImage: img._id });
        message.success("已设为相册封面");
        await loadAlbums(page, keyword, permission);
      } catch (error: any) {
        message.error(error?.response?.data?.detail || "设置封面失败");
      }
    },
    [activeAlbum, loadAlbums, page, keyword, permission]
  );

  const columns: ColumnsType<QtbStbAlbum> = [
    {
      title: "相册",
      dataIndex: "name",
      render: (_value, record) => (
        <Space align="start">
          {record.cover ? (
            <Image
              src={record.cover}
              width={44}
              height={44}
              style={{ objectFit: "cover", borderRadius: 6 }}
              preview={false}
            />
          ) : (
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 6,
                display: "grid",
                placeItems: "center",
                background: "rgba(127,127,127,0.12)",
              }}
            >
              <PictureOutlined />
            </div>
          )}
          <div>
            <Text strong>{record.name || "(未命名相册)"}</Text>
            <div>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {record.domainSlug ? `/${record.domainSlug}` : "未配置后缀"}
              </Text>
            </div>
          </div>
        </Space>
      ),
    },
    {
      title: "权限",
      dataIndex: "permission",
      width: 90,
      render: (value: string) => (
        <Tag color={PERMISSION_COLOR[value] || "default"}>{PERMISSION_LABEL[value] || value}</Tag>
      ),
    },
    { title: "拥有者", dataIndex: "owner", width: 130, render: (v: string) => v || "-" },
    { title: "图片", dataIndex: "imageCount", width: 80, sorter: false },
    { title: "浏览", dataIndex: "viewCount", width: 80 },
    { title: "关注", dataIndex: "followerCount", width: 80 },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 170,
      render: (value: string | null) => formatTime(value),
    },
    {
      title: "操作",
      width: 150,
      render: (_value, record) => (
        <Space onClick={(event) => event.stopPropagation()}>
          <Button size="small" type="link" icon={<EditOutlined />} onClick={() => openEdit(record)}>
            编辑
          </Button>
          <Popconfirm
            title="删除该相册？"
            description="相册内图片会变为未归档，不会删除图片。"
            okText="删除"
            cancelText="取消"
            onConfirm={() => void removeAlbum(record)}
          >
            <Button size="small" type="link" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const modeColor = overview?.mode === "primary" ? "green" : overview?.mode === "shadow" ? "blue" : "default";

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {overviewError && <Alert type="error" showIcon message={overviewError} />}

      <Card
        title={
          <Space>
            <PictureOutlined />
            <span>STB 融合视图</span>
            <Tag color={modeColor}>{overview ? `QTB 模式：${overview.mode}` : "加载中"}</Tag>
          </Space>
        }
        extra={
          <Space>
            <Text type="secondary" style={{ fontSize: 12 }}>
              单一程序内直读 STB 相册域（Mongo）
            </Text>
            <ReloadOutlined
              style={{ cursor: "pointer" }}
              onClick={() => {
                void loadOverview();
                void loadAlbums(page, keyword, permission);
              }}
            />
          </Space>
        }
      >
        <Row gutter={16}>
          <Col xs={12} md={6}>
            <Statistic title="相册总数" value={overview?.counts.albums ?? 0} suffix="个" />
          </Col>
          <Col xs={12} md={6}>
            <Statistic title="公开相册" value={overview?.counts.publicAlbums ?? 0} suffix="个" />
          </Col>
          <Col xs={12} md={6}>
            <Statistic title="图片总数" value={overview?.counts.images ?? 0} suffix="张" />
          </Col>
          <Col xs={12} md={6}>
            <Statistic title="占用空间" value={formatBytes(overview?.storageBytes ?? 0)} />
          </Col>
        </Row>

        <Descriptions size="small" column={2} style={{ marginTop: 16 }}>
          <Descriptions.Item label="用户总数">{overview?.counts.users ?? 0}</Descriptions.Item>
          <Descriptions.Item label="Mongo 连接">
            {overview ? (overview.mongoReachable ? <Tag color="green">可达</Tag> : <Tag color="red">不可达</Tag>) : "-"}
          </Descriptions.Item>
          <Descriptions.Item label="STB 站点">{overview?.site.url || "-"}</Descriptions.Item>
          <Descriptions.Item label="相册主域名">{overview?.site.albumDomain || "-"}</Descriptions.Item>
        </Descriptions>
      </Card>

      <Card
        title="相册与图片（融合数据）"
        extra={
          <Space wrap>
            <Segmented
              value={permission}
              onChange={(value) => {
                const next = String(value);
                setPermission(next);
                void loadAlbums(1, keyword, next);
              }}
              options={[
                { label: "全部", value: "" },
                { label: "公开", value: "public" },
                { label: "私密", value: "private" },
                { label: "受限", value: "restricted" },
              ]}
            />
            <Input.Search
              allowClear
              placeholder="搜索相册名或拥有者"
              style={{ width: 220 }}
              onSearch={(value) => {
                setKeyword(value.trim());
                void loadAlbums(1, value.trim(), permission);
              }}
            />
          </Space>
        }
      >
        <Table<QtbStbAlbum>
          rowKey="_id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={albums}
          locale={{ emptyText: <Empty description="暂无相册" /> }}
          onRow={(record) => ({
            onClick: () => void openAlbum(record, 1),
            style: { cursor: "pointer" },
          })}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total,
            showSizeChanger: false,
            onChange: (nextPage) => void loadAlbums(nextPage, keyword, permission),
            showTotal: (count) => `共 ${count} 个相册`,
          }}
        />
      </Card>

      <Modal
        open={Boolean(activeAlbum)}
        title={activeAlbum ? `相册：${activeAlbum.name || "(未命名)"}` : "相册图片"}
        footer={null}
        width={880}
        onCancel={() => {
          setActiveAlbum(null);
          setImages([]);
          setImageTotal(0);
        }}
      >
        {activeAlbum && (
          <Paragraph type="secondary" style={{ marginBottom: 12 }}>
            图片 {imageTotal} 张 · 权限{" "}
            {PERMISSION_LABEL[activeAlbum.permission] || activeAlbum.permission || "-"}
            {activeAlbum.owner ? ` · 拥有者 ${activeAlbum.owner}` : ""}
          </Paragraph>
        )}
        {imageLoading ? (
          <Empty description="加载中" />
        ) : images.length === 0 ? (
          <Empty description="该相册暂无图片" />
        ) : (
          <>
            <Image.PreviewGroup>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))",
                  gap: 8,
                }}
              >
                {images.map((img) => (
                  <div key={img._id} style={{ position: "relative" }}>
                    <Image
                      src={img.thumb || img.url}
                      style={{ width: "100%", height: 120, objectFit: "cover", borderRadius: 6 }}
                      fallback="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMjAiIGhlaWdodD0iMTIwIj48cmVjdCB3aWR0aD0iMTIwIiBoZWlnaHQ9IjEyMCIgZmlsbD0iI2VlZSIvPjwvc3ZnPg=="
                    />
                    <Button
                      size="small"
                      type="text"
                      icon={<StarOutlined />}
                      style={{ width: "100%", marginTop: 2 }}
                      onClick={() => void setCover(img)}
                    >
                      设为封面
                    </Button>
                  </div>
                ))}
              </div>
            </Image.PreviewGroup>
            {imageTotal > 24 && (
              <div style={{ marginTop: 12, textAlign: "right" }}>
                <Space>
                  <Text type="secondary">
                    第 {imagePage} 页 / 共 {Math.max(1, Math.ceil(imageTotal / 24))} 页
                  </Text>
                </Space>
              </div>
            )}
          </>
        )}
      </Modal>

      <Modal
        open={Boolean(editingAlbum)}
        title={editingAlbum ? `编辑相册：${editingAlbum.name || "(未命名)"}` : "编辑相册"}
        okText="保存"
        cancelText="取消"
        confirmLoading={saving}
        onOk={() => void submitEdit()}
        onCancel={() => setEditingAlbum(null)}
        destroyOnClose
      >
        <Form form={editForm} layout="vertical" preserve={false}>
          <Form.Item
            label="相册名称"
            name="name"
            rules={[{ required: true, message: "请输入相册名称" }]}
          >
            <Input maxLength={80} placeholder="相册名称" />
          </Form.Item>
          <Form.Item label="访问权限" name="permission" rules={[{ required: true }]}>
            <Select
              options={[
                { label: "公开", value: "public" },
                { label: "私密", value: "private" },
                { label: "受限", value: "restricted" },
              ]}
            />
          </Form.Item>
          <Form.Item
            label="相册后缀"
            name="domainSlug"
            extra="用于域名访问路径，仅支持字母、数字、下划线和短横线；留空则不启用"
          >
            <Input maxLength={64} placeholder="例如 my-album" />
          </Form.Item>
          <Form.Item label="允许游客上传" name="allowTouristUpload" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
