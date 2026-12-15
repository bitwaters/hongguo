# 红果短剧网页版 · 提案完整性与一致性复核

**结论**　复核并校正后，未发现相对本次定稿仍未覆盖的明确需求、相互冲突的验收条件或擅自变更的产品范围。OpenSpec 2.4.1 严格校验通过。以上是文档评审结论。项目功能、授权范围、架构支持和性能均尚未实测，93 项实施任务全部未开始。

[提案](proposal.md) · [技术设计](design.md) · [任务](tasks.md) · [定稿原文](../../../docs/hongguo-web-development-plan.md)

| 基线项目 | 核对结果 |
|---|---|
| 变更 | `hongguo-web-mvp`，spec-driven，首次提案，全部为 ADDED |
| 唯一需求来源 | `docs/hongguo-web-development-plan.md`，提交 `2569bd13d67ea1de0853f25c02899159d93f4899`，908 行、119675 字节 |
| SHA-256 | `bd566ec0fd6a6bb9c70ef2566c2453bd7666929ce80dcf51218bd9801a63bdd9`，与提交版本逐字节相同 |
| 结构 | 4/4 规划产物，15 个能力，71 条需求，173 个有触发与结果的场景 |
| 追溯 | 71/71 条需求关联至少一项任务，93/93 项任务有有效需求编号与来源。无孤立引用。 |
| 接口 | 原表 26 行，展开为 33 个方法与路径组合，设计 D4 逐项同序比对。健康及注销均保留。 |
| 数据 | 7 张表、49 个字段（含主键），按表核对字段和主键顺序。外键、可空、类型及历史语义回查原图与 §3.3。 |
| 部署 | 15 项默认参数、3 项可选参数，与 §6.3 模板逐行比对。只有一套部署入口。 |
| 边界 | 未生成业务代码、运行配置或 SDK 测试脚本，未对外请求媒体、启动容器、执行压测、归档或同步主规范。 |

## 1. 审查方法与范围

先从定稿逐章查责任归属，再以需求编号反查任务和来源。对照表格和跨章节描述时按触发条件、允许路径、状态变化、异常、数值和证据分别检查。机械检查覆盖文件集合、OpenSpec 解析结果、表格枚举、源行范围与引用关系。语义检查另核对下面的跨模块情形，不能从文件存在或行号命中推断实现通过。

| 定稿 | 核对位置 | 结果 |
|---|---|---|
| §1 需求与来源 | proposal、D1～D3、D5、D10 | 自托管、免登录、双端、三项目取舍和 v2 边界均保留。 |
| §2 分层和目录 | D2、D4 与任务 2.1～2.2、6.1～6.3 | 目录是未来工程规划。沿用仓库现有文档名，不按示意图重命名。 |
| §3.1 协议和目录 | VAL、PRO、CAT、SEC | 版本待证、授权优先、外置故障、本地可用性、缺字段和重试分开。 |
| §3.2 播放链 | RES、DIR、FFM、HLS、WEB、D5～D7 | 去重、终端能力、媒体表示、时间映射、处理任务和个人租约分离。 |
| §3.3 身份、库和配置 | USR、DB、ADM、D8～D9 | 设备、历史与媒体版本各自维护，备份可回滚。 |
| §3.4～3.5 追更与安全 | SUB、SEC、ADM | 已完结事件复核、访问控制、代理与敏感缓存隔离有正反场景。 |
| §4 API | D4、各能力规范 | 7 项目录、6 项媒体、11 项个人、8 项系统、1 项健康，合计 33 个操作。 |
| §5 交互 | WEB、USR、ADM | 768px 边界、HLS 能力优先级、移动生命周期、倍速和设置状态均保留。 |
| §6 部署 | DEP、D10、Migration Plan | 无硬件默认、环境初值、可选配对、访问边界及多实例均保留。 |
| §7 实施和验收 | 下表、VAL、PERF 与 tasks | 各阶段功能就绪后复测，单路、进度误差和负载分开判定。 |
| §8 预留 | Non-Goals、2.10、4.3 | 仅留弹幕及来源接口位，无第三方脚本执行、离线或合并任务。 |

## 2. 六阶段交付核对

| 阶段 | 定稿行 | 任务 | 数量 | 验收证据应包含 |
|---|---|---|---:|---|
| Phase 0 | 734～768 | 1.1～1.13 | 13 | 三类许可结论、双架构 API 与缺字段证据、分终端直通可行性报告 |
| Phase 1 | 770～777 | 2.1～2.14 | 14 | 依赖锁、接口回归、首访和健康、配置真值、故障恢复与数据保护 |
| Phase 2 | 779～799 | 3.1～3.22 | 22 | 正式媒体复测、字节和条件范围、处理路径与资源竞态、低并发对照 |
| Phase 3 | 801～812 | 4.1～4.11 | 11 | 真机交互、四种 HLS 能力与起点、移动音频、快速五连滑、恢复记录 |
| Phase 4 | 814～830 | 5.1～5.13 | 13 | 持久化、移动补报、完结复核、缓存反代及管理权限矩阵 |
| Phase 5 | 832～846 | 6.1～6.20 | 20 | 镜像和入口、恢复演练、容量与安全、中文部署文档及分档并发报告 |
| 跨阶段 | 848～900 | 3.22、4.11、5.4、6.13～6.20 | 不重复计 | 实际画面计时、五种定位误差、丢失进度、稳态与未验证范围 |

