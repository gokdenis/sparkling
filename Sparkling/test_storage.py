import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from labport import Workspace
from session import report_path
import storage
import transfer


class Histories(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def workspace(self, key, machine):
        return Workspace(dict(project=key, profile='python'), self.root, self.root/machine)

    def lesson(self, machine, text):
        path = self.root/machine/'projects/lab/lesson.py'
        path.parent.mkdir(parents=True)
        path.write_text(text)
        return path

    def test_two_labels_restore_across_hosts(self):
        a = self.workspace('lab@math', 'A')
        b = self.workspace('lab@python', 'B')
        self.lesson('A', 'math')
        self.lesson('B', 'python')
        first, second = a.save(), b.save()
        self.assertNotEqual(report_path(a), report_path(b))
        self.assertEqual(a.list(), [first])
        self.assertEqual(b.list(), [second])
        with self.assertRaises(ValueError):
            a.verify(b.store/second)
        other = self.workspace('lab@math', 'C')
        other.restore()
        self.assertEqual((self.root/'C/projects/lab/lesson.py').read_text(), 'math')
        self.assertEqual(other.save(), first)
        self.assertEqual(other.changes(), 0)

    def test_wrong_label_blocks_save_and_scan(self):
        a = self.workspace('lab@math', 'A')
        b = self.workspace('lab@python', 'A')
        path = self.lesson('A', 'math')
        first = a.save()
        for operation in (b.save, b.changes):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(b.list(), [])
        self.assertEqual(a.list(), [first])
        self.assertEqual(path.read_text(), 'math')

    def test_unmarked_legacy_folder_requires_link(self):
        a = self.workspace('lab', 'A')
        self.lesson('A', 'old')
        old = a.save()
        b = self.workspace('lab', 'B')
        path = self.lesson('B', 'edited')
        with self.assertRaises(ValueError):
            b.save()
        self.assertFalse((path.parent/transfer.MARKER).exists())
        self.assertEqual(b.process('link').wait(), 0)
        self.assertNotEqual(old, b.save())
        self.assertEqual((a.store/old/'files/lesson.py').read_text(), 'old')
        with self.assertRaises(ValueError):
            self.workspace('lab', 'C').process('new')

    def test_invalid_key(self):
        for key in ('lab@', 'lab@a@b', 'lab@../x', 'lab@/tmp', '@x'):
            with self.assertRaises(ValueError):
                self.workspace(key, 'A')

    def test_symlink_marker(self):
        path = self.lesson('A', 'lab')
        (path.parent/transfer.MARKER).symlink_to(path)
        with self.assertRaises(ValueError):
            self.workspace('lab', 'A').save()

    def test_independent_copies_even_without_clone_support(self):
        src = self.lesson('A', 'test')
        for disabled in (True, False):
            dest = self.root/str(disabled)
            if disabled:
                with patch('storage.clone_file', return_value=False):
                    self.assertFalse(storage.copy_snapshot_file(src, dest, False))
            else:
                storage.copy_snapshot_file(src, dest, False)
            self.assertFalse(src.samefile(dest))
            dest.write_text('edit')
            self.assertEqual(src.read_text(), 'test')
            with self.assertRaises(FileExistsError):
                storage.copy_snapshot_file(src, dest, False)

    def test_disk_full_during_copy(self):
        a = self.workspace('lab', 'A')
        src = self.lesson('A', 'first')
        (src.parent/'data').write_bytes(b'keep')
        old = a.save()
        src.write_text('updated')
        with patch('storage.clone_file', return_value=False), patch('storage.shutil.copyfileobj', side_effect=OSError(errno.ENOSPC, 'full')):
            with self.assertRaises(OSError):
                a.save()
        self.assertEqual(list(a.store.iterdir()), [a.store/old])
        a.verify(a.store/old)
        self.assertNotEqual(a.save(), old)

    def test_all_group_combinations_round_trip(self):
        src = self.workspace('lab', 'A')
        folder = self.lesson('A', 'original').parent
        groups = {'d': 'veri seti.DATA.CSV', 'w': 'çalışma.pt', 'm': 'model.SAFETENSORS', 'b': 'arşiv.TAR.GZ'}
        for name in [*groups.values(), '.env', 'private.key']:
            (folder/name).write_text(name, encoding='utf8')
        stamps = set()
        for scope in ('dwb', '', 'd', 'w', 'm', 'b', 'dm', 'wb', 'dwm', 'dwmb'):
            with self.subTest(scope=scope):
                src.selection = scope
                stamp = src.save()
                self.assertNotIn(stamp, stamps)
                stamps.add(stamp)
                manifest = src.verify(src.store/stamp)
                expected = {'lesson.py'} | {groups[k] for k in scope}
                self.assertEqual(set(manifest['files']), expected)
                self.assertEqual(transfer.saved_scope(manifest), scope)
                self.assertEqual('scope' in manifest, scope != transfer.DEFAULT_SCOPE)
                self.assertEqual(src.pending(15), 0)
                dest = self.workspace('lab', 'B'+scope)
                dest.restore(stamp)
                restored = self.root/('B'+scope)/'projects/lab'
                self.assertEqual({p.name for p in restored.iterdir() if p.name != transfer.MARKER}, expected)
                for name in expected:
                    self.assertEqual((restored/name).read_bytes(), (folder/name).read_bytes())
        for stamp in stamps:
            src.verify(src.store/stamp)
