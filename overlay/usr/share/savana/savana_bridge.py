#!/usr/bin/env python3
"""Savana Lion - ponte entre a interface web e o sistema operacional (servidor local, só 127.0.0.1)."""
import json, mimetypes, os, re, shutil, subprocess, tempfile, time, urllib.parse, uuid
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
    # The trash item identifier is a single filename, never a path. Without this
    # check a crafted API request could escape Trash through ../ components.
    if not isinstance(name, str) or not name or name in ('.', '..') or name != os.path.basename(name) \
            or '/' in name or '\\' in name or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise ValueError('Identificador de item da lixeira inválido.')
    files_root = os.path.realpath(os.path.join(TRASH, 'files'))
    info_root = os.path.realpath(os.path.join(TRASH, 'info'))
    source = os.path.join(files_root, name)
    info = os.path.join(info_root, name + '.trashinfo')
    if os.path.commonpath([files_root, os.path.abspath(source)]) != files_root \
            or os.path.commonpath([info_root, os.path.abspath(info)]) != info_root:
        raise ValueError('Item da lixeira fora da pasta permitida.')
    if not os.path.lexists(source):
        raise FileNotFoundError('Item não encontrado na lixeira.')
    dest = os.path.join(HOME, name)
    if os.path.isfile(info):
        with open(info, encoding='utf-8', errors='replace') as stream:
            original_path = next((line[5:] for line in stream if line.startswith('Path=')), '')
        if original_path:
            candidate = urllib.parse.unquote(original_path)
            if os.path.isabs(candidate):
                dest = candidate
        os.remove(info)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.lexists(dest):
        dest = os.path.join(os.path.dirname(dest), unique(os.path.dirname(dest), os.path.basename(dest)))
    shutil.move(source, dest)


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
import savana_display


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


