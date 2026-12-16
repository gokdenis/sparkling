import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from labport import Workspace
from session import Session, report_path, show_status, clock_text


class Clock:
    def __init__(self):
        self.now = 0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)/'host'
        self.w = Workspace(dict(project='demo', profile='python'), Path(tmp.name), home)
        self.file = home/'projects/demo/lesson.py'
        self.file.parent.mkdir(parents=True)
        self.file.write_text('v1')
        self.clock = Clock()
        self.timer = Session(self.w, 1, 10, 0, self.clock)
        self.out = io.StringIO()

    def record(self):
        return json.loads(report_path(self.w).read_text())

    def test_schedule(self):
        times = []
        def save():
            times.append(self.clock.now)
            return 'test'
        with patch.object(self.w,'save',save), contextlib.redirect_stdout(self.out):
            self.timer.run()
        self.assertEqual(times, [0,30,50])
        self.assertEqual(self.clock.now, 60)
        self.assertEqual(self.record()['state'], 'finished')
        self.assertEqual(self.record()['last_ok'], 50)
        self.assertEqual(self.out.getvalue().count('Reminder'), 2)
        self.assertIsNone(self.w.watch_end)

    def test_retry_and_recover(self):
        real_save = self.w.save
        times = []
        def save():
            times.append(self.clock.now)
            if self.clock.now == 30:
                self.file.write_text('v2')
                raise ConnectionError('offline')
            return real_save()
        with patch('labport.time.time', self.clock.time), patch.object(self.w,'save',save), contextlib.redirect_stdout(self.out):
            self.timer.run()
            show_status(self.w)
        self.assertEqual(times,[0,30,35,50])
        self.assertIn('SAVE FAILED',self.out.getvalue())
        self.assertIn('Verified session snapshot',self.out.getvalue())
        self.assertEqual(self.record()['failures'],1)
        self.assertEqual((self.w.store/self.record()['snapshot']/'files/lesson.py').read_text(),'v2')

    def test_final_disconnect(self):
        times = []
        def save():
            times.append(self.clock.now)
            if self.clock.now >= 50:
                raise EOFError('cut')
            return 'good'
        with patch.object(self.w,'save',save), self.assertRaisesRegex(ValueError,'unconfirmed'):
            self.timer.run()
        self.assertEqual(times, [0,30,50,55])
        self.assertEqual(self.record()['snapshot'],'good')
        self.assertEqual(self.record()['state'],'incomplete')
        self.assertEqual(self.record()['scope'],'unknown')

    def test_scan_detects_change(self):
        timer = Session(self.w, 1, 10, 15, self.clock)
        with patch.object(self.w,'save',return_value='ok'), patch.object(self.w,'changes',return_value=2) as scan:
            timer.run()
        self.assertEqual(scan.call_count, 2)

    def test_stopped(self):
        with patch.object(self.w,'save',side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.timer.run()
        self.assertEqual(self.record()['state'],'stopped')
        self.assertIsNone(self.w.watch_end)

    def test_clock_jump(self):
        def suspend(seconds):
            self.clock.now += 180
        with patch.object(self.w,'save',return_value='ok') as save, patch.object(self.clock,'sleep',suspend), self.assertRaises(ValueError):
            self.timer.run()
        self.assertEqual(save.call_count, 1)
        self.assertEqual(self.record()['state'],'incomplete')

    def test_limits(self):
        for args in [(0,1,1),(1,0,1),(1,1,-1),(1441,1,1)]:
            with self.assertRaises(ValueError):
                Session(self.w,*args)
        self.assertEqual(clock_text(3601),'01:00:01')
        self.assertEqual(clock_text(-20),'00:00:00')

    def test_exact_wall_time_with_seconds_remaining(self):
        from datetime import datetime
        self.clock.now = datetime(2026, 12, 15, 17, 44, 37).timestamp()
        end = datetime(2026, 12, 15, 17, 56).timestamp()
        timer = Session(self.w, '17:56', 10, 0, self.clock)
        calls = []
        def save():
            calls.append(self.clock.now)
            return 'ok'
        with patch.object(self.w, 'save', save), contextlib.redirect_stdout(self.out):
            timer.run()
        self.assertEqual(calls, [end - 683, end - 120, end - 20])
        self.assertEqual(self.record()['end'], end)
        self.assertEqual(self.clock.now, end)
        self.assertIn('manual save', self.record()['scope'])

    def test_midnight_requires_explicit_date(self):
        from datetime import datetime
        from session import reservation_end
        now = datetime(2026, 12, 31, 23, 58, 45).timestamp()
        self.assertEqual(reservation_end('2027-01-01 00:01', now), now + 135)
        self.assertEqual(reservation_end('15', now), now + 900)
        for value in ('00:01', '23:58', '24:00', '12:60', '', '-1',
                      '2027-01-01 23:59', '2026-02-29 12:00'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                reservation_end(value, now)

    def test_clock_change(self):
        import os
        import time
        from datetime import datetime
        from session import reservation_end
        if not hasattr(time, 'tzset'):
            self.skipTest('No tzset')
        try:
            with patch.dict(os.environ, TZ='CET-1CEST,M3.5.0,M10.5.0/3'):
                time.tzset()
                for date in ((2026, 3, 29), (2026, 10, 25)):
                    start = datetime(*date, 1, 0).timestamp()
                    with self.assertRaisesRegex(ValueError, 'Clock change'):
                        reservation_end('02:30', start)
                    self.assertEqual(reservation_end('90', start), start + 5400)
        finally:
            time.tzset()

    def test_wake_before_regular_save(self):
        timer = Session(self.w, 30, 10, 0, self.clock)
        calls = []
        def save():
            calls.append(self.clock.now)
            return 'ok'
        def sleep(seconds):
            self.clock.now += 90 if not self.clock.now else seconds
        with patch.object(self.w, 'save', save), patch.object(self.clock, 'sleep', sleep), contextlib.redirect_stdout(self.out):
            timer.run()
        self.assertEqual(calls[:2], [0, 90])
        self.assertEqual(self.clock.now, 1800)

    def test_transfer_skips_deadline(self):
        def slow():
            self.clock.now += 70
            return 'safe'
        with patch.object(self.w, 'save', slow), self.assertRaisesRegex(ValueError, 'unconfirmed'):
            self.timer.run()
        self.assertEqual(self.record()['snapshot'], 'safe')
        self.assertEqual(self.record()['state'], 'incomplete')

    def test_cancel_before_start(self):
        with patch('builtins.input', return_value=''), patch.object(Session, 'run') as run:
            self.w.watch('15', 10, confirm=True)
        run.assert_not_called()
        self.assertFalse(report_path(self.w).exists())

    def test_expired_confirmation(self):
        with patch('labport.time.time', side_effect=[0, 61]), patch('builtins.input', return_value='y'), self.assertRaisesRegex(ValueError, 'passed'):
            self.w.watch('1', 10, confirm=True)
        self.assertFalse(report_path(self.w).exists())

    def test_late_edit_is_not_in_final_backup(self):
        def late_edit(seconds):
            self.clock.now += seconds
            if self.clock.now == 55:
                self.file.write_text('v2')
        with patch('labport.time.time', self.clock.time), patch.object(self.clock, 'sleep', late_edit), contextlib.redirect_stdout(self.out):
            self.timer.run()
            show_status(self.w)
        saved = self.w.store/self.record()['snapshot']/'files/lesson.py'
        self.assertEqual(saved.read_text(), 'v1')
        self.assertEqual(self.file.read_text(), 'v2')
        self.assertIn('later edits need a manual save', self.out.getvalue())

    def test_countdown_separate_from_save_output(self):
        self.timer.live = True
        def save():
            print('transfer output')
            return 'test'
        with patch.object(self.w, 'save', save), contextlib.redirect_stdout(self.out):
            self.timer.run()
        self.assertEqual(self.out.getvalue().count('saving\ntransfer output\n'), 3)

    def test_partial_transfer_then_reconnect(self):
        import subprocess
        import sys
        original = self.w.process
        attempts = []
        def process(action, **options):
            attempts.append(self.clock.now)
            if self.clock.now == 30:
                self.file.write_text('v2')
                # Drop the subprocess after a valid inventory and a partial payload.
                program = r"""
import json, sys
print(json.dumps([{'lesson.py': ['0'*64,2,False]},dict.fromkeys('links models private environment special home same_name'.split(),0)]), flush=True)
sys.stdin.read()
sys.stdout.buffer.write(b'["lesson.py",2,384]\nv')
sys.exit(255)
"""
                return subprocess.Popen([sys.executable, '-c', program], **options)
            if self.clock.now == 35:
                self.assertEqual(len(self.w.list()), 1)
                self.assertEqual(len(list(self.w.store.glob('20*'))), 1)
                self.assertEqual(self.record()['failures'], 1)
                self.assertEqual(self.record()['scope'], 'unknown')
                self.w.verify(self.w.store/self.record()['snapshot'])
            return original(action, **options)
        with patch('labport.time.time', self.clock.time), patch.object(self.w, 'process', process), contextlib.redirect_stdout(self.out):
            self.timer.run()
        self.assertEqual(attempts, [0, 30, 35, 50])
        self.assertEqual(len(list(self.w.store.iterdir())), 2)
        self.assertEqual(self.record()['state'], 'finished')
        self.w.restore(self.record()['snapshot'], 'retry')
        self.assertEqual((self.file.parent.parent/'retry/lesson.py').read_text(), 'v2')

    def test_failed_final_save_keeps_last_pending_count(self):
        timer = Session(self.w, 1, 10, 15, self.clock)
        (self.file.parent/'weights.safetensors').touch()
        (self.w.simulation/'private_course.ipynb').touch()
        original = self.w.save
        def save():
            if self.clock.now >= 50:
                raise ConnectionError('offline')
            return original()
        def edit(seconds):
            self.clock.now += seconds
            if self.clock.now == 40:
                self.file.write_text('v2')
        with patch('labport.time.time', self.clock.time), patch.object(self.w,'save',save), patch.object(self.clock,'sleep',edit):
            with self.assertRaisesRegex(ValueError, 'unconfirmed'):
                timer.run()
        with contextlib.redirect_stdout(self.out):
            show_status(self.w)
        self.assertIn('1 pending change', self.out.getvalue())
        self.assertIn('Outside backup: 1', self.out.getvalue())
        self.assertIn('model weights', self.out.getvalue())
        self.assertEqual(self.record()['coverage']['home'], 1)
        self.assertNotIn('private_course', report_path(self.w).read_text())
        self.assertNotIn('weights.safetensors', report_path(self.w).read_text())
        self.assertEqual(self.record()['state'], 'incomplete')

    def test_old_session_record(self):
        with patch('labport.time.time', self.clock.time):
            self.timer.run()
        old = self.record()
        del old['coverage'], old['pending']
        report_path(self.w).write_text(json.dumps(old))
        with contextlib.redirect_stdout(self.out):
            show_status(self.w)
        self.assertIn('Verified session snapshot', self.out.getvalue())
