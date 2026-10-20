import { DownloadOutlined, LinkOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  Button,
  Card,
  Col,
  Empty,
  Image,
  Input,
  message,
  Pagination,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
} from "antd";
import axios from "axios";
import { useCallback, useEffect, useState } from "react";
import { weiboThumbUrl } from "../../../lib/image-url";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchSavedNotes } from "../../../lib/api";
import type { SavedNote } from "../../../types";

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

function rawField(raw: Record<string, unknown> | undefined, key: string): unknown {
  return raw?.[key];
}

export function WeiboWorksPage() {
  const [notes, setNotes] = useState<SavedNote[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(12);
  const [keyword, setKeyword] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  const load = useCallback(async () => {
    setIsLoading(true);
    try {
      const result = await fetchSavedNotes({ platform: "weibo", q: keyword || undefined, page, page_size: pageSize });
      setNotes(result.items);
      setTotal(result.total);
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setIsLoading(false);
    }
  }, [keyword, page, pageSize]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div style={{ maxWidth: 1280 }}>
      <PageHeader
        eyebrow="WEIBO WORKS"
        title="微博作品"
        description="浏览已入库的微博图文与视频作品（platform=weibo）"
        action={
          <Space>
            <Input.Search
              placeholder="搜索正文/作者"
              allowClear
              style={{ width: 240 }}
              onSearch={(value) => {
                setKeyword(value);
                setPage(1);
              }}
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      />

      {isLoading ? (
        <div style={{ textAlign: "center", padding: 64 }}>
          <Spin />
        </div>
      ) : notes.length === 0 ? (
        <Empty description="暂无微博作品，可从主页/关键词/链接采集页入库" />
      ) : (
        <>
          <Row gutter={[16, 16]}>
            {notes.map((note) => {
              const raw = note.raw_json as Record<string, unknown> | undefined;
              const workUrl = (rawField(raw, "work_url") as string) || "";
              const digg = Number(rawField(raw, "digg_count") ?? 0);
              const comments = Number(rawField(raw, "comment_count") ?? 0);
              const reposts = Number(rawField(raw, "repost_count") ?? 0);
              const workType = (rawField(raw, "work_type") as string) || "";
              const images = (note.assets || [])
                .filter((a) => a.asset_type === "image" || !a.asset_type)
                .sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0))
                .map((a) => a.url || a.download_url || "")
                .filter(Boolean);
              const videoAsset = note.assets?.find((a) => a.asset_type === "video");
              return (
                <Col key={note.id} xs={24} sm={12} md={8} lg={6}>
                  <Card
                    size="small"
                    style={{ borderColor: "#303030", height: "100%" }}
                    cover={
                      note.cover_url ? (
                        <img
                          src={weiboThumbUrl(note.cover_url || "", "orj360")}
                          alt=""
                          style={{ width: "100%", height: 160, objectFit: "cover" }}
                          referrerPolicy="no-referrer"
                          onError={(e) => { const original = note.cover_url || ""; if (e.currentTarget.src !== original) e.currentTarget.src = original; }}
                        />
                      ) : (
                        <div style={{ height: 160, background: "#1c1c1c", display: "flex", alignItems: "center", justifyContent: "center", color: "#555" }}>无封面</div>
                      )
                    }
                    actions={
                      workUrl
                        ? [
                            <a key="link" href={workUrl} target="_blank" rel="noreferrer" title="原微博">
                              <LinkOutlined />
                            </a>,
                            videoAsset ? (
                              <a key="video" href={videoAsset.url} target="_blank" rel="noreferrer" title="视频直链">
                                <DownloadOutlined />
                              </a>
                            ) : (
                              <span key="novideo" title="无视频">
                                <DownloadOutlined style={{ opacity: 0.25 }} />
                              </span>
                            ),
                          ]
                        : undefined
                    }
                  >
                    <Card.Meta
                      title={
                        <Space size={4} wrap>
                          {workType && <Tag color={workType === "video" ? "red" : "blue"}>{workType}</Tag>}
                          <Text style={{ fontSize: 13 }} ellipsis>{note.author_name || "未知作者"}</Text>
                        </Space>
                      }
                      description={
                        <>
                          <Paragraph ellipsis={{ rows: 3 }} style={{ minHeight: 54, marginBottom: 8, fontSize: 12 }}>
                            {note.content || note.title}
                          </Paragraph>
                          {images.length > 0 && (
                            <Image.PreviewGroup>
                              <Space wrap size={4}>
                                {images.slice(0, 4).map((url, index) => (
                                  <Image
                                    key={`${url}-${index}`}
                                    src={url}
                                    width={44}
                                    height={44}
                                    style={{ objectFit: "cover", borderRadius: 4 }}
                                    preview={false}
                                  />
                                ))}
                                {images.length > 4 && <Tag>+{images.length - 4}</Tag>}
                              </Space>
                            </Image.PreviewGroup>
                          )}
                          <div style={{ marginTop: 8, fontSize: 11, color: "#888" }}>
                            赞 {digg} · 评 {comments} · 转 {reposts}
                          </div>
                        </>
                      }
                    />
                  </Card>
                </Col>
              );
            })}
          </Row>
          <div style={{ textAlign: "center", marginTop: 20 }}>
            <Pagination
              current={page}
              pageSize={pageSize}
              total={total}
              showSizeChanger
              showTotal={(t) => `共 ${t} 条`}
              onChange={(p, ps) => {
                setPage(p);
                setPageSize(ps);
              }}
            />
          </div>
        </>
      )}
    </div>
  );
}
