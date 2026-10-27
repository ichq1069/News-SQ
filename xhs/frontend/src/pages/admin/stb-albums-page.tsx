import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Form,
  Image,
  Input,
  Modal,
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
import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import axios from "axios";

import { thumbMediaUrl, thumbWidth } from "../../lib/media";

import {
  createStbAlbum,
  decideStbDuplicate,
  fetchStbDuplicateUploads,
  fetchStbSiteConfig,
  fetchStbTouristUploads,
  queryStbAlbums,
  reviewStbTouristUpload,
  searchStbUsers,
  updateStbAlbum,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  StbAlbum,
  StbDuplicateRow,
  StbTouristUpload,
} from "../../lib/api";

const { Text } = Typography;

const PERMISSION_OPTIONS = [
  { value: "public", label: "公开" },
  { value: "private", label: "私密" },
  { value: "restricted", label: "受限" },
];

const permissionLabel = (value: string) =>
  PERMISSION_OPTIONS.find((item) => item.value === value)?.label ?? value;

const formatTime = (value?: string) => (value ? formatDateTime(value) : "-");

function errorText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
    const error = caught.response?.data?.error;
    if (typeof error === "string" && error) return error;
  }
  return "请求失败，请稍后重试";
}

type AlbumForm = {
  userId?: string;
  name: string;
  permission: string;
  domainSlug?: string;
  allowTouristUpload?: boolean;
};

