import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import reader


def make(root, project='signals@lab', stamp='20261215T163215789039Z', files=None):
    if files is None:
        files={'notes.py':b'print(42)'}
    directory=root/'snapshots'/project/stamp
    for name, data in files.items():
        dest=directory/'files'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    manifest={'project':project, 'profile':{'name':'Data science notebook','packages':[]},
              'files':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
    (directory/'manifest.json').write_text(json.dumps(manifest))
    return directory


class TestReader(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'.labport'
        self.request=dict(action='inspect',project='signals@lab',stamp='20261215T163215789039Z')

    def inspect(self, **args):
        return reader.handle({**self.request,**args},self.root)

    def test_empty(self):
        self.assertEqual(reader.handle({'action':'list'},self.root)['projects'],[])
        self.assertFalse(self.root.exists())

    def test_catalog(self):
        make(self.root)
        make(self.root,'signals@other','20261215T163215789040Z')
        make(self.root,'bad name')
        make(self.root,'tmp','partial')
        data=reader.handle({'action':'list'},self.root)
        self.assertEqual([x['name'] for x in data['projects']],['signals@other','signals@lab'])
        self.assertEqual(data['skipped'],1)

    def test_usage_counts_unchanged_files_once(self):
        make(self.root,files={'data.csv':b'x'*1000,'notes.py':b'print(1)'})
        make(self.root,stamp='20261215T163215789040Z',files={'data.csv':b'x'*1000,'notes.py':b'print(22)'})
        project=reader.handle({'action':'list'},self.root)['projects'][0]
        self.assertEqual(len(project['entries']),2)
        self.assertEqual(project['bytes'],1000+8+9)

    def test_usage_missing_file_keeps_listing(self):
        damaged=make(self.root)
        (damaged/'files'/'notes.py').unlink()
        project=reader.handle({'action':'list'},self.root)['projects'][0]
        self.assertEqual(project['name'],'signals@lab')
        self.assertNotIn('bytes',project)

    def test_progress_from_the_session_service(self):
        import time
        from unittest.mock import patch
        import desktop
        self.assertEqual(reader.handle({'action':'progress'},self.root),{})
        service=desktop.Desktop()
        with patch.object(desktop.core,'STATE',self.root):
            service.progress('backup',512,2048,time.time()-4)
            shown=reader.handle({'action':'progress'},self.root)['transfer']
            self.assertEqual((shown['kind'],shown['done'],shown['total']),('backup',512,2048))
            self.assertEqual(service.status['transfer']['done'],512)
            service.progress_done()
        self.assertEqual(reader.handle({'action':'progress'},self.root),{})
        self.assertNotIn('transfer',service.status)

    def test_progress_ignores_stale_or_invalid_files(self):
        import time
        folder=self.root/'sessions'
        folder.mkdir(parents=True)
        now=time.time()
        for info in (dict(kind='backup',done=1,total=2,started=now-100,updated=now-90),
                     dict(kind='backup',done=3,total=2,started=now,updated=now),
                     dict(kind='delete',done=1,total=2,started=now,updated=now),
                     dict(kind='backup',done='1',total=2,started=now,updated=now)):
            (folder/'progress.json').write_text(json.dumps(info))
            self.assertEqual(reader.handle({'action':'progress'},self.root),{},info)
        (folder/'progress.json').write_text('not json')
        self.assertEqual(reader.handle({'action':'progress'},self.root)['error'],'unavailable')

    def test_no_write(self):
        make(self.root)
        def snapshot():
            return {f:(f.read_bytes(),f.stat().st_mtime_ns) for f in self.root.rglob('*') if f.is_file()}
        before=snapshot()
        self.assertEqual(self.inspect()['preview']['pages'][0]['text'],'print(42)')
        self.assertEqual(snapshot(),before)

    def test_tamper(self):
        p=make(self.root)
        (p/'files/notes.py').write_bytes(b'print(43)')
        self.assertEqual(self.inspect(),{'error':'verification'})

    def test_wrong_project(self):
        p=make(self.root)
        p.parent.rename(p.parent.with_name('other'))
        self.assertIn('error',self.inspect(project='other'))

    def test_paths(self):
        make(self.root)
        for args in [dict(file='../manifest.json'),dict(file='/etc/hosts'),
                     dict(project='..'),dict(stamp='../tmp'),dict(action='restore')]:
            self.assertIn('error',self.inspect(**args))

    def test_links(self):
        p=make(self.root)
        for path in [p/'files/notes.py',p/'files',p/'manifest.json',p,p.parent,self.root/'snapshots',self.root]:
            target=path.with_name('linked')
            path.rename(target)
            path.symlink_to(target)
            self.assertIn('error',self.inspect())
            path.unlink()
            target.rename(path)

    def test_inert_notebook(self):
        marker=self.root/'executed'
        payload={'cells':[{'cell_type':'code','source':[f"open({str(marker)!r},'w')"],
                           'outputs':[{'data':{'text/html':'<script>run()</script>'}},
                                      {'data':{'image/png':'oops'}},
                                      {'output_type':'stream','text':['Good',' output']}]}]}
        make(self.root,files={'a.ipynb':json.dumps(payload).encode(),'nested/data.py':b'pass'})
        view=self.inspect()['preview']
        self.assertTrue(view['skipped'])
        self.assertEqual([x['text'] for x in view['pages']],['Good output'])
        self.assertFalse(marker.exists())
        self.assertEqual(self.inspect(file='nested/data.py')['preview']['pages'][0]['text'],'pass')

    def test_limits(self):
        make(self.root,files={'large.txt':b'X'*(reader.MAX_TEXT+1),'data.bin':b'abc','x.ipynb':b'{'})
        for name,reason in [('large.txt','size'),('data.bin','format'),('x.ipynb','format')]:
            self.assertEqual(self.inspect(file=name)['preview']['reason'],reason)

    def test_never_show_bad_data(self):
        p=make(self.root)
        (p/'manifest.json').write_text('[]')
        self.assertEqual(self.inspect(),{'error':'verification'})


if __name__=='__main__':
    unittest.main()
