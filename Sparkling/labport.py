#!/usr/bin/env python3
"""Sparkling • a portable AI workspace for temporary GPU environments."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
import time

import environments
import onboarding
import storage
import transfer as agent
from session import Session, show_status, local_time

BASE = Path(__file__).resolve().parent
STATE = Path.home() / '.labport'
ERRORS = (OSError, ValueError, EOFError, sp.CalledProcessError, TypeError, KeyError)


class SaveError(ValueError):
    """A save that stopped for a known reason. Existing snapshots are unchanged.

    kind is one of: network, history, missing, changed, empty, space (this
    computer), dgxspace (the DGX), verify, local or remote. The desktop apps turn it into a specific next step.
    """
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


class Metered:
    """Counts bytes on the local end of a transfer for progress reports.

    Data passes unchanged. A failing report never interrupts the transfer.
    """

    def __init__(self, stream, kind, total, report):
        self.stream, self.kind, self.total, self.report = stream, kind, total, report
        self.done = 0
        self.started = time.time()
        self.notify()

    def notify(self):
        try:
            self.report(self.kind, min(self.done, self.total), self.total, self.started)
        except Exception:
            pass

    def counted(self, data):
        self.done += len(data)
        self.notify()
        return data

    def read(self, size=-1):
        return self.counted(self.stream.read(size))

    def readline(self, size=-1):
        return self.counted(self.stream.readline(size))

    def write(self, data):
        written = self.stream.write(data)
        self.counted(data)
        return written

    def flush(self):
        self.stream.flush()


def snapshot_file(path, manifest, name):
    """Location of one project file inside a local snapshot.

    Names this computer cannot hold as they are (letter-case twins, Windows
    reserved names) live under stored/<id>. Everything else keeps its path.
    """
    key = manifest.get('stored', {}).get(name)
    return path / 'stored' / key if key else path / 'files' / name


def failure(error, log, proc):
    """Classify a failed remote exchange from its own report, never by guessing."""
    if getattr(error, 'errno', 0) == 28:
        return 'space'
    log.seek(0)
    text = log.read(65536)
    # Keep remote and SSH messages visible to CLI users.
    sys.stderr.write(text.decode('utf-8', 'replace'))
    sys.stderr.flush()
    found = re.search(rb'Remote stopped \[([a-z]+)\]', text)
    if found and found.group(1).decode() in ('history', 'missing', 'changed', 'space', 'remote'):
        # A full disk on the DGX needs a different fix than one on this computer.
        return 'dgxspace' if found.group(1) == b'space' else found.group(1).decode()
    if proc is None or proc.returncode == 255:
        return 'network'
    if isinstance(error, OSError) and not isinstance(error, (BrokenPipeError, ConnectionError)):
        return 'local'
    return 'remote'


def profile(data):
    packages = data['packages']
    if not isinstance(packages, list) or not all(
            isinstance(p, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*==[0-9]+(?:\.[0-9]+)+', p)
            for p in packages):
        raise ValueError('Profiles accept only package==version entries')
    return packages


def recipe(name):
    data = json.loads((BASE / 'profiles' / (agent.valid(name) + '.json')).read_text())
    profile(data)
    return data


def connection(c):
    host, user = c['host'], c['user']
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9.-]*', host) or not re.fullmatch('[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}', user) or user.endswith('.'):
        raise ValueError('Invalid host or username')
    if not 1 <= int(c['port']) <= 65535:
        raise ValueError('Invalid SSH port')
    binary = str(Path(os.environ['SystemRoot'])/'System32/OpenSSH/ssh.exe') if os.name=='nt' else 'ssh'
    args = [binary, '-o', 'StrictHostKeyChecking=ask', '-o', 'ConnectTimeout=10',
            '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3', '-p', str(int(c['port']))]
    if c['key']:
        key = Path(c['key']).expanduser()
        if not key.is_file():
            raise ValueError('SSH identity not found')
        args += ['-i', str(key), '-o', 'IdentitiesOnly=yes']
    return args + [user + '@' + host]


def setup():
    path = STATE / 'config.json'
    old = json.loads(path.read_text()) if path.exists() else {}
    def ask(field, prompt, default=''):
        value = old.get(field, default)
        return input(f'{prompt} [{value}] > ').strip() or value
    c = dict(host=ask('host', 'Reserved host or IP'), user=ask('user', 'SSH username'),
             port=ask('port', 'SSH port', '22'), key=ask('key', 'SSH key path, - for default', '-'),
             project=ask('project', 'Project or project@label', 'my-lab'),
             profile=ask('profile', 'Profile (' + ', '.join(sorted(p.stem for p in (BASE/'profiles').glob('*.json'))) + ')', 'python'))
    if c['key'] == '-':
        c['key'] = ''
    connection(c)
    agent.history_key(c['project'])
    recipe(c['profile'])
    save_config(c)
    print('Local settings saved. Run check before connecting to a new reservation.')


def save_config(c):
    STATE.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=STATE, delete=False) as f:
        json.dump(c, f, indent=2)
    os.replace(f.name, STATE / 'config.json')


def start():
    path = STATE / 'config.json'
    old = json.loads(path.read_text()) if path.exists() else {}
    c = onboarding.collect(old, sorted(p.stem for p in (BASE/'profiles').glob('*.json')))
    ssh = connection(c)
    w = Workspace(c, STATE)
    packages = profile(recipe(c['profile']))
    print('Local history:', w.history_key)
    print(f"4  {ssh[-1]} port {c['port']} · ~/projects/{w.name} · {c['profile']}")
    print('Verify the SSH fingerprint with your provider. Stop if it changed unexpectedly.')
    if input('Check this host and save local settings on success? [y/N] > ').strip().lower() != 'y':
        print('Cancelled. Settings unchanged.')
        return
    state = onboarding.probe(ssh, w.name)
    save_config(c)
    print('Settings saved. Project files unchanged.')
    if state == 'existing':
        print('Remote folder exists. Review it with preview (15) before saving or preparing.')
        return
    if w.list():
        print('Local history found. Inspect (17), then resume (14) to restore and prepare.')
        return
    print('5  Create hello.py and a remote virtual environment. Packages:', ', '.join(packages) or 'none')
    if input('Create and prepare this new project? [y/N] > ').strip().lower() == 'y':
        run(argparse.Namespace(command='new'), c)
        print('Project created. If installation fails, retry prepare (5).')
        run(argparse.Namespace(command='prepare'), c)
        print('Ready.', 'Launch JupyterLab (6).' if c['profile']!='python' else 'Open SSH (7) and run python3 ~/projects/' + w.name + '/hello.py')
        print('Save your work with snapshot (8) before the reservation ends.')
    else:
        print('To continue later, choose new (4), then prepare (5).')


def parse_inventory(records, selection=agent.DEFAULT_SCOPE):
    if not isinstance(records, dict):
        raise ValueError('Invalid project inventory')
    for name, row in records.items():
        # Names Windows or a case-insensitive disk cannot hold are stored under
        # an id later. They are valid project files and must not stop a save.
        if (name.split('/')[0] == agent.MARKER or any(part in ('', '.', '..') or agent.skip(part, selection) for part in name.split('/'))
                or (agent.category(Path(name)) not in ('other', *selection))
                or not isinstance(row, list) or len(row) != 3
                or not isinstance(row[0], str) or not re.fullmatch('[a-f0-9]{64}', row[0])
                or type(row[1]) is not int or row[1] < 0 or type(row[2]) is not bool):
            raise ValueError('Unsafe or invalid project inventory')
    return records


def report_changes(base, previous, records, data):
    old = previous['files']
    added = records.keys() - old.keys()
    removed = old.keys() - records.keys()
    modified = {n for n in records.keys() & old.keys()
                if records[n][0] != old[n] or records[n][2] != (n in previous['executables']
                 if 'executables' in previous else bool(snapshot_file(base, previous, n).stat().st_mode & 0o100))}
    print('Compared with', base.name if base else 'empty baseline')
    for label, names in [('NEW', added), ('CHANGED', modified), ('REMOVED from scope', removed)]:
        for name in sorted(names):
            print(f'  {label}  {name!r}')
    if base and previous['profile'] != data:
        print('  PROFILE changed')
    wanted = added | modified
    size = sum(records[n][1] for n in wanted)
    print(f'{len(added)} new · {len(modified)} changed · {len(removed)} removed · {size:,} payload bytes')
    return wanted


class Workspace:
    def __init__(self, config, state, simulation=None):
        self.c = config
        self.history_key = agent.history_key(config['project'])
        self.name = self.history_key.split('@')[0]
        self.store = state / 'snapshots' / self.history_key
        if self.store.exists() and not any(p.name == self.history_key for p in self.store.parent.iterdir()):
            raise ValueError('History name differs only in letter case. Use the original spelling or another label.')
        self.simulation = simulation
        self.watch_end = None
        self.coverage = None
        self.saved_metadata = None
        self.selection = agent.DEFAULT_SCOPE
        self.extras = []
        # Optional progress callback: report(kind, done, total, started).
        self.progress = None

    def process(self, action, target=None, selection=None, **options):
        if self.watch_end is not None and time.time() >= self.watch_end:
            raise ValueError('Session deadline reached')
        name = agent.valid(target or self.name)
        key = self.history_key if name == self.name else name
        if action == 'restore' and name != self.name and (self.store.parent / name).exists():
            raise ValueError('This target already has a local history. Choose a fresh target name.')
        if action == 'new' and name == self.name and self.list():
            raise ValueError('History already exists. Resume (14) or choose a separate project@label.')
        args = [action, name, key]
        if action in ('save', 'changes', 'survey', 'guard', 'import') and self.list():
            args.append('existing')
        if action in ('save', 'survey', 'changes', 'restore', 'preview'):
            if len(args) == 3:
                args.append('')
            args.append(agent.scope(self.selection if selection is None else selection))
        code = (BASE / 'transfer.py').read_text() + """
