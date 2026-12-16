import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from labport import Workspace, connection, profile
import transfer


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        config = dict(project='class1', profile='python')
        self.a = Workspace(config, self.root, self.root/'A')
        self.b = Workspace(config, self.root, self.root/'B')
        self.folder = self.root/'A/projects/class1'
        self.folder.mkdir(parents=True)
        self.file = self.folder/'ödev 01.bin'
        self.file.write_bytes(bytes(range(256))*5000)

    def test_roundtrip(self):
        for name in ['.env', '.env.local', 'model.gguf', 'key.pem']:
            (self.folder/name).write_text('skip')
        (self.folder/'link').symlink_to(self.file)
        (self.folder/'sub').mkdir()
        (self.folder/'sub/empty').touch()
        stamp = self.a.save()
        self.assertEqual(stamp, self.a.save())
        self.file.write_text('v2')
        self.a.save()
        self.assertEqual(len(self.b.list()), 2)
        self.b.restore(stamp)
        dest = self.root/'B/projects/class1'
        self.assertEqual((dest/transfer.MARKER).read_text(), 'class1')
        self.assertEqual(len([p for p in dest.rglob('*') if p.name != transfer.MARKER]), 3)
        self.assertEqual((dest/self.file.name).read_bytes(), bytes(range(256))*5000)

    def test_no_overwrite(self):
        self.a.save()
        self.file.write_text('keep')
        with self.assertRaises((OSError, ValueError)):
            self.a.restore()
        self.assertEqual(self.file.read_text(), 'keep')

    def test_corrupt_backup(self):
        stamp = self.a.save()
        (self.a.store/stamp/'files'/self.file.name).write_text('changed')
        with self.assertRaises(ValueError):
            self.b.restore()
        self.assertFalse((self.root/'B/projects/class1').exists())
        self.assertNotEqual(stamp, self.a.save())

    def test_interrupted_restore(self):
        with self.b.process('restore', stdin=-1, stderr=-1) as proc:
            proc.communicate(bytes(32) + b'["file",10,0]\npart')
            self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(list((self.root/'B/projects').iterdir()), [])

    def test_restore_changed_after_local_verification(self):
        self.a.save()
        send = transfer.send
        def changed(root, stream, **options):
            (root/self.file.name).write_text('unexpected change')
            send(root, stream, **options)
        with patch.object(transfer, 'send', changed), self.assertRaises(ValueError):
            self.b.restore()
        self.assertEqual(list((self.root/'B/projects').iterdir()), [])

    def test_restore_rereads_staged_files(self):
        stream = io.BytesIO()
        records, _ = transfer.inventory(self.folder)
        stream.write(transfer.content_digest({n: r[0] for n, r in records.items()}))
        transfer.send(self.folder, stream)
        stream.seek(0)
        stage = self.root/'stage'
        stage.mkdir()
        receive = transfer.receive
        def damage(source, root, **options):
            entries = receive(source, root, **options)
            (root/self.file.name).write_text('damaged')
            return entries
        with patch.object(transfer, 'receive', damage), self.assertRaisesRegex(ValueError, 'differ'):
            transfer.receive_restore(stream, stage)

    def test_path_escape(self):
        for name in ('../escape', '/absolute', 'folder/../escape', '.ssh/id'):
            stream = io.BytesIO(json.dumps([name, 0, 0]).encode()+b'\n')
            with self.assertRaises(ValueError):
                transfer.receive(stream, self.root)

    def test_bad_checksum(self):
        with self.assertRaisesRegex(ValueError, 'Checksum'):
            transfer.receive(io.BytesIO(b'["f",1,0]\nxwrong\n'), self.root)

    def test_validation(self):
        with self.assertRaises(ValueError):
            connection(dict(user='student', host='-option', port=22, key=''))
        with self.assertRaises(ValueError):
            profile(dict(packages=['--index-url']))
        with self.assertRaises(ValueError):
            transfer.valid('../test')

    def test_timer(self):
        clock = [0]
        with patch('labport.time.time', side_effect=lambda: clock[0]), \
             patch('labport.time.sleep', side_effect=lambda n: clock.__setitem__(0, clock[0]+n)), \
             patch.object(self.a, 'save', return_value='sample') as save:
            self.a.watch(15, 10, scan=0)
            self.assertEqual(save.call_count, 4)
            self.assertEqual(clock[0], 900)


if __name__ == '__main__':
    unittest.main()
