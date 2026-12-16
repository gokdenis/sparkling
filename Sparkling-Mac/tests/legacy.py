"""Read real earlier releases in isolated directories. Run from Sparkling-Mac.

Pass extracted engine directories containing labport.py, e.g. a previous app's
Contents/Resources/core. Only use trusted local builds. No network is needed.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

MAC = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(MAC))
import reader

WRITE = """
import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import labport
base=Path(sys.argv[1])
w=labport.Workspace(dict(project='signals',profile='notebook'),base/'state',simulation=base/'device1')
assert w.process('new').wait()==0
root=base/'device1/projects/signals'
(root/'first.py').write_text('print(1)')
w.save()
(root/'Ödev 1.ipynb').write_bytes(Path(sys.argv[2]).read_bytes())
(root/'first.py').write_text('print(2)')
w.save()
"""

def check(old):
    assert (old/'labport.py').is_file(),old
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        source=base/'device1'
        other=base/'device2'
        out=base/'İlk ödev yedekleri'
        for directory in (source,other,out):
            directory.mkdir()
        state=base/'state'
        notebook=MAC/'Waves.ipynb'
        subprocess.run([sys.executable,'-I','-B','-c',WRITE,str(base),str(notebook)],
                       cwd=old,env=dict(os.environ, HOME=str(base)),check=True)
        w=reader.labport.Workspace(dict(project='signals',profile='notebook'),state,simulation=other)
        latest,first=w.list()
        def hashes(root):
            return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in root.rglob('*') if p.is_file()}
        before=hashes(state)
        meta=json.loads((w.store/latest/'manifest.json').read_text())
        record=dict(project='signals',stamp=latest)
        inspected=reader.handle(dict(action='inspect',**record),state)
        assert inspected['selected']=='Ödev 1.ipynb',inspected.keys()
        request=dict(action='export',destination=str(out),**record)
        copies=[out/reader.handle(request,state)['folder'] for _ in range(2)]
        assert copies[0]!=copies[1]
        assert all(hashes(d)==meta['files'] for d in copies)
        w.restore(latest)
        root=other/'projects/signals'
        for name,digest in meta['files'].items():
            assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
        assert hashes(state)==before
        (root/'first.py').write_text('print(3)')
        new=w.save()
        assert new not in (latest,first)
        w.verify(w.store/new)
        (w.store/latest/'files/first.py').write_text('damaged')
        assert reader.handle(request,state)=={'error':'verification'}
        assert len(list(out.iterdir()))==2
        try:
            w.restore(latest,'unsafe-copy')
        except ValueError:
            pass
        else:
            raise AssertionError('Damaged version restored')
        assert not (other/'projects/unsafe-copy').exists()
        w.restore(first,'previous')
        assert (other/'projects/previous/first.py').read_text()=='print(1)'
        w.verify(w.store/new)
        print('PASS',old.name,flush=True)

if __name__=='__main__':
    assert len(sys.argv)>1,'Pass one or more previous engine directories'
    for path in sys.argv[1:]:
        check(Path(path).resolve())
