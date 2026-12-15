# 红果短剧网页版（Hongguo Web）开发方案

> **说明**：本方案融合了 `beilunyang/openhongguo`、`sunnysky123/hongguo-web` 与 `kid941005/hongguo-web` 三个开源项目的核心优势，面向 **NAS / 云服务器 Docker 自托管** 场景，打造免登录、开箱即用、低资源占用且兼容第 7 节目标浏览器的现代红果短剧网页版。项目仅供个人学习、技术研究与自托管使用。

---

## 1. 需求定稿与三项目融合矩阵

### 1.1 需求共识清单

| 维度 | 最终方案 |
| :--- | :--- |
| **部署形态** | NAS 与云服务器共用一套 Docker 部署配置。默认单容器、纯直通、无需 GPU。镜像保留 **FFmpeg 7.1+**，管理员可在线启用，按需接入 DRI 或 NVIDIA 设备 |
| **技术栈** | 全栈 TypeScript Monorepo：**React 19 + Vite SPA** + **Node.js 22 + Fastify 5** + **SQLite (Drizzle ORM)** |
| **用户识别与隔离** | **零登录门槛**（知道网址即看）；首次访问通过统一初始化请求下发持久化设备 Cookie（`hg_uid`），采用**惰性落库**策略，按浏览器设备身份和部署实例区分历史、续播、收藏、追更与播放偏好 |
| **安全与管理** | 观影与个人数据完全免登录。系统管理默认只读，配置 `ADMIN_TOKEN` 并在允许的连接上通过管理员验证后才可修改全局设置或执行管理操作。`OHG_SIGNER_URL` 仅通过环境变量配置，管理页只读展示签名状态 |
| **核心功能（MVP）** | 首页精选/分类/榜单、热搜与联想搜索、多季合集、个人数据中心（续播/收藏/定时追更提醒）、优先选择兼容流并原地等长 CENC 零转码直通、按需用 FFmpeg 重新封装或转码、系统设置与硬件诊断面板 |
| **界面与播放体验** | **混合自适应**：移动端采用红果/抖音式竖屏沉浸上下滑体验（含 iOS Safari 兼容与静默预解析）；桌面端采用剧场分栏布局（左竖屏影院画布 + 右详情与选集面板） |
| **v2 预留扩展** | MVP 阶段不实现**弹幕、离线下载、第三方糖葫芦 JS 源**，但在协议层、播放器与后端模块预留清晰接口位，便于二期平滑迭代 |

### 1.2 三项目优点融合策略

| 来源项目 | 吸收的核心优点 | 本项目落地方式 |
| :--- | :--- | :--- |
| **`beilunyang/openhongguo`** | 匿名设备档案与错误处理、内置签名 + 外置 `unidbg` Signer 双模容灾、最全内容接口（榜单/热搜联想/多季合集/真人与漫剧筛选） | 服务端通过 `ProtocolAdapter` 接入 Phase 0 验证并锁定的 `openhongguo` Node.js (Wasm) SDK，持久化设备档案，统一处理错误、授权与重试，通过 `OHG_SIGNER_URL` 显式选择外置签名服务 |
| **`sunnysky123/hongguo-web`** | 纯 JS 零外部依赖的 CENC 流式解密、Range 拖动直放、极致轻量 | 作为**默认快路径（Fast Path）**：纯 TypeScript 实现**原地等长覆写** MP4/fMP4 `cenc-aes-ctr` 流式解密与 HTTP Range 区间响应，保持偏移并按第 7 节验证首帧表现 |
| **`kid941005/hongguo-web`** | 服务端 FFmpeg 转码兜底（VVC/HEVC + 硬件加速）、完整追剧体验与定时追更、SQLite 持久化、非 root 容器安全与 SSRF 防护 | 作为**转码兜底路径（Fallback Path）与产品底座**：前端探测播放能力。FFmpeg 总开关开启后，后端按策略独立探测解码与编码能力，按需拉起 FFmpeg 7.1+，SQLite WAL 落盘 `/data`，容器安全加固 |

---

## 2. 系统总体架构

### 2.1 分层架构图

```mermaid
flowchart TD
    subgraph Client["浏览器端 (React 19 + Vite SPA)"]
        UI["混合自适应 UI (移动端竖屏沉浸 / 桌面端剧场分栏)"]
        Probe["能力探测模块 (H.264 / HEVC / VVC / 原生 HLS)"]
        Player["统一播放引擎 (Native MP4 / Native HLS / hls.js)"]
        Cookie["设备身份初始化 (复用浏览器 Cookie)"]
    end

    subgraph Server["Docker 单容器服务端 (Node.js 22 + Fastify 5)"]
        Static["静态资源服务 (SPA 托管)"]
        Identity["匿名身份中间件 (hg_uid 签发与惰性落库)"]
        AdminGuard["管理默认只读 / 管理员会话校验与速率限制"]
        CatalogAPI["内容聚合 API (发现/榜单/搜索/详情/多季 + LRU 缓存)"]
        UserAPI["个人数据 API (历史/续播/收藏/追更/偏好)"]
        SettingsAPI["系统设置与诊断 API (FFmpeg 开关/转码策略/硬件诊断/协议状态)"]

        subgraph Core["核心引擎层"]
            Protocol["ProtocolAdapter (openhongguo SDK + 统一重试预算 + 缓存)"]
            Router["智能播放路由器 (兼容流优先 / 直通 / 重新封装 / 转码)"]
            CENC["纯 TS 原地等长 CENC 解密代理 (Range / 同版本续链)"]
            Transcoder["FFmpeg 7.1+ 转码会话池 (EVENT HLS + 解码与编码独立探测 + 自动回收)"]
            Quota["播放权限与配额 (预解析 / 正式解析 / 媒体请求)"]
            Egress["媒体出站校验 (目标 / 重定向 / 实际连接)"]
            ImageProxy["封面图白名单代理 (可选兜底 + 强缓存)"]
            Cron["定时追更调度器 (跳过已确认完结剧 + 分批抖动检查)"]
        end

        DB[("SQLite WAL (/data/hongguo.db)")]
    end

    subgraph External["外部依赖与可选容灾"]
        HG["红果上游 API & CDN 媒体流"]
        Signer["可选外置 openhongguo-signer (unidbg Docker)"]
    end

    UI --> Identity
    UI --> Player
    UI --> Probe
    UI --> Static
    UI --> Cookie
    Cookie --> Identity
    Probe --> Player
    Player --> Identity
    Identity --> Quota
    Quota --> Router
    Identity --> CatalogAPI
    Identity --> UserAPI
    Identity --> AdminGuard
    AdminGuard --> SettingsAPI

    CatalogAPI --> Protocol
    Cron --> Protocol
    Cron --> DB
    UserAPI --> DB
    SettingsAPI --> DB
    SettingsAPI --> Transcoder
    SettingsAPI --> Protocol
    SettingsAPI --> Cron
    Router --> DB

    Router --> Protocol
    Router --> CENC
    Router -->|FFmpeg 已开启且策略允许| Transcoder
    Protocol --> HG
    Protocol -. "环境变量显式选择" .-> Signer
    CENC --> Egress
    Transcoder --> Egress
    Identity --> ImageProxy
    ImageProxy --> Egress
    Egress --> HG
```

个人读写和播放请求通过设备身份中间件。预解析和正式解析均校验访问权限并计入请求配额，媒体请求逐次验证访问凭据。只有实际启动媒体处理任务时才占用处理名额。系统接口按第 3.5 节区分公开只读状态与管理员操作。

### 2.2 工程目录结构（pnpm Monorepo）

```text
hongguo-web/
├── .gitignore                       # 排除本地配置、运行数据和构建产物
├── .dockerignore                    # 从仓库根构建上下文中排除敏感文件和本地产物
├── package.json                     # pnpm workspace 根配置与脚本
├── pnpm-workspace.yaml
├── pnpm-lock.yaml                   # 锁定 Phase 0 验证过的 SDK 及其依赖
├── docs/
│   └── development-plan.md          # 本文档
├── docker/
│   ├── Dockerfile                   # 多阶段构建：前后端编译 + 精简运行层 (FFmpeg 7.1+，硬件加速可选)
│   ├── docker-compose.yml           # 唯一部署入口，内含默认注释的设备与外置 Signer 选项
│   ├── .env.example                 # 共用参数模板，按需复制为 .env
│   └── entrypoint.sh                # 清理残留 /tmp/hg-hls 与 /data 目录初始化检查
├── packages/
│   └── shared/                      # 前后端共享 TypeScript 类型与 Zod 校验 Schema
│       └── src/
│           ├── types/               # Series, Episode, PlaybackPlan, UserPrefs, SystemConfig, HwProbeResult
│           └── constants/           # 错误码、清晰度枚举、PLAYBACK_RATES 与 Zod 校验规则、硬件加速枚举
├── apps/
│   ├── server/                      # Fastify 5 后端服务
│   │   └── src/
│   │       ├── index.ts             # 服务启动入口、启动自愈清理、SIGINT/SIGTERM 优雅停机
│   │       ├── config/              # 环境变量加载（DATA_DIR / ADMIN_TOKEN / OHG_SIGNER_URL 等）
│   │       ├── db/
│   │       │   ├── schema.ts        # Drizzle ORM SQLite 表定义
│   │       │   ├── client.ts        # better-sqlite3 连接 (WAL 模式)、版本化迁移与升级前备份
│   │       │   └── repositories/    # clients / history / favorites / subscriptions / settings
│   │       ├── plugins/
│   │       │   ├── client-identity.ts # hg_uid Cookie 自动签发与惰性落库辅助
│   │       │   ├── admin-guard.ts   # 管理默认只读，管理员会话校验与 CSRF 防护
│   │       │   ├── static.ts        # 生产环境托管 apps/web/dist
│   │       │   └── security.ts      # CDN 域名白名单、私网 IP 阻断（SSRF 防护）、速率限制
│   │       ├── providers/
│   │       │   ├── media-source.interface.ts # [v2 预留] 多源抽象接口
│   │       │   └── hongguo/
│   │       │       ├── adapter.ts   # ProtocolAdapter 映射 SDK 的 profile、返回模型、错误码与重试预算
│   │       │       └── cache.ts     # 目录/详情/播放地址多级内存 LRU 缓存
│   │       ├── media/
│   │       │   ├── playback-router.ts  # 结合浏览器能力与系统设置决策播放方案
│   │       │   ├── cenc-decryptor.ts   # 纯 TS 原地等长 MP4/fMP4 Box 覆写与 AES-CTR 流式解密
│   │       │   ├── range-proxy.ts      # HTTP Range 语义、同版本续链与断流恢复
│   │       │   ├── image-proxy.ts      # 封面图白名单代理（按需兜底 + 长期 Cache-Control）
│   │       │   ├── hwaccel-probe.ts    # FFmpeg 版本、分编码格式的解码与编码自测、设备权限诊断
│   │       │   └── transcoder.ts       # FFmpeg 会话、原片时间映射、并发与容量限额、45s 闲置清理
│   │       ├── jobs/
│   │       │   ├── update-checker.ts   # 定时追更检查（低频复核待确认剧集，定时跳过已完结剧、事件复核、分批抖动拉取）
│   │       │   └── db-cleaner.ts       # 定期清理超 180 天无活跃且无收藏/追更的僵尸记录
│   │       └── routes/
│   │           ├── catalog.ts       # 发现、分类、榜单、搜索、联想、详情、多季
│   │           ├── playback.ts      # 播放决策、直通解密流、HLS 转码流与分片、封面代理
│   │           ├── user.ts          # 历史、续播、收藏、追更、个人偏好
│   │           └── system.ts        # 系统设置、硬件诊断、协议健康度、设备重置、管理员解锁
│   └── web/                         # React 19 + Vite 前端应用
│       └── src/
│           ├── app/                 # Router、QueryClient、ThemeProvider
│           ├── api/                 # 强类型 API 请求封装
│           ├── stores/              # Zustand 状态（播放器设置、主题、管理员解锁态）
│           ├── utils/               # 浏览器编解码与原生 HLS 探测 (codecProbe.ts)
│           ├── components/
│           │   ├── layout/          # 桌面顶栏/侧栏、移动端底部导航
│           │   ├── drama/           # 剧集卡片、Hero 轮播、榜单条、选集网格
│           │   └── player/
│           │       ├── VideoEngine.tsx      # 统一播放内核（Native MP4 / Native HLS / hls.js）
│           │       ├── MobileFeedPlayer.tsx # 移动端竖屏上下滑沉浸播放器（手势解锁音频 + 预解析）
│           │       ├── DesktopTheater.tsx   # 桌面端左视频 + 右选集分栏剧场
│           │       └── OverlaySlot.tsx      # [v2 预留] 弹幕叠加层插槽
│           └── pages/
│               ├── HomePage.tsx
│               ├── CategoryRankPage.tsx
│               ├── SearchPage.tsx
│               ├── DramaDetailPage.tsx
│               ├── PlayPage.tsx
│               ├── LibraryPage.tsx          # 历史 / 收藏 / 追更红点中心
│               └── SettingsPage.tsx         # 个人偏好 + 服务端转码与硬件/协议状态面板
```

---

## 3. 核心技术设计详解

### 3.1 协议层与双模签名容灾（融合 `openhongguo`）