def network_status():
    code, out = sh(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device', 'status'])
    devices = []
    if code == 0:
        for line in out.splitlines():
            parts = line.split(':', 3)
            if len(parts) >= 3:
                devices.append({'device': parts[0], 'type': parts[1], 'state': parts[2],
                                'connection': parts[3] if len(parts) > 3 else ''})
    _, radio = sh(['nmcli', '-t', '-f', 'WIFI', 'radio'])
    wifi_enabled = radio.strip().lower() == 'enabled'
    _, active = sh(['nmcli', '-t', '-f', 'ACTIVE,SSID', 'device', 'wifi'])
    active_ssid = next((line[4:] for line in active.splitlines() if line.startswith('yes:')), '')
    ssid = re.sub(r'\\([:\\\\])', r'\1', active_ssid)
    _, addresses = sh(['ip', '-4', '-o', 'addr', 'show'])
    ipv4 = []
    for line in addresses.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[1] != 'lo':
            ipv4.append({'interface': parts[1], 'address': parts[3]})
    _, routes = sh(['ip', 'route', 'show', 'default'])
    try:
        with open('/etc/resolv.conf', encoding='utf-8', errors='replace') as resolver:
            dns = [line.split()[1] for line in resolver if line.startswith('nameserver ') and len(line.split()) >= 2]
    except OSError:
        dns = []
    _, nm_state = sh(['nmcli', '-t', '-f', 'STATE', 'general'])
    return {'devices': devices, 'wifi_enabled': wifi_enabled, 'wifi_connected': bool(ssid),
            'ssid': ssid, 'ipv4': ipv4, 'default_route': routes.strip(), 'dns': dns,
            'nm_state': nm_state.strip()}


def wifi_networks():
    sh(['rfkill', 'unblock', 'wifi'])
    sh(['nmcli', 'radio', 'wifi', 'on'])
    code, output = sh(['nmcli', '--wait', '25', '--mode', 'multiline', '--fields',
                       'IN-USE,BSSID,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
                       '--rescan', 'yes'], timeout=35)
    networks, item = [], {}
    if code == 0:
        for line in output.splitlines() + ['']:
            if not line.strip():
                if item.get('ssid') and item['ssid'] not in ('--', '<hidden>'):
                    item['in_use'] = item.get('in_use', '').strip() == '*'
                    try:
                        item['signal'] = int(item.get('signal', '0'))
                    except ValueError:
                        item['signal'] = 0
                    networks.append(item)
                item = {}
                continue
            key, separator, value = line.partition(':')
            if not separator:
                continue
            key = key.strip().lower().replace('-', '_')
            if key in ('in_use', 'bssid', 'ssid', 'signal', 'security'):
                item[key] = value.strip()
    networks.sort(key=lambda network: network.get('signal', 0), reverse=True)
    diagnostic = output.strip() if code != 0 else ''
    if code == 0 and not networks:
        diagnostic = 'A varredura terminou, mas nenhuma rede Wi-Fi visível foi encontrada.'
    return {'networks': networks, 'out': diagnostic, 'error': code != 0}


def connect_wifi(body):
    ssid = str(body.get('ssid', ''))
    password = str(body.get('password', ''))
    security = str(body.get('security', '')).strip().upper()
    bssid = str(body.get('bssid', '')).strip()
    interface = str(body.get('interface', '')).strip()
    hidden = bool(body.get('hidden', False))
    if not ssid or not ssid.strip() or len(ssid.encode('utf-8')) > 32 or any(ord(char) < 32 or ord(char) == 127 for char in ssid):
        return {'err': 'SSID inválido'}
    if bssid and not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', bssid):
        return {'err': 'BSSID inválido'}
    if interface and not re.fullmatch(r'[A-Za-z0-9_.:-]{1,32}', interface):
        return {'err': 'Interface de rede inválida'}
    if '802.1X' in security or 'EAP' in security or 'WEP' in security:
        return {'err': 'Autenticação 802.1X/EAP e WEP ainda não é suportada; use uma rede WPA-Personal ou aberta.'}
    is_open = not security or security in ('--', 'OPEN', 'NONE')
    key_mgmt = 'sae' if 'WPA3' in security and 'WPA2' not in security else 'wpa-psk'
    if not is_open:
        password_bytes = len(password.encode('utf-8'))
        valid_psk = (8 <= password_bytes <= 63) or bool(re.fullmatch(r'[0-9A-Fa-f]{64}', password))
        if key_mgmt == 'sae':
            valid_psk = 1 <= password_bytes <= 63
        if not valid_psk or any(char in password for char in ('\x00', '\r', '\n')):
            return {'err': 'Senha inválida para a segurança desta rede.'}
    elif password:
        return {'err': 'Uma rede aberta não deve receber senha.'}

    profile = 'SavanaWiFi_' + uuid.uuid4().hex[:12]
    add = ['nmcli', 'connection', 'add', 'type', 'wifi', 'con-name', profile, 'ssid', ssid]
    if interface:
        add += ['ifname', interface]
    if bssid:
        add += ['802-11-wireless.bssid', bssid]
    if hidden:
        add += ['802-11-wireless.hidden', 'yes']
    if not is_open:
        add += ['wifi-sec.key-mgmt', key_mgmt]
        if key_mgmt == 'sae':
            add += ['wifi-sec.pmf', '2']
    code, output = sh(add, timeout=20)
    if code != 0:
        return {'err': output.strip() or 'Não foi possível criar o perfil Wi-Fi.'}

    secret_path = None
    try:
        up = ['nmcli', '--wait', '60', 'connection', 'up', 'id', profile]
        if interface:
            up += ['ifname', interface]
        if bssid:
            up += ['ap', bssid]
        if not is_open:
            descriptor, secret_path = tempfile.mkstemp(prefix='savana-wifi-', dir='/tmp')
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, 'w', encoding='utf-8') as secret_file:
                secret_file.write('802-11-wireless-security.psk:' + password + '\n')
            up += ['passwd-file', secret_path]
        code, output = sh(up, timeout=70)
        status = network_status()
        if code != 0:
            sh(['nmcli', 'connection', 'delete', 'id', profile], timeout=15)
            return {'err': output.strip() or 'A conexão não foi confirmada pelo NetworkManager.',
                    'status': status}
        return {'ok': True, 'out': output.strip(), 'connected': True, 'status': status}
    except Exception as error:
        sh(['nmcli', 'connection', 'delete', 'id', profile], timeout=15)
        return {'err': str(error)}
    finally:
        if secret_path:
            try:
                os.unlink(secret_path)
            except OSError:
                pass


def hardware_devices():
    pci_code, pci = sh(['lspci'])
    usb_code, usb = sh(['lsusb'])
    _, interfaces = sh(['ip', '-o', 'link', 'show'])
    return {
        'pci': pci.splitlines() if pci_code == 0 else [],
        'usb': usb.splitlines() if usb_code == 0 else [],
        'storage': disks(),
        'interfaces': interfaces.splitlines()
    }


