"""经 Tailscale SSH 在目标机执行。只使用标准库、Git、Docker 和 Compose。"""
import argparse
from contextlib import contextmanager
import fcntl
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
BASE = Path('/www/wwwroot/hongguoweb')
REMOTE = 'https://github.com/bitwaters/hongguo.git'
SHA = r'[0-9a-f]{40}'
IMAGE = r'sha256:[0-9a-f]{64}'
BUSYBOX = 'busybox@sha256:5b0da975d434fb4475a57a353c505122dffbe8b066b7414a3a4391e20bc41028'
status = {}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, **kwargs).stdout.decode().strip()


def git(*args, output=subprocess.PIPE):
    # 目录可能归站点账户所有。仅 Git 降权，不改目录属主或全局 safe.directory。
    owner = BASE.stat()
    identity = {}
    if os.geteuid() == 0:
        identity = dict(user=owner.st_uid, group=owner.st_gid, extra_groups=[])
    env = dict(PATH=os.defpath, HOME='/nonexistent', GIT_CONFIG_NOSYSTEM='1',
               GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    result = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
                             '-c', 'credential.helper=', *args], cwd=BASE, env=env,
                            check=True, timeout=180, stdin=subprocess.DEVNULL,
                            stdout=output, stderr=subprocess.PIPE, **identity)
    return (result.stdout or b'').decode().strip()


def remote_head():
    sha, ref = git('ls-remote', '--exit-code', REMOTE, 'refs/heads/main').split()
    require(ref == 'refs/heads/main' and re.fullmatch(SHA, sha), 'main 引用异常')
    return sha


def checkout():
    if not any(BASE.iterdir()):
        return '-'
    repo = BASE / '.git'
    require(repo.is_dir() and not repo.is_symlink(), '目标非空且不是独立仓库')
    require(git('rev-parse', '--show-toplevel') == str(BASE), '工作区路径不符')
    require(git('remote', 'get-url', 'origin') == REMOTE, 'origin 不符')
    require(git('symbolic-ref', 'HEAD') == 'refs/heads/main', '当前分支不是 main')
    # 即使被 .gitignore 忽略也不覆盖。运行数据独立保存。
    require(not git('status', '--porcelain', '--ignored', '--untracked-files=normal',
                    '--', '.', ':(exclude).runtime'), '目标目录有本地改动')
    if not git('branch', '--list', 'main'):
        # 首次 fetch 中断，只有本流程刚初始化的元数据，可安全重试。
        require(not git('branch', '--list') and set(BASE.iterdir()) == {repo}, '没有有效的 main')
        return '-'
    return git('rev-parse', '--verify', 'HEAD')


def sync(revision):
    status['step'] = 'sync'
    require(re.fullmatch(SHA, revision) and revision == remote_head(), '目标版本与 main 不符')
    current = checkout()
    if current == '-' and not (BASE / '.git').exists():
        git('init', '--initial-branch=main', '.')
        git('remote', 'add', 'origin', REMOTE)
    git('fetch', '--no-tags', 'origin', 'refs/heads/main:refs/remotes/origin/main')
    require(git('rev-parse', 'refs/remotes/origin/main') == revision, '拉取期间 main 已更新')
    require(not git('ls-tree', revision, '--', '.runtime'), '版本占用运行数据目录')
    if current != revision:
        if current != '-':
            git('merge-base', '--is-ancestor', current, revision)
        git('merge', '--ff-only', '--no-edit', revision)
    require(checkout() == revision, '检出版本不符')
    status['checkout'] = revision


def compose(template, image):
    raw = run('docker', 'compose', '-p', SERVICE, '-f', template, 'config',
              '--no-interpolate', '--no-normalize', '--no-path-resolution', '--format', 'json')
    app = json.loads(raw)
    require(list(app['services']) == [SERVICE], 'scope')
    svc = app['services'][SERVICE]
    svc.pop('build', None)
    require(re.fullmatch(IMAGE, image), 'image')
    svc['image'] = image
    return dict(compose=app, image=image)


