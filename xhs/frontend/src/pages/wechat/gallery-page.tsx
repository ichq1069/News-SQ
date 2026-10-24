import { Button, Card, Col, Empty, Form, Input, Modal, Row, Select, Space, Spin, Statistic, Typography, Upload, message } from "antd";
import { DeleteOutlined, LinkOutlined, ReloadOutlined, UploadOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";

import {
  deleteWechatMaterial,
  fetchWechatAccounts,
  fetchWechatMaterials,
  importWechatMaterialFromUrl,
  uploadWechatMaterial,
} from "../../lib/api";
import type { WechatAccount, WechatMaterial } from "../../types";

const { Text, Title } = Typography;

const usageLabels: Record<string, string> = {
  cover: "封面素材",
  content: "正文图片",
  newspic: "小多图",
};

export function WechatGalleryPage() {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [items, setItems] = useState<WechatMaterial[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [urlOpen, setUrlOpen] = useState(false);
  const [urlForm] = Form.useForm<{ url: string; filename: string; usage: string }>();

  const load = async (nextAccountId = accountId) => {
    setLoading(true);
    try {
      const data = await fetchWechatMaterials({ account_id: nextAccountId, media_type: "image", page_size: 100 });
      setItems(data.items);
      setTotal(data.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchWechatAccounts().then(({ items }) => {
      const data = { items: items.filter((item) => item.enabled) };
      setAccounts(data.items);
      const first = data.items[0]?.id;
      if (first) {
        setAccountId(first);
        void load(first);
      }
    });
  }, []);

  const handleUpload = async (file: File) => {
    if (!accountId) {
      message.warning("请先绑定公众号");
      return;
    }
    setUploading(true);
    try {
      await uploadWechatMaterial({ account_id: accountId, usage: "content", file });
      message.success("素材已上传");
      await load();
    } finally {
      setUploading(false);
    }
  };

  const handleImport = async () => {
    if (!accountId) return;
    const values = await urlForm.validateFields();
    setUploading(true);
    try {
      await importWechatMaterialFromUrl({ account_id: accountId, url: values.url, usage: values.usage, filename: values.filename });
      message.success("图片已导入微信素材库");
      setUrlOpen(false);
      urlForm.resetFields();
      await load();
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = (item: WechatMaterial) => {
    Modal.confirm({
      title: "删除素材记录",
      content: `确认删除 ${item.filename || item.media_id}？该操作只移除本系统记录。`,
      onOk: async () => {
        await deleteWechatMaterial(item.id);
        message.success("已删除");
        await load();
      },
    });
  };

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card>
        <Row gutter={[16, 16]} align="middle">
          <Col flex="auto">
            <Space wrap>
              <Select
                style={{ width: 240 }}
                placeholder="选择公众号"
                value={accountId}
                onChange={(value) => { setAccountId(value); void load(value); }}
                options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
              />
              <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
            </Space>
          </Col>
          <Col>
            <Space>
              <Button icon={<LinkOutlined />} onClick={() => setUrlOpen(true)}>从链接导入</Button>
              <Upload
                accept="image/png,image/jpeg,image/gif,image/bmp"
                showUploadList={false}
                beforeUpload={(file) => { void handleUpload(file); return false; }}
              >
                <Button type="primary" icon={<UploadOutlined />} loading={uploading}>上传图片</Button>
              </Upload>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card title={<Title level={4} style={{ margin: 0 }}>公众号图库</Title>} extra={<Statistic value={total} title="图片" valueStyle={{ fontSize: 18 }} />}>
        <Spin spinning={loading}>
          {items.length ? (
            <Row gutter={[16, 16]}>
              {items.map((item) => (
                <Col key={item.id} xs={12} sm={8} md={6} lg={4}>
                  <Card
                    size="small"
                    hoverable
                    styles={{ body: { padding: 10 } }}
                    actions={[<Button key="delete" type="text" danger size="small" icon={<DeleteOutlined />} onClick={() => handleDelete(item)} />]}
                  >
                    {item.wx_url ? (
                      <img src={item.wx_url} alt={item.filename} style={{ width: "100%", height: 120, objectFit: "cover", borderRadius: 8 }} />
                    ) : (
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="无预览" />
                    )}
                    <Text ellipsis style={{ display: "block", marginTop: 8, fontSize: 12 }}>{item.filename || item.media_id}</Text>
                    <Text type="secondary" style={{ fontSize: 11 }}>{usageLabels[item.usage] || item.usage}</Text>
                  </Card>
                </Col>
              ))}
            </Row>
          ) : <Empty description="还没有图片素材" />}
        </Spin>
      </Card>

      <Modal title="从链接导入图片" open={urlOpen} onOk={() => void handleImport()} confirmLoading={uploading} onCancel={() => setUrlOpen(false)}>
        <Form form={urlForm} layout="vertical" initialValues={{ usage: "content" }}>
          <Form.Item name="url" label="图片地址" rules={[{ required: true, message: "请填写图片 URL" }]}>
            <Input placeholder="https://..." />
          </Form.Item>
          <Form.Item name="filename" label="文件名"><Input placeholder="可选" /></Form.Item>
          <Form.Item name="usage" label="用途">
            <Select options={[
              { value: "content", label: "正文图片（返回 URL）" },
              { value: "cover", label: "封面素材（永久 media_id）" },
              { value: "newspic", label: "小多图（永久 media_id）" },
            ]} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
