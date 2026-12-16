"""Portable checks against a freshly extracted Windows distribution, no live SSH."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from package import NAME, ROOT

CHECK = """
import json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()))
import windows
import transfer
with tempfile.TemporaryDirectory() as tmp:
    target=Path(tmp)
    shown=[]
    b=windows.Bridge(lambda kind:str(target),shown.append,shown.append)
    def call(channel,action,**kw):
        return b.dispatch(b.token,channel,dict(action=action,**kw))
    def sample(action,**kw):
        return call('reader',action,library='sample',**kw)
    assert 'message' in b.dispatch('', 'session', {'action':'defaults'})
    assert 'message' in sample('export',destination=str(target))
    assert 'message' in call('session','upload',source='file')
    assert 'message' in call('session','openShell')
    assert call('session','status')['session']['state']=='offline'
    projects=sample('list')['projects']
    assert len(projects)==1 and len(projects[0]['entries'])==3
    for i,entry in enumerate(projects[0]['entries']):
        selection=dict(project='Wave-lab',stamp=entry['id'])
        view=sample('inspect',**selection)
        assert len(view['preview']['pages'])==[2,1,1][i]
        assert sample('export',**selection)['count']==[2,2,1][i]
        assert shown[-1].parent==target
    b.choose=lambda kind:None
    assert sample('export',**selection)['cancelled']
    with patch.object(transfer.os,'name','nt'):
        for filename in ['CON','COM1.txt','foo:bar','NUL','abc.','a|b','.. ']:
            try:
                transfer.portable(filename)
            except ValueError:
                continue
            raise AssertionError(filename)
    html=windows.page(b.token)
    assert 'window.webkit' not in html and 'Copy to PC' in html and 'pywebviewready' in html
    assert b.token in html
    Path('bridge.js').write_text(html.split('<script>')[1].split('</script>')[0],encoding='utf8')
"""

class Distribution(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/NAME
        with zipfile.ZipFile(ROOT.parent/(NAME+'.zip')) as z:
            self.assertIsNone(z.testzip())
            z.extractall(tmp.name)

    def test_offline_dependencies(self):
        wheels=list((self.root/'wheels').glob('*.whl'))
        self.assertEqual(len(wheels),8)
        requirements=(self.root/'requirements.txt').read_text()
        for wheel in wheels:
            self.assertIn(hashlib.sha256(wheel.read_bytes()).hexdigest(),requirements)
            with zipfile.ZipFile(wheel) as z:
                self.assertIsNone(z.testzip())
        self.assertIn('--no-index',(self.root/'Sparkling.cmd').read_text())

    def test_shared_runtime(self):
        subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',CHECK],cwd=self.root,check=True)
        subprocess.run(['node','--check','bridge.js'],cwd=self.root,check=True)

    def test_windows_dependency_closure(self):
        # pip --platform changes wheel tags but evaluates dependency markers on
        # the machine running pip. Evaluate the target markers explicitly.
        from email.parser import BytesParser
        try:
            from packaging.requirements import Requirement
            from packaging.specifiers import SpecifierSet
            from packaging.utils import canonicalize_name
        except ImportError:
            from pip._vendor.packaging.requirements import Requirement
            from pip._vendor.packaging.specifiers import SpecifierSet
            from pip._vendor.packaging.utils import canonicalize_name
        env=dict(sys_platform='win32', os_name='nt', platform_system='Windows',
                 platform_machine='AMD64', python_version='3.12', python_full_version='3.12.0',
                 implementation_name='cpython', implementation_version='3.12.0',
                 platform_python_implementation='CPython', extra='')
        versions={}
        required=[]
        for wheel in (self.root/'wheels').glob('*.whl'):
            with zipfile.ZipFile(wheel) as z:
                name,=[n for n in z.namelist() if n.endswith('.dist-info/METADATA')]
                meta=BytesParser().parsebytes(z.read(name))
            versions[canonicalize_name(meta['Name'])]=meta['Version']
            self.assertIn(env['python_full_version'],SpecifierSet(meta.get('Requires-Python','')))
            for line in meta.get_all('Requires-Dist',[]):
                req=Requirement(line)
                if req.marker is None or req.marker.evaluate(env):
                    required.append(req)
        for req in required:
            self.assertIsNone(req.url)
            name=canonicalize_name(req.name)
            self.assertIn(name,versions)
            self.assertIn(versions[name],req.specifier)