def build(revision):
    status['step'] = 'build'
    for name in ('docker/Dockerfile', 'docker/docker-compose.yml', '.dockerignore', 'pnpm-lock.yaml'):
        require(git('ls-tree', revision, '--', name).startswith('100644 blob '), '缺少正式部署文件 ' + name)
    # 只把指定提交的受版本控制内容发给 Docker。排除 .git、.runtime 和本地文件。
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as archive:
        iid = Path(tmp) / 'image'
        git('archive', '--format=tar', revision, output=archive)
        archive.seek(0)
        subprocess.run(['docker', 'build', '--label', 'org.opencontainers.image.revision=' + revision,
                        '--iidfile', iid, '-f', 'docker/Dockerfile', '-'], stdin=archive, check=True,
                       stdout=subprocess.DEVNULL)
        template = Path(tmp) / 'docker-compose.yml'
        template.write_text(git('show', revision + ':docker/docker-compose.yml') + '\n')
        return compose(template, iid.read_text().strip())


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
        require(actual['Config']['User'].split(':')[0] == '1000', 'user')
    mounts = cfg['volumes']
    require(len(mounts) == 1 and mounts[0]['type'] == 'bind'
            and mounts[0]['source'] == str(root / 'data') and mounts[0]['target'] == '/data'
            and not mounts[0].get('bind', {}).get('create_host_path', False), 'volume')
    require(len(cfg['ports']) == 1 and cfg['ports'][0].get('host_ip') == '127.0.0.1'
            and cfg['ports'][0]['target'] == 3000, 'port')
    require(cfg.get('user', '1000').split(':')[0] == '1000', 'user')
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
    """在独立目录使用固定镜像演练切换，不使用站点数据。"""
    project = 'hg-check-' + secrets.token_hex(6)
    run('docker', 'pull', '--platform', 'linux/amd64', BUSYBOX)
    image = run('docker', 'image', 'inspect', '--format', '{{.Id}}', BUSYBOX)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / 'data').mkdir()
        template = root / 'fixture.yml'
        source = Path('docker/docker-compose.yml')
        if source.exists():
            template.write_text(source.read_text())
        else:
            plan = Path('docs/hongguo-web-development-plan.md').read_text()
            template.write_text(plan.split('### 6.3 ', 1)[1].split('```yaml\n', 1)[1].split('\n```', 1)[0])
        manifest = compose(template, image)
        manifest['compose']['services'][SERVICE].update(
            ports=['127.0.0.1::3000'], restart='no', user='1000:1000', stop_grace_period='1s',
            command=['sh', '-ec', 'mkdir -p /tmp/www/api; echo ok >/tmp/www/api/health; '
                     'exec httpd -f -p 3000 -h /tmp/www'])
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
    status.clear()


@contextmanager
def directory_lock():
    fd = os.open(BASE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def execute(op, revision, compatible=False):
    status.update(operation=op, step='preflight')
    require(op in ('preflight', 'sync', 'prepare-data', 'deploy', 'rollback'), '未知操作')
    require(re.fullmatch(SHA, revision), '需要完整提交 SHA')
    require(compatible == (op == 'rollback'), '回滚必须确认数据兼容和备份')
    require(BASE.is_dir() and BASE.resolve() == BASE, '目录缺失或存在符号链接')
    root = BASE / '.runtime'
    data = root / 'data'
    require(not root.is_symlink() and not data.is_symlink(), '运行目录不能是符号链接')
    if root.exists():
        require(root.is_dir() and root.stat().st_uid == os.geteuid()
                and not root.stat().st_mode & 0o022, '运行目录属主或权限异常')
    # 锁定已有目录，预检不创建锁文件，首次同步仍可要求目录为空。
    with directory_lock():
        if op == 'preflight':
            status.update(checkout=checkout(), main=remote_head(),
                          data='present' if data.is_dir() else 'missing',
                          docker=run('docker', 'info', '--format', '{{.Architecture}}'),
                          compose=run('docker', 'compose', 'version', '--short'))
            show(state(root))
            require(status['main'] == revision, 'main 已更新')
            return
        if op in ('sync', 'deploy'):
            sync(revision)
            if op == 'sync':
                return
        if op == 'prepare-data':
            require(checkout() == revision == remote_head(), '请先同步目标版本')
            require(not (root / 'state.json').exists() and not data.exists(), '已有数据或发布记录')
            require(os.getuid() in (0, 1000), 'uid')
            root.mkdir(mode=0o700, exist_ok=True)
            data.mkdir(mode=0o700)
            if os.getuid() == 0:
                os.chown(data, 1000, 1000)
            status['data'] = 'created'
            return
        require(data.is_dir() and data.stat().st_uid == 1000, '请检查数据目录及 UID')
        require(run('docker', 'info', '--format', '{{.Architecture}}') in ('amd64', 'x86_64'), 'architecture')
        run('docker', 'compose', 'version')
        info = state(root)
        show(info)
        if op == 'rollback':
            switch(root, SERVICE, revision)
        else:
            require(not (info.get('pending') and info.get('current')), '上次部署尚未通过检查，先核实恢复版本')
            saved = root / (revision + '.json')
            if saved.exists():
                app = json.loads(saved.read_text())
                manifest = dict(compose=app, image=app['services'][SERVICE]['image'])
            else:
                manifest = build(revision)
            switch(root, SERVICE, revision, manifest)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('operation')
    parser.add_argument('revision', nargs='?', default='')
    parser.add_argument('--compatible', action='store_true')
    args = parser.parse_args()
    try:
        if args.operation == 'verify':
            exercise()
        else:
            execute(args.operation, args.revision, args.compatible)
    except Exception as error:
        status['error'] = str(error) if type(error) is ValueError else type(error).__name__
        print(json.dumps(status, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(dict(status, step='success')))
