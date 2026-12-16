"""Build the student installer in a clean Windows x64 checkout."""
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import zipfile
import os
from package import ROOT, VERSION, NAME, REQUIRED, build


def main():
    if sys.platform != 'win32' or sys.version_info[:2] != (3,12):
        raise SystemExit('Build on Windows with Python 3.12 x64')
    stage = ROOT/'.build'
    app = stage/'app'
    app.mkdir(parents=True, exist_ok=False)
    wheels = stage/'wheels'
    sp.run([sys.executable,'-m','pip','wheel','--no-deps','-w',wheels,*REQUIRED],check=True)
    archive = ROOT.parent/(NAME+'.zip')
    build(wheels,archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(stage)
    source = stage/NAME
    for name in ('windows.py','index.html','README.md','core'):
        shutil.move(source/name,app/name)
    shutil.copy(ROOT.parent/'PRIVACY.md',app)
    home = Path(sys.base_prefix)
    if not (home/'pythonw.exe').exists() or not (home/'python312.dll').exists():
        raise SystemExit('Use the standalone Windows python.org-compatible runtime')
    runtime = app/'runtime'
    runtime.mkdir()
    for name in ['pythonw.exe','python.exe','python312.dll','python3.dll','LICENSE.txt']:
        shutil.copy(home/name,runtime)
    for dll in home.glob('vcruntime*.dll'):
        shutil.copy(dll,runtime)
    for name in ['Lib','DLLs']:
        shutil.copytree(home/name,runtime/name,ignore=shutil.ignore_patterns(
            'site-packages','__pycache__','test','tests','ensurepip','tkinter','idlelib','tcl*.dll','tk*.dll','_tkinter.pyd'))
    sp.run([sys.executable,'-m','pip','install','--no-index','--no-compile','--no-deps',
            '--require-hashes','--find-links',wheels,'--target',runtime/'Lib/site-packages',
            '-r',source/'requirements.txt'],check=True)
    icon = (ROOT.parent/'docs/images/icon.png').read_bytes()
    assert struct.unpack('>II',icon[16:24]) == (256,256)
    ico = stage/'Sparkling.ico'
    ico.write_bytes(struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(icon),22)+icon)
    csc = Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    sp.run([csc,'/nologo','/target:exe',f'/out:{app}/core/fingerprint.exe',ROOT/'Fingerprint.cs'],check=True)
    sp.run([csc,'/nologo','/target:winexe','/reference:System.Windows.Forms.dll',
            f'/win32icon:{ico}',f'/out:{app}/Sparkling.exe',ROOT/'Launcher.cs'],check=True)
    compiler = shutil.which('ISCC') or Path(os.environ['ProgramFiles(x86)'])/'Inno Setup 6/ISCC.exe'
    sp.run([compiler,'/Qp','/DVersion='+VERSION,ROOT/'installer.iss'],check=True)


if __name__ == '__main__':
    main()