try:
    remote(*sys.argv[1:])
except (OSError, ValueError, EOFError) as error:
    sys.exit('Remote stopped [' + failure_kind(error) + ']: ' + str(error))
"""
        if self.simulation:
            return sp.Popen([sys.executable, '-c', code, *args],
                            env=dict(os.environ, HOME=str(self.simulation)), **options)
        cmd = shlex.join(['python3', '-c', code, *args])
        ssh = connection(self.c)
        if self.watch_end is not None:
            ssh[1:1] = ['-o', 'BatchMode=yes']
        return sp.Popen(ssh + [cmd], **options)

    def import_files(self, names):
        with self.process('import', stdin=sp.PIPE) as p:
            p.communicate(json.dumps(names).encode())
            if p.returncode:
                raise ValueError('Import failed. Check source and project paths.')

    def inspect_latest(self, stamp=None):
        ids = self.list()
        if not ids:
            raise ValueError('No snapshots yet')
        if stamp and stamp not in ids:
            raise ValueError('No matching local snapshot')
        path = self.store / (stamp or ids[0])
        manifest = self.verify(path)
        print('Verified local snapshot', path.name, '·', manifest['profile']['name'])
        total = 0
        for name in sorted(manifest['files']):
            size = snapshot_file(path, manifest, name).stat().st_size
            total += size
            print(f'  {name!r}  {size:,} bytes')
        print(f"{len(manifest['files'])} verified files · {total:,} bytes")

    def baseline(self):
        for stamp in self.list():
            path = self.store / stamp
            try:
                data = self.verify(path)
                return path, data
            except ERRORS:
                print(f'Warning: {stamp} failed verification. Keeping it and checking older backups.')
        return None, {'files': {}}

    def history(self):
        ids = self.list()
        if not ids:
            print('No snapshots yet')
        for stamp in ids:
            path = self.store / stamp
            try:
                data = self.verify(path)
                size = sum(snapshot_file(path, data, n).stat().st_size for n in data['files'])
                print(f"{stamp}  OK  {len(data['files'])} files  {size:,} bytes  {data['profile']['name']}")
            except ERRORS:
                print(stamp, ' FAILED verification · do not restore')

    @staticmethod
    def metadata(data):
        if not isinstance(data, dict) or any(
                not isinstance(row, list) or len(row) != 5 or any(type(n) is not int for n in row)
                for row in data.values()):
            raise ValueError('Invalid file metadata')
        return data

    def pending(self, timeout):
        """Advisory remote changes only. Never used as evidence for a save or restore."""
        if self.saved_metadata is None:
            raise ValueError('No verified baseline')
        with tempfile.TemporaryFile() as log:
            with self.process('survey', stdout=sp.PIPE, stderr=log) as proc:
                try:
                    raw, _ = proc.communicate(timeout=timeout)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise
            if proc.returncode:
                error = ValueError('Remote survey failed')
                raise SaveError(failure(error, log, proc), str(error))
        current = self.metadata(json.loads(raw))
        old = self.saved_metadata
        return sum(current.get(k) != old.get(k) for k in current.keys() | old.keys())

    def read_scan(self, raw, *, saving=False):
        payload = json.loads(raw)
        versions = None
        if saving and isinstance(payload, list) and len(payload) == 3:
            versions = self.metadata(payload.pop())
        if not isinstance(payload, list) or len(payload) != 2:
            raise ValueError('Invalid project scan')
        records, counts = payload
        if (not isinstance(counts, dict) or counts.keys() != set(agent.REASONS) | {'home', 'same_name'}
                or any(type(n) is not int or n < 0 for n in counts.values())
                or counts['same_name'] > counts['home']):
            raise ValueError('Invalid coverage counts')
        records = parse_inventory(records, self.selection)
        self.coverage = counts
        agent.describe_coverage(counts)
        if records.keys() == {'hello.py'}:
            print('Only hello.py is eligible. If you worked on a notebook, check its location (15).')
        if not records:
            raise SaveError('empty', 'No eligible files. Save inside this project first. Existing snapshots were kept.')
        if versions is not None and versions.keys() != records.keys():
            raise ValueError('Incomplete file metadata')
        return (records, versions) if saving else records

    def changes(self):
        base, previous = self.baseline()
        with self.process('changes', stdout=sp.PIPE) as proc:
            raw, _ = proc.communicate()
            if proc.returncode:
                raise ValueError('Remote scan failed')
        records = self.read_scan(raw)
        data = recipe(self.c['profile'])
        wanted = report_changes(base, previous, records, data)
        print('Preview only. No snapshots changed.')
        return len(wanted) + len(previous['files'].keys() - records.keys()) + int(previous.get('profile') != data)

    def save(self):
        data = recipe(self.c['profile'])
        self.store.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        base, previous = self.baseline()
        with tempfile.TemporaryDirectory(dir=self.store) as tmp, tempfile.TemporaryFile() as log:
            stage = Path(tmp) / 'snapshot'
            root = stage / 'files'
            root.mkdir(parents=True)
            proc = None
            try:
                with self.process('save', stdin=sp.PIPE, stdout=sp.PIPE, stderr=log) as proc:
                    with proc.stdout, proc.stdin:
                        raw = proc.stdout.readline()
                        if not raw:
                            raise ValueError('No inventory received. Check the project history and SSH messages above.')
                        try:
                            records, versions = self.read_scan(raw, saving=True)
                        except ValueError:
                            proc.stdin.write(b'null')
                            raise
                        wanted = report_changes(base, previous, records, data)
                        hashes = {n: row[0] for n, row in records.items()}
                        # Keep both files of a letter-case pair and every reserved
                        # name. They are stored under an id with their real path.
                        escaped = agent.escaped_names(records)
                        manifest = dict(files=hashes, profile=data, project=self.history_key)
                        if escaped:
                            manifest['stored'] = escaped
                        if self.selection != agent.DEFAULT_SCOPE:
                            manifest['scope'] = self.selection
                        left_out = {k: v for k, v in (self.coverage or {}).items() if k in ('models', 'groups') and v}
                        if left_out:
                            manifest['excluded'] = left_out
                        if self.extras:
                            manifest['extras'] = environments.pins(self.extras, data['packages'])
                        if os.name == 'nt':
                            manifest['executables'] = sorted(n for n, row in records.items() if row[2])
                        unchanged = bool(base and not wanted and previous == manifest
                                         and base.name == self.list()[0])
                        encoded = json.dumps(manifest, indent=2).encode()
                        if not unchanged:
                            # Unchanged files are copied locally into each independent snapshot.
                            minimum = sum(row[1] for row in records.values()) + len(encoded)
                            free = shutil.disk_usage(self.store).free
                            if free < minimum:
                                proc.stdin.write(b'null')
                                proc.stdin.close()
                                raise SaveError('space',
                                    f'Not enough local space. Need at least {minimum:,} bytes, '
                                    f'{free:,} available. Free space and retry. Existing backups kept.')
                        proc.stdin.write(json.dumps(sorted(wanted)).encode())
                        proc.stdin.close()
                        incoming = proc.stdout
                        size = sum(records[n][1] for n in wanted)
                        if self.progress and size:
                            incoming = Metered(incoming, 'backup', size, self.progress)
                        received = agent.receive(
                            incoming, root, allow_empty=True, selection=self.selection,
                            place=lambda n: stage / 'stored' / escaped[n] if n in escaped else root / n)
                    if proc.wait():
                        raise ValueError('Remote save failed. Existing snapshots were kept.')
            except SaveError:
                raise
            except (OSError, ValueError, EOFError) as error:
                raise SaveError(failure(error, log, proc), str(error)) from error
            if received != {n: hashes[n] for n in wanted}:
                raise SaveError('verify', 'Incomplete or changed transfer. Retry save.')
            transferred = sum(records[n][1] for n in received)
            print(f'File payload received: {transferred:,} bytes ({len(received)} files)')
            if unchanged:
                print('No changes. Latest snapshot verified.')
                self.saved_metadata = versions
                return base.name
            cloned = 0
            for name in hashes.keys() - wanted:
                dest = stage / 'stored' / escaped[name] if name in escaped else root / name
                if storage.copy_snapshot_file(snapshot_file(base, previous, name), dest, records[name][2]):
                    cloned += records[name][1]
            if cloned:
                print(f'Copy-on-write: {cloned:,} logical bytes of unchanged files')
            if escaped:
                print(f'{len(escaped)} file(s) kept under protected local names. '
                      'Restore uses the original paths.')
            (stage / 'manifest.json').write_bytes(encoded)
            try:
                self.verify(stage)
            except (OSError, ValueError) as error:
                raise SaveError('verify', 'Local snapshot verification failed. Existing backups kept.') from error
            stage.rename(self.store / stamp)
        self.saved_metadata = versions
        print(f'Saved {len(hashes)} verified files · {self.store / stamp}')
        return stamp

    def list(self):
        if not self.store.exists():
            return []
        return sorted((p.name for p in self.store.iterdir() if p.is_dir()
                       and re.fullmatch(r'\d{8}T\d{12}Z', p.name)), reverse=True)

    def verify(self, path):
        data = json.loads((path / 'manifest.json').read_text())
        packages = profile(data['profile'])
        environments.pins(data.get('extras', []), packages)
        agent.saved_scope(data)
        if not isinstance(data.get('executables', []), list) or any(
                n not in data['files'] for n in data.get('executables', [])):
            raise ValueError('Bad executable list')
        left_out = data.get('excluded', {})
        if not isinstance(left_out, dict) or any(
                k not in ('models', 'groups') or type(n) is not int or n < 1 for k, n in left_out.items()):
            raise ValueError('Bad exclusion record')
        kept = data.get('stored', {})
        if not isinstance(kept, dict) or any(
                n not in data['files'] or kept[n] != agent.stored_id(n) for n in kept):
            raise ValueError('Bad stored file list')
        root = path / 'files'
        actual = {}
        for file in agent.files(root, selection=agent.ALL_SCOPE):
            with file.open('rb') as f:
                actual[file.relative_to(root).as_posix()] = agent.copy_bytes(f, None, file.stat().st_size)
        area = path / 'stored'
        if os.path.lexists(area):
            if agent.linked(area) or not area.is_dir():
                raise ValueError('Unsafe stored file area')
            names = {key: name for name, key in kept.items()}
            for file in area.iterdir():
                name = names.get(file.name)
                if name is None or name in actual or agent.linked(file) or not file.is_file():
                    raise ValueError('Snapshot verification failed')
                with file.open('rb') as f:
                    actual[name] = agent.copy_bytes(f, None, file.stat().st_size)
        if not actual or actual != data['files'] or data['project'] != self.history_key:
            raise ValueError('Snapshot verification failed')
        return data

    def restore(self, stamp=None, target=None):
        ids = self.list()
        if not ids or (stamp and stamp not in ids):
            raise ValueError('No matching local snapshot')
        path = self.store / (stamp or ids[0])
        manifest = self.verify(path)
        print('Verified locally ·', path.name, '·', manifest['profile']['name'], flush=True)
        # Always restore the complete verified inventory, including old case variants.
        selection = agent.ALL_SCOPE
        with tempfile.TemporaryFile() as log:
            p = None
            try:
                with self.process('restore', target, selection=selection, stdin=sp.PIPE, stderr=log) as p:
                    with p.stdin:
                        p.stdin.write(agent.content_digest(manifest['files']))
                        kept = manifest.get('stored', {})
                        outgoing = p.stdin
                        if self.progress:
                            size = sum(f.stat().st_size for folder in ('files', 'stored')
                                       for f in (path / folder).rglob('*') if f.is_file())
                            outgoing = Metered(outgoing, 'restore', size, self.progress)
                        agent.send(path / 'files', outgoing, selection=selection,
                                   executables=manifest.get('executables'),
                                   extra=[(n, path / 'stored' / kept[n]) for n in sorted(kept)])
                    if p.wait():
                        raise SaveError(failure(None, log, p), 'Restore failed. Check destination and SSH connection.')
            except (BrokenPipeError, ConnectionError) as error:
                if p is not None:
                    p.wait()
                raise SaveError(failure(error, log, p),
                                'Restore failed. Check destination and SSH connection.') from error
        if target and target != self.name:
            print('Run setup to select', target, 'before saving or preparing it.')
        if manifest['profile'] != recipe(self.c['profile']):
            print('Profile differs. Review manifest.json before preparing packages.')

    def watch(self, minutes, interval, scan=60, confirm=False):
        timer = Session(self, minutes, interval, scan)
        if confirm:
            print('Reservation ends on this computer at', local_time(timer.end))
            if input('Start automatic backups until then? [y/N] > ').strip().lower() not in ('y', 'yes'):
                print('Cancelled. Monitoring did not start.')
                return
            if time.time() >= timer.end:
                raise ValueError('Reservation end has passed. Monitoring did not start.')
        timer.run()


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        a, b = base/'machine-A', base/'machine-B'
        a.mkdir()
        b.mkdir()
        c = dict(project='class-01', profile='python')
        first, second = Workspace(c, base, a), Workspace(c, base, b)
        print('1 / Create a project on simulated machine A', flush=True)
        if first.process('new').wait():
            raise ValueError('Demo failed')
        notebook = 'lesson.ipynb'
        cell = dict(cell_type='code', execution_count=1, metadata={}, source=['print(10)'],
                    outputs=[dict(output_type='stream', name='stdout', text=['10\n'])])
        (a/notebook).write_text(json.dumps(dict(nbformat=4, nbformat_minor=4, metadata={}, cells=[cell])))
        print('2 / Find a notebook outside the project and copy it in', flush=True)
        if first.process('preview').wait():
            raise ValueError('Demo preview failed')
        first.import_files([notebook])
        print('3 / Save and inspect on the simulated laptop', flush=True)
        first.save()
        first.inspect_latest()
        print('4 / Edit one script and save only its new contents', flush=True)
        (a/'projects/class-01/hello.py').write_text('print(42)\n')
        stamp = first.save()
        first.history()
        print('5 / Restore on empty machine B', flush=True)
        second.restore(stamp)
        file = Path('projects/class-01/hello.py')
        if (a/notebook).read_bytes() != (b/file.parent/notebook).read_bytes() or (a/file).read_bytes() != (b/file).read_bytes():
            raise ValueError('Demo content mismatch')
        print('PASS · identical files. No SSH, GPU or reservation used.')


def session_demo():
    """Run the actual scheduler and transfers against a disposable local home."""
    class DemoClock:
        elapsed = 0
        start = time.time()

        def time(self):
            return self.start + self.elapsed

        def sleep(self, seconds):
            self.elapsed += seconds
            if sys.stdout.isatty():
                time.sleep(0.1)

    class DemoWorkspace(Workspace):
        def changes(self):
            if clock.elapsed == 10:
                print('[Demo] Simulated connection loss')
                raise ConnectionError('offline')
            if clock.elapsed == 5:
                print('[Demo] Editing lesson.py')
                script.write_text('print(42)\n')
            return super().changes()

    with tempfile.TemporaryDirectory() as tmp:
        print('Accelerated one-minute simulation · no network or reservation.')
        clock = DemoClock()
        root = Path(tmp)
        home = root / 'host'
        w = DemoWorkspace(dict(project='demo', profile='python'), root, home)
        script = home / 'projects/demo/lesson.py'
        script.parent.mkdir(parents=True)
        script.write_text('print(1)\n')
        Session(w, 1, 10, 5, clock).run()
        show_status(w)
        w.restore(target='recovered')
        if (home/'projects/recovered/lesson.py').read_bytes() != script.read_bytes():
            raise ValueError('Recovery mismatch')
        print('PASS · recovered the edited file. Demo data will now be removed.')


def pilot(config, state):
    """Test a complete round trip with separate names, even on a single host."""
    name = 'pilot-' + secrets.token_hex(6)
    source = Workspace(dict(config, project=name, profile='python'), state)
    copy = Workspace(dict(source.c, project=name + '-copy'), state)
    start = time.monotonic()
    print('Creating a sample in ~/projects/' + name, flush=True)
    if source.process('new').wait():
        raise ValueError('Could not create pilot project')
    original = source.save()
    source.restore(original, copy.name)
    restored = copy.save()
    first = source.verify(source.store / original)
    second = copy.verify(copy.store / restored)
    if first['files'] != second['files']:
        raise ValueError('Pilot failed. File hashes differ.')
    print(f'PASS · SSH round trip verified in {time.monotonic()-start:.1f}s')
    print('Two sample folders and their local snapshots were kept for inspection.')


def run(args, selected=None):
    action = args.command
    if action == 'session-demo':
        return session_demo()
    if action == 'demo':
        return demo()
    if action == 'start':
        return start()
    if action == 'setup':
        return setup()
    path = STATE / 'config.json'
    if not path.exists():
        raise ValueError('Run setup first')
    c = selected if selected is not None else json.loads(path.read_text())
    w = Workspace(c, STATE)
    if action == 'status':
        return show_status(w)
    if action == 'inspect':
        return w.inspect_latest(getattr(args, 'snapshot', None))
    if action == 'list':
        print(w.store)
        w.history()
        return
    if action == 'verify':
        if not w.list():
            raise ValueError('No snapshots yet')
        w.verify(w.store / w.list()[0])
        print('Latest local snapshot verified')
        return
    ssh = connection(c)
    print('Local history:', w.history_key)
    print(f"{c['user']}@{c['host']}  /  ~/projects/{w.name}  /  {c['profile']}", flush=True)
    if action in ('save','changes','watch','prepare','resume','preview','link') and w.list():
        _, previous = w.baseline()
        w.selection = agent.saved_scope(previous)
        w.extras = previous.get('extras', [])
        if w.extras and action in ('prepare', 'resume'):
            print('Additional saved packages', ', '.join(w.extras))
            if input('Install these exact packages? [y/N] > ').strip().lower() not in ('y','yes'):
                print('Cancelled. No changes made.')
                return
    if action == 'link':
        if not w.list():
            raise ValueError('No previous history. Use save for a first backup.')
        w.inspect_latest()
        if w.process('preview').wait():
            raise ValueError('Could not preview project')
        answer = input(f'Link this folder to the displayed history? Type {w.history_key} to confirm > ')
        if answer != w.history_key:
            print('Cancelled. Folder unchanged.')
            return
        if w.process('link').wait():
            raise ValueError('Could not link project. Check the history marker.')
        print('Folder linked. Use changes (18) to review before saving.')
    elif action == 'changes':
        w.changes()
    elif action == 'preview':
        if w.process('preview').wait():
            raise ValueError('Could not preview project')
    elif action == 'import':
        w.import_files(args.files)
    elif action == 'pilot':
        pilot(c, STATE)
    elif action == 'save':
        print('Only files saved to disk are covered. Save open editors first.')
        w.save()
    elif action == 'restore':
        w.restore(args.snapshot, args.target)
    elif action == 'watch':
        w.watch(args.minutes, args.interval, args.scan, confirm=getattr(args, 'confirm', False))
    elif action == 'new':
        if w.process('new').wait():
            raise ValueError('Could not create project')
    elif action == 'check':
        sp.run(ssh + ['hostname && python3 --version && df -h "$HOME" && nvidia-smi'], check=True)
    elif action == 'ssh':
        sp.run(ssh, check=True)
    elif action in ('prepare', 'resume', 'lab'):
        packages = profile(recipe(c['profile']))
        folder = 'projects/' + w.name
        if action == 'resume':
            ids = w.list()
            if not ids:
                raise ValueError('No snapshot yet. Use new for your first session.')
            saved = w.verify(w.store / ids[0])
            if saved['profile'] != recipe(c['profile']):
                raise ValueError('Profile changed. Review the saved manifest and use restore separately.')
            w.restore(ids[0])
            print('Files restored. If setup fails, retry with prepare.', flush=True)
        if w.process('guard').wait():
            raise ValueError('Check project history before continuing.')
        if action in ('prepare', 'resume'):
            print('Install in remote .venv:', ', '.join(packages) or 'Python only')
            cmd = environments.setup_command(w.name, c['profile'], packages, w.extras)
            sp.run(ssh + [cmd], check=True)
        else:
            print('Open the token URL printed by Jupyter. Ctrl+C to stop.', flush=True)
            cmd = f'cd {folder} && exec .venv/bin/jupyter-lab --no-browser --ip=127.0.0.1 --port=18888 --ServerApp.port_retries=0'
            sp.run(ssh[:-1] + ['-t', '-o', 'ExitOnForwardFailure=yes', '-L',
                              '127.0.0.1:18888:127.0.0.1:18888', ssh[-1], cmd], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')
    choices = 'demo setup check new prepare lab ssh save list verify restore watch pilot resume preview import inspect changes status session-demo start link'.split()
    for name in choices:
        p = sub.add_parser(name)
        if name == 'import':
            p.add_argument('files', nargs='+', help='Remote home filenames (.py or .ipynb)')
        if name == 'watch':
            p.add_argument('minutes', metavar='END', help='local HH:MM today, "YYYY-MM-DD HH:MM" or remaining minutes')
            p.add_argument('--interval', type=int, default=10, help='minutes between saves')
            p.add_argument('--scan', type=int, default=60, help='seconds between change scans, 0 disables')
        if name in ('restore', 'inspect'):
            p.add_argument('--snapshot')
        if name == 'restore':
            p.add_argument('--target')
    args = parser.parse_args()
    if args.command:
        run(args)
        return
    while True:
        print('\n  SPARKLING   /   0.7 dev       ·     0  Exit')
        print(' 21  Guided start  ·  First connection or new reservation\n')
        print('  1  Offline demo      2  Setup / switch host    3  Check GPU')
        print('  4  New project       5  Prepare environment    6  JupyterLab')
        print('  7  SSH terminal      8  Save snapshot          9  Verify history')
        print(' 10  Verify latest    11  Restore               12  Session Manager')
        print(' 13  SSH round-trip test   14  Resume latest + prepare')
        print(' 15  Preview backup   16  Import course files   17  Inspect local backup')
        print(' 18  Compare with last verified backup   19  Session report')
        print(' 20  Offline session demo     22  Link existing folder to history')
        try:
            choice = input('\n  Select > ').strip()
            if choice == '0':
                return
            if choice not in map(str, range(1, len(choices)+1)):
                continue
            args.command = choices[int(choice)-1]
            if args.command == 'import':
                print('Copy from the remote home folder. Originals stay there.')
                run(argparse.Namespace(command='preview'))
                args.files = shlex.split(input('Filenames (quote spaces, blank cancels) > '))
                if not args.files:
                    continue
            if args.command == 'watch':
                print('Use local time on this computer. For tomorrow enter YYYY-MM-DD HH:MM.')
                args.minutes = input('Reservation end today (HH:MM) or minutes left > ').strip()
                args.confirm = True
                args.interval = int(input('Save interval in minutes [10] > ') or 10)
                args.scan = int(input('Change scan in seconds [60, 0 disables] > ') or 60)
            if args.command in ('restore', 'inspect'):
                args.snapshot = input('Snapshot ID [latest] > ').strip() or None
            if args.command == 'restore':
                args.target = input('New folder name [configured project] > ').strip() or None
            run(args)
        except EOFError as error:
            if not str(error) or 'EOF when reading' in str(error):
                return
            print('Transfer stopped:', error)
        except ERRORS as error:
            print('Stopped:', error)


if __name__ == '__main__':
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except ERRORS as error:
        sys.exit(f'Stopped: {error}')
