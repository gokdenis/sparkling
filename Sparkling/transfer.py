"""Small transfer agent. Runs unchanged on both sides, using only Python 3."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import sys
import tempfile
import unicodedata

SKIP = {'.git', '.venv', 'venv', '__pycache__', '.ssh', '.aws', '.env',
        '.cache', 'node_modules', 'id_rsa', 'id_ed25519', '.ipynb_checkpoints'}
CHUNK = 1024 * 1024


# Data, training checkpoints, archives and binaries stay included by default.
# Downloadable weights require explicit opt-in. The same selection travels
# through every save phase.
DEFAULT_SCOPE = 'dwb'
ALL_SCOPE = 'dwmb'
# Before 0.9.1 archives and binaries were always saved. Their manifests store
# 'selection' over 'dwm'; newer manifests store 'scope' over ALL_SCOPE.
LEGACY_SCOPE = 'dwm'


class Changed(ValueError):
    """Project files changed while they were read. A later attempt can succeed."""


class HistoryError(ValueError):
    """The remote folder does not belong to this project history."""


class Missing(ValueError):
    """The project folder is absent or replaced by a link."""


def failure_kind(error):
    """Short, stable label that lets the client explain a remote failure."""
    for kind, cls in (('history', HistoryError), ('changed', Changed), ('missing', Missing)):
        if isinstance(error, cls):
            return kind
    return 'space' if getattr(error, 'errno', 0) == 28 else 'remote'


def scope(value, groups=ALL_SCOPE):
    if not isinstance(value, str) or value != ''.join(k for k in groups if k in value):
        raise ValueError('Invalid backup preferences')
    return value


def saved_scope(manifest):
    """Selection recorded in a manifest, upgraded from releases before 0.9.1."""
    if 'scope' in manifest:
        return scope(manifest['scope'])
    # Older releases had no archive group and always kept those files.
    return scope(scope(manifest.get('selection', 'dw'), LEGACY_SCOPE) + 'b')


def category(path):
    suffix = path.suffix.lower()
    if suffix in ('.safetensors', '.gguf'):
        return 'm'
    if suffix in ('.pt', '.pth', '.ckpt', '.onnx', '.h5', '.keras'):
        return 'w'
    if suffix in ('.csv', '.tsv', '.parquet', '.npz', '.npy', '.jsonl', '.arrow', '.feather'):
        return 'd'
    if suffix in ('.bin', '.pkl', '.pickle', '.joblib', '.zip', '.tar', '.gz', '.tgz',
                  '.bz2', '.xz', '.zst', '.7z', '.rar'):
        return 'b'
    return 'other'


def size_report(root):
    groups = {k: [0, 0] for k in (*ALL_SCOPE, 'other')}
    for path in files(root, marked=True, selection=ALL_SCOPE):
        group = groups[category(path)]
        group[0] += 1
        group[1] += path.stat().st_size
    return groups


def windows_name(part):
    stem = part.split('.')[0].rstrip().upper()
    return not (part.endswith((' ', '.')) or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
                or re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]', stem))


def portable(part):
    if os.name == 'nt' and not windows_name(part):
        raise ValueError('Unsupported Windows filename')
    return part


# Room for the local snapshot folder within the classic Windows path limit.
WINDOWS_NAME_LIMIT = 160


def stored_id(name):
    return hashlib.sha256(name.encode('utf-8', 'surrogatepass')).hexdigest()


def fold(name):
    # macOS and Windows disks usually ignore letter case and Unicode composition.
    return unicodedata.normalize('NFC', name).casefold()


def escaped_names(names, windows=None):
    """Return {name: id} for project paths this computer cannot store as they are.

    Linux allows names that clash on case-insensitive disks or that Windows
    reserves. Those files keep their original path in the manifest and are
    stored under an id, so nothing is skipped or overwritten.
    """
    windows = os.name == 'nt' if windows is None else windows
    owners = {}
    escaped = {}
    for name in sorted(names):
        parts = name.split('/')
        prefixes = ['/'.join(parts[:i]) for i in range(1, len(parts) + 1)]
        try:
            name.encode('utf-8')
            unsafe = windows and (len(name) > WINDOWS_NAME_LIMIT or not all(map(windows_name, parts)))
        except UnicodeEncodeError:
            unsafe = True
        unsafe = unsafe or any(owners.get(fold(p), p) != p for p in prefixes)
        if unsafe:
            escaped[name] = stored_id(name)
        else:
            for p in prefixes:
                owners.setdefault(fold(p), p)
    return escaped


def linked(path):
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def readable(path):
    if linked(path) or not path.is_file():
        raise ValueError('Expected regular file')
    return os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                   getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))


def valid(name):
    if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}', name):
        raise ValueError('Use a short project name starting with a letter or digit')
    return portable(name)


MARKER = '.labport-history'


def history_key(key):
    if not isinstance(key, str):
        raise ValueError('Enter project or project@label')
    name, separator, label = key.partition('@')
    valid(name)
    if separator:
        valid(label)
    return portable(key)


def check_history(dest, key, required=False, create=False):
    if dest.is_symlink() or not dest.is_dir():
        raise Missing('Missing project or unsafe directory')
    marker = dest / MARKER
    if not os.path.lexists(marker):
        if required:
            raise HistoryError('Unlinked folder with existing history. Inspect (17) and preview (15). '
                               'Choose project@label for separate work or link (22) to continue.')
        if create:
            with marker.open('x', encoding='ascii') as out:
                out.write(key)
        return
    if marker.is_symlink() or not marker.is_file():
        raise ValueError('Unsafe project history marker')
    with marker.open('rb') as src:
        if src.read(128) != key.encode('ascii'):
            raise HistoryError('Different project history. Check your project@label in setup.')


def skip(name, selection=DEFAULT_SCOPE):
    return (name in SKIP or name.startswith('.env.') or name.endswith(('.pem', '.key'))
            or ('m' not in selection and name.lower().endswith(('.gguf', '.safetensors'))))


def files(root, excluded=None, marked=False, selection=DEFAULT_SCOPE):
    if linked(root) or not root.is_dir():
        raise Missing('Missing project or unsafe directory: ' + str(root))
    for p in sorted(root.iterdir()):
        if marked and p.name == MARKER:
            continue
        if skip(p.name, selection) or linked(p):
            if excluded is not None:
                excluded.append(p)
            continue
        if p.is_dir():
            yield from files(p, excluded, selection=selection)
        elif p.is_file():
            if category(p) == 'other' or category(p) in selection:
                yield p
            elif excluded is not None:
                excluded.append(p)
        elif excluded is not None:
            excluded.append(p)


def copy_bytes(src, dst, size):
    digest = hashlib.sha256()
    while size:
        data = src.read(min(size, CHUNK))
        if not data:
            raise EOFError('Transfer interrupted')
        if dst is not None:
            dst.write(data)
        digest.update(data)
        size -= len(data)
    return digest.hexdigest()


def send_file(path, name, out, executables=None):
    with path.open('rb') as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('Not a regular file')
        header = [name, before.st_size, before.st_mode & 0o700]
        if executables is not None:
            header[2] = 0o700 if name in executables else 0o600
        out.write(json.dumps(header).encode() + b'\n')
        sha = copy_bytes(f, out, before.st_size)
        if before.st_mtime_ns != os.fstat(f.fileno()).st_mtime_ns:
            raise Changed('File changed during transfer. Save and retry.')
        out.write(sha.encode() + b'\n')


def send(root, out, selected=None, selection=DEFAULT_SCOPE, executables=None, extra=()):
    # Only incremental saves use a selection and omit the root marker.
    for p in files(root, marked=selected is not None, selection=selection):
        name = p.relative_to(root).as_posix()
        if selected is None or name in selected:
            send_file(p, name, out, executables)
    # Files stored under an id locally, sent with their original project path.
    for name, path in extra:
        send_file(path, name, out, executables)
    out.write(b'null\n')
    out.flush()


def receive(stream, root, allow_empty=False, selection=DEFAULT_SCOPE, place=None):
    entries = {}
    while True:
        line = stream.readline(32768)
        if not line:
            raise EOFError('No complete transfer received')
        item = json.loads(line)
        if item is None:
            if not entries and not allow_empty:
                raise ValueError('No eligible files. Save a project file first.')
            return entries
        name, size, mode = item
        if (not isinstance(name, str) or any(x in ('', '.', '..') or skip(x, selection)
                for x in name.split('/')) or '\\' in name or type(size) is not int
                or size < 0 or type(mode) is not int or name in entries):
            raise ValueError('Invalid file header')
        if category(Path(name)) != 'other' and category(Path(name)) not in selection:
            raise ValueError('Unexpected file group')
        if place is None and os.name == 'nt' and not all(map(windows_name, name.split('/'))):
            raise ValueError('Invalid file header')
        path = root / name if place is None else place(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as f:
            sha = copy_bytes(stream, f, size)
        if stream.readline(66) != sha.encode() + b'\n':
            raise ValueError('Checksum mismatch')
        path.chmod(0o600 | (mode & 0o100))
        entries[name] = sha


def project(name):
    parent = Path.home() / 'projects'
    if parent.is_symlink():
        raise ValueError('Refusing a linked projects folder')
    return parent / valid(name)


def course_file(name):
    return (isinstance(name, str) and name.isprintable()
            and not name.startswith('.') and not skip(name)
            and '/' not in name and chr(92) not in name
            and name.endswith(('.ipynb', '.py')))


COURSE_LIMIT = 12 * 1024 * 1024


def receive_course(dest, stream):
    name, size, expected = json.loads(stream.readline(4096))
    if (not course_file(name) or type(size) is not int or not 0 <= size <= COURSE_LIMIT
            or not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected)):
        raise ValueError('Invalid lesson header')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / 'lesson'
        with staged.open('xb') as output:
            actual = copy_bytes(stream, output, size)
        if expected != actual:
            raise ValueError('Lesson transfer incomplete')
        # An atomic link fails if another file or symlink already has this name.
        try:
            os.link(staged, dest / name)
        except FileExistsError:
            return 'exists'
    return actual


def outside_project(home):
    return sorted(p for p in home.iterdir()
                  if course_file(p.name) and not p.is_symlink() and p.is_file())


REASONS = {
    'links': 'symbolic link',
    'models': 'model weights',
    'groups': 'file group turned off in backup options',
    'private': 'possible credentials or private settings',
    'environment': 'environment, cache or version history',
    'special': 'unsupported file type',
}


def exclusion(path):
    if path.is_symlink():
        return 'links'
    if category(path) in ('m', 'w'):
        return 'models'
    if path.name in ('.ssh', '.aws', 'id_rsa', 'id_ed25519') or path.name.startswith('.env') or path.name.endswith(('.pem', '.key')):
        return 'private'
    if category(path) in ('d', 'b') and not skip(path.name) and path.is_file():
        return 'groups'
    return 'environment' if skip(path.name) else 'special'


def coverage(root, excluded, outside):
    counts = dict.fromkeys(REASONS, 0)
    for path in excluded:
        counts[exclusion(path)] += 1
    counts['home'] = len(outside)
    counts['same_name'] = sum(os.path.lexists(root / p.name) for p in outside)
    return counts


def describe_coverage(counts):
    skipped = sum(counts[k] for k in REASONS)
    if skipped:
        reasons = ', '.join(f'{counts[k]} {reason}' for k, reason in REASONS.items() if counts[k])
        print(f'Excluded files or folders: {skipped} ({reasons}). Review with preview (15).')
    if counts['models']:
        print('Keep a separate copy of trained weights before your reservation ends.')
    if counts['home']:
        print(f"Outside backup: {counts['home']} Python or notebook file(s) in home.")
        if counts['same_name']:
            print(f"{counts['same_name']} also have a matching name in the project. "
                  "Edit the project copy. Home originals do not sync.")
        if counts['home'] > counts['same_name']:
            print('Review with preview (15) and import missing files (16).')


def preview(dest, home, key=None, selection=DEFAULT_SCOPE):
    excluded = []
    total = count = 0
    if os.path.lexists(dest / MARKER):
        if key is not None:
            check_history(dest, key)
        print('  - .labport-history (reserved local history label)')
    for p in files(dest, excluded, marked=True, selection=selection):
        size = p.stat().st_size
        print(f'  + {str(p.relative_to(dest))!r}  {size:,} bytes')
        total += size
        count += 1
    for p in excluded:
        print(f'  - {str(p.relative_to(dest))!r}  skipped ({REASONS[exclusion(p)]})')
    outside = outside_project(home)
    for p in outside:
        hint = ' · same name in project, check which copy you edit' if os.path.lexists(dest / p.name) else ''
        print(f'  ! {p.name!r} in home is outside this backup{hint}')
    unit = 'file' if count == 1 else 'files'
    print(f'{count} eligible {unit} · {total:,} bytes · preview only')
    if not count:
        print('Nothing to back up. Save a file inside this project first.')
    describe_coverage(coverage(dest, excluded, outside))
    print('Save open editors first. Unsaved changes are invisible to Sparkling.')


def import_course(dest, home, names):
    if not isinstance(names, list) or not names or not all(map(course_file, names)):
        raise ValueError('Select .py or .ipynb basenames from the remote home folder')
    if dest.is_symlink() or not dest.is_dir():
        raise ValueError('Create the project first')
    if len(set(names)) != len(names):
        raise ValueError('Duplicate names')
    for name in names:
        if os.path.lexists(dest / name):
            raise FileExistsError(f'Project already contains {name!r}. No files copied.')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        for name in names:
            fd = os.open(home / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as src:
                before = os.fstat(fd)
                if not stat.S_ISREG(before.st_mode):
                    raise ValueError('Only regular files are supported')
                with (Path(tmp) / name).open('xb') as dst:
                    shutil.copyfileobj(src, dst, CHUNK)
                if os.fstat(fd).st_mtime_ns != before.st_mtime_ns:
                    raise ValueError('Source changed during copy. Retry after saving.')
        for name in names:
            os.link(Path(tmp) / name, dest / name)
            print(f'Copied {name!r}')
    print('Edit the copies in', dest, 'then run save. Originals stay in home.')


def fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inventory(root, marked=False, excluded=None, selection=DEFAULT_SCOPE):
    records, versions = {}, {}
    for path in files(root, excluded, marked=marked, selection=selection):
        name = path.relative_to(root).as_posix()
        with path.open('rb') as src:
            info = os.fstat(src.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('Not a regular file')
            sha = copy_bytes(src, None, info.st_size)
            versions[name] = fingerprint(info)
            records[name] = [sha, info.st_size, bool(info.st_mode & 0o100)]
    return records, versions


def scan_project(root, home, selection=DEFAULT_SCOPE):
    excluded = []
    records, versions = inventory(root, marked=True, excluded=excluded, selection=selection)
    outside = outside_project(home) if home is not None else []
    return [records, coverage(root, excluded, outside)], versions


def incremental(root, incoming, outgoing, home=None, selection=DEFAULT_SCOPE):
    payload, before = scan_project(root, home, selection)
    records = payload[0]
    # Hand the client the metadata from the same inventory as the hashes.
    # A failed or changing transfer must never publish this baseline.
    outgoing.write(json.dumps(payload + [before]).encode() + b'\n')
    outgoing.flush()
    request = json.load(incoming)
    if request is None:  # Local storage check cancelled the transfer.
        return
    if not isinstance(request, list) or not all(isinstance(n, str) and n in records for n in request):
        raise ValueError('Invalid transfer request')
    send(root, outgoing, set(request), selection)
    # The receiver waits for a successful process exit before committing.
    after = {p.relative_to(root).as_posix(): fingerprint(p.stat()) for p in files(root, marked=True, selection=selection)}
    if before != after:
        raise Changed('Project changed during transfer. Save again.')
    return bool(records)


def content_digest(hashes):
    """Fixed-size commitment to all relative paths and SHA-256 values."""
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).digest()


def receive_restore(stream, stage, selection=DEFAULT_SCOPE):
    expected = stream.read(32)
    if len(expected) != 32:
        raise EOFError('Missing restore digest')
    entries = receive(stream, stage, selection=selection)
    # Check actual disk contents against the verified snapshot before publication.
    records, _ = inventory(stage, selection=selection)
    actual = {name: row[0] for name, row in records.items()}
    if entries != actual or content_digest(actual) != expected:
        raise ValueError('Restored files differ from the verified backup. Restore cancelled.')
    return entries


def remote(action, name, key, existing=None, selection=DEFAULT_SCOPE):
    scope(selection)
    os.umask(0o077)
    dest = project(name)
    if history_key(key).partition('@')[0] != name:
        raise ValueError('History and project differ')
    if action in ('save', 'changes', 'survey', 'import', 'guard', 'link'):
        check_history(dest, key, required=bool(existing), create=action == 'link')
    if action == 'sizes':
        check_history(dest, key, required=True)
        print(json.dumps(size_report(dest)))
        return
    if action == 'upload':
        check_history(dest, key, required=True)
        print(receive_course(dest, sys.stdin.buffer))
        return
    if action in ('link', 'guard'):
        return
    if action == 'preview':
        preview(dest, Path.home(), key, selection)
    elif action == 'import':
        import_course(dest, Path.home(), json.load(sys.stdin))
    elif action == 'survey':
        print(json.dumps({p.relative_to(dest).as_posix(): fingerprint(p.stat())
                          for p in files(dest, marked=True, selection=selection)}))
    elif action == 'changes':
        print(json.dumps(scan_project(dest, Path.home(), selection)[0]))
    elif action == 'save':
        if incremental(dest, sys.stdin.buffer, sys.stdout.buffer, Path.home(), selection):
            check_history(dest, key, create=True)
    elif action == 'restore':
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp) / 'data'
            stage.mkdir()
            if os.path.lexists(dest):
                raise FileExistsError('Project exists. Restore under another name.')
            entries = receive_restore(sys.stdin.buffer, stage, selection)
            if os.path.lexists(stage / MARKER):
                raise ValueError('Backup contains a reserved history filename. Original files kept.')
            check_history(stage, key, create=True)
            if os.path.lexists(dest):
                raise FileExistsError('Destination appeared during restore')
            stage.rename(dest)
            print('Restored', len(entries), 'verified files to', dest)
    elif action == 'new':
        dest.mkdir(parents=True, exist_ok=False)
        check_history(dest, key, create=True)
        (dest / 'hello.py').write_text('print("Hello from Sparkling!")\n')
        print('Created', dest)
    else:
        raise ValueError('Unknown action')
