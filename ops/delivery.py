"""Actions 交付与回滚。远端只依赖 Python 标准库、Docker 和 Compose。"""
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

SERVICE = 'hongguo-web'
BASE = Path.home() / 'hongguo-vps'
SHA = r'[0-9a-f]{40}'
IMAGE = r'sha256:[0-9a-f]{64}'
STREAM = sys.stdin.buffer
OPS = ('preflight', 'prepare-data', 'smoke', 'deploy', 'rollback')
status = {}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, **kwargs).stdout.decode().strip()


def checksum(file):
    h = hashlib.sha256()
    for chunk in iter(lambda: file.read(1024 * 1024), b''):
        h.update(chunk)
    return h.hexdigest()


def package(folder, op):
    # 保留模板内的变量，路径在目标主机解析。演练直接使用定稿示例。
    template = Path('docker/docker-compose.yml')
    if op != 'deploy' and not template.exists():
        plan = Path('docs/hongguo-web-development-plan.md').read_text()
        block = plan.split('### 6.3 ', 1)[1].split('```yaml\n', 1)[1].split('\n```', 1)[0]
        template = folder / 'fixture.yml'
        template.write_text(block)
    raw = run('docker', 'compose', '-p', 'hg-check', '-f', template, 'config',
              '--no-interpolate', '--no-normalize', '--no-path-resolution', '--format', 'json')
    app = json.loads(raw)
    require(list(app['services']) == [SERVICE], 'scope')
    svc = app['services'][SERVICE]
    svc.pop('build', None)
    image = (folder / 'id').read_text().strip()
    require(re.fullmatch(IMAGE, image), 'image')
    svc['image'] = image
    if op != 'deploy':
        svc.update(ports=['127.0.0.1::3000'], restart='no', user='1000:1000', stop_grace_period='1s',
                   command=['sh', '-ec', 'mkdir -p /tmp/www/api; echo ok >/tmp/www/api/health; '
                            'exec httpd -f -p 3000 -h /tmp/www'])
    with (folder / 'image.gz').open('rb') as file:
        manifest = dict(compose=app, image=image, checksum=checksum(file), length=file.tell())
    (folder / 'manifest').write_text(json.dumps(manifest) + '\n')


def read_image():
    status['step'] = 'transfer'
    manifest = json.loads(STREAM.readline(1024 * 1024))
    require(re.fullmatch(IMAGE, manifest['image']), 'image')
    require(manifest['length'] > 0, 'size')
    with tempfile.TemporaryFile() as file:
        while file.tell() < manifest['length']:
            part = STREAM.read(min(1024 * 1024, manifest['length'] - file.tell()))
            require(part, 'partial')
            file.write(part)
        file.seek(0)
        require(checksum(file) == manifest['checksum'], 'checksum')
        file.seek(0)
        subprocess.run(['docker', 'image', 'load', '--quiet'], stdin=file,
                       stdout=subprocess.DEVNULL, check=True)
    return manifest


