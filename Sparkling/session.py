"""Reservation-aware foreground backups. The supplied deadline is local only."""
from datetime import datetime
import json
import math
import os
import subprocess
import sys
import tempfile
import re
import shutil
import time

from transfer import describe_coverage

FAILURES = (OSError, EOFError, ValueError, TypeError, KeyError, subprocess.CalledProcessError)


def clock_text(seconds):
    m, s = divmod(max(0, math.ceil(seconds)), 60)
    h, m = divmod(m, 60)
    return f'{h:02}:{m:02}:{s:02}'


def local_time(timestamp):
    return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec='seconds')


def reservation_end(value, now):
    """Resolve minutes, today's local time or an explicit local date and time."""
    text = str(value).strip()
    if re.fullmatch(r'[0-9]+', text):
        minutes = int(text)
        if not 1 <= minutes <= 1440:
            raise ValueError('Use 1–1440 minutes')
        return now + minutes * 60
    if re.fullmatch(r'[0-9]{2}:[0-9]{2}', text):
        text = f'{datetime.fromtimestamp(now):%Y-%m-%d} {text}'
    try:
        wall = datetime.strptime(text, '%Y-%m-%d %H:%M')
        if wall.strftime('%Y-%m-%d %H:%M') != text:
            raise ValueError
    except ValueError:
        raise ValueError('Enter HH:MM, YYYY-MM-DD HH:MM or minutes remaining.') from None
    if not 0 <= (wall.date() - datetime.fromtimestamp(now).date()).days <= 1:
        raise ValueError('Enter today or tomorrow within the next 24 hours.')
    # Round-trip both occurrences to reject skipped or repeated local times.
    possible = {wall.replace(fold=fold).timestamp() for fold in (0, 1)}
    valid = [t for t in possible if datetime.fromtimestamp(t) == wall]
    if len(valid) != 1:
        raise ValueError('Clock change at that time. Enter minutes remaining instead.')
    end = valid[0]
    if not 0 < end - now <= 86400:
        raise ValueError('End must be within the next 24 hours. For tomorrow use YYYY-MM-DD HH:MM.')
    return end


def report_path(workspace):
    return workspace.store.parent.parent / 'sessions' / (workspace.history_key + '.json')


def show_status(workspace):
    path = report_path(workspace)
    if not path.exists():
        print('No timed session recorded for this project.')
        return
    record = json.loads(path.read_text())
    print('Last recorded session for', workspace.history_key, '·', record['state'])
    print('Updated', local_time(record['updated']), '· planned end', local_time(record['end']))
    print('Last check:', record['scope'], '· failures:', record['failures'])
    if record['last_ok'] is not None:
        print('Last successful save check:', local_time(record['last_ok']))
    else:
        print('No successful save in this session.')
    if record.get('coverage') and any(record['coverage'].values()):
        print('At the last successful save check:')
        describe_coverage(record['coverage'])
    if record.get('pending'):
        print(f"Last scan found {record['pending']} pending change(s). No later save confirmed.")
    if record['state'] in ('incomplete', 'stopped'):
        print('Later changes may be missing. If still connected, save editors and use menu 8.')
    print('Only saved project files are covered. Unsaved editor changes cannot be checked.')
    if record['state'] == 'running':
        print('This is a recorded event. Check the watch terminal for live activity.')
    snapshot = record['snapshot']
    if snapshot and snapshot in workspace.list():
        manifest = workspace.verify(workspace.store / snapshot)
        count = len(manifest['files'])
        print('Verified session snapshot:', snapshot, '·', count, 'file' if count == 1 else 'files')
        print('Restore to a fresh folder with: python3 sparkling.py restore --snapshot', snapshot)
    else:
        print('No session snapshot available. Use list to check earlier backups.')


