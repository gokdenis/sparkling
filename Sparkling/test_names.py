"""0.9.1 regression tests: names a local disk cannot hold, explained failures, recorded exclusions.

The DGX runs Linux, where Model.py and model.py are two files and aux.py is an
ordinary name. macOS and Windows disks usually ignore letter case, and Windows
reserves some names. A save must keep every file and a restore must recreate
the original paths.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import labport
import transfer

COUNTS = dict.fromkeys(list(transfer.REASONS) + ['home', 'same_name'], 0)

# A minimal stand-in for the remote save side of the protocol. It serves files
# from memory, so the test does not depend on a case-sensitive local disk.
REMOTE = r'''
import hashlib, json, sys
files = json.loads(sys.argv[1])
counts = json.loads(sys.argv[2])
records, versions = {}, {}
for i, (name, text) in enumerate(sorted(files.items())):
    data = text.encode()
    records[name] = [hashlib.sha256(data).hexdigest(), len(data), False]
    versions[name] = [1, i, len(data), 1, 1]
sys.stdout.write(json.dumps([records, counts, versions]) + '\n')
sys.stdout.flush()
wanted = json.load(sys.stdin)
if wanted is None:
    sys.exit(0)
out = sys.stdout.buffer
for name in wanted:
    data = files[name].encode()
    out.write(json.dumps([name, len(data), 0o600]).encode() + b'\n' + data)
    out.write(hashlib.sha256(data).hexdigest().encode() + b'\n')
out.write(b'null\n')
out.flush()
'''


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Remote:
    """Serve one project state to save(), and capture what restore() sends."""
    def __init__(self, workspace, files, counts=COUNTS):
        self.files, self.counts, self.sent = dict(files), dict(counts), None
        self.workspace = workspace

    def __call__(self, action, target=None, selection=None, **options):
        if action == 'save':
            return subprocess.Popen([sys.executable, '-c', REMOTE, json.dumps(self.files),
                                     json.dumps(self.counts)], **options)
        if action == 'restore':
            self.sent = Path(tempfile.mkdtemp(dir=self.workspace)) / 'stream'
            return subprocess.Popen([sys.executable, '-c',
                                     'import shutil,sys; shutil.copyfileobj(sys.stdin.buffer, open(sys.argv[1], "wb"))',
                                     str(self.sent)], **options)
        raise AssertionError(action)

    def restored(self):
        """Decode the restore stream exactly as the DGX would, without a disk."""
        names = {}
        with self.sent.open('rb') as stream, tempfile.TemporaryDirectory() as tmp:
            stream.read(32)
            places = {}
            def place(name):
                places[name] = Path(tmp) / str(len(places))
                return places[name]
            hashes = transfer.receive(stream, Path(tmp), selection=transfer.ALL_SCOPE, place=place)
            for name, path in places.items():
                names[name] = path.read_text()
            assert hashes == {n: digest(t) for n, t in names.items()}
        return names


class Names(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.w = labport.Workspace(dict(project='lab', profile='python'), self.tmp/'state', self.tmp)
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.quiet.__enter__()

    def tearDown(self):
        self.quiet.__exit__(None, None, None)
        shutil.rmtree(self.tmp)

    def save(self, files, counts=COUNTS):
        remote = Remote(self.tmp, files, counts)
        with patch.object(self.w, 'process', remote):
            stamp = self.w.save()
        manifest = self.w.verify(self.w.store/stamp)
        self.assertEqual(manifest['files'], {n: digest(t) for n, t in files.items()})
        return stamp, manifest

    def restore(self, stamp, files):
        remote = Remote(self.tmp, {})
        with patch.object(self.w, 'process', remote):
            self.w.restore(stamp)
        self.assertEqual(remote.restored(), files)

    def test_letter_case_twins_are_never_merged(self):
        files = {'Model.py': 'upper', 'model.py': 'lower', 'Data/a.csv': '1', 'data/b.csv': '2',
                 'data/A.csv': '3', 'notes.ipynb': '{}'}
        first, manifest = self.save(files)
        self.assertEqual(set(manifest['stored']), {'model.py', 'data/b.csv', 'data/A.csv'})
        self.assertEqual((self.w.store/first/'files/Model.py').read_text(), 'upper')
        self.restore(first, files)

        # Change one twin. The other twin is copied from its protected location.
        files['Model.py'] = 'upper, edited'
        second, _ = self.save(files)
        self.restore(second, files)

        # Remove the plain twin. The former protected file becomes an ordinary path.
        del files['Model.py']
        third, manifest = self.save(files)
        self.assertNotIn('model.py', manifest.get('stored', {}))
        self.assertEqual((self.w.store/third/'files/model.py').read_text(), 'lower')
        self.restore(third, files)
        for stamp in (first, second, third):
            self.w.verify(self.w.store/stamp)

    def test_windows_reserved_names_are_kept(self):
        original = transfer.escaped_names
        files = {'aux.py': 'a', 'con.txt': 'c', 'a:b.csv': '1', 'trailing.': 't', 'lpt1/run.py': 'r',
                 'ok.py': 'fine', 'deep/' + 'x' * 200 + '.py': 'long'}
        with patch.object(transfer, 'escaped_names', lambda names: original(names, windows=True)):
            stamp, manifest = self.save(files)
            self.assertEqual(set(manifest['stored']), set(files) - {'ok.py'})
            self.restore(stamp, files)

    def test_undecodable_linux_name(self):
        files = {'caf\udce9.py': 'latin-1 name', 'ok.py': 'fine'}
        stamp, manifest = self.save(files)
        self.assertEqual(set(manifest['stored']), {'caf\udce9.py'})
        self.restore(stamp, files)

    def test_tampered_stored_area_fails_verification(self):
        stamp, manifest = self.save({'Model.py': 'a', 'model.py': 'b'})
        path = self.w.store/stamp
        (path/'stored'/manifest['stored']['model.py']).write_text('changed')
        with self.assertRaises(ValueError):
            self.w.verify(path)
        (path/'stored'/manifest['stored']['model.py']).write_text('b')
        (path/'stored'/('0' * 64)).write_text('extra')
        with self.assertRaises(ValueError):
            self.w.verify(path)

    def test_escaping_rules(self):
        self.assertEqual(transfer.escaped_names(['A/x.py', 'a/y.py', 'a']),
                         {'a': transfer.stored_id('a'), 'a/y.py': transfer.stored_id('a/y.py')})
        # Composed and decomposed accents look identical and clash on macOS.
        self.assertEqual(set(transfer.escaped_names(['café.py', 'café.py'])), {'café.py'})
        self.assertEqual(transfer.escaped_names(['aux.py', 'nul', 'COM1.txt', 'ok.py']), {})
        self.assertEqual(set(transfer.escaped_names(['aux.py', 'nul', 'COM1.txt', 'ok.py'], windows=True)),
                         {'aux.py', 'nul', 'COM1.txt'})
        self.assertEqual(transfer.escaped_names(['a\\b.py'], windows=False), {})
        self.assertIn('a\\b.py', transfer.escaped_names(['a\\b.py'], windows=True))


class Failures(unittest.TestCase):
    """Each failure keeps old backups and says what to fix."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.w = labport.Workspace(dict(project='lab', profile='python'), self.tmp/'state', self.tmp)
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.quiet.__enter__()
        self.errors = contextlib.redirect_stderr(io.StringIO())
        self.errors.__enter__()
        self.assertEqual(self.w.process('new').wait(), 0)
        self.first = self.w.save()

    def tearDown(self):
        self.errors.__exit__(None, None, None)
        self.quiet.__exit__(None, None, None)
        shutil.rmtree(self.tmp)

    def kind(self):
        with self.assertRaises(labport.SaveError) as caught:
            self.w.save()
        self.assertEqual(self.w.list(), [self.first])
        self.w.verify(self.w.store/self.first)
        return caught.exception.kind

    def test_other_history(self):
        (self.tmp/'projects/lab'/transfer.MARKER).write_text('lab@other')
        self.assertEqual(self.kind(), 'history')

    def test_missing_project(self):
        shutil.rmtree(self.tmp/'projects/lab')
        self.assertEqual(self.kind(), 'missing')

    def test_unreachable_device(self):
        def offline(action, **options):
            return subprocess.Popen([sys.executable, '-c', 'import sys; sys.exit(255)'], **options)
        with patch.object(self.w, 'process', offline):
            self.assertEqual(self.kind(), 'network')
            with self.assertRaises(labport.SaveError) as caught:
                self.w.saved_metadata = {}
                self.w.pending(5)
            self.assertEqual(caught.exception.kind, 'network')

    def test_edit_during_transfer_then_retry(self):
        # The DGX side reports a file that changed while it was being sent.
        project = self.tmp/'projects/lab'
        code = (Path(transfer.__file__).read_text() + """
import sys
real = send_file
def edit(path, name, out, executables=None):
    real(path, name, out, executables)
    path.write_text('edited during save')
    raise Changed('File changed during transfer. Save and retry.')
send_file = edit
try:
    remote(*sys.argv[1:])
except (OSError, ValueError, EOFError) as error:
    sys.exit('Remote stopped [' + failure_kind(error) + ']: ' + str(error))
""")
        def editing(action, **options):
            args = [action, 'lab', 'lab', 'existing', transfer.DEFAULT_SCOPE]
            return subprocess.Popen([sys.executable, '-c', code, *args],
                                    env=dict(os.environ, HOME=str(self.tmp)), **options)
        (project/'hello.py').write_text('first edit')
        with patch.object(self.w, 'process', editing):
            self.assertEqual(self.kind(), 'changed')
        second = self.w.save()
        self.assertEqual((self.w.store/second/'files/hello.py').read_text(), 'edited during save')

    def remote_exit(self, code):
        def fake(action, target=None, selection=None, **options):
            return subprocess.Popen([sys.executable, '-c', code], **options)
        return patch.object(self.w, 'process', fake)

    def test_full_dgx_disk_is_not_this_computer(self):
        (self.tmp/'projects/lab'/'hello.py').write_text('new work')
        full = 'import sys; sys.exit("Remote stopped [space]: [Errno 28] No space left")'
        with self.remote_exit(full):
            self.assertEqual(self.kind(), 'dgxspace')
            with self.assertRaises(labport.SaveError) as caught:
                self.w.restore(self.first, 'copy')
            self.assertEqual(caught.exception.kind, 'dgxspace')

    def test_restore_names_the_cause(self):
        with self.remote_exit('import sys; sys.exit(255)'):
            with self.assertRaises(labport.SaveError) as caught:
                self.w.restore(self.first, 'copy')
        self.assertEqual(caught.exception.kind, 'network')
        self.assertIsInstance(caught.exception, ValueError)
        self.w.restore(self.first, 'copy')
        self.assertTrue((self.tmp/'projects/copy').is_dir())

    def test_empty_project(self):
        (self.tmp/'projects/lab'/'hello.py').unlink()
        self.assertEqual(self.kind(), 'empty')

    def test_local_space(self):
        (self.tmp/'projects/lab'/'hello.py').write_text('new work')
        with patch.object(shutil, 'disk_usage', return_value=shutil._ntuple_diskusage(1, 1, 0)):
            self.assertEqual(self.kind(), 'space')


