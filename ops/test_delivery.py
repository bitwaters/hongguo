"""只用云端临时 Git 仓库测试拉取、版本保护和恢复，不连接 VPS。"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import delivery as d
import tailscale


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name).resolve() / 'source'
        self.target = self.source.parent / 'target'
        self.source.mkdir()
        self.target.mkdir()
        self.run_git(self.source, 'init', '-q', '-b', 'main')
        self.before = self.commit('first')
        paths = patch.multiple(d, BASE=self.target, REMOTE=str(self.source))
        paths.start()
        self.addCleanup(paths.stop)
        d.status.clear()

    @staticmethod
    def run_git(path, *args):
        return subprocess.check_output(['git', '-C', path, '-c', 'user.name=Test',
                                        '-c', 'user.email=test@example.invalid',
                                        '-c', 'commit.gpgsign=false', *args], text=True).strip()

    def commit(self, text, path=None):
        path = path or self.source
        (path / 'app').write_text(text)
        self.run_git(path, 'add', 'app')
        self.run_git(path, 'commit', '-qm', text)
        return self.run_git(path, 'rev-parse', 'HEAD')

    def test_preflight_reads_only(self):
        with patch.object(d, 'run', return_value='test'):
            d.execute('preflight', self.before)
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertEqual(d.status['checkout'], '-')
        self.assertEqual(d.status['main'], self.before)

    def test_first_sync_then_fast_forward_preserves_data(self):
        with patch.object(d, 'run') as docker:
            d.execute('sync', self.before)
            root = self.target / '.runtime'
            root.mkdir()
            (root / 'sentinel').write_text('keep')
            after = self.commit('next')
            d.execute('sync', after)
            d.execute('sync', after)
            docker.assert_not_called()
        self.assertEqual(d.checkout(), after)
        self.assertEqual((root / 'sentinel').read_text(), 'keep')
        self.assertEqual((self.target / 'app').read_text(), 'next')
        self.assertEqual(self.run_git(self.target, 'branch', '--show-current'), 'main')

    def test_retry_after_interrupted_initial_fetch(self):
        self.run_git(self.target, 'init', '-q', '-b', 'main')
        self.run_git(self.target, 'remote', 'add', 'origin', str(self.source))
        d.execute('sync', self.before)
        self.assertEqual(d.checkout(), self.before)

    def test_branch_moved_during_fetch(self):
        self.commit('next')
        with patch.object(d, 'remote_head', return_value=self.before):
            with self.assertRaisesRegex(ValueError, '拉取期间'):
                d.execute('sync', self.before)
        self.assertFalse((self.target / 'app').exists())

    def test_runtime_namespace_reserved(self):
        (self.source / '.runtime').write_text('not allowed')
        self.run_git(self.source, 'add', '.runtime')
        with self.assertRaisesRegex(ValueError, '运行数据'):
            d.execute('sync', self.commit('collision'))
        self.assertFalse((self.target / '.runtime').exists())

    def test_mismatched_revision_does_not_initialize(self):
        for revision in ['main', 'abcd', 'a' * 40, '../../etc', 'a' * 40 + '\n']:
            with self.assertRaises(ValueError):
                d.execute('sync', revision)
        self.assertFalse(any(self.target.iterdir()))

    def test_nonempty_folder_is_preserved(self):
        (self.target / 'marker').write_text('keep')
        with self.assertRaisesRegex(ValueError, '非空'):
            d.execute('sync', self.before)
        self.assertFalse((self.target / '.git').exists())

    def test_local_changes_are_never_overwritten(self):
        d.execute('sync', self.before)
        (self.target / 'app').write_text('local')
        with self.assertRaisesRegex(ValueError, '本地改动'):
            d.execute('sync', self.commit('next'))
        self.assertEqual((self.target / 'app').read_text(), 'local')

    def test_ignored_and_untracked_files_are_protected(self):
        d.execute('sync', self.before)
        (self.target / '.git/info/exclude').write_text('.env\n')
        (self.target / '.env').write_text('local')
        with self.assertRaisesRegex(ValueError, '本地改动'):
            d.execute('sync', self.before)

    def test_divergence_does_not_merge(self):
        d.execute('sync', self.before)
        local = self.commit('local', self.target)
        with self.assertRaises(subprocess.CalledProcessError):
            d.execute('sync', self.commit('remote'))
        self.assertEqual(d.checkout(), local)

    def test_origin_and_branch_must_match(self):
        d.execute('sync', self.before)
        self.run_git(self.target, 'switch', '-qc', 'other')
        with self.assertRaisesRegex(ValueError, 'main'):
            d.execute('sync', self.before)
        self.run_git(self.target, 'remote', 'set-url', 'origin', 'other')
        with self.assertRaisesRegex(ValueError, 'origin'):
            d.execute('sync', self.before)

    def test_missing_application_does_not_trigger_build(self):
        d.execute('sync', self.before)
        with self.assertRaisesRegex(ValueError, '缺少正式部署文件'):
            d.build(self.before)

    def test_no_existing_data_replacement(self):
        d.execute('sync', self.before)
        root = self.target / '.runtime'
        data = root / 'data'
        data.mkdir(parents=True)
        marker = data / 'existing'
        marker.write_text('keep')
        with self.assertRaisesRegex(ValueError, '已有数据'):
            d.execute('prepare-data', self.before)
        self.assertEqual(marker.read_text(), 'keep')

    def test_rollback_requires_compatibility(self):
        with self.assertRaisesRegex(ValueError, '兼容'):
            d.execute('rollback', self.before)

    def test_failed_release_can_only_recover_last_good(self):
        failed, old = 'b' * 40, 'c' * 40
        d.atomic(self.target / 'state.json', dict(current=self.before, pending=failed, previous=old))
        d.show(d.state(self.target))
        self.assertEqual(d.status['recovery'], self.before)
        for rev in (failed, old, '../../etc', 'main'):
            with self.assertRaises(ValueError):
                d.switch(self.target, d.SERVICE, rev)

    def test_ssh_proxy_and_pinning(self):
        with patch.dict(os.environ, HG_SSH_FINGERPRINT='SHA256:test'):
            cmd = tailscale.connect('user@device', True)
        self.assertIn('-oStrictHostKeyChecking=yes', cmd)
        self.assertIn('-oProxyUseFdpass=yes', cmd)
        self.assertTrue(any(v.startswith('-oKnownHostsCommand=') for v in cmd))
        for target in ('-oBad', 'user@server;whoami', 'user@host:2222'):
            with self.assertRaises(SystemExit):
                tailscale.connect(target, False)


if __name__ == '__main__':
    unittest.main()