## 3. 易冲突规则的交叉核对

| 场景 | 采用的定稿口径 | 追溯 |
|---|---|---|
| 自动目标与 720p 建议 | 先从最高已知授权档选择，先遍历直通再重封装。720p 是优先评估项。指定档不静默降低。95%、85%、70% 是建议边界，不自动开转码。 | VAL-04～05、RES-02、WEB-03 |
| 开关关而策略保留强制 | 关优先，仅直通。开且 direct_only 可复制换封装，不可只转音频。硬件 none 不排除策略允许的软转码。 | RES-01、FFM-01、ADM-05 |
| 预解析与真实观看 | 可预热候选但不发令牌、不建处理任务、不写历史。3 秒和剩余 15 秒去重，未知总长禁后者。 | RES-03、WEB-03、USR-03 |
| 三个时间点 | 处理起点、播放器时钟和目标秒分开。清单尾部不代表总时长，首看从 0 秒起。 | RES-05、HLS-01、WEB-02 |
| 过期、版本与重复恢复 | 仅可信同版和确认过期可沿用偏移。重取最多额外一次，代理及播放器共用一次业务恢复，不叠加或借重发重置。 | PRO-05～06、DIR-02～04、WEB-04 |
| 处理与租约 | 20 秒是交接加启动共用预算。45 秒初始和暂停窗口、播放时 15 秒保活、5 秒历史是不同计时。进程退出立即释放一次名额，已写文件持续占用。 | FFM-02～04、HLS-04～05、USR-04 |
| 共用任务时快速切换 | 只允许同设备同播放器最新序号接管。共享保留、独占先停再启，撤销仅及指定凭据。 | RES-04、DIR-03、FFM-03、HLS-03 |
| 两种配置版本 | 只有处理开关、策略或硬件生效值变化才推进媒体版本。周期和降档不推进，重启旧请求失效。SQLite 显式 false 保留，恢复只删一项。 | ADM-03～06 |
| 旧事件与更新红点 | 清空空历史也增代次。旧开始重发不能覆盖新会话。10 集暂降到 9 不倒退，最终 13 先更新再完结，看第 11 仍红。 | USR-03～05、SUB-02～04 |
| 两类数据恢复 | 数据库快照按 WAL 一致性指纹复用，保留 3+1+1 上界。视频续播定位误差 ≤1 秒，异常退出进度损失另算，2 倍速可近 10 秒。 | DB-02～03、PERF-03 |
| 网络与管理 | Cookie 不按端口隔离。公网 HTTP 禁止管理，局域网例外不免口令，可信回环也要验证，固定依赖不放宽媒体出站。 | SEC-01～04、ADM-01～02、DEP-04 |
| 性能目标与容量结论 | 直通、预热直通切集、就绪 HLS 和已生成区间拖动 P95 ≤2 秒，重封装 ≤4 秒，新转码 ≤10 秒。三轮均通过才报稳定档，未见失败只报下限。 | PERF-01～06 |

## 4. 评审中已校正的表述

- 补足初稿中部分含英文标识的能力摘要，使 15 个入口的描述与目录一一对应。
- 显式补入 OverlaySlot、MediaSourceProvider、两份忽略清单和 PlaybackPlan 字段的任务验收，避免仅在设计层出现。
- 收紧探测措辞，明确只有 FFmpeg 生效为开时才按需检查。明确旧镜像结构不兼容时的恢复路径，保留兼容时直接回退的分支。

这些调整均限本次规划材料。定稿未指定的等待、限额和缓存细项列入设计的 Open Questions，没有自行新设阈值。外部授权、SDK 字段与版本、实机路径、直通率和稳定并发仍待按阶段验证。没有把现有 SSH 只读检查当成相应证据。

## 5. 能力与任务追溯

这里的阶段列按任务引用归集，可能同时含前期验证与后期联调。下表之后逐项列出来源和关联任务，任务编号以 [tasks.md](tasks.md) 为准。

