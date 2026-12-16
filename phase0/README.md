# P0 独立试验

仅供 [VAL-01 至 VAL-05](../openspec/changes/hongguo-web-mvp/specs/source-feasibility/spec.md) 使用，不启动应用。真实平台接口与内容试播仍需分别核实许可、授权范围和访问频率。仓库中不保存档案、上游响应、内容或真实凭据。

## SDK 与外置依赖

在 Linux AMD64 上用 Python 3、curl、Docker 串行运行。要求 Docker 可用，允许拉取固定镜像及读取公开 npm 包和 SDK 测试数据。程序会核对两份下载的 SHA-256，不接受其它下载目标。只把测试数据送进临时容器，使用内存文件系统，不发布端口。退出时移除容器，Docker 保留镜像缓存。

```sh
python3 -I -B phase0/run.py amd64
python3 -I -B phase0/run.py arm64
python3 -I -B phase0/run.py signer
```

- 两个 Node.js 22 容器各自离线安装指定版本，禁止安装脚本。第二项从固定镜像提取 QEMU 10.2.1 用户态程序，只挂载该程序，不以特权启动，不注册系统解释器。结果标记为仿真。独立的 Node 进程在同一个临时数据目录中复测档案，不使用主机档案。
- 通过 [SDK v0.4.1](https://github.com/beilunyang/openhongguo/tree/v0.4.1) 的 Transport 注入其公开协议测试样本及合成异常。校验真实 ESM、Wasm、目录和播放模型解析。统计每项回放次数，额外记录缺失模拟会话标记的对照组。超时与签名依赖中断由替身注入。仅返回字段名、状态、计数和版本，不输出响应内容。
- 外置服务使用一次性随机认证值，只在 AMD64 隔离容器内检查就绪和空载荷鉴权。不提交签名任务。临时目录允许装载原生库，根文件系统保持只读。
- 执行失败时以非零状态退出，不能把缺失项视作成功。云端和 VPS 逐架构核对 JSON，先确认独立运行成功，再比较结果。重复回放的请求不能作为真实访问量。

## 独立试播与统计

[试播页](probe.html)和同目录的 probe.js 只需静态文件环境。页面不接收网址或授权材料。只选择自有或明确获准的 MP4、WebM 原始单文件。确认连续音画后执行异位跳转，再执行重载与恢复。失败时重新选择样本。页面结果固定标为仅浏览器证据，不可据此认定 MVP 直通。

云端控制回归使用预先准备的 4 秒、32 秒动态测试图与音调文件。生成与试播分开，试播脚本只调用 Playwright 和 Chromium。两份样本放在仓库之外。运行环境需能加载 Playwright，浏览器默认使用系统 Chromium，也可通过 CHROMIUM 指定可执行程序。

```sh
node phase0/check-page.cjs /tmp/control-4.mp4 /tmp/control-32.mp4
node --test phase0/coverage.test.mjs
node phase0/report.mjs
```

[台账](../docs/phase0/samples.json)中的 titles 仅记录脱敏样本。抽样前核对授权和频率，按日期登记。每部包含匿名编号 id、分组 group、总集数 total 和 episodes。每集记录全局唯一匿名编号 id、集序 number、授权确认 authorized、候选是否已核全 catalogComplete，以及获准的 streams。中集取总集数除以二后向上取整，首中末重合则去重。跨组重复、同一分集重复会拒绝计算。

- 候选元数据以 [coverage.mjs](coverage.mjs) 的 columns 为准。quality 用数字，例如 720，未知项置空。访问限制只写分类。same 和 lower 是同集候选的零起始下标，分别指同档替代和由高至低的降档选项，不保证兼容。
- 每条候选的 trials 以 terminals 中的终端名为索引，记录 device、os、browser、seconds、duration、ended、av、seek、resume、original、ffmpeg、remux、transcode。只有 delivery 为 verified 且具备原封装交付证据才能计入直通。browserOnly 和 proxyPending 分别表示仅浏览器可播、待正式代理复验。控制样本不进入台账。
- 失败项完成复核后记录 completed 和最低处理需求 need，可取 remux、transcode、noPath。证据不足留待验证。未提供目标档不计该档实播覆盖。只有人工核实样本充分后才可在台账设置 evidenceSufficient 为真。当前保持未定档。
- [阶段报告与脱敏回执](../docs/phase0/README.md)分别记录云端、VPS、模拟与未测项。回执保留原始输出格式供逐字节比对。外置服务启动失败对照仅将容器临时目录的 exec 参数换为 noexec，其他隔离和认证设置不变。

## SDK 默认 HTTP 客户端联调

```sh
python3 -I -B phase0/run.py amd64 --integration
python3 -I -B phase0/run.py arm64 --integration
```

这两项分别使用原生 AMD64、仿真 ARM64 的 Node 环境，外置服务均为 AMD64。SDK 不传入自定义 transport。每轮测试在独立的无外网容器内，分三个端口提供注册、目录和分发服务，按请求方法、路径和参数返回 SDK 公开测试数据。外置服务只加入该隔离网络，使用本轮随机认证值，不向宿主机发布端口。

联调检查发现、搜索、详情、分集的编号关联，分类与两个榜单的请求路由，多季和批量结果，以及未保护测试模型的字段。通过套接字观察拒绝、限流、断开和超时。在外置模式下，缺少认证时应在调用目录前停止，认证匹配时应完成同一条本地搜索。成功只能说明协议实现与这些固定样本匹配，不能据此确认真实平台会接受请求。不要替换为生产目标或填入真实凭据。