def process_list():
    code, output = sh(['ps', '-eo', 'pid,ppid,comm,%cpu,%mem,stat,etime', '--sort=-%cpu'], timeout=10)
    if code != 0:
        return {'processes': [], 'err': output.strip() or 'Não foi possível consultar os processos.'}
    items = []
    for line in output.splitlines()[1:201]:
        parts = line.split(None, 6)
        if len(parts) != 7:
            continue
        try:
            items.append({'pid': int(parts[0]), 'ppid': int(parts[1]), 'name': parts[2],
                          'cpu': parts[3], 'mem': parts[4], 'state': parts[5], 'elapsed': parts[6]})
        except ValueError:
            continue
    return {'processes': items}


def terminate_process(raw_pid):
    try:
        pid = int(raw_pid)
    except (TypeError, ValueError):
        return {'err': 'PID inválido'}
    if pid <= 1 or pid in (os.getpid(), os.getppid()):
        return {'err': 'PID protegido ou inválido'}
    code, owner = sh(['ps', '-o', 'uid=', '-p', str(pid)])
    if code != 0 or not owner.strip():
        return {'err': 'Processo não encontrado'}
    if owner.strip() != str(os.getuid()):
        return {'err': 'Só é permitido encerrar processos do usuário atual'}
    _, command = sh(['ps', '-o', 'comm=', '-p', str(pid)])
    if command.strip() in {'cage', 'Xwayland', 'savana-shell', 'savana_bridge.py'}:
        return {'err': 'Processo essencial da sessão protegido'}
    try:
        os.kill(pid, 15)
        return {'ok': True, 'pid': pid}
    except ProcessLookupError:
        return {'err': 'Processo não encontrado'}
    except PermissionError:
        return {'err': 'Permissão insuficiente'}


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
            if r == 'net/status':
                return self._json(network_status())
            if r == 'devices':
                return self._json(hardware_devices())
            if r == 'processes':
                return self._json(process_list())
            if r == 'process/kill':
                return self._json(terminate_process(body.get('pid')))
            if r == 'display/modes':
                return self._json(savana_display.display_info())
            if r == 'display/apply':
                result = savana_display.display_apply(
                    body.get('output', ''), body.get('size', ''), body.get('refresh', 0)
                )
                if result.get('ok') and not savana_display.save_display_profile(
                    body.get('output', ''), body.get('size', ''), body.get('refresh', '')
                ):
                    result['warning'] = 'Resolução aplicada, mas não foi possível salvar a preferência.'
                return self._json(result)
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
                if body.get('confirm') is not True:
                    return self._json({'err': 'Confirmação explícita necessária para esvaziar a lixeira.'}, 400)
                empty_trash()
                return self._json({'ok': True})
            if r == 'fs/delete':
                if body.get('confirm') is not True:
                    return self._json({'err': 'Confirmação explícita necessária para excluir permanentemente.'}, 400)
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
                if body.get('on'):
                    sh(['rfkill', 'unblock', 'wifi'])
                code, output = sh(['nmcli', 'radio', 'wifi', 'on' if body.get('on') else 'off'])
                return self._json({'out': output, 'error': code != 0, 'status': network_status()})
            if r == 'net/list':
                return self._json(wifi_networks())
            if r == 'net/connect':
                return self._json(connect_wifi(body))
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
, stream.read(), re.M)
        if m:
            candidate = urllib.parse.unquote(m.group(1))
            if os.path.isabs(candidate):
                dest = candidate
        os.remove(info)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.lexists(dest):
        dest = os.path.join(os.path.dirname(dest), unique(os.path.dirname(dest), os.path.basename(dest)))
    shutil.move(source, dest)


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
import savana_display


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


