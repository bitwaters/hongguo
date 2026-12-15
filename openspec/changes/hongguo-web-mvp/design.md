# Design

## Context

[提案动机](proposal.md) · [定稿全文](../../../docs/hongguo-web-development-plan.md) · [实施清单](tasks.md) · [核对表](review.md)

本设计依据 `2569bd13d67ea1de0853f25c02899159d93f4899`。仓库跟踪的文件只有定稿和服务器只读检查工作流，仓库内尚无业务代码、测试基线、可复用主规范或已确认可用的发布镜像。下文描述拟建系统。定稿 §2.2 的 `docs/development-plan.md` 是目录示意，实际基准文件为 `docs/hongguo-web-development-plan.md`，不另建副本。

NAS 与云主机共享发布物。把 `beilunyang/openhongguo` 的候选协议能力、`sunnysky123/hongguo-web` 的等长流式思路、`kid941005/hongguo-web` 的可选处理、追更及部署防护分开验证。不能由开源许可推定内容权限，也不预设三个项目的接口、镜像与性能相互兼容。

## Goals / Non-Goals

**Goals**

- 用同源服务连接发现、观看与个人数据。把访问权、实际交付路径、原片位置和观看实例作为端到端契约。
- 把设备差异收敛到实测能力和同一部署模板的参数。没有 GPU、FFmpeg 已关闭或签名依赖故障时，未受影响的路径仍可用。
- 让同一故障的重试、媒体名额、临时空间、观看租约、历史顺序分别有可核验的责任边界。

**Non-Goals**

- 不引入用户注册、第三方内容再分发、未授权处理、自动换设备、开放式媒体代理或硬件专用部署文件。此变更不调整 SSH、GitHub Actions 权限或发布基础设施。
- v2 仅保留适配器 `getDanmaku(seriesId, episodeId)` 和播放器 `OverlaySlot` 接口位，内置提供者实现 `MediaSourceProvider` 并预留固定 `sourceId`。不实现弹幕，不执行第三方糖葫芦 JS 源。脚本沙箱、权限、网络与资源隔离另评。离线保存与剧集合并连同授权、独立卷、容量、异步恢复和逐集轨道兼容性均留待 v2。

## Decisions

### D1　先验证证据，再固定边界

Phase 0 采用独立最小脚本与最小测试页，不依赖正式路由、数据库和播放器。这样可以区分接口缺失、权限限制、浏览器不支持和代理路径尚未实现。按 [VAL](specs/source-feasibility/spec.md) 逐架构验证，输出可复核的版本、脱敏样例、真实请求次数和待验证清单。SDK 的 v0.4.1 只供对照。先完成可行性验收，再进入工程阶段，未证实能力不得写成已支持。

| 阶段 | 验证载体 | 交给下一阶段的内容 |
|---|---|---|
| Phase 0 | 双架构最小脚本、授权样本、真实终端 | 许可与能力边界、可锁依赖、直通报告和缺测清单 |
| Phase 1 | 服务骨架、初始化页、协议回归和故障替身 | 可迁移的持久卷、目录与授权 DTO、错误分类和只读基础状态 |
| Phase 2 | 正式媒体路径、最小播放页及模拟客户端 | 复测报告、单路与低并发基线、受限媒体和切换契约 |
| Phase 3 | 真机和真实播放器，未接入的个人接口可替身 | 交互、恢复和事件顺序，暂不声称偏好已持久化 |
| Phase 4 | 真实个人库、管理端、缓存反代及重启演练 | 个人状态、追更、设置覆盖和管理边界的联调证据 |
| Phase 5 | 同一配置的两种架构、目标主机、受控负载 | 部署与恢复记录、跨阶段差异、中文部署文档和分场景容量报告 |

### D2　一个服务内的分层协作

采用 pnpm workspace 和 TypeScript。相比分开部署前后端，由 Fastify 5 同源托管生产 SPA 能共用受限 Cookie、原生媒体请求和匿名初始化。相比分别维护多份枚举，`packages/shared` 同时给接口、前端和入库校验提供契约。

