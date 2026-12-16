"""One loopback-only Jupyter process per active project. Never log the token."""
import json
import re
import secrets
import shlex
import socket
import subprocess as sp
import tempfile
import threading
import queue
import time
import http.client

REMOTE = r'''
import os, select, shutil, subprocess, sys, time, socket
port = int(sys.argv[1])
token = sys.stdin.readline().strip()
if len(token) != 64:
    raise SystemExit(1)
def stop(reason):
    print(reason, flush=True)
    raise SystemExit(0)
if not os.access('.venv/bin/jupyter-lab', os.X_OK):
    stop('missing')
if shutil.disk_usage('.').free < 64 << 20:
    stop('space')
try:
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', port))
except OSError:
    stop('port')
env = dict(os.environ, JUPYTER_TOKEN=token)
p = subprocess.Popen(['.venv/bin/jupyter-lab','--no-browser','--ip=127.0.0.1',
    '--port='+str(port),'--ServerApp.port_retries=0'], env=env,
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    announced = False
    while p.poll() is None:
        if select.select([sys.stdin],[],[],0.25)[0]:
            break
        if not announced:
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.5):
                    print('ready',flush=True)
                    announced = True
            except OSError:
                pass
    if not announced:
        print('exited', flush=True)
finally:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=6)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
'''


REASONS = ('missing', 'space', 'port', 'exited')


class LabError(ValueError):
    """Why JupyterLab did not start: one of REASONS, network or slow."""
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class Tunnel:
    proc = None
    address = None

    def running(self):
        proc = self.proc
        return proc is not None and proc.poll() is None

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=3)
            except (OSError, sp.TimeoutExpired):
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
        self.address = self.proc = None

    def launch(self, ssh, project, end, attempts=3):
        # A port can be taken on either side between choosing and using it.
        for attempt in range(attempts):
            try:
                return self.start(ssh, project, end)
            except LabError as error:
                if error.kind != 'port' or attempt == attempts - 1 or time.time() >= end:
                    raise

    def start(self, ssh, project, end):
        if self.running():
            return self.address
        self.close()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        token = secrets.token_hex(32)
        cmd = 'cd projects/' + project + ' && exec ' + shlex.join(['python3','-c',REMOTE,str(port)])
        args = ssh[:-1]+['-T','-o','ExitOnForwardFailure=yes','-L',
            f'127.0.0.1:{port}:127.0.0.1:{port}',ssh[-1],cmd]
        errors = tempfile.TemporaryFile()
        self.proc = sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=errors)
        try:
            self.proc.stdin.write((token+'\n').encode())
            self.proc.stdin.flush()
            # Windows selectors cannot wait on a subprocess pipe.
            ready = queue.Queue(maxsize=1)
            def wait_for_lab(pipe):
                try:
                    ready.put(pipe.readline(32).strip())
                except (ValueError, OSError):
                    ready.put(b'')
            threading.Thread(target=wait_for_lab, args=(self.proc.stdout,), daemon=True).start()
            try:
                line = ready.get(timeout=max(0,min(60,end-time.time())))
            except queue.Empty:
                raise LabError('slow') from None
            if line != b'ready':
                raise LabError(self.reason(line, errors))
            for _ in range(25):
                if not self.running() or time.time() >= end:
                    break
                client = http.client.HTTPConnection('127.0.0.1',port,timeout=1)
                try:
                    client.request('GET','/api/status',headers={'Authorization':'token '+token})
                    reply = client.getresponse()
                    if reply.status==200 and 'kernels' in json.loads(reply.read(16384)):
                        self.address = dict(port=port,token=token)
                        return self.address
                except (OSError, http.client.HTTPException, ValueError):
                    pass
                finally:
                    client.close()
                time.sleep(.2)
            raise LabError('slow' if self.running() else 'exited')
        except Exception:
            self.close()
            raise
        finally:
            errors.close()

    def reason(self, line, errors):
        reported = line.decode(errors='replace')
        if reported in REASONS:
            return reported
        try:
            self.proc.wait(timeout=5)
        except sp.TimeoutExpired:
            return 'exited'
        errors.seek(0)
        text = errors.read(8192).decode(errors='replace').lower()
        if re.search(r'address already in use|cannot listen|port forwarding failed', text):
            return 'port'
        return 'network' if self.proc.returncode == 255 else 'exited'
