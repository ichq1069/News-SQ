import {
  Button,
  Card,
  Col,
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
import { ArrowLeftOutlined, DeleteOutlined, PictureOutlined, PlusOutlined } from "@ant-design/icons";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { WechatImagePicker, type PickedWechatImage } from "../../components/wechat/image-picker";
import {
  fetchWechatDraft,
  previewWechatDraft,
  publishWechatDraft,
  updateWechatDraft,
} from "../../lib/api";
import type { WechatDraft, WechatDraftArticle } from "../../types";

const { Title, Text, Paragraph } = Typography;

type EditorArticle = {
  title: string;
  author: string;
  digest: string;
  content_html: string;
  thumb_media_id: string;
  content_source_url: string;
  image_media_ids: string[];
};

function toEditor(article: WechatDraftArticle): EditorArticle {
  return {
    title: article.title,
    author: article.author,
    digest: article.digest,
    content_html: article.content_html,
    thumb_media_id: article.thumb_media_id,
    content_source_url: article.content_source_url,
    image_media_ids: article.image_media_ids || [],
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
  };
}

export function WechatDraftEditorPage() {
  const { draftId } = useParams();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<WechatDraft | null>(null);
  const [articles, setArticles] = useState<EditorArticle[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [picking, setPicking] = useState<{ index: number; usage: "cover" | "newspic" | "content" } | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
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

  const payloadArticles = useMemo(() => {
    if (!draft) return [];
    return articles.map((article) =>
      isNews
        ? {
            title: article.title,
            author: article.author,
            digest: article.digest,
            content_html: article.content_html,
            thumb_media_id: article.thumb_media_id,
            content_source_url: article.content_source_url,
            need_open_comment: true,
          }
        : {
            title: article.title,
            content_html: article.content_html,
            image_media_ids: article.image_media_ids,
            need_open_comment: true,
          }
    );
  }, [articles, draft, isNews]);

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

  const applyPicked = (items: PickedWechatImage[]) => {
    if (!picking || !items.length) return;
    if (picking.usage === "newspic") {
      const mediaIds = items.map((item) => item.mediaId).filter(Boolean);
      setArticles((current) =>
        current.map((item, position) =>
          position === picking.index
            ? { ...item, image_media_ids: [...item.image_media_ids, ...mediaIds].slice(0, 20) }
            : item
        )
      );
      return;
    }
    if (picking.usage === "content") {
      const html = items
        .filter((item) => item.wxUrl)
        .map((item) => `<p style="text-align:center;"><img src="${item.wxUrl}" style="max-width:100%;" /></p>`)
        .join("");
      setArticles((current) =>
        current.map((item, position) =>
          position === picking.index ? { ...item, content_html: `${item.content_html || ""}${html}` } : item
        )
      );
      return;
    }
    const first = items[0];
    updateArticle(picking.index, { thumb_media_id: first.mediaId });
  };

  if (loading || !draft) {
    return <Card><Spin /></Card>;
  }

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Card
        title={
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate("/wechat/drafts")} />
            <Title level={4} style={{ margin: 0 }}>{draft.title || "未命名草稿"}</Title>
            <Tag>{draft.article_type === "newspic" ? "小多图" : "图文"}</Tag>
            <Tag color={draft.status === "published" ? "green" : draft.status === "failed" ? "red" : "blue"}>{draft.status}</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button loading={saving} onClick={() => void save(false)}>保存</Button>
            <Button loading={saving} type="primary" onClick={() => void save(true)}>提交草稿</Button>
            <Button onClick={() => setPreviewOpen(true)}>预览</Button>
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
          title={`${isNews ? "文章" : "小多图"} ${index + 1}`}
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
              <Col span={12}>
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
              <Col span={24}>
                <Form.Item label={isNews ? "正文 HTML" : "说明文字"}>
                  <Input.TextArea
                    value={article.content_html}
                    rows={isNews ? 12 : 4}
                    onChange={(event) => updateArticle(index, { content_html: event.target.value })}
                  />
                </Form.Item>
              </Col>
            </Row>

            {isNews ? (
              <Space wrap>
                <Button icon={<PlusOutlined />} onClick={() => setPicking({ index, usage: "cover" })}>选择封面</Button>
                <Button icon={<PictureOutlined />} onClick={() => setPicking({ index, usage: "content" })}>插入正文图片</Button>
                <Text type="secondary">当前封面：{article.thumb_media_id || "未选择"}</Text>
              </Space>
            ) : (
              <Space direction="vertical" style={{ width: "100%" }}>
                <Space wrap>
                  <Button icon={<PlusOutlined />} onClick={() => setPicking({ index, usage: "newspic" })}>添加图片</Button>
                  <Text type="secondary">{article.image_media_ids.length} / 20</Text>
                </Space>
                {article.image_media_ids.map((mediaId) => (
                  <Tag
                    key={mediaId}
                    closable
                    onClose={() =>
                      updateArticle(index, { image_media_ids: article.image_media_ids.filter((item) => item !== mediaId) })
                    }
                  >
                    {mediaId}
                  </Tag>
                ))}
              </Space>
            )}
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
        multiple={picking?.usage === "newspic"}
        title={picking?.usage === "content" ? "插入正文图片" : picking?.usage === "newspic" ? "添加小多图" : "选择封面"}
        onCancel={() => setPicking(null)}
        onPick={applyPicked}
      />

      <Modal
        title="发送预览"
        open={previewOpen}
        onCancel={() => setPreviewOpen(false)}
        onOk={async () => {
          const values = await previewForm.validateFields();
          await previewWechatDraft(draft.id, values.openid);
          message.success("预览已发送");
          setPreviewOpen(false);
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