| 能力 | 需求 | 场景 | 相关 Phase |
|---|---:|---:|---|
| [VAL · 授权范围、SDK 双架构试验、片源抽样与直通率统计](specs/source-feasibility/spec.md) | 5 | 14 | 0、2、5 |
| [PRO · 设备档案、签名依赖、授权决策、错误与请求预算](specs/protocol-adapter/spec.md) | 6 | 14 | 0、1、2、3、4、5 |
| [CAT · 发现、榜单、搜索、多季详情及封面可用性](specs/catalog-discovery/spec.md) | 3 | 5 | 0、1、2、3、4 |
| [SEC · 可信连接、出站限制、配额、缓存与凭据隔离](specs/access-boundaries/spec.md) | 4 | 8 | 0、1、2、4、5 |
| [RES · 选流顺序、解析去重、预解析、切换身份与原片时间](specs/playback-resolution/spec.md) | 5 | 16 | 1、2、3 |
| [DIR · 已授权 MP4 与 fMP4 等长交付、范围读取与同版本续链](specs/direct-streaming/spec.md) | 4 | 10 | 2 |
| [FFM · 按需能力验证、资源调度、切换交接与进程回收](specs/ffmpeg-processing/spec.md) | 4 | 11 | 2、3、4、5 |
| [HLS · EVENT 点播、按观看者鉴权、暂停与租约](specs/hls-playback/spec.md) | 5 | 11 | 2、3、5 |
| [WEB · 响应式界面、播放内核、手势与中断恢复](specs/frontend-player/spec.md) | 6 | 15 | 1、3、4 |
| [USR · 免登录身份、偏好、收藏、历史顺序及清理](specs/user-data/spec.md) | 6 | 13 | 1、3、4、5 |
| [SUB · 分批追更、完结复核、更新提醒和已读位置](specs/subscriptions/spec.md) | 4 | 8 | 4 |
| [ADM · 管理解锁、配置来源、在线启停与诊断](specs/admin-settings/spec.md) | 6 | 15 | 1、2、4、5 |
| [DB · SQLite 迁移、快照、保留与回滚](specs/data-integrity/spec.md) | 3 | 7 | 1、5 |
| [DEP · 单一部署入口、多架构镜像、可选设备和实例隔离](specs/docker-deployment/spec.md) | 4 | 11 | 5 |
| [PERF · 播放体验、续播精度、可控负载与稳定并发验收](specs/playback-performance/spec.md) | 6 | 15 | 2、3、4、5 |
| **合计** | **71** | **173** | **0～5** |

