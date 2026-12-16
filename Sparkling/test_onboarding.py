import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import onboarding as guide
import labport


class Guided(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root/'projects/my-lab'
        self.config = self.root/'config.json'
        ssh = self.root/'ssh'
        ssh.write_text("""#!/bin/sh
while [ "$#" -gt 2 ]; do shift; done
cd "$HOME" || exit 1
exec /bin/sh -c "$2"
""")
        ssh.chmod(0o700)
        for ctx in (patch.object(labport, 'STATE', self.root),
                    patch.dict(os.environ, HOME=tmp.name, PATH=tmp.name+os.pathsep+os.environ['PATH'])):
            ctx.start()
            self.addCleanup(ctx.stop)

    def start(self, *answers):
        with patch('builtins.input', side_effect=['ssh student@box.test','','','','',*answers]):
            labport.start()

    def test_create_and_prepare(self):
        self.start('y','y')
        self.assertTrue((self.project/'.venv/bin/python').exists())
        self.assertTrue((self.project/'hello.py').exists())

    def test_existing(self):
        self.project.mkdir(parents=True)
        self.start('y')
        self.assertEqual(list(self.project.iterdir()), [])

    def test_history(self):
        (self.root/'snapshots/my-lab/20260101T123456000000Z').mkdir(parents=True)
        self.start('y')
        self.assertTrue(self.config.exists())
        self.assertFalse(self.project.exists())

    def test_cancel(self):
        self.start('')
        self.assertFalse(self.config.exists())
        self.start('y','')
        self.assertFalse(self.project.exists())

    def test_failed_connection(self):
        self.config.write_text('{}')
        (self.root/'ssh').write_text('#!/bin/sh\necho "Permission denied" >&2\nexit 255\n')
        with self.assertRaisesRegex(ValueError,'username'):
            self.start('y')
        self.assertEqual(self.config.read_text(), '{}')

    def test_link(self):
        (self.root/'projects').symlink_to(self.root)
        with self.assertRaisesRegex(ValueError,'link'):
            self.start('y')
        self.assertFalse(self.config.exists())

    def test_address(self):
        self.assertEqual(guide.destination('u@192.0.2.1'), ('u','192.0.2.1'))
        self.assertEqual(guide.destination('ssh jan.kowalski@dgx-01.example'), ('jan.kowalski','dgx-01.example'))
        for value in ('ssh -i x u@host','u@host; id','u@host\nid','u@-host','u@999.2.3.4','u:p@box','u@host $(id)',
                      '-oProxyCommand=x@host','.hidden@host','user.@host','u@[::1]','u@2001:db8::1','u'*65+'@host'):
            with self.assertRaises(ValueError):
                guide.destination(value)
        labport = __import__('labport')
        self.assertEqual(labport.connection(dict(host='h', user='jan.kowalski', port='22', key=''))[-1], 'jan.kowalski@h')
        for user in ('-o', '.x', 'x.', 'a b', 'a@b'):
            with self.assertRaises(ValueError):
                labport.connection(dict(host='h', user=user, port='22', key=''))

    def test_hints_name_the_next_step(self):
        self.assertIn('campus VPN', guide.hint('ssh: connect to host x port 22: Operation timed out'))
        self.assertIn('private key', guide.hint('user@x: Permission denied (publickey).'))
        self.assertIn('not found', guide.hint('ssh: Could not resolve hostname x: nodename nor servname'))
        self.assertIn('closed the connection', guide.hint('Connection closed by remote host'))
        self.assertIn('Retry setup', guide.setup_hint('WARNING: Retrying (Retry(total=4)) after connection broken by '
                                                       "'NewConnectionError: Temporary failure in name resolution'"))
        self.assertIn('Setup failed', guide.setup_hint('unexpected'))
        # Only a plain package specifier from pip is repeated to the student.
        self.assertTrue(guide.setup_hint('No matching distribution found for x==1;rm').startswith('Package x==1 could'))

    def test_key(self):
        (self.root/'test.pub').touch()
        for key in ('~/test.pub','~/missing','~'):
            with self.assertRaises(ValueError):
                guide.identity(key)
        (self.root/'key file').touch()
        self.assertEqual(guide.identity('~/key file'), str(self.root/'key file'))

    def test_hints(self):
        for msg, word in [('Host key verification failed','fingerprint'),('Connection timed out','VPN'),
                          ('Connection refused','not accepting SSH'),('Could not resolve hostname','VPN')]:
            self.assertIn(word, guide.hint(msg))

    def test_no_client(self):
        with patch('shutil.which', return_value=None), self.assertRaisesRegex(ValueError,'OpenSSH'):
            self.start()

    def test_bad_port_or_profile(self):
        for inputs in (['u@box','65536'],['u@box','22','','','unknown']):
            with patch('builtins.input', side_effect=inputs), self.assertRaises(ValueError):
                labport.start()
            self.assertFalse(self.config.exists())

    def test_unusable_remote(self):
        import subprocess
        for output in ('', 'bad', '[[3,8],true,"empty"]', '[[3,11],true,"unknown"]'):
            with patch('subprocess.run', return_value=subprocess.CompletedProcess([],0,output,'')), self.assertRaises(ValueError):
                self.start('y')
            self.assertFalse(self.config.exists())
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('ssh',90)), self.assertRaisesRegex(ValueError,'timed out'):
            self.start('y')
        self.assertFalse(self.config.exists())

    def test_menu_to_second_reservation(self):
        import subprocess
        import sys
        def cli(*args, answers=''):
            proc = subprocess.run([sys.executable, '-B', labport.__file__, *args],
                                  input=answers, capture_output=True, text=True, timeout=40)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc.stdout
        first = cli(answers='21\nu@first\n\n\n\n\ny\ny\n0\n')
        self.assertIn('Ready.', first)
        (self.project/'lesson.py').write_text('print(42)')
        cli('save')
        cli('verify')
        self.project.rename(self.root/'previous')
        second = cli('start', answers='u@second\n\n\n\n\ny\n')
        self.assertIn('Local history found', second)
        self.assertFalse(self.project.exists())
        cli('resume')
        self.assertEqual((self.project/'lesson.py').read_text(), 'print(42)')
        self.assertTrue((self.project/'.venv/bin/python').exists())

    def test_existing_folder_link_confirmation(self):
        import argparse
        import json
        self.project.mkdir(parents=True)
        (self.project/'lesson.py').write_text('saved')
        cfg = dict(project='my-lab@math', profile='python', port=22, user='student', host='box.test', key='')
        self.config.write_text(json.dumps(cfg))
        w = labport.Workspace(cfg, self.root)
        stamp = w.save()
        marker = self.project / labport.agent.MARKER
        marker.unlink()
        (self.project/'lesson.py').write_text('newer')
        with patch('builtins.input', return_value='my-lab'):
            labport.run(argparse.Namespace(command='link'))
        self.assertFalse(marker.exists())
        with patch('builtins.input', return_value='my-lab@math'):
            labport.run(argparse.Namespace(command='link'))
        self.assertEqual(marker.read_text(), 'my-lab@math')
        self.assertEqual(w.list(), [stamp])
        self.assertEqual(w.changes(), 1)
