#!/usr/bin/env bash
# 在管理员的可信电脑上运行，仅配置 GitHub。不会连接 VPS。
set -euo pipefail
repo=bitwaters/hongguo
environment=hongguo-vps
api="repos/$repo/environments"
target="$api/$environment"
fail() { echo "$1" >&2; exit 1; }

[[ $# == 1 && -f $1 ]] || fail '请提供已获 VPS 授权的部署专用 Ed25519 私钥文件路径。'
[[ -z ${GITHUB_ACTIONS:-} ]] || fail '请在已登录 GitHub CLI 的可信电脑上操作。'
export GH_HOST=github.com
[[ $(ssh-keygen -y -P '' -f "$1") == 'ssh-ed25519 '* ]] || fail '需要独立的无口令 Ed25519 部署密钥。'
[[ $(gh api "repos/$repo" --jq .permissions.admin) == true ]] || fail '需要仓库管理员权限。'
names=$(gh api --paginate "$api" --jq '.environments[].name')
if ! grep -Fxiq "$environment" <<< "$names"; then
  gh api --method PUT "$target" --silent --input - <<'JSON'
{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}
JSON
fi
[[ $(gh api "$target" --jq '.deployment_branch_policy.custom_branch_policies') == true ]] ||
  fail '环境已存在且未限制分支。请先在 GitHub 将其限制为仅 main 分支。'
policy="$target/deployment-branch-policies"
rules=$(gh api --paginate "$policy" --jq '.branch_policies[] | [.type, .name] | join(":")')
if [[ -z $rules ]]; then
  gh api --method POST "$policy" --silent -f type=branch -f name=main
  rules=$(gh api --paginate "$policy" --jq '.branch_policies[] | [.type, .name] | join(":")')
fi
[[ $rules == branch:main ]] || fail '环境必须仅允许 main 分支。现有规则及密钥未覆盖。'
keys=$(gh api --paginate "$target/secrets" --jq '.secrets[].name')
if grep -Fxq HG_DEPLOY_PRIVATE_KEY <<< "$keys"; then
  fail '部署密钥已存在，不自动覆盖。请直接执行 preflight。'
fi
gh secret set HG_DEPLOY_PRIVATE_KEY --repo "$repo" --env "$environment" < "$1"
echo '已保存到仅限 main 的 GitHub Environment。请在部署工作流先运行 preflight。'
