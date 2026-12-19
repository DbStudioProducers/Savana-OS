#!/usr/bin/env python3
"""Savana Lion - ponte entre a interface web e o sistema operacional (servidor local, só 127.0.0.1)."""
import json, mimetypes, os, re, shutil, subprocess, time, urllib.parse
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



def fs_copy(source, destination_dir):
    """Copia arquivo/pasta para um diretório sem sobrescrever itens existentes."""
    source = os.path.abspath(source)
    destination_dir = os.path.abspath(destination_dir)
    if not os.path.lexists(source) or not os.path.isdir(destination_dir):
        raise FileNotFoundError("Origem ou pasta de destino não encontrada.")
    if os.path.islink(source):
        raise ValueError("Cópia de links simbólicos não é permitida.")
    target = os.path.join(destination_dir, unique(destination_dir, os.path.basename(source.rstrip(os.sep))))
    if os.path.isdir(source):
        if os.path.commonpath([source, destination_dir]) == source:
            raise ValueError("Não é possível copiar uma pasta para dentro dela mesma.")
        shutil.copytree(source, target, symlinks=False)
    else:
        shutil.copy2(source, target, follow_symlinks=False)
    return target


def fs_move(source, destination_dir):
    """Move para uma pasta sem sobrescrever arquivos ou diretórios."""
    source = os.path.abspath(source)
    destination_dir = os.path.abspath(destination_dir)
    if not os.path.lexists(source) or not os.path.isdir(destination_dir):
        raise FileNotFoundError("Origem ou pasta de destino não encontrada.")
    if os.path.islink(source):
        raise ValueError("Movimentação de links simbólicos não é permitida.")
    if os.path.isdir(source) and os.path.commonpath([source, destination_dir]) == source:
        raise ValueError("Não é possível mover uma pasta para dentro dela mesma.")
    target = os.path.join(destination_dir, os.path.basename(source.rstrip(os.sep)))
    if os.path.lexists(target):
        raise FileExistsError("Já existe um item com esse nome no destino.")
    return shutil.move(source, target)


