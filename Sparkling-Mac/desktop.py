"""Desktop session worker. Fixed JSON operations on stdin, one response per line."""
import hashlib
import stat
import json
import os
import re
import shlex
import subprocess as sp
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import reader
import labport as core
import environments
import onboarding
import session
import transfer
from tunnel import LabError, Tunnel

# Reuse the CLI transport with non-interactive authentication for all transfers.
base_ssh = core.connection


def transport(config):
    args=base_ssh(config)
    # A provider-confirmed replacement lives only for this reservation.
    # Never edit the user's old key or reuse a multiplexed connection.
    args[1:1]=['-o','ControlPath=none','-o','UpdateHostKeys=no']
    if 'session_hosts' in config:
        path=config['session_hosts']
        if os.name=='nt':
            path='"'+Path(path).as_posix()+'"'
        args[1:1]=['-o','UserKnownHostsFile='+path]
    return args


def ssh(config):
    args = transport(config)
    return [args[0], '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
            '-o','ForwardAgent=no','-o','ForwardX11=no'] + args[1:]


LAB_PROBLEMS={
    'missing':'JupyterLab is not installed in this project yet. Choose Retry setup, then open JupyterLab again.',
    'space':'The DGX disk is full, so JupyterLab cannot start. Remove large files you no longer need, then try again. Your backups are safe.',
    'port':'JupyterLab could not get a free port on the DGX. Wait a moment and try again.',
    'network':'Cannot reach the DGX. Check the VPN and that your reservation is still active, then try again.',
    'slow':'JupyterLab is taking too long to start. Try again in a minute. If it keeps failing, choose Retry setup.',
    'exited':'JupyterLab stopped while starting. Choose Retry setup, then try again. Your project files are unchanged.',
}


class Problem(Exception):
    pass


# One next step per known cause. Old backups are never touched by a failed save.
SAVE_PROBLEMS = {
    'network': 'Cannot reach the DGX. Check the VPN and SSH connection. Retrying shortly.',
    'history': 'Backup paused. The DGX folder belongs to a different Sparkling project. '
               'Your saved backups are unchanged. End the session and check the project name.',
    'missing': 'Backup paused. The project folder is missing on the DGX. '
               'Your saved backups are unchanged. Restore the latest backup into a new folder.',
    'changed': 'Files changed during the backup. Retrying shortly.',
    'empty': 'Nothing to back up yet. Save a file inside the project folder in JupyterLab.',
    'space': 'Not enough disk space. Free space on this computer. Retrying shortly.',
    'dgxspace': 'Backup paused. The DGX disk is full. Remove large files you no longer need on the DGX, '
                'then choose Back up now. Your saved backups are unchanged.',
    'verify': 'The received files did not match their checksums. Retrying shortly. Existing backups are kept.',
    'local': 'Cannot write backups on this computer. Check disk access. Retrying shortly.',
}


RESTORE_PROBLEMS={
    'network':'Restore stopped: cannot reach the DGX. Check the VPN and reservation, then restore again. '
              'Your backup is unchanged.',
    'dgxspace':'Restore stopped: the DGX disk is full. Remove large files you no longer need on the DGX, '
               'then restore again. Your backup is unchanged.',
    'remote':'Restore stopped. Check SSH and choose an unused folder. Existing projects are kept.',
}


def save_problem(error):
    kind=getattr(error,'kind',None)
    if kind is None and getattr(error,'errno',0)==28:
        kind='space'
    return SAVE_PROBLEMS.get(kind,'Backup check failed. Check VPN, SSH and project access. Retrying shortly.')


def require(condition,message):
    if not condition:
        raise Problem(message)


def defaults():
    try:
        c=json.loads(reader.checked(core.STATE/'config.json').read_text())
        user,host=onboarding.destination(c['user']+'@'+c['host'])
        return dict(address=user+'@'+host,port=str(int(c['port'])),hasKey=bool(c.get('key')))
    except (OSError,TypeError,KeyError,ValueError,AttributeError):
        return {}


