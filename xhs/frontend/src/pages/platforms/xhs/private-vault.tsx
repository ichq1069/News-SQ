import { DeleteOutlined, UndoOutlined } from "@ant-design/icons";
import { Button, Drawer, Empty, Image, Popconfirm, Space, Spin, Typography, message } from "antd";
import { useEffect, useState } from "react";

import { deleteNoteAsset, fetchPrivateAssets, setAssetPrivate } from "../../../lib/api";
import { thumbMediaUrl } from "../../../lib/media";
import type { PrivateAsset } from "../../../types";

const { Text } = Typography;

export function PrivateVault({
  open,
  onClose,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onChanged?: () => void;
}) {
  const [items, setItems] = useState<PrivateAsset[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [workingId, setWorkingId] = useState<number | null>(null);

  async function load() {
    setIsLoading(true);
    try {
      const r = await fetchPrivateAssets(1, 200);
      setItems(r.items);
    } catch {
      message.error("私密库加载失败");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    if (open) void load();
  }, [open]);

  async function restore(asset: PrivateAsset) {
    setWorkingId(asset.id);
    try {
      await setAssetPrivate(asset.id, false);
      setItems((list) => list.filter((item) => item.id !== asset.id));
      message.success("已移出私密库");
      onChanged?.();
    } catch {
      message.error("移出失败");
    } finally {
      setWorkingId(null);
    }
  }

  async function remove(asset: PrivateAsset) {
    setWorkingId(asset.id);
    try {
      await deleteNoteAsset(asset.note_id, asset.id);
      setItems((list) => list.filter((item) => item.id !== asset.id));
      message.success("已移入回收站");
      onChanged?.();
    } catch {
      message.error("删除失败");
    } finally {
      setWorkingId(null);
    }
  }

  return (
    <Drawer
      title="私密库"
      width={760}
      open={open}
      onClose={onClose}
      extra={<Button onClick={() => void load()} loading={isLoading}>刷新</Button>}
    >
      <Text type="secondary">私密素材不会出现在内容库列表中，仅在此处可见。</Text>
      {isLoading ? (
        <div style={{ textAlign: "center", padding: 48 }}><Spin /></div>
      ) : items.length === 0 ? (
        <Empty description="暂无私密素材" style={{ marginTop: 48 }} />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 12, marginTop: 16 }}>
          {items.map((asset) => (
            <div key={asset.id} style={{ background: "#1f1f1f", borderRadius: 8, overflow: "hidden" }}>
              <Image
                src={thumbMediaUrl(asset.url, "xhs", 480)}
                width="100%"
                height={160}
                style={{ objectFit: "cover" }}
                preview={{ src: asset.url }}
              />
              <div style={{ padding: 8 }}>
                <Text ellipsis style={{ fontSize: 12, display: "block" }} title={asset.note_title}>
                  {asset.note_title || "未命名"}
                </Text>
                <Space size={4} style={{ marginTop: 6 }}>
                  <Button size="small" icon={<UndoOutlined />} loading={workingId === asset.id} onClick={() => void restore(asset)}>
                    移出
                  </Button>
                  <Popconfirm title="删除这张图片？" description="删除后可在回收站恢复" onConfirm={() => void remove(asset)}>
                    <Button size="small" danger icon={<DeleteOutlined />} loading={workingId === asset.id} />
                  </Popconfirm>
                </Space>
              </div>
            </div>
          ))}
        </div>
      )}
    </Drawer>
  );
}
