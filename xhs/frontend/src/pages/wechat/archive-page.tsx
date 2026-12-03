import {
  Alert,
  Button,
  Card,
  Descriptions,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { ArrowLeftOutlined, EditOutlined, MergeCellsOutlined, ReloadOutlined, UserOutlined } from "@ant-design/icons";
import axios from "axios";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { useAuth } from "../../hooks/use-auth";
import {
  detachWechatAudienceLink,
  fetchWechatAudience,
  fetchWechatAudienceRecords,
  mergeWechatAudience,
  renameWechatAudience,
} from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type {
  WechatAudienceDetail,
  WechatAudienceIdentity,
  WechatAudienceLink,
  WechatAudienceRecord,
  WechatAudienceRecordType,
  WechatAudienceRecordsResponse,
} from "../../types";

const { Title, Text, Paragraph } = Typography;

const CHANNEL_COLORS: Record<string, string> = { mini: "blue", official: "green" };

const ALBUM_STATUS_LABELS: Record<string, string> = {
  issued: "待访问",
  authorized: "已授权",
  consumed: "已打开",
  expired: "已过期",
  locked: "已锁定",
  revoked: "已撤销",
};

const ALBUM_STATUS_COLORS: Record<string, string> = {
  issued: "blue",
  authorized: "cyan",
  consumed: "green",
  expired: "default",
  locked: "orange",
  revoked: "red",
};

const BINDCODE_STATUS_LABELS: Record<string, string> = {
  pending: "待使用",
  used: "已使用",
  expired: "已过期",
};

const BINDCODE_STATUS_COLORS: Record<string, string> = {
  pending: "blue",
  used: "green",
  expired: "default",
};

const ARCHIVE_STATUS_LABELS: Record<string, string> = {
  active: "活跃",
  merged: "已合并",
  archived: "已归档",
};

const RECORD_TABS: { key: WechatAudienceRecordType; label: string }[] = [
  { key: "messages", label: "消息" },
  { key: "scans", label: "扫码" },
  { key: "consents", label: "订阅授权" },
  { key: "unlocks", label: "解锁" },
  { key: "bindcodes", label: "绑定码" },
  { key: "albums", label: "相册" },
];

function nullableNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : String(value);
}

function recordRowKey(row: WechatAudienceRecord): string {
  // 相册行按 (binding_id, album_id) 聚合，album_id 可能为空字符串。
  if (row.album_id !== undefined) return `${row.binding_id ?? 0}-${row.album_id}`;
  return String(row.id ?? `${row.time ?? ""}-${row.event_type ?? row.event ?? ""}`);
}