export function StbAlbumsPage() {
  const [activeTab, setActiveTab] = useState("albums");
  const [siteUrl, setSiteUrl] = useState("");
  const [albumDomain, setAlbumDomain] = useState("");

  const [albums, setAlbums] = useState<StbAlbum[]>([]);
  const [albumTotal, setAlbumTotal] = useState(0);
  const [albumPage, setAlbumPage] = useState(1);
  const [albumLimit, setAlbumLimit] = useState(20);
  const [albumLoading, setAlbumLoading] = useState(false);
  const [filterUsername, setFilterUsername] = useState("");
  const [filterName, setFilterName] = useState("");
  const [filterPermission, setFilterPermission] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState<"create" | "edit">("create");
  const [editing, setEditing] = useState<StbAlbum | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm<AlbumForm>();
  const [userOptions, setUserOptions] = useState<{ value: string; label: string }[]>([]);
  const [userLoading, setUserLoading] = useState(false);

  const [reviewStatus, setReviewStatus] = useState("pending");
  const [reviewRows, setReviewRows] = useState<StbTouristUpload[]>([]);
  const [reviewTotal, setReviewTotal] = useState(0);
  const [reviewPage, setReviewPage] = useState(1);
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewingId, setReviewingId] = useState("");

  const [duplicateStatus, setDuplicateStatus] = useState("pending");
  const [duplicateRows, setDuplicateRows] = useState<StbDuplicateRow[]>([]);
  const [duplicateTotal, setDuplicateTotal] = useState(0);
  const [duplicatePage, setDuplicatePage] = useState(1);
  const [duplicateLoading, setDuplicateLoading] = useState(false);
  const [duplicateActingId, setDuplicateActingId] = useState("");

  const imageUrl = useCallback(
    (value?: string) => {
      const raw = String(value || "").trim();
      if (!raw) return "";
      if (/^https?:\/\//i.test(raw)) return raw;
      const base = siteUrl.replace(/\/+$/, "");
      return base ? `${base}/${raw.replace(/^\/+/, "")}` : raw;
    },
    [siteUrl]
  );

  const loadSiteConfig = useCallback(async () => {
    try {
      const data = await fetchStbSiteConfig();
      setSiteUrl(data.site?.url || "");
      setAlbumDomain(data.site?.albumDomain || "");
    } catch {
      setSiteUrl("");
    }
  }, []);

  const loadAlbums = useCallback(async () => {
    setAlbumLoading(true);
    try {
      const data = await queryStbAlbums({
        page: albumPage,
        limit: albumLimit,
        username: filterUsername.trim(),
        name: filterName.trim(),
        permission: filterPermission,
      });
      setAlbums(data.albums || []);
      setAlbumTotal(data.total || 0);
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setAlbumLoading(false);
    }
  }, [albumLimit, albumPage, filterName, filterPermission, filterUsername]);

  const loadReview = useCallback(async () => {
    setReviewLoading(true);
    try {
      const data = await fetchStbTouristUploads({
        status: reviewStatus,
        page: reviewPage,
        limit: 20,
      });
      setReviewRows(data.images || []);
      setReviewTotal(data.total || 0);
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setReviewLoading(false);
    }
  }, [reviewPage, reviewStatus]);

  const loadDuplicates = useCallback(async () => {
    setDuplicateLoading(true);
    try {
      const data = await fetchStbDuplicateUploads({
        status: duplicateStatus,
        page: duplicatePage,
        limit: 20,
      });
      setDuplicateRows(data.requests || []);
      setDuplicateTotal(data.total || 0);
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setDuplicateLoading(false);
    }
  }, [duplicatePage, duplicateStatus]);

  useEffect(() => {
    void loadSiteConfig();
    void loadAlbums();
  }, [loadSiteConfig, loadAlbums]);

  useEffect(() => {
    if (activeTab === "review") void loadReview();
  }, [activeTab, loadReview]);

  useEffect(() => {
    if (activeTab === "duplicates") void loadDuplicates();
  }, [activeTab, loadDuplicates]);

  const searchUsers = async (keyword: string) => {
    setUserLoading(true);
    try {
      const data = await searchStbUsers(keyword);
      setUserOptions(data.users || []);
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setUserLoading(false);
    }
  };

  const openCreate = () => {
    setModalType("create");
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ permission: "public", domainSlug: "" });
    setModalOpen(true);
    void searchUsers("");
  };

  const openEdit = (album: StbAlbum) => {
    setModalType("edit");
    setEditing(album);
    form.setFieldsValue({
      name: album.name,
      permission: album.permission,
      domainSlug: album.domainSlug || "",
      allowTouristUpload: Boolean(album.allowTouristUpload),
    });
    setModalOpen(true);
  };

  const submit = async () => {
    try {
      const values = await form.validateFields();
      setSaving(true);
      if (modalType === "create") {
        if (!values.userId) {
          message.error("请选择相册所属用户");
          return;
        }
        await createStbAlbum({
          userId: values.userId,
          name: values.name,
          permission: values.permission,
          domainSlug: values.domainSlug?.trim() || undefined,
        });
        message.success("相册已创建");
      } else if (editing) {
        await updateStbAlbum(editing._id, {
          name: values.name,
          permission: values.permission,
          domainSlug: values.domainSlug?.trim() || "",
          allowTouristUpload: Boolean(values.allowTouristUpload),
        });
        message.success("相册已更新");
      }
      setModalOpen(false);
      void loadAlbums();
    } catch (caught) {
      if (axios.isAxiosError(caught)) message.error(errorText(caught));
    } finally {
      setSaving(false);
    }
  };

  const review = async (row: StbTouristUpload, action: "approve" | "reject") => {
    const albumId = row.album?._id;
    if (!albumId) {
      message.warning("该图片所属相册已删除");
      return;
    }
    setReviewingId(row._id);
    try {
      await reviewStbTouristUpload(albumId, row._id, action);
      message.success(action === "approve" ? "已通过" : "已拒绝");
      void loadReview();
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setReviewingId("");
    }
  };

  const decideDuplicate = async (row: StbDuplicateRow, action: "join" | "ignore") => {
    setDuplicateActingId(row._id);
    try {
      await decideStbDuplicate(row._id, action);
      message.success(action === "join" ? "已加入当前相册" : "已忽略");
      void loadDuplicates();
    } catch (caught) {
      message.error(errorText(caught));
    } finally {
      setDuplicateActingId("");
    }
  };

  const confirmJoin = (row: StbDuplicateRow) => {
    const source = row.image?.album?.name || row.sourceAlbum?.name || "未归属";
    const target = row.targetAlbum?.name || "目标相册";
    Modal.confirm({
      title: "加入当前相册",
      content: `图片将从「${source}」移动到「${target}」，确定继续？`,
      okText: "确定加入",
      cancelText: "取消",
      onOk: () => decideDuplicate(row, "join"),
    });
  };

  const albumColumns: ColumnsType<StbAlbum> = useMemo(
    () => [
      {
        title: "封面",
        key: "cover",
        width: 84,
        render: (_, row) => {
          const cover = row.coverImage?.thumb || row.coverImage?.url || "";
          return cover ? (
            <Image src={thumbMediaUrl(imageUrl(cover), "", thumbWidth("small"))} preview={{ src: imageUrl(cover) }} width={54} height={54} style={{ objectFit: "cover", borderRadius: 6 }} />
          ) : (
            <div style={{ width: 54, height: 54, borderRadius: 6, background: "#f0f0f0" }} />
          );
        },
      },
      { title: "相册", dataIndex: "name", width: 180 },
      {
        title: "所属用户",
        key: "user",
        width: 130,
        render: (_, row) => row.user?.username || "-",
      },
      {
        title: "权限",
        dataIndex: "permission",
        width: 90,
        render: (value: string) => <Tag color={value === "public" ? "green" : value === "private" ? "red" : "blue"}>{permissionLabel(value)}</Tag>,
      },
      {
        title: "域名后缀",
        key: "domainSlug",
        width: 180,
        render: (_, row) =>
          row.domainSlug ? (
            <Text copyable style={{ fontSize: 12 }}>
              {albumDomain ? `${albumDomain}/${row.domainSlug}` : row.domainSlug}
            </Text>
          ) : (
            "-"
          ),
      },
      { title: "图片", dataIndex: "imageCount", width: 80 },
      {
        title: "游客上传",
        key: "allowTouristUpload",
        width: 90,
        render: (_, row) => (row.allowTouristUpload ? <Tag color="green">开启</Tag> : <Tag>关闭</Tag>),
      },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: formatTime },
      {
        title: "操作",
        key: "actions",
        width: 90,
        fixed: "right",
        render: (_, row) => (
          <Button size="small" onClick={() => openEdit(row)}>
            编辑
          </Button>
        ),
      },
    ],
    [albumDomain, imageUrl]
  );

  const reviewColumns: ColumnsType<StbTouristUpload> = [
    {
      title: "预览",
      key: "thumb",
      width: 84,
      render: (_, row) => (
        <Image src={thumbMediaUrl(imageUrl(row.thumb || row.url), "", thumbWidth("small"))} preview={{ src: imageUrl(row.url) }} width={54} height={54} style={{ objectFit: "cover", borderRadius: 6 }} />
      ),
    },
    { title: "图片", dataIndex: "name", width: 180 },
    {
      title: "相册",
      key: "album",
      width: 180,
      render: (_, row) => (row.album?.name ? `${row.album.name}（${row.album.user?.username || "未知用户"}）` : "相册已删除"),
    },
    { title: "上传邮箱", dataIndex: "uploaderEmail", width: 180, render: (value?: string) => value || "-" },
    { title: "时间", dataIndex: "createdAt", width: 170, render: formatTime },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, row) =>
        row.status === "pending" ? (
          <Space size={4}>
            <Button size="small" type="primary" ghost loading={reviewingId === row._id} onClick={() => void review(row, "approve")}>
              通过
            </Button>
            <Button size="small" danger loading={reviewingId === row._id} onClick={() => void review(row, "reject")}>
              拒绝
            </Button>
          </Space>
        ) : (
          <Tag>{row.status}</Tag>
        ),
    },
  ];

  const duplicateColumns: ColumnsType<StbDuplicateRow> = [
    {
      title: "预览",
      key: "thumb",
      width: 84,
      render: (_, row) =>
        row.image ? (
          <Image
            src={thumbMediaUrl(imageUrl(row.image.thumb || row.image.url), "", thumbWidth("small"))}
            preview={{ src: imageUrl(row.image.url) }}
            width={54}
            height={54}
            style={{ objectFit: "cover", borderRadius: 6 }}
          />
        ) : (
          "-"
        ),
    },
    {
      title: "图片",
      key: "image",
      width: 170,
      render: (_, row) => (row.image ? `${row.image.name || "未命名"}${row.image.status === "pending" ? "（审核中）" : ""}` : "图片已删除"),
    },
    {
      title: "原相册",
      key: "source",
      width: 150,
      render: (_, row) => row.image?.album?.name || row.sourceAlbum?.name || "未归属",
    },
    {
      title: "目标相册",
      key: "target",
      width: 180,
      render: (_, row) => (row.targetAlbum?.name ? `${row.targetAlbum.name}（${row.targetAlbum.user?.username || "未知用户"}）` : "相册已删除"),
    },
    { title: "上传邮箱", dataIndex: "uploaderEmail", width: 170, render: (value?: string) => value || "-" },
    {
      title: "判定",
      dataIndex: "dedupType",
      width: 90,
      render: (value?: string) => (value === "phash" ? "相似图片" : "相同文件"),
    },
    { title: "时间", dataIndex: "createdAt", width: 170, render: formatTime },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, row) =>
        row.status === "pending" ? (
          <Space size={4}>
            <Button size="small" type="primary" ghost loading={duplicateActingId === row._id} onClick={() => confirmJoin(row)}>
              加入
            </Button>
            <Button size="small" danger loading={duplicateActingId === row._id} onClick={() => void decideDuplicate(row, "ignore")}>
              忽略
            </Button>
          </Space>
        ) : (
          <Tag color={row.status === "joined" ? "green" : "default"}>{row.status === "joined" ? "已加入" : "已忽略"}</Tag>
        ),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="相册数据来自 STB 图床"
        description={
          albumDomain
            ? `相册独立域名为 ${albumDomain}，后缀在相册编辑中维护。`
            : "尚未配置相册主域名，可在 STB 站点设置中填写。"
        }
      />
      <Card size="small">
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: "albums",
              label: "相册列表",
              children: (
                <Space direction="vertical" size={12} style={{ width: "100%" }}>
                  <Space wrap>
                    <Input
                      allowClear
                      prefix={<SearchOutlined />}
                      placeholder="按用户名筛选"
                      value={filterUsername}
                      onChange={(event) => setFilterUsername(event.target.value)}
                      onPressEnter={() => {
                        setAlbumPage(1);
                        void loadAlbums();
                      }}
                      style={{ width: 180 }}
                    />
                    <Input
                      allowClear
                      placeholder="按相册名称筛选"
                      value={filterName}
                      onChange={(event) => setFilterName(event.target.value)}
                      onPressEnter={() => {
                        setAlbumPage(1);
                        void loadAlbums();
                      }}
                      style={{ width: 180 }}
                    />
                    <Select
                      allowClear
                      placeholder="权限"
                      value={filterPermission || undefined}
                      onChange={(value) => setFilterPermission(value || "")}
                      options={PERMISSION_OPTIONS}
                      style={{ width: 120 }}
                    />
                    <Button
                      type="primary"
                      onClick={() => {
                        setAlbumPage(1);
                        void loadAlbums();
                      }}
                    >
                      查询
                    </Button>
                    <Button icon={<ReloadOutlined />} onClick={() => void loadAlbums()}>
                      刷新
                    </Button>
                    <Button icon={<PlusOutlined />} onClick={openCreate}>
                      新建相册
                    </Button>
                  </Space>
                  <Table
                    rowKey="_id"
                    size="small"
                    loading={albumLoading}
                    columns={albumColumns}
                    dataSource={albums}
                    scroll={{ x: 1100 }}
                    pagination={{
                      current: albumPage,
                      pageSize: albumLimit,
                      total: albumTotal,
                      showSizeChanger: true,
                      onChange: (page, pageSize) => {
                        setAlbumPage(page);
                        setAlbumLimit(pageSize);
                      },
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "review",
              label: "审核队列",
              children: (
                <Space direction="vertical" size={12} style={{ width: "100%" }}>
                  <Space>
                    <Select
                      value={reviewStatus}
                      onChange={(value) => {
                        setReviewStatus(value);
                        setReviewPage(1);
                      }}
                      options={[
                        { value: "pending", label: "待审核" },
                        { value: "approved", label: "已通过" },
                        { value: "rejected", label: "已拒绝" },
                      ]}
                      style={{ width: 120 }}
                    />
                    <Button icon={<ReloadOutlined />} onClick={() => void loadReview()}>
                      刷新
                    </Button>
                  </Space>
                  <Table
                    rowKey="_id"
                    size="small"
                    loading={reviewLoading}
                    columns={reviewColumns}
                    dataSource={reviewRows}
                    scroll={{ x: 1000 }}
                    pagination={{
                      current: reviewPage,
                      pageSize: 20,
                      total: reviewTotal,
                      onChange: setReviewPage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "duplicates",
              label: "重复上传",
              children: (
                <Space direction="vertical" size={12} style={{ width: "100%" }}>
                  <Space>
                    <Select
                      value={duplicateStatus}
                      onChange={(value) => {
                        setDuplicateStatus(value);
                        setDuplicatePage(1);
                      }}
                      options={[
                        { value: "pending", label: "待处理" },
                        { value: "joined", label: "已加入" },
                        { value: "ignored", label: "已忽略" },
                      ]}
                      style={{ width: 120 }}
                    />
                    <Button icon={<ReloadOutlined />} onClick={() => void loadDuplicates()}>
                      刷新
                    </Button>
                  </Space>
                  <Table
                    rowKey="_id"
                    size="small"
                    loading={duplicateLoading}
                    columns={duplicateColumns}
                    dataSource={duplicateRows}
                    scroll={{ x: 1200 }}
                    pagination={{
                      current: duplicatePage,
                      pageSize: 20,
                      total: duplicateTotal,
                      onChange: setDuplicatePage,
                    }}
                  />
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        open={modalOpen}
        title={modalType === "create" ? "新建相册" : "编辑相册"}
        onCancel={() => setModalOpen(false)}
        onOk={() => void submit()}
        confirmLoading={saving}
        okText="保存"
        destroyOnClose
      >
        <Form form={form} layout="vertical" preserve={false}>
          {modalType === "create" && (
            <Form.Item name="userId" label="所属用户" rules={[{ required: true, message: "请选择用户" }]}>
              <Select
                showSearch
                filterOption={false}
                loading={userLoading}
                options={userOptions}
                onSearch={(value) => void searchUsers(value)}
                placeholder="输入用户名搜索"
              />
            </Form.Item>
          )}
          <Form.Item name="name" label="相册名称" rules={[{ required: true, message: "请输入相册名称" }]}>
            <Input placeholder="相册名称" />
          </Form.Item>
          <Form.Item name="permission" label="权限" rules={[{ required: true, message: "请选择权限" }]}>
            <Select options={PERMISSION_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="domainSlug"
            label="域名后缀"
            extra={albumDomain ? `完整地址：https://${albumDomain}/后缀，3-32 位小写字母、数字、连字符` : "需先在 STB 站点设置中配置相册主域名"}
          >
            <Input addonBefore={albumDomain ? `${albumDomain}/` : undefined} placeholder="例如 xc001" />
          </Form.Item>
          {modalType === "edit" && (
            <Form.Item name="allowTouristUpload" label="允许游客上传" valuePropName="checked">
              <Switch />
            </Form.Item>
          )}
        </Form>
      </Modal>
    </Space>
  );
}