| 编号 | 需求与规范链接 | 定稿原文 | 场景 | 任务 |
|---|---|---|---:|---|
| VAL-01 | [独立验证许可与上游能力](specs/source-feasibility/spec.md) | [L732-739](../../../docs/hongguo-web-development-plan.md#L732-L739) | 4 | 1.1、1.2、1.3、1.4、1.5、1.6、1.13 |
| VAL-02 | [分层抽样与候选清单](specs/source-feasibility/spec.md) | [L741-746](../../../docs/hongguo-web-development-plan.md#L741-L746) | 2 | 1.7、1.8 |
| VAL-03 | [以实际交付与浏览器播放认定直通](specs/source-feasibility/spec.md) | [L743-748](../../../docs/hongguo-web-development-plan.md#L743-L748)、[L785](../../../docs/hongguo-web-development-plan.md#L785) | 3 | 1.9、1.10、1.11、3.22 |
| VAL-04 | [可复算的直通率](specs/source-feasibility/spec.md) | [L750-757](../../../docs/hongguo-web-development-plan.md#L750-L757) | 3 | 1.12、3.22、6.17 |
| VAL-05 | [按证据提出建议](specs/source-feasibility/spec.md) | [L759-768](../../../docs/hongguo-web-development-plan.md#L759-L768) | 2 | 1.13、3.22 |
| PRO-01 | [稳定契约与设备档案](specs/protocol-adapter/spec.md) | [L193-205](../../../docs/hongguo-web-development-plan.md#L193-L205)、[L773-775](../../../docs/hongguo-web-development-plan.md#L773-L775) | 2 | 1.3、2.1、2.10、2.14 |
| PRO-02 | [逐次核验授权与分类](specs/protocol-adapter/spec.md) | [L201-208](../../../docs/hongguo-web-development-plan.md#L201-L208)、[L219-220](../../../docs/hongguo-web-development-plan.md#L219-L220) | 3 | 1.5、2.11、2.14 |
| PRO-03 | [签名依赖可降级](specs/protocol-adapter/spec.md) | [L209-212](../../../docs/hongguo-web-development-plan.md#L209-L212)、[L547](../../../docs/hongguo-web-development-plan.md#L547)、[L775](../../../docs/hongguo-web-development-plan.md#L775)、[L822](../../../docs/hongguo-web-development-plan.md#L822) | 2 | 1.6、2.8、2.12、5.13、6.5 |
| PRO-04 | [缺失字段逐项处理](specs/protocol-adapter/spec.md) | [L214](../../../docs/hongguo-web-development-plan.md#L214)、[L220](../../../docs/hongguo-web-development-plan.md#L220)、[L224-232](../../../docs/hongguo-web-development-plan.md#L224-L232)、[L789](../../../docs/hongguo-web-development-plan.md#L789) | 3 | 1.5、2.11、2.14、3.6、4.8 |
| PRO-05 | [限制传输重发](specs/protocol-adapter/spec.md) | [L204](../../../docs/hongguo-web-development-plan.md#L204)、[L216-220](../../../docs/hongguo-web-development-plan.md#L216-L220)、[L569](../../../docs/hongguo-web-development-plan.md#L569)、[L796](../../../docs/hongguo-web-development-plan.md#L796) | 2 | 1.5、2.11、3.10、4.8 |
| PRO-06 | [共享一次业务恢复](specs/protocol-adapter/spec.md) | [L218-220](../../../docs/hongguo-web-development-plan.md#L218-L220)、[L336](../../../docs/hongguo-web-development-plan.md#L336)、[L796](../../../docs/hongguo-web-development-plan.md#L796)、[L810](../../../docs/hongguo-web-development-plan.md#L810) | 2 | 3.10、4.8 |
| CAT-01 | [发现与搜索](specs/catalog-discovery/spec.md) | [L17](../../../docs/hongguo-web-development-plan.md#L17)、[L522-528](../../../docs/hongguo-web-development-plan.md#L522-L528)、[L803](../../../docs/hongguo-web-development-plan.md#L803) | 2 | 1.4、2.13、4.1、4.2 |
| CAT-02 | [详情与跨季浏览](specs/catalog-discovery/spec.md) | [L527-528](../../../docs/hongguo-web-development-plan.md#L527-L528)、[L803](../../../docs/hongguo-web-development-plan.md#L803) | 1 | 1.4、2.13、4.2 |
| CAT-03 | [公共缓存与封面恢复](specs/catalog-discovery/spec.md) | [L213-215](../../../docs/hongguo-web-development-plan.md#L213-L215)、[L220](../../../docs/hongguo-web-development-plan.md#L220)、[L534](../../../docs/hongguo-web-development-plan.md#L534)、[L824](../../../docs/hongguo-web-development-plan.md#L824) | 2 | 2.13、3.2、4.2、5.5 |
| SEC-01 | [识别可信来源](specs/access-boundaries/spec.md) | [L482](../../../docs/hongguo-web-development-plan.md#L482)、[L505-506](../../../docs/hongguo-web-development-plan.md#L505-L506)、[L512](../../../docs/hongguo-web-development-plan.md#L512)、[L776](../../../docs/hongguo-web-development-plan.md#L776)、[L841-842](../../../docs/hongguo-web-development-plan.md#L841-L842) | 2 | 2.3、5.9、6.9 |
| SEC-02 | [受控目标与实际连接](specs/access-boundaries/spec.md) | [L508-511](../../../docs/hongguo-web-development-plan.md#L508-L511)、[L841](../../../docs/hongguo-web-development-plan.md#L841) | 2 | 1.7、1.9、2.11、3.1、3.2、6.10 |
| SEC-03 | [计量请求与处理资源](specs/access-boundaries/spec.md) | [L108](../../../docs/hongguo-web-development-plan.md#L108)、[L512-513](../../../docs/hongguo-web-development-plan.md#L512-L513)、[L841](../../../docs/hongguo-web-development-plan.md#L841)、[L886](../../../docs/hongguo-web-development-plan.md#L886) | 2 | 3.1、3.8、6.9、6.10、6.16 |
| SEC-04 | [隔离缓存和日志](specs/access-boundaries/spec.md) | [L335](../../../docs/hongguo-web-development-plan.md#L335)、[L343](../../../docs/hongguo-web-development-plan.md#L343)、[L507](../../../docs/hongguo-web-development-plan.md#L507)、[L514](../../../docs/hongguo-web-development-plan.md#L514)、[L826](../../../docs/hongguo-web-development-plan.md#L826) | 2 | 2.8、3.1、3.15、5.9、5.10、6.9 |
| RES-01 | [总开关先于处理策略](specs/playback-resolution/spec.md) | [L236-250](../../../docs/hongguo-web-development-plan.md#L236-L250)、[L258-264](../../../docs/hongguo-web-development-plan.md#L258-L264)、[L786-787](../../../docs/hongguo-web-development-plan.md#L786-L787) | 3 | 3.7、4.6 |
| RES-02 | [自动和指定画质](specs/playback-resolution/spec.md) | [L252-264](../../../docs/hongguo-web-development-plan.md#L252-L264)、[L794](../../../docs/hongguo-web-development-plan.md#L794)、[L808](../../../docs/hongguo-web-development-plan.md#L808) | 4 | 3.6、3.7、4.6 |
| RES-03 | [请求幂等与预解析](specs/playback-resolution/spec.md) | [L266-270](../../../docs/hongguo-web-development-plan.md#L266-L270)、[L281-293](../../../docs/hongguo-web-development-plan.md#L281-L293)、[L529](../../../docs/hongguo-web-development-plan.md#L529)、[L567](../../../docs/hongguo-web-development-plan.md#L567)、[L790-791](../../../docs/hongguo-web-development-plan.md#L790-L791) | 4 | 3.8、3.9、3.16、4.6 |
| RES-04 | [最新选择接管](specs/playback-resolution/spec.md) | [L268](../../../docs/hongguo-web-development-plan.md#L268)、[L319-321](../../../docs/hongguo-web-development-plan.md#L319-L321)、[L346-349](../../../docs/hongguo-web-development-plan.md#L346-L349)、[L529](../../../docs/hongguo-web-development-plan.md#L529)、[L570](../../../docs/hongguo-web-development-plan.md#L570)、[L797-798](../../../docs/hongguo-web-development-plan.md#L797-L798) | 2 | 3.19、3.20、4.10 |
| RES-05 | [交付契约与原片时间](specs/playback-resolution/spec.md) | [L312-326](../../../docs/hongguo-web-development-plan.md#L312-L326)、[L529](../../../docs/hongguo-web-development-plan.md#L529) | 3 | 2.2、3.7、3.14、3.17、4.3、4.7 |
| DIR-01 | [等长直通及响应边界](specs/direct-streaming/spec.md) | [L26](../../../docs/hongguo-web-development-plan.md#L26)、[L329-331](../../../docs/hongguo-web-development-plan.md#L329-L331)、[L780](../../../docs/hongguo-web-development-plan.md#L780)、[L792](../../../docs/hongguo-web-development-plan.md#L792) | 2 | 3.3、3.4 |
| DIR-02 | [HTTP 范围响应](specs/direct-streaming/spec.md) | [L332-333](../../../docs/hongguo-web-development-plan.md#L332-L333)、[L530](../../../docs/hongguo-web-development-plan.md#L530)、[L792-793](../../../docs/hongguo-web-development-plan.md#L792-L793) | 4 | 3.5 |
| DIR-03 | [独立的直通令牌](specs/direct-streaming/spec.md) | [L334-335](../../../docs/hongguo-web-development-plan.md#L334-L335)、[L530-531](../../../docs/hongguo-web-development-plan.md#L530-L531)、[L791](../../../docs/hongguo-web-development-plan.md#L791) | 2 | 3.9 |
| DIR-04 | [同版续链](specs/direct-streaming/spec.md) | [L218](../../../docs/hongguo-web-development-plan.md#L218)、[L336](../../../docs/hongguo-web-development-plan.md#L336)、[L792-793](../../../docs/hongguo-web-development-plan.md#L792-L793) | 2 | 3.10 |
| FFM-01 | [按策略探测与选择能力](specs/ffmpeg-processing/spec.md) | [L238-250](../../../docs/hongguo-web-development-plan.md#L238-L250)、[L338](../../../docs/hongguo-web-development-plan.md#L338)、[L344](../../../docs/hongguo-web-development-plan.md#L344)、[L608](../../../docs/hongguo-web-development-plan.md#L608)、[L781](../../../docs/hongguo-web-development-plan.md#L781)、[L786-787](../../../docs/hongguo-web-development-plan.md#L786-L787) | 3 | 3.11、3.12、3.21、5.12、6.2、6.4、6.11 |
| FFM-02 | [处理名额独立计数](specs/ffmpeg-processing/spec.md) | [L345](../../../docs/hongguo-web-development-plan.md#L345)、[L348-350](../../../docs/hongguo-web-development-plan.md#L348-L350)、[L799](../../../docs/hongguo-web-development-plan.md#L799) | 2 | 3.18、3.20、6.11、6.20 |
| FFM-03 | [切换调度和有限交接](specs/ffmpeg-processing/spec.md) | [L345-349](../../../docs/hongguo-web-development-plan.md#L345-L349)、[L797-798](../../../docs/hongguo-web-development-plan.md#L797-L798)、[L811](../../../docs/hongguo-web-development-plan.md#L811) | 3 | 3.19、3.20、4.10 |
| FFM-04 | [按实际挂载控制容量](specs/ffmpeg-processing/spec.md) | [L351-352](../../../docs/hongguo-web-development-plan.md#L351-L352)、[L788-789](../../../docs/hongguo-web-development-plan.md#L788-L789)、[L843-844](../../../docs/hongguo-web-development-plan.md#L843-L844) | 3 | 3.6、3.13、6.11 |
| HLS-01 | [可追加的点播清单](specs/hls-playback/spec.md) | [L339-341](../../../docs/hongguo-web-development-plan.md#L339-L341)、[L566](../../../docs/hongguo-web-development-plan.md#L566)、[L794-795](../../../docs/hongguo-web-development-plan.md#L794-L795)、[L809](../../../docs/hongguo-web-development-plan.md#L809) | 2 | 3.14、4.7 |
| HLS-02 | [覆盖目标的任务复用](specs/hls-playback/spec.md) | [L340-341](../../../docs/hongguo-web-development-plan.md#L340-L341)、[L345-349](../../../docs/hongguo-web-development-plan.md#L345-L349)、[L795](../../../docs/hongguo-web-development-plan.md#L795)、[L797](../../../docs/hongguo-web-development-plan.md#L797) | 2 | 3.15、3.17、3.19 |
| HLS-03 | [逐资源绑定观看者](specs/hls-playback/spec.md) | [L342-343](../../../docs/hongguo-web-development-plan.md#L342-L343)、[L532-533](../../../docs/hongguo-web-development-plan.md#L532-L533)、[L798](../../../docs/hongguo-web-development-plan.md#L798)、[L812](../../../docs/hongguo-web-development-plan.md#L812) | 2 | 3.15、4.7 |
| HLS-04 | [有序的观看者租约](specs/hls-playback/spec.md) | [L353-354](../../../docs/hongguo-web-development-plan.md#L353-L354)、[L533](../../../docs/hongguo-web-development-plan.md#L533)、[L571](../../../docs/hongguo-web-development-plan.md#L571)、[L790](../../../docs/hongguo-web-development-plan.md#L790)、[L796](../../../docs/hongguo-web-development-plan.md#L796)、[L810](../../../docs/hongguo-web-development-plan.md#L810) | 3 | 3.16、3.17、3.21、4.9 |
| HLS-05 | [会话回收](specs/hls-playback/spec.md) | [L350](../../../docs/hongguo-web-development-plan.md#L350)、[L354](../../../docs/hongguo-web-development-plan.md#L354)、[L795-796](../../../docs/hongguo-web-development-plan.md#L795-L796)、[L799](../../../docs/hongguo-web-development-plan.md#L799) | 2 | 3.16、3.18、4.9、6.11 |
| WEB-01 | [响应布局与内容入口](specs/frontend-player/spec.md) | [L17-18](../../../docs/hongguo-web-development-plan.md#L17-L18)、[L553-558](../../../docs/hongguo-web-development-plan.md#L553-L558)、[L802-803](../../../docs/hongguo-web-development-plan.md#L802-L803) | 2 | 2.1、4.1、4.2、5.1 |
| WEB-02 | [按真实能力选择播放内核](specs/frontend-player/spec.md) | [L562-566](../../../docs/hongguo-web-development-plan.md#L562-L566)、[L807](../../../docs/hongguo-web-development-plan.md#L807)、[L809](../../../docs/hongguo-web-development-plan.md#L809)、[L812](../../../docs/hongguo-web-development-plan.md#L812) | 3 | 4.3、4.7 |
| WEB-03 | [预热、提示与请求接管](specs/frontend-player/spec.md) | [L567-570](../../../docs/hongguo-web-development-plan.md#L567-L570)、[L807-811](../../../docs/hongguo-web-development-plan.md#L807-L811) | 3 | 4.6、4.8、4.10 |
| WEB-04 | [传输、恢复与后台状态](specs/frontend-player/spec.md) | [L569-572](../../../docs/hongguo-web-development-plan.md#L569-L572)、[L809-810](../../../docs/hongguo-web-development-plan.md#L809-L810)、[L820](../../../docs/hongguo-web-development-plan.md#L820) | 3 | 4.8、4.9、5.4 |
| WEB-05 | [竖屏手势和音频](specs/frontend-player/spec.md) | [L573-575](../../../docs/hongguo-web-development-plan.md#L573-L575)、[L581-584](../../../docs/hongguo-web-development-plan.md#L581-L584)、[L805-807](../../../docs/hongguo-web-development-plan.md#L805-L807) | 2 | 4.4 |
| WEB-06 | [桌面剧场控制](specs/frontend-player/spec.md) | [L581-584](../../../docs/hongguo-web-development-plan.md#L581-L584)、[L806-807](../../../docs/hongguo-web-development-plan.md#L806-L807) | 2 | 4.5 |
| USR-01 | [唯一设备身份](specs/user-data/spec.md) | [L359-363](../../../docs/hongguo-web-development-plan.md#L359-L363)、[L535](../../../docs/hongguo-web-development-plan.md#L535)、[L547](../../../docs/hongguo-web-development-plan.md#L547)、[L772-774](../../../docs/hongguo-web-development-plan.md#L772-L774) | 3 | 2.9、5.1、6.6 |
| USR-02 | [惰性建档与生命周期](specs/user-data/spec.md) | [L363-364](../../../docs/hongguo-web-development-plan.md#L363-L364)、[L819](../../../docs/hongguo-web-development-plan.md#L819)、[L824](../../../docs/hongguo-web-development-plan.md#L824) | 2 | 2.4、2.9、5.5 |
| USR-03 | [登记实际观看](specs/user-data/spec.md) | [L365-366](../../../docs/hongguo-web-development-plan.md#L365-L366)、[L388-411](../../../docs/hongguo-web-development-plan.md#L388-L411)、[L536](../../../docs/hongguo-web-development-plan.md#L536)、[L821-823](../../../docs/hongguo-web-development-plan.md#L821-L823) | 3 | 5.2 |
| USR-04 | [有序的绝对位置](specs/user-data/spec.md) | [L367-368](../../../docs/hongguo-web-development-plan.md#L367-L368)、[L536](../../../docs/hongguo-web-development-plan.md#L536)、[L572](../../../docs/hongguo-web-development-plan.md#L572)、[L819-820](../../../docs/hongguo-web-development-plan.md#L819-L820) | 2 | 5.3、5.4 |
| USR-05 | [清空隔离迟到记录](specs/user-data/spec.md) | [L369](../../../docs/hongguo-web-development-plan.md#L369)、[L536](../../../docs/hongguo-web-development-plan.md#L536)、[L821](../../../docs/hongguo-web-development-plan.md#L821)、[L823](../../../docs/hongguo-web-development-plan.md#L823) | 1 | 5.3 |
| USR-06 | [个人中心与五档偏好](specs/user-data/spec.md) | [L413-420](../../../docs/hongguo-web-development-plan.md#L413-L420)、[L437-443](../../../docs/hongguo-web-development-plan.md#L437-L443)、[L535-537](../../../docs/hongguo-web-development-plan.md#L535-L537)、[L574-575](../../../docs/hongguo-web-development-plan.md#L574-L575)、[L815-820](../../../docs/hongguo-web-development-plan.md#L815-L820) | 2 | 2.2、4.4、4.5、5.1、5.13 |
| SUB-01 | [按剧合并、按人维护](specs/subscriptions/spec.md) | [L422-435](../../../docs/hongguo-web-development-plan.md#L422-L435)、[L486-489](../../../docs/hongguo-web-development-plan.md#L486-L489)、[L538](../../../docs/hongguo-web-development-plan.md#L538)、[L816](../../../docs/hongguo-web-development-plan.md#L816) | 2 | 5.6、5.7、5.13 |
| SUB-02 | [先报更新再完结](specs/subscriptions/spec.md) | [L489-490](../../../docs/hongguo-web-development-plan.md#L489-L490)、[L824-825](../../../docs/hongguo-web-development-plan.md#L824-L825) | 2 | 5.7、5.8 |
| SUB-03 | [事件复核与恢复连载](specs/subscriptions/spec.md) | [L491-492](../../../docs/hongguo-web-development-plan.md#L491-L492)、[L538](../../../docs/hongguo-web-development-plan.md#L538)、[L825](../../../docs/hongguo-web-development-plan.md#L825) | 2 | 5.8 |
| SUB-04 | [可见范围内确认更新](specs/subscriptions/spec.md) | [L493](../../../docs/hongguo-web-development-plan.md#L493)、[L538](../../../docs/hongguo-web-development-plan.md#L538)、[L824-825](../../../docs/hongguo-web-development-plan.md#L824-L825) | 2 | 5.6、5.8 |
| ADM-01 | [默认只读与连接条件](specs/admin-settings/spec.md) | [L16](../../../docs/hongguo-web-development-plan.md#L16)、[L361](../../../docs/hongguo-web-development-plan.md#L361)、[L497-507](../../../docs/hongguo-web-development-plan.md#L497-L507)、[L539-546](../../../docs/hongguo-web-development-plan.md#L539-L546)、[L826](../../../docs/hongguo-web-development-plan.md#L826)、[L830](../../../docs/hongguo-web-development-plan.md#L830) | 3 | 2.8、5.9、5.10、6.9 |
| ADM-02 | [独立的管理员会话](specs/admin-settings/spec.md) | [L361](../../../docs/hongguo-web-development-plan.md#L361)、[L507](../../../docs/hongguo-web-development-plan.md#L507)、[L541-542](../../../docs/hongguo-web-development-plan.md#L541-L542)、[L826](../../../docs/hongguo-web-development-plan.md#L826)、[L841-842](../../../docs/hongguo-web-development-plan.md#L841-L842) | 2 | 5.9、6.9 |
| ADM-03 | [配置优先级与恢复](specs/admin-settings/spec.md) | [L461-470](../../../docs/hongguo-web-development-plan.md#L461-L470)、[L482](../../../docs/hongguo-web-development-plan.md#L482)、[L540](../../../docs/hongguo-web-development-plan.md#L540)、[L543](../../../docs/hongguo-web-development-plan.md#L543)、[L716](../../../docs/hongguo-web-development-plan.md#L716)、[L776-777](../../../docs/hongguo-web-development-plan.md#L776-L777)、[L829](../../../docs/hongguo-web-development-plan.md#L829) | 3 | 2.2、2.3、2.7、5.11、6.3 |
| ADM-04 | [状态与诊断分层](specs/admin-settings/spec.md) | [L539-540](../../../docs/hongguo-web-development-plan.md#L539-L540)、[L586-588](../../../docs/hongguo-web-development-plan.md#L586-L588)、[L817](../../../docs/hongguo-web-development-plan.md#L817)、[L826-829](../../../docs/hongguo-web-development-plan.md#L826-L829) | 2 | 5.10、5.11、5.13 |
| ADM-05 | [在线启停与存量观看](specs/admin-settings/spec.md) | [L470-476](../../../docs/hongguo-web-development-plan.md#L470-L476)、[L543-544](../../../docs/hongguo-web-development-plan.md#L543-L544)、[L588](../../../docs/hongguo-web-development-plan.md#L588)、[L787](../../../docs/hongguo-web-development-plan.md#L787)、[L827](../../../docs/hongguo-web-development-plan.md#L827) | 3 | 3.21、5.12 |
| ADM-06 | [防止探测与停止请求过时](specs/admin-settings/spec.md) | [L478-480](../../../docs/hongguo-web-development-plan.md#L478-L480)、[L544](../../../docs/hongguo-web-development-plan.md#L544)、[L827-829](../../../docs/hongguo-web-development-plan.md#L827-L829) | 2 | 3.11、3.21、5.12 |
| DB-01 | [版本与事务一致](specs/data-integrity/spec.md) | [L371-450](../../../docs/hongguo-web-development-plan.md#L371-L450)、[L454-457](../../../docs/hongguo-web-development-plan.md#L454-L457)、[L772-775](../../../docs/hongguo-web-development-plan.md#L772-L775) | 2 | 2.4、2.6、6.7 |
| DB-02 | [升级前快照和有界重试](specs/data-integrity/spec.md) | [L455-458](../../../docs/hongguo-web-development-plan.md#L455-L458)、[L839-840](../../../docs/hongguo-web-development-plan.md#L839-L840) | 3 | 2.5、2.6、6.7、6.8 |
| DB-03 | [按结构兼容性回滚](specs/data-integrity/spec.md) | [L459](../../../docs/hongguo-web-development-plan.md#L459)、[L607](../../../docs/hongguo-web-development-plan.md#L607)、[L839-840](../../../docs/hongguo-web-development-plan.md#L839-L840) | 2 | 2.5、2.6、6.7 |
| DEP-01 | [一个入口与双架构镜像](specs/docker-deployment/spec.md) | [L13](../../../docs/hongguo-web-development-plan.md#L13)、[L594-600](../../../docs/hongguo-web-development-plan.md#L594-L600)、[L610-616](../../../docs/hongguo-web-development-plan.md#L610-L616)、[L833-835](../../../docs/hongguo-web-development-plan.md#L833-L835) | 2 | 6.1、6.2、6.12 |
| DEP-02 | [写入边界与敏感文件](specs/docker-deployment/spec.md) | [L600-607](../../../docs/hongguo-web-development-plan.md#L600-L607)、[L657-668](../../../docs/hongguo-web-development-plan.md#L657-L668)、[L834-835](../../../docs/hongguo-web-development-plan.md#L834-L835)、[L838](../../../docs/hongguo-web-development-plan.md#L838) | 3 | 6.1、6.2、6.3、6.12 |
| DEP-03 | [同文件的可选设备与签名](specs/docker-deployment/spec.md) | [L608](../../../docs/hongguo-web-development-plan.md#L608)、[L651-688](../../../docs/hongguo-web-development-plan.md#L651-L688)、[L716-726](../../../docs/hongguo-web-development-plan.md#L716-L726)、[L834-837](../../../docs/hongguo-web-development-plan.md#L834-L837) | 3 | 6.4、6.5、6.12 |
| DEP-04 | [入口与多实例隔离](specs/docker-deployment/spec.md) | [L614-624](../../../docs/hongguo-web-development-plan.md#L614-L624)、[L836](../../../docs/hongguo-web-development-plan.md#L836)、[L841-842](../../../docs/hongguo-web-development-plan.md#L841-L842) | 3 | 6.6、6.9、6.12 |
| PERF-01 | [固定跨阶段基准](specs/playback-performance/spec.md) | [L732](../../../docs/hongguo-web-development-plan.md#L732)、[L785](../../../docs/hongguo-web-development-plan.md#L785)、[L848-854](../../../docs/hongguo-web-development-plan.md#L848-L854)、[L878](../../../docs/hongguo-web-development-plan.md#L878) | 2 | 3.22、4.11、6.13 |
| PERF-02 | [按呈现时间判定](specs/playback-performance/spec.md) | [L854-862](../../../docs/hongguo-web-development-plan.md#L854-L862) | 2 | 3.22、4.11、6.14 |
| PERF-03 | [定位误差和进度损失分算](specs/playback-performance/spec.md) | [L864-876](../../../docs/hongguo-web-development-plan.md#L864-L876) | 3 | 4.11、5.4、6.15 |
| PERF-04 | [受控并发环境](specs/playback-performance/spec.md) | [L845](../../../docs/hongguo-web-development-plan.md#L845)、[L882-886](../../../docs/hongguo-web-development-plan.md#L882-L886) | 2 | 6.16 |
| PERF-05 | [按真实观看节奏分档](specs/playback-performance/spec.md) | [L888-891](../../../docs/hongguo-web-development-plan.md#L888-L891) | 2 | 6.17、6.18 |
| PERF-06 | [逐档判定与报告](specs/playback-performance/spec.md) | [L891-900](../../../docs/hongguo-web-development-plan.md#L891-L900) | 4 | 6.18、6.19、6.20 |

## 6. 可复核的 OpenSpec 结果

在项目根目录用 OpenSpec 2.4.1 读取本地变更即可复核，以下命令只检查文档。

```sh
openspec status --change hongguo-web-mvp
openspec show hongguo-web-mvp --type change --json
openspec validate hongguo-web-mvp --strict --json
openspec list --json
```

结果为 4/4 规划产物、71 个新增需求、严格校验 1 项通过且 issues 为空、已完成实施任务 0/93。任务处于待执行状态符合本次范围。
