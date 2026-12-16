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
