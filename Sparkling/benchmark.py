"""Measure remote metadata hints against exact scans in temporary local folders."""
import contextlib
import io
from pathlib import Path
import tempfile
import time

from labport import Workspace


def measure(operation):
    start = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        result = operation()
    return result, round(time.perf_counter() - start, 3)


def benchmark():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / 'remote'
        home.mkdir()
        w = Workspace(dict(project='benchmark', profile='notebook'), root/'state', simulation=home)
        if w.process('new').wait():
            raise RuntimeError('Temporary project failed')
        data = home/'projects/benchmark/dataset.bin'
        with data.open('wb') as f:
            buf = bytes(range(256))*4096
            for _ in range(1024):
                f.write(buf)
        stamp, initial = measure(w.save)
        assert (w.store/stamp/'files/dataset.bin').stat().st_size == 1024**3
        print('1 GiB initial save', initial)
        for _ in range(3):
            exact, old_time = measure(w.changes)
            hint, new_time = measure(lambda: w.pending(15))
            assert exact == hint == 0
            print('full scan', old_time, 'metadata', new_time)
        same, duration = measure(w.save)
        assert stamp == same
        print('unchanged save', duration)
        (data.parent/'hello.py').write_text('print(1234)')
        assert w.pending(15) == 1
        updated, duration = measure(w.save)
        assert updated != stamp
        print('one small file changed save', duration)
        w.verify(w.store/updated)


if __name__ == '__main__':
    benchmark()
