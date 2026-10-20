import { Card, Tabs, Typography } from "antd";

import { TaskCenterPage } from "../../tasks/task-center-page";
import { XhsDownloadQueuePage } from "../xhs/download-queue-page";

const { Text } = Typography;

export function HubTasksPage() {
  return (
    <Card
      title={
        <span>
          任务中心（统管） <Text type="secondary" style={{ fontWeight: "normal", fontSize: 12 }}>调度任务与下载队列全平台聚合</Text>
        </span>
      }
    >
      <Tabs
        items={[
          { key: "tasks", label: "调度任务（全平台）", children: <TaskCenterPage allPlatforms /> },
          { key: "dq-xhs", label: "下载队列 · 小红书", children: <XhsDownloadQueuePage platform="xhs" /> },
          { key: "dq-douyin", label: "下载队列 · 抖音", children: <XhsDownloadQueuePage platform="douyin" /> },
          { key: "dq-weibo", label: "下载队列 · 微博", children: <XhsDownloadQueuePage platform="weibo" /> },
          { key: "dq-ins", label: "下载队列 · Instagram", children: <XhsDownloadQueuePage platform="ins" /> },
          { key: "dq-x", label: "下载队列 · X", children: <XhsDownloadQueuePage platform="x" /> },
        ]}
      />
    </Card>
  );
}
