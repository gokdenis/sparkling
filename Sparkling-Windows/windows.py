"""Sparkling Windows shell. The same index, reader and session worker as macOS."""
import ctypes
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading

ROOT = Path(__file__).resolve().parent
CORE = ROOT / 'core'
sys.path.insert(0, str(CORE if CORE.is_dir() else ROOT.parent / 'Sparkling-Mac'))
import desktop
import reader

ACTIONS = frozenset('defaults connect status new restore resume check save course import upload example lab '
                    'prepare disconnect packages setPackages sizes setScope gpuTest'.split())


def page(token):
    html = (ROOT / 'index.html').read_text(encoding='utf8')
    # Only the bundled document gets the random capability. No localhost server.
    init = """
    const windowsCall=(channel,fields)=>window.pywebview.api.dispatch('%s',channel,fields)
    const windowsReader={postMessage:async fields=>JSON.stringify(await windowsCall('reader',fields))}
    """ % token
    return (html.replace("script-src 'unsafe-inline'", "script-src 'unsafe-inline' 'unsafe-eval'")
            .replace('<script>', '<script>'+init, 1)
            .replace('window.webkit?.messageHandlers?.historyReader', 'windowsReader')
            .replace('window.webkit.messageHandlers.sessionBridge.postMessage(', "windowsCall('session',")
            .replace('\nrefresh()\n</script>', "\nwindow.addEventListener('pywebviewready',()=>refresh(),{once:true})\n</script>")
            .replace('Sparkling.app','Sparkling').replace('Finder','File Explorer')
            .replace('this Mac','this PC').replace('your Mac','your PC').replace('to Mac','to PC'))


# DWM window attributes (dwmapi.h). Windows 10 1809+ and Windows 11.
DARK_MODE_OLD, DARK_MODE, CORNERS, BACKDROP = 19, 20, 33, 38
ROUND, MICA = 2, 2


def backdrop(hwnd, dwm):
    """Match the dark interface: a dark title bar, rounded corners and Mica on
    Windows 11. Each call may fail on older Windows; the window still opens."""
    applied = []
    def put(attribute, value):
        data = ctypes.c_int(value)
        if dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data)) == 0:
            applied.append(attribute)
            return True
        return False
    # Builds before Windows 10 20H1 used 19 for the dark title bar.
    put(DARK_MODE, 1) or put(DARK_MODE_OLD, 1)
    put(CORNERS, ROUND)
    put(BACKDROP, MICA)
    return applied


def ask(text, flags):
    return ctypes.windll.user32.MessageBoxW(None, text, 'Sparkling', flags)


BUSY = ('Sparkling is still working: a backup, restore or setup is running. '
        'Wait until it finishes, then close the window. Closing now could leave '
        'the newest changes without a verified backup.')