class Session:
    def __init__(self, workspace, minutes, interval, scan=60, clock=time):
        if not 1 <= interval <= 1440:
            raise ValueError('Use 1–1440 minutes')
        if not 0 <= scan <= 86400:
            raise ValueError('Scan interval must be 0–86400 seconds')
        self.w = workspace
        self.clock = clock
        self.scan = scan
        self.period = interval * 60
        start = clock.time()
        self.end = reservation_end(minutes, start)
        duration = self.end - start
        self.checkpoint = self.end - min(120, duration / 2)
        self.final = self.end - min(20, duration / 6)
        self.alerts = [n for n in (600, 300, 120, 60, 30) if n <= duration]
        self.record = dict(state='running', end=self.end, last_ok=None, snapshot=None,
                           failures=0, scope='not checked')
        self.task = 'starting'
        self.live = sys.stdout.isatty()

    def write(self, state='running'):
        self.record.update(state=state, updated=self.clock.time())
        path = report_path(self.w)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
            json.dump(self.record, out, indent=2)
        os.replace(out.name, path)

    def display(self):
        left = self.end - self.clock.time()
        if self.alerts and left <= self.alerts[0]:
            self.alerts = [n for n in self.alerts if n < left]
            if left > 0:
                print(('\a' if self.live else '') + f'\nReminder · {clock_text(left)} left. Save open editors now.', flush=True)
        if self.live:
            ok = self.record['last_ok']
            last = datetime.fromtimestamp(ok).strftime('%H:%M:%S') if ok is not None else '--:--:--'
            width = max(1, shutil.get_terminal_size().columns - 1)
            line = f"{clock_text(left)} left | last OK {last} | {self.task} | {self.record['scope']}"
            print('\r' + line[:width].ljust(width), end='', flush=True)

    def run(self):
        print('Planned end', local_time(self.end), '· Ctrl+C stops monitoring.')
        print('Only saved files in the selected remote project are covered.', flush=True)
        self.write()
        self.w.watch_end = self.end
        try:
            self.schedule()
        except KeyboardInterrupt:
            self.write('stopped')
            print('\nMonitoring stopped. Later edits need a manual save.')
            raise
        except Exception:
            self.write('incomplete')
            print('\nMonitoring incomplete. Check the last verified backup with menu 19.')
            raise
        finally:
            self.w.watch_end = None
        self.write('finished')
        print('\nTimer ended. Only files captured by the last successful save are covered.')

    def schedule(self):
        due = self.clock.time()
        check = float('inf')
        retry = 0
        finished = False
        while True:
            now = self.clock.time()
            if now >= self.end:
                break
            self.display()
            if finished or now < min(due, check):
                wake = self.end if finished else min(due, check, self.end)
                pause = min(1, wake - now)
                self.clock.sleep(pause)
                resumed = self.clock.time()
                if now + pause + 5 < resumed < self.end:
                    print('\nClock advanced while waiting. Checking backup now.', flush=True)
                    finished = False
                    due = resumed
                continue
            saving = now >= due
            self.task = 'saving' if saving else 'checking'
            print(f'\n{clock_text(self.end-now)} left · {self.task}', flush=True)
            try:
                if saving:
                    stamp = self.w.save()
                    self.record.update(snapshot=stamp, last_ok=self.clock.time(),
                                       scope='saved at last check', pending=0,
                                       coverage=self.w.coverage)
                    finished = now >= self.final
                    if finished:
                        self.record['scope'] = 'final check complete · later edits need a manual save'
                        print('Final save complete. Later edits need a manual save.', flush=True)
                    boundary = self.checkpoint if now < self.checkpoint else self.final
                    due = min(self.clock.time() + self.period, boundary)
                else:
                    changed = self.w.changes()
                    self.record['pending'] = changed
                    self.record['scope'] = f'{changed} pending' if changed else 'eligible files unchanged'
                retry = 0
                check = self.clock.time() + self.scan if self.scan else float('inf')
                self.task = 'final saved' if finished else 'waiting'
            except FAILURES as error:
                self.record['failures'] += 1
                self.record['scope'] = 'unknown'
                retry += 1
                delay = min(5 * 2 ** min(retry - 1, 3), 30)
                now = self.clock.time()
                due = min(now + delay, self.final if now < self.final else self.end)
                check = float('inf')
                self.task = 'retry pending'
                print('SAVE FAILED' if saving else 'SCAN FAILED', error, flush=True)
                if due < self.end:
                    print(f'Retrying save in {math.ceil(due-now)}s. Check VPN and SSH.', flush=True)
            self.write()
        if not finished:
            self.record['scope'] = 'unknown'
            raise ValueError('Final save unconfirmed. Run status and list to find a verified backup.')
