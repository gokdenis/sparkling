"""One real minute with temporary disconnected/connected test folders."""
from test_session_mac import SessionTest as Base
import unittest
import time
import json

class Timer(unittest.TestCase):
    setUp=Base.setUp
    send=Base.send
    close=Base.close
    start=Base.start

    def until(self,condition,limit=25):
        until=time.monotonic()+limit
        while time.monotonic()<until:
            self.send('status')
            if condition(self.status):
                return
            time.sleep(.5)
        self.fail('Last state: '+str(self.status))

    def test_deadline(self):
        self.settings['end']='1'
        self.start()
        folder=self.home/'first/projects/math'
        marker=self.home/'offline'
        marker.touch()
        (folder/'work.py').write_text('checkpoint')
        self.until(lambda s:s.get('state')=='uncertain',42)
        marker.unlink()
        self.until(lambda s:s.get('state')=='connected' and not s.get('issue'))
        (folder/'work.py').write_text('final')
        self.until(lambda s:s.get('final'))
        (folder/'work.py').write_text('late')
        self.until(lambda s:s['state']=='ended')
        report=json.loads((self.home/'.labport/sessions/math.json').read_text())
        self.assertEqual(report['state'],'finished')
        self.assertGreaterEqual(report['failures'],1)
        self.assertEqual((self.home/'.labport/snapshots/math'/report['snapshot']/'files/work.py').read_text(),'final')
        self.assertFalse(self.status['monitor'])
        self.send('save',False,project='math')

    def test_outage_through_deadline(self):
        self.settings['end']='1'
        self.start()
        folder=self.home/'first/projects/math'
        work=folder/'work.py'
        work.write_text('safe')
        self.send('save',project='math')
        saved=self.status['stamp']
        ok=self.status['lastOK']
        (self.home/'offline').touch()
        work.write_text('not yet saved')
        self.send('save',project='math')
        self.assertEqual(self.status['state'],'uncertain')
        self.assertTrue(self.status['issue'])
        self.until(lambda s:s['state']=='ended',70)
        self.assertFalse(self.status['final'])
        self.assertFalse(self.status['monitor'])
        self.assertEqual(self.status['stamp'],saved)
        self.assertEqual(self.status['lastOK'],ok)
        report=json.loads((self.home/'.labport/sessions/math.json').read_text())
        self.assertEqual(report['state'],'incomplete')
        self.assertGreater(report['failures'],1)
        self.assertEqual(report['snapshot'],saved)
        self.assertEqual((self.home/'.labport/snapshots/math'/saved/'files/work.py').read_text(),'safe')
        self.assertEqual(work.read_text(),'not yet saved')
