"""Windows bridge behaviour that can be checked on any computer.

Real WebView2, file dialogs and message boxes are replaced by stubs. A pass
here does not verify Windows itself: see PILOT.md for the open device test.
"""
import threading
import unittest
from unittest.mock import patch

import windows


class Service:
    def __init__(self):
        self.c = {'host': 'demo'}
        self.calls = []

    def handle(self, request):
        self.calls.append(request['action'])
        return {'session': {'state': 'connected'}}


class Bridge(unittest.TestCase):
    def setUp(self):
        with patch.object(windows.desktop, 'Desktop', Service):
            self.bridge = windows.Bridge(lambda kind: None, lambda path: None, lambda url: None)
        self.messages = []
        patcher = patch.object(windows, 'ask', lambda text, flags: self.messages.append(text) or 6)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, channel, **fields):
        return self.bridge.dispatch(self.bridge.token, channel, fields)

    def test_status_and_history_answer_during_a_long_operation(self):
        with self.bridge.lock, patch.object(windows.reader, 'handle', return_value={'projects': []}):
            self.assertEqual(self.call('session', action='status'), {'session': {'state': 'connected'}})
            self.assertEqual(self.call('reader', action='list'), {'projects': []})
            # A second long operation is refused at once instead of queueing.
            self.assertEqual(self.call('session', action='save', project='lab'), {'busy': True})
        self.assertEqual(self.bridge.service.calls, ['status'])
        self.assertEqual(self.call('session', action='save', project='lab'), {'session': {'state': 'connected'}})

    def test_close_during_work_is_explained(self):
        with self.bridge.lock:
            self.assertFalse(self.bridge.closing())
        self.assertEqual(self.messages, [windows.BUSY])
        self.assertTrue(self.bridge.closing())
        self.assertTrue(self.bridge.stopping)
        self.assertEqual(self.call('session', action='status'), {'busy': True})

    def test_requests_need_the_window_token(self):
        self.assertEqual(self.bridge.dispatch('0' * 64, 'session', {'action': 'status'}),
                         {'message': 'Request blocked.'})
        self.assertEqual(self.call('session', action='status', source='x'), {'message': 'Request blocked.'})

    def test_reader_requests_do_not_overlap(self):
        started, release = threading.Event(), threading.Event()
        def slow(request):
            started.set()
            release.wait(5)
            return {'projects': []}
        with patch.object(windows.reader, 'handle', slow):
            worker = threading.Thread(target=self.call, args=('reader',), kwargs={'action': 'list'})
            worker.start()
            started.wait(5)
            self.assertEqual(self.call('reader', action='list'), {'busy': True})
            self.assertEqual(self.call('session', action='status'), {'session': {'state': 'connected'}})
            release.set()
            worker.join(5)


if __name__ == '__main__':
    unittest.main()


class Backdrop(unittest.TestCase):
    """The title bar follows the dark theme even where newer attributes fail."""
    class Dwm:
        def __init__(self, supported):
            self.supported, self.calls = supported, []
        def DwmSetWindowAttribute(self, hwnd, attribute, value, size):
            self.calls.append((hwnd, attribute, size))
            return 0 if attribute in self.supported else -2147024809

    def test_windows_11_gets_dark_title_bar_corners_and_mica(self):
        dwm = self.Dwm({20, 33, 38})
        self.assertEqual(windows.backdrop(7, dwm), [20, 33, 38])
        self.assertTrue(all(call[0] == 7 and call[2] == 4 for call in dwm.calls))

    def test_older_windows_10_falls_back_and_skips_mica(self):
        dwm = self.Dwm({19})
        self.assertEqual(windows.backdrop(7, dwm), [19])
        self.assertEqual([call[1] for call in dwm.calls], [20, 19, 33, 38])
