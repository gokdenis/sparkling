"""Bundle only the isolated worker's standard library. Run with the target Python."""
from pathlib import Path
import shutil
import sys
import zipfile

dest = Path(sys.argv[1])
lib = Path(sys.base_prefix) / 'lib/python3.13'
shutil.copyfile(lib/'LICENSE.txt', dest/'Python-LICENSE.txt')
exclude = {'test', 'tests', 'site-packages', 'tkinter', 'idlelib', 'turtledemo', 'ensurepip', 'venv'}
with zipfile.ZipFile(dest/'python313.zip', 'w') as archive:
    for source in sorted(lib.rglob('*.py')):
        name = source.relative_to(lib)
        if exclude.isdisjoint(name.parts):
            archive.write(source, str(name))
