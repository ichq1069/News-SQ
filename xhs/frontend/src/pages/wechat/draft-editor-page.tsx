import {
  Button,
  Card,
  Col,
  Collapse,
  Form,
  Input,
  Modal,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import { ArrowDownOutlined, ArrowLeftOutlined, ArrowUpOutlined, DeleteOutlined, PictureOutlined, PlusOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { DraftBlockEditor } from "../../components/wechat/draft-block-editor";
import { DraftPreviewDrawer, type DraftPreviewArticle } from "../../components/wechat/draft-preview";
import {
  blocksToHtml,
  htmlToBlocks,
  singleMultiHtml,
  type DraftBlock,
  type DraftImage,
} from "../../components/wechat/draft-blocks";
import { WechatImagePicker, type PickedWechatImage } from "../../components/wechat/image-picker";
import {
  fetchWechatDraft,
  previewWechatDraft,
  publishWechatDraft,
  updateWechatDraft,
} from "../../lib/api";
import { wechatImageUrl } from "../../lib/image-url";
import type { WechatDraft, WechatDraftArticle } from "../../types";

const { Title, Text, Paragraph } = Typography;

const MODE_LABELS: Record<string, string> = {
  news: "文章模式",
  newspic: "图集模式",
  single_multi: "单（多图）模式",
};

type EditorArticle = {
  title: string;
  author: string;
  digest: string;
  content_html: string;
  thumb_media_id: string;
  content_source_url: string;
  image_media_ids: string[];
  image_urls: string[];
  blocks: DraftBlock[];
};

type PickingTarget = {
  index: number;
  usage: "cover" | "newspic" | "content";
  blockId?: string;
  multiple?: boolean;
};

function toEditor(article: WechatDraftArticle): EditorArticle {
  const mediaIds = article.image_media_ids || [];
  const urls = (article.image_urls || []).map(wechatImageUrl);
  const blocks = (article.blocks?.length ? article.blocks : htmlToBlocks(article.content_html)).map((block) =>
    block.images?.length
      ? { ...block, images: block.images.map((image) => ({ ...image, url: wechatImageUrl(image.url) })) }
      : block,
  );
  return {
    title: article.title,
    author: article.author,
    digest: article.digest,
    content_html: article.content_html,
    thumb_media_id: article.thumb_media_id,
    content_source_url: article.content_source_url,
    image_media_ids: mediaIds,
    image_urls: mediaIds.map((_, index) => urls[index] || ""),
    blocks,
  };
}

function emptyArticle(): EditorArticle {
  return {
    title: "",
    author: "",
    digest: "",
    content_html: "",
    thumb_media_id: "",
    content_source_url: "",
    image_media_ids: [],
    image_urls: [],
    blocks: [],
  };
}

function toDraftImage(item: PickedWechatImage): DraftImage {
  return { mediaId: item.mediaId, url: item.wxUrl, caption: "" };
}

function mergeImages(current: DraftImage[], items: DraftImage[]): DraftImage[] {
  const seen = new Set(current.map((item) => item.mediaId || item.url));
  const next = [...current];
  for (const item of items) {
    const key = item.mediaId || item.url;
    if (!key || seen.has(key)) continue;
    seen.add(key);
    next.push(item);
  }
  return next;
}

export function WechatDraftEditorPage() {
  const { draftId } = useParams();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<WechatDraft | null>(null);
  const [articles, setArticles] = useState<EditorArticle[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [picking, setPicking] = useState<PickingTarget | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [sendPreviewOpen, setSendPreviewOpen] = useState(false);
  const [previewForm] = Form.useForm<{ openid: string }>();

  const id = Number(draftId);

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchWechatDraft(id);
      setDraft(data);
      setArticles(data.articles.length ? data.articles.map(toEditor) : [emptyArticle()]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [id]);

  const isNews = draft?.article_type === "news";
  const isNewspic = draft?.article_type === "newspic";
  const isSingleMulti = draft?.article_type === "single_multi";
  const modeLabel = MODE_LABELS[draft?.article_type || "news"] || "文章模式";

  const payloadArticles = useMemo(() => {
    if (!draft) return [];
    return articles.map((article) => {
      if (isNews) {
        return {
          title: article.title,
          author: article.author,
          digest: article.digest,
          content_html: blocksToHtml(article.blocks) || article.content_html,
          thumb_media_id: article.thumb_media_id,
          content_source_url: article.content_source_url,
          need_open_comment: true,
          blocks: article.blocks,
        };
      }
      return {
        title: article.title,
        content_html: article.content_html,
        image_media_ids: article.image_media_ids,
        image_urls: article.image_urls,
        need_open_comment: true,
      };
    });
  }, [articles, draft, isNews]);

  const previewArticles = useMemo<DraftPreviewArticle[]>(() => {
    if (isNews) {
      return articles.map((article) => ({
        title: article.title,
        author: article.author,
        digest: article.digest,
        html: blocksToHtml(article.blocks) || article.content_html,
      }));
    }
    return articles.map((article) => {
      const images = article.image_media_ids.map((mediaId, index) => ({
        mediaId,
        url: article.image_urls[index] || "",
      }));
      if (isSingleMulti) {
        return {
          title: article.title,
          html: singleMultiHtml(images, article.content_html),
          imageCount: images.length,
          hiddenImageCount: Math.max(0, images.length - 1),
        };
      }
      return {
        title: article.title,
        html: blocksToHtml([{ id: "preview-grid", type: "grid", images, columns: 3 }]),
        imageCount: images.length,
      };
    });
  }, [articles, isNews, isSingleMulti]);

  const save = async (submit: boolean) => {
    if (!draft) return;
    setSaving(true);
    try {
      const updated = await updateWechatDraft(draft.id, {
        account_id: draft.account_id,
        article_type: draft.article_type,
        articles: payloadArticles,
        submit,
      });
      setDraft(updated);
      message.success(submit ? "已提交到微信草稿箱" : "已保存");
    } finally {
      setSaving(false);
    }
  };

  const updateArticle = (index: number, patch: Partial<EditorArticle>) => {
    setArticles((current) => current.map((item, position) => (position === index ? { ...item, ...patch } : item)));
  };

  const pickBlockImages = (index: number, blockId: string, multiple: boolean) => {
    setPicking({ index, usage: "content", blockId, multiple });
  };

  const applyPicked = (items: PickedWechatImage[]) => {
    if (!picking || !items.length) return;
    const index = picking.index;
    const article = articles[index];

    if (picking.blockId) {
      const picked = items.map(toDraftImage).filter((item) => item.url);
      const blocks = article.blocks.map((block) => {
        if (block.id !== picking.blockId) return block;
        const images = block.type === "image" ? picked.slice(0, 1) : mergeImages(block.images || [], picked);
        return { ...block, images };
      });
      updateArticle(index, { blocks, content_html: blocksToHtml(blocks) });
      setPicking(null);
      return;
    }

    if (picking.usage === "newspic") {
      const pairs = items
        .filter((item) => item.mediaId)
        .map((item) => ({ mediaId: item.mediaId, url: item.wxUrl }));
      const seenMedia = new Set(article.image_media_ids);
      const nextMedia: string[] = [];
      const nextUrls: string[] = [];
      pairs.forEach((item) => {
        if (seenMedia.has(item.mediaId)) return;
        seenMedia.add(item.mediaId);
        nextMedia.push(item.mediaId);
        nextUrls.push(item.url || "");
      });
      const limit = 20;
      updateArticle(index, {
        image_media_ids: [...article.image_media_ids, ...nextMedia].slice(0, limit),
        image_urls: [...article.image_urls, ...nextUrls].slice(0, limit),
      });
      setPicking(null);
      return;
    }

    if (picking.usage === "content") {
      const newBlocks: DraftBlock[] = items
        .filter((item) => item.wxUrl)
        .map((item) => ({
          id: `block_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
          type: "image",
          images: [toDraftImage(item)],
        }));
      const blocks = [...article.blocks, ...newBlocks];
      updateArticle(index, { blocks, content_html: blocksToHtml(blocks) });
      setPicking(null);
      return;
    }

    const first = items[0];
    updateArticle(index, { thumb_media_id: first.mediaId });
    setPicking(null);
  };

  const removeMultiImage = (index: number, imageIndex: number) => {
    const article = articles[index];
    updateArticle(index, {
      image_media_ids: article.image_media_ids.filter((_, position) => position !== imageIndex),
      image_urls: article.image_urls.filter((_, position) => position !== imageIndex),
    });
  };

  const moveMultiImage = (index: number, imageIndex: number, offset: number) => {
    const article = articles[index];
    const target = imageIndex + offset;
    if (target < 0 || target >= article.image_media_ids.length) return;
    const media = [...article.image_media_ids];
    const urls = [...article.image_urls];
    [media[imageIndex], media[target]] = [media[target], media[imageIndex]];
    [urls[imageIndex], urls[target]] = [urls[target], urls[imageIndex]];
    updateArticle(index, { image_media_ids: media, image_urls: urls });
  };

  if (loading || !draft) {
    return <Card><Spin /></Card>;
  }

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Card
        title={
          <Space wrap>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/drafts")} />
            <Title level={4} style={{ margin: 0 }}>{draft.title || "未命名草稿"}</Title>
            <Tag>{modeLabel}</Tag>
            <Tag color={draft.status === "published" ? "green" : draft.status === "failed" ? "red" : "blue"}>{draft.status}</Tag>
          </Space>
        }
        extra={
          <Space wrap>
            <Button loading={saving} onClick={() => void save(false)}>保存</Button>
            <Button loading={saving} type="primary" onClick={() => void save(true)}>提交草稿</Button>
            <Button onClick={() => setPreviewOpen(true)}>在线预览</Button>
            <Button onClick={() => setSendPreviewOpen(true)}>发送微信预览</Button>
            <Button
              danger
              onClick={() =>
                Modal.confirm({
                  title: "发布到公众号",
                  content: "发布后不可撤回，确认继续？",
                  onOk: async () => {
                    const result = await publishWechatDraft(draft.id);
                    message.success(`已提交发布，状态：${result.status}`);
                    await load();
                  },
                })
              }
            >
              发布
            </Button>
          </Space>
        }
      >
        {draft.wx_error_message ? <Paragraph type="danger">微信返回：{draft.wx_error_message}</Paragraph> : null}
        {draft.published_url ? <Paragraph>已发布：<a href={draft.published_url} target="_blank" rel="noreferrer">{draft.published_url}</a></Paragraph> : null}
        <Text type="secondary">账号 ID {draft.account_id} · media_id {draft.media_id || "未提交"}</Text>
      </Card>

      {articles.map((article, index) => (
        <Card
          key={index}
          title={`${modeLabel} ${index + 1}`}
          extra={
            isNews && articles.length > 1 ? (
              <Button
                danger
                size="small"
                icon={<DeleteOutlined />}
                onClick={() => setArticles((current) => current.filter((_, position) => position !== index))}
              >
                移除
              </Button>
            ) : null
          }
        >
          <Form layout="vertical">
            <Row gutter={16}>
              <Col span={isNews ? 12 : 24}>
                <Form.Item label="标题">
                  <Input value={article.title} maxLength={64} showCount onChange={(event) => updateArticle(index, { title: event.target.value })} />
                </Form.Item>
              </Col>
              {isNews ? (
                <>
                  <Col span={6}>
                    <Form.Item label="作者">
                      <Input value={article.author} maxLength={16} onChange={(event) => updateArticle(index, { author: event.target.value })} />
                    </Form.Item>
                  </Col>
                  <Col span={6}>
                    <Form.Item label="原文链接">
                      <Input value={article.content_source_url} onChange={(event) => updateArticle(index, { content_source_url: event.target.value })} />
                    </Form.Item>
                  </Col>
                  <Col span={24}>
                    <Form.Item label="摘要">
                      <Input.TextArea value={article.digest} maxLength={120} rows={2} showCount onChange={(event) => updateArticle(index, { digest: event.target.value })} />
                    </Form.Item>
                  </Col>
                </>
              ) : null}

              {isNews ? (
                <Col span={24}>
                  <Form.Item label="正文">
                    <DraftBlockEditor
                      blocks={article.blocks}
                      onChange={(blocks) => updateArticle(index, { blocks, content_html: blocksToHtml(blocks) })}
                      onPickImages={(blockId, multiple) => pickBlockImages(index, blockId, multiple)}
                    />
                  </Form.Item>
                  <Collapse
                    size="small"
                    items={[
                      {
                        key: "html",
                        label: "查看生成的 HTML",
                        children: (
                          <Input.TextArea
                            readOnly
                            rows={8}
                            value={blocksToHtml(article.blocks) || article.content_html}
                          />
                        ),
                      },
                    ]}
                  />
                </Col>
              ) : null}

              {!isNews ? (
                <>
                  <Col span={24}>
                    <Form.Item label={isSingleMulti ? "说明文字（可选）" : "说明文字"}>
                      <Input.TextArea
                        value={article.content_html}
                        rows={4}
                        maxLength={20000}
                        showCount
                        onChange={(event) => updateArticle(index, { content_html: event.target.value })}
                      />
                    </Form.Item>
                  </Col>
                  <Col span={24}>
                    <Space direction="vertical" style={{ width: "100%" }} size={10}>
                      <Space wrap>
                        <Button icon={<PlusOutlined />} onClick={() => setPicking({ index, usage: "newspic", multiple: true })}>添加图片</Button>
                        <Text type="secondary">{article.image_media_ids.length} / 20</Text>
                        {isSingleMulti ? <Text type="secondary">第一张图作为封面，其余图片会在正文中隐藏。</Text> : null}
                      </Space>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(120px, 1fr))", gap: 10 }}>
                        {article.image_media_ids.map((mediaId, imageIndex) => {
                          const url = article.image_urls[imageIndex];
                          return (
                            <div key={`${mediaId}-${imageIndex}`} style={{ border: "1px solid #f0f0f0", borderRadius: 8, padding: 8 }}>
                              {url ? (
                                <img src={url} alt={`图片 ${imageIndex + 1}`} style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 6, display: "block" }} />
                              ) : (
                                <div style={{ height: 96, display: "flex", alignItems: "center", justifyContent: "center", background: "#fafafa", borderRadius: 6, color: "#999", fontSize: 12 }}>
                                  {mediaId}
                                </div>
                              )}
                              <Space size={2} style={{ marginTop: 6, width: "100%", justifyContent: "space-between" }}>
                                <Text type="secondary" style={{ fontSize: 12 }}>{imageIndex + 1}</Text>
                                <Space size={0}>
                                  <Button size="small" type="text" icon={<ArrowUpOutlined />} disabled={imageIndex === 0} onClick={() => moveMultiImage(index, imageIndex, -1)} />
                                  <Button size="small" type="text" icon={<ArrowDownOutlined />} disabled={imageIndex === article.image_media_ids.length - 1} onClick={() => moveMultiImage(index, imageIndex, 1)} />
                                  <Button size="small" type="text" danger icon={<DeleteOutlined />} onClick={() => removeMultiImage(index, imageIndex)} />
                                </Space>
                              </Space>
                            </div>
                          );
                        })}
                      </div>
                    </Space>
                  </Col>
                </>
              ) : null}

              {isNews ? (
                <Col span={24}>
                  <Space wrap>
                    <Button icon={<PlusOutlined />} onClick={() => setPicking({ index, usage: "cover" })}>选择封面</Button>
                    <Button icon={<PictureOutlined />} onClick={() => setPicking({ index, usage: "content", multiple: true })}>插入正文图片</Button>
                    <Text type="secondary">当前封面：{article.thumb_media_id || "未选择"}</Text>
                  </Space>
                </Col>
              ) : null}
            </Row>
          </Form>
        </Card>
      ))}

      {isNews && articles.length < 8 ? (
        <Button type="dashed" block icon={<PlusOutlined />} onClick={() => setArticles((current) => [...current, emptyArticle()])}>
          添加文章
        </Button>
      ) : null}

      <WechatImagePicker
        open={Boolean(picking)}
        accountId={draft.account_id}
        usage={picking?.usage || "cover"}
        multiple={picking?.multiple ?? picking?.usage === "newspic"}
        title={picking?.blockId ? "为内容块选择图片" : picking?.usage === "content" ? "插入正文图片" : picking?.usage === "newspic" ? "添加图片" : "选择封面"}
        onCancel={() => setPicking(null)}
        onPick={applyPicked}
      />

      <DraftPreviewDrawer
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        articles={previewArticles}
        modeLabel={modeLabel}
      />

      <Modal
        title="发送到微信预览"
        open={sendPreviewOpen}
        onCancel={() => setSendPreviewOpen(false)}
        onOk={async () => {
          const values = await previewForm.validateFields();
          await previewWechatDraft(draft.id, values.openid);
          message.success("预览已发送");
          setSendPreviewOpen(false);
        }}
      >
        <Form form={previewForm} layout="vertical">
          <Form.Item name="openid" label="接收者 OpenID" rules={[{ required: true, message: "请填写 OpenID" }]}>
            <Input />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