def network_status():
    code, out = sh(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device', 'status'])
    devices = []
    if code == 0:
        for line in out.splitlines():
            parts = line.split(':', 3)
            if len(parts) >= 3:
                devices.append({'device': parts[0], 'type': parts[1], 'state': parts[2],
                                'connection': parts[3] if len(parts) > 3 else ''})
    _, radio = sh(['nmcli', '-t', '-f', 'WIFI', 'radio'])
    wifi_enabled = radio.strip().lower() == 'enabled'
    _, active = sh(['nmcli', '-t', '-f', 'ACTIVE,SSID', 'device', 'wifi'])
    active_ssid = next((line[4:] for line in active.splitlines() if line.startswith('yes:')), '')
    ssid = re.sub(r'\\([:\\\\])', r'\1', active_ssid)
    _, addresses = sh(['ip', '-4', '-o', 'addr', 'show'])
    ipv4 = []
    for line in addresses.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[1] != 'lo':
            ipv4.append({'interface': parts[1], 'address': parts[3]})
    _, routes = sh(['ip', 'route', 'show', 'default'])
    try:
        with open('/etc/resolv.conf', encoding='utf-8', errors='replace') as resolver:
            dns = [line.split()[1] for line in resolver if line.startswith('nameserver ') and len(line.split()) >= 2]
    except OSError:
        dns = []
    _, nm_state = sh(['nmcli', '-t', '-f', 'STATE', 'general'])
    return {'devices': devices, 'wifi_enabled': wifi_enabled, 'wifi_connected': bool(ssid),
            'ssid': ssid, 'ipv4': ipv4, 'default_route': routes.strip(), 'dns': dns,
            'nm_state': nm_state.strip()}


def wifi_networks():
    sh(['rfkill', 'unblock', 'wifi'])
    sh(['nmcli', 'radio', 'wifi', 'on'])
    code, output = sh(['nmcli', '--wait', '25', '--mode', 'multiline', '--fields',
                       'IN-USE,BSSID,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
                       '--rescan', 'yes'], timeout=35)
    networks, item = [], {}
    if code == 0:
        for line in output.splitlines() + ['']:
            if not line.strip():
                if item.get('ssid') and item['ssid'] not in ('--', '<hidden>'):
                    item['in_use'] = item.get('in_use', '').strip() == '*'
                    try:
                        item['signal'] = int(item.get('signal', '0'))
                    except ValueError:
                        item['signal'] = 0
                    networks.append(item)
                item = {}
                continue
            key, separator, value = line.partition(':')
            if not separator:
                continue
            key = key.strip().lower().replace('-', '_')
            if key in ('in_use', 'bssid', 'ssid', 'signal', 'security'):
                item[key] = value.strip()
    networks.sort(key=lambda network: network.get('signal', 0), reverse=True)
    diagnostic = output.strip() if code != 0 else ''
    if code == 0 and not networks:
        diagnostic = 'A varredura terminou, mas nenhuma rede Wi-Fi visível foi encontrada.'
    return {'networks': networks, 'out': diagnostic, 'error': code != 0}


def connect_wifi(body):
    ssid = str(body.get('ssid', ''))
    password = str(body.get('password', ''))
    security = str(body.get('security', '')).strip().upper()
    bssid = str(body.get('bssid', '')).strip()
    interface = str(body.get('interface', '')).strip()
    hidden = bool(body.get('hidden', False))
    if not ssid or not ssid.strip() or len(ssid.encode('utf-8')) > 32 or any(ord(char) < 32 or ord(char) == 127 for char in ssid):
        return {'err': 'SSID inválido'}
    if bssid and not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', bssid):
        return {'err': 'BSSID inválido'}
    if interface and not re.fullmatch(r'[A-Za-z0-9_.:-]{1,32}', interface):
        return {'err': 'Interface de rede inválida'}
    if '802.1X' in security or 'EAP' in security or 'WEP' in security:
        return {'err': 'Autenticação 802.1X/EAP e WEP ainda não é suportada; use uma rede WPA-Personal ou aberta.'}
    is_open = not security or security in ('--', 'OPEN', 'NONE')
    key_mgmt = 'sae' if 'WPA3' in security and 'WPA2' not in security else 'wpa-psk'
    if not is_open:
        password_bytes = len(password.encode('utf-8'))
        valid_psk = (8 <= password_bytes <= 63) or bool(re.fullmatch(r'[0-9A-Fa-f]{64}', password))
        if key_mgmt == 'sae':
            valid_psk = 1 <= password_bytes <= 63
        if not valid_psk or any(char in password for char in ('\x00', '\r', '\n')):
            return {'err': 'Senha inválida para a segurança desta rede.'}
    elif password:
        return {'err': 'Uma rede aberta não deve receber senha.'}

    profile = 'SavanaWiFi_' + uuid.uuid4().hex[:12]
    add = ['nmcli', 'connection', 'add', 'type', 'wifi', 'con-name', profile, 'ssid', ssid]
    if interface:
        add += ['ifname', interface]
    if bssid:
        add += ['802-11-wireless.bssid', bssid]
    if hidden:
        add += ['802-11-wireless.hidden', 'yes']
    if not is_open:
        add += ['wifi-sec.key-mgmt', key_mgmt]
        if key_mgmt == 'sae':
            add += ['wifi-sec.pmf', '2']
    code, output = sh(add, timeout=20)
    if code != 0:
        return {'err': output.strip() or 'Não foi possível criar o perfil Wi-Fi.'}

    secret_path = None
    try:
        up = ['nmcli', '--wait', '60', 'connection', 'up', 'id', profile]
        if interface:
            up += ['ifname', interface]
        if bssid:
            up += ['ap', bssid]
        if not is_open:
            descriptor, secret_path = tempfile.mkstemp(prefix='savana-wifi-', dir='/tmp')
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, 'w', encoding='utf-8') as secret_file:
                secret_file.write('802-11-wireless-security.psk:' + password + '\n')
            up += ['passwd-file', secret_path]
        code, output = sh(up, timeout=70)
        status = network_status()
        if code != 0:
            sh(['nmcli', 'connection', 'delete', 'id', profile], timeout=15)
            return {'err': output.strip() or 'A conexão não foi confirmada pelo NetworkManager.',
                    'status': status}
        return {'ok': True, 'out': output.strip(), 'connected': True, 'status': status}
    except Exception as error:
        sh(['nmcli', 'connection', 'delete', 'id', profile], timeout=15)
        return {'err': str(error)}
    finally:
        if secret_path:
            try:
                os.unlink(secret_path)
            except OSError:
                pass


