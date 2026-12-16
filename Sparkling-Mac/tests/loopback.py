"""Loopback-only test harness, disposable keys and home, no interactive shell."""
import asyncio,asyncssh,os,json,tempfile,sys,shlex,socket
from pathlib import Path
import http.client
sys.path.insert(0,str(Path.cwd()))
import desktop
import tunnel
base=Path(sys.executable).parent
key=asyncssh.generate_private_key('ssh-ed25519')
host=asyncssh.generate_private_key('ssh-ed25519')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    remote_port=sock.getsockname()[1]
class Host(asyncssh.SSHServer):
    def connection_made(self,conn):self.conn=conn
    def begin_auth(self,user):return True
    def public_key_auth_supported(self):return True
    def validate_public_key(self,user,identity):
        return user=='student' and identity==key.convert_to_public()
    def connection_requested(self,addr,port,*args):
        if addr=='127.0.0.1' and port==lab_port:
            return self.conn.forward_connection(addr,remote_port)
        return False

lab_port=None
async def serve(proc):
    global lab_port
    cmd=proc.command or ''
    args=shlex.split(cmd)
    cwd=home/'device'
    if args==['python3','-c',desktop.onboarding.PROBE,'sparkling-probe']:
        pass
    elif cmd.startswith(('cd projects/algebra && test ! -L .venv && python3 -m venv ','cd projects/copy && test ! -L .venv && python3 -m venv ')):
        d=cwd/args[1]/'.venv/bin'
        d.mkdir(parents=True,exist_ok=True)
        (d/'jupyter-lab').symlink_to(base/'jupyter-lab')
        proc.exit(0)
        return
    elif args[:4]==['cd','projects/algebra','&&','exec'] and args[4:7]==['python3','-c',tunnel.REMOTE]:
        cwd=cwd/'projects/algebra'
        lab_port=int(args[7])
        args=['python3','-c',tunnel.REMOTE,str(remote_port)]
    elif args[:2]==['python3','-c'] and args[2]==Path(desktop.transfer.__file__).read_text()+"""
try:
    remote(*sys.argv[1:])
except (OSError, ValueError, EOFError) as error:
    sys.exit('Remote stopped: ' + str(error))
""" and args[3] in ['new','guard','save','changes','survey','sizes','upload','restore'] and args[4]==args[5] and args[4] in ['algebra','copy']:
        pass
    else:
        print('unexpected test request',flush=True)
        proc.exit(1)
        return
    worker=await asyncio.create_subprocess_exec(sys.executable,'-I','-B',*args[1:],cwd=cwd,
        env=dict(os.environ,HOME=str(home/'device')),stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    async def feed():
        try:
            while data:=await proc.stdin.read(65536):
                worker.stdin.write(data)
                await worker.stdin.drain()
        finally:worker.stdin.close()
    task=asyncio.create_task(feed())
    sent=0
    try:
        while data:=await worker.stdout.read(65536):
            proc.stdout.write(data)
            await proc.stdout.drain()
            sent+=len(data)
            if args[3:4]==['save'] and (home/'cut-transfer').exists() and sent>=65536:
                # Close only this test channel, after the inventory and a partial file.
                (home/'cut-transfer').unlink()
                proc.exit(1)
                if worker.returncode is None:
                    worker.kill()
                while await worker.stdout.read(65536):
                    pass
                await worker.wait()
                return
        proc.exit(await worker.wait())
    finally:
        task.cancel()
        worker.stdin.close()

async def main():
    (home/'device').mkdir()
    (home/'bin').mkdir()
    key.write_private_key(home/'id')
    (home/'id').chmod(0o600)
    wrapper=home/'bin/ssh'
    wrapper.write_text('#!/bin/sh\nexec /usr/bin/ssh -F "$HOME/config" -o IdentityAgent=none "$@"\n')
    wrapper.chmod(0o700)
    (home/'config').write_text('UserKnownHostsFile '+str(home/'known')+chr(10))
    server=await asyncssh.create_server(Host,'127.0.0.1',0,server_host_keys=[host],process_factory=serve,encoding=None)
    client=await asyncio.create_subprocess_exec('/usr/bin/python3','-I','-B','-S','desktop.py',
        env=dict(os.environ,HOME=str(home),PATH=str(home/'bin')+':/usr/bin:/bin'),stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    async def call(action,**fields):
        client.stdin.write(json.dumps(dict(action=action,**fields)).encode()+b'\n')
        await client.stdin.drain()
        d=json.loads(await asyncio.wait_for(client.stdout.readline(),75))
        assert not d.get('message'),(action,d.get('message'))
        return d
    try:
        fields=dict(address='student@127.0.0.1',key=str(home/'id'),port=str(server.get_port()),interval='1',end='5')
        challenge=await call('connect',**fields)
        assert challenge.get('fingerprint')==host.get_fingerprint('sha256')
        response=await call('connect',**fields,approved=challenge['fingerprint'])
        assert response['session']['state']=='connected'
        print('OpenSSH and verified first-use host key PASS',flush=True)
        response=await call('new',project='algebra',profile='science')
        assert response['session']['stamp']
        f=home/'device/projects/algebra/hello.py'
        f.write_text('print(1234)')
        stamp=(await call('save',project='algebra'))['session']['stamp']
        store=home/'.labport/snapshots/algebra'
        previous=set(store.iterdir())
        payload=f.parent/'experiment.csv'
        payload.write_bytes(os.urandom(2**20))
        (home/'cut-transfer').touch()
        failed=(await call('save',project='algebra'))['session']
        assert not (home/'cut-transfer').exists()
        assert failed['state']=='uncertain' and failed['issue'] and failed['stamp']==stamp
        assert set(store.iterdir())==previous
        assert (store/stamp/'files/hello.py').read_bytes()==f.read_bytes()
        retried=(await call('check'))['session']
        assert retried['state']=='connected' and not retried['issue'] and retried['stamp']!=stamp
        assert (store/retried['stamp']/'files/experiment.csv').read_bytes()==payload.read_bytes()
        print('Partial SSH transfer discarded and retry verified PASS',flush=True)
        lesson=home/'Study notes.py'
        lesson.write_text('print(123)')
        response=await call('upload',project='algebra',source=str(lesson))
        assert response.get('uploaded')==lesson.name
        example=await call('example',project='algebra')
        assert example['uploaded']=='Signal-lab.ipynb'
        (f.parent/'weights.safetensors').write_bytes(b'test-only')
        assert (await call('sizes',project='algebra'))['groups']['m']==[1,9]
        stamp=(await call('setScope',project='algebra',selection='dwm'))['session']['stamp']
        assert (f.parent/lesson.name).read_bytes()==lesson.read_bytes()
        print('Real SSH project transfer and Mac upload PASS',flush=True)
        info=(await call('lab',project='algebra'))['browser']
        def check():
            c=http.client.HTTPConnection('127.0.0.1',info['port'],timeout=5)
            c.request('GET','/lab',headers={'Authorization':'token '+info['token']})
            r=c.getresponse()
            assert r.status==200 and b'JupyterLab' in r.read()
            c.close()
        await asyncio.to_thread(check)
        print('OpenSSH port forwarding with JupyterLab PASS',flush=True)
        await call('disconnect')
        known=home/'known'
        old=asyncssh.generate_private_key('ssh-ed25519').export_public_key('openssh')
        marker=('[127.0.0.1]:'+fields['port']+' ').encode()+old
        known.write_bytes(marker)
        changed=await call('connect',**fields)
        assert changed.get('changedHost') and 'fingerprint' not in changed, changed
        response=await call('connect',**fields,replacement=host.get_fingerprint('sha256'))
        assert response['session']['state']=='connected'
        assert known.read_bytes()==marker
        print('Provider-confirmed key rotation PASS',flush=True)
        response=await call('restore',project='algebra',target='copy',stamp=stamp)
        assert response['session']['profile']=='science'
        assert (home/'device/projects/copy/weights.safetensors').read_bytes()==b'test-only'
        assert (home/'device/projects/copy/Signal-lab.ipynb').read_bytes()==(f.parent/'Signal-lab.ipynb').read_bytes()
        assert (home/'device/projects/copy/hello.py').read_bytes()==f.read_bytes()
        assert (home/'device/projects/copy/experiment.csv').read_bytes()==payload.read_bytes()
        assert (home/'device/projects/copy'/lesson.name).read_bytes()==lesson.read_bytes()
        await call('disconnect')
        assert known.read_bytes()==marker
        assert (await call('connect',**fields))['changedHost']
        print('Restore and session-only trust PASS',flush=True)
    finally:
        client.stdin.close()
        await client.wait()
        server.close()
        await server.wait_closed()

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp).resolve()
    asyncio.run(main())