```mermaid
flowchart TD
  UI["移动沉浸 / 桌面剧场"] --> Init["入口页与设备初始化"]
  UI --> Player["能力探测与统一播放内核"]
  Init --> Gate["Fastify 身份 / 管理会话 / 配额"]
  Player --> Gate
  Gate --> Cat["发现、个人数据、设置与诊断"]
  Gate --> Route["解析去重 / 选流 / 切换"]
  Cat --> DB[("SQLite WAL")]
  Route --> DB
  Cron["追更 / 清理"] --> DB
  Cron --> Adapter["协议适配器与缓存"]
  Cat --> Adapter
  Route --> Adapter
  Adapter --> Fixed["固定上游 / 显式外置签名"]
  Route --> Direct["授权直通与 Range"]
  Route --> Pool["按需处理 / EVENT 与租约"]
  Gate --> Image["封面兜底"]
  Direct --> Net["统一出站校验"]
  Pool --> Net
  Image --> Net
  Net --> CDN["获准媒体及封面"]
```

| 位置 | 设计职责和隔离原因 |
|---|---|
| 根目录 | workspace、锁文件、TypeScript 和 ESLint 配置。Git 跟踪及镜像上下文分别排除敏感数据。 |
| `packages/shared/src` | types 中的 Series、Episode、PlaybackPlan、UserPrefs、SystemConfig、HwProbeResult 与 constants 中错误码、清晰度、硬件枚举、PLAYBACK_RATES 及 Zod 校验共享。 |
| `apps/server/src` | index 负责启动清理与信号回收。config、db、plugins、routes 分开配置、迁移仓储、身份与安全、内容和系统接口。providers/hongguo 独占 SDK 与上游缓存。media 管路由、字节代理、图片、探测、处理会话。jobs 管追更和清理。 |
| `apps/web/src` | React 19、Vite SPA、Tailwind。app 提供 Router、QueryClient、ThemeProvider，api 复用共享契约。TanStack Query 隔离查询结果，Zustand 管播放、主题和解锁态，不保存管理口令。utils 探测能力，components 分布局、剧卡与播放器，pages 组织七个入口。 |
| `docker/` | Dockerfile、唯一 docker-compose.yml、.env.example、entrypoint.sh。生产静态资源来自 apps/web/dist。 |

