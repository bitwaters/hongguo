# Proposal

**红果短剧网页版 · 自托管 MVP**　[需求定稿](../../../docs/hongguo-web-development-plan.md) · `2569bd1` · Phase 0～5

## Why

无 GPU 云主机和 NAS 的处理能力差异大，同一集也可能有多种编码。项目需要先验证内容授权与终端实播覆盖，再让用户以尽可能低的服务器开销完成发现、播放、续看和追更。

## What Changes

- **Phase 0**　分别核实许可、条款和内容授权，在两种架构上核对 SDK，按终端实播比较同档选流与允许降档的效果。记录未知项，形成后续验证清单。
- **Phase 1**　建立共享契约、服务底座、匿名身份、数据保护和协议隔离。上游故障时保留本地功能。
- **Phase 2**　默认只走兼容直通。管理员可独立启用 FFmpeg，以策略约束重新封装和转码，限制资源并隔离各观看者。
- **Phase 3**　用统一播放内核支持移动竖屏与桌面剧场，处理多季、跨集切换、音频手势、画质与续播。
- **Phase 4**　接入个人数据、追更和管理设置。观影与本设备数据免登录，系统管理默认只读。
- **Phase 5**　以同一套 Compose 配置验收多架构部署、恢复、安全和性能。分别报告纯直通容量与可选处理的开销。

## Capabilities

### New Capabilities

- `source-feasibility` — [授权范围、SDK 双架构试验、片源抽样与直通率统计](specs/source-feasibility/spec.md)
- `protocol-adapter` — [设备档案、签名依赖、授权决策、错误与请求预算](specs/protocol-adapter/spec.md)
- `catalog-discovery` — [发现、榜单、搜索、多季详情及封面可用性](specs/catalog-discovery/spec.md)
- `access-boundaries` — [可信连接、出站限制、配额、缓存与凭据隔离](specs/access-boundaries/spec.md)
- `playback-resolution` — [选流顺序、解析去重、预解析、切换身份与原片时间](specs/playback-resolution/spec.md)
- `direct-streaming` — [已授权 MP4 与 fMP4 等长交付、范围读取与同版本续链](specs/direct-streaming/spec.md)
- `ffmpeg-processing` — [按需能力验证、资源调度、切换交接与进程回收](specs/ffmpeg-processing/spec.md)
- `hls-playback` — [EVENT 点播、按观看者鉴权、暂停与租约](specs/hls-playback/spec.md)
- `frontend-player` — [响应式界面、播放内核、手势与中断恢复](specs/frontend-player/spec.md)
- `user-data` — [免登录身份、偏好、收藏、历史顺序及清理](specs/user-data/spec.md)
- `subscriptions` — [分批追更、完结复核、更新提醒和已读位置](specs/subscriptions/spec.md)
- `admin-settings` — [管理解锁、配置来源、在线启停与诊断](specs/admin-settings/spec.md)
- `data-integrity` — [SQLite 迁移、快照、保留与回滚](specs/data-integrity/spec.md)
- `docker-deployment` — [单一部署入口、多架构镜像、可选设备和实例隔离](specs/docker-deployment/spec.md)
- `playback-performance` — [播放体验、续播精度、可控负载与稳定并发验收](specs/playback-performance/spec.md)

### Modified Capabilities

## Impact

- 这是首次能力提案。后续涉及 `packages/shared`、`apps/server`、`apps/web`、`docker/`、同源 API、持久卷和临时媒体。现有服务器只读检查工作流不承担部署或压测。
- 上游 SDK 及外置签名服务需核实。个人学习、技术研究和私有自托管不构成内容授权。无权、无法判断或欠缺必要材料时停止。压测仅用自有或明确获准的受控资源。
- 弹幕、第三方脚本源、离线下载和剧集合并留待 v2。当前仅提交评审所需的规划，未锁定未验证版本、改动默认策略或承诺可承载人数。
- 参阅[设计与接口](design.md)、[分阶段任务](tasks.md)和[完整性与一致性复核](review.md)。
