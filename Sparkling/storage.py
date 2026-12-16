"""Private, independent copies for unchanged local snapshot files."""
import ctypes
import os
import shutil
import sys


def clone_file(source, destination):
    """Try copy-on-write. Never share a writable inode between snapshots."""
    if sys.platform == 'darwin':
        clone = getattr(ctypes.CDLL(None), 'clonefile', None)
        if clone is not None:
            return clone(os.fsencode(source), os.fsencode(destination), 0) == 0
    elif sys.platform.startswith('linux'):
        import fcntl
        # FICLONE takes an open source descriptor, with an exclusive new target.
        with source.open('rb') as src, destination.open('xb') as dst:
            try:
                fcntl.ioctl(dst, 0x40049409, src.fileno())
                return True
            except OSError:
                pass
        destination.unlink()
    return False


def copy_snapshot_file(source, destination, executable):
    destination.parent.mkdir(parents=True, exist_ok=True)
    cloned = clone_file(source, destination)
    if not cloned:
        with source.open('rb') as src, destination.open('xb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    destination.chmod(0o700 if executable else 0o600)
    return cloned
