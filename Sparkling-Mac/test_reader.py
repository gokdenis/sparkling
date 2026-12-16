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
