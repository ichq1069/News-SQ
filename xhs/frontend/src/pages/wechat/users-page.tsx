import { Alert, Card, Col, Empty, Input, List, Row, Segmented, Space, Statistic, Table, Tag, Tooltip, Typography, Button, message } from "antd";
import { FileSearchOutlined, ReloadOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { fetchWechatAudienceList, fetchWechatUsers } from "../../lib/api";
import { formatDateTime } from "../../lib/datetime";
import type { WechatAudienceListItem, WechatManagedUser, WechatUserSource, WechatUsersResponse } from "../../types";

const { Title, Text } = Typography;

const channelColor: Record<string, string> = { mini: "blue", official: "green" };

function formatTime(value?: string | null) {
  return value ? formatDateTime(value) : "-";
}

export function WechatUsersPage() {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<WechatUsersResponse["summary"]>({ total: 0, mini: 0, official: 0, shared: 0 });
  const [items, setItems] = useState<WechatManagedUser[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [keyword, setKeyword] = useState("");
  const [searchKey, setSearchKey] = useState("");
  const [channel, setChannel] = useState("");
  const [binding, setBinding] = useState("");
  const [sort, setSort] = useState<"last_seen" | "first_seen">("last_seen");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [loading, setLoading] = useState(false);
  const [archiveLoading, setArchiveLoading] = useState(false);
  const [archiveResults, setArchiveResults] = useState<WechatAudienceListItem[] | null>(null);
  const archiveSeq = useRef(0);
  const listSeq = useRef(0);

  const load = async (nextPage = page, nextPageSize = pageSize) => {
    const seq = ++listSeq.current;
    setLoading(true);
    try {
      const data = await fetchWechatUsers({
        keyword: searchKey,
        channel,
        binding,
        page: nextPage,
        page_size: nextPageSize,
        sort,
        order,
      });
      if (seq !== listSeq.current) return;
      setSummary(data.summary);
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.page_size);
    } catch (error) {
      if (seq !== listSeq.current) return;
      message.error(error instanceof Error ? error.message : "加载用户失败");
    } finally {
      if (seq === listSeq.current) setLoading(false);
    }
  };

  useEffect(() => {
    void load(1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channel, binding, searchKey, sort, order]);

  const searchArchives = async (value: string) => {
    const seq = ++archiveSeq.current;
    const query = value.trim();
    if (!query) {
      setArchiveResults(null);
      setArchiveLoading(false);
      return;
    }
    setArchiveLoading(true);
    try {
      const data = await fetchWechatAudienceList({ q: query, page_size: 10, sort, order });
      if (seq !== archiveSeq.current) return;
      setArchiveResults(data.items);
    } catch {
      if (seq !== archiveSeq.current) return;
      // 错误提示由请求层统一展示，这里保持可重试状态。
      setArchiveResults([]);
    } finally {
      if (seq === archiveSeq.current) setArchiveLoading(false);
    }
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row gutter={16}>
        <Col xs={12} md={6}><Card><Statistic title="观众总数" value={summary.total} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="小程序用户" value={summary.mini} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="公众号用户" value={summary.official} /></Card></Col>
        <Col xs={12} md={6}><Card><Statistic title="双端共用" value={summary.shared} valueStyle={{ color: "#1677ff" }} /></Card></Col>
      </Row>
      <Alert
        type="info"
        showIcon
        message="订阅号未认证时无法直接获取 UnionID"
        description="让粉丝在订阅号发送「绑定」，再在服务号发送收到的 6 位绑定码，即可把订阅号身份与小程序、服务号统一到同一个 UnionID。"
      />
      <Card size="small" title="档案搜索" extra={<Text type="secondary" style={{ fontSize: 12 }}>支持 UID / 备注名 / 昵称 / 脱敏 OpenID</Text>}>
        <Input.Search
          allowClear
          loading={archiveLoading}
          placeholder="输入 UID、备注名、昵称或脱敏 OpenID 搜索统一档案"
          onSearch={(value) => void searchArchives(value)}
        />
        {archiveResults ? (
          <List<WechatAudienceListItem>
            style={{ marginTop: 12 }}
            dataSource={archiveResults}
            locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有匹配的档案" /> }}
            renderItem={(item) => (
              <List.Item
                style={{ cursor: "pointer" }}
                onClick={() => navigate(`/wechat/archive/${item.uid}`)}
              >
                <List.Item.Meta
                  title={
                    <Space wrap size={8}>
                      <Text strong>{item.display_name || item.nickname || item.uid}</Text>
                      <Text code>{item.uid}</Text>
                      {item.channel_labels.map((label) => <Tag key={label} color="green">{label}</Tag>)}
                      {item.subscribed ? <Tag color="blue">已订阅</Tag> : null}
                    </Space>
                  }
                  description={
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {item.last_seen_at ? `最近活跃 ${formatDateTime(item.last_seen_at)}` : "暂无活跃记录"} · 解锁 {item.unlock_count} 次（广告 {item.ad_unlock_count ?? 0}）
                    </Text>
                  }
                />
              </List.Item>
            )}
          />
        ) : null}
      </Card>

      <Card
        title={<Title level={4} style={{ margin: 0 }}>观众档案</Title>}
        extra={<Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>}
      >
        <Space wrap style={{ marginBottom: 16 }}>
          <Input.Search
            allowClear
            placeholder="昵称 / OpenID / UnionID / 账号"
            style={{ width: 300 }}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onSearch={(value) => setSearchKey(value.trim())}
          />
          <Segmented
            value={channel}
            onChange={(value) => setChannel(String(value))}
            options={[
              { value: "", label: "全部渠道" },
              { value: "mini", label: "小程序" },
              { value: "official", label: "公众号" },
            ]}
          />
          <Segmented
            value={binding}
            onChange={(value) => setBinding(String(value))}
            options={[
              { value: "", label: "全部绑定" },
              { value: "shared", label: "双端共用" },
              { value: "single", label: "仅单端" },
            ]}
          />
          <Segmented
            value={sort}
            onChange={(value) => setSort(value as "last_seen" | "first_seen")}
            options={[
              { value: "last_seen", label: "按最近活跃" },
              { value: "first_seen", label: "按建档时间" },
            ]}
          />
          <Segmented
            value={order}
            onChange={(value) => setOrder(value as "asc" | "desc")}
            options={[
              { value: "desc", label: "降序" },
              { value: "asc", label: "升序" },
            ]}
          />
        </Space>
        <Table<WechatManagedUser>
          rowKey="key"
          loading={loading}
          dataSource={items}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (count) => `共 ${count} 个用户`,
            onChange: (nextPage, nextPageSize) => void load(nextPage, nextPageSize),
          }}
          expandable={{
            expandedRowRender: (record) => (
              <Table<WechatUserSource>
                rowKey={(source) => `${source.channel}-${source.account_id}-${source.openid_masked}-${source.subscriber_id || 0}`}
                size="small"
                pagination={false}
                dataSource={record.sources}
                columns={[
                  {
                    title: "渠道",
                    dataIndex: "channel_label",
                    width: 90,
                    render: (value: string, source) => <Tag color={channelColor[source.channel]}>{value}</Tag>,
                  },
                  { title: "账号", dataIndex: "account_name", render: (value: string) => value || "-" },
                  {
                    title: "OpenID",
                    dataIndex: "openid_masked",
                    render: (value?: string) =>
                      value ? <Text copyable={{ text: value }}>{value}</Text> : "-",
                  },
                  { title: "来源", dataIndex: "source", render: (value: string) => value || "-" },
                  {
                    title: "订阅授权",
                    dataIndex: "consent_count",
                    render: (value: number, source) => (
                      <Space size={4}>
                        <Tag color={value ? "green" : "default"}>{value} 个模板</Tag>
                        {source.consents.length ? <Text type="secondary">{source.consents[0].status}</Text> : null}
                      </Space>
                    ),
                  },
                  {
                    title: "小程序数据",
                    key: "mini_stats",
                    render: (_, source) =>
                      source.channel === "mini" ? `登录 ${source.login_count} / 解锁 ${source.unlock_count}` : "-",
                  },
                  { title: "最近活跃", dataIndex: "last_seen_at", render: (value?: string | null) => formatTime(value) },
                ]}
              />
            ),
          }}
          columns={[
            {
              title: "用户",
              key: "user",
              render: (_, record) => (
                <Space>
                  <Text strong>{record.display_name}</Text>
                  {record.shared ? <Tag color="blue">共用</Tag> : null}
                </Space>
              ),
            },
            {
              title: "渠道",
              key: "channels",
              render: (_, record) => (
                <Space size={4}>
                  {record.channels.map((item) => (
                    <Tag key={item} color={channelColor[item]}>
                      {item === "mini" ? "小程序" : "公众号"}
                    </Tag>
                  ))}
                </Space>
              ),
            },
            {
              title: "账号",
              key: "accounts",
              render: (_, record) => record.account_names.join("、") || "-",
            },
            {
              title: "UnionID",
              dataIndex: "unionid_masked",
              render: (value: string, record) => (value ? <Text code>{value}{record.shared ? "（双端）" : ""}</Text> : "-"),
            },
            {
              title: "订阅授权",
              dataIndex: "consent_count",
              width: 100,
              render: (value: number) => (value ? <Tag color="green">{value}</Tag> : <Tag>未授权</Tag>),
            },
            {
              title: "小程序数据",
              key: "mini",
              width: 150,
              render: (_, record) =>
                record.channels.includes("mini") ? `登录 ${record.login_count} / 解锁 ${record.unlock_count}` : "-",
            },
            {
              title: "最近活跃",
              dataIndex: "last_seen_at",
              width: 180,
              render: (value?: string | null) => formatTime(value),
            },
            {
              title: "建档时间",
              dataIndex: "first_seen_at",
              width: 180,
              render: (value?: string | null) => formatTime(value),
            },
            {
              title: "操作",
              key: "actions",
              width: 110,
              render: (_, record) => (
                <Tooltip title={record.uid ? "查看统一观众档案" : "未建档"}>
                  <span>
                    <Button
                      size="small"
                      icon={<FileSearchOutlined />}
                      disabled={!record.uid}
                      onClick={() => record.uid && navigate(`/wechat/archive/${record.uid}`)}
                    >
                      档案
                    </Button>
                  </span>
                </Tooltip>
              ),
            },
          ]}
        />
      </Card>
    </Space>
  );
}
