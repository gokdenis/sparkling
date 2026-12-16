"""Regression tests for the 0.8.2 offline and course workflows."""
import errno
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import reader
import sample
import test_session_mac
import transfer
from test_reader import make


class Copies(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.state = home / '.labport'
        self.dest = home / 'copies'
        self.dest.mkdir()
        self.original = make(self.state, files={'lab/one.py':b'print(1)', 'lab/notes.txt':b'notes'})
        self.request = dict(action='export', project='signals@lab', stamp=self.original.name,
                            destination=str(self.dest))

    def export(self, **args):
        return reader.handle({**self.request, **args}, self.state)

    def test_selected_version_nested_and_independent(self):
        make(self.state, stamp='20261215T163215789041Z')
        folder = self.dest / self.export()['folder']
        self.assertEqual((folder/'lab/notes.txt').read_bytes(), b'notes')
        (folder/'lab/one.py').write_bytes(b'changed')
        second = self.dest / self.export()['folder']
        self.assertNotEqual(second, folder)
        self.assertEqual((folder/'lab/one.py').read_bytes(), b'changed')
        self.assertEqual((second/'lab/one.py').read_bytes(), b'print(1)')
        self.assertEqual((self.original/'files/lab/one.py').read_bytes(), b'print(1)')
        self.assertFalse((folder/'manifest.json').exists())

    def test_reject_damaged(self):
        (self.original/'files/lab/notes.txt').write_bytes(b'damaged')
        self.assertEqual(self.export(), {'error':'verification'})
        self.assertFalse(list(self.dest.iterdir()))

    def test_cannot_export_into_history(self):
        linked = self.dest/'alias'
        linked.symlink_to(self.original)
        for directory in [self.state, self.original/'files', linked]:
            self.assertEqual(self.export(destination=str(directory)), {'error':'location'})
        alias = self.state.with_name('.LABPORT')
        if alias.exists() and alias.samefile(self.state):
            self.assertEqual(self.export(destination=str(alias/'snapshots')), {'error':'location'})

    def test_cleanup_on_disk_full(self):
        with patch.object(reader.shutil, 'copyfileobj', side_effect=OSError(errno.ENOSPC, 'full')):
            self.assertEqual(self.export(), {'error':'space'})
        self.assertFalse(list(self.dest.iterdir()))

    def test_verify_export_after_copy(self):
        with patch.object(reader.shutil, 'copyfileobj', side_effect=lambda src,dst,n:dst.write(b'bad')):
            self.assertEqual(self.export(), {'error':'verification'})
        self.assertFalse(list(self.dest.iterdir()))

    def test_sample_is_separate(self):
        sample_state = self.dest.parent/'bundled'
        sample.build(sample_state)
        with patch.object(reader, 'SAMPLE', sample_state):
            def ask(action, **kw):
                return reader.handle(dict(library='sample',action=action,**kw), self.state)
            projects = ask('list')['projects']
            self.assertEqual([p['name'] for p in projects], ['Wave-lab'])
            ids = [row['id'] for row in projects[0]['entries']]
            self.assertEqual(len(ids), 3)
            for stamp, plots in zip(ids,[2,1,0]):
                result=ask('inspect',project='Wave-lab',stamp=stamp)
                self.assertEqual(sum('image' in page for page in result['preview']['pages']),plots)
            self.assertEqual(self.export(library='sample')['error'],'verification')
            self.assertEqual(ask('export',project='Wave-lab',stamp=ids[0],
                                 destination=str(self.state))['error'],'location')
            self.assertFalse((self.state/'snapshots/Wave-lab').exists())


class Upload(unittest.TestCase):
    setUp = test_session_mac.SessionTest.setUp
    send = test_session_mac.SessionTest.send
    close = test_session_mac.SessionTest.close
    start = test_session_mac.SessionTest.start

    def test_upload_and_recover(self):
        self.start()
        source = self.home/'Ödev 1.ipynb'
        data = Path('Waves.ipynb').read_bytes()
        source.write_bytes(data)
        reply = self.send('upload',project='math',source=str(source))
        self.assertEqual(reply['uploaded'],source.name)
        stamp = self.status['stamp']
        self.assertEqual((self.home/'.labport/snapshots/math'/stamp/'files'/source.name).read_bytes(),data)
        source.write_text('{"cells":[]}')
        self.assertIn('already',self.send('upload',False,project='math',source=str(source))['message'])
        self.send('disconnect')
        (self.home/'switch').touch()
        self.send('connect',**self.settings)
        self.send('restore',project='math',target='math',stamp=stamp)
        self.assertEqual((self.home/'second/projects/math'/source.name).read_bytes(),data)

    def test_unsafe_oversize_or_invalid_file(self):
        self.start()
        stamp = self.status['stamp']
        for name in ['broken.ipynb','secret.txt','.hidden.py','big.py','link.py']:
            file = self.home/name
            if name=='link.py':
                file.symlink_to(self.home/'big.py')
            else:
                file.write_bytes(b'not a notebook')
            if name=='big.py':
                with file.open('wb') as out:
                    out.truncate(transfer.COURSE_LIMIT+1)
            self.send('upload',False,project='math',source=str(file))
            self.assertEqual(stamp,self.status['stamp'])
            self.assertFalse((self.home/'first/projects/math'/name).exists())

    def test_incomplete_upload(self):
        root = self.home/'dest'
        root.mkdir()
        for name, length in [('x.py',4),('x.py',3),('../escape.py',3)]:
            header=json.dumps([name,length,hashlib.sha256(b'xyz').hexdigest()]).encode()
            with self.assertRaises((ValueError,EOFError)):
                transfer.receive_course(root,io.BytesIO(header+b'\nabc'))
        self.assertFalse(list(root.iterdir()))
        self.assertFalse((self.home/'escape.py').exists())

    def test_input_guidance(self):
        self.assertIn('minutes',self.send('connect',False,**dict(self.settings,end='0'))['message'])
        self.assertIn('user@host',self.send('connect',False,**dict(self.settings,address='bad'))['message'])
        self.send('connect',**self.settings)
        self.assertIn('letters',self.send('new',False,project='!!')['message'])