def fs_search(root, query, limit=200):
    """Pesquisa nomes de arquivos/pastas sem seguir links simbólicos."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise FileNotFoundError("Pasta de pesquisa não encontrada.")
    needle = query.casefold().strip()
    if not needle:
        raise ValueError("Digite algo para pesquisar.")
    limit = max(1, min(int(limit), 500))
    found = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(current, d))]
        for name in dirs + files:
            if needle in name.casefold():
                path = os.path.join(current, name)
                try:
                    st = os.lstat(path)
                    found.append({"n": name, "path": path, "d": os.path.isdir(path) and not os.path.islink(path),
                                  "s": 0 if os.path.isdir(path) else st.st_size, "m": int(st.st_mtime)})
                except OSError:
                    continue
                if len(found) >= limit:
                    return found
    return found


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

def parse_xrandr_modes(output):
    """Extrai somente modos anunciados pelo servidor X; nunca inventa resoluções."""
    displays, current = [], None
    for line in output.splitlines():
        if line and not line[0].isspace():
            m = re.match(r'^(\S+)\s+(connected|disconnected)\b(.*)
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

    # Validação antecipada para evitar iniciar a interface de instalação com um destino inseguro.
    disk_type_code, disk_type = sh(['lsblk', '-dnro', 'TYPE', '--', disk])
    if disk_type_code != 0 or disk_type.strip() != 'disk':
        return {'err': 'Selecione um disco inteiro válido; partições não podem ser destino.'}
    mount_code, mountpoints = sh(['lsblk', '-nrpo', 'MOUNTPOINT', '--', disk])
    if mount_code != 0:
        return {'err': 'Não foi possível verificar os pontos de montagem do disco.'}
    if any(line.strip() for line in mountpoints.splitlines()):
        return {'err': 'O disco possui partições montadas. Desmonte-as antes de instalar.'}

    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}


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
            if r == 'display/modes':
                return self._json(display_info())
            if r == 'display/apply':
                return self._json(display_apply(body.get('output', ''), body.get('size', ''), body.get('refresh', 0)))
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
            if r == 'fs/copy':
                return self._json({'path': fs_copy(body['from'], body['dir'])})
            if r == 'fs/move':
                return self._json({'path': fs_move(body['from'], body['dir'])})
            if r == 'fs/search':
                return self._json({'items': fs_search(q['path'], q.get('q', ''), q.get('limit', 200))})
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
                if current:
                    displays.append(current)
                current = {'name': m.group(1), 'connected': m.group(2) == 'connected',
                           'primary': bool(re.search(r'\bprimary\b', m.group(3))),
                           'current': None, 'modes': []}
            else:
                current = None
            continue
        if not current or not current['connected']:
            continue
        m = re.match(r'^\s+(\d{3,5}x\d{3,5})\s+(.+)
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

    # Validação antecipada para evitar iniciar a interface de instalação com um destino inseguro.
    disk_type_code, disk_type = sh(['lsblk', '-dnro', 'TYPE', '--', disk])
    if disk_type_code != 0 or disk_type.strip() != 'disk':
        return {'err': 'Selecione um disco inteiro válido; partições não podem ser destino.'}
    mount_code, mountpoints = sh(['lsblk', '-nrpo', 'MOUNTPOINT', '--', disk])
    if mount_code != 0:
        return {'err': 'Não foi possível verificar os pontos de montagem do disco.'}
    if any(line.strip() for line in mountpoints.splitlines()):
        return {'err': 'O disco possui partições montadas. Desmonte-as antes de instalar.'}

    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}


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
            if r == 'fs/copy':
                return self._json({'path': fs_copy(body['from'], body['dir'])})
            if r == 'fs/move':
                return self._json({'path': fs_move(body['from'], body['dir'])})
            if r == 'fs/search':
                return self._json({'items': fs_search(q['path'], q.get('q', ''), q.get('limit', 200))})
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
        if not m:
            continue
        for token in m.group(2).split():
            rate = re.match(r'^(\d+(?:\.\d+)?)([*+]*)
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

    # Validação antecipada para evitar iniciar a interface de instalação com um destino inseguro.
    disk_type_code, disk_type = sh(['lsblk', '-dnro', 'TYPE', '--', disk])
    if disk_type_code != 0 or disk_type.strip() != 'disk':
        return {'err': 'Selecione um disco inteiro válido; partições não podem ser destino.'}
    mount_code, mountpoints = sh(['lsblk', '-nrpo', 'MOUNTPOINT', '--', disk])
    if mount_code != 0:
        return {'err': 'Não foi possível verificar os pontos de montagem do disco.'}
    if any(line.strip() for line in mountpoints.splitlines()):
        return {'err': 'O disco possui partições montadas. Desmonte-as antes de instalar.'}

    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}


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
            if r == 'fs/copy':
                return self._json({'path': fs_copy(body['from'], body['dir'])})
            if r == 'fs/move':
                return self._json({'path': fs_move(body['from'], body['dir'])})
            if r == 'fs/search':
                return self._json({'items': fs_search(q['path'], q.get('q', ''), q.get('limit', 200))})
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
, token)
            if not rate:
                continue
            mode = {'size': m.group(1), 'refresh': round(float(rate.group(1)), 3)}
            if mode not in current['modes']:
                current['modes'].append(mode)
            if '*' in rate.group(2):
                current['current'] = mode
    if current:
        displays.append(current)
    return [d for d in displays if d['connected']]


def parse_wlr_modes(output):
    """Extrai modos do wlr-randr (Wayland/wlroots), preservando o modo atual."""
    displays, current, in_modes = [], None, False
    for line in output.splitlines():
        header = re.match(r"^Output\s+(\S+)(?:\s+.*)?$", line)
        if header:
            if current and current['connected']:
                displays.append(current)
            current = {'name': header.group(1), 'connected': False, 'primary': False,
                       'current': None, 'modes': []}
            in_modes = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith('Enabled:'):
            current['connected'] = stripped.split(':', 1)[1].strip().lower() == 'yes'
        elif stripped == 'Modes:':
            in_modes = True
        elif in_modes:
            m = re.match(r'^(\d{3,5}x\d{3,5})\s+px,\s+(\d+(?:\.\d+)?)\s+Hz(.*)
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

    # Validação antecipada para evitar iniciar a interface de instalação com um destino inseguro.
    disk_type_code, disk_type = sh(['lsblk', '-dnro', 'TYPE', '--', disk])
    if disk_type_code != 0 or disk_type.strip() != 'disk':
        return {'err': 'Selecione um disco inteiro válido; partições não podem ser destino.'}
    mount_code, mountpoints = sh(['lsblk', '-nrpo', 'MOUNTPOINT', '--', disk])
    if mount_code != 0:
        return {'err': 'Não foi possível verificar os pontos de montagem do disco.'}
    if any(line.strip() for line in mountpoints.splitlines()):
        return {'err': 'O disco possui partições montadas. Desmonte-as antes de instalar.'}

    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}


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
            if r == 'fs/copy':
                return self._json({'path': fs_copy(body['from'], body['dir'])})
            if r == 'fs/move':
                return self._json({'path': fs_move(body['from'], body['dir'])})
            if r == 'fs/search':
                return self._json({'items': fs_search(q['path'], q.get('q', ''), q.get('limit', 200))})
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
, stripped)
            if m:
                mode = {'size': m.group(1), 'refresh': round(float(m.group(2)), 3)}
                if mode not in current['modes']:
                    current['modes'].append(mode)
                if 'current' in m.group(3):
                    current['current'] = mode
            elif stripped and not line.startswith(' ' * 4):
                in_modes = False
    if current and current['connected']:
        displays.append(current)
    return displays


def display_info():
    """Seleciona o backend correspondente à sessão ativa sem alterar a configuração."""
    session = os.environ.get('XDG_SESSION_TYPE', '').lower()
    if session == 'wayland' or (os.environ.get('WAYLAND_DISPLAY') and not os.environ.get('DISPLAY')):
        if not shutil.which('wlr-randr'):
            return {'supported': False, 'backend': 'wayland',
                    'err': 'O utilitário wlr-randr não está instalado.'}
        code, out = sh(['wlr-randr'])
        if code != 0:
            return {'supported': False, 'backend': 'wayland', 'err': out.strip() or 'Falha ao consultar monitores.'}
        displays = parse_wlr_modes(out)
        backend = 'wlr-randr'
    elif os.environ.get('DISPLAY') and shutil.which('xrandr'):
        code, out = sh(['xrandr', '--query'])
        if code != 0:
            return {'supported': False, 'backend': 'xrandr', 'err': out.strip() or 'Falha ao consultar monitores.'}
        displays = parse_xrandr_modes(out)
        backend = 'xrandr'
    else:
        return {'supported': False, 'backend': 'none',
                'err': 'Não foi possível identificar um gerenciador de vídeo compatível nesta sessão.'}
    return {'supported': bool(displays), 'backend': backend, 'outputs': displays,
            'err': None if displays else 'Nenhum monitor conectado com modos disponíveis.'}


def display_apply(output, size, refresh):
    """Aplica apenas um modo anunciado e tenta restaurar o anterior se a aplicação falhar."""
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', str(output)):
        return {'ok': False, 'err': 'Identificador de monitor inválido.'}
    if not re.fullmatch(r'\d{3,5}x\d{3,5}', str(size)):
        return {'ok': False, 'err': 'Resolução inválida.'}
    try:
        rate = round(float(refresh), 3)
    except (TypeError, ValueError):
        return {'ok': False, 'err': 'Frequência inválida.'}
    if rate <= 0 or rate > 1000:
        return {'ok': False, 'err': 'Frequência fora do intervalo permitido.'}
    info = display_info()
    if not info.get('supported'):
        return {'ok': False, 'err': info.get('err', 'Configuração de tela indisponível.')}
    display = next((d for d in info['outputs'] if d['name'] == output), None)
    selected = {'size': size, 'refresh': rate}
    if not display or selected not in display['modes']:
        return {'ok': False, 'err': 'O modo solicitado não é suportado por este monitor.'}
    previous = display.get('current')
    if previous == selected:
        return {'ok': True, 'unchanged': True, 'display': info}
    if info['backend'] == 'wlr-randr':
        mode_arg = '%s@%sHz' % (size, ('%.3f' % rate).rstrip('0').rstrip('.'))
        argv = ['wlr-randr', '--output', output, '--mode', mode_arg]
    else:
        argv = ['xrandr', '--output', output, '--mode', size, '--rate', str(rate)]
    code, out = sh(argv, timeout=15)
    after = display_info()
    updated = next((d for d in after.get('outputs', []) if d['name'] == output), None)
    if code == 0 and updated and updated.get('current') == selected:
        return {'ok': True, 'display': after}
    rollback = 'não necessário'
    if previous:
        if info['backend'] == 'wlr-randr':
            old_arg = '%s@%sHz' % (previous['size'], ('%.3f' % previous['refresh']).rstrip('0').rstrip('.'))
            restore_argv = ['wlr-randr', '--output', output, '--mode', old_arg]
        else:
            restore_argv = ['xrandr', '--output', output, '--mode', previous['size'],
                            '--rate', str(previous['refresh'])]
        restore_code, _ = sh(restore_argv, timeout=15)
        rollback = 'restaurado' if restore_code == 0 else 'falhou; verifique a configuração do monitor'
    return {'ok': False, 'err': (out.strip() or 'O modo não foi confirmado pelo sistema.'),
            'rollback': rollback, 'display': after}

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

    # Validação antecipada para evitar iniciar a interface de instalação com um destino inseguro.
    disk_type_code, disk_type = sh(['lsblk', '-dnro', 'TYPE', '--', disk])
    if disk_type_code != 0 or disk_type.strip() != 'disk':
        return {'err': 'Selecione um disco inteiro válido; partições não podem ser destino.'}
    mount_code, mountpoints = sh(['lsblk', '-nrpo', 'MOUNTPOINT', '--', disk])
    if mount_code != 0:
        return {'err': 'Não foi possível verificar os pontos de montagem do disco.'}
    if any(line.strip() for line in mountpoints.splitlines()):
        return {'err': 'O disco possui partições montadas. Desmonte-as antes de instalar.'}

    open(LOG, 'w').close()
    env = dict(ENV, SAVANA_PASS=d['password'])
    subprocess.Popen(['sudo', '-n', '-E', '/usr/local/sbin/savana-install', '--disk', disk, '--user', user, '--host', host],
                     env=env, stdin=subprocess.DEVNULL, stdout=open(LOG, 'a'), stderr=subprocess.STDOUT, start_new_session=True)
    return {'ok': True}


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
            if r == 'fs/copy':
                return self._json({'path': fs_copy(body['from'], body['dir'])})
            if r == 'fs/move':
                return self._json({'path': fs_move(body['from'], body['dir'])})
            if r == 'fs/search':
                return self._json({'items': fs_search(q['path'], q.get('q', ''), q.get('limit', 200))})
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
