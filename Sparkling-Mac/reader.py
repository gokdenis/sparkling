"""Read snapshots without mutating them. Export only to a newly created folder."""
import base64
import errno
import hashlib
import os
import shutil
import stat
import json
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

# Isolated Python (-I -S) never imports from the workspace or current directory.
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here if here.name == 'core' else here.parent / 'Sparkling'))
import labport
from transfer import history_key

MAX_NOTEBOOK = 12 * 1024 * 1024
MAX_TEXT = 64 * 1024
MAX_PREVIEWS = 12
MAX_PREVIEW_BYTES = 4 * 1024 * 1024


def checked(path):
    if labport.agent.linked(path):
        raise ValueError('Linked path')
    return path


def located(directory, info, name):
    """Verified location of one backup file, refusing links at every step."""
    key = info.get('stored', {}).get(name)
    if key:
        return checked(checked(directory / 'stored') / key)
    file = directory / 'files'
    for part in Path(name).parts:
        file = checked(file / part)
    return file


RENAMED = 'Renamed by Sparkling'


def renamed(name, number):
    """A name any Mac or PC folder can hold for a file whose path it cannot."""
    flat = ''.join('_' if c in '<>:"\\|?*' or not c.isprintable() or 0xD800 <= ord(c) <= 0xDFFF else c
                   for c in name.replace('/', ' - '))
    stem, dot, suffix = flat.rpartition('.')
    if not stem or not suffix.isalnum() or len(suffix) > 12:
        stem, suffix = flat, ''
    tail = f" (renamed {number})" + ('.' + suffix if suffix else '')
    stem = stem.rstrip(' .')[:120].encode('utf-8')[:255-len(tail.encode('utf-8'))]
    return stem.decode('utf-8', 'ignore') + tail