def atomic(path, obj):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as file:
        json.dump(obj, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(file.name, path)


def state(root):
    file = root / 'state.json'
    data = json.loads(file.read_text()) if file.is_file() else {}
    require(set(data) <= {'current', 'previous', 'pending'}, 'state')
    for key in ('current', 'previous', 'pending'):
        require(re.fullmatch(SHA, data.get(key, '0' * 40)), 'state')
    return data


def show(data):
    # pending 表示切换已经开始，但新版本尚未通过健康检查。
    status.update(current=data.get('current', '-'), pending=data.get('pending', '-'),
                  recovery=data.get('current' if data.get('pending') else 'previous', '-'))
    status.setdefault('before', status['current'])
    status.setdefault('before_recovery', status['recovery'])


def dc(root, project, release, *args):
    return run('docker', 'compose', '--project-directory', root, '--env-file', '/dev/null',
               '-p', project, '-f', release, *args)


def health(root, project, release, revision, image, timeout=60):
    status['step'] = 'health'
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        cid = dc(root, project, release, 'ps', '-q', SERVICE)
        if cid:
            obj = json.loads(run('docker', 'inspect', cid))[0]
            require(obj['Image'] == image and obj['Config']['Labels']['hg.revision'] == revision, 'identity')
            ports = obj['NetworkSettings']['Ports'].get('3000/tcp')
            if ports:
                require(len(ports) == 1 and ports[0]['HostIp'] == '127.0.0.1', 'binding')
                conn = http.client.HTTPConnection('127.0.0.1', int(ports[0]['HostPort']), timeout=3)
                try:
                    conn.request('GET', '/api/health')
                    result = conn.getresponse()
                    if result.status == 200 and result.getheader('Set-Cookie') is None:
                        require(run('docker', 'exec', cid, 'id', '-u') == '1000', 'uid')
                        return
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    conn.close()
        time.sleep(1)
    raise RuntimeError('health')


def switch(root, project, revision, manifest=None):
    status['step'] = 'release'
    require(re.fullmatch(SHA, revision), 'revision')
    info = state(root)
    show(info)
    release = root / (revision + '.json')
    if manifest is None:
        require(status['recovery'] == revision, 'unknown rollback')
        app = json.loads(release.read_text())
    else:
        app = manifest['compose']
        require(list(app['services']) == [SERVICE], 'scope')
        svc = app['services'][SERVICE]
        require('build' not in svc and svc['image'] == manifest['image'], 'artifact')
        svc.setdefault('labels', {})['hg.revision'] = revision
        if release.exists():
            require(json.loads(release.read_text()) == app, 'immutable')
        else:
            atomic(release, app)

    # 只接管本流程管理的 Compose 项目，阻止误覆盖同名实例。
    existing = run('docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=' + project)
    for cid in existing.splitlines():
        labels = json.loads(run('docker', 'inspect', cid))[0]['Config']['Labels']
        require(labels.get('hg.revision') in {v for v in info.values() if v}
                and labels.get('com.docker.compose.project.working_dir') == str(root), 'foreign')

    status['step'] = 'config'
    cfg = json.loads(dc(root, project, release, 'config', '--format', 'json'))['services'][SERVICE]
    image = cfg['image']
    require(re.fullmatch(IMAGE, image), 'image')
    actual = json.loads(run('docker', 'image', 'inspect', image))[0]
    require(actual['Id'] == image and actual['Architecture'] == 'amd64', 'platform')
    if project == SERVICE:
        require(actual['Config']['Labels']['org.opencontainers.image.revision'] == revision, 'revision')
        require(actual['Config']['User'].split(':')[0] not in ('', 'root', '0'), 'user')
    mounts = cfg['volumes']
    require(len(mounts) == 1 and mounts[0]['type'] == 'bind'
            and mounts[0]['source'] == str(root / 'data') and mounts[0]['target'] == '/data'
            and not mounts[0].get('bind', {}).get('create_host_path', False), 'volume')
    require(len(cfg['ports']) == 1 and cfg['ports'][0].get('host_ip') == '127.0.0.1'
            and cfg['ports'][0]['target'] == 3000, 'port')
    require(cfg.get('user', '1000').split(':')[0] not in ('root', '0'), 'user')
    require(cfg['read_only'] and 'ALL' in cfg['cap_drop'] and not cfg.get('privileged')
            and 'no-new-privileges:true' in cfg['security_opt'], 'sandbox')
    # 失败时保留上一个健康版本和待验证版本，禁止自动回退数据库。
    status.update(step='start', image=image)
    info['pending'] = revision
    atomic(root / 'state.json', info)
    show(info)
    dc(root, project, release, 'up', '-d', '--no-build', '--pull', 'never')
    health(root, project, release, revision, image)
    if info.get('current') and info['current'] != revision:
        info['previous'] = info['current']
    info['current'] = revision
    del info['pending']
    atomic(root / 'state.json', info)
    show(info)


def exercise():
    manifest = read_image()
    project = 'hg-check-' + secrets.token_hex(6)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / 'data').mkdir()
        one, two = '1' * 40, '2' * 40
        first = root / (one + '.json')
        try:
            switch(root, project, one, manifest)
            switch(root, project, two, manifest)
            require(status['recovery'] == one, 'previous')
            switch(root, project, one)
            require(status['current'] == one and status['recovery'] == two, 'restore')
        finally:
            if first.exists():
                dc(root, project, first, 'down', '--timeout', '5')
    # 临时项目中的模拟版本绝不计为应用发布。
    status.clear()


