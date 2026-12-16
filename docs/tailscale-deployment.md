# 通过 Tailscale SSH 发布红果网页版

云端完成验证和评审后，将目标提交推送到 [bitwaters/hongguo](https://github.com/bitwaters/hongguo) 的 `main`。云端通过 Tailscale SSH 发起操作，VPS 从 GitHub 直接拉取源码，在 `/www/wwwroot/hongguoweb` 构建和部署。推送不会自动发布，也无需在 GitHub 上保存部署密钥。

## 连接与版本核对

在云端仓库根目录执行。云端与 VPS 需要 Python 3.10+ 和 Git，VPS 还需要 Docker Engine 与 Compose 插件。部署账户需要 Docker 权限。使用受信任的 Tailscale 设备名或地址和允许的登录用户，端口固定为 22。若 Tailscale 要求额外验证，由本人核对并完成。

- 使用环境变量 `HG_SSH_TARGET` 指定 `用户@设备名`。在受信任的终端核对 ED25519 主机指纹后，设置 `HG_SSH_FINGERPRINT` 为完整的 `SHA256:…` 值。未设置指纹时使用 OpenSSH 已信任的主机记录。身份不符时停止。
- Codex 托管 Tailscale 代理使用 `--cloud`，须在可访问该代理的执行环境中运行。已直接接入同一 tailnet 的终端省略此选项。不使用普通 SSH 密码、部署私钥或代理转发。
- 下面的操作按需分别执行。用已经评审的完整提交号设置 `REV`。云端脚本从本地已提交的版本读取发布程序，经 SSH 标准输入运行。应用源码由 VPS 使用 Git HTTPS 拉取，当前仓库为公开仓库。

```sh
git rev-parse HEAD
git ls-remote origin refs/heads/main
python3 -B ops/tailscale.py --cloud preflight
```

预检不修改项目目录。核对 `main`、已拉取版本 `checkout`、最近通过健康检查的版本 `current`、未通过验证的版本 `pending` 和可恢复版本 `recovery`。空值 `-` 表示没有相应记录。发布记录不能替代实时健康检查。

## 拉取和部署

| 目的 | 云端命令 | VPS 的变化 |
|---|---|---|
| 仅拉取 | `python3 -B ops/tailscale.py --cloud sync "$REV"` | 初始化空目录或快进到指定提交，不操作容器 |
| 首次准备数据 | `python3 -B ops/tailscale.py --cloud prepare-data "$REV"` | 同步后单独执行，只新建空的 `.runtime/data`，已有数据或发布记录时拒绝执行 |
| 正式发布 | `python3 -B ops/tailscale.py --cloud deploy "$REV"` | 同步目标版本，在 VPS 构建或复用已保存的镜像，切换服务并检查健康 |
| 回退应用 | `python3 -B ops/tailscale.py --cloud rollback "$RECOVERY" --compatible` | 使用预检返回的健康版本和本机已有镜像，保留工作区与数据库 |

首次拉取使用已存在的空目录。Git 以目录所有者身份执行，不修改全局信任设置。远端、分支、版本或工作区状态不符时，停止并检查原因，不覆盖已有文件。运行数据和发布记录位于项目根目录下的 `.runtime/` 中，不得在 Git 中跟踪此目录。站点入口仅反代应用服务，不得将仓库根目录作为静态站点公开。

首次正式部署前先执行仅拉取和准备数据。正式发布需要应用源码、`docker/Dockerfile`、`docker/docker-compose.yml`、`.dockerignore` 和 `pnpm-lock.yaml`。程序仅从指定提交生成 Docker 构建上下文。默认使用单服务、回环地址、UID 1000 和只读容器根文件系统。数据目录需支持 UID 1000 和 SQLite 文件锁。宿主机如使用用户映射，先核实实际权限。

发布时记录镜像 ID 和提交 SHA，核对容器身份、绑定地址、运行用户及 `GET /api/health`。只有检查通过才更新 `current`。另行核对外部访问入口与业务功能。遇到异常保留输出中的步骤和版本，回到云端修复，避免在 VPS 就地改代码。

## 回滚与验证

部署前按 [DB-02 与 DB-03](hongguo-web-development-plan.md) 核对数据快照及恢复条件。仅在确认已备份且旧版兼容当前数据结构后使用 `--compatible`。回滚不重置 Git 工作区，不降级数据库。若没有恢复版本或镜像，保留现场，按故障情况评估修复方案。回滚后复核镜像、接口、历史记录与收藏。

云端可运行 `python3 -B ops/test_delivery.py` 做临时 Git 仓库测试，运行 `python3 -B ops/delivery.py verify` 用固定的测试镜像和随机回环端口演练切换与回滚。两项均不连接 VPS。演练可保留 Docker 镜像缓存，结果不计入正式应用验收。
