import os
import shutil
import json
import subprocess as sp
import tempfile
import unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent


def setup(home):
    (home/'fixture-only').touch()
    (home/'bin').mkdir()
    for name in ['ssh','lab']:
        shutil.copy2(HERE/'tests'/name,home/'bin'/name)
    (home/'first').mkdir()
    (home/'first/course.ipynb').write_text('{"cells":[]}')


class SessionTest(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home=Path(root.name).resolve()
        setup(self.home)
        env=dict(os.environ,PATH=str(self.home/'bin')+':/usr/bin:/bin',HOME=str(self.home))
        self.proc=sp.Popen(['/usr/bin/python3','-I','-B','-S',str(HERE/'desktop.py')],
            env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
        self.addCleanup(self.close)
        self.settings=dict(address='student@demo.invalid',interval='1',port='22',end='15')

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=12)
        self.proc.stdout.close()
        self.assertEqual(self.proc.returncode,0)

    def send(self,action,expect=True,**fields):
        self.proc.stdin.write(json.dumps(dict(action=action,**fields))+'\n')
        self.proc.stdin.flush()
        result=json.loads(self.proc.stdout.readline())
        self.assertEqual('message' not in result,expect,result.get('message','unexpected success'))
        self.status=result.get('session',{})
        return result

    def start(self):
        self.send('connect',**self.settings)
        self.assertTrue(self.status['python'])
        self.send('new',project='math')
        self.assertTrue(self.status.get('prepared'),self.status)
        self.assertTrue(self.status.get('stamp'),self.status)

    def test_roundtrip(self):
        self.start()
        self.assertEqual(self.send('course',project='math')['names'],['course.ipynb'])
        self.send('import',project='math',file='course.ipynb')
        first=self.status['stamp']
        self.send('import',False,project='math',file='course.ipynb')
        path=self.home/'first/projects/math/course.ipynb'
        path.write_text('{"cells":[],"version":2}')
        self.send('save',project='math')
        second=self.status['stamp']
        self.assertNotEqual(first,second)
        self.send('disconnect')
        self.send('connect',**self.settings)
        self.send('restore',False,stamp=second,project='math',target='math')
        self.assertEqual(json.loads(path.read_text())['version'],2)
        self.send('resume',project='math')
        self.send('disconnect')
        (self.home/'switch').touch()
        self.send('connect',**self.settings)
        self.send('restore',stamp=second,project='math',target='math')
        self.assertEqual((self.home/'second/projects/math/course.ipynb').read_bytes(),path.read_bytes())
        self.send('disconnect')
        self.send('connect',**self.settings)
        self.send('restore',False,stamp=first,project='math',target='math')
        self.send('restore',stamp=first,project='math',target='math-copy')
        self.assertEqual((self.home/'second/projects/math-copy/course.ipynb').read_text(),'{"cells":[]}')
        self.assertEqual(self.status['project'],'math-copy')

    def test_interruption(self):
        self.start()
        before=self.status['stamp']
        (self.home/'offline').touch()
        self.send('save',project='math')
        self.assertEqual(self.status['state'],'uncertain')
        self.assertEqual(self.status['stamp'],before)
        (self.home/'offline').unlink()
        self.send('check')
        self.assertEqual(self.status['state'],'connected')
        self.send('disconnect')
        self.send('save',False,project='math')

    def test_trust(self):
        (self.home/'challenge').touch()
        challenge=self.send('connect',**self.settings)['fingerprint']
        self.send('connect',False,**self.settings,approved='different')
        self.send('connect',**self.settings,approved=challenge)
        self.assertEqual(self.status['state'],'connected')

    def test_validate(self):
        self.send('connect',False,**dict(self.settings,address='-o Bad'))
        self.send('connect',False,**dict(self.settings,end='0'))
        self.send('connect',**self.settings)
        self.send('new',False,project='../outside')
        self.send('resume',False,project='missing')
        self.send('restore',False,project='missing',stamp='.')
        self.send('arbitrary',False)

    def test_retry_prepare(self):
        self.send('connect',**self.settings)
        (self.home/'fail-install').touch()
        self.send('new',False,project='math')
        self.assertTrue(self.status.get('stamp'))
        for message,expected in [('ERROR: No matching distribution found for tabulate==9.9','tabulate==9.9'),
                                 ('OSError: [Errno 28] No space left on device','disk is full'),
                                 ('Error: Command returned ensurepip is not available','python3-venv')]:
            (self.home/'fail-install').write_text(message)
            self.assertIn(expected,self.send('prepare',False,project='math')['message'])
            self.assertFalse(self.status['prepared'])
        (self.home/'fail-install').unlink()
        self.send('prepare',project='math')
        self.assertTrue(self.status['prepared'])

    def test_corrupt(self):
        self.start()
        stamp=self.status['stamp']
        self.send('disconnect')
        (self.home/'.labport/snapshots/math'/stamp/'files/hello.py').write_text('bad')
        self.send('connect',**self.settings)
        self.send('restore',False,project='math',target='copy',stamp=stamp)
        self.assertFalse((self.home/'first/projects/copy').exists())

if __name__=='__main__':
    unittest.main()