function useRecordLoader(uid: string, type: WechatAudienceRecordType) {
  const [data, setData] = useState<WechatAudienceRecordsResponse | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const requestSeq = useRef(0);

  const load = async (nextPage = page, nextSize = pageSize) => {
    const seq = ++requestSeq.current;
    setLoading(true);
    try {
      const payload = await fetchWechatAudienceRecords(uid, { type, page: nextPage, page_size: nextSize });
      if (seq !== requestSeq.current) return;
      setData(payload);
    } catch {
      // 错误提示由请求层统一展示，这里只清理可能存在的旧页数据。
      if (seq === requestSeq.current) setData(null);
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    // 切换档案/分区后回到第一页，避免沿用上一条档案的页码。
    setPage(1);
    setData(null);
    void load(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uid, type]);

  return { data, page, pageSize, loading, setPage, setPageSize, load };
}

function RecordTable({ uid, type }: { uid: string; type: WechatAudienceRecordType }) {
  const { data, page, pageSize, loading, setPage, setPageSize, load } = useRecordLoader(uid, type);
  const stbUnavailable = type === "albums" && data?.stb?.available === false;

  const columns = recordColumns(type, stbUnavailable);

  return (
    <Space direction="vertical" size={12} style={{ width: "100%" }}>
      {stbUnavailable && data?.stb && !data.stb.available ? (
        <Alert type="warning" showIcon message="STB 阅读数据暂不可用" description={data.stb.error} />
      ) : null}
      <Table<WechatAudienceRecord>
        rowKey={recordRowKey}
        loading={loading}
        dataSource={data?.items ?? []}
        columns={columns}
        locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无记录" /> }}
        pagination={{
          current: page,
          pageSize,
          total: data?.total ?? 0,
          showSizeChanger: true,
          showTotal: (total) => `共 ${total} 条`,
          onChange: (nextPage, nextSize) => {
            setPage(nextPage);
            setPageSize(nextSize);
            void load(nextPage, nextSize);
          },
        }}
        scroll={{ x: "max-content" }}
      />
    </Space>
  );
}

function recordColumns(type: WechatAudienceRecordType, stbUnavailable: boolean): ColumnsType<WechatAudienceRecord> {
  const timeColumn: ColumnsType<WechatAudienceRecord>[number] = {
    title: "时间",
    dataIndex: "time",
    width: 180,
    render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
  };

  switch (type) {
    case "messages":
      return [
        timeColumn,
        {
          title: "方向",
          dataIndex: "direction",
          width: 90,
          render: (value?: string) => (
            <Tag color={value === "in" ? "blue" : "green"}>{value === "in" ? "接收" : "回复"}</Tag>
          ),
        },
        { title: "类型", dataIndex: "msg_type", width: 100, render: (value?: string) => value || "-" },
        { title: "事件", dataIndex: "event", width: 120, render: (value?: string) => value || "-" },
        { title: "状态", dataIndex: "status", width: 100, render: (value?: string) => value || "-" },
        { title: "内容", dataIndex: "content", ellipsis: true, render: (value?: string) => value || "-" },
      ];
    case "scans":
      return [
        timeColumn,
        { title: "事件", dataIndex: "event_type", width: 110, render: (value?: string) => value || "-" },
        { title: "渠道", dataIndex: "channel", width: 120, render: (value?: string) => value || "-" },
        { title: "二维码", dataIndex: "qrcode_name", width: 180, render: (value?: string) => value || "-" },
        { title: "OpenID", dataIndex: "openid_masked", width: 140, render: (value?: string) => value || "-" },
      ];
    case "consents":
      return [
        timeColumn,
        { title: "渠道", dataIndex: "channel", width: 110, render: (value?: string) => value || "-" },
        { title: "模板", dataIndex: "template_id", width: 240, ellipsis: true, render: (value?: string) => value || "-" },
        { title: "状态", dataIndex: "status", width: 100, render: (value?: string) => value || "-" },
        { title: "页面", dataIndex: "page", ellipsis: true, render: (value?: string) => value || "-" },
      ];
    case "unlocks":
      return [
        timeColumn,
        { title: "日期", dataIndex: "day_key", width: 120, render: (value?: string) => value || "-" },
        { title: "相册", dataIndex: "album_name", width: 180, render: (value?: string) => value || "-" },
        { title: "广告位", dataIndex: "ad_unit_id", width: 180, ellipsis: true, render: (value?: string) => value || "-" },
      ];
    case "bindcodes":
      return [
        timeColumn,
        {
          title: "状态",
          dataIndex: "status",
          width: 100,
          render: (value?: string) => (
            <Tag color={BINDCODE_STATUS_COLORS[value ?? ""] ?? "default"}>{BINDCODE_STATUS_LABELS[value ?? ""] ?? value ?? "-"}</Tag>
          ),
        },
        {
          title: "UnionID",
          dataIndex: "unionid_bound",
          width: 100,
          render: (value?: boolean) => (value ? <Tag color="green">已绑定</Tag> : <Tag>未绑定</Tag>),
        },
        {
          title: "过期时间",
          dataIndex: "expires_at",
          width: 180,
          render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
        },
        {
          title: "使用时间",
          dataIndex: "used_at",
          width: 180,
          render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
        },
      ];
    case "albums": {
      const columns: ColumnsType<WechatAudienceRecord> = [
        { title: "相册", dataIndex: "album_name", width: 180, render: (value?: string) => value || "-" },
        {
          title: "状态",
          dataIndex: "status",
          width: 100,
          render: (value?: string) => (
            <Tag color={ALBUM_STATUS_COLORS[value ?? ""] ?? "default"}>{ALBUM_STATUS_LABELS[value ?? ""] ?? value ?? "-"}</Tag>
          ),
        },
        {
          title: "授权时间",
          dataIndex: "authorized_at",
          width: 180,
          render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
        },
        {
          title: "首次打开",
          dataIndex: "first_open_at",
          width: 180,
          render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
        },
        {
          title: "最近打开",
          dataIndex: "last_open_at",
          width: 180,
          render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
        },
        { title: "打开次数", dataIndex: "open_count", width: 100, render: (value?: number) => value ?? 0 },
      ];
      if (!stbUnavailable) {
        columns.push(
          { title: "阅读天数", dataIndex: "reads", width: 100, render: (value?: number | null) => nullableNumber(value) },
          { title: "浏览量", dataIndex: "views", width: 100, render: (value?: number | null) => nullableNumber(value) },
          { title: "相册浏览", dataIndex: "album_view_count", width: 100, render: (value?: number | null) => nullableNumber(value) },
          { title: "关注数", dataIndex: "album_follower_count", width: 100, render: (value?: number | null) => nullableNumber(value) },
          { title: "图片数", dataIndex: "album_image_count", width: 100, render: (value?: number | null) => nullableNumber(value) },
          {
            title: "STB 最近打开",
            dataIndex: "stb_last_at",
            width: 180,
            render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
          },
        );
      }
      return columns;
    }
    default:
      return [timeColumn];
  }
}

export function WechatArchivePage() {
  const navigate = useNavigate();
  const { uid = "" } = useParams();
  const auth = useAuth();
  const isAdmin = (auth.user?.role ?? "user") === "admin";

  const [detail, setDetail] = useState<WechatAudienceDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [activeTab, setActiveTab] = useState("overview");
  const loadSeq = useRef(0);

  const [renameOpen, setRenameOpen] = useState(false);
  const [renameSaving, setRenameSaving] = useState(false);
  const [renameForm] = Form.useForm<{ display_name: string }>();

  const [mergeOpen, setMergeOpen] = useState(false);
  const [mergeSaving, setMergeSaving] = useState(false);
  const [mergeForm] = Form.useForm<{ source_uid: string }>();

  const load = async () => {
    if (!uid) return;
    const seq = ++loadSeq.current;
    setLoading(true);
    setNotFound(false);
    try {
      const payload = await fetchWechatAudience(uid);
      if (seq !== loadSeq.current) return;
      setDetail(payload);
    } catch (error) {
      if (seq !== loadSeq.current) return;
      if (axios.isAxiosError(error) && error.response?.status === 404) {
        setNotFound(true);
      }
    } finally {
      if (seq === loadSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    setDetail(null);
    setActiveTab("overview");
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uid]);

  const openRename = () => {
    renameForm.setFieldsValue({ display_name: detail?.display_name || "" });
    setRenameOpen(true);
  };

  const submitRename = async () => {
    const values = await renameForm.validateFields();
    const displayName = (values.display_name ?? "").trim();
    setRenameSaving(true);
    try {
      const payload = await renameWechatAudience(uid, displayName);
      setDetail((current) => (current ? { ...current, display_name: payload.display_name } : current));
      setRenameOpen(false);
      message.success(displayName ? "备注名已更新" : "备注名已清空");
    } catch {
      // 错误已由请求层统一提示。
    } finally {
      setRenameSaving(false);
    }
  };

  const submitMerge = async () => {
    const values = await mergeForm.validateFields();
    const sourceUid = values.source_uid.trim();
    if (!sourceUid) {
      message.warning("请输入要合并的来源 UID");
      return;
    }
    if (sourceUid === uid) {
      message.warning("来源 UID 不能与当前档案相同");
      return;
    }
    setMergeSaving(true);
    try {
      const payload = await mergeWechatAudience({ source_uid: sourceUid, target_uid: uid });
      setMergeOpen(false);
      mergeForm.resetFields();
      message.success("档案已合并");
      if (payload.uid && payload.uid !== uid) {
        navigate(`/wechat/archive/${payload.uid}`, { replace: true });
        return;
      }
      await load();
    } catch {
      // 错误已由请求层统一提示。
    } finally {
      setMergeSaving(false);
    }
  };

  const detachLink = async (link: WechatAudienceLink) => {
    try {
      const payload = await detachWechatAudienceLink(uid, link.id);
      if (payload.remaining_links === 0) {
        message.warning("已解绑最后一个身份，该档案已归档；重新绑定或同步后会自动恢复。");
      } else {
        message.success("已解绑该身份");
      }
      await load();
    } catch {
      // 错误已由请求层统一提示。
    }
  };

  const identityColumns: ColumnsType<WechatAudienceIdentity> = [
    {
      title: "渠道",
      dataIndex: "source",
      width: 110,
      render: (value: string, row) => <Tag color={CHANNEL_COLORS[value] || "default"}>{row.source_label || value}</Tag>,
    },
    { title: "账号", dataIndex: "account_name", width: 160, render: (value?: string) => value || "-" },
    {
      title: "OpenID",
      dataIndex: "openid_masked",
      width: 160,
      render: (value?: string) =>
        value ? <Text copyable={{ text: value }}>{value}</Text> : "-",
    },
    { title: "昵称", dataIndex: "nickname", width: 140, render: (value?: string) => value || "-" },
    {
      title: "关注",
      dataIndex: "subscribed",
      width: 80,
      render: (value: boolean) => (value ? <Tag color="green">已关注</Tag> : <Tag>未关注</Tag>),
    },
    {
      title: "UnionID",
      dataIndex: "unionid_merged",
      width: 100,
      render: (value: boolean) => (value ? <Tag color="purple">已合并</Tag> : <Tag>无</Tag>),
    },
    {
      title: "首次出现",
      dataIndex: "first_seen_at",
      width: 180,
      render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "最近出现",
      dataIndex: "last_seen_at",
      width: 180,
      render: (value?: string | null) => (value ? formatDateTime(value) : "-"),
    },
    { title: "登录次数", dataIndex: "login_count", width: 100, render: (value?: number) => value ?? 0 },
  ];

  const linkColumns: ColumnsType<WechatAudienceLink> = [
    {
      title: "渠道",
      dataIndex: "source",
      width: 110,
      render: (value: string, row) => <Tag color={CHANNEL_COLORS[value] || "default"}>{row.source_label || value}</Tag>,
    },
    { title: "身份", dataIndex: "username", render: (value?: string) => value || "-" },
    {
      title: "OpenID",
      dataIndex: "openid_masked",
      width: 180,
      render: (value?: string) =>
        value ? <Text copyable={{ text: value }}>{value}</Text> : "-",
    },
  ];
  if (isAdmin) {
    linkColumns.push({
      title: "操作",
      key: "actions",
      width: 100,
      render: (_, row) => (
        <Popconfirm title="解绑该身份？" description="解绑后档案只保留其他渠道身份。" onConfirm={() => void detachLink(row)}>
          <Button size="small" danger>解绑</Button>
        </Popconfirm>
      ),
    });
  }

  if (notFound) {
    return (
      <Card>
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="未找到该统一观众档案，可能已被合并或删除。"
        >
          <Button type="primary" onClick={() => navigate("/wechat/users")}>返回观众档案</Button>
        </Empty>
      </Card>
    );
  }

  const overview = detail ? (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      {detail.merged_from ? (
        <Alert
          type="info"
          showIcon
          message={`该档案由 ${detail.merged_from} 合并而来`}
          description={`当前展示的是合并后的档案 ${detail.uid}。`}
          action={
            detail.uid !== uid ? (
              <Button size="small" onClick={() => navigate(`/wechat/archive/${detail.uid}`, { replace: true })}>
                前往当前档案
              </Button>
            ) : undefined
          }
        />
      ) : null}

      <Card>
        <RowOfStats detail={detail} />
        <Descriptions column={{ xs: 1, md: 2 }} size="small" style={{ marginTop: 16 }}>
          <Descriptions.Item label="UID">{detail.uid}</Descriptions.Item>
          <Descriptions.Item label="状态">{ARCHIVE_STATUS_LABELS[detail.status] ?? (detail.status || "-")}</Descriptions.Item>
          <Descriptions.Item label="备注名">{detail.display_name || "-"}</Descriptions.Item>
          <Descriptions.Item label="昵称">{detail.nickname || "-"}</Descriptions.Item>
          <Descriptions.Item label="渠道">{detail.channel_labels.join(" / ") || "-"}</Descriptions.Item>
          <Descriptions.Item label="订阅状态">{detail.subscribed ? "已订阅" : "未订阅"}</Descriptions.Item>
          <Descriptions.Item label="UnionID 合并">{detail.unionid_merged ? "是" : "否"}</Descriptions.Item>
          <Descriptions.Item label="绑定状态">
            {detail.binding.merged ? "双端已绑定" : "未绑定"}
            {detail.binding.bind_code_used ? " · 已使用绑定码" : ""}
          </Descriptions.Item>
          <Descriptions.Item label="首次出现">
            {detail.first_seen_at ? formatDateTime(detail.first_seen_at) : "-"}
          </Descriptions.Item>
          <Descriptions.Item label="最近活跃">
            {detail.last_seen_at ? formatDateTime(detail.last_seen_at) : "-"}
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card title="渠道身份">
        <Table<WechatAudienceIdentity>
          rowKey={(row) => `${row.source}-${row.id}`}
          dataSource={detail.identities}
          columns={identityColumns}
          pagination={false}
          scroll={{ x: "max-content" }}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无身份" /> }}
        />
      </Card>

      <Card title="身份链接">
        <Table<WechatAudienceLink>
          rowKey="id"
          dataSource={detail.links}
          columns={linkColumns}
          pagination={false}
          scroll={{ x: "max-content" }}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无链接" /> }}
        />
      </Card>
    </Space>
  ) : null;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card loading={loading && !detail}>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <Space align="start">
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/users")}>返回</Button>
            <div>
              <Space size={8}>
                <UserOutlined />
                <Title level={4} style={{ margin: 0 }}>{detail?.display_name || detail?.nickname || "观众档案"}</Title>
                {detail?.unionid_merged ? <Tag color="purple">UnionID 已合并</Tag> : null}
                {detail?.subscribed ? <Tag color="green">已订阅</Tag> : null}
              </Space>
              <Paragraph type="secondary" style={{ margin: 0, fontSize: 12 }}>
                UID {detail?.uid ?? uid}
                {detail?.channel_labels?.length ? ` · ${detail.channel_labels.join(" / ")}` : ""}
                {detail?.last_seen_at ? ` · 最近活跃 ${formatDateTime(detail.last_seen_at)}` : ""}
              </Paragraph>
            </div>
          </Space>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
            {isAdmin ? (
              <>
                <Button icon={<EditOutlined />} onClick={openRename}>改备注</Button>
                <Button icon={<MergeCellsOutlined />} onClick={() => setMergeOpen(true)}>合并档案</Button>
              </>
            ) : null}
          </Space>
        </Space>
      </Card>

      {detail?.status === "archived" ? (
        <Alert
          type="warning"
          showIcon
          message="该档案已归档"
          description="所有身份链接都已解绑，档案仅保留历史记录；重新绑定或下一次统一同步后会自动恢复为活跃。"
        />
      ) : null}

      {detail ? (
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            { key: "overview", label: "概览", children: overview },
            ...RECORD_TABS.map((tab) => ({
              key: tab.key,
              label: tab.label,
              children: <RecordTable uid={uid} type={tab.key} />,
            })),
          ]}
        />
      ) : null}

      <Modal
        title="修改备注名"
        open={renameOpen}
        okText="保存"
        cancelText="取消"
        confirmLoading={renameSaving}
        onOk={() => void submitRename()}
        onCancel={() => setRenameOpen(false)}
        destroyOnHidden
      >
        <Form form={renameForm} layout="vertical">
          <Form.Item
            name="display_name"
            label="备注名"
            rules={[{ max: 128, message: "备注名最多 128 个字符" }]}
          >
            <Input placeholder="便于运营识别的备注名" allowClear />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="合并档案"
        open={mergeOpen}
        okText="合并"
        cancelText="取消"
        confirmLoading={mergeSaving}
        onOk={() => void submitMerge()}
        onCancel={() => setMergeOpen(false)}
        destroyOnHidden
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="把其他档案合并到当前档案"
          description={`当前档案 ${uid} 将保留，来源档案会被标记为已合并并跳转到当前档案。`}
        />
        <Form form={mergeForm} layout="vertical">
          <Form.Item
            name="source_uid"
            label="来源 UID"
            rules={[{ required: true, message: "请输入要合并的来源 UID" }]}
          >
            <Input placeholder="请输入来源档案 UID" allowClear />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}

function RowOfStats({ detail }: { detail: WechatAudienceDetail }) {
  return (
    <Space size={48} wrap>
      <Statistic title="登录次数" value={detail.login_count} />
      <Statistic title="解锁次数" value={detail.unlock_count} />
      <Statistic title="广告解锁" value={detail.ad_unlock_count} />
      <Statistic title="渠道数" value={detail.channels.length} />
      <Statistic title="身份数" value={detail.identities.length} />
    </Space>
  );
}
