import { useMemo, useState } from "react";
import { Collapse, Descriptions, Table, Tag, Typography } from "antd";

const { Text } = Typography;

type ApiParam = { name: string; type: string; required: string; desc: string };

type ApiDoc = {
  key: string;
  title: string;
  path: string;
  method: string;
  auth: string;
  desc: string;
  params: ApiParam[];
  response?: string;
};

const methodColor = (method: string) =>
  method === "GET" ? "green" : method === "POST" ? "blue" : method === "DELETE" ? "red" : "orange";

const paramColumns = [
  { title: "参数名", dataIndex: "name", key: "name", width: 160 },
  { title: "类型", dataIndex: "type", key: "type", width: 100 },
  { title: "必填", dataIndex: "required", key: "required", width: 80 },
  { title: "说明", dataIndex: "desc", key: "desc" },
];

function api(
  key: string,
  title: string,
  method: string,
  path: string,
  auth: string,
  desc: string,
  params: ApiParam[],
  response?: string
): ApiDoc {
  return { key, title, method, path, auth, desc, params, response };
}

const P = (name: string, type: string, required: string, desc: string): ApiParam => ({ name, type, required, desc });

const groups: { key: string; title: string; apis: ApiDoc[] }[] = [
  {
    key: "users",
    title: "用户相关接口",
    apis: [
      api("login", "登录接口", "POST", "/api/stb/auth/login", "否", "账号密码登录，返回访问令牌", [
        P("username", "string", "是", "用户名"),
        P("password", "string", "是", "密码"),
      ], "{ token, user }"),
      api("register", "注册接口", "POST", "/api/stb/auth/register", "否", "注册新用户（需邀请码时校验邀请码）", [
        P("username", "string", "是", "用户名"),
        P("password", "string", "是", "密码"),
        P("email", "string", "是", "邮箱"),
        P("code", "string", "否", "邮箱验证码"),
        P("inviteCode", "string", "否", "邀请码（站点开启邀请注册时必填）"),
      ], "{ token, user }"),
      api("info", "获取当前登录用户信息", "POST", "/api/stb/auth/info", "是", "返回当前用户信息与配置", [], "{ user, config }"),
      api("myImages", "获取我的图片列表", "POST", "/api/stb/auth/my", "是", "分页获取当前登录用户的图片，支持按相册过滤", [
        P("page", "number", "否", "页码，默认 1"),
        P("limit", "number", "否", "每页数量，默认 20"),
        P("albumId", "string", "否", "相册 ID；传 standalone 查询未加入相册的图片"),
      ], "{ images, total }"),
      api("deleteMyImage", "删除我的图片", "DELETE", "/api/stb/auth/images/:id", "是", "删除当前登录用户的指定图片", [
        P("id", "string", "是", "图片 ID（路径参数）"),
      ], "{ message }"),
      api("toggleImagePublic", "设置图片公开状态", "POST", "/api/stb/auth/images/:id/public", "是", "切换图片公开/私有状态", [
        P("id", "string", "是", "图片 ID（路径参数）"),
        P("isPublic", "boolean", "是", "是否公开"),
      ], "{ message }"),
      api("config", "获取站点配置", "POST", "/api/stb/auth/config", "否", "返回站点公开配置（上传限制、解析开关等）", [], "{ site, upload, parse, ... }"),
    ],
  },
  {
    key: "images",
    title: "图片相关接口",
    apis: [
      api("upload", "用户上传图片", "POST", "/api/stb/upload", "是", "multipart/form-data 上传图片，自动缩略图与去重", [
        P("image", "file", "是", "图片文件"),
        P("albumId", "string", "否", "目标相册 ID"),
        P("tags", "string", "否", "标签 JSON 数组"),
        P("isPublic", "string", "否", "是否公开（true/false），默认 false"),
      ], "图片文档（含 url、thumb、md5 等）"),
      api("touristUpload", "游客上传图片", "POST", "/api/stb/tourist/upload", "否", "游客上传（站点开启匿名上传时可用；上传到相册需邮箱）", [
        P("image", "file", "是", "图片文件"),
        P("albumId", "string", "否", "目标相册 ID（需相册开启游客上传）"),
        P("email", "string", "条件", "QQ 号或邮箱（上传到相册时必填）"),
      ], "图片文档"),
      api("gallery", "获取图片广场数据", "POST", "/api/stb/public/gallery", "否", "分页获取全站公开图片（受站点 gallery 开关控制）", [
        P("page", "number", "否", "页码"),
        P("limit", "number", "否", "每页数量"),
        P("sort", "string", "否", "排序方向 asc/desc"),
        P("tags", "array", "否", "标签过滤"),
      ], "{ images, total }"),
      api("deleteImage", "删除图片", "DELETE", "/api/stb/images/:id", "是", "删除指定图片（管理员或图片所有者）", [
        P("id", "string", "是", "图片 ID（路径参数）"),
      ], "{ message }"),
    ],
  },
  {
    key: "albums",
    title: "相册相关接口",
    apis: [
      api("createAlbum", "创建相册", "POST", "/api/stb/auth/albums", "是", "创建新相册", [
        P("name", "string", "是", "相册名称"),
        P("permission", "string", "否", "权限：public / restricted / private"),
        P("accessPassword", "string", "否", "访问密码（restricted 时生效）"),
        P("allowTouristUpload", "boolean", "否", "是否允许游客上传"),
      ], "{ message, album }"),
      api("myAlbums", "我的相册列表", "POST", "/api/stb/auth/albums/my", "是", "返回我的相册与未归类图片数量", [], "{ albums, standaloneCount }"),
      api("updateAlbum", "更新相册", "PATCH", "/api/stb/auth/albums/:id", "是", "更新相册信息", [
        P("id", "string", "是", "相册 ID（路径参数）"),
        P("name", "string", "否", "相册名称"),
        P("permission", "string", "否", "权限"),
        P("accessPassword", "string", "否", "访问密码（留空保持，传空串清除）"),
      ], "{ message }"),
      api("deleteAlbum", "删除相册", "DELETE", "/api/stb/auth/albums/:id", "是", "删除指定相册", [
        P("id", "string", "是", "相册 ID（路径参数）"),
      ], "{ message }"),
      api("moveImages", "图片移动到相册", "POST", "/api/stb/images/:id/album", "是", "将图片移入/移出相册", [
        P("id", "string", "是", "图片 ID（路径参数）"),
        P("albumId", "string", "否", "目标相册 ID（留空移出相册）"),
      ], "{ message }"),
      api("batchMove", "批量移动图片到相册", "POST", "/api/stb/images/batch/album", "是", "批量移动图片到目标相册", [
        P("ids", "array", "是", "图片 ID 列表"),
        P("albumId", "string", "是", "目标相册 ID"),
      ], "{ message }"),
      api("batchPublic", "批量设置图片公开状态", "POST", "/api/stb/images/batch/public", "是", "批量设置图片公开/私有", [
        P("ids", "array", "是", "图片 ID 列表"),
        P("isPublic", "boolean", "是", "是否公开"),
      ], "{ message }"),
      api("batchDelete", "批量删除图片", "POST", "/api/stb/images/batch/delete", "是", "批量删除图片", [
        P("ids", "array", "是", "图片 ID 列表"),
      ], "{ message }"),
      api("publicAlbums", "用户公开相册列表", "POST", "/api/stb/public/users/:userId/albums", "否", "分页获取指定用户的公开相册", [
        P("userId", "string", "是", "用户 ID（路径参数）"),
        P("page", "number", "否", "页码"),
        P("limit", "number", "否", "每页数量"),
      ], "{ albums, total }"),
      api("publicAlbumImages", "公开相册图片列表", "POST", "/api/stb/public/albums/:id/images", "否", "分页获取公开相册图片，受限相册需解锁令牌", [
        P("id", "string", "是", "相册 ID（路径参数）"),
        P("page", "number", "否", "页码"),
        P("mediaType", "string", "否", "类型过滤 all/image/video"),
        P("sortField", "string", "否", "排序字段 capturedAt/createdAt"),
        P("sort", "string", "否", "排序方向 asc/desc"),
      ], "{ images, total, album, stats }"),
      api("siteAlbums", "全站公开图集列表", "POST", "/api/stb/public/albums", "否", "分页获取全站公开图集", [
        P("page", "number", "否", "页码"),
        P("limit", "number", "否", "每页数量"),
        P("search", "string", "否", "关键词"),
        P("sort", "string", "否", "排序方式"),
      ], "{ albums, total }"),
    ],
  },
  {
    key: "admin",
    title: "管理相关接口",
    apis: [
      api("userList", "获取用户列表", "POST", "/api/stb/admin/users", "管理员", "分页获取用户列表", [
        P("page", "number", "否", "页码"),
        P("limit", "number", "否", "每页数量"),
        P("search", "string", "否", "关键词"),
      ], "{ users, total }"),
      api("userStatus", "更新用户状态", "POST", "/api/stb/admin/users/:id/status", "管理员", "启用/禁用用户", [
        P("id", "string", "是", "用户 ID（路径参数）"),
        P("status", "string", "是", "active / disabled"),
      ], "{ message }"),
      api("userRole", "更新用户角色", "POST", "/api/stb/admin/users/:id/role", "管理员", "更新用户角色", [
        P("id", "string", "是", "用户 ID（路径参数）"),
        P("role", "string", "是", "user / admin"),
      ], "{ message }"),
      api("stats", "获取系统统计信息", "POST", "/api/stb/admin/stats", "管理员", "返回图片/用户/存储等统计", [], "{ ... }"),
      api("storageTest", "存储源连接测试", "POST", "/api/stb/admin/storage/test", "管理员", "测试存储源连通性", [
        P("type", "string", "是", "存储类型"),
      ], "{ ok }"),
      api("storageDefault", "切换默认存储源", "POST", "/api/stb/admin/storage/default", "管理员", "设置默认存储源", [
        P("sourceId", "string", "是", "存储源 ID"),
      ], "{ message }"),
      api("storageGroups", "获取存储组列表", "POST", "/api/stb/admin/storage-groups", "管理员", "返回存储组列表", [], "{ groups }"),
      api("storageGroupCreate", "新建存储组", "POST", "/api/stb/admin/storage-groups", "管理员", "新建存储组", [
        P("name", "string", "是", "组名"),
        P("storageSourceId", "string", "是", "存储源 ID"),
      ], "{ message }"),
      api("storageGroupUpdate", "更新存储组", "PATCH", "/api/stb/admin/storage-groups/:id", "管理员", "更新存储组", [
        P("id", "string", "是", "组 ID（路径参数）"),
      ], "{ message }"),
      api("storageGroupDelete", "删除存储组", "DELETE", "/api/stb/admin/storage-groups/:id", "管理员", "删除存储组", [
        P("id", "string", "是", "组 ID（路径参数）"),
      ], "{ message }"),
    ],
  },
  {
    key: "logs",
    title: "日志管理相关接口",
    apis: [
      api("uploadLogs", "获取上传日志列表", "POST", "/api/stb/admin/upload-logs", "管理员", "分页获取上传日志", [
        P("page", "number", "否", "页码"),
        P("limit", "number", "否", "每页数量"),
      ], "{ logs, total }"),
      api("logStats", "获取日志统计信息", "POST", "/api/stb/admin/logs/stats", "管理员", "返回上传日志统计", [], "{ ... }"),
      api("logDelete", "删除指定日志", "DELETE", "/api/stb/admin/upload-logs/:id", "管理员", "删除指定上传日志", [
        P("id", "string", "是", "日志 ID（路径参数）"),
      ], "{ message }"),
      api("logClear", "清空所有日志", "POST", "/api/stb/admin/upload-logs/clear", "管理员", "清空全部上传日志", [], "{ message }"),
    ],
  },
];

