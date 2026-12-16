"""在 AMD64 Linux 的隔离容器中复现 P0，标准输出只含结构化结果。"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import tarfile
import tempfile
import time
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parent
REF = 'cac5dbc0e1150c0f93e309d8de68bb483f50f499'
NODE = {
    'amd64': 'node@sha256:7d44e1134e45410e9d513b5b0ca605e0d5b2140eee40fcf77e85f3dded87e4ce',
    'arm64': 'node@sha256:f4e1c2b3f87c1fb0b5f1799f6b59dab1a847c6ad300d9476b2ccf2b7ae3b4313',
}
BINFMT = 'tonistiigi/binfmt@sha256:8db0f28060565399642110b798c6c35efcac7c5b3b48c56d36503d3b4d8f93c8'
SIGNER = 'beilunyang/openhongguo-signer@sha256:d5f5feb0bbcf865b889e974d078734b74a070f8fb9fe11e120432bf16f4a5cdc'
ISOLATION = ['--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges',
             '--memory=1g', '--cpus=1', '--pids-limit=128', '--log-driver=none', '--label=hongguo.phase=0']


def checked(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('校验值不符，停止运行')
    return data


def download(url, digest):
    data = subprocess.check_output(['curl', '-qfsS', '--max-time', '60', '--max-filesize',
                                    '5000000', '--proto', '=https', url])
    return checked(data, digest)


def docker(*args, data=None, env=None):
    p = subprocess.run(['docker', *args], input=data, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=180, env=env)
    if p.returncode:
        # 不转发第三方程序错误原文、容器日志或命令行。
        raise RuntimeError(f'Docker {args[0]} 退出码 {p.returncode}')
    return p.stdout.decode().strip()


@contextmanager
def isolated(*args, env=None, share_with=None):
    # 联调时只共享本轮断网容器的回环接口。
    network = 'none'
    if share_with:
        mode = docker('inspect', '-f', '{{.HostConfig.NetworkMode}}', share_with)
        if mode != 'none':
            raise RuntimeError('拒绝共享有外网的网络命名空间')
        network = f'container:{share_with}'
    cid = docker('run', '-d', '--rm', '--network=' + network, *ISOLATION, *args, env=env)
    try:
        yield cid
    finally:
        if docker('ps', '-q', '--filter', f'id={cid}'):
            docker('stop', '-t', '2', cid)


def emulator(path):
    # 只提取一个静态可执行文件，不启动 binfmt 镜像，不注册宿主机解释器。
    cid = docker('create', '--network=none', BINFMT)
    try:
        docker('cp', cid + ':/usr/bin/qemu-aarch64', str(path))
        checked(path.read_bytes(), '2e7048528fd82ba498aa8cdc5e4de5035b18465f4cf5aad1255d33ca2e2c309b')
    finally:
        docker('container', 'rm', cid)


def sdk(arch, integration=False):
    package = download('https://registry.npmjs.org/openhongguo/-/openhongguo-0.4.1.tgz',
                       '3575c6fea8d70455c007d289a6b2527266efa61cae34f5a1e9bf8bb90017fd74')
    archive = download('https://codeload.github.com/beilunyang/openhongguo/tar.gz/' + REF,
                       '8d0499b1a707e81dc87f612eb1fd339811042231ca5a6c4751bc99ad5dd7ec22')
    fixtures = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as source:
        for member in source:
            path = Path(member.name)
            if member.isfile() and path.parent.name == 'protocol' and path.suffix == '.json':
                fixtures[path.stem] = json.load(source.extractfile(member))
    with tempfile.TemporaryDirectory(prefix='p0-') as temporary:
        mounts, prefix = [], []
        if arch == 'arm64':
            path = Path(temporary, 'qemu-aarch64')
            emulator(path)
            mounts = ['-v', f'{path}:/qemu:ro']
            prefix = ['/qemu']
        # tonistiigi 版本需要显式传入来宾 argv[0]。
        def command(program, *args):
            return [*prefix, *([program] * (2 if prefix else 1)), *args]

        node = command('/usr/local/bin/node', '--max-old-space-size=256')
        sleep = command('/bin/sleep', '300')
        with isolated('--platform=linux/' + arch, '--user=1000:1000', '--workdir=/data',
                      '--tmpfs=/data:rw,noexec,nosuid,nodev,uid=1000,gid=1000,mode=0700,size=128m',
                      *mounts, '--entrypoint', sleep[0], NODE[arch], *sleep[1:]) as cid:
            def invoke(*args, data=None):
                return docker('exec', '-i', cid, *node, *args, data=data)

            for name, data in [('sdk.tgz', package), ('fixtures.json', json.dumps(fixtures).encode())]:
                invoke('-e', 'require("node:fs").writeFileSync(process.argv[1],require("node:fs").readFileSync(0))',
                       name, data=data)
            npm = '/usr/local/lib/node_modules/npm/bin/npm-cli.js'
            invoke(npm, 'install', '--cache=/data/.npm', '--offline', '--ignore-scripts',
                   '--no-audit', '--no-fund', '--no-save', './sdk.tgz')
            result = {'image': NODE[arch], 'emulated': bool(prefix), 'sdk': '0.4.1',
                      'npm': invoke(npm, '--version'), 'liveRequests': 0}
            if integration:
                with ready_signer(share_with=cid) as (_, env):
                    output = docker('exec', '-i', '-e', 'SIGNER_TOKEN', cid, *node,
                                    '--input-type=module', '-', arch,
                                    data=(ROOT / 'integration.mjs').read_bytes(), env=env)
                result['http'] = json.loads(output)
                result['signer'] = SIGNER
                return result
            for stage in ['first', 'restart']:
                result[stage] = json.loads(invoke('--input-type=module', '-', stage, arch,
                                                  data=(ROOT / 'sdk.mjs').read_bytes()))
            # 用独立进程注入 Wasm 编译失败，验证内置模式无法初始化时没有外部调用。
            invoke('--input-type=module', '-', data=b'''
                import assert from 'node:assert/strict';
                import { createClient } from 'openhongguo';
                let calls = 0;
                const original = WebAssembly.instantiate;
                WebAssembly.instantiate = async (bytes, imports) => {
                    if (imports?.gojs) throw Error('fixture');
                    return original(bytes, imports);
                };
                await assert.rejects(createClient({transport: () => calls++}), /fixture/);
                assert.equal(calls, 0);
            ''')
            result['wasmFailureInjected'] = 'initializationRejected'
            return result


@contextmanager
def ready_signer(share_with=None):
    env = dict(os.environ, SIGNER_TOKEN=secrets.token_hex(32))
    with isolated('--platform=linux/amd64', '--tmpfs=/tmp:rw,exec,nosuid,nodev,size=160m',
                  '-e', 'SIGNER_TOKEN', SIGNER, env=env, share_with=share_with) as cid:
        probe = r"""
        exec 3<>/dev/tcp/127.0.0.1/19830 || exit 2
        if [ "$1" = ready ]; then
            printf 'GET /ready HTTP/1.0\r\n\r\n' >&3
            grep -q '"ready":true' <&3
        else
            printf 'POST /feature-hash HTTP/1.0\r\nContent-Length: 2\r\n' >&3
            if [ "$1" = auth ]; then printf 'X-Signer-Token: %s\r\n' "$SIGNER_TOKEN" >&3; fi
            printf '\r\n{}' >&3
            read -r proto status rest <&3 && printf '%s' "$status"
        fi
        """
        def request(kind):
            return docker('exec', cid, 'bash', '-c', probe, 'probe', kind)

        for _ in range(60):
            try:
                request('ready')
                break
            except RuntimeError:
                if not docker('ps', '-q', '--filter', f'id={cid}'):
                    raise RuntimeError('外置容器提前退出') from None
                time.sleep(1)
        else:
            raise RuntimeError('外置就绪超时')
        yield request, env


def signer():
    with ready_signer() as (request, _):
        missing, authenticated = request('missing'), request('auth')
        if missing != '401' or authenticated != '400':
            raise RuntimeError('空请求鉴权状态不符合预期')
        return {'image': SIGNER, 'arch': 'amd64', 'port': 19830, 'ready': True,
                'missingAuth': int(missing), 'authenticatedEmpty': int(authenticated)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=[*NODE, 'signer'])
    parser.add_argument('--integration', action='store_true', help='联调 SDK 默认 HTTP 客户端与外置服务')
    args = parser.parse_args()
    if args.integration and args.case == 'signer':
        parser.error('--integration 需要指定 Node 架构')
    print(json.dumps(signer() if args.case == 'signer' else sdk(args.case, args.integration)))
