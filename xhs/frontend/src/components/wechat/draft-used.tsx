import {
  Button,
  Card,
  Col,
  Empty,
  Pagination,
  Row,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import { ReloadOutlined, UndoOutlined } from "@ant-design/icons";
import { useCallback, useEffect, useState } from "react";

import {
  deleteWechatUsedImage,
  fetchWechatAccounts,
  fetchWechatUsedImages,
} from "../../lib/api";
import { wechatImageUrl } from "../../lib/image-url";
import type { WechatAccount, WechatUsedImage } from "../../types";

const { Text, Title } = Typography;

type DraftUsedProps = {
  onChange?: () => void;
};

export function WechatDraftUsed({ onChange }: DraftUsedProps) {
  const [accounts, setAccounts] = useState<WechatAccount[]>([]);
  const [accountId, setAccountId] = useState<number>();
  const [items, setItems] = useState<WechatUsedImage[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void fetchWechatAccounts().then((data) => setAccounts(data.items));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchWechatUsedImages({ account_id: accountId, page, page_size: 24 });
      setItems(data.items);
      setTotal(data.total);
    } finally {
      setLoading(false);
    }
  }, [accountId, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRemove = async (row: WechatUsedImage) => {
    await deleteWechatUsedImage(row.id);
    message.success("已移回素材池");
    await load();
    onChange?.();
  };

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Row gutter={[12, 12]} align="middle">
          <Col>
            <Select
              style={{ minWidth: 180 }}
              placeholder="全部公众号"
              allowClear
              value={accountId}
              onChange={(value) => {
                setAccountId(value);
                setPage(1);
              }}
              options={accounts.map((item) => ({ value: item.id, label: item.name || item.app_id }))}
            />
          </Col>
          <Col flex="auto">
            <Text type="secondary">这里记录已用于草稿的图片，移回后可在素材池重新使用。</Text>
          </Col>
          <Col>
            <Space>
              <Tag color="blue">共 {total} 张</Tag>
              <Button icon={<ReloadOutlined />} onClick={() => void load()}>刷新</Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Card title={<Title level={5} style={{ margin: 0 }}>已入稿库</Title>}>
        <Spin spinning={loading}>
          {items.length ? (
            <>
              <Row gutter={[12, 12]}>
                {items.map((item) => (
                  <Col key={item.id} xs={12} sm={8} md={6} lg={4}>
                    <Card
                      size="small"
                      styles={{ body: { padding: 8 } }}
                      cover={
                        <img
                          src={wechatImageUrl(item.preview_url || item.source_url)}
                          alt=""
                          style={{ width: "100%", height: 130, objectFit: "cover" }}
                        />
                      }
                    >
                      <Space direction="vertical" size={4} style={{ width: "100%" }}>
                        <Text ellipsis style={{ maxWidth: "100%" }}>
                          {item.draft_title || `草稿 #${item.draft_id}`}
                        </Text>
                        <Space size={4} wrap>
                          <Tag color={item.is_adopted ? "green" : "default"}>
                            {item.is_adopted ? "已采用" : "未采用"}
                          </Tag>
                          <Tag color={item.draft_status === "submitted" ? "blue" : item.draft_status === "error" ? "red" : "default"}>
                            {item.draft_status}
                          </Tag>
                        </Space>
                        <Button size="small" block icon={<UndoOutlined />} onClick={() => void handleRemove(item)}>
                          移回
                        </Button>
                      </Space>
                    </Card>
                  </Col>
                ))}
              </Row>
              <div style={{ marginTop: 16, textAlign: "right" }}>
                <Pagination current={page} pageSize={24} total={total} onChange={setPage} showSizeChanger={false} />
              </div>
            </>
          ) : (
            <Empty description="暂无已入稿图片" image={Empty.PRESENTED_IMAGE_SIMPLE} />
          )}
        </Spin>
      </Card>
    </Space>
  );
}
