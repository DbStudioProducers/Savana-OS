#!/usr/bin/env python3
"""Savana Lion - ponte entre a interface web e o sistema operacional (servidor local, só 127.0.0.1)."""
import base64, json, mimetypes, os, re, shutil, subprocess, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser('~')
USER = os.environ.get('USER') or os.path.basename(HOME)
TRASH = os.path.join(HOME, '.local/share/Trash')
_KEEP = ('PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR',
         'XDG_SESSION_TYPE', 'DBUS_SESSION_BUS_ADDRESS', 'XKB_DEFAULT_LAYOUT', 'XKB_DEFAULT_MODEL')
# ambiente limpo para programas e comandos (variáveis de renderização da interface atrapalham o Wine)
ENV = {k: v for k, v in os.environ.items() if k in _KEEP or k.startswith('LC_')}
ENV.update(LANG='pt_BR.UTF-8', WINEDEBUG='-all', TERM='xterm', PATH=os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'))
LOG = '/tmp/savana-install.log'
TOKEN = ''


def sh(argv, timeout=30, **kw):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, errors='replace', env=ENV, **kw)
        return p.returncode, (p.stdout or '') + (p.stderr or '')
    except Exception as e:  # noqa
        return 1, str(e)


# ---------- arquivos ----------
def fs_list(path, hidden=False):
    items = []
    with os.scandir(path) as it:
        for e in it:
            if not hidden and e.name.startswith('.'):
                continue
            try:
                st = e.stat(follow_symlinks=True)
                d = e.is_dir(follow_symlinks=True)
            except OSError:
                continue
            items.append({'n': e.name, 'd': d, 's': 0 if d else st.st_size, 'm': int(st.st_mtime)})
    items.sort(key=lambda x: (not x['d'], x['n'].lower()))
    return {'path': path, 'items': items}


def unique(dirpath, name):
    base, i, n = name, 1, name
    while os.path.exists(os.path.join(dirpath, n)):
        i += 1
        n = '%s %d' % (base, i)
    return n


def trash(path):
    os.makedirs(TRASH + '/files', exist_ok=True)
    os.makedirs(TRASH + '/info', exist_ok=True)
    name = unique(TRASH + '/files', os.path.basename(path.rstrip('/')))
    with open('%s/info/%s.trashinfo' % (TRASH, name), 'w') as f:
        f.write('[Trash Info]\nPath=%s\nDeletionDate=%s\n' % (urllib.parse.quote(path), time.strftime('%Y-%m-%dT%H:%M:%S')))
    shutil.move(path, '%s/files/%s' % (TRASH, name))


def restore(name):
    info = '%s/info/%s.trashinfo' % (TRASH, name)
    dest = os.path.join(HOME, name)
    if os.path.exists(info):
        m = re.search(r'^Path=(.*)$', open(info).read(), re.M)
        if m:
            dest = urllib.parse.unquote(m.group(1))
        os.remove(info)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest):
        dest = os.path.join(os.path.dirname(dest), unique(os.path.dirname(dest), os.path.basename(dest)))
    shutil.move('%s/files/%s' % (TRASH, name), dest)


def empty_trash():
    for d in ('files', 'info'):
        shutil.rmtree('%s/%s' % (TRASH, d), ignore_errors=True)
        os.makedirs('%s/%s' % (TRASH, d), exist_ok=True)


def delete(path):
    shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)


# ---------- comandos e programas ----------
WRAP = 'cd "$1" 2>/dev/null || cd ~; shift; eval "$1"; ec=$?; printf "\\n@@CWD@@%s\\n" "$PWD"; exit $ec'