def hardware_devices():
    pci_code, pci = sh(['lspci'])
    usb_code, usb = sh(['lsusb'])
    _, interfaces = sh(['ip', '-o', 'link', 'show'])
    return {
        'pci': pci.splitlines() if pci_code == 0 else [],
        'usb': usb.splitlines() if usb_code == 0 else [],
        'storage': disks(),
        'interfaces': interfaces.splitlines()
    }


def process_list():
    code, output = sh(['ps', '-eo', 'pid,ppid,comm,%cpu,%mem,stat,etime', '--sort=-%cpu'], timeout=10)
    if code != 0:
        return {'processes': [], 'err': output.strip() or 'Não foi possível consultar os processos.'}
    items = []
    for line in output.splitlines()[1:201]:
        parts = line.split(None, 6)
        if len(parts) != 7:
            continue
        try:
            items.append({'pid': int(parts[0]), 'ppid': int(parts[1]), 'name': parts[2],
                          'cpu': parts[3], 'mem': parts[4], 'state': parts[5], 'elapsed': parts[6]})
        except ValueError:
            continue
    return {'processes': items}


def terminate_process(raw_pid):
    try:
        pid = int(raw_pid)
    except (TypeError, ValueError):
        return {'err': 'PID inválido'}
    if pid <= 1 or pid in (os.getpid(), os.getppid()):
        return {'err': 'PID protegido ou inválido'}
    code, owner = sh(['ps', '-o', 'uid=', '-p', str(pid)])
    if code != 0 or not owner.strip():
        return {'err': 'Processo não encontrado'}
    if owner.strip() != str(os.getuid()):
        return {'err': 'Só é permitido encerrar processos do usuário atual'}
    _, command = sh(['ps', '-o', 'comm=', '-p', str(pid)])
    if command.strip() in {'cage', 'Xwayland', 'savana-shell', 'savana_bridge.py'}:
        return {'err': 'Processo essencial da sessão protegido'}
    try:
        os.kill(pid, 15)
        return {'ok': True, 'pid': pid}
    except ProcessLookupError:
        return {'err': 'Processo não encontrado'}
    except PermissionError:
        return {'err': 'Permissão insuficiente'}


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
            if r == 'net/status':
                return self._json(network_status())
            if r == 'devices':
                return self._json(hardware_devices())
            if r == 'processes':
                return self._json(process_list())
            if r == 'process/kill':
                return self._json(terminate_process(body.get('pid')))
            if r == 'display/modes':
                return self._json(savana_display.display_info())
            if r == 'display/apply':
                result = savana_display.display_apply(
                    body.get('output', ''), body.get('size', ''), body.get('refresh', 0)
                )
                if result.get('ok') and not savana_display.save_display_profile(
                    body.get('output', ''), body.get('size', ''), body.get('refresh', '')
                ):
                    result['warning'] = 'Resolução aplicada, mas não foi possível salvar a preferência.'
                return self._json(result)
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
                if body.get('confirm') is not True:
                    return self._json({'err': 'Confirmação explícita necessária para esvaziar a lixeira.'}, 400)
                empty_trash()
                return self._json({'ok': True})
            if r == 'fs/delete':
                if body.get('confirm') is not True:
                    return self._json({'err': 'Confirmação explícita necessária para excluir permanentemente.'}, 400)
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
                if body.get('on'):
                    sh(['rfkill', 'unblock', 'wifi'])
                code, output = sh(['nmcli', 'radio', 'wifi', 'on' if body.get('on') else 'off'])
                return self._json({'out': output, 'error': code != 0, 'status': network_status()})
            if r == 'net/list':
                return self._json(wifi_networks())
            if r == 'net/connect':
                return self._json(connect_wifi(body))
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
