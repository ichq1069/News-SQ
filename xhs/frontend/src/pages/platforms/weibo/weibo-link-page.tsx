import { LinkOutlined, SaveOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Empty,
  Input,
  message,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useEffect, useState } from "react";
import { weiboThumbUrl } from "../../../lib/image-url";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchAccounts, weiboFetchDetail } from "../../../lib/api";
import type { PlatformAccount, WeiboWorkRow } from "../../../types";

const { Text, Paragraph } = Typography;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

export function WeiboLinkPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>();
  const [link, setLink] = useState("");
  const [item, setItem] = useState<WeiboWorkRow | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saveResult, setSaveResult] = useState<string>("");

  useEffect(() => {
    void fetchAccounts("weibo").then((list) => {
      setAccounts(list);
      const firstActive = list.find((a) => a.status === "active") ?? list[0];
      if (firstActive) setAccountId(firstActive.id);
    }).catch(() => setAccounts([]));
  }, []);

  const runFetch = async (save: boolean) => {
    if (!link.trim()) {
      message.warning("请输入微博链接或 ID");
      return;
    }
    if (save && !accountId) {
      message.warning("入库需要选择微博账号");
      return;
    }
    save ? setSaving(true) : setLoading(true);
    setError("");
    setSaveResult("");
    try {
      const result = await weiboFetchDetail({
        link: link.trim(),
        account_id: save ? accountId : (accountId ?? null),
        save,
      });
      setItem(result.item);
      if (save) {
        setSaveResult(
          result.created > 0
            ? "已入库"
            : result.skipped > 0
              ? "作品已存在，已跳过"
              : "保存完成",
        );
      }
    } catch (caught) {
      setItem(null);
      setError(errText(caught));
    } finally {
      save ? setSaving(false) : setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 960 }}>
      <PageHeader
        eyebrow="WEIBO LINK"
        title="链接采集"
        description="支持 weibo.com/{uid}/{mblogid}、m.weibo.cn/detail/{id} 与纯 ID；未登录也可通过访客态采集详情"
      />

      <Card style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space.Compact style={{ width: "100%" }}>
          <Input
            prefix={<LinkOutlined />}
            placeholder="https://weibo.com/1234567890/N0tCk2Aqa 或 m.weibo.cn/detail/535... 或 纯 ID"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            onPressEnter={() => void runFetch(false)}
            allowClear
          />
          <Button type="primary" loading={loading} onClick={() => void runFetch(false)}>
            抓取详情
          </Button>
          <Button loading={saving} onClick={() => void runFetch(true)} icon={<SaveOutlined />}>
            抓取并入库
          </Button>
        </Space.Compact>
        <Space style={{ marginTop: 12 }}>
          <Text type="secondary">入库账号：</Text>
          <Select
            style={{ width: 220 }}
            placeholder="选择微博账号"
            value={accountId}
            onChange={setAccountId}
            allowClear
            options={accounts.map((a) => ({ value: a.id, label: a.nickname || a.external_user_id || String(a.id) }))}
          />
        </Space>
        {error && <Alert style={{ marginTop: 12 }} type="error" showIcon message={error} />}
        {saveResult && <Alert style={{ marginTop: 12 }} type="success" showIcon message={saveResult} />}
      </Card>

      <Card style={{ borderColor: "#303030" }} title="详情预览">
        {!item ? (
          <Empty description="粘贴微博链接开始采集" />
        ) : (
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="作者">
              {item.author_name}
              {item.user_url && (
                <a href={item.user_url} target="_blank" rel="noreferrer" style={{ marginLeft: 8 }}>
                  主页
                </a>
              )}
            </Descriptions.Item>
            <Descriptions.Item label="类型">
              <Tag color={item.work_type === "video" ? "red" : "blue"}>{item.work_type}</Tag>
              {item.image_urls?.length ? <Tag>{item.image_urls.length} 图</Tag> : null}
              {item.is_long_text ? <Tag>长文</Tag> : null}
              {item.retweeted_note_id ? <Tag>转发</Tag> : null}
            </Descriptions.Item>
            <Descriptions.Item label="正文">
              <Paragraph style={{ whiteSpace: "pre-wrap", marginBottom: 0 }}>{item.content}</Paragraph>
            </Descriptions.Item>
            {item.image_urls?.length > 0 && (
              <Descriptions.Item label="图片">
                <Space wrap>
                  {item.image_urls.map((url) => (
                    <img
                      key={url}
                      src={weiboThumbUrl(url, "orj360")}
                      alt=""
                      style={{ width: 96, height: 96, objectFit: "cover", borderRadius: 6 }}
                      referrerPolicy="no-referrer"
                    />
                  ))}
                </Space>
              </Descriptions.Item>
            )}
            {item.video_url && (
              <Descriptions.Item label="视频直链">
                <Text copyable style={{ fontSize: 12 }}>{item.video_url}</Text>
              </Descriptions.Item>
            )}
            <Descriptions.Item label="互动">
              赞 {item.digg_count} · 评 {item.comment_count} · 转 {item.repost_count}
            </Descriptions.Item>
            <Descriptions.Item label="原链">
              {item.work_url ? (
                <a href={item.work_url} target="_blank" rel="noreferrer">{item.work_url}</a>
              ) : (
                "-"
              )}
            </Descriptions.Item>
          </Descriptions>
        )}
      </Card>
    </div>
  );
}
