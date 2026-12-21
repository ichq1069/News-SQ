import { Alert, Button, Card, Col, DatePicker, Descriptions, Empty, Image, Input, Modal, Row, Segmented, Select, Space, Statistic, Table, Tag, Typography, message } from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState } from "react";
import type { Dayjs } from "dayjs";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";

import {
  fetchWechatAccounts,
  fetchWechatAlbumBindings,
  fetchWechatMiniDownloadLookup,
  fetchWechatMiniAdFailCodes,
  fetchWechatMiniImageDetailStats,
} from "../../lib/api";
import type {
  WechatAlbumBinding,
  WechatMiniAdFailCode,
  WechatMiniDownloadLookup,
  WechatMiniImageDetailStats,
} from "../../types";

const { Title, Text, Paragraph } = Typography;
const { RangePicker } = DatePicker;

type RangeDays = 7 | 30;

type PreviewState = {
  open: boolean;
  src: string;
  full: string;
  title: string;
};

const PAGE_SIZE = 10;

const recordKey = (row: { album_id?: string; image_id: string }) =>
  `${row.album_id || ""}:${row.image_id}`;

export function WechatDownloadsPage() {
  const [days, setDays] = useState<RangeDays>(7);
  const [range, setRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [accounts, setAccounts] = useState<{ id: number; name: string }[]>([]);
  const [accountId, setAccountId] = useState<number | null>(null);
  const [bindings, setBindings] = useState<WechatAlbumBinding[]>([]);
  const [bindingId, setBindingId] = useState<number>(0);
  const [data, setData] = useState<WechatMiniImageDetailStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewState>({ open: false, src: "", full: "", title: "" });
  const [page, setPage] = useState(1);
  const [infoMap, setInfoMap] = useState<Record<string, WechatMiniDownloadLookup>>({});
  const [queryImageId, setQueryImageId] = useState("");
  const [queryLoading, setQueryLoading] = useState(false);
  const [lookup, setLookup] = useState<WechatMiniDownloadLookup | null>(null);
  const [lookupOpen, setLookupOpen] = useState(false);
  const [adFailDay, setAdFailDay] = useState("");
  const [adFailItems, setAdFailItems] = useState<WechatMiniAdFailCode[]>([]);
  const [adFailLoading, setAdFailLoading] = useState(false);
  const requestSeq = useRef(0);
  const lookupCache = useRef<Record<string, WechatMiniDownloadLookup | null | "pending">>({});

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

  useEffect(() => {
    lookupCache.current = {};
    setInfoMap({});
    setPage(1);
  }, [accountId]);

  const load = async (
    nextAccountId: number,
    nextDays: RangeDays,
    nextBindingId: number,
    nextRange: [Dayjs, Dayjs] | null
  ) => {
    const seq = ++requestSeq.current;
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchWechatMiniImageDetailStats(nextAccountId, {
        days: nextDays,
        binding_id: nextBindingId || undefined,
        start: nextRange ? nextRange[0].format("YYYY-MM-DD") : undefined,
        end: nextRange ? nextRange[1].format("YYYY-MM-DD") : undefined,
      });
      if (seq !== requestSeq.current) return;
      setData(payload);
      setPage(1);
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
    void load(accountId, days, bindingId, range);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accountId, days, bindingId, range]);

  useEffect(() => {
    if (!accountId || !data) return;
    const rows = data.records.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
    let cancelled = false;
    rows.forEach((row) => {
      if (!row.image_id) return;
      const key = recordKey(row);
      if (lookupCache.current[key]) return;
      lookupCache.current[key] = "pending";
      void fetchWechatMiniDownloadLookup(accountId, {
        image_id: row.image_id,
        album_id: row.album_id || undefined,
        binding_id: row.binding_id || undefined,
      })
        .then((info) => {
          if (cancelled) return;
          lookupCache.current[key] = info;
          setInfoMap((prev) => ({ ...prev, [key]: info }));
        })
        .catch(() => {
          lookupCache.current[key] = null;
        });
    });
    return () => {
      cancelled = true;
    };
  }, [accountId, data, page]);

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

  const showLookup = (info: WechatMiniDownloadLookup) => {
    setLookup(info);
    setLookupOpen(true);
  };

  const runQuery = async () => {
    const imageId = queryImageId.trim();
    if (!accountId || !imageId) {
      message.warning("请输入图片 ID");
      return;
    }
    setQueryLoading(true);
    try {
      const info = await fetchWechatMiniDownloadLookup(accountId, {
        image_id: imageId,
        binding_id: bindingId || undefined,
      });
      if (!info.found) {
        message.info(info.message || "未找到该图片的下载信息");
        return;
      }
      showLookup(info);
    } catch (err) {
      message.error(err instanceof Error && err.message ? err.message : "查询失败");
    } finally {
      setQueryLoading(false);
    }
  };

  const loadAdFailCodes = async () => {
    if (!accountId) return;
    setAdFailLoading(true);
    try {
      const { items } = await fetchWechatMiniAdFailCodes(accountId, {
        day_key: adFailDay.trim() || undefined,
        limit: 200,
      });
      setAdFailItems(items);
    } catch (err) {
      message.error(err instanceof Error && err.message ? err.message : "加载解锁码记录失败");
    } finally {
      setAdFailLoading(false);
    }
  };

  const copyText = (value?: string) => {
    if (!value) return;
    void navigator.clipboard?.writeText(value);
    message.success("已复制");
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
            <RangePicker value={range} onChange={(value) => setRange(value as [Dayjs, Dayjs] | null)} />
            <Button
              icon={<ReloadOutlined />}
              loading={loading}
              disabled={!accountId}
              onClick={() => { if (accountId) void load(accountId, days, bindingId, range); }}
            >
              刷新
            </Button>
          </Space>
        </Space>
        <Paragraph type="secondary" style={{ margin: "8px 0 0", fontSize: 12 }}>
          选中日期区间后按自然日筛选（覆盖近 N 天）。表内「大小/类型/缓存/来源」按当前页图片实时解析，首屏加载后自动填充。
        </Paragraph>
      </Card>

      <Card title="按图片 ID 查询下载信息" size="small">
        <Space wrap>
          <Input
            style={{ width: 320 }}
            placeholder="输入图片 ID（必填）"
            value={queryImageId}
            onChange={(event) => setQueryImageId(event.target.value)}
            onPressEnter={() => void runQuery()}
          />
          <Button type="primary" icon={<SearchOutlined />} loading={queryLoading} disabled={!accountId} onClick={() => void runQuery()}>
            查询
          </Button>
          <Text type="secondary" style={{ fontSize: 12 }}>查询来源存储、原图/缩略图、大小与缓存状态</Text>
        </Space>
      </Card>

      <Card title="广告加载失败码记录" size="small">
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap>
            <Input
              style={{ width: 180 }}
              placeholder="日期 YYYY-MM-DD（留空=全部）"
              value={adFailDay}
              onChange={(event) => setAdFailDay(event.target.value)}
            />
            <Button icon={<ReloadOutlined />} loading={adFailLoading} disabled={!accountId} onClick={() => void loadAdFailCodes()}>
              加载记录
            </Button>
            <Text type="secondary" style={{ fontSize: 12 }}>仅管理员可查看；显示码掩码与核销状态，用于排查广告失败用户</Text>
          </Space>
          <Table
            size="small"
            rowKey="id"
            dataSource={adFailItems}
            pagination={{ pageSize: 8, hideOnSinglePage: true }}
            locale={{ emptyText: "暂无记录" }}
            columns={[
              { title: "解锁码", dataIndex: "code_hint", width: 90 },
              { title: "状态", dataIndex: "status", width: 90, render: (v: string) => <Tag color={v === "consumed" ? "green" : "blue"}>{v === "consumed" ? "已核销" : "未使用"}</Tag> },
              { title: "相册", dataIndex: "album_name", ellipsis: true },
              {
                title: "用户",
                dataIndex: "subject",
                width: 140,
                render: (value: string, row) => {
                  const fallback = row.user_uid || value || "";
                  if (row.user_nickname && fallback) {
                    return (
                      <Space direction="vertical" size={0}>
                        <Text>{row.user_nickname}</Text>
                        <Text type="secondary" style={{ fontSize: 11 }}>{fallback}</Text>
                      </Space>
                    );
                  }
                  return row.user_nickname || fallback || "-";
                },
              },
              { title: "广告位", dataIndex: "ad_unit_id", ellipsis: true, width: 150 },
              { title: "签发时间", dataIndex: "created_at", width: 160 },
              { title: "核销时间", dataIndex: "consumed_at", width: 160, render: (v: string) => v || "-" },
            ]}
          />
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
                <Col xs={12} md={6}><Statistic title="涉及图片" value={data.image_total} /></Col>
                <Col xs={12} md={6}><Statistic title="记录条数" value={data.records.length} suffix="/ 最近 100 条" /></Col>
              </Row>

              <div>
                <Text strong>下载次数趋势</Text>
                <div style={{ width: "100%", height: 260, marginTop: 8 }}>
                  {data.trend && data.trend.length ? (
                    <ResponsiveContainer>
                      <LineChart data={data.trend} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                        <XAxis dataKey="day" tickFormatter={(value: string) => String(value).slice(5)} />
                        <YAxis allowDecimals={false} />
                        <ChartTooltip />
                        <Line type="monotone" dataKey="count" name="下载次数" stroke="#1677ff" strokeWidth={2} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  ) : (
                    <Text type="secondary">暂无趋势数据</Text>
                  )}
                </div>
              </div>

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
                pagination={{
                  pageSize: PAGE_SIZE,
                  size: "small",
                  current: page,
                  onChange: (next) => setPage(next),
                }}
                scroll={{ x: 1320 }}
                locale={{ emptyText: "暂无下载记录" }}
                columns={[
                  { title: "时间", dataIndex: "created_at", width: 150 },
                  {
                    title: "相册名称",
                    dataIndex: "album_name",
                    width: 150,
                    render: (value: string, row) => value || row.album_id || `#${row.binding_id}`,
                  },
                  {
                    title: "图片",
                    dataIndex: "image_id",
                    width: 240,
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
                    title: "大小",
                    key: "size",
                    width: 90,
                    render: (_value: unknown, row) => infoMap[recordKey(row)]?.original_size_text || "-",
                  },
                  {
                    title: "类型",
                    key: "kind",
                    width: 80,
                    render: (_value: unknown, row) => {
                      const info = infoMap[recordKey(row)];
                      const kind = info?.media_kind || (row.is_thumb ? "缩略图" : "原图");
                      return <Tag color={kind === "原图" ? "green" : "orange"}>{kind}</Tag>;
                    },
                  },
                  {
                    title: "缓存",
                    key: "cache",
                    width: 90,
                    render: (_value: unknown, row) => {
                      const info = infoMap[recordKey(row)];
                      if (!info) return "-";
                      return <Tag color={info.cached ? "blue" : "default"}>{info.cache_label || (info.cached ? "已缓存" : "未缓存")}</Tag>;
                    },
                  },
                  {
                    title: "来源存储",
                    key: "storage",
                    width: 100,
                    render: (_value: unknown, row) => infoMap[recordKey(row)]?.storage || row.storage || "-",
                  },
                  {
                    title: "用户",
                    dataIndex: "user_uid",
                    width: 160,
                    render: (value: string, row) => {
                      const uidText = value || (row.uid ? `#${row.uid}` : "");
                      if (row.user_nickname && uidText) {
                        return (
                          <Space direction="vertical" size={0}>
                            <Text>{row.user_nickname}</Text>
                            <Text type="secondary" style={{ fontSize: 11 }}>{uidText}</Text>
                          </Space>
                        );
                      }
                      return row.user_nickname || uidText || "-";
                    },
                  },
                  {
                    title: "用户组",
                    dataIndex: "groups",
                    render: (value: string[]) => (value.length ? value.join(" / ") : "未分组"),
                  },
                  {
                    title: "操作",
                    key: "action",
                    width: 130,
                    render: (_value: unknown, row) => {
                      const info = infoMap[recordKey(row)];
                      return (
                        <Space size={4}>
                          <Button size="small" disabled={!(row.thumb || row.image_url)} onClick={() => openPreview(row)}>
                            预览
                          </Button>
                          <Button size="small" disabled={!info} onClick={() => info && showLookup(info)}>
                            下载信息
                          </Button>
                        </Space>
                      );
                    },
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

      <Modal
        open={lookupOpen}
        title={lookup ? `下载信息 · ${lookup.filename || lookup.image_id}` : "下载信息"}
        footer={null}
        onCancel={() => setLookupOpen(false)}
        width={760}
      >
        {lookup ? (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="图片 ID">{lookup.image_id}</Descriptions.Item>
              <Descriptions.Item label="相册">{lookup.album_name || lookup.album_id || "-"}</Descriptions.Item>
              <Descriptions.Item label="类型">
                <Tag color={lookup.media_kind === "原图" ? "green" : "orange"}>{lookup.media_kind || "-"}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="缓存状态">
                <Tag color={lookup.cached ? "blue" : "default"}>{lookup.cache_label || "-"}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="原图大小">{lookup.original_size_text || "未知"}</Descriptions.Item>
              <Descriptions.Item label="缩略图大小">{lookup.thumb_size_text || "未知"}</Descriptions.Item>
              <Descriptions.Item label="来源存储">{lookup.storage || "-"}</Descriptions.Item>
              <Descriptions.Item label="来源页">
                {lookup.source_page_url ? (
                  <Space size={4}>
                    <Text>已记录</Text>
                    <Button size="small" onClick={() => copyText(lookup.source_page_url)}>复制</Button>
                  </Space>
                ) : (
                  "-"
                )}
              </Descriptions.Item>
            </Descriptions>

            <div>
              <Text strong>可用下载源（{lookup.sources?.length || 0}）</Text>
              <Space direction="vertical" size={8} style={{ width: "100%", marginTop: 8 }}>
                {(lookup.sources || []).map((source) => (
                  <Card key={source.url} size="small">
                    <Space direction="vertical" size={4} style={{ width: "100%" }}>
                      <Space wrap>
                        <Tag color="purple">{source.label}</Tag>
                        <Text type="secondary">{source.size_text || "未知大小"}</Text>
                        <Tag color={source.cached ? "blue" : "default"}>{source.cache_label}</Tag>
                      </Space>
                      <Text style={{ fontSize: 12, wordBreak: "break-all" }}>{source.url}</Text>
                      <Space>
                        <Button size="small" onClick={() => copyText(source.url)}>复制链接</Button>
                        <Button size="small" onClick={() => window.open(source.url, "_blank", "noopener,noreferrer")}>新窗口打开</Button>
                      </Space>
                    </Space>
                  </Card>
                ))}
                {!(lookup.sources || []).length ? <Text type="secondary">没有可用的下载源</Text> : null}
              </Space>
            </div>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
