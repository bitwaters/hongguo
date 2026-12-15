# Spec Delta

## Purpose

给每次选集、定位、切换清晰度与恢复返回一致的交付方案。让授权、系统策略、设备能力与画质偏好共同决定路径，并使重复请求、并发切换与共享会话都有确定结果。

## ADDED Requirements

### Requirement: RES-01 总开关先于处理策略

系统 SHALL 在核权后先读 FFmpeg 生效值。直通保留原音视频编码与封装，复制轨道换封装算 remux，只重编码音频也算 transcode。

_定稿 L236-250、L258-264、L786-787。_

#### Scenario: 关闭与任意策略

- **WHEN** 关闭时保存 direct_only、auto 或 force_transcode
- **THEN** 仅可直通，缓存和旧任务不能绕过开关。无兼容流提示改选或设备不支持，停止自动尝试。

#### Scenario: 允许处理

- **WHEN** 开启且所需能力可用
- **THEN** direct_only 先直通再无损重封装，禁止重新编码。auto 按直通、重封装、转码排序。force_transcode 必须重新编码，不能单独重封装或退回直通。

#### Scenario: 异常回退

- **WHEN** 候选处理路径失败或资源不足
- **THEN** 回退仍受系统策略与画质约束，强制转码无资源时明确提示，不能改变成直通。

### Requirement: RES-02 自动和指定画质

选流 SHALL 先剔除权限不明、地址缺失与路径不支持的输入，按实际封装、音视频组合和终端能力判断。禁止把未支持的清单或其他输入当 MP4。

_定稿 L252-264、L794、L808。_

#### Scenario: 同档可替代

- **WHEN** 同档有可播 H.264 + AAC 和不兼容 VVC
- **THEN** 策略允许直通时取兼容组合，不因候选顺序启动转码。

#### Scenario: 自动降档开启

- **WHEN** 自动从最高已知授权档开始，1080p 需转码而 720p 能直通
- **THEN** 默认允许降档。在允许的路径中，先逐档从高到低找直通，再同序找重封装，最后才考虑转码。选 720p 并标明原因，常驻偏好不变。

#### Scenario: 不允许静默改档

- **WHEN** 关闭自动降档，或用户指定 1080p、720p
- **THEN** 仅在本次目标档按策略选流，不可用时提示重新选择。全部未知时标未知，自动仅看兼容性，不算满足指定档。

#### Scenario: 强制输出

- **WHEN** 开启 force_transcode
- **THEN** 在画质偏好允许的可处理候选中优先满足画质，检查资源与实际转码能力。

### Requirement: RES-03 请求幂等与预解析

POST /api/play/resolve SHALL 接收分集、画质、能力、可选原片起点和预解析标记。正式解析在核验设备、权限与配额后按设备和 resolveRequestId 原子去重，再分配任务和租约。

_定稿 L266-270、L281-293、L529、L567、L790-791。_

#### Scenario: 预解析

- **WHEN** 两个标签页为同集发送 prefetch
- **THEN** 只返回候选路径、有效期和预热状态。无客户端播放凭据、媒体任务、历史、当前选择变化或任务配额。正式请求重新核验授权、期限、策略。

#### Scenario: 首响应丢失

- **WHEN** 同设备同标识、序号及参数的请求并发或尚未拿到 playbackId 就重发
- **THEN** 合并处理中请求，仅取回未被替换且仍有效的同一方案，至多一个任务和一份初始租约，不延长凭据或租约，不重置恢复预算。

#### Scenario: 参数冲突或旧结果

- **WHEN** 复用同一标识却更改分集、画质、能力、起点或切换关系
- **THEN** 返回 409。已取消或失效的原请求仅提示重新选择或恢复，45 秒无人确认的初始租约不得被重放复活。

#### Scenario: 清理窗口

- **WHEN** 计时、容量清理或服务重启
- **THEN** 保留处理中请求并覆盖客户端重发窗口及未确认租约，按期限与容量清理，重启后重新核验，不要求跨重启复用结果。

### Requirement: RES-04 最新选择接管

每个播放器 SHALL 独立使用 playerId，同一播放器跨集跨剧保留。服务按设备和播放器接受最新 switchSeq，每次新选择或恢复使用新请求标识并递增序号，重发两者均不变。

_定稿 L268、L319-321、L346-349、L529、L570、L797-798。_

#### Scenario: 同集和换集

- **WHEN** 拖动、换画质、恢复，或滑动、选集、连播、换剧
- **THEN** 先保存原片位置。同集附 playbackId 与原因并保留实例。新内容附 replacesPlaybackId，核对设备和播放器归属后分配新实例，旧租约已释放仍能核对关联。

#### Scenario: 响应乱序

- **WHEN** 新选择先到或旧选择尚排队
- **THEN** 拒绝更早选择，取消待处理旧请求并释放预留，迟到结果不接管、不写历史。正常在新方案起播后释放旧关联，连播在上集结束释放该观看者旧租约，独占交接按 FFM 规则执行。

### Requirement: RES-05 交付契约与原片时间

正式方案 SHALL 回传 resolveRequestId、switchSeq、playbackId、mode、url、expiresAt、processing、decodeMode、encodeMode、effectiveQuality、qualities、fallbackReason、targetSec、durationSec、sourceStartSec、mediaStartSec。只给服务端地址，不下发上游凭据。

_定稿 L312-326、L529。_

#### Scenario: 分辨路径

- **WHEN** mode 为 direct 或 hls
- **THEN** 直通地址含独立 streamToken，只有 HLS 附 sessionId 和 watchToken。按 processing 区分 direct、remux、transcode，转码标软硬解与编码，普通用户不见设备或驱动细节。

#### Scenario: 关键帧提前

- **WHEN** 输出实际起点早于请求时间
- **THEN** 由真实时间戳校准。原片位置为 sourceStartSec + (currentTime - mediaStartSec)，起播点为 mediaStartSec + (targetSec - sourceStartSec)。首次目标为 0，原片位置不小于零，已知总长时不超界。直通两起点通常为零。

#### Scenario: 时长或画质未知

- **WHEN** 共享任务或只生成部分分片
- **THEN** 各观看者目标独立，总长未知返回 null，不用已生成长度代替。画质未知返回 null。拖动、切换、历史、恢复统一用原片绝对秒。