def local_stamp(stamp):
    utc = datetime.strptime(stamp, '%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
    return utc.astimezone().isoformat()


def usage(workspace, stamps):
    """Bytes of distinct saved files across versions.

    Unchanged files are cloned between versions on APFS and count once here.
    """
    seen = set()
    total = 0
    for stamp in stamps:
        directory = checked(workspace.store / stamp)
        info = json.loads(checked(directory / 'manifest.json').read_bytes())
        for name, digest in info['files'].items():
            if digest not in seen:
                seen.add(digest)
                total += located(directory, info, name).lstat().st_size
    return total


def catalog(state):
    root = checked(state / 'snapshots')
    result = []
    skipped = 0
    if root.exists():
        for path in sorted(root.iterdir()):
            if path.name.startswith('.'):
                continue
            try:
                if not checked(path).is_dir():
                    continue
                workspace = labport.Workspace({'project': history_key(path.name)}, state)
                rows = []
                for stamp in workspace.list():
                    try:
                        rows.append(dict(id=stamp, local=local_stamp(stamp)))
                    except ValueError:
                        skipped += 1
                if rows:
                    project = dict(name=path.name, entries=rows)
                    try:
                        project['bytes'] = usage(workspace, [row['id'] for row in rows])
                    except (ValueError, OSError, KeyError, TypeError, AttributeError):
                        pass  # The list still works. Each version is verified when opened.
                    result.append(project)
            except (ValueError, OSError):
                skipped += 1
    result.sort(key=lambda project: project['entries'][0]['id'], reverse=True)
    return dict(projects=result, skipped=skipped)


def plain(value):
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return ''.join(value)
    return value if isinstance(value, str) else ''


def png(value):
    encoded = ''.join(plain(value).split())
    if not encoded or len(encoded) > MAX_PREVIEW_BYTES:
        return None
    data = base64.b64decode(encoded, validate=True)
    if len(data) < 33 or not data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'):
        return None
    w, h = struct.unpack('>II', data[16:24])
    if not w or not h or max(w, h) > 8192 or w*h > 12000000:
        return None
    return encoded


def notebook(data):
    pages = []
    budget = MAX_PREVIEW_BYTES
    skipped = False
    for i, cell in reversed(list(enumerate(json.loads(data)['cells'], 1))):
        for out in reversed(cell.get('outputs', [])):
            if len(pages) >= MAX_PREVIEWS:
                skipped = True
                break
            mime = out.get('data', {})
            picture = None
            if 'image/png' in mime:
                try:
                    picture = png(mime['image/png'])
                except ValueError:
                    pass
                if not picture or len(picture) > budget:
                    skipped = True
                    continue
                budget -= len(picture)
            if picture:
                pages.append(dict(cell=i, image=picture))
            else:
                text = plain(out.get('text') if out.get('output_type') == 'stream'
                             else mime.get('text/plain')).strip()
                if text:
                    pages.append(dict(cell=i, text=text[:4000], truncated=len(text)>4000))
                else:
                    skipped = True
    return dict(pages=pages[::-1], skipped=skipped)


def preview(file, digest, name=None):
    # Protected files are stored under an id. The format comes from the real name.
    suffix = Path(name or file.name).suffix.lower()
    if suffix not in ('.ipynb', '.py', '.txt', '.md', '.csv', '.json'):
        return dict(reason='format')
    limit = MAX_NOTEBOOK if suffix == '.ipynb' else MAX_TEXT
    with checked(file).open('rb') as src:
        data = src.read(limit+1)
    if len(data) > limit:
        return dict(reason='size')
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Changed after verification')
    try:
        if suffix == '.ipynb':
            return notebook(data)
        return dict(pages=[dict(text=data.decode('utf-8'))])
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
        return dict(reason='format')


def verified(state, request):
    project = history_key(request['project'])
    stamp = request['stamp']
    if not isinstance(stamp, str) or not re.fullmatch(r'[0-9]{8}T[0-9]{12}Z', stamp):
        raise ValueError('Invalid timestamp')
    local_stamp(stamp)
    store = checked(checked(state / 'snapshots') / project)
    workspace = labport.Workspace({'project': project}, state)
    directory = checked(store / stamp)
    manifest = checked(directory / 'manifest.json')
    if not manifest.is_file() or manifest.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Invalid manifest')
    checked(directory / 'files')
    info = workspace.verify(directory)
    return directory, info


def inspect(state, request):
    directory, info = verified(state, request)
    hashes = info['files']
    names = sorted(hashes, key=lambda n: (not n.lower().endswith('.ipynb'), n))
    selected = request.get('file', names[0])
    if selected not in hashes or not isinstance(info['profile']['name'], str):
        raise ValueError('Not in verified backup')
    files = []
    for name in names:
        file = located(directory, info, name)
        if not file.is_file():
            raise ValueError('File unavailable')
        files.append(dict(name=name, size=file.stat().st_size))
    view = preview(located(directory, info, selected), hashes[selected], selected)
    return dict(files=files, profile=info['profile']['name'], selected=selected, preview=view,
                packages=info['profile']['packages'], extras=info.get('extras',[]),
                selection=labport.agent.saved_scope(info), excluded=info.get('excluded'))


def export_copy(state, request, protected):
    directory, info = verified(state, request)
    target = None
    try:
        parent = Path(request['destination']).resolve(strict=True)
        for reserved in (state, protected, here):
            # Case-insensitive volumes can expose the same directory under another spelling.
            if parent.is_relative_to(reserved.resolve()) or (
                    reserved.exists() and any(p.samefile(reserved) for p in (parent, *parent.parents))):
                return dict(error='location')
        prefix = info['project'] + '-' + directory.name[:8] + '-' + directory.name[9:15]
        for number in range(1, 1001):
            candidate = parent / (prefix if number == 1 else f'{prefix}-{number}')
            try:
                candidate.mkdir(mode=0o700)
            except FileExistsError:
                continue
            target = candidate
            break
        if target is None:
            return dict(error='location')
        created = []
        folders = []
        moved = []
        try:
            folder = None
            kept = info.get('stored', {})
            for name, digest in sorted(info['files'].items(), key=lambda item: (item[0] in kept, item[0])):
                source = located(directory, info, name)
                if name in kept:
                    # This computer cannot hold the original path next to its twin.
                    # Keep the file under a visible new name and report it.
                    if folder is None:
                        # Ordinary student files have already been copied. Reserve
                        # a fresh directory even when the project has its own report.
                        for i in range(len(info['files']) + 1):
                            folder = target / (RENAMED if not i else f'{RENAMED} {i+1}')
                            try:
                                folder.mkdir(mode=0o700)
                            except FileExistsError:
                                continue
                            folders.append(folder)
                            break
                        else:
                            raise FileExistsError('Cannot reserve a report folder')
                    output = checked(folder / renamed(name, len(moved) + 1))
                    moved.append([name, folder.name + '/' + output.name])
                else:
                    output = target
                    for part in Path(name).parent.parts:
                        output = checked(output / part)
                        if not output.exists():
                            output.mkdir(mode=0o700)
                            folders.append(output)
                    output = checked(output / Path(name).name)
                fd = labport.agent.readable(source)
                with os.fdopen(fd, 'rb') as src:
                    before = os.fstat(fd)
                    if not stat.S_ISREG(before.st_mode):
                        raise ValueError('Source no longer regular')
                    with output.open('xb') as dst:
                        created.append(output)
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                    output.chmod(0o600 | (before.st_mode & 0o100))
                with output.open('rb') as copied:
                    if labport.agent.copy_bytes(copied, None, output.stat().st_size) != digest:
                        raise ValueError('Copy verification failed')
            if moved:
                note = folder / 'README.txt'
                with note.open('x', encoding='utf-8') as out:
                    created.append(note)
                    out.write('These files have names that clash on this computer, for example Model.py and model.py.\n'
                              'Sparkling kept both. Original project path -> copy in this folder:\n\n')
                    out.writelines(f'{original!a} -> {copy}\n' for original, copy in moved)
            return dict(folder=target.name, count=len(info['files']), renamed=moved)
        except Exception:
            # Remove only paths created by this request. Leave unrelated files alone.
            for path in reversed(created):
                path.unlink(missing_ok=True)
            for folder in reversed(folders):
                folder.rmdir()
            target.rmdir()
            raise
    except OSError as error:
        return dict(error='space' if error.errno == errno.ENOSPC else 'location')


SAMPLE = here / 'Sample'
PROGRESS = 'progress.json'


def progress(state):
    """The transfer the session service is running, if any. Read only."""
    path = checked(checked(state / 'sessions') / PROGRESS)
    try:
        info = json.loads(path.read_bytes()[:4096])
    except FileNotFoundError:
        return {}
    numbers = [info.get(k) for k in ('done', 'total', 'started', 'updated')]
    if (info.get('kind') not in ('backup', 'restore')
            or not all(type(n) in (int, float) and n >= 0 for n in numbers)
            or info['done'] > info['total'] or info['started'] > info['updated']
            # A file left behind by a stopped service is not a running transfer.
            or abs(datetime.now(timezone.utc).timestamp() - info['updated']) > 30):
        return {}
    return dict(transfer={k: info[k] for k in ('kind', 'done', 'total', 'started', 'updated')})


def handle(request, state=labport.STATE):
    try:
        protected = state
        if isinstance(request, dict) and request.get('library') == 'sample':
            request = dict(request)
            del request['library']
            state = SAMPLE
        checked(state)
        if request == {'action':'list'}:
            return catalog(state)
        if request == {'action':'progress'}:
            return progress(state)
        if request.get('action') == 'export':
            return export_copy(state, request, protected)
        if request.get('action') == 'inspect':
            return inspect(state, request)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, EOFError,
            RecursionError, OverflowError, IndexError):
        return dict(error='verification' if isinstance(request, dict) and request.get('action') in ('inspect','export')
                    else 'unavailable')
    return dict(error='unsupported')


if __name__ == '__main__':
    print(json.dumps(handle(json.load(sys.stdin)), ensure_ascii=True))
