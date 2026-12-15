# 通过 GitHub Actions 发布到测试 VPS

在 [VPS 部署与回滚](https://github.com/bitwaters/hongguo/actions/workflows/deploy.yml) 选择 **Run workflow** 和 `main`。工作流只接受手动触发，按目标串行执行。推送代码不会触发发布。原 [服务器只读检查](../.github/workflows/server-check.yml) 保留不变。

## 选择操作

| operation | 用途 | 对 VPS 的影响 |
|---|---|---|
| `verify` | 默认。在 GitHub 运行器验证输入、镜像摘要、临时容器发布、健康检查和回滚 | 无连接，无需部署凭据 |
| `preflight` | 校验主机身份及独立密钥，检查远端 Python 3、Docker、Compose、架构和发布记录 | 只读，不能证明服务健康 |
| `smoke` | 经真实 SSH 链路传输测试镜像，在临时项目内演练两次切换和回滚 | 仅绑定随机回环端口，结束后清理临时容器、网络和目录。Docker 可能保留镜像缓存 |
| `prepare-data` | 首次正式部署前显式准备空数据目录 | 只创建不存在的目录，已有数据目录或发布记录时拒绝执行 |
| `deploy` | 填写云端 Review 通过的当前 `main` 完整 40 位提交 SHA | 在运行器构建，向目标传输固定镜像并切换服务，检查版本和健康状态 |
| `rollback` | 填写摘要中 `recovery` 的完整 SHA，核实数据兼容及备份后勾选 `compatible` | 用已留存的健康版本回退应用，不恢复或降级数据库 |

先运行 `verify`。配置部署凭据后依次执行 `preflight` 和 `smoke`。演练镜像仅提供临时健康响应，沿用仓库的 Compose 模板。应用模板尚未落地时，演练从[定稿第 6.3 节](hongguo-web-development-plan.md)读取示例。演练结果不计入 Phase 0 试播或应用验收。

## 一次性授权

目标为标准 Linux amd64 Docker 主机，需有 Python 3、Docker Engine 和 Docker Compose 插件。部署账户需能执行非交互命令并使用 Docker。Docker 权限可影响整台主机，请限制能修改 `main` 和运行部署工作流的人员，建议为部署环境配置人工审批。

- 仓库已有 `HG_SSH_TARGET` 和 `HG_SSH_HOST_KEY` 时复用它们。目标格式为 `用户@主机:端口`，主机密钥为从可信渠道核对的 Ed25519 公钥。部署用户不同时，在部署环境内用同名 Secret 单独指定目标，保留原只读检查配置。
- 使用**已经在该主机获准部署**的独立 Ed25519 密钥。原 `HG_SSH_PRIVATE_KEY` 只能执行固定查询，不能复用。不要上传日常登录私钥、云端工作区私钥或服务器密码。没有可用授权时停在 `verify`，由管理员先提供合规的部署入口，不得手改 VPS 文件。
- 在可信电脑的仓库根目录执行下列命令。先用 `gh auth status` 核实账号和仓库管理员权限。脚本创建或核对仅限 `main` 分支的 GitHub Environment `hongguo-vps`，用 GitHub CLI 加密保存部署密钥。它不会连接 VPS、扩大分支范围或覆盖已有密钥。

```sh
bash ops/configure-vps.sh "$HOME/.ssh/hongguo_deploy"
```

也可在 GitHub 的 **Settings → Environments → hongguo-vps** 中操作。将 Deployment branches and tags 限制为唯一的 **Branch main**，在该环境的 Secrets 中添加 `HG_DEPLOY_PRIVATE_KEY`，禁止放在仓库级。请在首次使用 VPS 操作前配置好环境，以免 GitHub 自动创建未限制分支的环境。若环境已自动创建，先在设置中完成分支限制。

## 发布与恢复

1. 本流程面向测试 VPS 的单服务默认配置。正式部署需要已评审的 `docker/Dockerfile`、`docker/docker-compose.yml`、`.dockerignore`、`pnpm-lock.yaml` 和应用源码。缺少必要文件时在连接 VPS 前退出。仅使用同一 Compose 模板，交付时将构建段替换为不可变镜像 ID，默认回环入口、无 GPU。不会上传源码目录、工作区配置或应用密钥。
2. 发布目录为部署账户的 `~/hongguo-vps`，数据目录为其中的 `data`。首次部署在普通非映射 Docker 上可用 `prepare-data` 以 UID 0 或 1000 准备归 UID 1000 所有的新目录。已有目录不会自动改属主。首次无可回退版本。升级前确认可用备份、迁移与恢复方案及磁盘余量。
3. 在 `preflight` 核对发布记录。通过 `deploy` 后，核对运行链接、工作流 SHA、镜像 ID、容器版本、`GET /api/health` 及相关功能。运行摘要只输出限定字段。保留健康版本的镜像和发布记录，不自动清理历史版本。相同 SHA 对应不同产物时停止，重新评审后发布新的提交。
4. `before` 和 `before_recovery` 为切换前的记录。`current` 为最近通过健康检查的版本，`pending` 表示存在未验证的切换，此时实际运行版本可能不同。`recovery` 为可选回退目标，横线表示无记录。失败时读取 `step` 定位预检、数据目录、传输、版本、配置、启动或健康检查环节，保留脱敏证据并回到云端修复。
5. 仅在兼容性和备份均已确认后使用 `rollback`。旧版不兼容、镜像缺失或需恢复快照时停止，按 `DB-03` 另行评审恢复流程，经 Actions 停写、保留当前库、独立验证匹配快照及恢复时间点后执行。禁止混用旧 WAL。回退后复验健康状态、历史、偏好、收藏和追更。

本工作流不执行数据库快照恢复，不绕过访问控制，不支持手动在 VPS 上补文件。主机指纹不匹配时先通过可信渠道核实身份，不要关闭校验。
