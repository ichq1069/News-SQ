import { Button, Card, Dropdown, Input, InputNumber, Space, Tag, Typography } from "antd";
import { DeleteOutlined, HolderOutlined, PictureOutlined, PlusOutlined } from "@ant-design/icons";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

import {
  BLOCK_LABELS,
  createBlock,
  type DraftBlock,
  type DraftBlockType,
  type DraftImage,
} from "./draft-blocks";

const { Text } = Typography;

type BlockEditorProps = {
  blocks: DraftBlock[];
  onChange: (blocks: DraftBlock[]) => void;
  onPickImages: (blockId: string, multiple: boolean) => void;
};

function SortableBlock({
  block,
  onPatch,
  onRemove,
  onPickImages,
}: {
  block: DraftBlock;
  onPatch: (patch: Partial<DraftBlock>) => void;
  onRemove: () => void;
  onPickImages: (multiple: boolean) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: block.id });
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.6 : 1,
  };
  const images = block.images || [];
  const multiple = block.type !== "image";

  const updateImage = (index: number, patch: Partial<DraftImage>) => {
    onPatch({ images: images.map((image, position) => (position === index ? { ...image, ...patch } : image)) });
  };

  const removeImage = (index: number) => {
    onPatch({ images: images.filter((_, position) => position !== index) });
  };

  return (
    <div ref={setNodeRef} style={style}>
      <Card
        size="small"
        title={
          <Space>
            <Button
              type="text"
              size="small"
              icon={<HolderOutlined />}
              {...attributes}
              {...listeners}
              style={{ cursor: "grab" }}
            />
            <Tag>{BLOCK_LABELS[block.type]}</Tag>
          </Space>
        }
        extra={<Button size="small" danger icon={<DeleteOutlined />} onClick={onRemove}>删除</Button>}
        style={{ marginBottom: 12 }}
      >
        {block.type === "text" ? (
          <Input.TextArea
            rows={4}
            value={block.text || ""}
            placeholder="输入正文，换行会保留"
            onChange={(event) => onPatch({ text: event.target.value })}
          />
        ) : null}

        {block.type === "raw_html" ? (
          <Input.TextArea
            rows={8}
            value={block.html || ""}
            placeholder="粘贴原始 HTML"
            onChange={(event) => onPatch({ html: event.target.value })}
          />
        ) : null}

        {block.type === "divider" ? <Text type="secondary">在正文中插入一条分割线</Text> : null}

        {block.type === "spacer" ? (
          <Space>
            <Text type="secondary">高度</Text>
            <InputNumber
              min={4}
              max={200}
              value={block.height || 24}
              onChange={(value) => onPatch({ height: value || 24 })}
              addonAfter="px"
            />
          </Space>
        ) : null}

        {["image", "concatenated", "sliding", "grid", "big_multi"].includes(block.type) ? (
          <Space direction="vertical" style={{ width: "100%" }} size={10}>
            {block.type === "grid" ? (
              <Space>
                <Text type="secondary">列数</Text>
                <InputNumber
                  min={2}
                  max={4}
                  value={block.columns || 3}
                  onChange={(value) => onPatch({ columns: value || 3 })}
                />
              </Space>
            ) : null}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(112px, 1fr))", gap: 8 }}>
              {images.map((image, index) => (
                <div key={`${image.mediaId || image.url}-${index}`} style={{ border: "1px solid #f0f0f0", borderRadius: 8, padding: 6 }}>
                  {image.url ? (
                    <img src={image.url} alt={image.caption || `图片 ${index + 1}`} style={{ width: "100%", height: 90, objectFit: "cover", borderRadius: 6, display: "block" }} />
                  ) : (
                    <div style={{ height: 90, display: "flex", alignItems: "center", justifyContent: "center", background: "#fafafa", borderRadius: 6, color: "#999", fontSize: 12 }}>
                      无预览
                    </div>
                  )}
                  <Space size={4} style={{ marginTop: 6, width: "100%", justifyContent: "space-between" }}>
                    <Text type="secondary" style={{ fontSize: 12 }}>{index + 1}</Text>
                    <Button size="small" type="text" danger icon={<DeleteOutlined />} onClick={() => removeImage(index)} />
                  </Space>
                  {block.type === "image" ? (
                    <Input
                      size="small"
                      value={image.caption || ""}
                      placeholder="图片说明"
                      onChange={(event) => updateImage(index, { caption: event.target.value })}
                    />
                  ) : null}
                </div>
              ))}
            </div>
            <Button icon={<PictureOutlined />} onClick={() => onPickImages(multiple)}>
              {images.length ? "继续添加图片" : "选择图片"}
            </Button>
            {block.type === "big_multi" ? (
              <Text type="secondary">第一张正常显示，其余图片会隐藏写入正文，适合单条多图展示。</Text>
            ) : null}
          </Space>
        ) : null}
      </Card>
    </div>
  );
}

export function DraftBlockEditor({ blocks, onChange, onPickImages }: BlockEditorProps) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const oldIndex = blocks.findIndex((block) => block.id === active.id);
    const newIndex = blocks.findIndex((block) => block.id === over.id);
    if (oldIndex < 0 || newIndex < 0) return;
    onChange(arrayMove(blocks, oldIndex, newIndex));
  };

  const addBlock = (type: DraftBlockType) => {
    onChange([...blocks, createBlock(type)]);
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size={10}>
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={blocks.map((block) => block.id)} strategy={verticalListSortingStrategy}>
          {blocks.map((block) => (
            <SortableBlock
              key={block.id}
              block={block}
              onPatch={(patch) => onChange(blocks.map((item) => (item.id === block.id ? { ...item, ...patch } : item)))}
              onRemove={() => onChange(blocks.filter((item) => item.id !== block.id))}
              onPickImages={(multiple) => onPickImages(block.id, multiple)}
            />
          ))}
        </SortableContext>
      </DndContext>
      <Dropdown
        menu={{
          items: (Object.keys(BLOCK_LABELS) as DraftBlockType[]).map((type) => ({
            key: type,
            label: BLOCK_LABELS[type],
          })),
          onClick: ({ key }) => addBlock(key as DraftBlockType),
        }}
      >
        <Button type="dashed" block icon={<PlusOutlined />}>添加内容块</Button>
      </Dropdown>
      {!blocks.length ? <Text type="secondary">正文为空。添加文字、图片或原始 HTML 开始编辑。</Text> : null}
    </Space>
  );
}
