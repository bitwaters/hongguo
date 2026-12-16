# P0 接入验证补充记录

2026-12-16 · [阶段报告](README.md) · [定稿的来源分工](../hongguo-web-development-plan.md#L23-L27) · [提案 D1](../../openspec/changes/hongguo-web-mvp/design.md#L26-L32)

## 三个项目怎样取数

| 固定版本与源码 | 核对到的行为 | 对本项目的影响 |
| --- | --- | --- |
| [beilunyang/openhongguo 的 Node 绑定](https://github.com/beilunyang/openhongguo/blob/cac5dbc0e1150c0f93e309d8de68bb483f50f499/bindings/node/index.js#L114-L188) | createClient 加载 Wasm，默认用 nodeTransport 处理 HTTP、限时和会话信息。可独立指定三个服务地址 | 按定稿第 3.1 节用此 SDK 作为待验证的协议入口。上轮注入 transport，未覆盖该默认客户端 |
| [sunnysky123/hongguo-web 的客户端](https://github.com/sunnysky123/hongguo-web/blob/0a6f58d7169a66f4381145c3ee27bcb2b944dc68/server/src/service/client.js#L524-L545) | 自有 Node 客户端负责搜索与分页。[批量分集查询](https://github.com/sunnysky123/hongguo-web/blob/0a6f58d7169a66f4381145c3ee27bcb2b944dc68/server/src/service/client.js#L705-L716)去重后每批上限 20 | 此处的批量大小不能直接用于 openhongguo。定稿主要参考它的原封装交付思路 |
| [kid941005/hongguo-web 的来源实现](https://github.com/kid941005/hongguo-web/blob/5cded6c8efff21063e93d9cd89b51b9d377fee62/server/provider.mjs#L443-L495) | 搜索先检查网站结果，目录逻辑由 [catalog](https://github.com/kid941005/hongguo-web/blob/5cded6c8efff21063e93d9cd89b51b9d377fee62/server/catalog.mjs#L293-L306) 统一处理 | 该项目搜索成功不能证明本项目选用的 SDK 接口也成功。定稿主要参考其可选媒体处理、持久化和部署设计 |

三份源码均有取数实现。这里核对了实现与接口差异，未在生产平台运行这三个项目。当前只有开源参考项目，未确认适用于第三方自动化请求的许可或内容范围。遵守 [VAL-01](../../openspec/changes/hongguo-web-mvp/specs/source-feasibility/spec.md#L9-L29)，不把替代来源用作授权、拒绝或限流后的重试路径。

## VPS 到默认服务的真实连接

使用 Tailscale SSH 连接 VPS，在 Node.js 22 容器中按 SDK 固定版本的默认配置逐个核对。只连接解析为公网的 IPv4 地址，固定已核验地址，检查实际对端和证书主机名。注册与目录分属两个主机，分发与目录共用主机。

| 目标 | DNS | 端口 | TLS 与证书 | HTTP 请求 |
| --- | --- | --- | --- | ---: |
| 目录与分发 | 成功 | 443 | TLS 1.3，校验通过 | 0 |
| 注册 | 成功 | 443 | TLS 1.2，校验通过 | 0 |

只证明本次两个目标都能建立可信连接。没有注册真实设备，没有验证平台的业务响应、签名接受情况或实际可播放性。

## SDK 通过 HTTP 调用隔离服务

[测试版本 8649bf2](https://github.com/bitwaters/hongguo/commit/8649bf2bb410258533cfa0caaf94ffcd15b308f5) · [脚本](../../phase0/integration.mjs) · [复现步骤](../../phase0/README.md#sdk-默认-http-客户端联调)

在无外网的容器内使用 openhongguo 0.4.1 的默认 HTTP 客户端，按角色区分三个服务地址。协议响应来自上游仓库的公开样本。客户端真实发送请求并解析压缩响应、接收合成会话标记和复用档案。另起 AMD64 外置签名服务，与测试客户端共享这一隔离网络。两次测试之间不共享设备档案。

### 检查结果

- 搜索与发现返回相同的测试剧。详情、分集、三季合集、播放模型的标识衔接通过。两个测试分集中的首集返回两条流记录，只核对模型，不取媒体。分类和分发请求分别到达预期服务，短剧榜与演员榜的条目类型正确。
- 批量查询使用 12 个输入，含一个重复项和九个无匹配记录的编号。SDK 去重后分两批请求，大小依次为 10、1。结果只包含两个匹配项，保持输入次序。三位数编号在发送前被拒绝，错误码为 UNKNOWN。这只反映当前 SDK 行为。
- 测试服务器分别返回 403 和 429、主动断开一次连接、保持一次请求不响应直至 SDK 的 800 毫秒超时。每项仅一次请求。403 对应 AUTHENTICATION_REQUIRED，429 对应 RATE_LIMITED。响应带有 5 秒等待提示但 SDK 给出的 retryAfterMs 为 0，断开和超时均为 TRANSPORT。不能只凭异常字段决定是否立即重发。
- 使用真实外置容器时，不带认证的请求止于签名服务，SDK 返回 SIGNER_UNAVAILABLE，没有继续请求目录。同一轮提供匹配的临时认证值后，签名请求和本地目录搜索各成功一次。没有将生成结果发送到平台。

每次完整联调中的 23 次 HTTP 请求按目的地拆分为注册 1、目录与播放模型 18、分发 2、签名服务 2。按场景拆分为正常内置流程 16、错误场景 4、外置未认证 1、外置已认证 2。两种计数覆盖同一组请求，不与上一轮直接调用传输替身的计数合并。

### 云端与 VPS 对照

| Node.js 22.24.0 容器 | 外置服务 | 云端复跑 | Tailscale SSH 回传 | 真实平台业务请求 |
| --- | --- | --- | --- | ---: |
| AMD64 原生 | AMD64 | 通过 | [AMD64 回执](http-amd64.json)，与云端逐字节一致 | 0 |
| ARM64 用户态仿真 | AMD64 | 通过 | [ARM64 回执](http-arm64.json)，与云端逐字节一致 | 0 |

结论仅覆盖网络握手、隔离 HTTP 联调与真实签名容器的本地协作。OpenSpec 1.4、1.5 仍待验证。若有获许可的测试环境，先在指定范围内用一条目录查询核对实际业务状态、字段和请求次数。只有另行确认播放范围及样本后，才核对播放模型和试播。
