"""Update in place: an earlier app's desktop service works, then this one continues.

Pass extracted core folders of earlier releases (Sparkling.app/Contents/Resources/core).
Only use trusted local builds. Runs against the fake DGX in tests/ssh. No network.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

MAC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAC))
from test_session_mac import setup
import reader

SETTINGS = dict(address='student@demo.invalid', interval='5', port='22', end='30')


class Service:
    def __init__(self, folder, home):
        env = dict(os.environ, PATH=str(home/'bin') + ':/usr/bin:/bin', HOME=str(home))
        self.proc = sp.Popen(['/usr/bin/python3', '-I', '-B', '-S', str(folder/'desktop.py')], env=env,
                             stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True)
        self.status = {}

    def send(self, action, ok=True, **fields):
        self.proc.stdin.write(json.dumps(dict(action=action, **fields)) + '\n')
        self.proc.stdin.flush()
        result = json.loads(self.proc.stdout.readline())
        assert ('message' not in result) == ok, (action, result)
        self.status = result.get('session', self.status)
        return result

    def close(self):
        self.proc.stdin.close()
        assert self.proc.wait(timeout=15) == 0
        self.proc.stdout.close()


def digests(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file()}


def check(old):
    assert (old/'desktop.py').is_file(), old
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        setup(home)
        state = home/'.labport'
        state.mkdir()
        (state/'config.json').write_text(json.dumps(dict(host='demo.invalid', user='student', port='22', key='')))
        notebook = home/'first/projects/math/course.ipynb'

        before = Service(old, home)
        before.send('connect', **SETTINGS)
        before.send('new', project='math')
        before.send('import', project='math', file='course.ipynb')
        before.send('setScope', project='math', selection='dw')
        before.send('disconnect')
        before.close()
        old_versions = reader.handle({'action': 'list'}, state)['projects'][0]['entries']
        assert len(old_versions) >= 2, old_versions

        # Uninstalling or replacing the app bundle never touches ~/.labport.
        kept = digests(state)
        bundle = home/'Old.app'
        shutil.copytree(old, bundle/'Contents/Resources/core')
        shutil.rmtree(bundle)
        assert digests(state) == kept

        after = Service(MAC, home)
        assert after.send('defaults')['address'] == SETTINGS['address']
        after.send('connect', **SETTINGS)
        after.send('resume', project='math')
        # Before 0.9.1 archives were "other" files and always kept, so the upgrade keeps them.
        grouped = "ALL_SCOPE = 'dwmb'" in (old/'transfer.py').read_text()
        selection = after.status['selection']
        assert selection == ('dw' if grouped else 'dwb'), after.status
        notebook.write_text('{"cells":[],"edited":"after update"}')
        after.send('save', project='math')
        versions = reader.handle({'action': 'list'}, state)['projects'][0]['entries']
        assert len(versions) == len(old_versions) + 1, (versions, old_versions)
        for entry in versions:
            inspected = reader.handle(dict(action='inspect', project='math', stamp=entry['id']), state)
            assert 'error' not in inspected, (entry, inspected)
        # The last backup the earlier app made restores as it was, next to the new work.
        after.send('disconnect')
        after.send('connect', **SETTINGS)
        after.send('restore', stamp=old_versions[0]['id'], project='math', target='math-before')
        assert (home/'first/projects/math-before/course.ipynb').read_text() == '{"cells":[]}'
        assert 'after update' in notebook.read_text()
        after.send('disconnect')
        after.close()
        print('PASS', old.parents[3].name, '· backup groups after update:', selection, flush=True)


if __name__ == '__main__':
    assert len(sys.argv) > 1, 'Pass one or more earlier core folders'
    for path in sys.argv[1:]:
        check(Path(path).resolve())