1. **SDK 封装与设备档案落盘**：
   - **版本与接口隔离**　依据 Phase 0 的实测结果固定 SDK 版本或 Git 提交，并将 `pnpm-lock.yaml` 纳入版本控制。只有 `ProtocolAdapter` 调用 SDK，并将原始字段与错误码映射为项目统一的数据结构（DTO）和错误码。业务层与数据库仅依赖项目定义。升级前运行接口回归测试，保留上一稳定版本及对应锁文件以便回滚。
   - 下表依据 [`openhongguo` v0.4.1 的 Node 类型声明](https://github.com/beilunyang/openhongguo/blob/v0.4.1/bindings/node/index.d.ts#L101-L151) 和[初始化默认值](https://github.com/beilunyang/openhongguo/blob/v0.4.1/bindings/node/index.js#L159-L185)整理。该版本仅供对照，最终版本及字段由 Phase 0 验证后锁定。

   | 项目内部约定 | Node SDK 对照项 | 适配器职责 |
   | :--- | :--- | :--- |
   | `deviceProfilePath` | `createClient` 的 `profile`，可接收路径或存储对象 | 传入 `${DATA_DIR}/device-profile.json`，默认 `/data/device-profile.json`。重启复用，禁止静默改写到用户配置目录。 |
   | 播放结果 | `resolvePlayback` 返回 `playback`，还可能携带 `contentKey` 或 `contentKeyError` | 区分未受保护的可用流、授权及必要材料均有效的受保护流、返回不完整和调用异常。缺少必需字段时停止处理，敏感材料仅限服务端使用。 |
   | 业务错误 | `OpenhongguoError.code`、`retryable`、`retryAfterMs` | 根据错误码和上下文映射为业务结果，向调用方返回脱敏的原因和允许的恢复方式。 |
   | 请求预算 | `timeoutMs`、`retryAttempts`、`deviceResets` | 对照版本默认超时 30 秒、最多尝试 3 次、最多重置设备 2 次。由适配层统一控制，关闭 SDK 自动重试和自动换设备。 |

2. **授权判断与错误分类**
   - 请求播放、预解析、缓存复用和媒体续链均先确认访问权限。`playback.protected` 只说明保护状态。遇到 `DRM_PROTECTED`、必要材料缺失或授权无法确认时，停止当前播放请求并提示用户，不通过其他播放路径继续。
   - 搜索无结果或列表结束按正常空结果返回。`AUTHENTICATION_REQUIRED`、`ANONYMOUS_LIMITED`、`DEVICE_REJECTED`、`CHALLENGE_REQUIRED` 和无权访问的内容均停止自动尝试。设备维护由已解锁管理员显式发起，不因空列表、拒绝访问或限流自动重置设备。
3. **双模签名切换（环境变量只读配置，防 SSRF）**：
   - 默认模式：`builtin`（纯内置签名，零外部依赖）。
   - 通过 `OHG_SIGNER_URL` 显式选择外置服务。服务端启用认证时，主服务必须配置与之匹配的 `OHG_SIGNER_TOKEN`。第 6.3 节的可选外置 Signer 启用后须配置此认证。切换模式须更新部署配置并重建主服务，不自动切换签名模式。
   - 主服务独立启动，后台探测外置依赖。启动中、就绪、不可用分别展示对应的服务状态，只有管理员可查看签名模式及详细诊断。启动中或不可用时，保留基础页面、历史、收藏、设置、诊断和仍有效的缓存，需外置签名的请求返回 `SIGNER_UNAVAILABLE`。探测恢复后自动更新状态并恢复相关功能。
4. **上游缓存与封面防盗链**：
   - 首页/榜单/分类缓存 `5~10 min`，剧集详情与分集列表缓存 `15 min`。公共缓存只共享与访客无关的目录数据。服务端可在相同授权范围与媒体版本内复用上游候选信息，最晚在上游有效期前 `60s` 失效。有效期未知或剩余不足时不复用。客户端播放凭据不进入共享缓存。
   - 前端封面图统一添加 `referrerPolicy="no-referrer"`，必要时由白名单 `/api/proxy/image` 兜底。历史、收藏与追更中的 `cover_url` 仅作快照。按剧集 ID 缓存 `cover_expires_at`，重启后无有效期信息时重新查询元数据，过期或首次加载失败时合并刷新请求，重试一次仍失败则显示占位图。签名地址缓存不超过其剩余有效期。
5. **上游异常降级**
   - **传输重试**　适配器统一设置请求截止时间，SDK 不自行重试。同一上游读取仅在瞬时网络故障时允许重发一次。播放器重取清单或分片属于传输重试。服务端按观看实例和媒体版本下的分片或区间合并同一故障的重复请求，不能因此重置上游预算或重新解析地址。`RATE_LIMITED` 遵守上游等待提示，不立即重发。连续故障暂停请求，稍后探测恢复。
   - **业务恢复**　服务端按观看实例 `playbackId` 和本次故障记录错误分类、已用次数及处理结果。同一故障的并发请求合并处理。同一故障最多自动恢复一次，代理已处理的续链与前端发起的恢复共用该次数。新令牌或新会话沿用本次恢复记录，直到成功恢复播放进度。确认地址过期时最多重新解析一次并重取一次同版本媒体，恢复过程中不嵌套重试。令牌或会话失效时按原片时间恢复，不复用旧偏移。
   - **错误反馈**　解析接口返回脱敏的错误类别和允许动作。瞬时传输故障可在限额内重取，确认过期或会话失效可请求恢复，资源不足提示等待。权限拒绝、不可恢复错误或预算耗尽时停止自动处理。原生播放器仅提供笼统错误时，由服务端结合本次播放记录判断，客户端不得循环提交新的首次解析。
   - 上游暂不可用时优先展示仍可用的目录与详情缓存，无可用缓存时提示服务暂不可用。无法确认播放权限时停止播放并提示用户，不使用过期播放凭据。

#### 播放元数据缺失时的处理

按候选流分别核实 [播放元信息](https://github.com/beilunyang/openhongguo/blob/v0.4.1/bindings/node/types.d.ts#L438-L457) 和 [媒体流的可选字段](https://github.com/beilunyang/openhongguo/blob/v0.4.1/bindings/node/types.d.ts#L779-L804)。先满足授权和媒体身份要求，再通过统一出站层读取可信媒体元信息。可选字段缺失时按下表处理。

| 缺失字段 | 处理规则 |
| :--- | :--- |
| `duration_seconds` | 优先从可信媒体元信息补齐。仍未知时 `durationSec` 返回 `null`，允许在已知可播放区间内定位，禁用全片百分比拖动、剩余时间触发和依赖总时长的判断。 |
| `codec` | 编码未确认前不直通。只选择已确认兼容的候选流或可验证的处理路径，否则提示格式不支持。 |
| `definition` | 从可信宽高识别画质，无法识别则标为未知，不冒充指定画质。 |
| `bitrate`、`size` | 结合已知时长、文件长度或输出限制估算，信息不足时按第 3.2 节保守预留并持续监控，不以零值参与预算。 |
| `expires_at` | 沿用上文规则，未知有效期的凭据不跨请求复用。 |

### 3.2 智能播放与流媒体双轨管线（融合 `sunnysky123` + `kid941005`）

**所有新部署默认关闭 FFmpeg，只使用兼容流直通。** 采用默认处理策略 `direct_only` 时，开启 FFmpeg 后还可重新封装。需要自动转码时，管理员再将处理策略设为 `auto`，依次尝试直通、重新封装和转码。保留原地等长直通、断流后按原片位置恢复与 iOS Safari 兼容设计。

#### FFmpeg 总开关

先按第 3.1 节核验授权，再按第 3.3 节读取 `ffmpeg_enabled` 的生效值。总开关优先于处理策略、硬件加速、缓存和任务复用。直通由服务端按原音视频编码和封装交付，不调用 FFmpeg。仅复制音视频轨道并更换封装也属于重新封装，单独重编码音频也属于转码。

| 总开关 | `transcode_mode` | 直通 | 重新封装 | 重新编码 |
| :--- | :--- | :--- | :--- | :--- |
| 关闭 | 任意已保存值 | 允许 | 禁止 | 禁止 |
| 开启 | `direct_only` | 允许 | 允许 | 禁止 |
| 开启 | `auto` | 优先 | 次选 | 最后尝试 |
| 开启 | `force_transcode` | 禁止 | 不单独使用 | 必须 |

- **关闭**　冷启动及运行中均跳过 FFmpeg 版本检查、音视频处理自测与 GPU 探测。直通所需元数据由 SDK 或应用内解析取得。服务不得为补齐字段、诊断或故障恢复启动 `ffmpeg`、`ffprobe`，也不得为新请求分配处理名额、创建 HLS 目录或加入旧任务。已确认的存量播放按第 3.3 节结束。没有兼容流时提示改选画质或当前设备不支持，禁止循环重试。
- **开启**　启动、在线开启或改变处理策略时，先按策略检查所需能力，检查通过后才接受对应任务。`direct_only` 只检查版本和重新封装能力。`HWACCEL=none` 只关闭硬件加速，`auto` 和 `force_transcode` 仍可使用软件转码。检查中或失败时仅保留策略允许的可用路径，向管理员提供诊断，不影响主服务就绪。

#### 画质与选流规则

| 画质偏好或系统策略 | 选流与回退行为 |
| :--- | :--- |
| 自动画质 | 默认开启“允许降画质以优先直通”。在策略允许时按画质从高到低寻找兼容直通流，再按相同画质顺序尝试重新封装，最后考虑转码。例如 1080p 需转码而 720p 可直通时，选择 720p 并提示原因。关闭自动降画质时只在本次目标档内选流。Phase 0 优先评估 720p，是否调整默认目标由实测决定。 |
| 指定 1080p / 720p | 优先满足用户选择的画质，在该画质内先找兼容流。需要转码时遵循系统策略，目标画质不可用时提示用户选择其他画质，不自动改档。 |
| 开启 FFmpeg 时的 `auto` | 优先直通。若只有封装不兼容，优先用 `-c copy` 重新封装。只有前两种方式都不可用时才重新编码。 |
| 开启 FFmpeg 时的 `direct_only` | 只允许直通或无损重新封装。没有可用路径时提示格式不支持，禁止启动重新编码任务。 |
| 开启 FFmpeg 时的 `force_transcode` | 在符合画质偏好的候选流中选择服务端可处理的流，强制转码。 |

在总开关允许的范围内，系统转码策略约束所有画质选项和异常回退。自动画质以已授权候选中的最高已知画质为初始目标。全都未知时保留“未知”标记，只按兼容性选择。优先在同档选择终端兼容的音视频组合（如 H.264 + AAC）。举例来说，同一集有 1080p H.264 和 1080p VVC，浏览器只支持前者时，`auto` 直接选择 H.264。

选流先过滤权限不明、地址缺失及当前交付路径不支持的输入。分别核验音视频编码、封装与浏览器播放能力。直接 MP4、分片清单等输入按实际格式处理，未支持的类型不得当作 MP4 转发。FFmpeg 开启时，`direct_only` 跨画质只考虑直通和重新封装，`force_transcode` 在允许处理的候选中优先满足画质，无可用转码资源时提示用户，不自动改为直通。

#### 播放解析与请求去重

- 客户端在首次正式解析前生成 `resolveRequestId`。一次解析的网络重发沿用同一标识及参数。用户发起新的切换或恢复操作时使用新标识，预解析与正式解析分开处理。`resolveRequestId` 用于请求去重，`playbackId` 标识观看实例，`sessionId` 标识可共享的媒体任务，`start_event_id` 仅用于实际开始观看后的历史登记。
- 服务端核验身份、权限与请求配额后，在创建任务或租约之前，按设备和 `resolveRequestId` 原子登记短期内存记录。比较分集、画质、终端能力、起点与切换关系等参数。同一标识的参数冲突返回 `409`，相同请求共用处理中的结果。重复请求仍受限流和权限检查，不重复占用处理名额或重置恢复预算。
- 若首次响应丢失，客户端即使尚未收到 `playbackId` 也可凭原请求标识重取结果。只返回仍有效、未被替换的原方案，不延长租约。已失效或已取消的结果提示重新选择或恢复，不重放过期凭据。去重记录覆盖处理过程和客户端重试窗口，未确认租约到期前保留对应记录。按有效期和容量清理，不淘汰仍在处理的请求。服务重启后重新核验状态，不承诺跨重启复用内存结果。

```mermaid
sequenceDiagram
    participant Browser as 浏览器 (能力探测 + 播放器)
    participant Router as 播放决策路由 (/api/play/resolve)
    participant Protocol as openhongguo 协议层
    participant Fast as 纯 TS 原地等长 CENC 代理
    participant FFmpeg as FFmpeg 7.1+ 转码会话池

    Browser->>Browser: 探测 H.264 / HEVC / VVC / 原生 HLS 能力
    Browser->>Router: 请求播放方案 (resolveRequestId, episodeId, codecs, qualityPref, startSec, prefetch)，切换时附实例和序号
    Router->>Router: 校验身份、权限和配额，登记解析请求或复用同一请求的结果
    Note over Browser,Router: 以下为首次处理流程。重复请求复核有效性后返回原结果，不另建任务或租约。
    Router->>Protocol: 请求已授权的候选流及有效期
    Protocol-->>Router: 返回归一化媒体信息或业务错误

    Router->>Router: 检查授权与结果完整性，按总开关、画质、终端能力和策略选流

    alt 权限或必需材料缺失
        Router-->>Browser: 返回不可播放原因，停止处理
    else 预解析
        Router-->>Browser: 仅返回候选路径、有效期与预热状态，不签发播放凭据或启动媒体任务
    else 策略允许直通且浏览器兼容所选流
        Router->>Router: 为当前设备和 playbackId 独立签发 streamToken
        Router-->>Browser: PlaybackPlan (direct, /api/stream/direct/:token)
        Browser->>Fast: GET /api/stream/direct/:token (Range: bytes=0-1 / bytes=...)
        Fast->>Fast: 校验设备、观看实例、凭据有效期和媒体范围
        Fast->>Fast: 原地等长覆写 encv->avc1/hvc1 & 加密Box->free + 实时 AES-CTR 解密
        Note over Fast,Protocol: 仅确认地址过期、仍获授权且媒体版本一致时续链
        Fast-->>Browser: 返回所请求的同版本区间，失败时按响应阶段恢复
    else FFmpeg 已开启且允许重新封装或转码，处理路径可用
        Router->>FFmpeg: 复查开关和资源预算，复用匹配会话或完成名额交接后准备新会话
        FFmpeg-->>Router: 就绪后提供实际处理路径与时间映射
        Router-->>Browser: PlaybackPlan (hls, /api/stream/hls/:sessionId/:watchToken/index.m3u8)
        Browser->>FFmpeg: 按观看实例逐次鉴权读取 EVENT 清单与分片，按原片目标时间起播
        FFmpeg-->>Browser: 标准 HLS 流，按第 5.2 节选择原生 HLS 或 hls.js
    else 无符合策略的处理路径
        Router-->>Browser: 提示可选直通画质或当前格式不可用，不自动重试
    end
```

#### 播放方案与时间基准

正式解析通过共享的 `PlaybackPlan` 返回以下信息。前端按处理路径显示状态，不能仅凭 `mode` 判断是否转码。

| 字段 | 约定 |
| :--- | :--- |
| `mode`、`url`、`expiresAt` | 交付格式为 `direct` 或 `hls`，附服务端播放地址及访问期限。直通地址中的 `streamToken` 仅限当前观看实例使用。绝不下发上游凭据。 |
| `resolveRequestId`、`switchSeq` | 回传请求标识和本次选择的序号，客户端据此忽略已被后续选择替代的结果。 |
| `sessionId`、`watchToken` | 仅 HLS 返回。前者关联媒体任务，后者用于当前观看者的清单、媒体读取和租约通知。 |
| `playbackId`、`targetSec` | 服务端为每个观看实例签发独立标识，关联恢复预算和观看者租约。`targetSec` 为本次原片目标秒数，首次从头播放为 0。复用 HLS 任务时各观看者的标识和目标互相独立。 |
| `processing`、`decodeMode`、`encodeMode` | 实际路径为 `direct`、`remux` 或 `transcode`。转码时分别标记软硬件解码与编码。普通用户只看到本次路径，不含设备和驱动详情。 |
| `effectiveQuality`、`qualities`、`fallbackReason` | 实际画质（未知时为 `null`）、可选画质及变更原因。无法满足指定画质时提示用户重新选择。 |
| `durationSec`、`sourceStartSec`、`mediaStartSec` | 原片总时长（未知时为 `null`）、当前输出首个可播放点对应的原片秒数，以及同一点的播放器时间。按实际生成的时间戳确定，不能直接套用请求的 `startSec`。 |

原片位置按 `sourceStartSec + (currentTime - mediaStartSec)` 计算。起播时反向换算为 `mediaStartSec + (targetSec - sourceStartSec)`，根据播放器实际时间轴校准首个可播放点。原片位置不得小于 0，总时长已知时限制在原片时长内。直通时两个起点通常均为 0。拖动、切画质、历史写入和过期恢复统一使用原片绝对秒数。若重新封装对齐到更早的关键帧，播放器按映射定位到目标秒数。会话已生成的分片长度不代表原片总时长。

#### 关键工程实现细节
- **纯 TS 原地等长 CENC 流式解密器（Fast Path）**：
  - **原地等长覆写**　仅对已获授权且结构受支持的 `cenc-aes-ctr` 输入执行。对可识别的 `encv` 按原始编码等长恢复 `avc1`/`hvc1` 等标识，将已确认可移除的加密 Box（`sinf`/`senc`/`saio`/`saiz`/`pssh` 等）的 type 字段等长替换为 `free`，保留各 Box 的长度、文件总长与 `stco`/`co64`/`mdat` 偏移。等长只保证偏移可对齐，每个响应区间的输出还需与授权测试样本的标准结果逐字节一致。
  - **封装和回退时点**　兼容常规 MP4（若 `moov` 位于文件尾部则先以 Range 读取并缓存）与分段 fMP4（解析 `moof`/`senc`/`trun`）。响应头发出前遇到不支持的结构，可按策略重新选流，由播放器取得新方案。发送 MP4 响应头后中断时，结束旧响应，由播放器按原片位置重新解析，禁止在同一响应中切换文件或返回 HLS 清单。`direct_only` 始终禁止重新编码。
  - **HTTP Range**　无 Range 请求返回完整的 `200`。先按下述 `If-Range` 规则决定是否处理范围。有效单区间含 `bytes=0-1`、开放区间及后缀区间，返回 `206`、准确的 `Content-Range` 与 `Content-Length`，并声明 `Accept-Ranges: bytes`、`Content-Type: video/mp4`。不可满足的单区间返回 `416` 和 `Content-Range: bytes */<total>`（`<total>` 为文件总字节数）。MVP 对合法多区间请求忽略 Range 并返回完整 `200`。上游忽略 Range 时，仅在能准确生成所需区间时返回 `206`，否则中止并重新协商，不能把整文件标为局部响应。
  - **条件范围请求**　按 [RFC 9110 §13.1.5](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.5) 先确认授权、令牌及绑定的资源仍有效。无 Range 时忽略 `If-Range`。两者同时存在时，仅强 `ETag` 匹配或可作强校验器的 `Last-Modified` 日期精确匹配才按 Range 处理。不匹配、弱标签或缺少可信校验依据时忽略范围，对当前仍有效的资源返回完整 `200`。校验器必须对应实际交付的字节表示，不直接沿用变换前的上游标签。原资源已失效时终止旧方案，重新解析后按秒数恢复，不把其他版本作为旧资源返回。
  - **直通观看凭据**　预解析只预热服务端候选信息。正式解析复核授权后，为每个观看实例签发独立、短时、可撤销的 `streamToken`，绑定设备身份、`playbackId`、访问范围、分集、具体流标识、编码、封装、可验证的媒体版本与有效期。每次读取（含 Range）均核验设备 Cookie 和凭据关联，按观看实例分别统计流量及恢复次数。相同解析请求的幂等重发可取回同一有效方案，不延长凭据期限。
  - **独立撤销**　新方案接管后撤销被替换的旧凭据，正常退出时尽力通知服务端撤销。通知丢失时按有效期回收。迟到的退出通知只作用于指定旧令牌，不影响同一设备的其他标签页或同一 `playbackId` 的新令牌。应用与反代日志对凭据路径脱敏。
  - **同版本续链**　HTTP `403`/`410` 不能单独证明地址过期。仍有权限且确认过期时，在同一访问范围内按媒体版本合并一次刷新，遵守第 3.1 节预算。用可信的不可变版本标识或强校验器确认是同一份字节表示后才能沿用原偏移。画质、编码或文件长度相同均不足以证明一致。版本不明、文件已变或本地令牌到期时，放弃旧偏移，按原片时间重新解析并核验权限。
- **FFmpeg 7.1+ 按需转码兜底（Fallback Path）**：
  - **按格式探测能力**　采用 **FFmpeg 7.1+**（`jellyfin-ffmpeg7` 或 `BtbN/FFmpeg-Builds`）。总开关开启且策略允许转码时，使用短样片分别测试 H.264、HEVC、VVC 的软件解码、硬件解码及 H.264 硬件编码能力。禁用硬件加速时跳过硬件测试，将未探测与不可用分开记录。FFmpeg 版本、驱动名称和 GPU 是否存在均不足以判定某种格式能否硬解。
  - **短剧 `EVENT` HLS**　使用 `#EXT-X-PLAYLIST-TYPE:EVENT`，分片生成后即可播放，整集完成后写入 `#EXT-X-ENDLIST`。2 秒是目标时长。仅重新封装时保留原关键帧分布，实际分片可能更长。转码时将关键帧间隔与切片目标对齐。清单只追加分片，已发布的分片内容和会话起点保持不变。
  - **点播起点**　即使清单仍在追加、尚无 `#EXT-X-ENDLIST`，也按点播处理。首次观看从原片第 0 秒开始，续播、切画质和拖动以各自的 `targetSec` 为准。禁止跟随直播边缘自动跳转。复用前确认会话覆盖目标位置，第二位观看者不得继承第一位的播放进度。
  - **独立拖动与复用**　先查授权和目标时间是否在已生成的可播放范围。可直接定位时复用当前会话。超出范围且等待超过约定时限时，以原片 `startSec` 申请独立会话，先按下述规则检查资源。复用其他会话要求访问范围相容、源版本、画质、输出策略和实际起点一致，且能满足目标位置。复用任务不共享访问凭据，清单及分片逐次鉴权。
  - **HLS 观看凭据**　每个观看实例获得独立、短时、可撤销的高熵随机凭据 `watchToken`，服务端将其绑定到设备、`playbackId`、`sessionId`、访问范围与有效期。共享媒体文件，分别生成观看者清单。有效租约续期时可同步更新服务端的凭据期限，不超过授权期限。入口清单、子清单、初始化段和每个分片的地址均须保留该凭据路径，不依赖自定义请求头或父清单查询参数的继承，兼容 iOS 原生 HLS。
  - **逐次鉴权与撤销**　服务端校验凭据、设备、当前租约和请求资源的关联。仅凭设备 Cookie 和 `sessionId` 不能读取媒体。观看实例退出、被替换或租约失效时只撤销对应访问权。恢复时重新核验并按需签发新凭据。观看者专属响应禁止共享缓存，应用与反代日志对凭据路径脱敏。
  - **解码与编码分别选择**　优先使用实测可用的硬件解码器，再按 `QSV → VAAPI → NVENC → libx264 (veryfast)` 选择兼容的 H.264 编码器。例如，VVC 硬解不可用但软件解码与 H.264 硬编可用时，采用 CPU 软解和 GPU 硬编。若硬编也不可用，按资源限额评估纯软件转码。管理员诊断页分别展示解码、编码、驱动与设备权限状态。
  - **处理与空间限额**　直通不占 FFmpeg 名额。启用 FFmpeg 后，重新封装和转码合计默认最多 1 路（`MAX_TRANSCODE_JOBS=1`）。部署者可按资源调整总上限，纯软件转码仍最多 1 路。复用同一任务不重复计数。新任务启动超时默认 20 秒。超时或启动失败时，若进程未创建则直接释放预留名额，已创建则先终止并确认退出。达到限额时，仅在自动画质且策略允许时改选直通流，其余情况提示资源不足。
  - **统一播放切换**　拖动、切换画质、上下滑切集、手动选集、自动连播和切换其他短剧共用调度规则。每个播放器实例使用独立 `playerId`，对每次正式选择递增 `switchSeq`，重发沿用原序号。服务端按设备和播放器记录最新序号，拒绝更早的选择，取消待处理的旧请求并释放其预留资源。迟到结果不得接管播放器或新增观看历史。预解析不改变当前选择。
  - **新旧实例交接**　同集拖动、切画质与恢复沿用 `playbackId`，切集或换剧通过 `replacesPlaybackId` 指明要替换的原实例，并为新内容分配新的 `playbackId`。服务端核对原实例的设备和播放器归属，保留必要的关联信息供上一集租约释放后核验。切换前保存原片位置。先查兼容任务，再查空闲名额。正常切换在新方案起播后释放旧关联，自动连播在上一集结束时释放该观看者的旧租约。
  - **名额不足时的交接**　若当前观看者独占旧任务且停止它可腾出所需名额，先核验新任务容量，在调度锁内复查最新序号与其他租约，预留交接名额并停止旧任务。确认旧进程退出后才把名额交给新任务，无需等待旧租约自然超时。取消已启动但尚未生效的切换时，仅回收不再有观看者的任务。全程遵守总并发与纯软件上限。
  - **共享与失败处理**　有其他有效观看者时保留原任务，不抢占名额，切换成功后只释放当前观看者的旧关联。从申请交接起，等待名额和启动新任务共用 20 秒的默认超时预算，到期仍无资源则提示用户，并保留原播放入口。新任务启动失败时按进程退出规则释放名额与预留空间，优先恢复仍可用的原会话，否则提供重试当前选择或从已保存位置手动恢复的入口。
  - **进程与名额**　确认 FFmpeg 正常结束、异常退出或被终止后，立即释放对应的处理名额和未写出的空间预留，同一进程只释放一次。已完成的 HLS 会话可继续凭有效租约读取或复用，不再占用处理名额。分片等已写入文件仍占用实际存储空间，直到会话清理。
  - **实际容量**　`TMP_SIZE` 控制 `/tmp` 的挂载大小，默认 512 MiB。服务启动时及每次预留新任务空间前，通过 Node.js `fs.statfs()` 查询 `/tmp`，运行期间定期复查。总容量按 `blocks × bsize` 计算，当前可用空间按 `bavail × bsize` 计算。以实际挂载为准，探测失败时暂停接收新的 FFmpeg 任务并提示管理员，直通继续可用。
  - **容量预算**　按预计输出码率和剩余时长估算新增字节。从实际可用空间中扣除任务尚未写出的预留量及应用、SQLite 等非媒体用途的安全余量，结果最低为零。已写入文件的占用已反映在可用空间中，不重复扣减。写入时同步减少对应预留。缺少可靠码率或时长时，按输出上限和可分配余量设定保守的任务字节上限，无法安全预留则降级或拒绝新任务。检查和预留须原子完成，回收时释放预留量。持续统计活跃、已完成待回收及拖动会话的实际字节数。接近上限时先回收无人使用的会话，再按策略降级或拒绝新任务。写入前检查剩余空间，超出预算时停止对应任务并提示，避免挤占其他播放和数据库写入空间。
  - **观看者租约**　每个 `playbackId` 独立维护播放、暂停和离开状态。新建观看者关联时，在 HLS 方案就绪后建立一份 45 秒初始租约，首次有效播放状态通知确认该租约。响应丢失且无人确认时，到期自动释放租约及无人使用的任务。只有有效的播放状态通知或播放期间的心跳可以续期。清单和分片请求只做鉴权与流量统计，不能延长租约。暂停时显式通知服务端并停止心跳，自首次收到该次暂停通知起保留 45 秒恢复窗口。重复暂停通知不延长窗口。离开时尽力释放租约，通知丢失时按最后一次有效保活超时回收。迟到的旧心跳不能取消暂停或复活已释放的租约。
  - **会话清理**　最后一个观看者离开或所有租约到期后，若进程仍运行则终止并确认退出，按上述规则释放名额。删除 `/tmp/hg-hls/:sessionId` 并复核实际可用空间。进程已结束时不重复释放名额。仍有其他有效观看者时只释放对应租约和访问凭据。恢复前先校验权限和会话状态，原会话可用则按暂停位置继续，已回收则按原片位置重新解析。容器启动时清理异常退出遗留目录，收到 `SIGINT`/`SIGTERM` 时统一回收子进程。

### 3.3 零登录 Cookie 惰性落库与 SQLite 数据模型

#### 匿名身份机制（零门槛 + 惰性落库防膨胀）
1. **首访身份初始化**　页面启动时通过 `GET /api/user/prefs` 初始化 `hg_uid`，同一页面的并行请求共用一次初始化。跨标签页使用同源协调机制串行初始化，等待方在获得执行权后复查身份。普通目录响应、健康检查与其他并发请求不各自签发新身份。
   - 若初始化时不存在，生成高熵随机 UUIDv4，通过 `Set-Cookie: hg_uid=<id>; Path=/; Max-Age=31536000; SameSite=Lax; HttpOnly` 下发（仅当请求直接经 HTTPS 到达，或受信任的反代传入 `X-Forwarded-Proto: https` 时动态附加 `Secure`，确保局域网 `http://NAS_IP:3000`（默认发布端口）与公网 HTTPS 均可正常持久化，并在活跃访问时滚动续期）。
   - **Cookie 作用域**　默认设备 Cookie 名为 `hg_uid`，管理员会话使用独立的 `hg_admin`。两者均不设置 `Domain`，仅发送给签发主机。多实例部署为每个实例设置不同且稳定的 `COOKIE_INSTANCE_ID`，分别使用 `hg_<实例标识>_uid`、`hg_<实例标识>_admin`。后文的 `hg_uid` 代表当前实例的设备 Cookie。变更实例标识会改变 Cookie 名称，旧身份不会自动迁移。
   - 个性化读写、预解析和正式播放在身份确认后发起。写请求缺少有效身份时拒绝写入，客户端重新初始化后再提交，不能将一次操作分别写入不同设备。
   - **惰性落库**　首次只读访问不创建 `clients` 记录。首次上报播放进度、主动清空历史、收藏、追更或保存偏好时，在事务中执行 `INSERT OR IGNORE INTO clients`，记录创建时间和 `last_seen_at`。
2. **活跃时间与清理**　已建档设备在有效访问、观看或个人数据操作时更新活跃时间，同一设备最多每小时写一次。健康检查、定时任务和后台预解析不计活跃。每日清理时在同一事务中复查 `last_seen_at`、收藏和追更记录。仅删除超过 180 天无活跃且两类关联均为空的设备，同时清理其历史、开始事件记录与偏好。
3. **开始事件去重**　实际开始观看时生成唯一 `start_event_id`，按设备和剧集串行提交，重发必须携带相同标识、`history_generation` 与首次请求所依据的 `base_epoch`（该剧当前 `play_epoch`，首次为 0）。服务端先检查历史代次，再查询 SQLite 的 `playback_starts`。同一设备、同一历史代次内，重复事件的剧集和分集一致时返回原分配结果，不改变当前进度。同一标识对应不同内容时拒绝。
   - 未命中时仅在 `base_epoch` 与当前值相等时递增 `play_epoch`，在同一事务内保存开始事件与历史记录。去重记录跨重启保留 24 小时，过期后清理。即使记录已清理，旧事件的 `base_epoch` 也不能覆盖更新的会话。发生冲突时刷新历史，禁止将旧请求改成新事件自动提交。
4. **进度顺序**　该次播放的心跳、暂停与切集上报携带 `history_generation`、`play_epoch` 和递增的 `event_seq`。同次播放重新解析或切换画质不重置序号。按当前历史代次、最新播放会话及事件序号原子校验，忽略旧心跳和重复事件。新事件允许主动回看，不按最大播放秒数覆盖。
   - **退出与断网**　每 5 秒、暂停和切集时保存进度。进入后台或触发 `pagehide` 时，合并同一进度的重复通知，尽力提交最后位置。断网或未确认时，仅短期保留当前设备、剧集及会话的最新待提交事件。重连或页面恢复后先核对身份、历史代次与会话，仍有效时沿用原序号重发。过时、已确认或身份不符时丢弃。
5. **清空历史**　在同一写事务内先确保设备记录存在，再递增 `history_generation`，最后删除该设备的历史及对应的开始事件记录。首次清空或历史为空时也必须递增，提交后返回新代次。客户端废弃旧进度上报标识及内存和本地暂存的待发送历史事件，旧代次上报不能重建历史。新一次主动观看才能登记新会话。

#### 数据库表结构（SQLite WAL 模式，`/data/hongguo.db`）

```mermaid
erDiagram
    clients ||--o{ watch_history : "has"
    clients ||--o{ playback_starts : "deduplicates"
    clients ||--o{ favorites : "has"
    clients ||--o{ subscriptions : "tracks"
    clients ||--o| client_prefs : "configures"

    clients {
        text id PK "hg_uid (UUID)"
        integer created_at
        integer last_seen_at
        integer history_generation "清空历史时递增，默认 0"
    }

    playback_starts {
        text client_id PK,FK
        integer history_generation PK
        text start_event_id PK
        text series_id
        text episode_id
        integer play_epoch "首次登记返回的会话序号"
        integer created_at "用于清理超过 24 小时的记录"
    }

    watch_history {
        text client_id PK,FK
        text series_id PK
        text title
        text cover_url
        text episode_id
        integer episode_no
        integer total_episodes
        real position_sec "原片绝对秒数"
        real duration_sec "原片总时长，未知时为 NULL"
        integer play_epoch "该剧当前播放会话序号"
        integer event_seq "已接受的最新进度事件序号"
        integer updated_at
    }

    favorites {
        text client_id PK,FK
        text series_id PK
        text title
        text cover_url
        integer total_episodes
        integer created_at
    }

    subscriptions {
        text client_id PK,FK
        text series_id PK
        text title
        text cover_url
        integer last_known_ep "上次可靠集数，首次未知时为 NULL"
        integer last_watched_ep "实际观看到的最高集号"
        integer ack_ep "已确认更新至第几集"
        integer is_completed "1=已确认最终集数并完结"
        integer completion_pending "1=已收到完结信号，最终集数待确认"
        integer has_update "1=有新集数红点"
        integer last_checked_at
        integer updated_at
    }

    client_prefs {
        text client_id PK,FK
        text theme "system | dark | light"
        real playback_rate "常驻倍速 0.75 / 1.0 / 1.25 / 1.5 / 2.0，默认 1.0"
        text quality_pref "auto | 1080p | 720p"
        integer auto_next "1=自动连播"
    }

    system_settings {
        text key PK "ffmpeg_enabled | allow_quality_downgrade | transcode_mode | hwaccel | check_interval_hours"
        text value "JSON 序列化配置值"
        integer updated_at
    }
```

#### SQLite 迁移、备份与恢复

- 使用有序、版本化的 Drizzle 迁移，记录已应用版本。首次空库直接初始化。每次升级前检查当前结构与目标版本，遇到高于应用支持范围的数据库时停止启动，禁止自动降级或重建。
- 已有数据库需要变更结构时，先暂停写入及后台任务。以源库标识、源结构版本、目标迁移版本和包含 WAL 已提交内容的一致性数据指纹判定是否为同一次升级。重试时检查已有快照的完整性及来源。仅当版本、数据状态均一致且快照有效时复用，不能只看文件名、大小或主库修改时间。
- 首次升级、源数据已变化或原快照失效时，使用 [SQLite 在线备份机制](https://www.sqlite.org/backup.html)生成一致性快照，记录时间、版本、指纹和对应应用版本。写入 `/data/backups` 的临时文件，完成完整性校验后原子发布，再开始迁移。空间不足、备份或校验失败时停止升级并保留原库。
- 迁移与版本记录在事务内提交。失败时回滚并停止启动，记录源版本、目标版本、失败阶段及快照复用情况。重复启动遇到同一失败不得反复生成相同快照或在进程内无限重试。
- **备份保留**　升级成功且通过启动检查后默认保留最近 3 份有效升级备份。另保留至多 1 份待重试的已验证快照和 1 个受限的临时文件。每次尝试前清理确认无人使用的残留临时文件，按本次一致性快照预计大小设定临时文件字节上限并预留迁移所需空间。超过限额立即停止并清理未完成文件。失败时也执行清理，新快照验证成功前不得删除最后一份有效备份。
- 应用镜像回滚前先核对结构兼容性。旧版不兼容时停止写入，另存当前库，使用匹配旧版的快照在独立位置验证后再恢复，避免混用旧 WAL 文件。恢复旧快照会影响备份后的新增记录，须明确恢复时间点并保留回退前的数据副本。

#### 配置来源与生效规则

| 配置类别 | 生效顺序和修改方式 |
| :--- | :--- |
| 部署者控制 | `ADMIN_TOKEN`、`ALLOW_INSECURE_HTTP_ADMIN`、`TRUST_PROXY`、`COOKIE_INSTANCE_ID`、签名服务、监听地址、数据目录、总并发与容量上限由部署配置控制，界面锁定。敏感项仅显示是否配置。 |
| 在线开关 | `ffmpeg_enabled`、`allow_quality_downgrade` 分别控制 FFmpeg 和自动画质下的降档。依次读取 SQLite 已保存布尔值 → `FFMPEG_ENABLED`、`ALLOW_QUALITY_DOWNGRADE` 环境初值 → 内置默认值（分别为 `false`、`true`）。所有部署使用第 6.3 节的相同初值。 |
| 可编辑项 | `transcode_mode`、`hwaccel`、`check_interval_hours` 按 SQLite 已保存值 → 环境初始值 → 内置默认值（`direct_only`、`none`、6 小时）取值。`TRANSCODE_MODE`、`HWACCEL`、`CHECK_INTERVAL_HOURS` 只提供初值。HEVC 与其他编码共用第 3.2 节策略。 |
| 恢复默认 | 删除对应 SQLite 覆盖值，重新读取环境初值或内置默认值。管理员设置页逐项显示生效值、环境初值（未设置时标出内置默认值）、取值来源、是否有 SQLite 覆盖及能否编辑，并预览恢复后的值，保存前校验部署限制。启用硬件处理时再校验硬件可用性，关闭 FFmpeg 时不触发探测。 |

保存成功后，新解析使用最新策略，不得复用输出策略不匹配的旧任务。除管理员明确要求立即停止外，现有播放会话保留原输出直至结束或重新解析。追更周期修改后重新计算下次执行时间。重启后仍按同一优先级读取。

**在线切换 FFmpeg**　管理员保存设置或恢复默认后即时生效，无需重建容器。关闭时保留原处理策略和硬件偏好，实际只允许直通。再次开启前展示将恢复的处理策略，允许在同一次保存中修改。

1. **正常关闭**　在调度锁内更新生效状态，取消排队请求，释放预留名额并停止未完成的探测。撤销未确认的租约及凭据，回收没有已确认观看者的处理任务。仅已确认的观看者可凭原租约继续使用原任务，按原规则续期和回收。仍有此类任务时显示“正在结束已有任务”，最后一个结束后显示“已关闭”。切集、重建、迟到的探测结果和未确认方案重取均不得绕过开关。
2. **立即停止**　管理员关闭后可另行确认停止剩余 FFmpeg 任务。逐一撤销相关观看凭据，终止仍在运行的进程，确认退出后按第 3.2 节释放名额并清理分片。受影响的播放器保留原片位置并提示重新选流，正在直通的观看者不受影响。
3. **重新开启**　显示“检查中”，按第 3.2 节检查。设置页分别展示配置值、运行状态和失败原因。启动任务、复用和签发凭据前都复查当前策略。

**媒体配置版本**　将 `media_config_revision` 与全局设置版本分开。使用每次服务启动时新生成的唯一标识和本次运行的递增序号，重启后旧版本立即失效。仅在 FFmpeg 开关、处理策略或硬件加速的生效值发生变化时递增序号。保存和恢复默认共用此规则。调整追更周期或自动降画质选项不改变媒体配置版本。自动降画质选项在下次选流时生效。

发起探测时记录媒体配置版本，完成时只接受当前版本的结果。版本变化后仍需探测的能力由新版本重新检查。立即停止时在调度锁内同时核验版本和关闭状态，拒绝跨重启或重新开启前的旧请求。

**环境变量解析**　Node.js 将环境变量作为字符串读取，配置模块在启动时统一校验。`FFMPEG_ENABLED`、`ALLOW_QUALITY_DOWNGRADE` 等布尔项只接受明确的 `true` 和 `false`，未配置时采用各自的安全默认值，非法值拒绝启动并指出变量名。禁止通过字符串真值或 `z.coerce.boolean()` 解析。`ALLOW_INSECURE_HTTP_ADMIN` 默认关闭。`TRUST_PROXY` 默认和显式 `false` 均关闭代理信任。启用时须明确列出受信任的 IP 或 CIDR，拒绝无范围的 `true` 和无效地址。

### 3.4 定时追更机制（防限流优化）

- 后端内置轻量定时调度器（默认每 6 小时执行一次，管理员解锁后可在设置页手动触发）。
- 定时任务仅处理 `is_completed = 0` 的订阅，按 `series_id` 去重。连载中按常规周期检查。`completion_pending = 1` 的待确认剧集保留低频复查，管理员手动检查时也包含这些剧集。只有确认最终集数并置 `is_completed = 1` 后才停止轮询。
- 按每批 `10~20` 部通过 `ProtocolAdapter` 批量获取剧集信息（SDK 方法 `getSeriesBatch(seriesIds)` 待 Phase 0 验证），批次间增加 `1~2s` 随机抖动间隔，防止触发上游匿名限流。
- 订阅时用当时可见的可靠最新集数初始化 `last_known_ep` 和 `ack_ep`。首次集数未知时保留空值，首次取得可靠集数后建立基准。此后分别更新每个订阅，缺失、异常为空或暂时减少的集数不得覆盖可靠值。缺失状态时不推断完结。
- 收到完结信号但最终集数缺失、不可信或小于已知集数时，置 `completion_pending = 1`、`is_completed = 0`。后续用详情或完整分集列表核对，确认完结且最终集数可靠后，在同一事务内先更新最新集数和红点，再清除待确认标记并置为已完结。若明确恢复连载则清除待确认状态，恢复常规轮询。
- **已完结后的复核**　已确认完结的剧不再定时轮询。已订阅用户主动打开详情、重新进入播放页或刷新订阅时，按需复核相应剧集。管理员手动全量检查也覆盖已完结剧。按 `series_id` 合并短期重复请求，沿用分批、限流和错误处理规则。不使用过期缓存或早于最近核对时间的结果更新状态。普通页面预加载及下一集预解析不触发复核。
- **恢复连载**　可靠结果明确恢复连载或确认有新增分集时，将 `is_completed` 和 `completion_pending` 置为 0，恢复常规轮询。按下述规则更新集数及红点，保留已读位置。若同次已核实新的最终集数和完结状态，先登记更新，再按完结规则停止轮询。上游异常或证据不足时保留原有记录。
- 建立基准前 `has_update` 为 0，之后 `has_update` 由 `last_known_ep > ack_ep` 决定。观看新增剧集时按实际观看到的最高集号推进 `last_watched_ep` 和 `ack_ep`。手动消红仅确认用户本次看到的最新集号，不改变观看记录，也不清除之后到达的更新。两个位置均不回退。例如从 10 集更新到 13 集，只观看第 11 集仍保留红点，看至第 13 集或手动确认至第 13 集才清除。

### 3.5 安全与防滥用设计

- **系统管理默认只读**　观影以及当前设备的历史、收藏、追更与偏好读写保持免登录。管理权限由服务端逐次校验，匿名设备 Cookie `hg_uid` 不授予管理权限。

  | 管理状态 | 可用功能 |
  | :--- | :--- |
  | `ADMIN_TOKEN` 未配置或为空 | 允许查看基础服务状态和非敏感配置。禁用管理员解锁、详细诊断和全局管理写操作，设置页提示如何配置口令。 |
  | 已配置，尚未解锁或会话失效 | 只读范围同上，仅在下述允许的连接上可输入口令解锁。 |
  | 管理员会话有效 | 可查看详细硬件、协议与设备诊断，可开关 FFmpeg、停止剩余处理任务、调整自动降画质、全局转码策略及追更周期、重置上游设备或手动触发全局追更。 |

- **管理连接要求**　普通观影和个人数据继续支持局域网 HTTP。管理员解锁、会话使用、详细诊断和管理写操作默认只允许 HTTPS 或经服务端确认的本机回环直连。局域网 HTTP 默认禁用管理，公网 HTTP 始终禁止。服务端逐次判断，页面在不允许的连接上不收集口令，只显示切换至 HTTPS 的提示。仅信任明确配置的反代提供的协议和客户端来源，不能单凭 `Host`、私网地址或 Docker 网桥地址认定为本机。
- **局域网兼容选项**　部署者可显式设置 `ALLOW_INSECURE_HTTP_ADMIN=true`，仅用于可确认来源的受信任局域网直连，默认关闭。启用时须显示口令与会话可能明文传输的风险提示。无法可靠区分来源时拒绝解锁，任何场景均不免除管理员口令和会话校验。
- **管理员会话**　验证接口限流。验证成功后签发独立的 `HttpOnly`、`SameSite=Lax` 管理员会话 Cookie，名称遵循第 3.3 节的实例规则，HTTPS 下启用 `Secure`。默认有效期 24 小时，主动退出、到期或更换口令后旧会话失效。管理写请求校验会话并防护 CSRF。浏览器不将管理员口令写入本地存储，日志对口令、会话凭据和其他敏感信息脱敏。
- **出站访问边界**
  - **固定依赖**　上游协议服务与外置 Signer 仅连接各自配置的目标。内部签名服务限定到部署指定的协议、主机与端口，不接收前端地址或转发到任意重定向目标。该例外不适用于媒体或封面请求。
  - **媒体与封面**　视频使用服务端签发的短时访问凭据，封面代理仅接受允许的 CDN 地址。公共媒体、封面各自限制协议、域名和端口，阻止私网、回环、链路本地及云元数据地址。
  - **实际连接**　由统一出站层处理直通、封面、重新封装和转码的网络输入。校验解析得到的 IPv4/IPv6，连接时绑定已核验目标并核对实际对端。手动跟踪重定向最多 3 跳，每一跳和嵌套清单引用都重新校验。FFmpeg 仅消费经此层处理的受控输入，不独立获取未校验的网络资源。
- **反代适配与速率限制**　`TRUST_PROXY` 默认关闭。使用 Nginx、Caddy 或 Cloudflare Tunnel 时，仅信任显式配置的代理地址或网段，仅从受信任的代理读取转发的客户端 IP 和协议。局域网、Docker 网桥地址及转发头均不能授予管理权限。对 `/api/play/resolve`、`/api/stream/hls/*` 按客户端真实 IP / `hg_uid` 施加合理速率限制与并发转码配额，防止公网恶意打满服务器 CPU。
  - 预解析与正式解析都计入请求配额。直通、HLS 清单、分片和封面代理按实际请求及流量分别限制。全局处理任务和空间限额见第 3.2 节。
- **缓存隔离**　仅共享公共目录、符合缓存条件的封面与静态资源。带 `Set-Cookie` 的响应、个人接口、系统状态与设置、管理员接口、播放解析、受限媒体与凭据响应使用 `Cache-Control: private, no-store`，反代不得缓存这些响应。服务端复用媒体任务或文件时仍逐次鉴权。前端按设备和权限隔离查询缓存，退出、会话到期或权限变化时清除敏感查询结果并重新获取基础状态。

---

## 4. API 接口设计概览

| 分组 | 方法与路径 | 说明 |
| :--- | :--- | :--- |
| **内容发现** | `GET /api/catalog/discover` | 首页精选 / 频道流（分页、类型筛选） |
| | `GET /api/catalog/rank` | 短剧排行榜 / 演员榜 |
| | `GET /api/catalog/search` | 关键词搜索（支持真人剧/漫剧筛选、分页） |
| | `GET /api/catalog/search/meta` | 返回热搜榜（`hotSearch`）与搜索轮播提示词（`searchCues`） |
| | `GET /api/catalog/search/suggest?q=` | 搜索框实时联想词 |
| | `GET /api/catalog/series/:id` | 短剧详情、多季列表（`seasons`）、分集列表与相关推荐 |
| | `GET /api/catalog/album/:id` | 多季合集详情 |
| **播放与媒体** | `POST /api/play/resolve` | 传入 `episodeId`、画质偏好、终端能力，可选原片 `startSec` 与 `prefetch`。正式解析携带 `resolveRequestId`、`playerId` 和递增的 `switchSeq`。网络重发沿用原标识、序号及参数，同一请求标识的参数冲突返回 `409`。拖动、切画质或恢复附原 `playbackId` 与原因，切集或换剧附 `replacesPlaybackId`。服务端核验实例归属、目标位置和恢复预算，返回 `PlaybackPlan` 或脱敏错误及允许动作。预解析仅返回候选信息、期限和预热状态，不签发客户端播放凭据。 |
| | `GET /api/stream/direct/:token` | 按设备、观看实例、授权范围、有效期及媒体版本逐次核验直通令牌，对有效资源依 `If-Range` 和 Range 返回 `200`、`206` 或 `416`。仅在已确认过期且同版本时续链。 |
| | `DELETE /api/stream/direct/:token` | 核验当前设备与指定令牌的绑定，幂等撤销该直通凭据，不影响其他观看实例或更新后的凭据。 |
| | `GET /api/stream/hls/:sessionId/:watchToken/*` | 逐次核验设备、观看凭据、对应租约与资源范围，返回入口清单、子清单、初始化段或分片。读取不续期，已回收会话按原片时间请求恢复。 |
| | `POST /api/stream/hls/:sessionId/heartbeat` | 校验设备及请求体中的 `playbackId`、`watchToken` 与会话的绑定关系，按递增状态序号处理播放、暂停、恢复、离开及保活通知。首次播放通知确认租约。重复通知幂等，过时通知忽略。仅当前播放状态可续期，回收后不得靠心跳重建。 |
| | `GET /api/proxy/image?url=` | 可选封面图白名单代理（防盗链兜底 + 强缓存） |
| **个人数据** | `GET / PUT /api/user/prefs` | GET 统一初始化设备身份并返回偏好和当前历史代次，首次只读不建档。PUT 保存偏好，按 `PLAYBACK_RATES` 校验常驻倍速。 |
| | `GET / PUT / DELETE /api/user/history` | GET 返回历史与当前会话序号。PUT 登记时传 `start_event_id`、历史代次及 `base_epoch`，返回分配的 `play_epoch`。之后每 5 秒及暂停、切集时按第 3.3 节上报原片绝对位置和事件序号。进入后台或离开页面时尽力补报，重连补发沿用原代次、会话和事件序号。DELETE 即使历史为空也按第 3.3 节建档、递增代次并清空历史与对应去重记录，返回新代次。 |
| | `GET / POST / DELETE /api/user/favorites` | 收藏夹管理 |
| | `GET / POST / DELETE /api/user/subscriptions` | GET 返回订阅及最新集数、已确认集数、完结确认状态和红点。POST 区分订阅、按可见集号确认已读与主动复核。复核只针对本设备已订阅的剧集，按第 3.4 节处理，不自动消红。DELETE 取消订阅。 |
| **系统与诊断** | `GET /api/system/status` | 默认仅返回基础服务状态、依赖是否就绪及管理锁定状态。管理员解锁后可查看 FFmpeg 运行状态、已探测的版本与各格式解码及编码能力、设备权限、活跃处理任务数、已完成待清理的会话数、`/tmp` 的实际总量、已用量、可用量及预留量、协议健康度、签名模式与设备状态。FFmpeg 关闭时相关硬件能力标注未探测，不因查询而启动硬件探测 |
| | `GET /api/system/settings` | 返回非敏感的 FFmpeg 开关、自动降画质、转码策略、追更配置、取值来源及可编辑状态，管理员另可读取配置版本、`media_config_revision` 及可编辑项的环境初值、SQLite 覆盖状态与恢复预览，不返回口令、会话凭据或签名服务地址 |
| | `POST /api/system/admin/verify` | 仅在 `ADMIN_TOKEN` 非空且连接符合第 3.5 节要求时启用，限流校验口令并下发管理员会话 Cookie |
| | `POST /api/system/admin/logout` | 注销当前管理员会话并清除会话 Cookie，保留设备身份 |
| | `PUT /api/system/settings` | 仅限已解锁管理员修改 `ffmpeg_enabled`、`allow_quality_downgrade`、全局转码策略、硬件加速配置及追更周期，支持逐项恢复默认，拒绝写入部署锁定项。保存后返回生效设置和 `media_config_revision` |
| | `POST /api/system/ffmpeg/stop` | 仅限已解锁管理员在总开关关闭后立即停止剩余 FFmpeg 任务。按第 3.5 节校验管理会话与 CSRF，请求携带确认停止时的 `media_config_revision`，调度时复查媒体配置版本及开关，版本不符或已重新开启则拒绝，无剩余任务时重复调用不产生副作用 |
| | `POST /api/system/device/reset` | 手动重置红果匿名设备档案（仅限已解锁管理员） |
| | `POST /api/system/subscriptions/check` | 手动触发一次全量追更检查，包含已确认完结的剧集（仅限已解锁管理员） |
| **健康检查** | `GET /api/health` | 检查主服务自身是否就绪，外置 Signer 故障仅使相关能力降级（不签发 Cookie、不建档、不更新活跃时间） |

---

## 5. 前端 UI 与混合自适应播放交互设计

### 5.1 视觉风格与响应式断点

- **视觉语言**：现代暗黑影院基底（支持深色 / 浅色 / 跟随系统），采用高质感 2:3 竖版短剧海报卡片（`referrerPolicy="no-referrer"`）、毛玻璃悬浮控制层、流畅过渡动效与清晰的红点/连载状态角标。
- **核心断点**：
  - **移动端（`< 768px`）**：底部固定 Tab 栏（首页 / 榜单 / 搜索 / 我的），进入播放页自动切换**全屏竖屏沉浸模式**。
  - **桌面端（`>= 768px`）**：顶部精致导航栏（Logo + 全局带热搜/联想的搜索框 + 分类/榜单/我的/设置入口），进入播放页自动切换**剧场分栏模式**。

### 5.2 统一播放内核与跨端兼容策略

- **三路播放自适应（`VideoEngine.tsx`）**：
  1. `mode === "direct"` → 原生 `<video src="/api/stream/direct/:token">`；
  2. `mode === "hls"` 时，iOS Safari 若 `video.canPlayType('application/vnd.apple.mpegurl')` 表明支持原生 HLS，优先交给 `<video>`，即使同时支持 hls.js 也沿用原生路径。
  3. 其余环境以 `Hls.isSupported()` 判断 hls.js 的实际能力（包括可用的 MSE 或 MMS）。支持时使用 hls.js，否则若支持原生 HLS 则使用原生路径。两者均不可用时，按系统策略尝试兼容的直通方案，无可用路径则明确提示。
- **EVENT 点播起播**　hls.js 显式指定第 3.2 节换算后的起点，关闭自动追赶直播边缘的行为。iOS 原生 HLS 在元数据及目标可定位区间就绪后显式定位，确认实际起播位置后再展示画面、开始上报。两条路径均不得把清单尾部当作起点。若目标尚未生成，等待或按拖动规则重建会话。
- **下一集静默预解析（Pre-resolve）**　当前集稳定播放 3 秒或剩余 15 秒时，对下一集发起去重的 `prefetch: true` 请求，仅在服务端预热上游候选信息，不预发直通令牌。不提前启动 FFmpeg，不登记观看历史。切集时正式解析并复核权限、有效期和策略。只复用合规的候选信息或已就绪的媒体任务，为新观看实例单独签发凭据，冷启动显示准备状态。
- **直通提示**　实际降档时显示目标画质、实际画质与原因，不修改常驻画质偏好。无可用直通流且 FFmpeg 已关闭时提示“当前设备无法直通播放此画质”，只列出经核验可选的画质。管理员停止处理任务后保留播放位置，用户可从该位置改选可用方案。
- **传输错误与中断恢复**　分别设置 hls.js 清单、播放列表及分片的加载策略。同一次加载的超时与瞬时网络错误合计最多额外重取一次，禁止再叠加前端请求库重试。权限拒绝与不可恢复错误立即停止。原生 `<video>` 的内部重取不能由应用精确计数，遇到笼统 `MediaError` 时保留最后一次本地原片位置，携带 `playbackId` 请求服务端判定。按返回动作等待、恢复一次或停止，不根据浏览器错误自行循环重建。
- **切换与重发**　同一播放器跨集、跨剧沿用 `playerId`，不同标签页分别生成。每次新选择递增 `switchSeq` 并记录切换前的原片位置。网络重发沿用 `resolveRequestId`，只有最新选择的有效响应才能接管播放器和进度上报。按第 3.2 节交接租约，切换失败时保留重试和恢复入口。
- **暂停与恢复**　HLS 实际起播时立即通知服务端，播放中每 15 秒保活，独立于清单和分片请求。暂停时记录原片位置，立即发送暂停通知并停止心跳，离开时尽力释放。恢复前检查租约及会话是否有效，按第 3.2 节从原位置恢复。
- **移动端进度保存**　当 `visibilitychange` 表明页面进入 `hidden` 状态或触发 `pagehide` 时，使用 `fetch` 的 `keepalive` 选项尽力提交进度 `PUT` 请求，不依赖 `beforeunload`。切到后台不等于暂停或离开，画中画仍播放时保持播放状态。页面恢复可见、`pageshow` 或网络重连时，按第 3.3 节核对并补发未确认的事件。系统强制终止浏览器时无法保证最后一次上报送达，续播以最后成功保存的位置为准。
- **移动端音频自动播放兼容**：上下滑动切集优先复用同一 `<video>` 实例并在 `touchend` 同步手势栈内调用 `.play()`；若仍被浏览器策略拦截（`NotAllowedError`），自动降级为静音起播并展示醒目的「轻触取消静音」浮层按钮。
- **倍速记忆**　在 `packages/shared` 中统一定义 `PLAYBACK_RATES = [0.75, 1.0, 1.25, 1.5, 2.0] as const`，默认 `1.0`。前端选项、后端 Zod 校验与入库校验共用这五档。手动选定的常驻倍速按设备保存，切集后沿用。
- **移动端长按**　按住时临时以 2.0x 播放，松开、手势取消或切集时恢复常驻倍速。临时倍速只作用于当前播放，不写入个人偏好。

### 5.3 双端播放体验对照

| 交互场景 | 移动端竖屏沉浸模式 | 桌面端剧场分栏模式 |
| :--- | :--- | :--- |
| **布局结构** | `100dvh` 全屏竖屏画布，上下手势切集，底部半透明浮层展示剧名/集数/简介 | 左侧 65~70% 居中竖屏暗场画布（带背景柔光氛围）；右侧 30~35% 独立滚动选集与多季/推荐面板 |
| **切集操作** | 上滑下一集 / 下滑上一集（结合预解析缩短等待），点击「选集」弹出底部网格抽屉 | 右侧分集网格直点（大集数按 1-50 / 51-100 分组标签切换），支持快捷键（`Space` 暂停、`↑/↓` 切集、`←/→` 快退/快进 5s、`F` 全屏） |
| **播控能力** | 单击暂停/唤出控制条、长按临时 2 倍速、松开恢复、清晰度切换与 `直通/重新封装/转码` 状态标识 | 底部播控栏：进度条拖动、清晰度切换、五档倍速记忆、自动连播、画中画（PiP）、直通、重新封装或实际解码与编码路径徽章 |
| **续播与追更** | 自动跳转上次精确秒数并弹出轻提示；右侧悬浮一键「收藏 / 追更」按钮 | 顶部展示续播提示；右侧一键「收藏 / 追更」与多季快速切换 |

#### 设置页的播放管理

管理员可切换 FFmpeg 和自动降画质，查看生效值、环境初值、来源、SQLite 覆盖状态、处理任务数、部署并发上限、临时空间总量、已用量、可用量和预留量。逐项恢复默认前展示将采用的值，说明该操作会删除对应的数据库覆盖。关闭 FFmpeg 后，处理策略和硬件选项显示为暂不生效，自动降画质仍可用。默认让已确认的播放自然结束，单独的“立即停止”操作需提示影响范围并二次确认。未解锁用户只见第 3.5 节允许的只读信息。

---

## 6. Docker 容器化与安全部署设计

### 6.1 镜像构建策略（多架构、VVC 软件解码与可选硬件加速）

- **多阶段构建**：
  1. `builder` 阶段：基于 `node:22-bookworm`（安装 `python3 make g++` 编译 `better-sqlite3` 原生扩展），编译 `packages/shared`、`apps/web` 与 `apps/server`。
  2. `runtime` 阶段：基于同底座同 glibc ABI 的 `node:22-bookworm-slim`（零编译工具残留），**不安装 Debian 源过旧的 FFmpeg 5.1**，改为安装含 **VVC / HEVC 软件解码器** 的 **FFmpeg 7.1+**（`jellyfin-ffmpeg7` 官方仓库或 `BtbN/FFmpeg-Builds`）及对应 VAAPI/QSV 驱动（`amd64` 含 `intel-media-va-driver-non-free` / `mesa-va-drivers`）。各架构分别验证软件解码能力，硬件解码和硬件编码以目标设备的独立自测结果为准。
- **多架构支持**：适配 `linux/amd64`（主流 x86 NAS / 云服务器）与 `linux/arm64`（ARM NAS / 树莓派 / Apple Silicon）。
- **忽略文件**　仓库根目录的 `.gitignore` 和 `.dockerignore` 分别保护版本库和构建上下文。两者均排除本地 `.env` 及其敏感变体、`docker/data/`、SQLite 库及 WAL、SHM 文件、备份、设备档案、临时媒体、`node_modules/` 和本地构建产物，明确保留 `docker/.env.example`。自定义 `DATA_PATH` 若在仓库内，须将该实际目录一并加入两份忽略清单。

### 6.2 容器安全加固与 `/dev/dri` 权限指南

- 内置非 root 用户（`uid=1000`）运行，配合 `cap_drop: [ALL]`、`no-new-privileges:true` 与 `read_only: true` 只读根文件系统；将整个 `/tmp` 挂载为 `tmpfs`（并将 `XDG_CACHE_HOME=/tmp/.cache` 指向其中），同时满足 FFmpeg 切片目录 `/tmp/hg-hls`、Node 临时文件、SQLite 临时区及 Mesa/VAAPI 着色器缓存的可写需求，避免 `EROFS`。
- **数据目录权限**　宿主机 `DATA_PATH`（默认 `./data`，相对 `docker/` 目录解析）绑定到容器内 `/data`。首次部署先创建实际数据目录，使容器 UID 1000 对应的宿主机用户具备读、写和目录遍历权限。普通 Linux 上可预先为 UID 1000 建立仅该用户可访问的目录。使用用户映射或 NAS ACL 时按实际映射授权。已有数据先检查权限，不自动改属主或重建数据库。
- **启动检查**　入口程序以运行用户检查 `/data` 中创建、写入、重命名和删除临时文件的能力，以及现有数据库与设备档案读写权限。SQLite 还需创建 WAL 和共享内存文件。检查失败时报告挂载路径与运行 UID，给出权限修复提示并停止启动。
- **SQLite 持久化**　优先使用 NAS 本机、支持 SQLite WAL 所需锁和共享内存语义的可靠文件系统。不要将活动数据库直接放在不满足这些要求的 SMB / NFS 等网络共享上。为 `/data/backups` 预留备份空间，仅允许服务用户及授权维护人员访问。升级与恢复顺序见第 3.3 节。
- **DRI 设备权限**　仅在需要映射 DRI 设备时，按宿主机实际设备路径运行 `stat -c '%g' /dev/dri/renderD128`，将组 ID 写入 `.env` 的 `RENDER_GID`。不预设固定 GID。启用 FFmpeg 硬件探测后，管理员诊断页区分容器内未发现设备、设备权限不足（`EACCES`）及驱动不可用，并分别提示检查挂载、`group_add` 或驱动。应用在硬件加速不可用时按播放策略回退。

### 6.3 统一部署配置与可选功能

**统一入口**　所有主机共用 `docker/docker-compose.yml` 与一份 `.env.example`。默认关闭 FFmpeg，允许自动画质降档，使用内置签名。首次部署可直接使用默认值，需要调整参数时将 `.env.example` 复制为同目录的 `.env` 并修改。部署程序不根据设备类型切换配置。

**多实例部署**　由 Compose 按项目和服务自动命名容器。同一目录运行多个实例时，可从这一份模板生成各自的环境文件。例如，用 `docker compose --env-file .env.a config --quiet` 检查实例 A，启停时沿用相同的 `--env-file` 参数。每个实例使用独立的 `COMPOSE_PROJECT_NAME`、`DATA_PATH` 和稳定的 `COOKIE_INSTANCE_ID`。在相同宿主机地址上发布服务时，分别指定不同的 `HOST_PORT`。禁止多个运行实例共用 SQLite 库、备份目录或设备档案。修改项目名称或数据路径前先停止原实例并核对数据位置。

**启动方式**　先按第 6.2 节准备 `DATA_PATH` 指定的目录。从源码构建时需具备项目源码、锁文件和 `docker/Dockerfile`。在 `docker/` 目录执行 `docker compose up -d --build`，以仓库根目录为构建上下文，排除 `docker/data` 与 `.env` 等本地敏感文件，不依赖未发布的 `latest` 镜像。使用预构建镜像时，将 `build` 替换为已发布且匹配目标架构的固定版本或镜像摘要。两种方式均不依赖 GPU。容器内服务监听 `0.0.0.0:3000`，`BIND_IP` 和 `HOST_PORT` 分别控制宿主机的发布地址与端口。

| 访问方式 | 监听与入口约束 |
| :--- | :--- |
| 本机访问或同机宿主机反代 | 默认 `BIND_IP=127.0.0.1`，反代连接回环端口。若反代同在 Docker 网络中，移除宿主机端口发布，通过服务名连接，并仅信任该反代。无法确认本机回环直连时通过 HTTPS 管理。 |
| 局域网直连 | 在 `.env` 将 `BIND_IP` 设为宿主机的实际局域网地址，并按受信任网段限制访问。使用 `http://<宿主机局域网 IP>:<HOST_PORT>` 观影，默认通过 HTTPS 管理。 |
| 公网入口 | 使用 HTTPS 反代并限制来源、请求速率、带宽和并发。不额外暴露主服务端口。能到达观影入口的访客无需登录即可消耗播放资源，管理口令只保护管理权限。私有用途应在入口限制可访问者。 |

**同主机多服务**　[Cookie 不按端口隔离](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5)。NAS 同一 IP 的其他端口也可能收到匹配的 Cookie。实例专属名称可避免同名冲突，不能阻止同主机其他服务接收凭据。普通 IP 直连仅适合其他同主机服务也可信的场景。公网及管理员入口优先使用独立主机名和 HTTPS，例如 `https://hongguo.example.com`。不同信任范围的服务使用不同主机名，保持 Cookie 仅限当前主机。

```yaml
name: "${COMPOSE_PROJECT_NAME:-hongguo-web}"
services:
  hongguo-web:
    build:
      context: ..
      dockerfile: docker/Dockerfile
    restart: unless-stopped
    ports:
      - "${BIND_IP:-127.0.0.1}:${HOST_PORT:-3000}:3000"
    environment:
      - TZ=Asia/Shanghai
      - DATA_DIR=/data
      - XDG_CACHE_HOME=/tmp/.cache
      - TRUST_PROXY=${TRUST_PROXY:-false}  # false 或明确指定的可信代理 IP / CIDR
      - COOKIE_INSTANCE_ID=${COOKIE_INSTANCE_ID:-}  # 单实例可留空，多实例分别指定稳定标识
      - FFMPEG_ENABLED=${FFMPEG_ENABLED:-false}  # 默认纯直通
      - ALLOW_QUALITY_DOWNGRADE=${ALLOW_QUALITY_DOWNGRADE:-true}  # 仅用于自动画质
      - TRANSCODE_MODE=${TRANSCODE_MODE:-direct_only}  # 初值，auto / direct_only / force_transcode
      - HWACCEL=${HWACCEL:-none}                # 初值，auto / qsv / vaapi / nvenc / none
      - CHECK_INTERVAL_HOURS=${CHECK_INTERVAL_HOURS:-6}
      - MAX_TRANSCODE_JOBS=${MAX_TRANSCODE_JOBS:-1}
      # 未配置或为空时管理默认只读，不影响观影与个人数据
      - ADMIN_TOKEN=${ADMIN_TOKEN:-}
      - ALLOW_INSECURE_HTTP_ADMIN=${ALLOW_INSECURE_HTTP_ADMIN:-false}  # 仅受信任局域网直连可显式开启
      # [1] NVIDIA 环境变量（1/2）
      # - NVIDIA_DRIVER_CAPABILITIES=compute,video,utility
      # [2] 外置 Signer 连接（1/2）
      # - OHG_SIGNER_URL=http://openhongguo-signer:19830
      # - OHG_SIGNER_TOKEN=${OHG_SIGNER_TOKEN:?外置模式需要签名服务口令}
    volumes:
      - type: bind
        source: "${DATA_PATH:-./data}"
        target: /data
        bind:
          create_host_path: false
    tmpfs:
      - /tmp:size=${TMP_SIZE:-512m},mode=1777
    read_only: true
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    # DRI 设备（可选）
    # devices:
    #   - /dev/dri:/dev/dri
    # group_add:
    #   - "${RENDER_GID:?请在 .env 中填写渲染设备的组 ID}"
    # [1] NVIDIA 设备预留（2/2）
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: 1
    #           capabilities: [gpu]

  # [2] 外置 Signer 服务（2/2）
  # openhongguo-signer:
  #   image: "${SIGNER_IMAGE:?请指定已核验的固定镜像版本或摘要}"
  #   restart: unless-stopped
  #   environment:
  #     - SIGNER_TOKEN=${OHG_SIGNER_TOKEN:?外置模式需要签名服务口令}
```

**共用参数模板 `.env.example`**　下列值与 Compose 的默认值一致。可选参数仅在启用相应功能时填写。

```dotenv
COMPOSE_PROJECT_NAME=hongguo-web
BIND_IP=127.0.0.1
HOST_PORT=3000
DATA_PATH=./data
TRUST_PROXY=false
COOKIE_INSTANCE_ID=
ADMIN_TOKEN=
ALLOW_INSECURE_HTTP_ADMIN=false
FFMPEG_ENABLED=false
ALLOW_QUALITY_DOWNGRADE=true
TRANSCODE_MODE=direct_only
HWACCEL=none
MAX_TRANSCODE_JOBS=1
TMP_SIZE=512m
CHECK_INTERVAL_HOURS=6
# RENDER_GID=
# SIGNER_IMAGE=
# OHG_SIGNER_TOKEN=
```

**按需调整**

- **播放设置**　在 `.env` 配置 `ADMIN_TOKEN` 并解锁后，可在设置页调整 FFmpeg 开关、自动降画质、处理策略和硬件偏好，保存即生效。可编辑项按 SQLite 已保存值 → 环境初值 → 程序内置默认值取值。修改 `.env` 并重建容器不会清除数据库覆盖。例如已在网页开启 FFmpeg 时，仅设置 `FFMPEG_ENABLED=false` 仍会保持开启。在设置页直接关闭，或对该项执行“恢复默认”以采用新的环境初值。`MAX_TRANSCODE_JOBS` 仅限制 FFmpeg 任务数，不限制直通观看人数。
- **设备接入**　需要 DRI 时按第 6.2 节填写 `RENDER_GID`，取消同一文件内 DRI 设备配置行的注释。需要 NVIDIA 时先安装兼容驱动并配置 NVIDIA Container Toolkit，再同时取消两处 `[1]` 下方配置行的注释。仅映射设备不会自动启用转码。需要硬件转码时开启 FFmpeg，选择允许转码的策略，再将硬件加速设为 `auto` 或已验证的后端。
- **外置 Signer**　按需同时取消两处 `[2]` 下方配置行的注释，将 `SIGNER_IMAGE` 设为已核验架构、端口及就绪检查的固定镜像版本或摘要，并填写 `OHG_SIGNER_TOKEN`。按[上游 v0.4.1 镜像定义](https://github.com/beilunyang/openhongguo/blob/v0.4.1/signer/Dockerfile#L19-L26)使用容器端口 `19830` 和镜像自带的就绪检查，不向宿主机发布该端口。主服务独立启动，依赖故障与恢复按第 3.1 节处理。切回内置模式时停用附加服务，重新注释连接和服务配置，重建主服务。

**部署检查表**　保留注释标题，只修改相应的配置行。部署参数或设备映射变化后，在原目录运行 `docker compose config --quiet` 检查语法和必填变量。只启用一半配置也可能通过解析，应用变更前逐项核对下表，再执行 `docker compose up -d` 并验证实际状态。未使用的可选功能保持注释，无需填写对应参数。

| 可选功能 | 启用前核对 | 启动后核对 |
| :--- | :--- | :--- |
| DRI | 设备路径、`group_add` 和实际 `RENDER_GID` 一致 | 允许硬件探测后，确认设备权限及可用后端。 |
| `[1]` NVIDIA | 环境变量含 `video`，同时启用 GPU 设备预留 | 允许硬件探测后，核对实际设备、驱动能力及编解码自测结果。 |
| `[2]` 外置 Signer | 主服务的连接及口令、附加服务及镜像须配套。用 `docker compose config --services` 核对服务清单 | 管理诊断中的实际签名模式和依赖就绪状态须与预期一致。仅启动附加容器不会切换签名模式。 |

---

## 7. 分阶段实施路线图

按 6 个可独立验证的里程碑循序推进，先完成 Phase 0，再进入正式工程开发。验收以本阶段已具备的功能为准。尚未接入的组件用测试替身或最小页面模拟，在对应功能完成后再用真实组件联调。

### Phase 0：上游协议、SDK 与视频源直通可行性验证
- **许可与授权**　核对 `openhongguo` 的开源许可证、平台使用条款及实际内容访问授权，分别记录结论。个人学习与私有自托管用途声明不能替代内容授权。仅在已获授权的范围内验证内容与播放功能。
- **运行环境**　在 Node.js 22 的 `linux/amd64` 和 `linux/arm64` Docker 环境中，用独立最小脚本验证 SDK 安装、ESM 导出、Wasm 加载和重复调用稳定性。提前按非 root、只读根目录及可写 `/data` 验证档案首次写入、原子替换与重启复用，记录权限异常。
- **接口核对**　实测客户端初始化与 `deviceProfilePath` 到 SDK `profile` 的映射，覆盖首页、分类、榜单、搜索、剧集详情、分集、多季合集、批量更新查询和已授权媒体的播放信息解析。核对 `createClient`、`resolvePlayback`、`getSeriesBatch` 等候选接口及返回字段，记录超时、限流、无权限等错误行为。
- **验收标准**　列出两种架构各自的实测结果、依赖版本、脱敏的返回样例、错误映射和授权范围。区分正常空结果、材料缺失、调用异常、限流、拒绝访问与地址过期，核对实际请求次数。分别记录内置模式、外置依赖就绪与不可用时的状态、镜像标识和监听端口。确认核心接口可用，确定可锁定的 SDK 版本与回归用例。未验证或不具备授权的能力单独列出，不计入通过项。
  - 单独记录 `duration_seconds`、`codec`、`definition`、`bitrate`、`size` 和 `expires_at` 的可用性。保存单字段及多字段同时缺失的脱敏样例，标注实测与模拟来源。缺失字段在本阶段仅核对上游行为，服务端降级和播放器提示分别在 Phase 2、Phase 3 验收。

#### 视频源格式与直通率专项测试

目标是确认各类短剧提供哪些编码、同一画质能否换用兼容流，以及允许降低画质能多覆盖多少分集。使用独立最小测试页和获准的媒体访问方式完成，不依赖正式路由、数据库或播放器。测试页不接收上游凭据，媒体访问沿用第 3.5 节的出站限制。控制请求频率，遇到限流按上游要求等待，不对上游做并发压测。

1. **分层抽样**　新上线真人剧、热门真人剧、较早上线真人剧、动态漫或漫剧、古装/都市/悬疑等不同题材、横屏或多季等特殊类型各选 5 部。按剧去重，共 30 部。每部取首集、中间集和末集，目标约 90 集。记录抽样日期、分组、实际集数及缺口。同一分集不因多条候选流或重复试播而重复计数。
2. **逐集核对**　按清晰度列出全部已授权候选流，记录视频编码（H.264、HEVC、VVC、AV1 等）、规格与位深、音频编码、封装及交付格式（MP4、fMP4、HLS 等）、分辨率、帧率、码率、时长、大小、Range 支持、访问限制及有效期。标出同画质不同编码和低一档兼容流。可用独立的 `ffprobe` 离线核对授权样本元数据，不参与试播或运行时选流。报告不得包含媒体地址、凭据或密钥。
3. **浏览器实播**　覆盖 Windows Chrome / Edge / Firefox、macOS Safari / Chrome、Android Chrome 和常见 WebView、iPhone / iPad Safari，记录设备、系统及浏览器版本。按第 3.2 节先试同档兼容流，再试更低画质。每次确认音画正常、持续播放至少 30 秒（短片播至结束）、跳转至另一位置并从记录位置恢复。全程不调用 FFmpeg、不重封装、不重编码，方可计为直通。能力声明、元数据匹配或仅能起播均不足以判定成功。
4. **核对交付路径**　以 MVP 支持的原封装和访问方式为准。仅浏览器能播放、但服务端尚无对应直通交付路径的格式单列。缺乏授权或必要材料时按第 3.1 节停止。需要正式代理才能验证的样本标记待验证，交由 Phase 2 复测。

**统计口径**　按终端组合分别统计。分母 `N` 为抽中且确认有权测试的去重分集数。未获授权或授权不明的分集单列，未测或未通过实播的分集保留在 `N` 中，不计入直通分子。缺少目标画质时，该档原画质直通不计成功，低档实播通过仍计入允许降档后的直通率。报告同时列出分子、分母、缺测原因和实测覆盖率（完成该项验证的分集数 ÷ `N`）。`N=0` 时标为无可用数据。

| 指标 | 计算与报告要求 |
| :--- | :--- |
| 编码覆盖率 | 提供该编码的分集数 ÷ `N`。同一集可覆盖多种编码，各比例不要求相加为 100%。 |
| 原画质直通率 | 分别以 1080p、720p 为目标。该档实播直通的分集数 ÷ `N`，同时给出该档片源覆盖率。 |
| 允许降画质后的直通率 | 对同一目标档和同一批分集，目标档或更低档直通成功的去重分集数 ÷ `N`。列出比原画质增加的百分点及最终画质分布。 |
| 未直通分集 | 按目标档及允许的降档范围，按可用的最低处理需求归入仅需重新封装、必须重新编码、无可用路径或待验证中的一类。列出各类数量及占 `N` 比例，与直通结果合计为 100%。推断结果须在 Phase 2 验证。 |

**验收产物**　提交脱敏的《视频源格式与直通可行性测试报告》，附样本清单、各终端结果、失败原因和复测清单。比较 1080p 与 720p 的实际画质、码率和覆盖率，优先评估 720p 作为自动画质的目标。以各主要终端从 1080p 开始允许降档后的直通率为参考，分别给出以下建议。样本不足或缺测可能改变结论时暂不定档。

| 实测直通率 | 部署建议 |
| :--- | :--- |
| ≥ 95% | 优先纯直通，保持 FFmpeg 关闭。 |
| ≥ 85% 且 < 95% | 直通优先，按需要验证开启 FFmpeg 后仅允许重新封装的收益。 |
| ≥ 70% 且 < 85% | 优化同档选流和降档策略，在有资源的设备上评估有限转码。 |
| < 70% | 重新评估画质目标、终端覆盖和服务器配置。 |

以上分档仅用于部署决策，不自动更改开关或开启软件转码。Phase 0 验收检查样本、口径、实播证据和缺口说明，未实测项目不得标为通过。

### Phase 1：工程底座与协议打通（核心可行性验证）
- 初始化 pnpm Monorepo（`packages/shared`、`apps/server`、`apps/web`）与 TypeScript/ESLint 配置。
- 搭建 Fastify 5 后端骨架、`hg_uid` 匿名 Cookie 中间件（惰性落库）、默认只读的管理员权限中间件与 Drizzle + SQLite (WAL) 版本化迁移、升级前一致性备份及恢复检查。实现入口页的设备初始化、`GET /api/user/prefs` 只读初始化接口、健康检查和基础服务状态。
- 通过 `ProtocolAdapter` 集成 Phase 0 锁定的 `beilunyang/openhongguo` Node SDK，统一映射 `profile`、播放返回模型、错误码和内容 DTO。实现档案持久化、环境变量显式选择签名服务、授权检查和内容聚合接口。落实统一超时与重试预算、缓存降级、依赖回归测试及回滚。
- **验收标准**　可稳定搜索、拉取分集与解析已授权播放信息。核对可选字段缺失的映射，必需材料缺失或权限拒绝时返回明确错误，不自动轮换设备，重试按上游实际请求计数。核对缓存降级与版本回滚。验证并行首访仅建立一个有效身份，首次只读不污染 `clients` 表。
  - 模拟外置依赖启动缓慢、首次启动失败、运行中断开与恢复。确认主服务能独立启动，健康检查、基础状态和设备初始化可用，依赖不可用时需外置签名的请求返回 `SIGNER_UNAVAILABLE`，依赖状态准确，恢复后不改变管理员选择的签名模式。验证空库初始化、升级前备份失败、迁移中断及版本不兼容时均按第 3.3 节处理。
  - 验证 `ALLOW_INSECURE_HTTP_ADMIN` 未设置或为字符串 `false` 时关闭，只有 `true` 才开启兼容选项。验证 `TRUST_PROXY` 未设置或为 `false` 时不信任转发头，指定 IP 或 CIDR 时仅信任匹配来源。非法布尔值、`TRUST_PROXY=true` 或无效代理范围均须拒绝启动。
  - 在配置读取层对 `FFMPEG_ENABLED` 和 `ALLOW_QUALITY_DOWNGRADE` 验证未配置、`true`、`false`、非法值及 SQLite 显式保存的 `false`。确认删除对应覆盖值后使用环境初值或统一默认值。

### Phase 2：智能播放与流媒体双轨引擎（技术难点攻坚）
- 实现纯 TypeScript 原地等长 CENC (`cenc-aes-ctr`) 直通与 HTTP Range 语义，覆盖常规 MP4、尾部 `moov` 与 fMP4。统一校验出站目标，按授权、版本与响应阶段处理续链和回退。
- 实现 FFmpeg 总开关、正常关闭与立即停止。仅在开启时检查 FFmpeg 7.1+ 版本并按第 3.2 节探测所需能力。允许转码时分格式验证软硬件解码、H.264 编码及软解硬编组合，诊断设备权限。
- 实现按需 FFmpeg 会话池（`EVENT` HLS、目标 2 秒分片、任务与容量限额、启动超时、原片时间映射、`startSec` 独立拖动、观看者租约、45 秒闲置回收与启停清理）。
- 实现 `/api/play/resolve` 画质匹配、兼容流优先、重新封装与按需转码决策，以及可选 `/api/proxy/image` 封面兜底。
- **验收标准**　使用最小播放测试页、模拟客户端和已授权的标准样本验证媒体交付。完整浏览器交互在 Phase 3 验证。
  - 用正式媒体交付路径复测 Phase 0 的待验证样本及各类代表性结果，分别核对实际 `processing`、画质、Range 和音画表现。更新报告，区分实测与推断。先在可控媒体源上建立纯直通的单路与低并发基线，完整并发验收留到 Phase 5。
  - 总开关分别与三种处理策略组合验证。关闭时覆盖启动、预解析、正式解析、诊断、拖动、故障恢复和旧结果重取。即使保留 `force_transcode` 也只允许直通，新请求不得触发探测、进程、HLS 输出或加入旧会话。无兼容源时停止并明确提示。
  - 开启时覆盖检查失败、仅重新封装、允许转码、硬件不可用与 `HWACCEL=none`。在探测、排队、启动和多人共享期间关闭，检查取消与资源释放。验证正常关闭只保留已确认租约，立即停止后无残留进程或凭据，直通不中断。下列需要 FFmpeg 的用例均显式开启相应策略。
  - 验证启动与任务预留前读取 `/tmp` 实际容量。模拟剩余空间变化和探测失败，核对已写入字节与未写出预留不重复扣减，空间不足时拒绝新任务且直通可用。
  - 模拟第 3.1 节列出的播放元数据单字段缺失和多字段同时缺失，验证服务端补齐、选流、降级、容量预算、凭据复用与错误返回。不要求正式播放器或设置页。
  - 同一设备并发提交相同的首次 HLS 解析请求，模拟首个响应丢失且客户端尚无 `playbackId`。使用同一 `resolveRequestId` 重发，确认返回同一有效方案，只建一个任务和一份初始租约。变更参数返回 `409`。无人确认时 45 秒后回收，重发不得续租或复活旧方案。
  - 同一设备两个标签页预解析同一集，不得取得直通令牌。分别正式解析后取得不同的 `playbackId` 和 `streamToken`。验证同一请求重发复用有效结果，跨设备、过期或已撤销的令牌无法读取。单独撤销、同集换流后迟到的退出通知和单次故障恢复均不得影响另一实例。
  - 逐字节比对随机区间及跨边界读取。覆盖无 Range、`bytes=0-1`、开放区间、后缀区间、越界 `416`、多区间与上游忽略 Range。刷新时交换同画质不同编码的顺序并替换同编码版本，确认不会拼接异版内容。分别测试响应头发送前后失败与令牌过期。
  - 在有效资源上验证强 `ETag`、日期条件匹配与不匹配、弱标签及缺少可信校验器。匹配时按范围响应，不匹配时返回完整 `200`。原资源失效时不得以新版本响应旧偏移。
  - 验证同画质优先直通、自动降画质、指定画质、重新封装与强制转码。`direct_only` 不得重新编码。用关键帧间隔 6 秒的样本验证重新封装保留关键帧分布，切片时长以实际输出为准。
  - 两名观看者的播放起点分别为第 0 秒和第 90 秒。后者看到原片第 95 秒并暂停超过 45 秒，恢复应定位在约 95 秒且前者不受影响。清单、分片和保活均独立校验访问权限。验证超时任务、无人使用的任务和停机后的子进程都能回收。
  - 用测试替身模拟播放器与代理并发上报同一故障，核对传输重取与业务恢复次数，确认补发请求不会重置预算。验证暂停期间即使清单轮询仍继续，45 秒后无其他观看者的会话可被回收。并发观看者的有效租约不得受影响。
  - 仅允许 1 路纯软件转码，将只生成至第 20 秒的任务拖至第 120 秒。分别验证独占时先停后启、共享时有限等待、连续拖动仅执行最新目标、新任务失败时可从保存位置恢复。任何时刻不得突破并发上限。
  - 在同一并发限制下模拟切集、换剧、自动连播和切画质。核验新旧实例关联、独占名额交接、共享任务保留、乱序请求取消与失败回收。共享同一任务时，撤销一份观看凭据后，其清单、初始化段、分片和保活请求均应被拒绝，另一份仍可使用。
  - 设置 `MAX_TRANSCODE_JOBS=1`，让 A 的 120 秒视频在第 30 秒完成处理并确认进程退出。A 继续读取分片时，B 可立即启动另一任务。A 的文件继续计入存储占用。A 离开后只清理其会话，不得再次释放名额或中断 B。

### Phase 3：混合自适应前端与沉浸播放器（产品体验核心）
- 搭建 React 19 + Tailwind + TanStack Query 前端壳与深/浅色主题系统。
- 完成首页精选 Hero 轮播、频道瀑布流、分类与排行榜、带热搜与实时联想词的搜索页、多季合集与剧集详情页。
- 完成统一播放内核（Native MP4 / iOS 原生 HLS / `hls.js`）与下一集静默预解析，分别打磨：
  - **移动端竖屏沉浸播放器**（手势上下切集、音频手势解锁与静音降级提示、长按倍速、底部选集抽屉）；
  - **桌面端剧场分栏播放器**（左画布 + 右分组选集、快捷键、画中画、实际播放路径状态徽章）。
- **验收标准**　覆盖仅原生 HLS、双支持、仅 hls.js 和均不可用四种组合，双支持的 iOS 优先原生。验证手势、自动播放回退、切集、进度和清晰度切换，路径与降级提示对应实际输出。五档倍速与共享校验一致，切集保留常驻倍速，长按 2.0x 后松开或取消可恢复原倍速。此阶段验播放器内行为，持久化由 Phase 4 验证。
  - 验证自动降画质开关、指定画质不自动降档和纯直通无兼容源的提示。核对关闭 FFmpeg 前后的切集、手动改选与错误恢复，不循环建任务。
  - 让 EVENT 清单已生成前 30 秒且尚无 `#EXT-X-ENDLIST`，第二位观看者加入同一任务。分别在 hls.js 与 iOS 原生 HLS 上验证从头播放始于第 0 秒，续播始于指定原片位置，二者均不跳向清单尾部。验证清单和分片加载失败、原生播放器笼统错误、拒绝访问和预算耗尽时的行为。
  - 用真实播放器验证单项及多项元数据缺失时的画质提示、拖动限制和降级提示。让代理与播放器同时发现一次故障，确认同一故障最多执行一次业务恢复。暂停期间保持清单轮询，超过 45 秒后验证无人使用的会话已回收，恢复时按原片位置起播。
  - 仅允许 1 路纯软件转码，连续快速滑动 5 次，只有最后选择的分集可接管播放。再验手动选集、自动连播、换剧、切画质与启动失败后的重试或恢复。确认无遗留进程、无多余租约、无并发超限，其他观看者不中断。
  - 分别在 iOS 原生 HLS 和 hls.js 上验证同一 `hg_uid` 的两个标签页共享同一 `sessionId`，各自持有不同的 `playbackId` 和 `watchToken`。无需自定义请求头即可读取各级清单及媒体资源。关闭一页并确认释放后，原地址失效，另一页仍可播放。

### Phase 4：个人数据中心、定时追更与系统设置页
- 接入观看历史与精准续播心跳上报、收藏夹、追更订阅及「我的」聚合页。
- 实现后端 6 小时定时追更检查（分批抖动拉取、低频复核待确认剧集、定时跳过已确认完结剧）与前端红点/更新集数角标，以及 180 天僵尸设备清理任务。按第 3.4 节为已完结剧集接入事件触发的复核。
- 实现设置页的个人播放偏好和基础只读信息。管理员解锁后可在线开关 FFmpeg、设置自动降画质、停止剩余处理任务、修改全局转码及硬件加速配置、查看设备权限与协议诊断、只读查看签名状态及重置上游设备。
- **验收标准**
  - 验证多设备隔离、并行首访后收藏仍在、快速切集的旧心跳不覆盖新进度、主动回看与清空后延迟上报。重启后确认原片续播位置和常驻倍速，临时倍速不写入。
  - 在移动端验证切换应用、锁屏、`pagehide`、返回前台、断网重连和系统强制终止浏览器。重复通知不得重复写入，重连后旧进度不能覆盖新会话或恢复已清空的历史。对照最后成功保存的位置核验续播，单独记录未送达的进度损失。
  - 首访仅取得设备 Cookie，模拟首次开始事件延迟送达，在尚无历史记录时主动执行清空。验证设备建档并返回递增后的代次，随后到达的旧事件被拒绝，新代次主动观看可正常登记。
  - 外置 Signer 不可用时，实测「我的」、历史、收藏、追更、偏好与设置页仍可访问本地数据，已授权的本地操作仍可保存。需要外置签名且无可用缓存的操作提示不可用，服务恢复后数据和签名模式保持不变。
  - 开始事件 A 已成功但响应丢失，事件 B 随后生效。重启后重发 A，在去重期内应返回 A 原结果且不改变 B。去重期结束后旧 `base_epoch` 仍不能覆盖 B，清空历史前的开始事件也不能重建记录。
  - 模拟活跃 181 天、闲置超 180 天且无收藏或追更、闲置但有收藏或追更。仅第二类被清理。验证旧封面过期后的刷新与占位，以及一次新增三集、只看第一集、最后更新同时完结和手动消红。
  - 已知 10 集时收到完结状态，分别模拟集数缺失和暂时只返回 9 集。确认保持 10 集并进入待确认状态。后续核实完结共 13 集时应先提示 3 集更新，再停止轮询。随后分别通过主动打开详情、重进播放页、刷新订阅和管理员全量检查发现恢复连载或新增分集。核对红点、已读位置及重新加入定时检查的行为，异常或过期结果不得误改状态。
  - 在有缓存反代时依次使用已解锁管理员、退出后的同一浏览器及另一匿名浏览器验返回字段。未配置口令、未解锁或会话失效时均拒绝详细诊断和管理写操作。退出或更换口令后原会话失效。验证配置保存、重启、部署约束、恢复默认及新旧会话的实际路径。
  - 验证仅管理员可在线切换 FFmpeg 和立即停止，关闭后无需重启，已有观看可自然结束。核对二次确认、拒绝过期的停止请求、重新开启、探测失败、已保存策略恢复、自动降画质和部署并发上限只读。
  - 在 FFmpeg 探测中及关闭后分别调整追更周期，确认 `media_config_revision` 不变，探测或停止操作仍可完成。改动处理策略后丢弃旧探测结果，重启后拒绝旧停止请求。
  - 网页开启 FFmpeg 后以 `FFMPEG_ENABLED=false` 重启服务。核对设置页的生效值、环境初值、数据库覆盖标记和恢复预览。逐项恢复后仅对应覆盖消失，重启仍按新初值生效。
  - 覆盖本机回环、局域网 HTTP 默认拒绝和显式开启、局域网及公网 HTTPS、公网 HTTP 拒绝。核对页面和服务端同时限制口令提交及管理员会话使用。反代来源不可信时不得授予管理权限。

### Phase 5：Docker 打包、硬件加速验证与端到端联调
- 编写多阶段 `Dockerfile`（FFmpeg 7.1+、非 root 安全加固）、一份 `docker-compose.yml` 和一份 `.env.example`。DRI、NVIDIA 与外置 Signer 均在同一 Compose 文件中按需启用。
- **部署验收**　双架构分别验证无 GPU 冷启动、只读根文件系统、空数据目录、缺失或不可写目录、已有数据库和卷持久化重启。验证 DRI 设备权限、NVIDIA 设备接入，复测内置与外置签名服务的就绪和故障状态。
  - 使用第 6.3 节同一份配置，在未提供 `.env` 和使用未修改模板时分别验证冷启动。确认两种架构均保留 FFmpeg，默认仅启动主服务，不依赖 GPU、设备组或外置签名参数，无 FFmpeg 探测、媒体子进程或新增 HLS 文件。健康检查和直通正常。按需启用各可选功能，验证配置变更、恢复默认及挂载已有数据卷后的实际生效值。重建容器后复核网页保存值仍优先于环境初值。
  - 用同一模板在同一主机并行启动两个实例，分别指定项目名、宿主机端口、数据路径和 Cookie 实例标识。确认自动容器命名、端口、设备档案、数据库、备份与浏览器身份互不冲突。
  - 对第 6.3 节两组配套选项分别模拟只启用 NVIDIA 环境变量、只预留 GPU、只启用外置 Signer 连接、只启动 Signer 服务。即使 Compose 解析通过，也须通过部署检查表及管理诊断识别实际状态。核对完整启用及恢复默认后的行为。
  - 检查仓库跟踪清单及 Docker 构建上下文，确认第 6.1 节列出的本地数据和敏感配置已排除，`.env.example` 仍保留。
- **数据库恢复验收**　在含已提交 WAL 数据的样本库上验证升级前快照、连续升级的保留数量、备份空间不足及失败回滚。分别演练兼容旧镜像直接回滚和不兼容时用匹配快照恢复，核对结构版本、历史、偏好、收藏与追更记录。
  - 对同一源库和目标版本模拟迁移连续失败并重启 10 次，确认复用同一有效快照，文件数量与临时占用有界。再分别改变已提交数据、目标版本或损坏待重试快照，确认重新备份。模拟空间不足和中途退出，检查原库、最后有效备份、残留文件清理及失败日志。
- **安全与资源验收**　按局域网、仅反代和公网入口验证访问范围，确认不会额外暴露主服务端口。检查管理员会话、CSRF、验证限流、预解析及正式解析配额和私网来源不自动授权。使用受控测试源验证直通、封面、重新封装、转码的实际连接、重定向与嵌套引用均符合出站规则。
  - 用实际 Compose 环境验证`ALLOW_INSECURE_HTTP_ADMIN=false` 和 `TRUST_PROXY=false` 均保持关闭。验证同一 NAS 主机不同端口可收到匹配的 Cookie，配置不同实例标识后名称互不覆盖。使用独立主机名和 HTTPS 时，检查设备及管理员 Cookie 均无 `Domain`、具备 `Secure` 和 `HttpOnly`，不会发送给其他主机。
- **容量验收**　用 HEVC / VVC 样片验证可用的解码与编码路径、禁用转码及并发限制。连续切集、多人拖动并保留已完成会话，使预计输出超过临时目录预算，确认优先回收空闲会话、拒绝或降级新任务，已有观看和数据库写入不受影响。
  - 将 `TMP_SIZE` 依次设为 `128m`、`512m` 和 `1g`，核对挂载与设置页总量分别为 128 MiB、512 MiB 和 1 GiB，任务预算按各自可用空间及预留量计算。模拟非媒体占用增长，检查预留调整和完成会话清理后的可用空间。
- **并发性能验收**　在 2 核 4 GB 无 GPU 测试机上执行下述分档测试，给出纯直通的实测稳定并发、资源余量和首个瓶颈。重新封装与转码另测，结果不混入纯直通。
- 编写中文部署文档（含统一默认值、按需调整方式、DRI 的 `RENDER_GID` 与 `group_add`、NVIDIA 设备预留、受信任反代配置与外置 Signer 容灾说明）。

### 跨阶段播放验收基准

以下为拟定的验收基线，尚未实测。Phase 0 记录 SDK 运行环境并验证视频源格式与直通率，Phase 1 验证基础服务。各阶段验收前固定实际测试设备与浏览器版本。Phase 2 验媒体交付，Phase 3 验交互，Phase 4 验持久化，Phase 5 在目标设备上复测并报告差异。

- **终端与服务端**　覆盖桌面 Chrome、Edge、Firefox、macOS Safari 和 iOS Safari。记录测试时的稳定版完整版本号，iOS 另覆盖仅原生 HLS 的版本与 iOS 17.1 及以上的原生 HLS / MMS 双支持场景。服务端分别选择一台 amd64 NAS 和一台 arm64 设备，记录 CPU、内存、GPU、驱动、FFmpeg 构建及实际启用路径。
- **样本和网络**　使用已获授权的 720p / 1080p、60 秒和 180 秒样本，覆盖 H.264、HEVC、VVC、普通 MP4、fMP4 和不同关键帧间隔。基准测试使用可控媒体源，局域网往返延迟不超过 20 ms，可用带宽至少为并发总码率的 3 倍。公网实测单列。
- **计量方式**　对各支持的设备和路径组合，单路分别重复至少 20 次，报告第 95 百分位（P95）及失败次数。首帧从播放或切集操作开始计至新画面呈现，拖动从松手计至目标画面恢复。预解析命中、未命中、已有会话及冷启动分别记录，失败和超时单独计数，基准场景存在未恢复的失败时该组合不通过。

| 验收项 | 拟定目标 |
| :--- | :--- |
| 直通首帧及已预热的直通切集 | P95 ≤ 2 秒 |
| 重新封装首帧 | P95 ≤ 4 秒，长关键帧间隔样本另列结果 |
| 新建转码会话首帧 | P95 ≤ 10 秒，启动超时按 20 秒回收 |
| 复用已就绪的 HLS 会话 | 首帧 P95 ≤ 2 秒 |
| 拖动 | 已生成区间拖动恢复 P95 ≤ 2 秒。需新建会话时按对应路径的首帧目标验收。 |

#### 续播位置与进度损失

统一使用原片秒数，在恢复后首个实际播放位置测量绝对误差。先确认使用正确的分集和时间轴，再按场景选择比较基准。

| 场景 | 比较基准 | 拟定目标 |
| :--- | :--- | :--- |
| 播放中断后自动恢复 | 中断前最后记录的本地原片位置 | 误差 ≤ 1 秒 |
| 切换清晰度 | 切换前本地原片位置 | 误差 ≤ 1 秒 |
| 暂停后恢复，含会话已回收 | 暂停时本地记录的原片位置 | 误差 ≤ 1 秒 |
| 正常退出后重新打开 | 退出前最后成功保存的原片位置 | 误差 ≤ 1 秒 |
| 浏览器异常退出后重新打开 | 最后成功持久化的进度心跳位置 | 误差 ≤ 1 秒 |

异常退出的进度损失单独统计，比较实际退出位置与最后成功保存位置。无拖动、上报正常且倍速恒定时，心跳间隔造成的理论损失上限为 `5 秒 × 播放倍速`，例如 2 倍速下可接近 10 秒。变速时按未保存区间的实际播放时长与各段倍速计算。上报失败、网络延迟或切集另行记录，不将丢失进度与恢复定位误差合并。

对不具备对应处理能力的设备，验证策略降级、资源保护和明确提示，单列为不支持项，不计入性能达标项。

#### 并发性能验收（Phase 5）

**测试环境**　使用第 6.3 节统一模板的默认播放策略和资源上限，确认实际生效值为 FFmpeg 关闭。记录 2 vCPU、4 GB 内存、无 GPU、实例与容器资源限制、反代及 TLS 配置。核实标称 1 Gbps 的上下行、可持续带宽、流量配额和计费方式。若出口可持续达到 1 Gbps，预留 30% 余量后按 700 Mbps 规划。以实际出口和实测码率估算测试规模，最终容量以实测为准。

**负载与样本**　使用自有或明确获准压测的可控媒体源，目录与签名依赖使用受控测试数据。压测客户端和媒体源均部署在被测机之外，确认两端有足够资源。禁止向红果接口、第三方 CDN 或未授权服务施加并发负载。沿用上文样本与单路计时定义，公网容量测试单列，不套用局域网三倍带宽的前提。

**测试入口**　外部客户端通过受控局域网入口或 HTTPS 反代访问。在同一部署模板中按第 6.3 节设置受限的 `BIND_IP` 和 `HOST_PORT`，或保留回环绑定并由同机反代转发。只信任指定代理，核对服务端识别的实际客户端来源。测试媒体源须符合第 3.5 节出站规则。保持访问控制、出站校验与限流生效。

1. **按观看者施压**　每个模拟观看者使用独立设备身份与播放实例，通过正常服务入口按实际码率和播放节奏读取，覆盖解析、Range、进度上报、拖动、预解析和切集。按客户端实际处于播放状态的独立实例计数，排除预解析、暂停和退出。连接数和请求数另记。使用真实浏览器同步抽测首帧、拖动和卡顿，不能用 HTTP 首字节时间代替首帧。
2. **分组测试**　分别测试 720p、1080p 和按 Phase 0 实测分布混合的直通流。区分多人观看同一集与不同剧集、平稳观看与集中起播或切集。记录实际码率、画质与缓存命中率。只用可直通样本测纯直通容量，另按实际片源分布报告不可直通比例。测试期间不得启动 FFmpeg。
3. **逐档增加并发**　从单路基线开始，依次测试 10、25、50、100、150、200 人。仅在前一档通过且流量预算允许时继续，200 人稳定后可继续加档。每档预热 2 分钟，稳定观测至少 10 分钟。首个未通过档与前一通过档之间可加测。接近资源或流量限额、出现内存耗尽或持续中断时立即停止加压。
4. **复测与对照**　最高通过档在相同条件下独立复测两次，有一轮未通过则降低档位重新验证。停止负载后检查连接、内存和任务回收。按需单独开启 FFmpeg 并选择 `direct_only`，比较加入一路重新封装后的影响。软件转码仅在明确允许的独立对照环境验证。

| 观测项 | 每档拟定验收条件 |
| :--- | :--- |
| 播放体验 | 各场景每项至少收集 20 次浏览器测量，超时与失败另计。直通首帧、已预热的直通切集和可用区间内拖动恢复 P95 均 ≤ 2 秒。起播后总卡顿时长 ÷（实际播放时长 + 卡顿时长）≤ 1%，不计用户暂停与主动拖动。 |
| 稳定性 | 非预期失败请求数 ÷ 总请求数 ≤ 0.1%，超时和非预期限流计入失败，重试成功不冲销原失败。无未恢复的播放失败、服务重启或内存耗尽。 |
| 资源余量 | 每秒采样，CPU 使用率按实际可用核数归一化，P95 ≤ 80%。内存使用量不超过可用上限的 85%，记录峰值、进程 RSS 与临时目录使用量。记录入站和出站吞吐，稳定期平均出口不超过实测可持续出口的 70%。 |
| 结果有效性 | 实际达到目标活跃并发。若受压测客户端、测试源、样本数量或外部网络限制，标记为未验证并说明原因。若共享出口 IP 先触发限流，记录实际入口上限，服务处理上限另标为未验证。纯直通期间 FFmpeg 处理任务数为 0。 |

**验收产物**　输出《并发性能验收报告》，逐档列出环境、负载、实测数据、是否通过及瓶颈，分开统计应用处理能力、入口限流和网络带宽，记录代理与应用各自的限流次数。各场景以连续三轮均达标的最高档作为已验证稳定并发。若未测到失败档，只报告已验证的下限。测试档位和以上阈值均为拟定基准，不代表当前服务器已能承载相应人数。

---

## 8. 预留的 v2 扩展点（MVP 不实现，保持解耦）

1. **弹幕系统**：`openhongguo` 协议适配器预留 `getDanmaku(seriesId, episodeId)`，播放器预留 `OverlaySlot` 挂载点。
2. **多数据源聚合（糖葫芦 JS 源）**：`MediaSourceProvider` 预留来源标识 `sourceId`，内置源使用固定标识。接入多源时以来源和剧集标识共同区分内容。第三方脚本的沙箱、权限、网络与资源隔离边界留待 v2 单独评审，MVP 不执行第三方脚本。
3. **离线下载与剧集合并**：v2 再评估离线保存授权、独立可写卷与容量、异步任务和失败恢复。逐集确认编码、封装与轨道参数能否直接合并，参数不兼容时另行评估成本和可行性。MVP 不提供下载或合并能力。