def settings(q):
    user,host=onboarding.destination(q['address'])
    port=int(q['port'])
    require(1<=port<=65535,'Use an SSH port between 1 and 65535.')
    key=q.get('key','')
    if key=='saved':
        prev=defaults()
        require(prev.get('address')==user+'@'+host and prev.get('port')==str(port),
                'Choose a key for the new host or use the SSH agent.')
        key=json.loads(reader.checked(core.STATE/'config.json').read_text()).get('key','')
    return dict(host=host,user=user,port=str(port),key=onboarding.identity(key))


def probe(c,approved=''):
    args=transport(c)
    args[1:1]=['-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no',
               '-o','ForwardAgent=no','-o','ForwardX11=no','-o','FingerprintHash=sha256']
    with tempfile.TemporaryDirectory() as tmp:
        challenge=Path(tmp)/'fingerprint'
        env=dict(os.environ,SSH_ASKPASS=str(HERE/('fingerprint.exe' if os.name=='nt' else 'fingerprint')),SSH_ASKPASS_REQUIRE='force',
                 DISPLAY='sparkling',SPARK_CHALLENGE=str(challenge),SPARK_APPROVED=approved,LC_ALL='C')
        cmd=shlex.join(['python3','-c',onboarding.PROBE,'sparkling-probe'])
        p=sp.run(args+[cmd],env=env,stdin=sp.DEVNULL,capture_output=True,timeout=28)
        if challenge.exists():
            return dict(fingerprint=challenge.read_text())
        if p.returncode:
            error=p.stderr.decode(errors='replace')
            if ('REMOTE HOST IDENTIFICATION HAS CHANGED' in error and
                    'REVOKED' not in error.upper() and 'session_hosts' not in c):
                match=re.search(r'fingerprint for the [^\n]+ key sent by the remote host is\s+(SHA256:[A-Za-z0-9+/]{43})(?=[.\s]|$)',error)
                if match:
                    return dict(changed=match[1])
            raise Problem(onboarding.hint(error))
    version,gpu,_=json.loads(p.stdout.splitlines()[-1])
    require(tuple(version)>=(3,9),'The remote device needs Python 3.9 or later.')
    return dict(python='.'.join(map(str,version)),gpu=gpu is True)


def run(c,cmd,timeout=30,output=False,errors=False):
    p=sp.run(ssh(c)+[cmd],stdin=sp.DEVNULL,stdout=sp.PIPE if output else sp.DEVNULL,
             stderr=sp.PIPE if errors else sp.DEVNULL,timeout=timeout)
    if p.returncode==255:
        raise ConnectionError
    return p