class Bridge:
    def __init__(self, choose, reveal, browse):
        self.choose, self.reveal, self.browse = choose, reveal, browse
        self.service = desktop.Desktop()
        self.token = secrets.token_hex(32)
        self.key = ''
        # Long session work holds this lock. Status and local history never wait
        # for it, as on macOS, so the window keeps answering during a backup.
        self.lock = threading.Lock()
        self.library = threading.Lock()
        self.stopping = False

    def dispatch(self, token, channel, fields):
        if (not isinstance(token,str) or not token.isascii() or not hmac.compare_digest(token,self.token)
                or not isinstance(fields,dict) or not all(isinstance(v,str) for v in fields.values())
                or len(json.dumps(fields))>32768 or 'source' in fields or 'destination' in fields):
            return {'message':'Request blocked.'}
        if self.stopping:
            return {'busy':True}
        if channel=='session' and fields.get('action')=='status':
            # Reads a snapshot of the status only. Never blocked by a long operation.
            return self.service.handle({'action':'status'})
        lock = self.library if channel=='reader' else self.lock
        if not lock.acquire(blocking=False):
            return {'busy':True}
        try:
            if self.stopping:
                return {'busy':True}
            return self.execute(channel, fields.copy())
        except Exception:
            # Do not expose paths, credentials, subprocess output or Python tracebacks.
            return {'error':'runtime','message':'Could not complete the request. Check local access and retry.'}
        finally:
            lock.release()

    def execute(self, channel, request):
        action = request.get('action')
        if channel=='reader':
            if action=='reveal' and 'library' not in request:
                directory,_ = reader.verified(desktop.core.STATE,request)
                self.reveal(directory/'files')
                return {}
            if action=='export':
                path = self.choose('folder')
                if not path:
                    return {'cancelled':True}
                request['destination']=path
            reply = reader.handle(request)
            if action=='export' and 'folder' in reply:
                self.reveal(Path(path)/reply['folder'])
            return reply
        if channel!='session':
            return {'message':'Unknown channel.'}
        if action=='chooseKey':
            self.key = self.choose('key') or ''
            return {'selected':bool(self.key)}
        if action not in ACTIONS:
            return {'message':'Unsupported action.'}
        if action=='upload':
            if not self.service.w:
                return {'message':'Open a project first.'}
            path=self.choose('course')
            if not path:
                return {'cancelled':True}
            request['source']=path
        if action=='connect':
            key=request.get('key','')
            if key=='picked' and not self.key:
                return {'message':'Select a key file first.'}
            request['key']=self.key if key=='picked' else 'saved' if key=='saved' else ''
        reply=self.service.handle(request)
        browser=reply.pop('browser',None)
        if browser:
            port,token=browser['port'],browser['token']
            if type(port) is int and 1<=port<=65535 and re.fullmatch('[a-f0-9]{64}',token):
                self.browse(f'http://127.0.0.1:{port}/lab?token={token}')
        return reply

    def closing(self):
        if not self.lock.acquire(False):
            # Explain instead of ignoring the close button.
            ask(BUSY, 0x40)
            return False
        try:
            if self.service.c and ask('Closing stops backups and JupyterLab. Save and back up first. Close now?',
                                      0x134) != 6:
                return False
            self.stopping=True
            return True
        finally:
            self.lock.release()

    def monitor(self):
        # Execution state is per thread. Keep one stable thread for the sleep assertion.
        power=ctypes.windll.kernel32.SetThreadExecutionState
        try:
            while not self.service.stop.wait(2):
                power(0x80000001 if self.service.c else 0x80000000)
        finally:
            power(0x80000000)


def main():
    if not (Path(os.environ['SystemRoot'])/'System32/OpenSSH/ssh.exe').exists():
        ask('The offline sample works without SSH. For a live session, install OpenSSH Client '
            'in Windows Settings > Optional features, or contact school IT.', 48)
    import webview
    from webview.platforms import winforms
    if winforms.renderer != 'edgechromium':
        raise RuntimeError('Edge WebView2 Runtime is required')
    def choose(kind):
        folder=kind=='folder'
        paths=window.create_file_dialog(webview.FileDialog.FOLDER if folder else webview.FileDialog.OPEN,
            directory=str(Path.home()/'.ssh' if kind=='key' else Path.home()),
            file_types=('Course files (*.ipynb;*.py)',) if kind=='course' else ())
        if not paths:
            return None
        return paths if isinstance(paths,str) else paths[0]

    desktop.core.connection=desktop.ssh
    bridge=Bridge(choose,os.startfile,os.startfile)
    window=webview.create_window('Sparkling',html=page(bridge.token),width=1180,height=820,
                                 min_size=(840,600),background_color='#18191b')
    window.expose(bridge.dispatch)
    window.events.closing += bridge.closing
    def shown():
        try:
            backdrop(window.native.Handle.ToInt64(), ctypes.windll.dwmapi)
        except Exception:
            pass  # Visual only. Never block the app over window styling.
    window.events.shown += shown
    power=threading.Thread(target=bridge.monitor,daemon=True)
    power.start()
    threading.Thread(target=bridge.service.monitor,daemon=True).start()
    try:
        webview.start(gui='edgechromium',private_mode=True)
    finally:
        bridge.service.stop.set()
        with bridge.service.lock:
            bridge.service.finish()
        power.join(3)


if __name__=='__main__':
    if os.name!='nt':
        raise SystemExit('Use the Windows package on a Windows PC.')
    if sys.stdout is None:
        sys.stdout=sys.stderr=open(os.devnull,'w')
    try:
        main()
    except Exception:
        ctypes.windll.user32.MessageBoxW(None,'Sparkling could not open. Check Microsoft Edge WebView2 Runtime and .NET Framework 4.8, '
            'then run the Sparkling installer again. Your backups are kept separately.', 'Sparkling',16)
        raise
