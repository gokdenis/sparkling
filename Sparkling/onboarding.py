"""Guided setup for a manually reserved Linux GPU host."""
import ipaddress
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess as sp


def destination(value):
    # Linux account names may contain dots, as in jan.kowalski. IPv6 is not
    # accepted: school reservations give a host name or an IPv4 address.
    match = re.fullmatch(r'(?:ssh[ \t]+)?([\w][\w.-]{0,63})@([a-zA-Z0-9.-]+)', value.strip(), re.ASCII)
    if not match or match[1].endswith('.'):
        raise ValueError('Enter only user@host or ssh user@host. Leave out options and passwords.')
    user, host = match.groups()
    if re.fullmatch('[0-9.]+', host):
        ipaddress.IPv4Address(host)
    elif len(host) > 253 or any(not re.fullmatch('[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', label)
                               for label in host.split('.')):
        raise ValueError('Check the host name on the reservation page.')
    return user, host


def identity(value):
    if value in ('', '-'):
        return ''
    if '%' in value or '\n' in value or 'PRIVATE KEY' in value:
        raise ValueError('Enter a plain file path only.')
    try:
        path = Path(value).expanduser().absolute()
    except RuntimeError:
        raise ValueError('Check the home directory in the key path.') from None
    if path.suffix.lower() == '.pub' or not path.is_file():
        raise ValueError('Select an existing private key file, without the .pub suffix.')
    return str(path)


def hint(stderr):
    text = stderr.lower()
    for words, message in [
        (('host key', 'identification has changed'), 'Stop and verify the host fingerprint with the provider.'),
        (('permission denied', 'load key', 'bad permissions', 'too many authentication'),
         'The DGX did not accept your key. Check the username on the reservation page, choose the private key '
         'that matches the public key in your reservation, and wait until the account is ready.'),
        (('resolve hostname', 'name resolution'),
         'The address was not found. Connect to the campus VPN and copy the address again from the reservation page.'),
        (('refused',), 'The DGX is not accepting SSH yet. Wait until the account is ready and check the port on the reservation page.'),
        (('timed out', 'unreachable', 'no route'),
         'The DGX did not answer. Connect to the campus VPN and check that your reservation has started.'),
        (('closed by remote', 'connection reset', 'closed by'),
         'The DGX closed the connection. Wait a minute after the reservation starts, then try again.'),
        (('python3:',), 'The host needs Python 3.9 or later.'),
    ]:
        if any(word in text for word in words):
            return message
    return 'Could not connect. Check the VPN, the address and port from your reservation, and your SSH key.'


def setup_hint(stderr):
    """Next step for a failed environment setup, from pip and venv messages."""
    text = stderr[-20000:]
    lower = text.lower()
    if 'no space left' in lower or 'disk quota' in lower:
        return ('Setup stopped: the DGX disk is full. Remove large files you no longer need, '
                'then choose Retry setup. Your backups are safe.')
    if 'ensurepip is not available' in lower or 'no module named venv' in lower:
        return 'The DGX cannot create a Python environment. Ask the lab staff to install python3-venv.'
    missing = re.search(r'no matching distribution found for ([A-Za-z0-9_.+=<>!-]{1,100})', text, re.I)
    if missing:
        return (f'Package {missing[1]} could not be installed on this DGX. '
                'Remove it in Project packages, then choose Retry setup.')
    if any(w in lower for w in ('temporary failure in name resolution', 'connection timed out',
                                'max retries exceeded', 'network is unreachable', 'proxyerror')):
        return 'The DGX could not download packages. Retry setup in a few minutes or ask the lab staff about internet access.'
    return 'Project opened. Setup failed. Check the connection, remote disk space and Python venv, then retry setup.'


PROBE = """
import json, os, shutil, subprocess, sys
folder = os.path.expanduser('~/projects')
path = os.path.join(folder, sys.argv[1])
state = 'existing' if os.path.isdir(path) else 'empty'
if os.path.islink(folder) or os.path.islink(path) or any(
        os.path.lexists(p) and not os.path.isdir(p) for p in (folder, path)):
    state = 'blocked'
gpu = False
if shutil.which('nvidia-smi'):
    try:
        gpu = bool(subprocess.check_output(['nvidia-smi', '-L'], timeout=8).strip())
    except (OSError, subprocess.SubprocessError):
        pass
print(json.dumps([sys.version_info[:2], gpu, state]))
"""


def probe(ssh, project):
    try:
        result = sp.run(ssh + [shlex.join(['python3', '-c', PROBE, project])],
                        capture_output=True, text=True, timeout=90)
    except sp.TimeoutExpired:
        raise ValueError('SSH check timed out. Check VPN, reservation and SSH prompts.') from None
    if result.returncode:
        raise ValueError(hint(result.stderr))
    try:
        version, gpu, state = json.loads(result.stdout.strip().splitlines()[-1])
        major, minor = version
        if type(major) != int or type(minor) != int or type(gpu) != bool or state not in ('existing', 'empty', 'blocked'):
            raise ValueError
    except (TypeError, ValueError, IndexError):
        raise ValueError('Unexpected SSH response. Check the remote Python installation.') from None
    if (major, minor) < (3, 9):
        raise ValueError('Remote Python 3.9 or later required.')
    print(f'SSH connected · Python {major}.{minor} · GPU check', 'passed' if gpu else 'unavailable, try Check GPU')
    if state == 'blocked':
        raise ValueError('Project path is a link or a file. Check the path before continuing.')
    return state


def collect(old, profiles):
    if not shutil.which('ssh'):
        raise ValueError('Install the OpenSSH client on your computer first.')
    print('1  OpenSSH found. Connect your VPN if required. Wait for a ready Direct SSH reservation.')
    print('2  Copy only the login and host. Never paste passwords or key contents.')
    user, host = destination(input('user@host > '))
    port = input('SSH port [22] > ').strip() or '22'
    if not re.fullmatch('[0-9]{1,5}', port) or not 1 <= int(port) <= 65535:
        raise ValueError('Enter an SSH port between 1 and 65535.')
    key = old.get('key') or '-'
    key = identity(input(f'Private key path [{key}], - for SSH defaults > ').strip() or key)
    print('3  Reuse your project and profile to continue. Use project@label for separate histories.')
    project = old.get('project', 'my-lab')
    project = input(f'Project [{project}] > ').strip() or project
    profile = old.get('profile', 'python')
    profile = input(f'Profile ({", ".join(profiles)}) [{profile}] > ').strip() or profile
    if profile not in profiles:
        raise ValueError('Select a listed profile.')
    return dict(user=user, host=host, port=port, key=key, project=project, profile=profile)
