"""Exercise the CLI through a local stand-in for the SSH client."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CLI(unittest.TestCase):
    def test_change_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ssh = root / 'ssh'
            ssh.write_text("""#!/bin/sh
set -eu
while [ "$#" -gt 2 ]; do shift; done
export HOME="$FAKE_ROOT/${1#*@}"
mkdir -p "$HOME"
cd "$HOME"
exec /bin/sh -c "$2"
""")
            ssh.chmod(0o700)
            env = dict(os.environ, HOME=tmp, FAKE_ROOT=tmp,
                       PATH=tmp + os.pathsep + os.environ['PATH'])

            def run(command, answers=''):
                result = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('labport.py')), command],
                                        env=env, input=answers, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            run('setup', 'first\nstudent\n22\n-\ncourse\npython\n')
            self.assertIn('PASS', run('pilot'))
            run('new')
            run('prepare')
            run('save')
            run('verify')
            run('setup', 'second\n\n\n\n\n\n')
            run('restore')
            self.assertEqual((root/'first/projects/course/hello.py').read_bytes(),
                             (root/'second/projects/course/hello.py').read_bytes())
            self.assertFalse((root/'second/projects/course/.venv').exists())

            run('setup', 'third\n\n\n\n\n\n')
            run('resume')
            self.assertTrue((root/'third/projects/course/.venv/bin/python').exists())
            self.assertEqual((root/'first/projects/course/hello.py').read_bytes(),
                             (root/'third/projects/course/hello.py').read_bytes())

    def test_profile_mismatch_before_transfer(self):
        import labport
        from argparse import Namespace
        from unittest.mock import patch
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = dict(project='class1', profile='python', key='', port=22, user='student', host='example.invalid')
            w = labport.Workspace(cfg, root, root/'machine')
            self.assertEqual(w.process('new').wait(), 0)
            w.save()
            (root/'config.json').write_text(json.dumps(dict(cfg, profile='notebook')))
            with patch.object(labport, 'STATE', root), patch.object(labport.Workspace, 'restore') as restore:
                with self.assertRaisesRegex(ValueError, 'Profile changed'):
                    labport.run(Namespace(command='resume'))
                restore.assert_not_called()
