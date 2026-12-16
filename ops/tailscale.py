"""云端入口。以 Tailscale SSH 传递已核对版本的部署程序，由 VPS 自行拉取源码。"""
import argparse
import array
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REMOTE = 'https://github.com/bitwaters/hongguo.git'
SHA = r'[0-9a-f]{40}'


def cloud_socket(host):
    """把云端托管 Tailscale CONNECT 连接交给 OpenSSH，不开本地监听端口。"""
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]*', host):
        sys.exit('无效的设备名')
    with socket.create_connection(('proxy', 8088), timeout=15) as sock:
        sock.sendall(f'CONNECT {host}:22 HTTP/1.1\r\nHost: {host}:22\r\n\r\n'.encode('ascii'))
        # 不预读响应头之后的 SSH 握手字节。
        header = bytearray()
        while len(header) < 16384 and not header.endswith(b'\r\n\r\n'):
            chunk = sock.recv(1)
            if not chunk:
                sys.exit('Tailscale 代理已断开')
            header.extend(chunk)
        if not header.endswith(b'\r\n\r\n') or header.split(None, 2)[1:2] != [b'200']:
            sys.exit('Tailscale 代理未建立连接')
        sock.setblocking(True)
        with socket.socket(fileno=1) as channel:
            channel.sendmsg([b' '], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [sock.fileno()]))])


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def connect(target, cloud):
    if not re.fullmatch(r'[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*', target):
        sys.exit('请指定 HG_SSH_TARGET，例如 user@device')
    helper = shlex.join([sys.executable, '-I', '-B', str(Path(__file__).resolve())])
    options = ['BatchMode=yes', 'StrictHostKeyChecking=yes', 'UpdateHostKeys=no',
               'ForwardAgent=no', 'ClearAllForwardings=yes', 'PreferredAuthentications=none',
               'ConnectTimeout=20', 'ServerAliveInterval=20', 'ServerAliveCountMax=3']
    if cloud:
        options += ['ProxyUseFdpass=yes', 'ProxyCommand=' + helper + ' proxy %h']
    if os.environ.get('HG_SSH_FINGERPRINT'):
        options += ['GlobalKnownHostsFile=/dev/null', 'UserKnownHostsFile=/dev/null',
                    'HostKeyAlgorithms=ssh-ed25519',
                    'KnownHostsCommand=' + helper + ' key %H %t %K %f']
    return ['ssh', '-F', '/dev/null', '-T', '-p', '22', *['-o' + o for o in options], target]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['preflight', 'sync', 'prepare-data', 'deploy', 'rollback'])
    parser.add_argument('revision', nargs='?', help='已评审的完整 SHA，回滚时为可恢复版本')
    parser.add_argument('--compatible', action='store_true', help='已核对数据结构兼容性及备份')
    parser.add_argument('--cloud', action='store_true', help='使用 Codex 云端托管 Tailscale 代理')
    args = parser.parse_args()
    op = args.operation
    if (op == 'rollback') != args.compatible:
        parser.error('仅回滚时需明确指定 --compatible')
    if op != 'preflight' and not re.fullmatch(SHA, args.revision or ''):
        parser.error('操作需要完整的 40 位小写提交 SHA')
    head = git('rev-parse', 'HEAD')
    rev = args.revision or head
    if op not in ('rollback', 'preflight') and (head != rev or git('status', '--porcelain', '-uno')):
        sys.exit('云端版本不符或已跟踪文件存在改动')
    if op == 'preflight' and rev != head:
        sys.exit('预检只能针对云端当前提交')
    if op != 'rollback' and git('ls-remote', '--exit-code', REMOTE, 'refs/heads/main').split()[0] != head:
        sys.exit('云端 HEAD 与 GitHub main 不一致')
    if op == 'deploy':
        for name in ('docker/Dockerfile', 'docker/docker-compose.yml', '.dockerignore', 'pnpm-lock.yaml'):
            if not git('ls-tree', head, '--', name).startswith('100644 blob '):
                sys.exit('尚未具备部署条件，缺少 ' + name)
    program = subprocess.check_output(['git', 'show', 'HEAD:ops/delivery.py'], cwd=ROOT)
    cmd = connect(os.environ.get('HG_SSH_TARGET', ''), args.cloud)
    cmd += ['python3', '-I', '-B', '-', op, rev]
    if args.compatible:
        cmd.append('--compatible')
    proc = subprocess.run(cmd, input=program, stdout=subprocess.PIPE)
    if proc.returncode or not proc.stdout:
        sys.exit('SSH 或远端操作失败。' + proc.stdout.decode(errors='replace')[:500])
    report = json.loads(proc.stdout)
    if report.get('operation') != op or report.get('step') != 'success':
        sys.exit('远端回执不匹配')
    if op in ('sync', 'deploy') and report.get('checkout') != rev:
        sys.exit('拉取版本不匹配')
    if op in ('deploy', 'rollback') and (report.get('current') != rev or report.get('pending') != '-'):
        sys.exit('运行版本未验证')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    if sys.argv[1:2] == ['proxy']:
        cloud_socket(sys.argv[2])
    elif sys.argv[1:2] == ['key']:
        host, kind, public, actual = sys.argv[2:]
        if kind == 'ssh-ed25519' and actual == os.environ.get('HG_SSH_FINGERPRINT'):
            print(host, kind, public)
    else:
        main()
