import { Drawer, Space, Tabs, Tag, Typography } from "antd";

const { Text, Title } = Typography;

export type DraftPreviewArticle = {
  title: string;
  author?: string;
  digest?: string;
  html: string;
  imageCount?: number;
  hiddenImageCount?: number;
};

type Props = {
  open: boolean;
  onClose: () => void;
  articles: DraftPreviewArticle[];
  modeLabel: string;
};

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function documentHtml(article: DraftPreviewArticle): string {
  const title = escapeHtml(article.title || "未命名");
  const author = escapeHtml(article.author || "");
  const digest = escapeHtml(article.digest || "");
  const meta = [author, digest].filter(Boolean).join(" · ");
  return `<!doctype html><html><head><meta charset="utf-8" /><style>
    body{margin:0;padding:22px 18px 48px;background:#fff;color:#222;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;font-size:16px;line-height:1.8;}
    h1{font-size:22px;line-height:1.4;margin:0 0 10px;font-weight:600;}
    .meta{color:#999;font-size:13px;margin:0 0 20px;}
    .content{font-size:16px;line-height:1.8;word-break:break-word;}
    .content p{margin:0 0 16px;}
    .content img{max-width:100%;height:auto;}
    .content table{width:100%;border-collapse:collapse;table-layout:fixed;}
    .content td{padding:0;}
    .content section{overflow-x:auto;}
    .content hr{border:none;border-top:1px solid #e5e7eb;margin:24px 0;}
  </style></head><body><h1>${title}</h1>${meta ? `<p class="meta">${meta}</p>` : ""}<div class="content">${article.html || "<p style='color:#999;'>正文为空</p>"}</div></body></html>`;
}

function PhoneFrame({ article }: { article: DraftPreviewArticle }) {
  return (
    <Space direction="vertical" size={10} style={{ width: "100%", alignItems: "center" }}>
      <div style={{ width: 375, maxWidth: "100%", border: "10px solid #101010", borderRadius: 34, overflow: "hidden", background: "#fff", boxShadow: "0 18px 40px rgba(0,0,0,0.18)" }}>
        <div style={{ height: 32, background: "#f7f7f7", display: "flex", alignItems: "center", justifyContent: "center", color: "#999", fontSize: 11 }}>
          公众号文章预览
        </div>
        <iframe
          title={`预览-${article.title || "未命名"}`}
          sandbox=""
          srcDoc={documentHtml(article)}
          style={{ width: "100%", height: 600, border: 0, display: "block", background: "#fff" }}
        />
      </div>
      <Space wrap>
        {article.imageCount ? <Tag>共 {article.imageCount} 张图片</Tag> : null}
        {article.hiddenImageCount ? <Tag color="blue">其余 {article.hiddenImageCount} 张在正文中隐藏</Tag> : null}
      </Space>
    </Space>
  );
}

export function DraftPreviewDrawer({ open, onClose, articles, modeLabel }: Props) {
  return (
    <Drawer title="在线预览" open={open} onClose={onClose} width={560} destroyOnClose>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <div>
          <Title level={5} style={{ margin: 0 }}>{modeLabel}</Title>
          <Text type="secondary">预览使用手机宽度，提交微信后以微信实际排版为准。</Text>
        </div>
        {articles.length > 1 ? (
          <Tabs
            items={articles.map((article, index) => ({
              key: String(index),
              label: `第 ${index + 1} 篇`,
              children: <PhoneFrame article={article} />,
            }))}
          />
        ) : (
          <PhoneFrame article={articles[0] || { title: "", html: "" }} />
        )}
      </Space>
    </Drawer>
  );
}
