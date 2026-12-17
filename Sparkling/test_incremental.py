import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import labport
from labport import Workspace, parse_inventory
import transfer


class Incremental(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)/'source'
        self.w = Workspace(dict(project='demo', profile='python'), Path(tmp.name), home)
        self.root = home/'projects/demo'
        self.root.mkdir(parents=True)
        self.big = self.root/'large.bin'
        self.big.write_bytes(b'a' * 2_000_000)
        self.small = self.root/'lesson.py'
        self.small.write_bytes(b'old')
        self.first = self.w.save()

    def test_progress_reports_save_and_restore(self):
        reports = []
        self.w.progress = lambda *row: reports.append(row)
        self.big.write_bytes(b'b' * 2_000_000)
        with contextlib.redirect_stdout(io.StringIO()):
            stamp = self.w.save()
            backup = [r for r in reports if r[0] == 'backup']
            self.assertEqual(backup[0][1], 0)
            self.assertEqual(backup[-1][1:3], (2_000_000, 2_000_000))
            self.assertEqual([r[1] for r in backup], sorted(r[1] for r in backup))
            reports.clear()
            self.w.restore(stamp, 'copy')
        restore = [r for r in reports if r[0] == 'restore']
        self.assertEqual(restore[-1][1:3], (2_000_003, 2_000_003))
        self.assertEqual((self.root.parent/'copy/large.bin').read_bytes(), b'b' * 2_000_000)

    def test_failing_progress_never_stops_a_save(self):
        def broken(*row):
            raise OSError('disk full')
        self.w.progress = broken
        self.small.write_bytes(b'changed')
        with contextlib.redirect_stdout(io.StringIO()):
            stamp = self.w.save()
        self.assertEqual((self.w.store/stamp/'files/lesson.py').read_bytes(), b'changed')

    def test_equal_size_edit_and_noop(self):
        info = self.small.stat()
        self.small.write_bytes(b'new')
        os.utime(self.small, ns=(info.st_atime_ns, info.st_mtime_ns))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w.changes()
            self.assertEqual(self.w.list(), [self.first])
            stamp = self.w.save()
            self.assertEqual(self.w.save(), stamp)
        self.assertIn('File payload received: 3 bytes (1 files)', out.getvalue())
        self.assertIn('File payload received: 0 bytes (0 files)', out.getvalue())
        (self.w.store/stamp/'files/large.bin').write_bytes(b'edit')
        self.w.verify(self.w.store/self.first)

    def test_removed_and_recoverable(self):
        self.small.unlink()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            stamp = self.w.save()
        self.assertIn('REMOVED from scope', out.getvalue())
        self.assertIn('0 bytes (0 files)', out.getvalue())
        self.assertFalse((self.w.store/stamp/'files/lesson.py').exists())
        self.w.restore(self.first, 'older')
        self.assertEqual((self.root.parent/'older/lesson.py').read_bytes(), b'old')
        self.big.unlink()
        with self.assertRaises(ValueError):
            self.w.save()
        self.assertEqual(self.w.list(), [stamp, self.first])

    def test_interrupted_save(self):
        code = """import sys,json
print(json.dumps([{'x': ['a'*64,100,False]},dict.fromkeys('links models groups private environment special home same_name'.split(),0)]), flush=True)
sys.stdin.read()
sys.stdout.buffer.write(b'["x",100,384]\\nshort')
"""
        def broken(action, **kw):
            return subprocess.Popen([sys.executable,'-c',code], **kw)
        with patch.object(self.w,'process',broken), self.assertRaises(labport.SaveError) as caught:
            self.w.save()
        self.assertIsInstance(caught.exception.__cause__, EOFError)
        self.assertEqual(list(self.w.store.iterdir()), [self.w.store/self.first])
        self.w.verify(self.w.store/self.first)

    def test_corrupt_latest(self):
        self.small.write_bytes(b'updated')
        second = self.w.save()
        (self.w.store/second/'files/lesson.py').write_bytes(b'corrupt')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w.history()
            third = self.w.save()
        self.assertIn('FAILED verification', out.getvalue())
        self.assertIn('File payload received: 7 bytes', out.getvalue())
        self.w.verify(self.w.store/third)
        self.assertEqual(len(self.w.list()), 3)

    def test_mid_transfer_edit(self):
        original = transfer.send
        def edit(*args):
            original(*args)
            self.small.write_bytes(b'changed')
        with patch.object(transfer,'send',edit), self.assertRaisesRegex(ValueError,'changed'):
            transfer.incremental(self.root, io.BytesIO(b'[]'), io.BytesIO())

    def test_unsafe_inventory(self):
        import json
        for name in ('../escape', '/absolute', '.ssh/key', 'dir/../../file'):
            with self.assertRaises(ValueError):
                parse_inventory({name: ['0'*64,4,False]})

    def test_space_for_full_copy_before_payload(self):
        self.small.write_bytes(b'new')
        with patch('labport.shutil.disk_usage') as disk, patch('transfer.receive') as receive:
            disk.return_value.free = 1024
            with self.assertRaisesRegex(ValueError, 'Not enough local space'):
                self.w.save()
            receive.assert_not_called()
        self.assertEqual(list(self.w.store.iterdir()), [self.w.store/self.first])
        self.w.verify(self.w.store/self.first)
        self.assertNotEqual(self.w.save(), self.first)

    def test_noop_does_not_require_another_copy(self):
        with patch('labport.shutil.disk_usage') as disk:
            disk.return_value.free = 1
            self.assertEqual(self.w.save(), self.first)
            disk.assert_not_called()

    def test_removal_still_needs_space(self):
        self.small.unlink()
        with patch('labport.shutil.disk_usage') as disk:
            disk.return_value.free = 100
            with self.assertRaisesRegex(ValueError, 'Not enough local space'):
                self.w.save()
        self.assertEqual(self.w.list(), [self.first])

class Survey(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)/'remote'
        self.w=Workspace(dict(project='demo',profile='python'),Path(tmp.name),home)
        self.root=home/'projects/demo'
        self.root.mkdir(parents=True)
        self.file=self.root/'a.py'
        self.file.write_bytes(b'old')
        self.stamp=self.w.save()

    def test_metadata_survey_and_integrity(self):
        with patch.object(self.w,'baseline',side_effect=AssertionError):
            self.assertEqual(self.w.pending(5),0)
            info=self.file.stat()
            self.file.write_bytes(b'new')
            os.utime(self.file,ns=(info.st_atime_ns,info.st_mtime_ns))
            self.assertEqual(self.w.pending(5),1)
            self.file.rename(self.root/'b.py')
            self.assertEqual(self.w.pending(5),2)
        self.w.save()
        self.assertEqual(self.w.pending(5),0)

    def test_hints_never_authorize_restore_or_save(self):
        (self.w.store/self.stamp/'files/a.py').write_bytes(b'bad')
        self.assertEqual(self.w.pending(5),0)
        with self.assertRaises(ValueError):
            self.w.restore(self.stamp,'copy')
        stamp=self.w.save()
        self.assertNotEqual(stamp,self.stamp)
        self.w.verify(self.w.store/stamp)

    def test_failed_save_keeps_baseline(self):
        self.file.write_bytes(b'edit')
        with patch('labport.shutil.disk_usage') as disk:
            disk.return_value.free=0
            with self.assertRaises(ValueError):
                self.w.save()
        self.assertEqual(self.w.pending(5),1)
