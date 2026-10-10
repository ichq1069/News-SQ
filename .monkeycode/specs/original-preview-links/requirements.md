# Requirements Document

## Introduction

本特性在既有「webp 主文件 + 原图副本」上传方案（media-import-enhancements）之上调整使用方式：webp 主文件仅承担预览与缩略职责，大图查看过渡到原格式副本；同时为后台图片管理补充同一图片各存储副本链接的复制与两种导出能力（链接清单、图片文件包）。

## Glossary

- **主文件**: 图片记录的 `url` 指向的处理后文件（当前转换格式为 webp），承担预览、缩略与常规展示
- **原图副本**: `keepOriginal` 开启时保留的原格式文件，记录于 `originalUrl` / `originalFilename`
- **存储副本**: 同一张图片存在于不同位置的链接集合，包括主存储 `url`、原图副本 `originalUrl`、R2 副本 `r2Url`、Telegram 直链 `telegramUrl`
- **大图查看**: 图库灯箱、我的图片、动态、分享页、相册详情、后台图片预览等入口的全屏或放大查看
- **链接清单**: 以 CSV 文本形式输出的图片标识与各存储副本链接表格
- **图片文件包**: 以 zip 形式打包的图片文件集合

## Requirements

### Requirement 1: 大图查看使用原图副本

**User Story:** AS 图片浏览者, I want 大图查看时加载原格式文件, so that 放大浏览时获得原始质量的画面

#### Acceptance Criteria

1. WHEN 用户在任意大图查看入口打开图片 AND 图片存在原图副本, THE `系统` SHALL 加载原图副本作为大图内容
2. WHEN 图片原图副本缺失或加载失败, THE `系统` SHALL 回退加载主文件作为大图内容
3. WHILE 图片以列表、瀑布流、缩略形式展示, THE `系统` SHALL 使用缩略图或主文件作为预览内容
4. WHEN 用户在后台图片管理打开图片预览 AND 图片存在原图副本, THE `系统` SHALL 加载原图副本作为预览内容
5. WHEN 用户打开视频媒体的大图查看, THE `系统` SHALL 加载视频主文件

### Requirement 2: 后台多存储链接复制

**User Story:** AS 管理员, I want 在图片管理中按存储副本复制链接, so that 可按投放目标取用对应位置的地址

#### Acceptance Criteria

1. WHEN 图片存在多个非空存储副本, THE `系统` SHALL 为每个非空副本提供独立的复制入口
2. WHEN 管理员触发某副本的复制, THE `系统` SHALL 将该副本的完整 URL 写入剪贴板并提示成功
3. WHEN 某存储副本为空, THE `系统` SHALL 隐藏对应复制入口
4. IF 剪贴板写入失败, THE `系统` SHALL 提示复制失败

### Requirement 3: 图片链接清单导出

**User Story:** AS 管理员, I want 批量导出图片的各存储链接清单, so that 可存档或在其他系统批量引用

#### Acceptance Criteria

1. WHEN 管理员在图片管理选择图片并触发链接导出, THE `系统` SHALL 输出 CSV 清单文件, 每行包含图片标识与各非空存储副本链接
2. WHEN 管理员未选择图片而触发链接导出, THE `系统` SHALL 按当前筛选条件导出全部匹配图片的清单
3. WHEN 清单文件生成完成, THE `系统` SHALL 提示导出成功

### Requirement 4: 图片文件包导出

**User Story:** AS 管理员, I want 打包下载图片文件, so that 可离线归档或迁移图片素材

#### Acceptance Criteria

1. WHEN 管理员在图片管理选择图片并触发文件包导出, THE `系统` SHALL 生成包含所选图片主文件的 zip 文件供下载
2. WHEN 管理员未选择图片而触发文件包导出, THE `系统` SHALL 按当前筛选条件打包全部匹配图片的主文件
3. IF 打包过程中单张图片下载失败, THE `系统` SHALL 跳过该图片并在完成时提示失败数量
