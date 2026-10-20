import { DownOutlined, HomeOutlined, PlayCircleOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Empty,
  Input,
  message,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useMemo, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchAccounts, weiboUserPosts } from "../../../lib/api";
import type { PlatformAccount, WeiboWorkRow } from "../../../types";
import { weiboThumbUrl } from "../../../lib/image-url";

const { Text } = Typography;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

export function WeiboCrawlPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>();
  const [uidInput, setUidInput] = useState("");
  const [items, setItems] = useState<WeiboWorkRow[]>([]);
  const [sinceId, setSinceId] = useState("");
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [stats, setStats] = useState({ fetched: 0, created: 0, skipped: 0, assets_failed: 0 });
  const [lastError, setLastError] = useState("");

  useEffect(() => {
    void fetchAccounts("weibo").then((list) => {
      setAccounts(list);
      const firstActive = list.find((a) => a.status === "active") ?? list[0];
      if (firstActive) setAccountId(firstActive.id);
    }).catch(() => setAccounts([]));
  }, []);

  const accountOptions = useMemo(
    () =>
      accounts.map((a) => ({
        value: a.id,
        label: `${a.nickname || a.external_user_id || a.id}${a.status !== "active" ? `（${a.status}）` : ""}`,
      })),
    [accounts],
  );

  const runFetch = useCallback(
    async (opts: { save: boolean; page: number; since: string; append: boolean }) => {
      if (!accountId || !uidInput.trim()) {
        message.warning("请选择账号并输入作者主页链接或 uid");
        return null;
      }
      opts.append ? setLoadingMore(true) : setLoading(true);
      setLastError("");
      try {
        const result = await weiboUserPosts({
          account_id: accountId,
          uid: uidInput.trim(),
          page: opts.page,
          since_id: opts.since,
          save: opts.save,
        });
        setItems((prev) => (opts.append ? [...prev, ...result.items] : result.items));
        setSinceId(result.next_since_id);
        setHasMore(result.has_more);
        setStats((prev) => ({
          fetched: (opts.append ? prev.fetched : 0) + result.fetched,
          created: (opts.append ? prev.created : 0) + result.created,
          skipped: (opts.append ? prev.skipped : 0) + result.skipped,
          assets_failed: (opts.append ? prev.assets_failed : 0) + result.assets_failed,
        }));
        return result;
      } catch (caught) {
        const text = errText(caught);
        setLastError(text);
        message.error(text);
        return null;
      } finally {
        opts.append ? setLoadingMore(false) : setLoading(false);
      }
    },
    [accountId, uidInput],
  );

  const columns = [
    {
      title: "内容",
      key: "content",
      width: 380,
      render: (_: unknown, row: WeiboWorkRow) => (
        <Space align="start">
          {row.cover_url ? (
            <img src={weiboThumbUrl(row.cover_url, "orj360")} alt="" style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 6, flexShrink: 0 }} referrerPolicy="no-referrer" onError={(e) => { if (e.currentTarget.src !== row.cover_url) e.currentTarget.src = row.cover_url; }} />
          ) : (
            <div style={{ width: 64, height: 64, borderRadius: 6, background: "#1c1c1c", flexShrink: 0 }} />
          )}
          <div style={{ minWidth: 0 }}>
            <Text ellipsis style={{ maxWidth: 280 }}>{row.content || row.title}</Text>
            <div>
              <Tag color={row.work_type === "video" ? "red" : "blue"}>{row.work_type}</Tag>
              {row.image_urls?.length ? <Tag>{row.image_urls.length} 图</Tag> : null}
              {row.is_long_text ? <Tag>长文</Tag> : null}
            </div>
          </div>
        </Space>
      ),
    },
    { title: "作者", dataIndex: "author_name", key: "author_name", width: 140 },
    {
      title: "互动",
      key: "stats",
      width: 160,
      render: (_: unknown, row: WeiboWorkRow) => (
        <Text type="secondary" style={{ fontSize: 12 }}>
          赞 {row.digg_count} · 评 {row.comment_count} · 转 {row.repost_count}
        </Text>
      ),
    },
    {
      title: "链接",
      key: "link",
      render: (_: unknown, row: WeiboWorkRow) =>
        row.work_url ? (
          <a href={row.work_url} target="_blank" rel="noreferrer">原微博</a>
        ) : (
          <Text type="secondary">-</Text>
        ),
    },
  ];

  return (
    <div style={{ maxWidth: 1200 }}>
      <PageHeader
        eyebrow="WEIBO CRAWL"
        title="主页采集"
        description="输入作者主页链接或数字 uid，按 since_id 游标翻页抓取博文；勾选保存后入库"
      />

      <Card style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space.Compact style={{ width: "100%" }}>
          <Select
            style={{ width: 220 }}
            placeholder="选择微博账号"
            value={accountId}
            onChange={setAccountId}
            options={accountOptions}
          />
          <Input
            prefix={<HomeOutlined />}
            placeholder="https://weibo.com/u/1234567890 或 1234567890"
            value={uidInput}
            onChange={(e) => setUidInput(e.target.value)}
            allowClear
          />
          <Button
            type="primary"
            icon={<PlayCircleOutlined />}
            loading={loading}
            onClick={() => void runFetch({ save: false, page: 1, since: "", append: false })}
          >
            采集预览
          </Button>
          <Button
            loading={loading}
            onClick={() => void runFetch({ save: true, page: 1, since: "", append: false })}
          >
            采集并入库
          </Button>
        </Space.Compact>
        {accounts.length === 0 && (
          <Alert style={{ marginTop: 12 }} type="warning" showIcon message="尚无微博账号，请先在账号页添加（主页采集需要登录态）" />
        )}
        {lastError && <Alert style={{ marginTop: 12 }} type="error" showIcon message={lastError} />}
      </Card>

      <Card style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space size="large" wrap>
          <Statistic title="已抓取" value={stats.fetched} />
          <Statistic title="已入库" value={stats.created} />
          <Statistic title="跳过(已存在)" value={stats.skipped} />
          <Statistic title="资产失败" value={stats.assets_failed} />
        </Space>
      </Card>

      <Card style={{ borderColor: "#303030" }} title="采集结果" extra={hasMore ? <Text type="secondary">还有更多</Text> : null}>
        {items.length === 0 ? (
          <Empty description="输入作者主页后开始采集" />
        ) : (
          <>
            <Table rowKey="note_id" columns={columns} dataSource={items} pagination={false} size="small" />
            {hasMore && (
              <div style={{ textAlign: "center", marginTop: 12 }}>
                <Button
                  icon={<DownOutlined />}
                  loading={loadingMore}
                  onClick={() => void runFetch({ save: false, page: 1, since: sinceId, append: true })}
                >
                  加载更多（since_id 翻页）
                </Button>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
