# Spec Delta

## Purpose

在无需账号的前提下按浏览器设备和部署实例隔离个人数据。首次读取不留多余记录，异步上报、重启、清空、断网与多标签页切换均保留可解释的观看顺序。

## ADDED Requirements

### Requirement: USR-01 唯一设备身份

页面 SHALL 通过 GET /api/user/prefs 统一初始化并获取偏好与历史代次。同页共用一次初始化，跨标签同源串行，等待方获执行权后复查。个性化请求、预解析、正式播放待身份确认。

_定稿 L359-363、L535、L547、L772-774。_

#### Scenario: 首次并行进入

- **WHEN** 设备无有效身份
- **THEN** 仅初始化请求签发高熵 UUIDv4。目录、健康及普通并行响应不各自签发。首次只读不建 clients 记录，随后收藏归属一致。

#### Scenario: 写入无有效身份

- **WHEN** 设备凭据缺失
- **THEN** 拒绝写入，重新初始化再提交，同一动作不能拆给两个设备。

#### Scenario: Cookie 属性

- **WHEN** 单实例或设置稳定 COOKIE_INSTANCE_ID
- **THEN** 默认 hg_uid，实例化为 hg_<实例标识>_uid，管理 Cookie 独立。无 Domain，Path=/，Max-Age=31536000，SameSite=Lax、HttpOnly，活跃滚动续期。直接或可信反代判定 HTTPS 才加 Secure。更改实例标识不迁移旧身份。

### Requirement: USR-02 惰性建档与生命周期

系统 SHALL 在首次保存进度、主动清空、收藏、追更或保存偏好时同事务确保设备存在。已建档设备有效访问、观看或个人操作更新活跃时间，每设备每小时至多写一次。

_定稿 L363-364、L819、L824。_

#### Scenario: 无活跃操作

- **WHEN** 健康检查、定时任务或后台预解析
- **THEN** 均不更新活跃时间。

#### Scenario: 每日清理

- **WHEN** 比较持续活跃 181 天、闲置恰好 180 天、闲置超过 180 天无收藏追更、以及闲置但有任一关联的设备
- **THEN** 事务内复查，只删除第三类及其历史、开始记录和偏好，其他设备保留。

### Requirement: USR-03 登记实际观看

系统 SHALL 只在实际观看后生成 start_event_id，按设备与剧串行 PUT /api/user/history。携带 history_generation 和首次依据的 base_epoch，初次为 0。先验代次再查设备和代次内的事件。

_定稿 L365-366、L388-411、L536、L821-823。_

#### Scenario: 首次登记

- **WHEN** 事件未命中且 base_epoch 等于当前 play_epoch
- **THEN** 同事务递增 play_epoch 并保存开始事件与历史，返回新序号。GET /api/user/history 返回历史和当前会话序号。

#### Scenario: 响应丢失并重启

- **WHEN** A 成功但丢响应，B 生效后同参重发 A
- **THEN** 24 小时去重期内同内容返回 A 原结果不改变 B。同标识不同剧或集拒绝。重发不改标识、代次和 base_epoch。

#### Scenario: 去重过期

- **WHEN** 24 小时后记录清理，A 以过时 base_epoch 重发
- **THEN** 拒绝覆盖 B，冲突后刷新历史，不将旧请求改为新事件自动提交。

### Requirement: USR-04 有序的绝对位置

播放 SHALL 每 5 秒、暂停和切集时保存原片绝对秒，携带 history_generation、play_epoch 与递增 event_seq。代次、每剧最新会话和事件顺序原子判断，切画质或同次重解不重置。

_定稿 L367-368、L536、L572、L819-820。_

#### Scenario: 乱序或主动回看

- **WHEN** 旧心跳、重复事件及新序号的较小秒数到达
- **THEN** 忽略过时与重复，接受新回看，允许续播位置倒退。快速切集后旧位置不得覆盖新集。

#### Scenario: 移动补发

- **WHEN** 锁屏、切应用、pagehide、断网重连或强制终止
- **THEN** 最后位置尽力提交，只短期保留本设备本剧本会话最新待发事件。重连复核身份、代次、会话，匹配且未确认才沿用原序号补发，否则丢弃。以最后成功值恢复，另记录丢失进度。

### Requirement: USR-05 清空隔离迟到记录

DELETE /api/user/history SHALL 在同一事务中确保设备存在、递增代次、删除该设备历史与对应开始事件，返回新代次。客户端废弃旧标识及内存和本地待发历史事件。

_定稿 L369、L536、L821、L823。_

#### Scenario: 首次空清

- **WHEN** 仅拿到 Cookie 时清空，延迟的首次开始事件随后到达
- **THEN** 即使历史为空也建档并递增代次。所有旧代开始与心跳不能恢复记录，新代主动观看可登记。

### Requirement: USR-06 个人中心与五档偏好

系统 SHALL 在“我的”汇集历史续播、收藏与追更。GET /api/user/favorites、POST /api/user/favorites、DELETE /api/user/favorites 只读取、增加、取消本设备收藏。PUT /api/user/prefs 保存主题、画质、常驻倍速和自动连播。

_定稿 L413-420、L437-443、L535-537、L574-575、L815-820。_

#### Scenario: 偏好校验

- **WHEN** 手动选择或服务重启
- **THEN** 主题 system、dark、light，画质 auto、1080p、720p。PLAYBACK_RATES 仅 [0.75, 1.0, 1.25, 1.5, 2.0]，默认 1.0，前端、接口与入库一致，临时长按不保存。重启恢复常驻值及已存原片位置。

#### Scenario: 跨设备

- **WHEN** 两个浏览器分别收藏、观看或改设置
- **THEN** 互不可见，封面失效不丢条目，外置依赖不可用仍能操作获准的本地数据。
