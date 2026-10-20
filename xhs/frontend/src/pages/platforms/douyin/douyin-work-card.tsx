import { PlayCircleOutlined } from "@ant-design/icons";
import { Card, Image, Tag, Typography } from "antd";

import type { DouyinStoredWork, DouyinWorkRow } from "../../../types";

const { Text, Paragraph } = Typography;

type DouyinWorkLike = {
  title?: string | null;
  content?: string | null;
  author_name?: string | null;
  work_type?: string | null;
  cover_url?: string | null;
  image_urls?: string[] | null;
  video_url?: string | null;
  digg_count?: number | null;
  comment_count?: number | null;
  collect_count?: number | null;
  share_count?: number | null;
};

type DouyinWorkCardProps = {
  work: DouyinWorkLike;
  extra?: React.ReactNode;
  onPlayVideo?: () => void;
};

function coverOf(work: DouyinWorkLike): string | undefined {
  if (work.cover_url) {
    return work.cover_url;
  }
  const first = (work.image_urls ?? [])[0];
  return first || undefined;
}

export function DouyinWorkCard({ work, extra, onPlayVideo }: DouyinWorkCardProps) {
  const cover = coverOf(work);
  const isVideo = work.work_type === "video";
  const images = (work.image_urls ?? []).filter(Boolean);

  return (
    <Card
      size="small"
      style={{ borderColor: "#303030" }}
      styles={{ body: { padding: 12 } }}
      extra={extra}
      cover={
        cover ? (
          <div style={{ position: "relative", aspectRatio: "3/4", background: "#1f1f1f", overflow: "hidden" }}>
            <Image
              src={cover}
              alt={work.title || "抖音作品"}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
              preview={{ mask: false }}
            />
            {isVideo && onPlayVideo ? (
              <div
                onClick={onPlayVideo}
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
          <div
            style={{
              aspectRatio: "3/4",
              background: "#262626",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "rgba(255,255,255,0.25)",
            }}
          >
            无封面
          </div>
        )
      }
    >
      <Paragraph ellipsis={{ rows: 2 }} style={{ color: "rgba(255,255,255,0.88)", marginBottom: 8 }}>
        {work.title || work.content || "(无标题)"}
      </Paragraph>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
        {isVideo ? (
          <Tag color="blue" style={{ margin: 0 }}>
            视频
          </Tag>
        ) : images.length > 1 ? (
          <Tag color="geekblue" style={{ margin: 0 }}>
            图集 {images.length}
          </Tag>
        ) : (
          <Tag style={{ margin: 0 }}>图文</Tag>
        )}
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <Text type="secondary" ellipsis style={{ fontSize: 12, maxWidth: "55%" }}>
          {work.author_name || "未知作者"}
        </Text>
        <Text type="secondary" style={{ fontSize: 12, whiteSpace: "nowrap" }}>
          赞 {work.digg_count ?? 0} · 评 {work.comment_count ?? 0}
        </Text>
      </div>
    </Card>
  );
}
