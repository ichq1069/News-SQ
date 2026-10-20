import { DeleteOutlined, InboxOutlined, SendOutlined } from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  message,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  Typography,
  Upload,
} from "antd";
import type { UploadFile } from "antd";
import axios from "axios";
import { useEffect, useMemo, useState } from "react";

import { PageHeader } from "../../../components/layout/app-shell";
import {
  fetchAccounts,
  uploadAssetFile,
  weiboPublishImage,
  weiboPublishVideo,
} from "../../../lib/api";
import type { PlatformAccount } from "../../../types";

const { Text } = Typography;
const { TextArea } = Input;

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

export function WeiboPublishPage() {
  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [accountId, setAccountId] = useState<number | undefined>();
  const [visible, setVisible] = useState("public");

  // image state
  const [imageFiles, setImageFiles] = useState<UploadFile[]>([]);
  const [imageContent, setImageContent] = useState("");
  const [imageTopics, setImageTopics] = useState<string[]>([]);
  const [imageUploading, setImageUploading] = useState(false);
  const [imagePublishing, setImagePublishing] = useState(false);
  const [imageResult, setImageResult] = useState("");

  // video state
  const [videoFiles, setVideoFiles] = useState<UploadFile[]>([]);
  const [videoContent, setVideoContent] = useState("");
  const [videoTopics, setVideoTopics] = useState<string[]>([]);
  const [videoUploading, setVideoUploading] = useState(false);
  const [videoPublishing, setVideoPublishing] = useState(false);
  const [videoResult, setVideoResult] = useState("");

  useEffect(() => {
    void fetchAccounts("weibo").then((list) => {
      setAccounts(list);
      const firstActive = list.find((a) => a.status === "active") ?? list[0];
      if (firstActive) setAccountId(firstActive.id);
    }).catch(() => setAccounts([]));
  }, []);

  const accountOptions = useMemo(
    () =>
      accounts
        .filter((a) => a.status === "active")
        .map((a) => ({ value: a.id, label: `${a.nickname || a.external_user_id || a.id}` })),
    [accounts],
  );

  const visibleOptions = [
    { value: "public", label: "公开" },
    { value: "followers", label: "粉丝可见" },
    { value: "self", label: "仅自己可见" },
  ];

  const uploadOne = async (file: File, onUploading: (v: boolean) => void) => {
    onUploading(true);
    try {
      const uploaded = await uploadAssetFile(file);
      return uploaded.file_name;
    } catch (caught) {
      message.error(`上传失败: ${errText(caught)}`);
      return null;
    } finally {
      onUploading(false);
    }
  };

  const handlePublishImage = async () => {
    if (!accountId) {
      message.warning("请选择账号");
      return;
    }
    if (!imageContent.trim()) {
      message.warning("请输入正文");
      return;
    }
    if (imageFiles.length === 0) {
      message.warning("请至少上传一张图片");
      return;
    }
    setImagePublishing(true);
    setImageResult("");
    try {
      const names: string[] = [];
      for (const file of imageFiles) {
        if (!file.originFileObj) {
          message.error("存在无效的图片文件");
          return;
        }
        const name = await uploadOne(file.originFileObj, setImageUploading);
        if (!name) return;
        names.push(name);
      }
      const result = await weiboPublishImage({
        account_id: accountId,
        content: imageContent.trim(),
        image_file_names: names,
        topics: imageTopics,
        visible,
      });
      setImageResult(`发布成功${result.note_id ? `，作品 ID ${result.note_id}` : ""}`);
      message.success("图文发布成功");
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setImagePublishing(false);
      setImageUploading(false);
    }
  };

  const handlePublishVideo = async () => {
    if (!accountId) {
      message.warning("请选择账号");
      return;
    }
    if (!videoContent.trim()) {
      message.warning("请输入正文");
      return;
    }
    const fileObj = videoFiles[0]?.originFileObj;
    if (!fileObj) {
      message.warning("请选择视频文件");
      return;
    }
    setVideoPublishing(true);
    setVideoResult("");
    try {
      const name = await uploadOne(fileObj, setVideoUploading);
      if (!name) return;
      const result = await weiboPublishVideo({
        account_id: accountId,
        content: videoContent.trim(),
        video_file_name: name,
        topics: videoTopics,
        visible,
      });
      setVideoResult(`发布成功${result.note_id ? `，作品 ID ${result.note_id}` : ""}`);
      message.success("视频发布成功");
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setVideoPublishing(false);
      setVideoUploading(false);
    }
  };

  const imageTab = (
    <Card style={{ borderColor: "#303030" }} title="图文发布" extra={<Text type="secondary">最多 15 张图片</Text>}>
      <Form layout="vertical">
        <Form.Item label="正文" required>
          <TextArea rows={5} value={imageContent} onChange={(e) => setImageContent(e.target.value)} placeholder="输入微博正文" maxLength={2000} showCount />
        </Form.Item>
        <Form.Item label="话题（追加为 #话题#）">
          <Select
            mode="tags"
            placeholder="输入话题后回车"
            value={imageTopics}
            onChange={setImageTopics}
            style={{ width: "100%" }}
            suffixIcon={null}
          />
        </Form.Item>
        <Form.Item label="图片（点击选择，可多选）" required>
          <Upload
            listType="picture-card"
            multiple
            fileList={imageFiles}
            beforeUpload={() => false}
            onChange={({ fileList }) => setImageFiles(fileList.slice(0, 15))}
            onRemove={(file) => setImageFiles((prev) => prev.filter((f) => f.uid !== file.uid))}
          >
            {imageFiles.length >= 15 ? null : (
              <div>
                <InboxOutlined />
                <div style={{ marginTop: 8 }}>选择图片</div>
              </div>
            )}
          </Upload>
        </Form.Item>
        <Space>
          <Button
            type="primary"
            icon={<SendOutlined />}
            loading={imagePublishing || imageUploading}
            onClick={() => void handlePublishImage()}
          >
            发布图文
          </Button>
          {imageResult && <Tag color="green">{imageResult}</Tag>}
        </Space>
      </Form>
    </Card>
  );

  const videoTab = (
    <Card style={{ borderColor: "#303030" }} title="视频发布" extra={<Text type="secondary">四步流：初始化 → 上传 → 校验 → 转码轮询</Text>}>
      <Form layout="vertical">
        <Form.Item label="正文" required>
          <TextArea rows={5} value={videoContent} onChange={(e) => setVideoContent(e.target.value)} placeholder="输入微博正文" maxLength={2000} showCount />
        </Form.Item>
        <Form.Item label="话题（追加为 #话题#）">
          <Select
            mode="tags"
            placeholder="输入话题后回车"
            value={videoTopics}
            onChange={setVideoTopics}
            style={{ width: "100%" }}
          />
        </Form.Item>
        <Form.Item label="视频文件（mp4/mov 等，≤100MB）" required>
          <Upload
            accept=".mp4,.mov,.avi,.mkv"
            maxCount={1}
            fileList={videoFiles}
            beforeUpload={() => false}
            onChange={({ fileList }) => setVideoFiles(fileList.slice(-1))}
            onRemove={() => setVideoFiles([])}
          >
            {videoFiles.length >= 1 ? null : (
              <Button icon={<InboxOutlined />}>选择视频</Button>
            )}
          </Upload>
        </Form.Item>
        <Space>
          <Button
            type="primary"
            icon={<SendOutlined />}
            loading={videoPublishing || videoUploading}
            onClick={() => void handlePublishVideo()}
          >
            发布视频
          </Button>
          {videoResult && <Tag color="green">{videoResult}</Tag>}
        </Space>
        {videoPublishing && (
          <Alert style={{ marginTop: 12 }} type="info" showIcon message="视频发布进行中：上传后需等待微博转码（最长约 2 分钟）" />
        )}
      </Form>
    </Card>
  );

  return (
    <div style={{ maxWidth: 880 }}>
      <PageHeader
        eyebrow="WEIBO PUBLISH"
        title="微博发布"
        description="图文最多 15 张图；视频走四步流并轮询转码。发布结果会记录到任务中心"
      />

      <Card style={{ borderColor: "#303030", marginBottom: 16 }}>
        <Space wrap>
          <Text type="secondary">发布账号：</Text>
          <Select
            style={{ width: 240 }}
            placeholder="选择微博账号"
            value={accountId}
            onChange={setAccountId}
            options={accountOptions}
          />
          <Text type="secondary">可见范围：</Text>
          <Select style={{ width: 160 }} value={visible} onChange={setVisible} options={visibleOptions} />
          {accounts.length > 0 && accountOptions.length === 0 && (
            <Tag color="red">无可用 active 账号，请先在账号页检查</Tag>
          )}
        </Space>
      </Card>

      <Tabs
        items={[
          { key: "image", label: "图文发布", children: imageTab },
          { key: "video", label: "视频发布", children: videoTab },
        ]}
      />
    </div>
  );
}
