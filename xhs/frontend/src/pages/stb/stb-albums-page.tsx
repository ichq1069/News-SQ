import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Descriptions,
  Form,
  Image,
  Input,
  Modal,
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
import {
  AppstoreOutlined,
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";

import { stbDelete, stbErrorMessage, stbGet, stbPatch, stbPost, stbPut } from "../../lib/stb-api";
import { formatDateTime } from "../../lib/datetime";

const { Text } = Typography;
const PAGE_SIZE = 20;

type UserRef = { _id?: string; username?: string } | string;
type AlbumImage = { _id: string; name?: string; thumb?: string; url?: string };

type StbAlbum = {
  _id: string;
  name: string;
  permission: string;
  user?: UserRef;
  domainSlug?: string;
  allowTouristUpload?: boolean;
  imageCount?: number;
  cover?: string;
  coverImage?: AlbumImage | string;
  createdAt?: string | null;
};

const permissionColor: Record<string, string> = {
  public: "green",
  private: "red",
  restricted: "orange",
};

function refName(value?: UserRef): string {
  if (!value) return "-";
  if (typeof value === "string") return value;
  return value.username || "-";
}

function coverSrc(album: StbAlbum): string {
  if (album.coverImage && typeof album.coverImage === "object") {
    return album.coverImage.thumb || album.coverImage.url || "";
  }
  return album.cover || "";
}

export function StbAlbumsPage() {
  const [albums, setAlbums] = useState<StbAlbum[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [permission, setPermission] = useState<string | undefined>();
  const [editing, setEditing] = useState<StbAlbum | null>(null);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm();
  const [coverModal, setCoverModal] = useState<StbAlbum | null>(null);
  const [albumImages, setAlbumImages] = useState<AlbumImage[]>([]);
  const [userOptions, setUserOptions] = useState<{ label: string; value: string }[]>([]);
  const [accessRequests, setAccessRequests] = useState<Record<string, unknown>[]>([]);
  const [touristUploads, setTouristUploads] = useState<Record<string, unknown>[]>([]);
  const [duplicates, setDuplicates] = useState<Record<string, unknown>[]>([]);

  const load = useCallback(
    async (nextPage = page) => {
      setLoading(true);
      try {
        const data = await stbPost<{ albums: StbAlbum[]; total: number }>("/admin/albums", {
          page: nextPage,
          limit: PAGE_SIZE,
          name: keyword || undefined,
          permission,
        });
        setAlbums(data.albums || []);
        setTotal(data.total || 0);
        setPage(nextPage);
      } catch (error) {
        message.error(stbErrorMessage(error, "读取 STB 相册失败"));
      } finally {
        setLoading(false);
      }
    },
    [keyword, page, permission]
  );

  const loadSide = useCallback(async () => {
    try {
      const [access, tourist, dup] = await Promise.all([
        stbGet<{ requests: Record<string, unknown>[] }>("/admin/access-requests", { status: "pending" }),
        stbGet<{ images: Record<string, unknown>[] }>("/admin/tourist-uploads", { status: "pending" }),
        stbGet<{ requests: Record<string, unknown>[] }>("/admin/duplicate-uploads", { status: "pending" }),
      ]);
      setAccessRequests(access.requests || []);
      setTouristUploads(tourist.images || []);
      setDuplicates(dup.requests || []);
    } catch {
      // 侧栏数据加载失败时保持为空
    }
  }, []);

  useEffect(() => {
    void load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [permission]);

  useEffect(() => {
    void loadSide();
  }, [loadSide]);

  const searchUsers = async (value: string) => {
    try {
      const data = await stbPost<{ users: { label: string; value: string }[] }>("/admin/users/search", {
        username: value,
      });
      setUserOptions(data.users || []);
    } catch {
      setUserOptions([]);
    }
  };

  const openCreate = () => {
    form.resetFields();
    form.setFieldsValue({ permission: "private", allowTouristUpload: false });
    setUserOptions([]);
    setCreating(true);
  };

  const submitCreate = async () => {
    const values = await form.validateFields();
    try {
      await stbPost("/admin/albums/new", values);
      message.success("相册已创建");
      setCreating(false);
      void load(1);
    } catch (error) {
      message.error(stbErrorMessage(error, "创建相册失败"));
    }
  };

  const openEdit = (album: StbAlbum) => {
    setEditing(album);
    form.setFieldsValue({
      name: album.name,
      permission: album.permission,
      domainSlug: album.domainSlug || "",
      allowTouristUpload: Boolean(album.allowTouristUpload),
      accessPassword: "",
    });
  };

  const submitEdit = async () => {
    if (!editing) return;
    const values = await form.validateFields();
    try {
      await stbPut(`/admin/albums/${editing._id}`, values);
      message.success("相册已更新");
      setEditing(null);
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "更新相册失败"));
    }
  };

  const removeAlbum = async (album: StbAlbum) => {
    try {
      await stbDelete(`/admin/albums/${album._id}`);
      message.success("相册已删除");
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "删除相册失败"));
    }
  };

  const openCover = async (album: StbAlbum) => {
    setCoverModal(album);
    setAlbumImages([]);
    try {
      const data = await stbPost<{ images: AlbumImage[] }>("/admin/images", {
        albumId: album._id,
        page: 1,
        limit: 60,
      });
      setAlbumImages(data.images || []);
    } catch (error) {
      message.error(stbErrorMessage(error, "读取相册图片失败"));
    }
  };

  const setCover = async (image: AlbumImage) => {
    if (!coverModal) return;
    try {
      await stbPut(`/admin/albums/${coverModal._id}`, { coverImage: image._id });
      message.success("封面已设置");
      setCoverModal(null);
      void load(page);
    } catch (error) {
      message.error(stbErrorMessage(error, "设置封面失败"));
    }
  };

  const decideAccess = async (id: string, action: "approve" | "reject") => {
    try {
      await stbPatch(`/auth/access-requests/${id}`, { action });
      message.success("已处理访问申请");
      void loadSide();
    } catch (error) {
      message.error(stbErrorMessage(error, "处理访问申请失败"));
    }
  };

  const decideDuplicate = async (id: string, action: "join" | "ignore") => {
    try {
      await stbPost(`/admin/duplicate-uploads/${id}/decision`, { action });
      message.success("已处理重复上传");
      void loadSide();
    } catch (error) {
      message.error(stbErrorMessage(error, "处理重复上传失败"));
    }
  };

  const albumColumns: ColumnsType<StbAlbum> = [
    {
      title: "封面",
      width: 84,
      render: (_, row) => {
        const src = coverSrc(row);
        return src ? (
          <Image src={src} width={56} height={42} style={{ objectFit: "cover", borderRadius: 4 }} />
        ) : (
          <div style={{ width: 56, height: 42, background: "#f0f0f0", borderRadius: 4 }} />
        );
      },
    },
    {
      title: "相册",
      dataIndex: "name",
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {row.domainSlug ? `后缀：${row.domainSlug}` : "无自定义后缀"}
          </Text>
        </Space>
      ),
    },
    { title: "所有者", width: 140, render: (_, row) => refName(row.user) },
    {
      title: "权限",
      width: 110,
      render: (_, row) => <Tag color={permissionColor[row.permission] || "default"}>{row.permission}</Tag>,
    },
    { title: "图片数", width: 90, render: (_, row) => row.imageCount ?? 0 },
    {
      title: "游客上传",
      width: 100,
      render: (_, row) => (row.allowTouristUpload ? <Tag color="blue">开启</Tag> : "-"),
    },
    {
      title: "创建时间",
      width: 160,
      render: (_, row) => (row.createdAt ? formatDateTime(row.createdAt) : "-"),
    },
    {
      title: "操作",
      width: 290,
      render: (_, row) => (
        <Space wrap>
          <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)}>
            编辑
          </Button>
          <Button size="small" onClick={() => void openCover(row)}>
            封面
          </Button>
          <Button size="small" type="primary" ghost onClick={() => window.open(`/stb/album-manage/${row._id}`, "_blank")}>
            管理
          </Button>
          <Popconfirm title="删除相册？图片会移出相册但保留。" onConfirm={() => void removeAlbum(row)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const accessColumns: ColumnsType<Record<string, unknown>> = [
    { title: "申请用户", render: (_, row) => refName(row.user as UserRef) },
    { title: "相册", render: (_, row) => (row.album as { name?: string })?.name || "-" },
    { title: "状态", width: 100, render: (_, row) => <Tag>{String(row.status || "-")}</Tag> },
    { title: "申请时间", width: 160, render: (_, row) => (row.createdAt ? formatDateTime(String(row.createdAt)) : "-") },
    {
      title: "操作",
      width: 160,
      render: (_, row) => (
        <Space>
          <Button size="small" type="primary" onClick={() => void decideAccess(String(row._id), "approve")}>
            通过
          </Button>
          <Button size="small" danger onClick={() => void decideAccess(String(row._id), "reject")}>
            驳回
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <AppstoreOutlined />
          <span>STB 相册管理</span>
          <Text type="secondary" style={{ fontSize: 12 }}>
            共 {total} 个
          </Text>
        </Space>
      }
      extra={
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            新建相册
          </Button>
          <Button icon={<ReloadOutlined />} onClick={() => void load(page)} loading={loading}>
            刷新
          </Button>
        </Space>
      }
    >
      <Tabs
        items={[
          {
            key: "albums",
            label: `相册 (${total})`,
            children: (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                <Space wrap>
                  <Input.Search
                    allowClear
                    placeholder="按相册名搜索"
                    style={{ width: 240 }}
                    value={keyword}
                    onChange={(event) => setKeyword(event.target.value)}
                    onSearch={() => void load(1)}
                  />
                  <Select
                    allowClear
                    placeholder="权限"
                    style={{ width: 140 }}
                    value={permission}
                    options={[
                      { label: "公开", value: "public" },
                      { label: "私有", value: "private" },
                      { label: "受限", value: "restricted" },
                    ]}
                    onChange={(value) => setPermission(value)}
                  />
                </Space>
                <Table<StbAlbum>
                  rowKey="_id"
                  size="small"
                  loading={loading}
                  columns={albumColumns}
                  dataSource={albums}
                  pagination={{
                    current: page,
                    pageSize: PAGE_SIZE,
                    total,
                    showSizeChanger: false,
                    onChange: (next) => void load(next),
                  }}
                  scroll={{ x: 1100 }}
                />
              </Space>
            ),
          },
          {
            key: "access",
            label: `访问申请 (${accessRequests.length})`,
            children: (
              <Table
                rowKey="_id"
                size="small"
                dataSource={accessRequests}
                columns={accessColumns}
                pagination={false}
              />
            ),
          },
          {
            key: "tourist",
            label: `游客上传 (${touristUploads.length})`,
            children: (
              <Table
                rowKey="_id"
                size="small"
                dataSource={touristUploads}
                pagination={false}
                columns={[
                  {
                    title: "预览",
                    width: 90,
                    render: (_, row) => {
                      const src = String(row.thumb || row.url || "");
                      return src ? <Image src={src} width={56} height={42} style={{ objectFit: "cover" }} /> : "-";
                    },
                  },
                  { title: "名称", render: (_, row) => String(row.name || row.filename || "-") },
                  { title: "上传邮箱", render: (_, row) => String(row.uploaderEmail || "-") },
                  {
                    title: "相册",
                    render: (_, row) => (row.album as { name?: string })?.name || "-",
                  },
                  {
                    title: "状态",
                    width: 100,
                    render: (_, row) => <Tag color="orange">{String(row.status || "-")}</Tag>,
                  },
                ]}
              />
            ),
          },
          {
            key: "duplicate",
            label: `重复上传 (${duplicates.length})`,
            children: (
              <Table
                rowKey="_id"
                size="small"
                dataSource={duplicates}
                pagination={false}
                columns={[
                  {
                    title: "图片",
                    render: (_, row) => {
                      const image = row.image as { name?: string; thumb?: string; url?: string } | string;
                      if (!image) return "-";
                      if (typeof image === "string") return image;
                      return image.name || "-";
                    },
                  },
                  {
                    title: "目标相册",
                    render: (_, row) => (row.targetAlbum as { name?: string })?.name || "-",
                  },
                  {
                    title: "来源相册",
                    render: (_, row) => (row.sourceAlbum as { name?: string })?.name || "-",
                  },
                  {
                    title: "操作",
                    width: 180,
                    render: (_, row) => (
                      <Space>
                        <Button size="small" type="primary" onClick={() => void decideDuplicate(String(row._id), "join")}>
                          合并
                        </Button>
                        <Button size="small" onClick={() => void decideDuplicate(String(row._id), "ignore")}>
                          忽略
                        </Button>
                      </Space>
                    ),
                  },
                ]}
              />
            ),
          },
        ]}
      />

      <Modal
        open={creating || Boolean(editing)}
        title={editing ? "编辑相册" : "新建相册"}
        onCancel={() => {
          setCreating(false);
          setEditing(null);
        }}
        onOk={() => void (editing ? submitEdit() : submitCreate())}
        okText="保存"
        destroyOnClose
      >
        <Form form={form} layout="vertical">
          {!editing && (
            <Form.Item name="userId" label="所有者" rules={[{ required: true, message: "请选择所有者" }]}>
              <Select
                showSearch
                filterOption={false}
                placeholder="搜索 STB 用户"
                onSearch={(value) => void searchUsers(value)}
                options={userOptions}
              />
            </Form.Item>
          )}
          <Form.Item name="name" label="相册名称" rules={[{ required: true, message: "请输入相册名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="permission" label="权限" rules={[{ required: true }]}>
            <Select
              options={[
                { label: "公开", value: "public" },
                { label: "私有", value: "private" },
                { label: "受限（白名单）", value: "restricted" },
              ]}
            />
          </Form.Item>
          <Form.Item name="domainSlug" label="域名后缀（可选）">
            <Input placeholder="3-32 位小写字母 / 数字 / 连字符" />
          </Form.Item>
          <Form.Item name="allowTouristUpload" label="允许游客上传" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="accessPassword" label="访问密码（留空表示不修改）">
            <Input.Password placeholder="设置后访问相册需要密码" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={Boolean(coverModal)}
        title={`设置「${coverModal?.name || ""}」封面`}
        footer={null}
        width={720}
        onCancel={() => setCoverModal(null)}
      >
        {albumImages.length ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12 }}>
            {albumImages.map((image) => (
              <div
                key={image._id}
                onClick={() => void setCover(image)}
                style={{ cursor: "pointer", border: "1px solid #f0f0f0", borderRadius: 6, padding: 4 }}
              >
                <img
                  src={image.thumb || image.url}
                  alt={image.name || "cover"}
                  style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 4 }}
                />
                <Text ellipsis style={{ fontSize: 12 }}>
                  {image.name || "-"}
                </Text>
              </div>
            ))}
          </div>
        ) : (
          <Descriptions column={1}>
            <Descriptions.Item label="提示">该相册暂无图片，先上传图片后再设置封面。</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>
    </Card>
  );
}
