"""0.9.1 regression tests for the desktop layer."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import desktop
import reader
import test_session_mac
import transfer
from test_reader import make

STAMP = '20261216T101500000000Z'


def twins(root):
    """A snapshot as 0.9.1 writes it for Model.py and model.py from a Linux DGX."""
    files = {'Model.py': b'upper', 'notes.ipynb': b'{"cells":[]}', 'data/a.csv': b'1'}
    kept = {'model.py': b'lower', 'Data/b.csv': b'2', 'aux.py': b'reserved'}
    directory = make(root, 'lab', STAMP, files)
    manifest = json.loads((directory/'manifest.json').read_text())
    manifest['stored'] = {name: transfer.stored_id(name) for name in kept}
    (directory/'stored').mkdir()
    for name, data in kept.items():
        (directory/'stored'/transfer.stored_id(name)).write_bytes(data)
        manifest['files'][name] = hashlib.sha256(data).hexdigest()
    (directory/'manifest.json').write_text(json.dumps(manifest))
    return {**files, **kept}


class ProtectedNames(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.state = self.home/'.labport'
        self.files = twins(self.state)
        self.request = dict(project='lab', stamp=STAMP)

    def test_inspect_lists_and_previews_original_names(self):
        result = reader.handle(dict(action='inspect', file='model.py', **self.request), self.state)
        self.assertEqual({f['name']: f['size'] for f in result['files']},
                         {n: len(d) for n, d in self.files.items()})
        self.assertEqual(result['preview']['pages'][0]['text'], 'lower')

    def test_copy_keeps_both_twins_and_says_where(self):
        out = self.home/'Exports'
        out.mkdir()
        result = reader.handle(dict(action='export', destination=str(out), **self.request), self.state)
        folder = out/result['folder']
        self.assertEqual(result['count'], len(self.files))
        self.assertEqual([r[0] for r in result['renamed']], ['Data/b.csv', 'aux.py', 'model.py'])
        for original, copy in result['renamed']:
            self.assertEqual((folder/copy).read_bytes(), self.files[original])
        self.assertEqual((folder/'Model.py').read_bytes(), b'upper')
        self.assertEqual((folder/'data/a.csv').read_bytes(), b'1')
        self.assertIn("'model.py' -> ", (folder/reader.RENAMED/'README.txt').read_text())

    def test_report_folder_does_not_collide_with_student_work(self):
        directory = self.state/'snapshots'/'lab'/STAMP
        name = reader.RENAMED + '/README.txt'
        original = directory/'files'/name
        original.parent.mkdir()
        original.write_bytes(b'student notes')
        path = directory/'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['files'][name] = hashlib.sha256(original.read_bytes()).hexdigest()
        path.write_text(json.dumps(manifest))
        result = reader.handle(dict(action='export', destination=str(self.home), **self.request), self.state)
        self.assertIn('folder', result)
        folder = self.home/result['folder']
        self.assertEqual((folder/name).read_bytes(), b'student notes')
        for original, copy in result['renamed']:
            self.assertEqual((folder/copy).read_bytes(), self.files[original])
            self.assertIn(original, ((folder/copy).parent/'README.txt').read_text())

    def test_renamed_files_suit_any_folder(self):
        for name in ('界' * 100 + '/con.py', 'aux.py', 'a:b.csv', 'trailing. ', 'caf\udce9.py', 'deep/' + 'x' * 300 + '.py'):
            new = reader.renamed(name, 7)
            self.assertTrue(all(transfer.windows_name(part) for part in new.split('/')), new)
            self.assertNotIn('/', new)
            self.assertLessEqual(len(new.encode('utf-8')), 255)
            self.assertLess(len(new), 160)

    def test_damaged_stored_file_blocks_preview_and_copy(self):
        (self.state/'snapshots/lab'/STAMP/'stored'/transfer.stored_id('model.py')).write_bytes(b'changed')
        self.assertEqual(reader.handle(dict(action='inspect', **self.request), self.state), {'error': 'verification'})
        out = self.home/'Exports'
        out.mkdir()
        self.assertEqual(reader.handle(dict(action='export', destination=str(out), **self.request), self.state),
                         {'error': 'verification'})
        self.assertEqual(list(out.iterdir()), [])


class SaveProblems(unittest.TestCase):
    setUp = test_session_mac.SessionTest.setUp
    send = test_session_mac.SessionTest.send
    close = test_session_mac.SessionTest.close

    def begin(self):
        self.send('connect', **self.settings)
        self.send('new', project='math', profile='python')
        return self.home/'first/projects/math'

    def test_each_cause_has_its_own_next_step(self):
        root = self.begin()
        first = self.status['stamp']
        (root/transfer.MARKER).write_text('math@other')
        self.send('save', project='math')
        self.assertEqual(self.status['problem'], 'history')
        self.assertIn('different Sparkling project', self.status['issue'])
        self.assertEqual(self.status['state'], 'connected')

        (root/transfer.MARKER).write_text('math')
        (root/'hello.py').write_text('fixed')
        self.send('save', project='math')
        self.assertEqual(self.status['issue'], '')
        self.assertNotEqual(self.status['stamp'], first)

        shutil.move(root, self.home/'moved')
        self.send('save', project='math')
        self.assertIn('project folder is missing', self.status['issue'])
        shutil.move(self.home/'moved', root)

        (self.home/'offline').touch()
        self.send('save', project='math')
        self.assertIn('Cannot reach the DGX', self.status['issue'])
        self.assertEqual(self.status['state'], 'uncertain')

    def test_messages_cover_every_kind(self):
        kinds = {'network', 'history', 'missing', 'changed', 'empty', 'space', 'dgxspace', 'verify', 'local'}
        self.assertEqual(set(desktop.SAVE_PROBLEMS), kinds)
        self.assertIn('Retrying shortly', desktop.save_problem(ValueError('unknown')))
        self.send('connect', **self.settings)


if __name__ == '__main__':
    unittest.main()
