"""Regression tests for the 0.8.1 desktop scheduler and identity prompts."""
import subprocess
import unittest
from unittest.mock import Mock, patch

import desktop
from tunnel import Tunnel


class Deadline(unittest.TestCase):
    def setUp(self):
        self.now=975
        clock=patch.object(desktop.time, 'time', side_effect=lambda:self.now)
        clock.start()
        self.addCleanup(clock.stop)
        s=self.s=desktop.Desktop()
        s.w=self.workspace=Mock()
        s.w.history_key=s.w.name='math'
        s.w.c={'profile':'notebook'}
        s.w.save.return_value='saved'
        s.w.coverage={}
        s.c={'host':'fixture'}
        s.status.update(state='connected', project='math', lastOK=900, final=False)
        s.timer=Mock(final=980,checkpoint=900,period=60,record={'failures':0})
        s.end=1000
        s.due=980
        s.guard=Mock()

    def prepare(self):
        return self.s.handle(dict(action='prepare',project='math'))

    def test_deadline_during_install(self):
        def slow(config,cmd,timeout,**_):
            self.assertFalse(self.s.lock.locked())
            self.assertIn('jupyterlab==',cmd)
            self.assertLessEqual(timeout,4)
            self.now+=timeout
            raise subprocess.TimeoutExpired(cmd,timeout)
        with patch.object(desktop,'run',side_effect=slow):
            self.assertIn('final backup',self.prepare()['message'])
        self.now=980
        self.s.tick()
        self.workspace.save.assert_called_once()
        self.assertTrue(self.s.status['final'])

    def test_retry_after_cutoff_runs_save_instead(self):
        self.now=980
        with patch.object(desktop,'run') as install:
            self.assertIn('final backup', self.prepare()['message'])
            install.assert_not_called()
        self.workspace.save.assert_called_once()

    def test_background_save_during_install(self):
        self.s.due=976
        def install(config,cmd,timeout,**_):
            self.now=976
            self.assertTrue(self.s.lock.acquire(timeout=.1))
            try:
                self.s.tick()
            finally:
                self.s.lock.release()
            self.workspace.save.assert_called_once()
            return Mock(returncode=0)
        with patch.object(desktop,'run',side_effect=install):
            self.assertTrue(self.prepare()['session']['prepared'])
        self.assertEqual(self.s.due,980)

    def test_python_profile(self):
        self.workspace.c['profile']='python'
        with patch.object(desktop,'run',return_value=Mock(returncode=0)) as run:
            self.assertTrue(self.prepare()['session']['prepared'])
            cmd=run.call_args.args[1]
            self.assertIn('venv .venv',cmd)
            self.assertNotIn('pip install',cmd)
        self.assertIn('Python starter',self.s.handle(dict(action='lab',project='math'))['message'])

    def test_scan_yields_to_deadline(self):
        self.now=979
        self.s.scan=979
        self.s.tick()
        self.workspace.pending.assert_not_called()
        self.now=980
        self.s.tick()
        self.workspace.save.assert_called_once()

    def test_survey_only(self):
        self.s.scan=975
        self.workspace.pending.return_value=2
        self.s.tick()
        self.assertEqual(self.s.status['pending'],2)
        self.assertEqual(self.s.status['lastOK'],900)
        self.workspace.save.assert_not_called()

    def test_tunnel_process_read_once(self):
        class Closing(Tunnel):
            calls=0
            @property
            def proc(self):
                self.calls+=1
                return Mock(poll=lambda:None) if self.calls==1 else None
        tunnel=Closing()
        self.assertTrue(tunnel.running())
        self.assertFalse(tunnel.running())


class HostChange(unittest.TestCase):
    def test_match_requires_separate_flow_and_same_host(self):
        s=desktop.Desktop()
        q=dict(action='connect',address='student@demo.invalid',port='22',interval='1',end='5')
        fp='SHA256:'+'x'*43
        with patch.object(desktop,'probe',return_value={'changed':fp}) as probe:
            result=s.handle(q)
            self.assertTrue(result['changedHost'])
            self.assertNotIn(fp,str(result))
            for extra in [dict(approved=fp),dict(replacement='wrong'),
                          dict(port='23',replacement=fp),dict(address='x@demo.invalid',replacement=fp)]:
                self.assertIn('message',s.handle(dict(q,**extra)))
            self.assertEqual(probe.call_count,1)
            self.assertIsNone(s.c)
            probe.return_value={'fingerprint':'another key'}
            self.assertIn('message',s.handle(dict(q,replacement=fp)))
            self.assertIsNone(s.c)
            self.assertIsNone(s.trust_dir)
