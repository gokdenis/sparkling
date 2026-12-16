import json
import unittest
from pathlib import Path
import test_session_mac
import desktop
import environments
import transfer


class Preferences(unittest.TestCase):
    setUp = test_session_mac.SessionTest.setUp
    send = test_session_mac.SessionTest.send
    close = test_session_mac.SessionTest.close

    def begin(self,profile='science'):
        self.send('connect',**self.settings)
        self.send('new',project='math',profile=profile)
        return self.home/'first/projects/math'

    def restore(self,stamp,**options):
        self.send('disconnect')
        (self.home/'switch').touch()
        self.send('connect',**self.settings)
        self.send('restore',project='math',stamp=stamp,**options)

    def test_science_and_extras(self):
        self.begin()
        self.assertIn('pandas==',(self.home/'setup-command').read_text())
        found=self.send('packages',project='math')
        extra=found['packages']
        # Public pre- and post-releases reinstall. Other packages are listed with a reason.
        self.assertEqual(extra,['next==2.1rc1','scipy==1.15.3','tiny==1.0.post1'])
        self.assertEqual(dict(found['unavailable']),{
            'kernel==0.4.0+cu130':'Local build. Not on the public package index',
            'odd==1!2.0':'Version format not supported',
            'pandas==2.2.0':'The environment installs version 2.3.3',
            'unsafe':'Installed from a local folder or link'})
        extra=['scipy==1.15.3']
        self.send('setPackages',False,project='math',pins='["other==2.3"]')
        self.send('setPackages',project='math',pins=json.dumps(extra))
        stamp=self.status['stamp']
        self.restore(stamp,expect=False)
        self.assertFalse((self.home/'second/projects/math').exists())
        self.send('restore',project='math',stamp=stamp,approvedPins=json.dumps(extra))
        self.assertIn('scipy==1.15.3',(self.home/'setup-command').read_text())
        self.assertEqual(self.status['extras'],extra)

    def test_scope_and_restore(self):
        root=self.begin('python')
        for name in ['weights.pt','data.parquet','model.gguf','.env','secrets.key']:
            (root/name).write_bytes(b'123')
        (root/'model-link.gguf').symlink_to(root/'.env')
        self.send('save',project='math')
        before=self.status['stamp']
        self.assertEqual(self.status['skippedWeights'],1)
        groups=self.send('sizes',project='math')['groups']
        for k in 'dwm':
            self.assertEqual(groups[k],[1,3])
        self.send('setScope',False,project='math',selection='x')
        self.send('setScope',project='math',selection='wm')
        old=self.home/'.labport/snapshots/math'/before/'files'
        self.assertTrue((old/'data.parquet').exists())
        self.assertFalse((old/'model.gguf').exists())
        self.restore(self.status['stamp'])
        new=self.home/'second/projects/math'
        self.assertEqual(sorted(x.name for x in new.iterdir() if not x.name.startswith('.')),
                         ['hello.py','model.gguf','weights.pt'])
        self.assertFalse((new/'.env').exists())
        self.assertEqual(self.status['selection'],'wm')
        self.assertEqual(self.status['profile'],'python')

    def test_example_does_not_replace_work(self):
        root=self.begin()
        self.send('example',project='math')
        notebook=root/'Signal-lab.ipynb'
        self.assertIn('import pandas',notebook.read_text())
        notebook.write_bytes(b'edited')
        self.send('example',False,project='math')
        self.assertEqual(notebook.read_bytes(),b'edited')

    def test_scope_rollback(self):
        self.begin()
        stamp=self.status['stamp']
        (self.home/'offline').touch()
        self.send('setScope',False,project='math',selection='m')
        self.assertEqual(self.status['selection'],transfer.DEFAULT_SCOPE)
        self.assertEqual(self.status['stamp'],stamp)

    def test_cuda_request(self):
        self.begin('pytorch')
        self.assertIn('torch==2.10.0+cu130',(self.home/'setup-command').read_text())
        self.assertEqual(self.send('gpuTest',project='math')['result'],256)

    def test_profile_validation(self):
        self.send('connect',**self.settings)
        self.send('new',False,project='math',profile='../other')
        for item in ['pip==3.0','x @ url','torch==1.0','a==1.0;echo','a==1.2\n']:
            with self.assertRaises(ValueError):
                environments.pins([item],[])
        with self.assertRaises(ValueError):
            environments.pins(['my_pkg==1.0','My-Pkg==2.0'],[])
