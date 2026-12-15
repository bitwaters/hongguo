"""部署控制面测试。只用临时目录和模拟状态，不连接外部服务器。"""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import delivery as d


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.before = 'a' * 40
        self.failed = 'b' * 40
        self.old = 'c' * 40
        d.status.clear()

    def test_failed_release_can_only_recover_last_good(self):
        d.atomic(self.root / 'state.json',
                 dict(current=self.before, pending=self.failed, previous=self.old))
        d.show(d.state(self.root))
        self.assertEqual(d.status['recovery'], self.before)
        for rev in (self.failed, self.old, '../../etc', 'main'):
            with self.assertRaises(ValueError):
                d.switch(self.root, d.SERVICE, rev)

    def test_truncated_transfer_does_not_load(self):
        packet = dict(image='sha256:' + 'f' * 64, length=4, checksum='0' * 64)
        for payload in (b'ab', b'abcd'):
            stream = io.BytesIO(json.dumps(packet).encode() + b'\n' + payload)
            with patch.object(d, 'STREAM', stream), patch.object(subprocess, 'run') as proc:
                with self.assertRaises(ValueError):
                    d.read_image()
                proc.assert_not_called()

    def test_readonly_reply_and_invalid_output_are_rejected(self):
        output = self.root / 'reply'
        for line in ('OS debian 13', '{}', '{"operation":"deploy","step":"success","image":"other"}'):
            output.write_text(line)
            with self.assertRaises(ValueError):
                d.report(output, 'deploy')

    def test_rollback_requires_compatibility(self):
        stream = io.BytesIO(f'rollback\n{self.old}\nfalse\n'.encode())
        with patch.object(d, 'STREAM', stream), patch.object(d, 'BASE', self.root), \
                patch.object(d, 'run', return_value='amd64'), patch.object(d, 'switch') as switch:
            (self.root / 'data').mkdir()
            with self.assertRaisesRegex(ValueError, 'compatibility'):
                d.receive()
            switch.assert_not_called()

    def test_no_existing_data_replacement(self):
        data = self.root / 'data'
        data.mkdir()
        marker = data / 'existing'
        marker.write_text('keep')
        with patch.object(d, 'STREAM', io.BytesIO(b'prepare-data\n\nfalse\n')), \
                patch.object(d, 'BASE', self.root), patch.object(d, 'run', return_value='amd64'):
            with self.assertRaises(ValueError):
                d.receive()
        self.assertEqual(marker.read_text(), 'keep')

    def test_input_validation(self):
        sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        env = dict(os.environ, GITHUB_SHA=sha, GITHUB_REPOSITORY='bitwaters/hongguo',
                   COMPATIBLE='false', GITHUB_REF='refs/heads/main', OPERATION='verify', REVISION='')
        for ok, params in [(True, {}), (False, dict(GITHUB_REF='refs/heads/other')),
                           (False, dict(OPERATION='deploy', REVISION='main')),
                           (False, dict(OPERATION='rollback', REVISION=sha)),
                           (False, dict(OPERATION='smoke', REVISION='a\nb')),
                           (False, dict(OPERATION='other'))]:
            p = subprocess.run(['bash', 'ops/actions.sh', 'validate'],
                               env={**env, **params}, stderr=subprocess.DEVNULL)
            self.assertEqual(p.returncode == 0, ok, params)


if __name__ == '__main__':
    unittest.main()
