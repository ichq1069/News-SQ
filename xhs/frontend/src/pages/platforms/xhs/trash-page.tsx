import { useCallback, useEffect, useState } from "react";
import { Button, Card, message, Popconfirm, Select, Space, Table, Tabs, Tag, Typography } from "antd";
import { DeleteOutlined, ReloadOutlined, UndoOutlined } from "@ant-design/icons";
import { clearTrash, fetchTrash, purgeTrashAsset, purgeTrashNote, restoreTrashAsset, restoreTrashNote } from "../../../lib/api";
import type { Paginated, TrashAssetItem, TrashNoteItem } from "../../../types";

const { Text, Title } = Typography;

const fmtTime = (v: string) => {
  if (!v) return "-";
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return "-";
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
};

const platformOptions = [
  { value: "", label: "全部平台" },
  { value: "xhs", label: "小红书" },
  { value: "douyin", label: "抖音" },
];

export function TrashPage() {
  const [tab, setTab] = useState<"note" | "asset">("note");
  const [platform, setPlatform] = useState("");
  const [noteRows, setNoteRows] = useState<TrashNoteItem[]>([]);
  const [assetRows, setAssetRows] = useState<TrashAssetItem[]>([]);
  const [noteTotal, setNoteTotal] = useState(0);
  const [assetTotal, setAssetTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [workingId, setWorkingId] = useState<number | null>(null);

  const load = useCallback(
    async (kind: "note" | "asset", p = page, ps = pageSize, plat = platform) => {
      setLoading(true);
      try {
        const r: Paginated<TrashNoteItem | TrashAssetItem> = await fetchTrash(kind, {
          page: p,
          page_size: ps,
          ...(plat ? { platform: plat } : {}),
        });
        if (kind === "note") {
          setNoteRows(r.items as TrashNoteItem[]);
          setNoteTotal(r.total);
        } else {
          setAssetRows(r.items as TrashAssetItem[]);
          setAssetTotal(r.total);
        }
      } catch (e) {
        message.error(e instanceof Error ? e.message : "加载失败");
      } finally {
        setLoading(false);
      }
    },
    [page, pageSize, platform]
  );

  useEffect(() => {
    void load(tab);
  }, [tab, page, pageSize, platform, load]);

  const onRestore = async (kind: "note" | "asset", id: number) => {
    setWorkingId(id);
    try {
      if (kind === "note") await restoreTrashNote(id);
      else await restoreTrashAsset(id);
      message.success("已恢复");
      void load(kind);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "恢复失败");
    } finally {
      setWorkingId(null);
    }
  };

  const onPurge = async (kind: "note" | "asset", id: number) => {
    setWorkingId(id);
    try {
      const r = kind === "note" ? await purgeTrashNote(id) : await purgeTrashAsset(id);
      const res = r.result;
      message.success(
        `已彻底删除（数据库 ${res.db_removed}，本地 ${res.local_removed}，R2 ${res.r2_removed}，TG ${res.tele_removed}${res.failed.length ? `，失败 ${res.failed.length}` : ""}）`
      );
      void load(kind);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "彻底删除失败");
    } finally {
      setWorkingId(null);
    }
  };

  const onClear = async () => {
    try {
      const r = await clearTrash();
      if (r.failed > 0) {
        message.warning(`清空完成：成功 ${r.succeeded}，失败 ${r.failed}${r.reasons.length ? `（${r.reasons[0]}）` : ""}`);
      } else {
        message.success(`已清空回收站（${r.succeeded} 项）`);
      }
      void load("note");
      void load("asset");
    } catch (e) {
      message.error(e instanceof Error ? e.message : "清空失败");
    }
  };

  const noteColumns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "平台", dataIndex: "platform", width: 90, render: (p: string) => <Tag>{p === "douyin" ? "抖音" : "小红书"}</Tag> },
    { title: "标题", dataIndex: "title", ellipsis: true, render: (t: string) => t || "-" },
    { title: "作者", dataIndex: "author_name", width: 140, ellipsis: true, render: (t: string) => t || "-" },
    { title: "关联资产", dataIndex: "asset_count", width: 90 },
    { title: "删除时间", dataIndex: "deleted_at", width: 150, render: (v: string) => <Text type="secondary" style={{ fontSize: 12 }}>{fmtTime(v)}</Text> },
    {
      title: "操作",
      width: 170,
      render: (_: unknown, r: TrashNoteItem) => (
        <Space>
          <Button size="small" icon={<UndoOutlined />} loading={workingId === r.id} onClick={() => void onRestore("note", r.id)}>
            恢复
          </Button>
          <Popconfirm
            title="彻底删除该笔记？"
            description="将同步删除本地文件、R2 云端对象与 Telegram 消息，不可恢复。"
            okButtonProps={{ danger: true }}
            onConfirm={() => void onPurge("note", r.id)}
          >
            <Button size="small" danger icon={<DeleteOutlined />} loading={workingId === r.id}>
              彻底删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const assetColumns = [
    { title: "ID", dataIndex: "id", width: 70 },
    { title: "平台", dataIndex: "platform", width: 90, render: (p: string) => <Tag>{p === "douyin" ? "抖音" : "小红书"}</Tag> },
    { title: "所属笔记", dataIndex: "note_title", ellipsis: true, render: (t: string, r: TrashAssetItem) => t || `#${r.note_id}` },
    { title: "类型", dataIndex: "asset_type", width: 80, render: (t: string) => <Tag>{t === "video" ? "视频" : "图片"}</Tag> },
    { title: "云存", dataIndex: "cloud_marked", width: 70, render: (v: boolean) => (v ? <Tag color="green">已存</Tag> : <Tag>未存</Tag>) },
    { title: "删除时间", dataIndex: "deleted_at", width: 150, render: (v: string) => <Text type="secondary" style={{ fontSize: 12 }}>{fmtTime(v)}</Text> },
    {
      title: "操作",
      width: 170,
      render: (_: unknown, r: TrashAssetItem) => (
        <Space>
          <Button size="small" icon={<UndoOutlined />} loading={workingId === r.id} onClick={() => void onRestore("asset", r.id)}>
            恢复
          </Button>
          <Popconfirm
            title="彻底删除该资产？"
            description="将同步删除本地文件、R2 云端对象与 Telegram 消息，不可恢复。"
            okButtonProps={{ danger: true }}
            onConfirm={() => void onPurge("asset", r.id)}
          >
            <Button size="small" danger icon={<DeleteOutlined />} loading={workingId === r.id}>
              彻底删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <Card
      title={
        <Space>
          <Title level={5} style={{ margin: 0 }}>回收站</Title>
          <Text type="secondary" style={{ fontWeight: "normal", fontSize: 12 }}>
            删除的笔记与素材先移入回收站，可恢复；彻底删除会同步清理本地、R2 与 Telegram
          </Text>
        </Space>
      }
      extra={
        <Space>
          <Select options={platformOptions} value={platform} style={{ width: 130 }} onChange={(v) => { setPlatform(v); setPage(1); }} />
          <Button icon={<ReloadOutlined />} onClick={() => void load(tab)}>刷新</Button>
          <Popconfirm
            title="清空回收站？"
            description="所有回收站中的笔记与素材将被彻底删除，同步清理本地、R2 与 Telegram，不可恢复。"
            okButtonProps={{ danger: true }}
            onConfirm={() => void onClear()}
          >
            <Button danger icon={<DeleteOutlined />}>清空回收站</Button>
          </Popconfirm>
        </Space>
      }
    >
      <Tabs
        activeKey={tab}
        onChange={(k) => { setTab(k as "note" | "asset"); setPage(1); }}
        items={[
          {
            key: "note",
            label: `笔记（${noteTotal}）`,
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={loading}
                columns={noteColumns}
                dataSource={noteRows}
                pagination={{
                  current: page,
                  pageSize,
                  total: noteTotal,
                  showSizeChanger: true,
                  showTotal: (t) => `共 ${t} 条`,
                  onChange: (p, ps) => { setPage(p); setPageSize(ps); },
                }}
              />
            ),
          },
          {
            key: "asset",
            label: `素材（${assetTotal}）`,
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={loading}
                columns={assetColumns}
                dataSource={assetRows}
                pagination={{
                  current: page,
                  pageSize,
                  total: assetTotal,
                  showSizeChanger: true,
                  showTotal: (t) => `共 ${t} 条`,
                  onChange: (p, ps) => { setPage(p); setPageSize(ps); },
                }}
              />
            ),
          },
        ]}
      />
    </Card>
  );
}