export function StbDocsPage() {
  const [openGroups, setOpenGroups] = useState<string[]>(["users"]);

  const renderApi = useMemo(
    () =>
      (item: ApiDoc) => (
        <div key={item.key} style={{ marginBottom: 16 }}>
          <Descriptions bordered size="small" column={2}>
            <Descriptions.Item label="接口路径" span={2}>
              <Text code>{item.path}</Text>
            </Descriptions.Item>
            <Descriptions.Item label="请求方式">
              <Tag color={methodColor(item.method)}>{item.method}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="需要认证">{item.auth}</Descriptions.Item>
            <Descriptions.Item label="接口说明" span={2}>
              {item.desc}
            </Descriptions.Item>
          </Descriptions>
          {item.params.length ? (
            <>
              <h4 style={{ margin: "12px 0 8px" }}>请求参数</h4>
              <Table
                size="small"
                columns={paramColumns}
                dataSource={item.params}
                pagination={false}
                rowKey="name"
              />
            </>
          ) : null}
          {item.response ? (
            <>
              <h4 style={{ margin: "12px 0 8px" }}>返回结构</h4>
              <Text code>{item.response}</Text>
            </>
          ) : null}
        </div>
      ),
    []
  );

  return (
    <div style={{ maxWidth: 960, margin: "0 auto" }}>
      <Collapse
        activeKey={openGroups}
        onChange={(keys) => setOpenGroups(Array.isArray(keys) ? keys : [keys])}
        items={groups.map((group) => ({
          key: group.key,
          label: group.title,
          children: (
            <Collapse
              accordion
              items={group.apis.map((item) => ({
                key: item.key,
                label: item.title,
                children: renderApi(item),
              }))}
            />
          ),
        }))}
      />
    </div>
  );
}