class Groups(unittest.TestCase):
    def test_archives_are_a_group_and_exclusions_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            tmp = Path(tmp)
            w = labport.Workspace(dict(project='lab', profile='python'), tmp/'state', tmp)
            self.assertEqual(w.process('new').wait(), 0)
            project = tmp/'projects/lab'
            for name in ('model.pkl', 'weights.bin', 'data.tar.gz', 'features.joblib'):
                (project/name).write_bytes(b'x' * 10)
            stamp = w.save()
            self.assertIn('model.pkl', w.verify(w.store/stamp)['files'])
            w.selection = 'dw'
            stamp = w.save()
            manifest = w.verify(w.store/stamp)
            self.assertEqual(set(manifest['files']), {'hello.py'})
            self.assertEqual(manifest['excluded'], {'groups': 4})
            self.assertEqual(transfer.saved_scope(manifest), 'dw')
            self.assertEqual(transfer.size_report(project)['b'], [4, 40])

    def test_saved_scope_of_older_releases(self):
        # Before 0.9.1 archives were always included, so old choices keep them.
        self.assertEqual(transfer.saved_scope({}), 'dwb')
        self.assertEqual(transfer.saved_scope({'selection': 'dwm'}), 'dwmb')
        self.assertEqual(transfer.saved_scope({'selection': ''}), 'b')
        self.assertEqual(transfer.saved_scope({'scope': 'dw'}), 'dw')
        for bad in ({'selection': 'b'}, {'scope': 'bd'}, {'selection': 3}):
            with self.assertRaises(ValueError):
                transfer.saved_scope(bad)


if __name__ == '__main__':
    unittest.main()
