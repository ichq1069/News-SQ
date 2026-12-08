import { Alert, Button, Card, Col, Empty, Image, Modal, Row, Segmented, Select, Space, Statistic, Table, Tag, Typography } from "antd";
import { ReloadOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState } from "react";

import {
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatMiniImageDetailStats,
} from "../../lib/api";
import type { WechatAlbumBinding, WechatMiniImageDetailStats } from "../../types";

const { Title, Text, Paragraph } = Typography;

type RangeDays = 7 | 30;

type PreviewState = {
  open: boolean;
  src: string;
  full: string;
  title: string;
};

export function WechatDownloadsPage() {
  const [days, setDays] = useState<RangeDays>(7);
  const [accounts, setAccounts] = useState<{ id: number; name: string }[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [bindingId, setBindingId] = useState<number>(0);
  const [data, setData] = useState<WechatMiniImageDetailStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewState>({ open: false, src: "", full: "", title: "" });
  const requestSeq = useRef(0);

  useEffect(() => {
    void fetchWechatAccounts({ include_mini: true })
      .then(({ items }) => {
        const mini = items
          .filter((item) => item.account_type === "mini" && item.enabled)
          .map((item) => ({ id: item.id, name: item.name || `#${item.id}` }));
        setAccounts(mini);
        setAccountId((current) => current || (mini[0] ? mini[0].id : null));
      })
      .catch(() => setAccounts([]));
  }, []);

  useEffect(() => {
    if (!accountId) {
      setBindings([]);
      setBindingId(0);
      return;
    }
    void fetchWechatAlbumBindings({ account_id: accountId })
      .then(({ items }) => {
        const rows = items.filter((item) => item.account_id === accountId);
        setBindings(rows);
        setBindingId((current) => (rows.some((item) => item.id === current) ? current : 0));
      })
      .catch(() => setBindings([]));
  }, [accountId]);

  const load = async (nextAccountId: number, nextDays: RangeDays, nextBindingId: number) => {
    const seq = ++requestSeq.current;
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchWechatMiniImageDetailStats(nextAccountId, {
        days: nextDays,
        binding_id: nextBindingId || undefined,
      });
      if (seq !== requestSeq.current) return;
      setData(payload);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error && err.message ? err.message : "原图下载统计加载失败，请稍后重试。");
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    if (!accountId) {
      setData(null);
      return;
    }
    void load(accountId, days, bindingId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountId, days, bindingId]);

  const openPreview = (row: WechatMiniImageDetailStats["records"][number]) => {
    const src = row.thumb || row.image_url;
    if (!src) return;
    setPreview({
      open: true,
      src,
      full: row.image_url || src,
      title: row.filename || row.image_id,
    });
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
          <div>
            <Title level={4} style={{ margin: 0 }}>原图下载统计</Title>
            <Text type="secondary" style={{ fontSize: 12 }}>
              用户在小程序或 App 保存原图时即时记录；原图在服务端按 URL/token 缓存 7 天，同一张图重复下载直接命中本地缓存。
            </Text>
          </div>
          <Space wrap>
            <Select
              style={{ minWidth: 180 }}
              placeholder="选择小程序账号"
              value={accountId ?? undefined}
              onChange={(value) => setAccountId(value)}
              options={accounts.map((item) => ({ value: item.id, label: item.name }))}
              disabled={!accounts.length}
            />
            <Select
              style={{ minWidth: 180 }}
              value={bindingId}
              onChange={(value) => setBindingId(value)}
              options={[
                { value: 0, label: "全部相册" },
                ...bindings.map((item) => ({ value: item.id, label: item.album_name || item.album_id || `#${item.id}` })),
              ]}
            />
            <Segmented<RangeDays>
              value={days}
              onChange={(value) => setDays(value)}
              options={[
                { label: "近 7 天", value: 7 },
                { label: "近 30 天", value: 30 },
              ]}
            />
            <Button
              icon={<ReloadOutlined />}
              loading={loading}
              disabled={!accountId}
              onClick={() => { if (accountId) void load(accountId, days, bindingId); }}
            >
              刷新
            </Button>
          </Space>
        </Space>
      </Card>

      {error ? <Alert type="error" showIcon message={error} /> : null}

      {!accounts.length ? (
        <Card><Text type="secondary">暂无启用的小程序账号</Text></Card>
      ) : (
        <Card loading={loading && !data}>
          {data ? (
            <Space direction="vertical" size={16} style={{ width: "100%" }}>
              <Row gutter={[16, 16]}>
                <Col xs={12} md={6}><Statistic title="下载次数" value={data.total} /></Col>
                <Col xs={12} md={6}><Statistic title="下载用户" value={data.user_total} /></Col>
                <Col xs={12} md={6}><Statistic title="涉及图片" value={data.by_image.length} /></Col>
                <Col xs={12} md={6}><Statistic title="记录条数" value={data.records.length} suffix="/ 最近 100 条" /></Col>
              </Row>

              <div>
                <Text type="secondary">按用户组：</Text>
                {data.by_group.length ? (
                  <Space wrap style={{ marginLeft: 8 }}>
                    {data.by_group.map((row) => (
                      <Tag key={row.group_id} color="blue">{row.name} · {row.count}</Tag>
                    ))}
                  </Space>
                ) : (
                  <Text type="secondary">暂无数据</Text>
                )}
              </div>

              <div>
                <Text type="secondary">按天：</Text>
                {data.by_day.length ? (
                  <Space wrap style={{ marginLeft: 8 }}>
                    {data.by_day.slice(0, 10).map((row) => (
                      <Tag key={row.day}>{row.day} · {row.count}</Tag>
                    ))}
                  </Space>
                ) : (
                  <Text type="secondary">暂无数据</Text>
                )}
              </div>

              <Table
                size="small"
                rowKey="id"
                dataSource={data.records}
                pagination={{ pageSize: 10, size: "small" }}
                scroll={{ x: 980 }}
                locale={{ emptyText: "暂无下载记录" }}
                columns={[
                  { title: "时间", dataIndex: "created_at", width: 150 },
                  {
                    title: "相册名称",
                    dataIndex: "album_name",
                    width: 160,
                    render: (value: string, row) => value || row.album_id || `#${row.binding_id}`,
                  },
                  {
                    title: "图片",
                    dataIndex: "image_id",
                    width: 260,
                    render: (_value: string, row) => {
                      const src = row.thumb || row.image_url;
                      return (
                        <Space size={8}>
                          {src ? (
                            <Image
                              src={src}
                              width={40}
                              height={40}
                              style={{ objectFit: "cover", borderRadius: 6 }}
                              preview={false}
                            />
                          ) : null}
                          <div style={{ lineHeight: 1.3 }}>
                            <div>{row.filename || row.image_id}</div>
                            <Text type="secondary" style={{ fontSize: 11 }}>{row.image_id}</Text>
                          </div>
                        </Space>
                      );
                    },
                  },
                  {
                    title: "用户",
                    dataIndex: "user_uid",
                    width: 150,
                    render: (value: string, row) => value || (row.uid ? `#${row.uid}` : "-"),
                  },
                  {
                    title: "用户组",
                    dataIndex: "groups",
                    render: (value: string[]) => (value.length ? value.join(" / ") : "未分组"),
                  },
                  {
                    title: "操作",
                    key: "action",
                    width: 100,
                    render: (_value: unknown, row) => (
                      <Button
                        size="small"
                        disabled={!(row.thumb || row.image_url)}
                        onClick={() => openPreview(row)}
                      >
                        预览
                      </Button>
                    ),
                  },
                ]}
              />
            </Space>
          ) : (
            <Text type="secondary">暂无下载数据</Text>
          )}
        </Card>
      )}

      <Modal
        open={preview.open}
        title={preview.title}
        footer={preview.full ? <Button onClick={() => window.open(preview.full, "_blank", "noopener,noreferrer")}>新窗口打开原图</Button> : null}
        onCancel={() => setPreview({ open: false, src: "", full: "", title: "" })}
        width={760}
      >
        {preview.src ? (
          <div style={{ textAlign: "center", background: "#111", borderRadius: 8, padding: 8 }}>
            <img
              src={preview.src}
              alt={preview.title}
              style={{ maxWidth: "100%", maxHeight: "72vh", objectFit: "contain" }}
            />
          </div>
        ) : (
          <Empty description="暂无预览图" />
        )}
      </Modal>
    </Space>
  );
}
