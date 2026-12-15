#!/usr/bin/env bash
# 仅供 deploy.yml 调用。运行器构建镜像，VPS 只接收固定产物。
set -euo pipefail
umask 077
fail() { echo "::error::$1" >&2; exit 1; }
op=${OPERATION:-verify}
rev=${REVISION:-}
case "$1" in
  validate)
    [[ $GITHUB_REF == refs/heads/main && $GITHUB_REPOSITORY == bitwaters/hongguo ]] || fail '仅允许目标仓库 main。'
    [[ $(git rev-parse HEAD) == "$GITHUB_SHA" ]] || fail '检出版本不一致。'
    case "$op" in
      deploy)
        [[ $rev =~ ^[a-f0-9]{40}$ && $rev == "$GITHUB_SHA" ]] || fail '请填写已评审的本次 main 完整 SHA。'
        for file in docker/Dockerfile docker/docker-compose.yml .dockerignore pnpm-lock.yaml; do
          [[ -f $file ]] || fail "缺少 $file，正式部署未就绪。可先执行 verify 或 smoke。"
        done ;;
      rollback)
        [[ $rev =~ ^[a-f0-9]{40}$ && ${COMPATIBLE:-} == true ]] || fail '回滚需要健康版本完整 SHA、兼容性及备份确认。' ;;
      verify|preflight|prepare-data|smoke)
        [[ -z $rev ]] || fail '此操作无需版本参数。' ;;
      *) fail '未知操作。' ;;
    esac
    ;;
  package|verify)
    tmp=${RUNNER_TEMP:?}/hongguo-delivery
    mkdir -m 700 "$tmp"
    if [[ $op == deploy ]]; then
      docker build --platform linux/amd64 --label "org.opencontainers.image.revision=$rev" \
        --iidfile "$tmp/id" -f docker/Dockerfile .
    else
      # 演练只使用固定镜像和定稿中的模板，不构建应用。
      image=busybox@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028
      docker pull --platform linux/amd64 "$image"
      docker image inspect --format '{{.Id}}' "$image" > "$tmp/id"
    fi
    docker image save "$(cat "$tmp/id")" | gzip -1 > "$tmp/image.gz"
    python3 ops/delivery.py package "$tmp" "$op"
    if [[ $1 == verify ]]; then
      cat "$tmp/manifest" "$tmp/image.gz" | python3 ops/delivery.py verify
    fi
    ;;
  remote)
    tmp=${RUNNER_TEMP:?}/hongguo-delivery
    [[ ${GITHUB_ACTIONS:-} == true ]] || fail '仅限 GitHub Actions。'
    [[ -n ${DEPLOY_KEY:-} ]] || fail '尚未配置 hongguo-vps 环境的 HG_DEPLOY_PRIVATE_KEY。只读检查密钥不能部署。'
    [[ $SSH_TARGET =~ ^([a-zA-Z_][a-zA-Z0-9_-]*)@([a-zA-Z0-9][a-zA-Z0-9.-]*):([1-9][0-9]{0,4})$ ]] || fail '目标配置无效。'
    user=${BASH_REMATCH[1]} host=${BASH_REMATCH[2]} port=${BASH_REMATCH[3]}
    (( port <= 65535 )) || fail '端口无效。'
    [[ $SSH_HOST_KEY =~ ^ssh-ed25519[[:blank:]]+([a-zA-Z0-9+/=]+)([[:blank:]][^[:cntrl:]]*)?$ ]] || fail '主机公钥格式无效。'
    pub=${BASH_REMATCH[1]}
    keydir=$(mktemp -d)
    trap 'rm -rf -- "$keydir"' EXIT
    printf 'hg-vps ssh-ed25519 %s\n' "$pub" > "$keydir/hosts"
    printf '%s\n' "$DEPLOY_KEY" | tr -d '\r' > "$keydir/key"
    unset DEPLOY_KEY SSH_HOST_KEY SSH_TARGET
    ssh-keygen -y -P '' -f "$keydir/key" >/dev/null 2>&1 || fail '部署私钥无法读取。'
    # SSH 命令固定，所有输入均通过标准输入传递，不拼接用户命令。
    bytes=$(wc -c < ops/delivery.py)
    {
      cat ops/delivery.py
      printf '%s\n%s\n%s\n' "$op" "$rev" "$COMPATIBLE"
      if [[ $op == deploy || $op == smoke ]]; then cat "$tmp/manifest" "$tmp/image.gz"; fi
    } | timeout 20m ssh -F /dev/null -T -p "$port" -l "$user" -i "$keydir/key" \
      -o BatchMode=yes -o PreferredAuthentications=publickey -o IdentitiesOnly=yes \
      -o IdentityAgent=none -o ForwardAgent=no -o ClearAllForwardings=yes \
      -o ConnectTimeout=15 -o ServerAliveInterval=20 -o ServerAliveCountMax=3 \
      -o StrictHostKeyChecking=yes -o HostKeyAlias=hg-vps -o UpdateHostKeys=no \
      -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$keydir/hosts" \
      "$host" "python3 -c 'import sys; exec(sys.stdin.buffer.read($bytes))' receive" \
      > "$keydir/report" 2> "$keydir/errors" || {
        grep -qi 'host key verification failed' "$keydir/errors" && fail '主机身份校验失败。'
        grep -qi 'permission denied' "$keydir/errors" && fail '部署密钥未获授权。'
        python3 ops/delivery.py report "$keydir/report" "$op" || true
        fail '远端执行失败，请检查用户权限、Python 3、Docker 和上次发布状态。'
      }
    python3 ops/delivery.py report "$keydir/report" "$op"
    ;;
  *) fail '未知步骤。' ;;
esac
