# Spec Delta

## Purpose

让访客通过频道、榜单、搜索与多季详情找到可看的短剧。上游变慢或旧封面失效时，保留仍可信的公共内容与个人条目，并明确反馈不可用状态。

## ADDED Requirements

### Requirement: CAT-01 发现与搜索

目录 SHALL 提供分页首页精选和频道流、分类筛选、短剧榜与演员榜、关键词分页检索、热搜、轮播提示词及实时联想。

_定稿 L17、L522-528、L803。_

#### Scenario: 发现入口

- **WHEN** 访问 GET /api/catalog/discover 或 GET /api/catalog/rank
- **THEN** 前者按页与类型返回精选和频道，后者支持短剧和演员排行。

#### Scenario: 输入关键词

- **WHEN** 访问 GET /api/catalog/search/meta、GET /api/catalog/search/suggest?q= 和 GET /api/catalog/search
- **THEN** 分别取得 hotSearch 与 searchCues、实时联想、支持真人剧或漫剧筛选的分页结果。

### Requirement: CAT-02 详情与跨季浏览

系统 SHALL 将分集、所属多季、合集详情与相关内容关联，允许访客从剧集进入另一季。

_定稿 L527-528、L803。_

#### Scenario: 进入多季详情

- **WHEN** 读取 GET /api/catalog/series/:id 和 GET /api/catalog/album/:id
- **THEN** 分别返回详情、seasons、分集、相关推荐和多季合集详情，保留各季正确的分集归属。

### Requirement: CAT-03 公共缓存与封面恢复

服务 SHALL 只共享与访客无关的目录数据。首页、榜单、分类缓存 5～10 分钟，详情和分集缓存 15 分钟。封面默认 no-referrer，必要时用白名单代理。

_定稿 L213-215、L220、L534、L824。_

#### Scenario: 旧快照

- **WHEN** 历史、收藏或追更的 cover_url 过期、首次加载失败，或重启后无有效期
- **THEN** 按剧集 ID 合并元信息刷新，记录 cover_expires_at，签名缓存不超过剩余有效期。重试一次仍失败显示占位图，不丢条目。

#### Scenario: 封面兜底

- **WHEN** 需要 GET /api/proxy/image?url=
- **THEN** 仅处理获准的 CDN 图片，按出站和流量规则校验，符合缓存条件时使用强缓存。
