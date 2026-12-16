"""JupyterLab start-up failures name their cause. Runs the real remote launcher locally."""
import os
import socket
import subprocess as sp
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import desktop
import tunnel
from test_session_mac import HERE, setup

TOKEN = 'a' * 64


class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)

    def remote(self, port=None, code=tunnel.REMOTE):
        if port is None:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
        p = sp.run(['/usr/bin/python3', '-I', '-B', '-c', code, str(port)], cwd=self.project,
                   input=TOKEN + '\n', capture_output=True, text=True, timeout=20)
        return p.stdout.strip()

    def lab(self, script):
        venv = self.project / '.venv/bin'
        venv.mkdir(parents=True)
        (venv / 'jupyter-lab').write_text('#!/bin/sh\n' + script)
        (venv / 'jupyter-lab').chmod(0o755)

    def test_missing_environment(self):
        self.assertEqual(self.remote(), 'missing')

    def test_lab_exits_while_starting(self):
        self.lab('exit 1\n')
        self.assertEqual(self.remote(), 'exited')

    def test_port_in_use_on_the_dgx(self):
        self.lab('sleep 5\n')
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', 0))
            busy.listen()
            self.assertEqual(self.remote(busy.getsockname()[1]), 'port')

    def test_full_disk(self):
        self.lab('sleep 5\n')
        self.assertEqual(self.remote(code=tunnel.REMOTE.replace('64 << 20', '1 << 62')), 'space')

    def test_every_reason_has_a_message(self):
        for kind in (*tunnel.REASONS, 'network', 'slow'):
            self.assertIn(kind, desktop.LAB_PROBLEMS)
        # Only a lost connection should send the student to the VPN.
        blame = [k for k, text in desktop.LAB_PROBLEMS.items() if 'VPN' in text]
        self.assertEqual(blame, ['network'])


class Tunnel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        setup(self.home)
        self.project = self.home / 'first/projects/math'
        self.project.mkdir(parents=True)
        env = patch.dict(os.environ, HOME=str(self.home), PATH=str(self.home / 'bin') + ':/usr/bin:/bin')
        env.start()
        self.addCleanup(env.stop)
        self.t = tunnel.Tunnel()
        self.addCleanup(self.t.close)
        self.ssh = ['ssh', 'student@demo.invalid']

    def launch(self):
        return self.t.launch(self.ssh, 'math', time.time() + 60)

    def test_starts_and_reports_missing_lab(self):
        with self.assertRaises(tunnel.LabError) as caught:
            self.launch()
        self.assertEqual(caught.exception.kind, 'missing')
        venv = self.project / '.venv/bin'
        venv.mkdir(parents=True)
        (venv / 'jupyter-lab').symlink_to(self.home / 'bin/lab')
        self.assertEqual(self.launch()['token'], self.t.address['token'])
        self.assertTrue(self.t.running())

    def test_offline(self):
        (self.home / 'offline').touch()
        with self.assertRaises(tunnel.LabError) as caught:
            self.launch()
        self.assertEqual(caught.exception.kind, 'network')

    def test_busy_port_retries_with_a_new_one(self):
        calls = []
        def start(ssh, project, end):
            calls.append(1)
            if len(calls) < 3:
                raise tunnel.LabError('port')
            return {'port': 1}
        with patch.object(self.t, 'start', side_effect=start):
            self.assertEqual(self.launch(), {'port': 1})
        self.assertEqual(len(calls), 3)
        with patch.object(self.t, 'start', side_effect=tunnel.LabError('port')) as start:
            with self.assertRaises(tunnel.LabError):
                self.launch()
        self.assertEqual(start.call_count, 3)
        with patch.object(self.t, 'start', side_effect=tunnel.LabError('missing')) as start:
            with self.assertRaises(tunnel.LabError):
                self.launch()
        self.assertEqual(start.call_count, 1)


if __name__ == '__main__':
    unittest.main()