class Desktop:
    def __init__(self):
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.tunnel=Tunnel()
        self.c=None
        self.w=None
        self.timer=None
        self.challenge=None
        self.trust_dir=None
        self.status={'state':'offline'}
        self.due=self.scan=float('inf')
        self.ready=False
        self.reported=0.0

    def progress(self,kind,done,total,started):
        """Share transfer progress. The status poll reads it from memory. During a
        request from the window the bridge is busy, so the local reader reads the file."""
        now=time.time()
        if done<total and now-self.reported<.5:
            return
        self.reported=now
        info=dict(kind=kind,done=done,total=total,started=started,updated=now)
        self.status['transfer']=info
        folder=reader.checked(core.STATE/'sessions')
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        draft=reader.checked(folder/'.progress.tmp')
        draft.write_text(json.dumps(info))
        os.replace(draft,folder/reader.PROGRESS)

    def progress_done(self):
        self.status.pop('transfer',None)
        try:
            reader.checked(core.STATE/'sessions'/reader.PROGRESS).unlink(missing_ok=True)
        except (OSError,ValueError):
            pass

    def connect(self,q):
        require(not self.c,'End the current session first.')
        try:
            c=settings(q)
        except (OSError,ValueError,KeyError):
            raise Problem('Check the user@host address, SSH port and selected identity file against your reservation.')
        try:
            end=session.reservation_end(q['end'],time.time())
        except (ValueError,KeyError):
            raise Problem('Enter the local end time as HH:MM or the minutes left, from 1 to 1440.')
        interval=int(q['interval'])
        require(1<=interval<=60,'Use a backup interval from 1 to 60 minutes.')
        approved=q.get('approved','')
        replacement=q.get('replacement','')
        challenge=self.challenge
        if approved or replacement:
            kind='changed' if replacement else 'fingerprint'
            require(not (approved and replacement) and challenge and
                    challenge[:3]==(c,kind,replacement or approved),
                    'Fingerprint mismatch. Stop and confirm the assigned device with your school.')
            end=challenge[3]
            require(end>time.time(),'The reservation time has elapsed.')
        self.challenge=None
        if replacement:
            directory=tempfile.TemporaryDirectory(prefix='sparkling-host-')
            try:
                hosts=Path(directory.name)/'known_hosts'
                c['session_hosts']=str(hosts)
                result=probe(c,replacement)
                require('python' in result and hosts.is_file() and hosts.stat().st_size>0,
                        'Could not verify the replacement device. Check with your school.')
                require(end>time.time(),'The reservation time has elapsed.')
            except BaseException:
                directory.cleanup()
                raise
            self.trust_dir=directory
        else:
            result=probe(c,approved)
            for kind in ('changed','fingerprint'):
                if kind in result:
                    self.challenge=(c,kind,result[kind],end)
                    if kind=='changed':
                        return dict(changedHost=True)
                    return result
            require(end>time.time(),'The reservation time has elapsed.')
        self.c=c
        self.end=end
        self.interval=interval
        self.status=dict(result,state='connected',host=c['host'],end=end,interval=interval)
        return {}

    def record(self,state='running'):
        if not self.timer:
            return
        try:
            self.timer.write(state)
        except OSError:
            self.status['reportIssue']=True

    def finish(self,expired=False):
        self.tunnel.close()
        self.record('finished' if self.status.get('final') else 'incomplete' if expired else 'stopped')
        self.c=self.timer=self.w=None
        if self.trust_dir:
            self.trust_dir.cleanup()
            self.trust_dir=None
        self.ready=False
        if expired:
            self.status.update(state='ended',lab=False,monitor=False,issue='')
        else:
            self.status={'state':'offline'}
        self.due=self.scan=float('inf')

    def guard(self,timeout=20):
        require(self.w is not None,'Open a project first.')
        with self.w.process('guard') as proc:
            try:
                code=proc.wait(timeout=timeout)
            except sp.TimeoutExpired:
                proc.kill()
                raise
        if code!=0:
            self.status.update(state='uncertain')
            raise Problem('Cannot verify this project. Check the VPN and the remote project history.')

    def activate(self,q):
        require(not self.w,'End the active project session before switching.')
        try:
            source=transfer.history_key(q['project'])
            if q.get('target',source)!=source:
                transfer.valid(q['target'])
        except ValueError:
            raise Problem('Use 1–63 letters, digits, dots, underscores or hyphens. Start with a letter or digit.')
        mode=q['action']
        target=q.get('target',source)
        require(target==source or mode=='restore','Invalid project target.')
        profile=q.get('profile','notebook') if mode=='new' else 'notebook'
        require(profile in environments.PROFILES, 'Choose a supported environment.')
        saved={}

        if mode=='restore':
            result=reader.handle(dict(action='inspect',project=source,stamp=q['stamp']))
            require('files' in result,'This version could not be verified. Select another backup.')
            original=core.Workspace(dict(self.c,project=source,profile=profile),core.STATE)
            ids=original.list()
            require(q['stamp']==ids[0] or target!=source,'Choose a separate folder for an older version.')
            require(target==source or target!=original.name,'Choose a new folder for the copy.')
            require(q['stamp'] in ids,'Backup unavailable.')
            saved=original.verify(original.store/q['stamp'])
            profiles=[k for k in environments.PROFILES if core.recipe(k)==saved['profile']]
            require(profiles,'The saved environment differs from the bundled profiles. Review it in the CLI.')
            profile=profiles[0]
            original.c['profile']=profile
            original.watch_end=self.end
            original.progress=self.progress
        elif mode=='resume':
            previous=core.Workspace(dict(self.c,project=source),core.STATE)
            if previous.list():
                saved=previous.verify(previous.store/previous.list()[0])
                profiles=[k for k in environments.PROFILES if core.recipe(k)==saved['profile']]
                require(profiles, 'Review the environment in the CLI before resuming.')
                profile=profiles[0]
        if profile=='pytorch':
            require(self.status.get('gpu'), 'PyTorch needs an available GPU. Check the assigned DGX.')
        if profile!='python':
            require(tuple(map(int,self.status['python'].split('.'))) >= (3,10),
                    'Notebook profiles need Python 3.10 or later. Use Python starter or a newer device.')
        extras=saved.get('extras',[])
        if extras:
            # Bind approval to the exact package list, including on resume.
            require(json.loads(q.get('approvedPins','[]'))==extras,
                    'Review the extra packages on the latest backup before continuing.')
        w=core.Workspace(dict(self.c,project=target,profile=profile),core.STATE)
        w.extras=extras
        w.progress=self.progress
        w.selection=transfer.saved_scope(saved)
        reader.checked(core.STATE)
        reader.checked(reader.checked(core.STATE/'snapshots')/target)
        reader.checked(core.STATE/'sessions')
        w.watch_end=self.end
        require(time.time()<self.end,'Reservation ended.')
        if mode=='restore':
            try:
                original.restore(q['stamp'],None if source==target else target)
            except (ValueError,OSError,EOFError) as error:
                raise Problem(RESTORE_PROBLEMS.get(getattr(error,'kind',None),RESTORE_PROBLEMS['remote']))
            finally:
                self.progress_done()
        elif mode=='new':
            require(not w.list(),'That history exists. Select a backup or use another name.')
            require(w.process('new').wait()==0,'Creation failed. Check SSH or use an unused project name.')
        elif mode=='resume':
            cmd=shlex.join(['python3','-c', Path(transfer.__file__).read_text()+
                '\ncheck_history(project(sys.argv[1]),sys.argv[2],required=True)',w.name,target])
            require(run(self.c,cmd).returncode==0,
                    'No matching Sparkling project on this device. Restore to a new folder or check your reservation.')
        else:
            raise Problem('Unknown operation.')
        self.w=w
        self.candidates=[]
        self.timer=session.Session(w,1,self.interval,30)
        t=self.timer
        t.end=self.end
        duration=max(0,self.end-time.time())
        t.final=self.end-min(20,duration/6)
        t.checkpoint=self.end-min(120,duration/2)
        t.record['end']=self.end
        self.due=time.time()
        self.status.update(project=target,profile=profile,selection=w.selection,extras=extras,monitor=True,prepared=False,final=False)
        self.backup()
        if time.time()<self.end:
            self.prepare()
        return {}

    def prepare(self):
        # The command reader is serial. Only the monitor can run while setup
        # releases the lock, and its file inventory excludes .venv.
        timer=self.timer
        def budget():
            return timer.final-time.time()-1
        stopped='Setup paused to leave time for the final backup. Check your last verified save.'
        if budget()<=0:
            self.tick()
            raise Problem(stopped)
        try:
            self.guard(timeout=min(20,budget()))
            packages=core.profile(core.recipe(self.w.c['profile']))
            cmd=environments.setup_command(self.w.name,self.w.c['profile'],packages,
                                           self.status.get('extras',[]))
            self.ready=False
            self.status['prepared']=False
            config=self.c
            self.lock.release()
            try:
                limit=min(480,budget())
                require(limit>0,stopped)
                result=run(config,cmd,timeout=limit,errors=True)
            finally:
                self.lock.acquire()
            require(self.timer is timer and time.time()<self.end,'Reservation ended.')
            if result.returncode:
                raise Problem(onboarding.setup_hint((result.stderr or b'').decode(errors='replace')))
            self.ready=True
            self.status['prepared']=True
        except sp.TimeoutExpired:
            if budget()<=0:
                raise Problem(stopped)
            raise
        finally:
            # Give an overdue save priority even on timeout or installation failure.
            if self.timer is timer and time.time()>=self.due:
                self.tick()

    def backup(self,scan=False):
        t=self.timer
        now=time.time()
        if not t or now>=self.end:
            return
        try:
            if scan:
                # Advisory only. Never postpone a full save to finish a survey.
                until_save=min(self.due,t.final)-time.time()
                if until_save<=2:
                    self.scan=float('inf')
                    return
                count=self.w.pending(timeout=min(15,until_save-1))
                t.record.update(pending=count,scope='possible changes' if count else 'remote metadata unchanged')
                self.status.update(pending=count,state='connected',issue='')
            else:
                try:
                    stamp=self.w.save()
                finally:
                    self.progress_done()
                successful=time.time()
                final=now>=t.final
                t.record.update(snapshot=stamp,last_ok=successful,scope='saved at last check',
                                pending=0,coverage=self.w.coverage)
                self.status.update(stamp=stamp,lastOK=successful,pending=0,issue='',problem='',state='connected',
                                   final=final,home=(self.w.coverage or {}).get('home',0),
                                   skippedWeights=(self.w.coverage or {}).get('models',0))
                self.due=float('inf') if final else min(successful+t.period,t.checkpoint if now<t.checkpoint else t.final)
            self.scan=float('inf') if self.status.get('final') else time.time()+30
        except (OSError,ValueError,EOFError,KeyError,TypeError,sp.SubprocessError) as error:
            t.record['failures']+=1
            t.record.update(scope='unknown',pending=None)
            # A connection problem is uncertain. Other causes need the student's action.
            kind=getattr(error,'kind','network')
            self.status.update(state='uncertain' if kind in ('network','remote') else 'connected',
                               issue=save_problem(error),problem=kind,pending=None,final=False)
            self.due=min(self.due if scan else float('inf'),time.time()+10,t.final if now<t.final else self.end)
            self.scan=float('inf')
        self.record()

    def tick(self):
        if self.c and time.time()>=self.end:
            self.finish(True)
        elif self.timer and time.time()>=min(self.scan,self.due):
            self.backup(scan=time.time()<self.due)

    def monitor(self):
        while not self.stop.wait(.5):
            with self.lock:
                try:
                    self.tick()
                except Exception:
                    self.status['issue']='Automatic check interrupted. Verify your latest backup.'

    def upload(self, path):
        name=path.name
        require(transfer.course_file(name) and path.is_absolute(),
                'Choose a visible file ending in .py or .ipynb.')
        try:
            require(not transfer.linked(path) and path.is_file(),'Choose a regular file. Links are not supported.')
            fd=transfer.readable(path)
            with os.fdopen(fd,'rb') as src:
                before=os.fstat(fd)
                require(stat.S_ISREG(before.st_mode),'Choose a regular file on this computer.')
                require(before.st_size<=transfer.COURSE_LIMIT,'Choose a file up to 12 MiB.')
                data=src.read(transfer.COURSE_LIMIT+1)
                require(len(data)==before.st_size and
                        transfer.fingerprint(before)==transfer.fingerprint(os.fstat(fd)),
                        'The file changed while being read. Save it and try again.')
        except OSError:
            raise Problem('Choose a readable file on this computer. Links are not supported.')
        if name.endswith('.ipynb'):
            try:
                notebook=json.loads(data)
                require(isinstance(notebook,dict) and isinstance(notebook.get('cells'),list),
                        'This notebook has no cells list. Export it again from JupyterLab.')
            except (ValueError,RecursionError):
                raise Problem('This notebook could not be read. Export it again from JupyterLab.')
        digest=hashlib.sha256(data).hexdigest()
        header=json.dumps([name,len(data),digest]).encode()+b'\n'
        budget=min(60,self.timer.final-time.time()-2)
        require(budget>1,'Too little time before the final backup. Keep the original on your computer for the next reservation.')
        with self.w.process('upload',stdin=sp.PIPE,stdout=sp.PIPE) as proc:
            try:
                response,_=proc.communicate(header+data,timeout=budget)
            except sp.TimeoutExpired:
                proc.kill()
                proc.communicate()
                self.due=time.time()
                raise Problem('Upload timed out. Check the project and back up before trying again.')
            if proc.returncode==0 and response.strip()==b'exists':
                raise Problem('This name is already in the project. Rename the file on your computer and select it again.')
            if proc.returncode or response.strip()!=digest.encode():
                self.due=time.time()
                raise Problem('Upload could not be confirmed. Check the connection and the project file list before retrying.')
        self.backup()
        if self.status.get('issue'):
            raise Problem('The file reached the DGX. Its backup is unconfirmed. Keep the original and use Back up now.')
        try:
            folder=self.w.store/self.status['stamp']
            saved=core.snapshot_file(folder,json.loads((folder/'manifest.json').read_text()),name)
            with saved.open('rb') as f:
                require(hashlib.sha256(f.read(transfer.COURSE_LIMIT+1)).hexdigest()==digest,
                        'The project file changed after upload. Inspect the latest backup before continuing.')
        except (OSError,KeyError):
            raise Problem('Upload finished but the file is missing from the latest backup. Check the project and back up again.')
        return dict(uploaded=name)

    def environment_command(self, code, seconds):
        budget=self.timer.final-time.time()-2
        require(budget>1, 'Too little time before the final backup.')
        self.guard(timeout=min(20,budget))
        timer=self.timer
        timeout=min(seconds,timer.final-time.time()-2)
        require(timeout>1, 'Too little time before the final backup.')
        cmd='cd projects/'+self.w.name+' && test ! -L .venv && exec '+shlex.join(
            ['.venv/bin/python','-I','-c',code])
        config=self.c
        self.lock.release()
        try:
            result=run(config,cmd,timeout=timeout,output=True)
        finally:
            self.lock.acquire()
        require(timer is self.timer and time.time()<self.end,'Reservation ended.')
        require(result.returncode==0, 'Check the environment and available GPU, then retry.')
        return json.loads(result.stdout)

    def preferences(self,q):
        action=q['action']
        if action=='gpuTest':
            require(self.ready and self.w.c['profile']=='pytorch','Prepare the PyTorch environment first.')
            name,cuda,value=self.environment_command(environments.GPU_CHECK,45)
            require(isinstance(name,str) and isinstance(cuda,str) and value==256,
                    'GPU result could not be verified.')
            return dict(device=name[:120],cuda=cuda[:24],result=value)
        if action=='sizes':
            limit=min(15,self.timer.final-time.time()-2)
            require(limit>1,'Too little time before the final backup.')
            with self.w.process('sizes',stdout=sp.PIPE) as proc:
                try:
                    raw,_=proc.communicate(timeout=limit)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise
                require(proc.returncode==0,'Could not inspect the project. Check your connection.')
            groups=json.loads(raw)
            require(isinstance(groups,dict) and set(groups)=={*transfer.ALL_SCOPE,'other'} and
                    all(isinstance(v,list) and len(v)==2 and all(type(n) is int and n>=0 for n in v)
                        for v in groups.values()),'Could not verify the file list.')
            return dict(groups=groups)
        if action=='packages':
            require(self.ready,'Prepare the environment first.')
            found=self.environment_command(environments.DISCOVER,15)
            base=core.recipe(self.w.c['profile'])['packages']
            available,unavailable=environments.classify(found,base)
            self.candidates=available
            return dict(packages=available,unavailable=unavailable)
        require(self.timer.final-time.time()>3,'The final backup is due. Keep the current preferences.')
        selection=self.w.selection
        extras=self.w.extras
        if action=='setScope':
            self.w.selection=transfer.scope(q['selection'])
        else:
            approved=environments.pins(json.loads(q['pins']),core.recipe(self.w.c['profile'])['packages'])
            require(set(approved)<=set(self.candidates),'Review the installed packages again.')
            self.w.extras=approved
        self.backup()
        if self.status.get('issue'):
            self.w.selection,self.w.extras=selection,extras
            raise Problem('The new preferences could not be saved. Your previous backup is unchanged.')
        self.status.update(selection=self.w.selection,extras=self.w.extras)
        return {}

    def dispatch(self,q):
        action=q['action']
        if action=='defaults':
            return defaults()
        if action=='connect':
            return self.connect(q)
        if action=='disconnect':
            self.finish()
            return {}
        require(self.c and time.time()<self.end,'Connect to an active reservation first.')
        if action in ('new','resume','restore'):
            return self.activate(q)
        if action=='check':
            result=probe(self.c)
            require('python' in result,'Host identity changed or is unknown. End this session and verify the host with your school.')
            self.status.update(result,state='connected')
            if self.timer:
                self.backup()
            return {}
        require(self.w and self.w.history_key==q.get('project'),'Select the active project.')
        if action in ('packages','setPackages','sizes','setScope','gpuTest'):
            return self.preferences(q)
        if action=='save':
            self.backup()
        elif action=='prepare':
            self.prepare()
        elif action=='lab':
            self.guard()
            require(time.time()<self.end,'Reservation ended.')
            require(self.w.c['profile']!='python','JupyterLab is not included in Python starter.')
            require(self.ready,'Prepare the environment first.')
            try:
                return dict(browser=self.tunnel.launch(ssh(self.c),self.w.name,self.end))
            except LabError as error:
                raise Problem(LAB_PROBLEMS[error.kind])
            except Exception:
                raise Problem(LAB_PROBLEMS['exited'])
        elif action=='course':
            self.guard()
            cmd=shlex.join(['python3','-c',Path(transfer.__file__).read_text()+
                '\nprint(json.dumps([p.name for p in outside_project(Path.home())]))'])
            p=run(self.c,cmd,output=True)
            require(not p.returncode,'Cannot list course files. Check your connection.')
            return dict(names=[n for n in json.loads(p.stdout) if transfer.course_file(n)])
        elif action=='example':
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'Signal-lab.ipynb'
                path.write_bytes(json.dumps(environments.lesson(self.w.c['profile']),indent=1).encode())
                return self.upload(path)
        elif action=='upload':
            return self.upload(Path(q['source']))
        elif action=='import':
            require(time.time()<self.end and transfer.course_file(q['file']),'Choose a Python file or notebook.')
            try:
                self.w.import_files([q['file']])
            except (OSError,ValueError):
                raise Problem('Copy failed. Check the connection and choose a file that is not already in the project.')
            self.backup()
        else:
            raise Problem('Unknown action.')
        return {}

    def handle(self,q):
        if q.get('action')=='status':
            return dict(session=dict(self.status,lab=self.tunnel.running()))
        with self.lock:
            try:
                if self.c and time.time()>=self.end:
                    self.finish(True)
                result=self.dispatch(q)
            except Problem as exc:
                if self.c and q.get('action')=='check':
                    self.status.update(state='uncertain')
                result=dict(message=str(exc))
            except sp.TimeoutExpired:
                if self.c:
                    self.status.update(state='uncertain')
                result=dict(message='Operation timed out. Check VPN, reservation time and the remote environment.')
            except (ValueError,KeyError,TypeError,AttributeError,IndexError):
                result=dict(message='Check the SSH address, key path, end time, project name and selected backup.')
            except (OSError,EOFError,sp.SubprocessError):
                if self.c:
                    self.status.update(state='uncertain')
                result=dict(message='Operation interrupted. Check SSH, reservation and local disk access.')
            if self.c and time.time()>=self.end:
                self.finish(True)
                result=dict(message='Reservation timer ended. Check your last verified backup.')
            return dict(result,session=dict(self.status,lab=self.tunnel.running()))


def serve():
    core.connection=ssh
    output=os.fdopen(os.dup(1),'w')
    commands=os.fdopen(os.dup(0),'r')
    os.dup2(2,1)
    with open(os.devnull) as empty:
        os.dup2(empty.fileno(),0)
    # Keep CLI diagnostics, remote commands and credentials out of the protocol.
    sys.stdout=sys.stderr
    service=Desktop()
    threading.Thread(target=service.monitor,daemon=True).start()
    try:
        for line in commands:
            try:
                response=service.handle(json.loads(line))
            except Exception:
                response=dict(message='Unexpected operation failure. Check your last verified backup.')
            print(json.dumps(response),file=output,flush=True)
    finally:
        service.stop.set()
        with service.lock:
            service.finish()


if __name__=='__main__':
    serve()
