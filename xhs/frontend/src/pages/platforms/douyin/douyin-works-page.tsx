import { InboxOutlined, PlayCircleOutlined, ReloadOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Empty, Image, message, Modal, Pagination, Select, Space, Spin, Tag, Typography } from "antd";
import axios from "axios";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { PageHeader } from "../../../components/layout/app-shell";
import { fetchDouyinAccounts, fetchDouyinStoredWorks, resolveDouyinWorkMedia } from "../../../lib/api";
import type { DouyinAccount, DouyinStoredWork } from "../../../types";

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

const PAGE_SIZE = 20;

export function DouyinWorksPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [items, setItems] = useState<DouyinStoredWork[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);

  const [accounts, setAccounts] = useState<DouyinAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>(undefined);
  const [workType, setWorkType] = useState<string>("");

  // video play modal
  const [playOpen, setPlayOpen] = useState(false);
  const [playWork, setPlayWork] = useState<DouyinStoredWork | null>(null);
  const [videoSrc, setVideoSrc] = useState("");
  const [videoLoading, setVideoLoading] = useState(false);
  const [videoError, setVideoError] = useState("");

  const load = useCallback(
    async (targetPage: number) => {
      setIsLoading(true);
      try {
        const res = await fetchDouyinStoredWorks({ page: targetPage, page_size: PAGE_SIZE, work_type: workType });
        setItems(res.items);
        setTotal(res.total);
      } catch (caught) {
        message.error(errText(caught));
      } finally {
        setIsLoading(false);
      }
    },
    [workType]
  );

  useEffect(() => {
    void load(page);
  }, [page, load]);

  useEffect(() => {
    void (async () => {
      try {
        const list = await fetchDouyinAccounts();
        setAccounts(list);
        if (list.length > 0) {
          setAccountId((prev) => prev ?? list[0].id);
        }
      } catch (caught) {
        message.error(errText(caught));
      }
    })();
  }, []);

  const accountOptions = useMemo(
    () => accounts.map((a) => ({ value: a.id, label: a.nickname || a.external_user_id || `#${a.id}` })),
    [accounts]
  );

  useEffect(() => {
    const fromQuery = Number(searchParams.get("page"));
    if (fromQuery && fromQuery >= 1) {
      setPage(fromQuery);
    }
  }, [searchParams]);

  async function openPlay(work: DouyinStoredWork) {
    if (!accountId) {
      message.warning("没有可用账号，无法解析视频地址。请先在「账号」页添加登录态。");
      return;
    }
    setPlayWork(work);
    setPlayOpen(true);
    setVideoSrc("");
    setVideoLoading(true);
    setVideoError("");
    try {
      const resolved = await resolveDouyinWorkMedia({ account_id: accountId, url: work.work_url });
      if (resolved?.video_url) {
        setVideoSrc(resolved.video_url);
      } else {
        setVideoError("未能解析出有效视频地址");
      }
    } catch (caught) {
      setVideoError(errText(caught));
    } finally {
      setVideoLoading(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Spider Douyin"
        title="抖音作品"
        description="已入库的抖音作品。视频源可能过期，点击播放时会重新解析。"
        action={
          <Button icon={<ReloadOutlined />} onClick={() => void load(page)} loading={isLoading}>
            刷新
          </Button>
        }
      />

      <div style={{ marginBottom: 16, display: "flex", alignItems: "center", gap: 8 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>
          类型
        </Text>
        <Select
          value={workType}
          onChange={(value) => {
            setWorkType(value);
            setPage(1);
          }}
          options={[
            { value: "", label: "全部" },
            { value: "video", label: "视频" },
            { value: "images", label: "图文" },
          ]}
          style={{ minWidth: 120 }}
        />
      </div>

      {accounts.length === 0 ? (
        <Alert
          type="warning"
          showIcon
          message="还没有可用账号，视频无法解析。请先在「账号」页添加登录态。"
          action={
            <Button size="small" type="link" onClick={() => navigate("/platforms/douyin/accounts")}>
              去添加
            </Button>
          }
          style={{ marginBottom: 16 }}
        />
      ) : (
        <div style={{ marginBottom: 16, display: "flex", alignItems: "center", gap: 8 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            解析账号
          </Text>
          <Select
            value={accountId}
            onChange={setAccountId}
            options={accountOptions}
            style={{ minWidth: 200 }}
            suffixIcon={<UserOutlined />}
          />
        </div>
      )}

      {isLoading ? (
        <Spin />
      ) : items.length === 0 ? (
        <Empty
          description="还没有抖音作品"
          image={Empty.PRESENTED_IMAGE_SIMPLE}
        >
          <Space direction="vertical">
            <Text type="secondary">去「主页采集」或「关键词采集」入库作品。</Text>
            <Button type="primary" icon={<InboxOutlined />} onClick={() => navigate("/platforms/douyin/crawl")}>
              去采集
            </Button>
          </Space>
        </Empty>
      ) : (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 16, marginBottom: 16 }}>
            {items.map((work) => {
              const cover = work.cover_url || (work.image_urls ?? [])[0];
              const isVideo = work.work_type === "video";
              return (
                <Card
                  key={work.id}
                  size="small"
                  style={{ borderColor: "#303030" }}
                  styles={{ body: { padding: 12 } }}
                  cover={
                    cover ? (
                      <div style={{ position: "relative", aspectRatio: "3/4", background: "#1f1f1f", overflow: "hidden" }}>
                        <Image src={cover} alt={work.title || "抖音作品"} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                        {isVideo ? (
                          <div
                            onClick={() => void openPlay(work)}
                            style={{
                              position: "absolute",
                              inset: 0,
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              background: "rgba(0,0,0,0.35)",
                              cursor: "pointer",
                            }}
                          >
                            <PlayCircleOutlined style={{ fontSize: 42, color: "#fff" }} />
                          </div>
                        ) : null}
                      </div>
                    ) : (
                      <div style={{ aspectRatio: "3/4", background: "#262626", display: "flex", alignItems: "center", justifyContent: "center", color: "rgba(255,255,255,0.25)" }}>
                        无封面
                      </div>
                    )
                  }
                >
                  <Paragraph ellipsis={{ rows: 2 }} style={{ color: "rgba(255,255,255,0.88)", marginBottom: 8 }}>
                    {work.title || work.content || "(无标题)"}
                  </Paragraph>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <Text type="secondary" ellipsis style={{ fontSize: 12, maxWidth: "55%" }}>
                      {work.author_name || "未知作者"}
                    </Text>
                    {isVideo ? (
                      <Tag color="blue" style={{ margin: 0 }}>
                        视频
                      </Tag>
                    ) : (
                      <Tag style={{ margin: 0 }}>图文</Tag>
                    )}
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", marginTop: 8 }}>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      赞 {work.digg_count ?? 0} · 评 {work.comment_count ?? 0}
                    </Text>
                    {work.work_url ? (
                      <a href={work.work_url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>
                        打开原链
                      </a>
                    ) : null}
                  </div>
                </Card>
              );
            })}
          </div>

          <div style={{ display: "flex", justifyContent: "center" }}>
            <Pagination
              current={page}
              pageSize={PAGE_SIZE}
              total={total}
              onChange={setPage}
              showSizeChanger={false}
              showTotal={(t) => `共 ${t} 条`}
            />
          </div>
        </>
      )}

      <Modal title={playWork?.title || "抖音视频"} open={playOpen} onCancel={() => setPlayOpen(false)} footer={null} width={720}>
        {videoLoading ? (
          <div style={{ textAlign: "center", padding: 40 }}>
            <Spin tip="正在解析视频地址…" />
          </div>
        ) : videoError ? (
          <Alert type="error" showIcon message="播放失败" description={videoError} />
        ) : videoSrc ? (
          <video src={videoSrc} controls autoPlay style={{ width: "100%", maxHeight: "70vh", background: "#000", borderRadius: 8 }} />
        ) : null}
      </Modal>
    </div>
  );
}