详细目录以[定稿 §2.2](../../../docs/hongguo-web-development-plan.md#L110-L187)为准。此处的路径均是规划。

### D3　把协议变化封装在授权边界内

参考 [PRO](specs/protocol-adapter/spec.md)、[CAT](specs/catalog-discovery/spec.md) 与 [SEC](specs/access-boundaries/spec.md)。只允许 `ProtocolAdapter` 调用 SDK，回归通过后固定版本或 Git 提交和 pnpm-lock.yaml，保留上一稳定版本及锁文件。直接存 SDK 模型会把上游字段变动传播到数据库和公开接口。

| 待验证的 SDK 对照 | 服务端决策 |
|---|---|
| createClient 的 profile | deviceProfilePath 映射到 `${DATA_DIR}/device-profile.json`。非 root 可原子写入，重启复用。与访客 Cookie 完全分开。 |
| resolvePlayback 的 playback、playback.protected、contentKey、contentKeyError | 区分无需保护、获准且材料有效、不完整和调用异常。先核权及媒体身份，再经统一出站层补可信元信息。材料不得到达页面、共享缓存键或报告。 |
| OpenhongguoError.code、retryable、retryAfterMs | 映射正常空结果、等待、拒绝、不可用和可恢复错误。对照版本 timeoutMs、retryAttempts、deviceResets 的 30 秒、最多 3 次尝试、最多 2 次重置仅作调研记录。禁用自动重试与重置，适配层统一截止和计数。 |
| getSeriesBatch(seriesIds) | 待实测批量能力与缺项行为。按剧合并、按设备更新，缺项不推断完结。 |
| duration_seconds、codec、definition、bitrate、size、expires_at | Phase 0 区分模拟与实测。Phase 1 映射空值。Phase 2 按 PRO-04 处理与预算。Phase 3 验证界面。禁止用未经核验的默认值伪装完整。 |

内置签名与外置 `unidbg` Signer 采用显式部署选项，避免后台自动改变信任目标。主服务自身就绪、外置依赖就绪、FFmpeg 路径就绪分开表示。依赖中断时保留本地数据和有效目录，不能以旧凭据替代授权。目录采用按类别定时的内存 LRU，候选按授权范围和媒体版本隔离，临近到期提前 60 秒失效。封面使用 `referrerPolicy="no-referrer"` 和按剧过期信息，必要时经图片白名单代理。

**两种预算独立计数**。上游单次读取只有瞬时故障可额外重发一次。客户端库不叠加重试，服务端合并同实例、版本和分片或区间的重复读取。业务故障以观看实例和本次故障联合归并，先核对代理是否已续链，最多一次恢复。令牌变化不清空记录，直至媒体真实恢复进度。失效重解按原片时间，版本证据只用于判断能否承接旧字节偏移。

### D4　同源接口清单

下表保留[定稿 §4](../../../docs/hongguo-web-development-plan.md#L518-L547)的分组、方法和路径。阶段列表示该阶段所需的可验证行为，部分接口分期接入。媒体读取复用浏览器自动携带的实例 Cookie。设备写操作无有效身份时拒绝。管理和公开字段由服务端裁剪。

| 方法与路径 | 接入阶段 | 契约归属 | 关键输入、响应或动作 |
|---|---|---|
| `GET /api/catalog/discover` | 1 | CAT-01 | 首页精选、频道分页与类型筛选 |
| `GET /api/catalog/rank` | 1 | CAT-01 | 短剧榜和演员榜 |
| `GET /api/catalog/search` | 1 | CAT-01 | 关键词、真人剧或漫剧、分页 |
| `GET /api/catalog/search/meta` | 1 | CAT-01 | hotSearch、searchCues |
| `GET /api/catalog/search/suggest?q=` | 1 | CAT-01 | 输入提示 |
| `GET /api/catalog/series/:id` | 1 | CAT-02 | 详情、seasons、分集与推荐 |
| `GET /api/catalog/album/:id` | 1 | CAT-02 | 多季合集 |
| `POST /api/play/resolve` | 2 | RES-03 | episodeId、qualityPref、codecs、可选 startSec 和 prefetch，正式标识与重发见 D5，复核目标位置、实例归属和恢复预算，返回 PlaybackPlan 或脱敏错误及允许动作 |
| `GET /api/stream/direct/:token` | 2 | DIR-02 | 逐请求核权，按条件返回 200、206、416 |
| `DELETE /api/stream/direct/:token` | 2 | DIR-03 | 仅撤销所指直通令牌，重复幂等 |
| `GET /api/stream/hls/:sessionId/:watchToken/*` | 2 | HLS-03 | 入口 index.m3u8、子清单、初始化段、分片，读取不续租 |
| `POST /api/stream/hls/:sessionId/heartbeat` | 2 | HLS-04 | 请求体带 playbackId、watchToken、状态和递增状态序号 |
| `GET /api/proxy/image?url=` | 2 | CAT-03 | 可选白名单图片代理 |
| `GET / PUT /api/user/prefs` | 1 读 / 4 写 | USR-01 | 初始化 Cookie、偏好、当前历史代次，写入校验见 USR-06 |
| `GET / PUT / DELETE /api/user/history` | 4 | USR-03 | 读当前会话序号、登记开始或上报绝对位置、清空并返回新代次 |
| `GET / POST / DELETE /api/user/favorites` | 4 | USR-06 | 本设备查询、收藏与取消 |
| `GET / POST / DELETE /api/user/subscriptions` | 4 | SUB-01 | 查状态、订阅或按可见集数确认或主动复核、取消 |
| `GET /api/system/status` | 1 基础 / 4 诊断 | ADM-04 | 服务与依赖就绪、管理锁定，解锁另见诊断 |
| `GET /api/system/settings` | 4 | ADM-04 | 非敏感配置与来源，解锁后含版本、初值、覆盖及恢复预览 |
| `POST /api/system/admin/verify` | 4 | ADM-02 | 在允许的连接上限流验证并签发管理 Cookie |
| `POST /api/system/admin/logout` | 4 | ADM-02 | 注销管理会话，不退出设备身份 |
| `PUT /api/system/settings` | 4 | ADM-03 | 仅写五项在线设置或逐项恢复，返回生效值及 media_config_revision |
| `POST /api/system/ffmpeg/stop` | 4 | ADM-05 | 关闭后持确认版本停止剩余任务，需 CSRF 校验 |
| `POST /api/system/device/reset` | 4 | ADM-01 | 仅管理员显式重置上游档案 |
| `POST /api/system/subscriptions/check` | 4 | SUB-03 | 仅管理员全量检查，含已完结 |
| `GET /api/health` | 1 | PRO-03 | 主服务自身就绪，不签发 Cookie、不建档、不计活跃 |

### D5　解析身份和切换时序

参考 [RES](specs/playback-resolution/spec.md)、[DIR](specs/direct-streaming/spec.md)、[FFM](specs/ffmpeg-processing/spec.md) 和 [HLS](specs/hls-playback/spec.md)。把请求、播放器、观看、媒体任务、历史分开，避免一人撤销时停止所有人的媒体或把网络重发记成新观看。

| 边界 | 标识与时序 | 不可替代的作用 |
|---|---|---|
| 播放器 | 设备 + playerId，正式新选择递增 switchSeq | 同播放器跨剧沿用。新序号取消旧待处理，预解析不改变选择。 |
| 网络重发 | 设备 + resolveRequestId，带原序号及参数指纹 | 核权计额后、租约和任务前原子登记。指纹含分集、能力、画质、起点、切换关系等。冲突 409。首响应丢失可不带尚未获得的实例标识重取。 |
| 观看 | playbackId | 同集定位、切画质和恢复带原标识和原因，切集或换剧附 replacesPlaybackId 指向原实例并签发新标识。保留可核对的旧关联。 |
| 媒体 | 直通 streamToken，或 HLS sessionId + 独立 watchToken | 同设备两页可共享文件，不共享凭据、目标时间、故障次数或租约。结束仅释放对应关联。 |
| 历史 | history_generation、start_event_id、base_epoch、play_epoch、event_seq | 实际观看后才开始，历史事件去重可跨重启。短期解析去重不提供该保证。 |

**正式选择的决策顺序**

1. 确认设备、权限及配额，去重后核对候选的授权、必需材料、媒体身份、地址、封装及音视频能力。拒绝与授权不明是终止条件。`prefetch: true` 的预解析只回候选信息、期限和预热状态。
2. 按下表裁剪路径。自动以最高已知授权档为目标，允许降档时在同一路径内由高到低寻找，优先同档兼容组合。关闭降档或指定画质时不跨档。全未知保持未知。相比按每档先尝试转码，这个顺序可让 720p 直通优先于 1080p 转码。强制模式在可处理候选内优先满足画质。
3. 复核当前选择和配置后签发方案。解析中的同请求共享结果，短期记录覆盖处理、重发和未确认租约，按有效期和容量清理，处理中不淘汰。已取消、过期、被替换或关闭时未确认的处理结果不可重放。重启后重新核验。
4. 接管前复核序号，旧结果不能显示或上报。正常起播后释放旧关联，连播在上一集结束时释放该观看者的旧关联。资源不足的独占交接有单独顺序，见 D7。

| FFmpeg 生效值 | 策略 | 允许的顺序 | 检查范围 |
|---|---|---|---|
| false | 任意，含 force_transcode | 仅直通 | 冷启动与在线均不调用 ffmpeg、ffprobe 或 GPU 探测 |
| true | direct_only | 直通 → 仅换封装 | 版本与重封装 |
| true | auto | 直通 → 仅换封装 → 重新编码 | 按格式测软解，按硬件设置另测硬解与编码 |
| true | force_transcode | 必须重新编码 | 同上，无资源不能自动改直通 |

**PlaybackPlan**。以 [RES-05](specs/playback-resolution/spec.md) 的字段为共同契约。mode 决定原生 MP4 或 HLS 的消费方式，processing 决定路径徽章，decodeMode 与 encodeMode 分开报告。使用真实首个可播放点，不能把请求起点直接当成输出起点。

- 播放器到原片采用 `sourceStartSec + (currentTime - mediaStartSec)`，起播反算采用 `mediaStartSec + (targetSec - sourceStartSec)`。限制在非负且不超过已知原片时长的范围。
- 例子仅用于核对公式。请求原片第 95 秒，关键帧实际对齐第 90 秒，若播放器在 2 秒处呈现第一个可播点，则应定位到播放器的第 7 秒。反算得到原片 95 秒。
- 原片总长未知时不从当前清单推断时长，不用百分比全片拖动、剩余时长触发或依赖总长的判断。可在已确认范围内按秒定位。

### D6　字节交付和媒体版本

直通使用 TypeScript 流式代理，浏览器只获得服务端的短时路径。整片另存会带来空间与首帧成本。等长设计允许随机访问，验收仍需用获准标准样本逐字节比较。

- 对授权且支持的 MP4/fMP4，保留长度和偏移。按[定稿 §3.2](../../../docs/hongguo-web-development-plan.md#L329-L336)核对尾部 moov、moof、senc、trun、原编码标识（encv 与原始 avc1、hvc1 等）及可确认处理的 sinf、saio、saiz、pssh 等 Box 的 free 类型与等长约束，验证 stco、co64、mdat 不漂移。不对 DRM、无授权或缺必要材料的流使用此路径。
- 鉴权和版本有效性先于条件请求。按 RFC 9110 §13.1.5 判断 If-Range，只有交付表示的强校验器可用。有效完整资源才可退完整 200，单范围按 DIR-02 返回 206 或 416。上游忽略范围时严禁把整文件标成区间。
- 响应头是交付边界。发头前可在策略内重选，发头后不能把另一表示或清单拼入旧响应。只有证实地址过期、授权有效且不可变版本或强校验器匹配，才可刷新并沿用偏移。403 或 410 单独不成立，其他情形终止旧偏移，按原片时间和恢复预算处理。

### D7　按需处理中的三类资源

仅换封装使用 `-c copy`，单独重编码音频同样计转码。重封装保留关键帧分布，转码使关键帧与目标 2 秒切片对齐。按格式独立自测解码与 H.264 编码，比仅查驱动列表可靠。按允许且实测可用的后端选择，编码顺序 QSV → VAAPI → NVENC → libx264 (veryfast)。VVC 可在确认能力后软解硬编，不能预设常见 NAS 支持硬解或稳定实时处理。

| 资源 | 取得 | 回收或保留 |
|---|---|---|
| 处理名额 | 先查授权与目标，再找兼容任务，再查名额和空间。总量含重封装与转码，默认 1 路，纯软件转码始终最多 1 路。 | 未启动直接释放预留，已启动确认进程退出后释放一次，即使观看未结束。 |
| 物理空间 | 启动、每次准入前和运行中定期 `fs.statfs('/tmp')`。总量 blocks × bsize，可用量 bavail × bsize。 | 可分配量为 max(0, 可用量 − 尚未写出预留 − 非媒体安全余量)。写入前检查并同步减少预留。进程退出只释放未写余量，已写字节通过文件系统反映，清理后复测。 |
| 观看租约 | 方案就绪建立 45 秒初始租约。每人独立持有，首个有效播放通知确认。 | 播放每 15 秒保活，暂停立即通知并从首次暂停算 45 秒，失联按最后有效保活回收。末个观看者离开或全到期后终止残留进程并清理目录。 |

**交接顺序**。共享要求授权相容、版本、画质、输出策略、实际起点匹配且能覆盖目标。已生成范围内直接定位，超出范围按约定等待，必要时按 startSec 独立申请。仅旧任务独占且停止可释放所需名额时，先验空间，在调度锁内复核选择序号与其他观看者，预留交接名额、停止旧进程、确认退出再启新进程。共享时不能抢占。从申请交接起等待和启动共用 20 秒默认预算。失败保留仍可用的入口或保存位置，不突破限制。无可靠码率或剩余时长时按输出限制与可分配空间保守设字节上限，无法安全预留则拒绝或合规降级。

**观看顺序**。EVENT 清单只追加，结束写 ENDLIST。专属清单每层都用含 watchToken 的路径，兼容原生客户端。状态通知按递增序号判断，不能被迟到心跳逆转。清单读取、状态保活、历史上报是三类事件。例：120 秒视频在第 30 秒处理完毕，原用户继续读，下一任务即可占名额。原用户离开只释放原文件，不会给下一任务多释放名额。

### D8　双端视图、个人数据与追更

[WEB](specs/frontend-player/spec.md) 约束功能与触发时机。HomePage、CategoryRankPage、SearchPage、DramaDetailPage、PlayPage、LibraryPage、SettingsPage 共用导航和主题。以 768px 分界选择 MobileFeedPlayer 或 DesktopTheater，二者共享 `VideoEngine.tsx`。用 `packages/shared` 定义 `PLAYBACK_RATES = [0.75, 1.0, 1.25, 1.5, 2.0] as const`。两端与后端校验取同一集合，临时 2.0x 不写入。避免双端各自实现切集与恢复预算。`mode === "direct"` 走原生 `<video>`，`mode === "hls"` 再判断 HLS 能力。iOS Safari 优先用 `video.canPlayType('application/vnd.apple.mpegurl')` 检查原生路径，其余先看 `Hls.isSupported()`，不能只检测 MSE 名称。原生与 hls.js 都要确认起播位置并避免跳向直播边缘。触摸切换优先复用元素、在 touchend 手势栈内调用 play，被拒时提供静音和手动恢复入口。

同页共用初始化请求，跨页同源串行并在取得执行权后复核。GET /api/user/prefs 统一签发设备 Cookie。默认 `Set-Cookie: hg_uid=<id>; Path=/; Max-Age=31536000; SameSite=Lax; HttpOnly`。仅在直达 HTTPS 或可信代理提供 `X-Forwarded-Proto: https` 时附加 `Secure`。个人数据写入使用 Drizzle 与 better-sqlite3，在首次有效写事务中通过 `INSERT OR IGNORE INTO clients` 确保设备存在，匿名只读访问不会持续扩大数据库。

**数据模型**。主键之外的字段见下表，各 client_id 外键关联 clients.id，详细类型和可空约束以[定稿 ER 图](../../../docs/hongguo-web-development-plan.md#L371-L450)为准。system_settings 与设备无关。cover_expires_at 是按剧缓存的元信息，不增加 ER 表列。

| 表 | 主键 | 其余列 |
|---|---|---|
| `clients` | id | created_at、last_seen_at、history_generation |
| `playback_starts` | client_id + history_generation + start_event_id | series_id、episode_id、play_epoch、created_at |
| `watch_history` | client_id + series_id | title、cover_url、episode_id、episode_no、total_episodes、position_sec、duration_sec、play_epoch、event_seq、updated_at |
| `favorites` | client_id + series_id | title、cover_url、total_episodes、created_at |
| `subscriptions` | client_id + series_id | title、cover_url、last_known_ep、last_watched_ep、ack_ep、is_completed、completion_pending、has_update、last_checked_at、updated_at |
| `client_prefs` | client_id | theme、playback_rate、quality_pref、auto_next |
| `system_settings` | key | value、updated_at |

- **历史事务**　按 [USR](specs/user-data/spec.md) 先比较历史代次，再查开始事件，同一代同事件校验剧和集并回原序号。未命中才比较 base_epoch，匹配才同事务递增会话和写入开始与历史。24 小时记录过期后仍由 base_epoch 拦截旧请求。进度按代次、会话、事件顺序，拒绝用最大播放秒数覆盖主动回看。duration_sec 未知为 NULL。
- **退出与清空**　进度按 5 秒、暂停、切集保存。hidden 与 pagehide 用 fetch keepalive 合并尽力 PUT。重连仅补发原身份、同代同会话尚未确认的最新事件。清空需在同事务先建档、递增代次再删历史与开始事件，即使是空历史。设备活跃更新每小时最多一次，每日事务复查严格超过 180 天且无任一收藏或订阅。
- **更新状态**　轻量定时任务按 [SUB](specs/subscriptions/spec.md) 共享按剧查询结果，保留按设备的 last_watched_ep、ack_ep、has_update。未知基准不亮红点。确认完结需可靠最终集数，先算新增再停轮询。待确认仍低频，已完结仅事件复核。收到恢复连载或可靠新增时重入轮询，同次已确认新终点时先登记再停。读取旧缓存、普通预加载、下一集预解析不能推进状态。

### D9　分离权限、配置来源与运行效果

**信任范围**。仅信显式 IP/CIDR 的反代转发协议和客户端来源。按 [SEC](specs/access-boundaries/spec.md) 统一验证封面、媒体及处理输入的目标、解析与实际连接，逐跳验证最多 3 次重定向及所有嵌套引用。固定协议和内部 Signer 仅走部署目标，内部目标例外不适用于公共媒体或封面。接口按 IP、设备、请求、流量与并发分别约束。响应通过 `Cache-Control: private, no-store` 与前端权限分区共同隔离敏感数据，应用与反代一起脱敏。

**管理权限**。访问者不因网络来源获得管理权。没有 ADMIN_TOKEN 时服务端关闭管理写和详细诊断。按 [ADM](specs/admin-settings/spec.md) 分开管理 Cookie、验证限流、会话过期、注销与 CSRF。启用局域网明文兼容也只放宽可确认的局域网直连，公网 HTTP 禁止。使用独立主机名解决跨端口 Cookie 暴露，实例命名只解决名称冲突。

| 数据库键 | 环境初值 | 内置默认 | 生效与版本 |
|---|---|---|---|
| ffmpeg_enabled | FFMPEG_ENABLED | false | 即时启停，生效值改变更新媒体版本 |
| allow_quality_downgrade | ALLOW_QUALITY_DOWNGRADE | true | 下次自动选流有效，不变更媒体版本 |
| transcode_mode | TRANSCODE_MODE | direct_only | direct_only、auto、force_transcode，生效变化更新媒体版本 |
| hwaccel | HWACCEL | none | auto、qsv、vaapi、nvenc、none，生效变化更新媒体版本 |
| check_interval_hours | CHECK_INTERVAL_HOURS | 6 | 重算下次追更，不变更媒体版本 |

每项按数据库是否存在覆盖、环境是否设置、内置值逐级读取，使用 JSON 序列化，显式 false 有效。布尔环境字符串只接受 true 或 false，拒绝按真值或 z.coerce.boolean() 解析。TRUST_PROXY 的 true 无范围而非法。保存前校验部署约束，恢复预览显示删除覆盖后的值。部署锁定项不接受 API 写入。

媒体版本由启动唯一标识与递增序号组成，独立于一般配置版本。正常关闭在调度锁内禁止新处理并撤销在途及未确认方案，已确认者按原租约自然结束，期间标“正在结束已有任务”。管理员另行确认立即停止时，锁内核对关闭状态和确认版本，避免旧操作杀掉重开后的任务。重开显示策略和“检查中”，过期探测结果丢弃，需要时按新版本重测。处理方式改变只影响新解析，未停止的旧观看保留原输出。

### D10　部署初值与测量条件

[DEP](specs/docker-deployment/spec.md) 规定单一 Compose 入口。以下只摘录[定稿 §6.3](../../../docs/hongguo-web-development-plan.md#L610-L726)参数作为核对基线，未生成部署文件。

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

- 主服务固定 TZ=Asia/Shanghai、DATA_DIR=/data、XDG_CACHE_HOME=/tmp/.cache，容器内 0.0.0.0:3000，重启策略 unless-stopped。Compose 自动命名，默认宿主仅回环。多实例沿用同模板，例如 `docker compose --env-file .env.a config --quiet`，检查与启停分别传同一 --env-file，隔离项目名、端口、数据与 Cookie 标识。UID 1000、`read_only: true`、`cap_drop: [ALL]`、`no-new-privileges:true`、整块 /tmp tmpfs 和禁用自动建立绑定源共同约束写入。
- DRI 用实际设备 `stat -c '%g' /dev/dri/renderD128` 对应的 RENDER_GID 和 group_add。NVIDIA 先核实驱动和 Container Toolkit，成对启用 [1] 的 NVIDIA_DRIVER_CAPABILITIES=compute,video,utility 与 GPU 预留。外置模式成对启用 [2] 的 OHG_SIGNER_URL=http://openhongguo-signer:19830、OHG_SIGNER_TOKEN 和服务配置，SIGNER_TOKEN 与前者认证值匹配，核验架构、固定版本或摘要、端口和镜像自带就绪检查。主服务无启动依赖，不发布签名端口。只挂硬件或只起附加容器都不改变应用策略。
- [PERF](specs/playback-performance/spec.md) 分开单路、受控并发、入口和公网。按授权分集 N 和实播证据定直通覆盖率，按独立活跃实例定容量。用真实画面呈现而非首字节计时。单路先留控制组，分轨比较纯直通、一路重新封装和获准独立环境的软转码。所有时间、资源与负载阈值均为拟定验收基线，禁止用带宽除以码率直接宣称容量。

## Risks / Trade-offs

| 风险 | 缓解与可查证结果 |
|---|---|
| 非官方接口变化或许可不足 | 分列三类授权、双架构实测和脱敏回归，缺口不计通过，保留可回滚版本。 |
| 浏览器声称支持但实际音画不完整 | 终端逐集持续播放、跳转和续播均通过才记直通，未覆盖路径在 Phase 2 复测。 |
| 等长但内容错误或缓存混版 | 交付表示校验器、随机区间及跨界逐字节比对，无法确认版本时按秒重解。 |
| 原生内部重试不可精确控制，移动系统可能终止进程 | 代理合并故障，保留最后本地位置，区分定位误差与尚未送达的进度。 |
| 单名额独占交接可能先停旧任务 | 保留原片位置，按实际退出交接，失败提供重试和手动恢复，共享不抢占。 |
| 处理已完成但已写文件仍占内存盘 | 进程、文件、租约分账，实际可用量与预留一并核验，保护非媒体写入。 |
| 多实例同主机凭据串用、旧配置在重建后仍生效 | 实例名和独立主机名配套，显示配置来源和逐项恢复预览，重启与缓存反代验证。 |
| 样本、外网或入口限流先于服务到顶 | 记录样本和限流分层，证据不足标未验证，未见失败档只报告下限。 |

## Migration Plan

1. **首次构建**　两种架构各用 builder 层，以 node:22-bookworm 和 `python3 make g++` 构建 better-sqlite3、共享包及前后端。runtime 层 node:22-bookworm-slim 同 glibc ABI，不留编译工具，使用 jellyfin-ffmpeg7 或 BtbN/FFmpeg-Builds 中具备目标软解的 FFmpeg 7.1+，不用发行版旧 5.1。按架构匹配 VAAPI/QSV 驱动，amd64 含 intel-media-va-driver-non-free 与 mesa-va-drivers。构建验证与默认关闭时不探测的运行约束分开。
2. **首次部署**　构建前配置根目录 `.gitignore` 与 `.dockerignore`，部署前准备可读写与遍历的持久目录。活动库不能放在不支持 WAL 锁和共享内存语义的 SMB、NFS 等卷上。按 [DEP-02](specs/docker-deployment/spec.md) 验证入口权限，清理异常退出的 HLS 残留。docker/ 目录用 docker compose config --quiet 检查，再核配套选项和 docker compose config --services。源码用 docker compose up -d --build，已发布固定镜像可在同文件替换 build。改配置后按原目录和参数重建并核实诊断。首次空库初始化。
3. **数据库升级**　[DB](specs/data-integrity/spec.md) 约束暂停写入、包含已提交 WAL 的在线快照、指纹复用、独立临时文件、完整性校验、原子发布和迁移事务。过新结构或备份不足停启。成功检查后默认 3 份有效备份，另限 1 个已验证重试快照和 1 个有界临时文件。
4. **失败与回退**　迁移失败同事务回滚并停启。回滚应用先核对旧结构兼容性，不兼容时另存现库和匹配的恢复点，独立验证后恢复，不混用旧 WAL。核对恢复时间点后新增数据影响。SDK 与锁文件成对回退。停用可选 Signer 时同时停附加服务、恢复两处注释并重建主服务。部署参数变化不清除 SQLite 覆盖。

## Open Questions

以下项目由定稿指定的后续实测或部署选择决定，现阶段不补造结论。

- Phase 0 分别能确认哪些许可、版本、接口字段、外置镜像和授权样本？记录无法验证的范围。若核心接口尚未确认，不宣告 Phase 0 通过。
- Phase 0 与 Phase 2 的各终端直通报告能否支撑调整目标档的建议？当前仍按最高已知授权档起选，变更目标需另行决定。
- 实机支持哪些解码、编码和混合处理组合？受控网络与公网入口各自能维持多少活跃观看实例？以 Phase 5 报告为准。
- 定稿未指定的具体请求截止时间、短期去重容量、个别凭据时长、低频检查周期、限流阈值、空间安全余量与目标区间等待时限保留为实现参数，须遵守既定窗口、恢复次数和资源边界。
