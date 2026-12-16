"""Build a Windows x64 source distribution with the offline desktop wheels."""
import hashlib
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
MAC = ROOT.parent/'Sparkling-Mac'
ENGINE = ROOT.parent/'Sparkling'
sys.path.insert(0,str(MAC))
import sample

VERSION = (ROOT.parent/'VERSION').read_text().strip()
NAME = f'Sparkling-{VERSION}-Windows'
REQUIRED = ['pywebview==6.1', 'pythonnet==3.0.5', 'clr_loader==0.2.7.post0',
            'cffi==1.17.1', 'pycparser==2.22', 'proxy_tools==0.1.0',
            'bottle==0.13.4', 'typing_extensions==4.15.0']


def build(wheels, destination):
    files={f:ROOT/f for f in ('windows.py','Fingerprint.cs','README.md')}
    files['index.html']=MAC/'index.html'
    for name in ('desktop','tunnel','reader'):
        files['core/'+name+'.py']=MAC/(name+'.py')
    for name in ('labport','storage','session','environments','onboarding','transfer'):
        files['core/'+name+'.py']=ENGINE/(name+'.py')
    for name in ('notebook','python','pytorch','science'):
        files['core/profiles/'+name+'.json']=ENGINE/'profiles'/(name+'.json')
    lines=[]
    for req in REQUIRED:
        wheel,=wheels.glob(req.replace('==','-')+'-*.whl')
        if not wheel.name.endswith(('-none-any.whl','-cp312-cp312-win_amd64.whl')):
            raise ValueError(wheel.name)
        files['wheels/'+wheel.name]=wheel
        lines.append(req+' --hash=sha256:'+hashlib.sha256(wheel.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        # The simulated DGX uses POSIX filesystem semantics, just like the live host.
        if sys.platform == 'win32':
            import shutil
            shutil.copytree(ROOT/'.build/lesson',tmp,dirs_exist_ok=True)
        else:
            sample.build(Path(tmp))
        for path in Path(tmp).rglob('*'):
            if path.is_file():
                files['core/Sample/'+path.relative_to(tmp).as_posix()]=path
        with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as out:
            for name,path in sorted(files.items()):
                out.write(path,NAME+'/'+name)
            out.writestr(NAME+'/requirements.txt','\n'.join(lines)+'\n')
            out.writestr(NAME+'/Sparkling.cmd',(ROOT/'Sparkling.cmd').read_text().replace('@VERSION@',VERSION).replace('\n','\r\n'))
    with zipfile.ZipFile(destination) as out:
        if out.testzip() or len(out.namelist())!=len(files)+2:
            raise ValueError('Package check failed')
    print(destination,hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__=='__main__':
    build(Path(sys.argv[1]),ROOT.parent/(NAME+'.zip'))
