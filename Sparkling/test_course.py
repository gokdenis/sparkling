import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from labport import Workspace
from transfer import import_course, preview


class CourseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / 'a'
        self.project = self.home / 'projects' / 'lab'
        self.project.mkdir(parents=True)
        self.c = dict(project='lab', profile='notebook')
        self.w = Workspace(self.c, self.root, self.home)
        self.name = 'ödev 01.ipynb'
        self.data = json.dumps({'cells': [{'outputs': [{'text': ['10']}]}]})
        (self.home/self.name).write_text(self.data)
        (self.home/'start.py').write_text('print(10)')

    def test_preview(self):
        (self.project/'a.py').write_bytes(b'123')
        (self.project/'.venv').mkdir()
        (self.project/'.venv/hidden').touch()
        (self.project/'large.gguf').touch()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            preview(self.project, self.home)
        result = out.getvalue()
        self.assertIn('3 bytes', result)
        self.assertIn('large.gguf', result)
        self.assertNotIn('hidden', result)
        self.assertIn('outside this backup', result)
        self.assertFalse(self.w.list())

    def test_restore_with_saved_output(self):
        self.w.import_files([self.name, 'start.py'])
        (self.project/self.name).write_text(self.data + '\n')
        self.assertEqual((self.home/self.name).read_text(), self.data)
        self.w.save()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w.inspect_latest()
        self.assertIn('2 verified files', out.getvalue())
        second = Workspace(self.c, self.root, self.root/'b')
        second.restore()
        self.assertEqual((self.root/'b/projects/lab'/self.name).read_text(), self.data+'\n')

    def test_existing(self):
        (self.project/self.name).write_text('keep')
        with self.assertRaises(FileExistsError):
            import_course(self.project, self.home, ['start.py', self.name])
        self.assertEqual((self.project/self.name).read_text(), 'keep')
        self.assertFalse((self.project/'start.py').exists())

    def test_missing(self):
        with self.assertRaises(FileNotFoundError):
            import_course(self.project, self.home, ['start.py', 'missing.py'])
        self.assertFalse((self.project/'start.py').exists())

    def test_reject_unsafe(self):
        (self.home/'link.py').symlink_to(self.home/'start.py')
        for name in ('link.py', '../start.py', '.secret.py', 'f.txt', '/etc/test.py'):
            with self.subTest(name=name), self.assertRaises((ValueError, OSError)):
                import_course(self.project, self.home, [name])
        self.assertFalse(list(self.project.iterdir()))

    def test_preview_identifies_duplicate_home_copy_and_exclusions(self):
        (self.project/self.name).write_text('other copy')
        (self.project/'weights.safetensors').write_text('model')
        (self.project/'pointer').symlink_to(self.home/'start.py')
        (self.project/'.env.local').write_text('private')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            preview(self.project, self.home)
        for word in ('same name in project', 'model weights', 'symbolic link',
                     'possible credentials', 'Unsaved changes', 'separate copy'):
            self.assertIn(word, out.getvalue())

    def test_counts_only_in_save_and_change_scan(self):
        (self.project/'work.py').write_text('ok')
        (self.project/'.venv').mkdir()
        (self.project/'.venv'/'nested.py').write_text('ignored')
        (self.project/'personal.key').write_text('private')
        (self.project/'trained.gguf').write_text('model')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            first = self.w.save()
            self.assertEqual(self.w.changes(), 0)
            self.assertEqual(self.w.save(), first)
        self.assertEqual(self.w.coverage, dict(home=2, same_name=0, models=1, groups=0, environment=1, private=1, links=0, special=0))
        for word in ('personal.key', 'trained.gguf', self.name, 'nested.py'):
            self.assertNotIn(word, out.getvalue())
        self.assertEqual(out.getvalue().count('Outside backup: 2'), 3)
        self.assertEqual(list(self.w.verify(self.w.store/first)['files']), ['work.py'])

    def test_empty_scope_retains_backup(self):
        path = self.project/'work.py'
        path.write_text('work')
        first = self.w.save()
        path.unlink()
        (self.project/'.env').touch()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            preview(self.project, self.home)
            for operation in (self.w.changes, self.w.save):
                with self.assertRaisesRegex(ValueError, 'No eligible files'):
                    operation()
        self.assertIn('Nothing to back up', out.getvalue())
        self.assertEqual(self.w.list(), [first])
        self.w.verify(self.w.store/first)

    def test_bad_coverage_rejected(self):
        for counts in ({}, {'home': 0}, dict.fromkeys('links models private environment special home same_name'.split(), -1)):
            with self.assertRaisesRegex(ValueError, 'coverage'):
                self.w.read_scan(json.dumps([{}, counts]))

    def test_imported_copies_do_not_prompt_reimport(self):
        self.w.import_files([self.name, 'start.py'])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w.save()
        self.assertIn('Edit the project copy', out.getvalue())
        self.assertNotIn('import missing', out.getvalue())

    def test_only_starter_file_warning(self):
        (self.project/'hello.py').write_text('hello')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w.save()
        self.assertIn('Only hello.py is eligible', out.getvalue())