def run(cmd, cwd, timeout=120):
    try:
        p = subprocess.run(['bash', '-c', WRAP, '_', cwd or HOME, cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL, text=True, errors='replace', timeout=timeout, env=ENV)
        out, code = p.stdout, p.returncode
    except subprocess.TimeoutExpired as e:
        out, code = (e.stdout or '') if isinstance(e.stdout, str) else '', 124
        out += '\n[tempo esgotado]\n@@CWD@@%s\n' % (cwd or HOME)
    m = re.search(r'\n@@CWD@@(.*)\n$', out)
    return {'out': out[:m.start()] if m else out, 'code': code, 'cwd': m.group(1) if m else cwd}


def wine_argv(path):
    e = path.lower().rsplit('.', 1)[-1]
    if e == 'msi':
        return ['wine', 'msiexec', '/i', path]
    if e in ('bat', 'cmd'):
        return ['wine', 'cmd', '/c', path]
    return ['wine', path]


def launch(d):
    """Inicia um programa em segundo plano; espera até 'wait' s pela saída (útil para programas de console)."""
    if d.get('wine'):
        argv, cwd = wine_argv(d['wine']), os.path.dirname(d['wine'])
    else:
        argv, cwd = ['bash', '-c', d['cmd']], d.get('cwd') or HOME
    log = '/tmp/savana-launch-%d.log' % int(time.time() * 1000)
    f = open(log, 'w')
    p = subprocess.Popen(argv, cwd=cwd, env=ENV, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    end = time.time() + float(d.get('wait', 0))
    while time.time() < end and p.poll() is None:
        time.sleep(0.2)
    f.flush()
    return {'pid': p.pid, 'running': p.poll() is None, 'code': p.poll(), 'out': open(log, errors='replace').read()[-4000:]}


# ---------- sistema ----------
def sysinfo():
    mem = {}
    for l in open('/proc/meminfo'):
        k, v = l.split(':')
        mem[k] = int(v.split()[0]) * 1024
    cpu = ''
    for l in open('/proc/cpuinfo'):
        if l.startswith('model name'):
            cpu = l.split(':', 1)[1].strip()
            break
    bat = None
    ps = '/sys/class/power_supply'
    for b in sorted(os.listdir(ps)) if os.path.isdir(ps) else []:
        if b.startswith('BAT'):
            try:
                bat = {'pct': int(open('%s/%s/capacity' % (ps, b)).read()), 'st': open('%s/%s/status' % (ps, b)).read().strip()}
            except OSError:
                pass
    return {'home': HOME, 'user': USER, 'host': os.uname().nodename, 'kernel': os.uname().release, 'cpu': cpu,
            'mem': mem.get('MemTotal', 0), 'free': mem.get('MemAvailable', 0), 'trash': TRASH + '/files',
            'display': os.environ.get('DISPLAY', ''), 'battery': bat,
            'uefi': os.path.isdir('/sys/firmware/efi'), 'net': sh(['nmcli', '-t', '-f', 'STATE', 'general'])[1].strip()}


def disks():
    code, out = sh(['lsblk', '-J', '-b', '-o', 'NAME,PATH,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINT,RM,MODEL'])
    try:
        return json.loads(out)
    except ValueError:
        return {'blockdevices': [], 'err': out}


def mount(dev):
    code, out = sh(['udisksctl', 'mount', '-b', dev])
    m = re.search(r' at (.+?)\.?$', out.strip())
    if code == 0 and m:
        return {'mp': m.group(1)}
    mp = '/media/%s/%s' % (USER, os.path.basename(dev))
    sh(['sudo', '-n', 'mkdir', '-p', mp])
    for opts in (['-o', 'uid=1000,gid=1000'], []):
        code, out = sh(['sudo', '-n', 'mount'] + opts + [dev, mp])
        if code == 0:
            return {'mp': mp}
    return {'err': out.strip() or 'falha ao montar'}


def install_status():
    lines = open(LOG, errors='replace').read().splitlines()[-60:] if os.path.exists(LOG) else []
    step, state = '', 'idle'
    for l in lines:
        if l.startswith('@@STEP'):
            step = l[7:]
        if l.startswith('@@DONE'):
            state = 'done'
        if l.startswith('@@FAIL'):
            state = 'fail'
    if state == 'idle' and lines:
        state = 'running'
    return {'state': state, 'step': step, 'lines': [l for l in lines if not l.startswith('@@')][-12:]}


def install_start(d):
    disk, user, host = d.get('disk', ''), d.get('user', ''), d.get('host', '')
    if not re.fullmatch(r'/dev/[a-zA-Z0-9]+', disk) or not re.fullmatch(r'[a-z_][a-z0-9_-]{0,30}', user) \
            or not re.fullmatch(r'[a-zA-Z0-9-]{1,30}', host) or len(d.get('password', '')) < 1:
        return {'err': 'dados inválidos'}
    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}



# ---------- painel de controle ----------
SETTINGS_FILE = os.path.join(HOME, '.config/savana/settings.json')
WALLPAPER_DIR = os.path.join(HOME, '.local/share/savana')


def read_settings():
    try:
        d = json.load(open(SETTINGS_FILE, encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def update_settings(d):
    current = read_settings()
    if 'font' in d:
        allowed = ('Inter', 'Noto Sans', 'DejaVu Sans', 'Liberation Sans', 'system-ui')
        if d['font'] not in allowed:
            return {'err': 'fonte não permitida'}
        current['font'] = d['font']
    if 'wallpaper_data' in d:
        data = d.get('wallpaper_data')
        if not data:
            old = current.pop('wallpaper', '')
            if old and os.path.isfile(old):
                os.remove(old)
        else:
            mime = d.get('mime', '')
            ext = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp'}.get(mime)
            if not ext or len(data) > 11_200_000:
                return {'err': 'imagem inválida ou maior que 8 MB'}
            raw = base64.b64decode(data, validate=True)
            if not raw.startswith((b'\\x89PNG\\r\\n\\x1a\\n', b'\\xff\\xd8\\xff', b'RIFF')) :
                return {'err': 'conteúdo de imagem inválido'}
            os.makedirs(WALLPAPER_DIR, exist_ok=True)
            path = os.path.join(WALLPAPER_DIR, 'wallpaper' + ext)
            with open(path, 'wb') as out:
                out.write(raw)
            current['wallpaper'] = path
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    tmp = SETTINGS_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as out:
        json.dump(current, out, ensure_ascii=False)
    os.replace(tmp, SETTINGS_FILE)
    return {'ok': True, **current}


def display_info():
    code, out = sh(['wlr-randr'])
    outputs, current = [], None
    for line in out.splitlines():
        if line and not line[0].isspace() and not line.startswith(('Output', '')) and re.match(r'^[A-Za-z0-9_.-]+(?:\\s|$)', line):
            name = line.split()[0]
            current = {'name': name, 'modes': []}
            outputs.append(current)
        elif current:
            m = re.match(r'^\\s+(\\d{3,5}x\\d{3,5})\\s+px,\\s*([0-9.]+)\\s*Hz(.*)
class H(BaseHTTPRequestHandler):
    server_version = 'SavanaBridge'

    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'X-Savana-Token, Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')

    def _json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _route(self, body):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if self.headers.get('X-Savana-Token') != TOKEN and q.get('t') != TOKEN:
            return self._json({'err': 'não autorizado'}, 401)
        r = u.path[5:] if u.path.startswith('/api/') else u.path
        try:
            if r == 'ping':
                return self._json({'ok': True})
            if r == 'sys':
                return self._json(sysinfo())
            if r == 'fs/list':
                return self._json(fs_list(q['path'], q.get('hidden') == '1'))
            if r == 'fs/read':
                with open(q['path'], 'rb') as f:
                    return self._json({'text': f.read(2_000_000).decode('utf-8', 'replace')})
            if r == 'fs/raw':
                ct = mimetypes.guess_type(q['path'])[0] or 'application/octet-stream'
                with open(q['path'], 'rb') as f:
                    data = f.read()
                self.send_response(200)
                self.send_header('Content-Type', ct)
                self.send_header('Content-Length', str(len(data)))
                self._cors()
                self.end_headers()
                return self.wfile.write(data)
            if r == 'fs/write':
                with open(body['path'], 'w', encoding='utf-8') as f:
                    f.write(body.get('text', ''))
                return self._json({'ok': True})
            if r == 'fs/mkdir':
                p = os.path.join(body['dir'], unique(body['dir'], body['name']))
                os.makedirs(p)
                return self._json({'path': p})
            if r == 'fs/touch':
                p = os.path.join(body['dir'], unique(body['dir'], body['name']))
                open(p, 'a').close()
                return self._json({'path': p})
            if r == 'fs/rename':
                if os.path.exists(body['to']):
                    return self._json({'err': 'já existe um item com esse nome'})
                shutil.move(body['from'], body['to'])
                return self._json({'ok': True})
            if r == 'fs/trash':
                trash(body['path'])
                return self._json({'ok': True})
            if r == 'fs/restore':
                restore(body['name'])
                return self._json({'ok': True})
            if r == 'fs/empty':
                empty_trash()
                return self._json({'ok': True})
            if r == 'fs/delete':
                delete(body['path'])
                return self._json({'ok': True})
            if r == 'exec':
                return self._json(run(body['cmd'], body.get('cwd'), body.get('timeout', 120)))
            if r == 'launch':
                return self._json(launch(body))
            if r == 'disks':
                return self._json(disks())
            if r == 'mount':
                return self._json(mount(body['dev']))
            if r == 'net/wifi':
                return self._json({'out': sh(['nmcli', 'radio', 'wifi', 'on' if body.get('on') else 'off'])[1]})
            if r == 'net/list':
                return self._json({'out': sh(['nmcli', '-t', '-f', 'ACTIVE,SSID,SIGNAL,SECURITY', 'dev', 'wifi', 'list'])[1]})
            if r == 'net/connect':
                return self._json({'out': sh(['nmcli', 'dev', 'wifi', 'connect', body['ssid'], 'password', body.get('password', '')], 60)[1]})
            if r == 'power':
                a = 'reboot' if body.get('a') == 'reboot' else 'poweroff'
                subprocess.Popen(['sudo', '-n', 'systemctl', a])
                return self._json({'ok': True})
            if r == 'install/start':
                return self._json(install_start(body))
            if r == 'install/status':
                return self._json(install_status())
            return self._json({'err': 'rota desconhecida: ' + r}, 404)
        except Exception as e:  # noqa
            return self._json({'err': '%s: %s' % (type(e).__name__, e)})

    def do_GET(self):
        self._route({})

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            body = {}
        self._route(body)


def make_server(token, port=0):
    global TOKEN
    TOKEN = token
    return ThreadingHTTPServer(('127.0.0.1', port), H)


if __name__ == '__main__':
    import secrets, sys
    tok = secrets.token_hex(8)
    srv = make_server(tok, int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print('porta', srv.server_address[1], 'token', tok, flush=True)
    srv.serve_forever()
, line)
            if m:
                mode, hz, tail = m.groups()
                current['modes'].append({'mode': '%s@%sHz' % (mode, hz.rstrip('0').rstrip('.') if '.' in hz else hz),
                                         'label': '%s · %s Hz%s' % (mode.replace('x', ' × '), hz, ' (atual)' if 'current' in tail else '')})
    return {'outputs': outputs, 'message': out[-1200:] if code else ''}


def package_list():
    fmt = '${binary:Package}\\t${Version}\\t${db:Status-Status}\\t${binary:Summary}\\n'
    code, out = sh(['dpkg-query', '-W', '-f=' + fmt], 60)
    packages = []
    for line in out.splitlines():
        parts = line.split('\\t', 3)
        if len(parts) == 4 and parts[2] == 'installed':
            packages.append({'name': parts[0], 'version': parts[1], 'description': parts[3]})
    packages.sort(key=lambda x: x['name'].lower())
    return {'packages': packages[:1200], 'count': len(packages), 'error': '' if code == 0 else out[-500:]}


def package_remove(name):
    if not re.fullmatch(r'[a-z0-9][a-z0-9+.-]{0,120}', name):
        return {'err': 'nome de pacote inválido'}
    protected = ('base-files', 'bash', 'coreutils', 'dpkg', 'apt', 'systemd', 'linux-image-generic',
                 'grub-pc-bin', 'grub-efi-amd64-bin', 'savana-shell')
    if name in protected:
        return {'err': 'este pacote é protegido pelo sistema'}
    log = '/tmp/savana-package-remove.log'
    f = open(log, 'w')
    p = subprocess.Popen(['sudo', '-n', 'apt-get', 'remove', '--purge', '-y', name],
                         env=ENV, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True, 'pid': p.pid, 'log': log}


def device_inventory():
    _, usb = sh(['lsusb'])
    _, pci = sh(['lspci', '-nn'])
    _, storage = sh(['lsblk', '-o', 'NAME,MODEL,SIZE,TYPE,FSTYPE,MOUNTPOINTS'])
    _, network = sh(['nmcli', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device', 'status'])
    _, display = sh(['wlr-randr'])
    return {'usb': usb.strip(), 'pci': pci.strip(), 'storage': storage.strip(),
            'network': network.strip(), 'display': display.strip()}


# ---------- servidor ----------
class H(BaseHTTPRequestHandler):
    server_version = 'SavanaBridge'

    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'X-Savana-Token, Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')

    def _json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _route(self, body):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if self.headers.get('X-Savana-Token') != TOKEN and q.get('t') != TOKEN:
            return self._json({'err': 'não autorizado'}, 401)
        r = u.path[5:] if u.path.startswith('/api/') else u.path
        try:
            if r == 'ping':
                return self._json({'ok': True})
            if r == 'sys':
                return self._json(sysinfo())
            if r == 'fs/list':
                return self._json(fs_list(q['path'], q.get('hidden') == '1'))
            if r == 'fs/read':
                with open(q['path'], 'rb') as f:
                    return self._json({'text': f.read(2_000_000).decode('utf-8', 'replace')})
            if r == 'fs/raw':
                ct = mimetypes.guess_type(q['path'])[0] or 'application/octet-stream'
                with open(q['path'], 'rb') as f:
                    data = f.read()
                self.send_response(200)
                self.send_header('Content-Type', ct)
                self.send_header('Content-Length', str(len(data)))
                self._cors()
                self.end_headers()
                return self.wfile.write(data)
            if r == 'fs/write':
                with open(body['path'], 'w', encoding='utf-8') as f:
                    f.write(body.get('text', ''))
                return self._json({'ok': True})
            if r == 'fs/mkdir':
                p = os.path.join(body['dir'], unique(body['dir'], body['name']))
                os.makedirs(p)
                return self._json({'path': p})
            if r == 'fs/touch':
                p = os.path.join(body['dir'], unique(body['dir'], body['name']))
                open(p, 'a').close()
                return self._json({'path': p})
            if r == 'fs/rename':
                if os.path.exists(body['to']):
                    return self._json({'err': 'já existe um item com esse nome'})
                shutil.move(body['from'], body['to'])
                return self._json({'ok': True})
            if r == 'fs/trash':
                trash(body['path'])
                return self._json({'ok': True})
            if r == 'fs/restore':
                restore(body['name'])
                return self._json({'ok': True})
            if r == 'fs/empty':
                empty_trash()
                return self._json({'ok': True})
            if r == 'fs/delete':
                delete(body['path'])
                return self._json({'ok': True})
            if r == 'exec':
                return self._json(run(body['cmd'], body.get('cwd'), body.get('timeout', 120)))
            if r == 'launch':
                return self._json(launch(body))
            if r == 'disks':
                return self._json(disks())
            if r == 'mount':
                return self._json(mount(body['dev']))
            if r == 'net/wifi':
                return self._json({'out': sh(['nmcli', 'radio', 'wifi', 'on' if body.get('on') else 'off'])[1]})
            if r == 'net/list':
                return self._json({'out': sh(['nmcli', '-t', '-f', 'ACTIVE,SSID,SIGNAL,SECURITY', 'dev', 'wifi', 'list'])[1]})
            if r == 'net/connect':
                return self._json({'out': sh(['nmcli', 'dev', 'wifi', 'connect', body['ssid'], 'password', body.get('password', '')], 60)[1]})
            if r == 'power':
                a = 'reboot' if body.get('a') == 'reboot' else 'poweroff'
                subprocess.Popen(['sudo', '-n', 'systemctl', a])
                return self._json({'ok': True})
            if r == 'install/start':
                return self._json(install_start(body))
            if r == 'install/status':
                return self._json(install_status())
            return self._json({'err': 'rota desconhecida: ' + r}, 404)
        except Exception as e:  # noqa
            return self._json({'err': '%s: %s' % (type(e).__name__, e)})

    def do_GET(self):
        self._route({})

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            body = {}
        self._route(body)


def make_server(token, port=0):
    global TOKEN
    TOKEN = token
    return ThreadingHTTPServer(('127.0.0.1', port), H)


if __name__ == '__main__':
    import secrets, sys
    tok = secrets.token_hex(8)
    srv = make_server(tok, int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print('porta', srv.server_address[1], 'token', tok, flush=True)
    srv.serve_forever()