def receive():
    op, revision, compatible = [STREAM.readline(128).decode().strip() for _ in range(3)]
    require(op in OPS, 'operation')
    status.update(operation=op, step='preflight')
    if op in ('deploy', 'rollback'):
        require(re.fullmatch(SHA, revision), 'revision')
        if op == 'rollback':
            require(compatible == 'true', 'compatibility')
    else:
        require(not revision, 'revision')
    require(run('docker', 'info', '--format', '{{.Architecture}}') in ('amd64', 'x86_64'), 'architecture')
    run('docker', 'compose', 'version')
    if op == 'smoke':
        exercise()
        return op
    require(not BASE.is_symlink(), 'base')
    data = BASE / 'data'
    require(not data.is_symlink(), 'data')
    status['data'] = 'present' if data.is_dir() else 'missing'
    if op == 'preflight':
        show(state(BASE))
        return op
    if op == 'prepare-data':
        require(os.getuid() in (0, 1000), 'uid')
        BASE.mkdir(mode=0o700, exist_ok=True)
    require(BASE.is_dir() and BASE.stat().st_uid == os.getuid(), 'base')
    with (BASE / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status['step'] = 'data'
        if op == 'prepare-data':
            require(not (BASE / 'state.json').exists() and not data.exists(), 'existing')
            data.mkdir(mode=0o700)
            if os.getuid() == 0:
                os.chown(data, 1000, 1000)
            status['data'] = 'created'
            return op
        require(data.is_dir() and data.stat().st_uid == 1000, 'data')
        show(state(BASE))
        if op == 'rollback':
            switch(BASE, SERVICE, revision)
        else:
            switch(BASE, SERVICE, revision, read_image())
    return op


def report(path, operation):
    # 公开摘要只接受严格约束的状态字段，不回显 SSH、Docker 或服务输出。
    item = json.loads(Path(path).read_text())
    fields = {'before': SHA + '|-', 'before_recovery': SHA + '|-',
              'current': SHA + '|-', 'pending': SHA + '|-', 'recovery': SHA + '|-',
              'image': IMAGE, 'data': 'missing|present|created',
              'step': 'preflight|data|transfer|release|config|start|health|success'}
    require(operation in OPS and item.get('operation') == operation, 'unexpected reply')
    require(all(re.fullmatch(pattern, item[key]) for key, pattern in fields.items() if key in item), 'reply')
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as file:
        print('### hongguo-vps ·', operation, file=file)
        print('工作流版本', os.environ['GITHUB_SHA'], file=file)
        for key in fields:
            if key in item:
                print(f'- {key} `{item[key]}`', file=file)
    if item['step'] != 'success':
        sys.exit('远端步骤失败，详见运行摘要中的 step 字段。')
    if operation in ('deploy', 'rollback'):
        require(item['current'] == os.environ['REVISION'] and item['pending'] == '-'
                and item['image'], 'unverified')


if __name__ == '__main__':
    os.umask(0o077)
    mode = sys.argv[1]
    if mode == 'package':
        package(Path(sys.argv[2]), sys.argv[3])
    elif mode == 'verify':
        exercise()
        print('运行器隔离演练通过，已完成镜像传输校验、两次切换、健康检查及回滚。')
    elif mode == 'receive':
        try:
            operation = receive()
        except Exception:
            print(json.dumps(status))
            sys.exit(1)
        print(json.dumps(dict(status, operation=operation, step='success')))
    elif mode == 'report':
        try:
            report(sys.argv[2], sys.argv[3])
        except Exception:
            sys.exit('没有收到匹配的部署回执，请检查环境密钥、运行摘要和目标主机依赖。')
    else:
        sys.exit('unknown operation')
