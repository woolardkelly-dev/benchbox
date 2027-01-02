#!/usr/bin/env python3
"""BenchBox: installs and wires the arr stack, SparkBox-style.
Runs inside the benchbox container and drives the host's Docker through its socket.
The stack lives in /opt/benchbox: compose.yml (replaced on upgrade), .env, config/, compose.override.yml (yours)."""
import base64, getpass, glob, hashlib, io, json, os, re, secrets, shlex, shutil, socket, subprocess, sys, tarfile, time
import threading, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

S = '/opt/benchbox'
URL = os.environ.get('BENCHBOX_URL') or 'https://kellysworkbench.com/benchbox'
VERSION = open('/app/VERSION').read().strip() if os.path.exists('/app/VERSION') else '0'
# optional app: what the setup question says about it, and its default answer
OPTIONAL = {'jellyfin': ('plays your movies and shows on TV and phone', 'y'),
            'sabnzbd': ('Usenet downloads, only if you pay for Usenet', 'y'),
            'lidarr': ('finds music', 'y'),
            'bazarr': ('finds subtitles', 'y'),
            'seerr': ('lets family request movies and shows', 'y'),
            'unpackerr': ('unzips downloads that come packed in .rar files, so Sonarr and Radarr can use them', 'y'),
            'recyclarr': ('picks good quality settings for Sonarr and Radarr, from the TRaSH Guides', 'y'),
            'cleanuparr': ('clears stuck and fake downloads; you finish its setup in its own page', 'y'),
            'audiobookshelf': ('audiobooks and podcasts, with phone apps', 'n'),
            'navidrome': ('plays your music on your phone and in the browser, like your own Spotify', 'n'),
            'kavita': ('reads your ebooks, comics and manga in the browser', 'n'),
            'immich': ('backs up phone photos, like Google Photos; needs 4 GB of memory', 'n'),
            'vaultwarden': ('your own password manager, works with the Bitwarden apps', 'n'),
            'pihole': ('blocks ads for every device in your house', 'n'),
            'nextcloud': ('your own cloud for files, calendars and contacts, like Google Drive', 'n'),
            'home-assistant': ('runs your smart home devices from one page', 'n'),
            'uptime-kuma': ('watches your apps and websites and tells you when one goes down', 'n'),
            'paperless': ('files your scanned paperwork and makes every page searchable', 'n'),
            'stirling-pdf': ('PDF tools in the browser: merge, split, sign, shrink and convert', 'n'),
            'romm': ('your retro game library, with box art, playable in the browser', 'n'),
            'dozzle': ("shows every app's log live in the browser, for when something goes wrong", 'n'),
            'minersentinel': ('watches your Bitaxe and other home miners: hashrate, heat, alerts to your phone', 'n'),
            'solopool': ('your own Bitcoin Cash solo pool and node, so your miners mine to you; '
                         'needs about 30 GB and a day or more to catch up the first time', 'n'),
            'tailscale': ('opens your apps from anywhere, like on your phone away from home; free account', 'n')}
PORTS = {'dashboard': 8888, 'prowlarr': 9696, 'sonarr': 8989, 'radarr': 7878, 'qbittorrent': 8080, 'byparr': 8191,
         'jellyfin': 8096, 'sabnzbd': 8085, 'lidarr': 8686, 'bazarr': 6767, 'seerr': 5055,
         'unpackerr': None, 'recyclarr': 7982, 'cleanuparr': 11011, 'audiobookshelf': 13378,
         'navidrome': 4533, 'kavita': 5000,
         'immich': 2283, 'vaultwarden': 8443, 'pihole': 8053, 'nextcloud': 8090, 'home-assistant': 8123,
         'uptime-kuma': 3001, 'paperless': 8010, 'stirling-pdf': 8070, 'romm': 8095, 'dozzle': 9999,
         'minersentinel': 3080, 'solopool': 3333, 'tailscale': None}
NICE = {'pihole': 'Pi-hole', 'qbittorrent': 'qBittorrent', 'sabnzbd': 'SABnzbd', 'home-assistant': 'Home Assistant',
        'uptime-kuma': 'Uptime Kuma', 'nextcloud-db': 'Nextcloud database', 'paperless': 'Paperless-ngx',
        'stirling-pdf': 'Stirling PDF', 'romm': 'RomM', 'minersentinel': 'MinerSentinel', 'solopool': 'The solo pool'}
SIDECARS = {'immich': ['immich-ml', 'immich-redis', 'immich-db'], 'nextcloud': ['nextcloud-db'],
            'paperless': ['paperless-redis', 'paperless-db'], 'romm': ['romm-db'],
            'minersentinel': ['ms-api', 'ms-collector', 'ms-db'], 'solopool': ['bchn']}
CKPOOL = 'benchbox-ckpool:c7f288b'  # built on your computer from /app/ckpool, tagged with the ckpool commit it builds
BCH_ADDR = re.compile(r'^[13][1-9A-HJ-NP-Za-km-z]{25,34}$')  # the legacy kind, starting with 1 or 3; ckpool reads no other
KEEP = 5  # backups kept in /opt/benchbox/backups
SKIP = {'cache', 'logs', 'Logs', 'MediaCover', 'model-cache', 'transcodes', 'resources'}  # rebuilt by the apps, left out of backups
SKIP_PATHS = ('config/nextcloud/html',  # Nextcloud's program files, put back from its image on start
              'config/kavita/temp', 'config/kavita/cache-long', 'config/kavita/backups',  # Kavita's scratch files and its own copies
              'config/romm/resources', 'config/ckpool/logs')  # RomM's downloaded box art, the pool's logs
PF = {'private internet access', 'protonvpn'}  # Gluetun can forward a port with these
# app: (api version, media folder, SABnzbd category field, SABnzbd category)
ARRS = {'sonarr': ('v3', 'TV_DIR', 'tvCategory', 'tv'),
        'radarr': ('v3', 'MOVIES_DIR', 'movieCategory', 'movies'),
        'lidarr': ('v1', 'MUSIC_DIR', 'musicCategory', 'music')}
JF_LIBS = {'Movies': ('movies', 'MOVIES_DIR'), 'Shows': ('tvshows', 'TV_DIR'), 'Music': ('music', 'MUSIC_DIR')}
# Media folders inside the media folder: BenchBox's own names, or the ones you already use
FOLDERS = {'MOVIES_DIR': ('Movies', 'Movies folder', ('movies', 'films', 'movie', 'film')),
           'TV_DIR': ('TV', 'TV shows folder', ('tv', 'tv shows', 'tvshows', 'tv-shows', 'shows', 'series', 'television')),
           'MUSIC_DIR': ('Music', 'Music folder', ('music', 'audio'))}


def folder(e, key):  # where the apps see one of your media folders
    return '/data/' + e.get(key, FOLDERS[key][0])


# ---------- settings ----------
def load():
    with open(f'{S}/.env') as f:
        return {k: v.strip().strip("'") for k, v in (l.rstrip('\n').split('=', 1) for l in f if '=' in l)}


def save(e):
    with open(f'{S}/.env', 'w') as f:
        f.writelines(f"{k}='{v}'\n" for k, v in e.items())
    os.chmod(f'{S}/.env', 0o600)


def ask(q, default='', secret=False, blank=False):
    while True:
        p = f'{q}' + (f' [{default}]' if default else '') + ': '
        a = (getpass.getpass(p) if secret else input(p)).strip() or default
        if "'" in a:
            print("Please avoid the ' character.")
        elif a or blank:
            return a


def winpath(path):
    """A Windows path like D:\\Media, as BenchBox's Linux sees it (/mnt/d/Media). Other paths are left as they are."""
    path = path.strip().strip('"')  # Windows' "Copy as path" adds quotes
    m = re.match(r'^([A-Za-z]):(?:[\\/](.*))?$', path)
    if m:
        path = f"/mnt/{m.group(1).lower()}/" + (m.group(2) or '').replace('\\', '/')
    return path.rstrip('/') or '/'


WINDOWS = os.environ.get('WSL') == '1'  # set by the wrapper when BenchBox runs inside Windows


def hostfile(path):
    """A path on the server, as this container sees it (the wrapper mounts / read-only at /host)."""
    path = winpath(path)
    if path.startswith('~'):
        path = (os.environ.get('HOST_HOME') or '/root') + path[1:]
    if not path.startswith('/'):
        path = os.path.join(os.environ.get('HOST_PWD', '/'), path)
    return '/host' + os.path.normpath(path)


def media(e):
    """Where movies, shows and music live: a new folder, or the one you already have, used as it is."""
    print('\nYour media folder.')
    if not ask('Do you already have movies or shows on this computer? y/n', 'n').lower().startswith('y'):
        e['DATA'] = winpath(ask('Folder for your media. BenchBox makes Movies, TV and Music folders in it',
                                'C:\\BenchBox\\Media' if WINDOWS else '/srv/media'))
        return
    print('Type the folder that holds them, for example ' + ('D:\\Media' if WINDOWS else '/mnt/media') + '. '
          'BenchBox uses your files where they are.\nIt never moves, renames or deletes them.')
    while True:
        t = ask('Folder that holds your movies and shows')
        h = hostfile(t)
        if os.path.isdir(h):
            break
        print(f"I can't find {t}. Check the spelling (capital letters count) and try again.")
    e['DATA'] = h[5:]
    subs = sorted(x for x in os.listdir(h) if os.path.isdir(os.path.join(h, x)) and not x.startswith('.'))
    if subs:
        print('Folders in it: ' + ', '.join(subs))
    for key, (default, label, names) in FOLDERS.items():
        guess = next((x for x in subs if x.lower() in names), default)
        while True:
            n = ask(f'{label} inside it (a new one is made if it is not there)', guess).strip('/')
            if n.startswith('.') or '..' in n.split('/'):
                print(f"Type the name of a folder inside {e['DATA']}, like {default}.")
                continue
            break
        e[key] = n
        d = os.path.join(h, n)
        if os.path.isdir(d):
            c = len(os.listdir(d))
            print(f"  Using {e['DATA']}/{n} ({c} item{'' if c == 1 else 's'} in it)")
            if str(os.stat(d).st_uid) != e['PUID']:  # the apps run as you, so they can only add to folders you own
                print(f"  That folder belongs to another user, so the apps can play from it but may not be able to add to it.\n"
                      f"  To let them, run this after setup: sudo chown -R {e['PUID']}:{e['PGID']} '{e['DATA']}/{n}'")


def custom(e):
    """Your own WireGuard or OpenVPN server, or a provider Gluetun doesn't list, from its settings file."""
    while True:
        f = hostfile(ask('Path to your WireGuard .conf or OpenVPN .ovpn file'))
        try:
            text = open(f).read()
            break
        except OSError:
            print(f"Can't read {f[5:]}. Check the path and try again.")
    if '[Interface]' in text and '[Peer]' in text:
        c, sec = {}, ''
        for line in text.splitlines():
            line = line.split('#')[0].strip()
            if line.startswith('['):
                sec = line.strip('[]').lower()
            elif '=' in line:
                k, v = (x.strip() for x in line.split('=', 1))
                c.setdefault(f'{sec}.{k.lower()}', v)
        try:
            host, port = c['peer.endpoint'].rsplit(':', 1)
            e.update(VPN_TYPE='wireguard', WG_KEY=c['interface.privatekey'], WG_PUBLIC_KEY=c['peer.publickey'],
                     WG_ADDRESS=','.join(a if '/' in a else a + '/32' for a in (x.strip() for x in c['interface.address'].split(',')) if ':' not in a),
                     WG_ENDPOINT_IP=socket.gethostbyname(host.strip('[]')), WG_ENDPOINT_PORT=port)
        except (KeyError, ValueError, OSError) as x:
            sys.exit(f'That WireGuard file is missing something BenchBox needs ({x}). It needs PrivateKey, Address, '
                     'PublicKey and Endpoint.')
        if c.get('peer.presharedkey'):
            e['WG_PRESHARED_KEY'] = c['peer.presharedkey']
        print(f"WireGuard server: {e['WG_ENDPOINT_IP']} port {port}")
    else:
        if re.search(r'^\s*(ca|cert|key|tls-auth|tls-crypt)\s+\S', text, re.M):
            sys.exit('That .ovpn file points to separate certificate files. Use one with the certificates inside it.')
        os.makedirs(f'{S}/config/gluetun', exist_ok=True)
        with open(f'{S}/config/gluetun/custom.ovpn', 'w') as o:
            o.write(text)
        os.chmod(f'{S}/config/gluetun/custom.ovpn', 0o600)
        e.update(VPN_TYPE='openvpn', OVPN_CONFIG='/gluetun/custom.ovpn')
        if re.search(r'^\s*auth-user-pass\s*$', text, re.M):
            e['VPN_USER'] = ask('VPN username')
            e['VPN_PASS'] = ask('VPN password', secret=True)
    port = ask('Port you forwarded on your VPN server for torrents (leave blank if none)', blank=True)
    if port and not port.isdigit():
        sys.exit('The port should be a number, like 51413.')
    if port:
        e['VPN_PORT'] = port
    e['PORT_FORWARDING'] = 'off'


def wizard():
    print("\nBenchBox setup, from Kelly's Workbench (kellysworkbench.com)\n")
    e = {'PUID': os.environ.get('HOST_UID', '1000'), 'PGID': os.environ.get('HOST_GID', '1000'),
         'TZ': os.environ.get('TZ', 'UTC')}
    media(e)
    e['ADMIN_USER'] = ask('Login name for the apps', 'admin')
    e['ADMIN_PASS'] = secrets.token_urlsafe(14)
    print('VPN provider, as Gluetun names it, for example: private internet access, protonvpn, mullvad, surfshark, nordvpn')
    print('Or type custom to use your own WireGuard or OpenVPN server, or any provider\'s settings file.')
    p = e['VPN_PROVIDER'] = ask('VPN provider', 'private internet access').lower()
    if p == 'custom':
        custom(e)
    else:
        t = e['VPN_TYPE'] = ask('VPN type, openvpn or wireguard', 'openvpn').lower()
        if t == 'wireguard':
            e['WG_KEY'] = ask('WireGuard private key', secret=True)
            e['WG_ADDRESS'] = ask('WireGuard address, for example 10.2.0.2/32')
        else:
            e['VPN_USER'] = ask('VPN username')
            e['VPN_PASS'] = ask('VPN password', secret=True)
        pia = p == 'private internet access'
        e['SERVER_REGIONS' if pia else 'SERVER_COUNTRIES'] = ask('Server location', 'CA Toronto' if pia else 'Canada')
        e['PORT_FORWARDING'] = 'on' if p in PF else 'off'
    print('\nOptional apps. Type y or n, or press Enter for the answer in brackets. You can change these later.')
    on = [a for a, (what, d) in OPTIONAL.items() if ask(f'Include {a} ({what})? y/n', d).lower().startswith('y')]
    if 'tailscale' in on and hosttailscale():
        on.remove('tailscale')
        print("Tailscale is already on this computer, so BenchBox doesn't need its own. Your apps already work away from home.")
    elif 'tailscale' in on:
        print('Tailscale signs in with a link, or with an auth key from login.tailscale.com (Settings, then Keys).')
        e['TS_AUTHKEY'] = ask('Tailscale auth key, or press Enter to get a sign-in link instead', blank=True)
    e['COMPOSE_PROFILES'] = ','.join(on)
    extras(e, on)
    save(e)


def extras(e, on):
    """The few questions the mining apps need, asked only when they're on and not answered yet."""
    if 'minersentinel' in on and 'MINERS' not in e:
        print('MinerSentinel: the addresses of your miners, the same ones you open them at, like 192.168.1.105.')
        e['MINERS'] = ','.join(x for x in re.split(r'[\s,]+', ask('Miner addresses, separated by commas '
                                                                  '(or press Enter to add them later in MinerSentinel)', blank=True))
                               if re.fullmatch(r'[\w.-]+', x))
    if 'solopool' in on and 'BCH_ADDRESS' not in e:
        print('The solo pool: a block your miners find pays the Bitcoin Cash address each miner signs in with.\n'
              'BenchBox needs one of yours to start the pool. It has to be the legacy kind that starts with 1;\n'
              'Electron Cash and most wallets show it if you turn off CashAddr in their settings.')
        while True:
            a = ask('Your Bitcoin Cash address (starts with 1)')
            if BCH_ADDR.match(a):
                break
            print("That doesn't look like a legacy Bitcoin Cash address. It starts with 1 and has no bitcoincash: in front.")
        e['BCH_ADDRESS'] = a


def hosttailscale():  # Tailscale installed on the server itself
    return os.path.exists('/sys/class/net/tailscale0') and not running('tailscale')


def running(name):
    return subprocess.run(['docker', 'inspect', name], capture_output=True).returncode == 0


def tailnet(wait=0):
    """BenchBox's Tailscale: its state, address and name, or the link to sign in."""
    for _ in range(max(1, wait // 2)):
        r = subprocess.run(['docker', 'exec', 'tailscale', 'tailscale', 'status', '--json'], capture_output=True, text=True)
        try:
            j = json.loads(r.stdout)
        except ValueError:
            j = {}
        me = j.get('Self') or {}
        t = dict(state=j.get('BackendState', ''), link=j.get('AuthURL', ''),
                 ip=next((i for i in me.get('TailscaleIPs') or [] if '.' in i), ''), name=(me.get('DNSName') or '').split('.')[0])
        if t['state'] == 'Running' and t['ip'] or t['link']:
            return t
        if wait:
            time.sleep(2)
    return t


def tailscale():
    if 'tailscale' not in load().get('COMPOSE_PROFILES', '').split(','):
        sys.exit('Tailscale is off. Turn it on with: benchbox enable tailscale')
    t = tailnet(wait=30)
    if t['state'] == 'Running' and t['ip']:
        print(f"Tailscale is on. Away from home, open http://{t['name'] or t['ip']}:8888 for the dashboard and "
              f"http://{t['name'] or t['ip']}:8096 for Jellyfin, on any phone or computer signed in to your Tailscale.")
    elif t['link']:
        print(f"Open this link to sign in to Tailscale and add BenchBox:\n  {t['link']}\nThen run: benchbox tailscale")
    else:
        print("Tailscale isn't ready yet. Wait a minute and run: benchbox tailscale   (or check: docker logs tailscale)")


# ---------- docker ----------
def dc(*args):
    if subprocess.run(['docker', 'compose', *args], cwd=S).returncode:
        sys.exit(f"docker compose {args[0]} failed. If the VPN didn't connect, check: docker logs gluetun")


def lanip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(('1.1.1.1', 80))  # no traffic is sent; this finds the address other devices reach the server on
    return s.getsockname()[0]


def prepare(e):
    on = set(e.get('COMPOSE_PROFILES', '').split(','))
    if not e.get('GLUETUN_KEY'):  # the dashboard's key for reading the VPN status
        e['GLUETUN_KEY'] = secrets.token_urlsafe(18)
    if not e.get('RUNNER_KEY'):  # the dashboard's key for asking benchbox-updates to run a button's job
        e['RUNNER_KEY'] = secrets.token_urlsafe(24)
    if 'immich' in on and not e.get('IMMICH_DB_PASS'):
        e['IMMICH_DB_PASS'] = secrets.token_hex(16)
    if 'nextcloud' in on and not e.get('NC_DB_PASS'):
        e['NC_DB_PASS'] = secrets.token_hex(16)
    for app, k, make in (('paperless', 'PAPERLESS_DB_PASS', 16), ('paperless', 'PAPERLESS_SECRET', 32),
                         ('romm', 'ROMM_DB_PASS', 16), ('romm', 'ROMM_SECRET', 32),
                         ('minersentinel', 'MS_DB_PASS', 16), ('minersentinel', 'MS_SECRET', 32),
                         ('solopool', 'BCH_RPC_PASS', 24)):
        if app in on and not e.get(k):
            e[k] = secrets.token_hex(make)
    if 'recyclarr' in on and not e.get('RECYCLARR_KEY'):
        e['RECYCLARR_KEY'] = secrets.token_hex(32)  # Recyclarr won't start without a key of 32 characters or more
    e['LAN_IP'] = lanip()  # Pi-hole answers DNS on this address only, so it doesn't clash with Ubuntu's own
    # the addresses Nextcloud answers on; it only reads this the first time it starts
    e['NC_DOMAINS'] = ' '.join(dict.fromkeys([e['LAN_IP'], socket.gethostname(), 'benchbox', 'localhost']))
    save(e)
    shutil.copy('/app/compose.yml', f'{S}/compose.yml')
    if 'vaultwarden' in on and not os.path.exists(f'{S}/config/vaultwarden/cert.pem'):
        # Vaultwarden only works over https; a self-signed certificate is enough inside your house
        os.makedirs(f'{S}/config/vaultwarden', exist_ok=True)
        subprocess.run(['docker', 'run', '--rm', '-v', f'{S}/config/vaultwarden:/data', '--entrypoint', 'openssl',
                        'vaultwarden/server:latest', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '3650',
                        '-subj', '/CN=benchbox', '-addext',
                        f"subjectAltName=IP:{e['LAN_IP']},DNS:{socket.gethostname()},DNS:localhost",
                        '-keyout', '/data/key.pem', '-out', '/data/cert.pem'], check=True, capture_output=True)
    u, g = e['PUID'], e['PGID']
    dirs = [e.get(k, v[0]) for k, v in FOLDERS.items()] + ['downloads/torrents', 'downloads/usenet'] + (['Immich'] if 'immich' in on else [])
    dirs += ['Audiobooks', 'Podcasts'] if 'audiobookshelf' in on else []
    dirs += ['Books', 'Comics'] if 'kavita' in on else []
    dirs += ['Paperless/Inbox', 'Paperless/Files'] if 'paperless' in on else []
    dirs += ['Games/roms', 'Games/bios'] if 'romm' in on else []
    dirs += ['BCH-node'] if 'solopool' in on else []  # the node's copy of the chain; kept out of backups
    # makes only what's missing; folders you already have are left exactly as they are
    mk = ' ; '.join(f'[ -d {q} ] || {{ mkdir -p {q} && chown {u}:{g} {q}; }}' for q in (shlex.quote('/d/' + d) for d in dirs))
    if 'nextcloud' in on:  # Nextcloud runs as www-data (33) and wants its files folder kept to itself
        mk += ' ; [ -d /d/Nextcloud ] || { mkdir -p /d/Nextcloud && chown 33:33 /d/Nextcloud && chmod 770 /d/Nextcloud; }'
    subprocess.run(['docker', 'run', '--rm', '-v', f"{e['DATA']}:/d", '--entrypoint', 'sh', 'benchbox', '-c', mk], check=True)
    os.makedirs(f'{S}/config/seerr', exist_ok=True)
    os.chown(f'{S}/config/seerr', 1000, 1000)  # Seerr runs as uid 1000
    # apps that run as you need their folders made by you; Docker would make them as root
    mine = {'recyclarr': ['recyclarr'], 'unpackerr': ['unpackerr'],
            'audiobookshelf': ['audiobookshelf', 'audiobookshelf/config', 'audiobookshelf/metadata'],
            'navidrome': ['navidrome'], 'paperless': ['paperless', 'paperless/data']}
    for d in (d for a, l in mine.items() if a in on for d in l):
        if not os.path.exists(f'{S}/config/{d}'):
            os.makedirs(f'{S}/config/{d}')
            os.chown(f'{S}/config/{d}', int(u), int(g))
    if 'nextcloud' in on:
        for d in ('html', 'config', 'apps'):
            if not os.path.exists(f'{S}/config/nextcloud/{d}'):
                os.makedirs(f'{S}/config/nextcloud/{d}')
                os.chown(f'{S}/config/nextcloud/{d}', 33, 33)
    if 'dozzle' in on and not os.path.exists(f'{S}/config/dozzle/users.yml'):  # Dozzle's login, the same as the other apps
        r = subprocess.run(['docker', 'run', '--rm', 'amir20/dozzle:latest', 'generate', '--password', e['ADMIN_PASS'],
                            '--name', e['ADMIN_USER'], e['ADMIN_USER']], capture_output=True, text=True)
        if r.returncode == 0 and 'users:' in r.stdout:
            os.makedirs(f'{S}/config/dozzle', exist_ok=True)
            with open(f'{S}/config/dozzle/users.yml', 'w') as f:
                f.write(r.stdout)
            os.chmod(f'{S}/config/dozzle/users.yml', 0o600)
    if 'solopool' in on:
        pool(e)
    p = f'{S}/config/qbittorrent/qBittorrent/qBittorrent.conf'
    if not os.path.exists(p):  # qBittorrent login and save folder, before its first start
        os.makedirs(os.path.dirname(p), exist_ok=True)
        salt = os.urandom(16)
        key = hashlib.pbkdf2_hmac('sha512', e['ADMIN_PASS'].encode(), salt, 100000, 64)
        pw = f'@ByteArray({base64.b64encode(salt).decode()}:{base64.b64encode(key).decode()})'
        with open(p, 'w') as f:
            f.write('[BitTorrent]\nSession\\DefaultSavePath=/data/downloads/torrents\n'
                    + (f"Session\\Port={e['VPN_PORT']}\n" if e.get('VPN_PORT') else '') + '\n'
                    f"[Preferences]\nWebUI\\LocalHostAuth=false\nWebUI\\Username={e['ADMIN_USER']}\n"
                    f'WebUI\\Password_PBKDF2="{pw}"\n')
        for d in (f'{S}/config/qbittorrent', os.path.dirname(p), p):
            os.chown(d, int(u), int(g))


def pool(e):
    """The solo pool's settings, and its ckpool image, built here from ckpool's source the first time."""
    c = {'btcd': [{'url': 'bchn:8332', 'auth': 'benchbox', 'pass': e['BCH_RPC_PASS'], 'notify': True}],
         'btcaddress': e['BCH_ADDRESS'],  # ckpool wants one; in solo mode each miner is paid to the address it signs in with
         'serverurl': ['0.0.0.0:3333'], 'mindiff': 512, 'startdiff': 10000, 'zmqblock': 'tcp://bchn:28332',
         'logdir': '/logs'}
    os.makedirs(f'{S}/config/ckpool/logs', exist_ok=True)
    with open(f'{S}/config/ckpool/ckpool.conf', 'w') as f:
        json.dump(c, f, indent=1)
    os.chmod(f'{S}/config/ckpool/ckpool.conf', 0o600)  # it holds the node's password; only ckpool reads it
    for d in (f'{S}/config/ckpool/ckpool.conf', f'{S}/config/ckpool/logs', *glob.glob(f'{S}/config/ckpool/logs/**', recursive=True)):
        os.chown(d, 1500, 1500)  # ckpool runs as its own user, 1500
    if subprocess.run(['docker', 'image', 'inspect', CKPOOL], capture_output=True).returncode:
        print('Building the solo pool (ckpool) from its source. This takes a few minutes the first time.')
        if subprocess.run(['docker', 'build', '-q', '-t', CKPOOL, '/app/ckpool'], stdout=subprocess.DEVNULL).returncode:
            sys.exit("The solo pool didn't build. Check your internet connection and run: benchbox up")


# ---------- wiring (like SparkBox's arr-bootstrap; safe to re-run) ----------
def api(url, key=None, method='GET', body=None, headers=None):
    h = {'Content-Type': 'application/json', **({'X-Api-Key': key} if key else {}), **(headers or {})}
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
    except urllib.error.HTTPError as x:
        if method == 'GET':
            raise
        sys.exit(f'{method} {url.split("?")[0]} failed ({x.code}): {x.read().decode()[:400]}')
    return json.loads(t) if t else None


def until(fn, what):
    """Retry while an app is still starting (first start can take a few minutes)."""
    for _ in range(150):
        try:
            return fn()
        except (OSError, AttributeError, urllib.error.URLError, ConnectionError):
            time.sleep(2)
    sys.exit(f'{what} did not come up within 5 minutes')


def apikey(app, file, pattern, check):
    def get():
        with open(f'{S}/config/{app}/{file}') as f:
            k = re.search(pattern, f.read(), re.M).group(1)
        api(check.format(key=k), k)
        return k
    return until(get, app)


def fill(schema, impl, name, **fields):
    s = next(x for x in schema if x['implementation'] == impl)
    s['name'] = name
    for f in s['fields']:
        if f['name'] in fields:
            f['value'] = fields[f['name']]
    return s


def login(base, key, e):
    h = api(f'{base}/config/host', key)
    if h.get('authenticationMethod') != 'forms':
        h.update(authenticationMethod='forms', authenticationRequired='enabled', username=e['ADMIN_USER'],
                 password=e['ADMIN_PASS'], passwordConfirmation=e['ADMIN_PASS'])
        api(f'{base}/config/host/{h["id"]}', key, 'PUT', h)


def wire():
    e = load()
    on = set(filter(None, e.get('COMPOSE_PROFILES', '').split(',')))
    arrs = {k: v for k, v in ARRS.items() if k != 'lidarr' or 'lidarr' in on}
    user, pw = e['ADMIN_USER'], e['ADMIN_PASS']

    sab = None
    if 'sabnzbd' in on:
        sab = apikey('sabnzbd', 'sabnzbd.ini', r'^api_key = (\w+)', 'http://localhost:8085/api?mode=version&apikey={key}')
        sets = [dict(section='misc', keyword='download_dir', value='/data/downloads/usenet/incomplete'),
                dict(section='misc', keyword='complete_dir', value='/data/downloads/usenet/complete')]
        sets += [dict(section='categories', name=c[3], dir=c[3]) for c in arrs.values()]
        for s in sets:
            api('http://localhost:8085/api?' + urllib.parse.urlencode(s | dict(mode='set_config', apikey=sab, output='json')), sab)
        print('sabnzbd: download folders and categories set')

    keys = {}
    for app, (v, root, catf, cat) in arrs.items():
        root = folder(e, root)
        base = f'http://localhost:{PORTS[app]}/api/{v}'
        key = keys[app] = apikey(app, 'config.xml', r'<ApiKey>(\w+)</ApiKey>', base + '/system/status?apikey={key}')
        login(base, key, e)
        if not any(r['path'].rstrip('/') == root for r in api(f'{base}/rootfolder', key)):
            body = {'path': root}
            if app == 'lidarr':
                body.update(name='Music', defaultQualityProfileId=api(f'{base}/qualityprofile', key)[0]['id'],
                            defaultMetadataProfileId=api(f'{base}/metadataprofile', key)[0]['id'])
            api(f'{base}/rootfolder', key, 'POST', body)
        have = {c['name'] for c in api(f'{base}/downloadclient', key)}
        schema = api(f'{base}/downloadclient/schema', key)
        # forceSave: qBittorrent sits behind the VPN, which may still be connecting
        if 'qBittorrent' not in have:
            api(f'{base}/downloadclient?forceSave=true', key, 'POST',
                fill(schema, 'QBittorrent', 'qBittorrent', host='gluetun', port=8080, username=user, password=pw) | {'enable': True})
        if sab and 'SABnzbd' not in have:
            api(f'{base}/downloadclient?forceSave=true', key, 'POST',
                fill(schema, 'Sabnzbd', 'SABnzbd', host='sabnzbd', port=8080, apiKey=sab, **{catf: cat}) | {'enable': True})
        print(f'{app}: login, {root}, download clients set')

    if 'unpackerr' in on:
        unpackerr(keys, e)
    if 'recyclarr' in on:
        recyclarr(keys, e)

    if 'jellyfin' in on:
        jellyfin(user, pw, on, e)
    if 'navidrome' in on:
        navidrome(user, pw, e)
    if 'kavita' in on:
        kavita(user, pw)
    if 'romm' in on:
        romm(user, pw)
    if 'minersentinel' in on:
        minersentinel(user, pw, e)

    base = 'http://localhost:9696/api/v1'
    key = apikey('prowlarr', 'config.xml', r'<ApiKey>(\w+)</ApiKey>', base + '/system/status?apikey={key}')
    login(base, key, e)
    have = {a['name'] for a in api(f'{base}/applications', key)}
    schema = api(f'{base}/applications/schema', key)
    for app in arrs:
        if app.title() not in have:
            a = fill(schema, app.title(), app.title(), prowlarrUrl='http://prowlarr:9696',
                     baseUrl=f'http://{app}:{PORTS[app]}', apiKey=keys[app]) | {'syncLevel': 'fullSync'}
            api(f'{base}/applications?forceSave=true', key, 'POST', a)
    tags = {t['label']: t['id'] for t in api(f'{base}/tag', key)}
    tag = tags.get('byparr') or api(f'{base}/tag', key, 'POST', {'label': 'byparr'})['id']
    if not any(p['name'] == 'Byparr' for p in api(f'{base}/indexerproxy', key)):
        def byparr_up():  # Prowlarr tests the proxy on save
            try:
                urllib.request.urlopen('http://localhost:8191', timeout=5)
            except urllib.error.HTTPError:
                pass
        until(byparr_up, 'byparr')
        p = fill(api(f'{base}/indexerproxy/schema', key), 'FlareSolverr', 'Byparr', host='http://byparr:8191/') | {'tags': [tag]}
        api(f'{base}/indexerproxy?forceSave=true', key, 'POST', p)
    print('prowlarr: login, synced to ' + ', '.join(arrs) + "; Byparr proxy for indexers tagged 'byparr'")


def owned(path, text, e, mode=0o600):
    """Writes a settings file for an app that runs as you. True if it changed."""
    if os.path.exists(path) and open(path).read() == text:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)
    os.chmod(path, mode)
    os.chown(path, int(e['PUID']), int(e['PGID']))
    return True


def unpackerr(keys, e):
    # Unpackerr watches each app's download queue and unpacks .rar downloads where the app expects them
    text = ''.join(f"UN_{a.upper()}_0_URL=http://{a}:{PORTS[a]}\nUN_{a.upper()}_0_API_KEY={k}\n"
                   f"UN_{a.upper()}_0_PATHS_0=/data/downloads\n" for a, k in keys.items())
    if owned(f'{S}/config/unpackerr/unpackerr.env', text, e):
        dc('up', '-d', '--quiet-pull', 'unpackerr')  # starts it again with the keys
    print('unpackerr: watching ' + ', '.join(keys))


# TRaSH Guides profiles, the same as Recyclarr's own templates web-1080p (Sonarr) and hd-bluray-web (Radarr)
RECYCLARR = '''# Made by BenchBox. Recyclarr syncs this to Sonarr and Radarr every night at midnight.
# You can change it here or in Recyclarr's own page; BenchBox won't write over it.
sonarr:
  sonarr:
    base_url: http://sonarr:8989
    api_key: {sonarr}
    quality_definition:
      type: series
    quality_profiles:
      - trash_id: 72dae194fc92bf828f32cde7744e51a1  # WEB-1080p
        reset_unmatched_scores:
          enabled: true
    custom_format_groups:
      add:
        - trash_id: 158188097a58d7687dee647e04af0da3  # [Optional] Golden Rule HD
        - trash_id: 74aff4168620ed49dcc67e92b2c2a5b4  # [Optional] Language Profiles
        - trash_id: 85fae4a2294965b75710ef2989c850eb  # [Streaming Services] HD/UHD boost
        - trash_id: 59c3af66780d08332fdc64e68297098f  # [Unwanted] Unwanted Formats

radarr:
  radarr:
    base_url: http://radarr:7878
    api_key: {radarr}
    quality_definition:
      type: movie
    quality_profiles:
      - trash_id: d1d67249d3890e49bc12e275d989a7e9  # HD Bluray + WEB
        reset_unmatched_scores:
          enabled: true
    custom_format_groups:
      add:
        - trash_id: f8bf8eab4617f12dfdbd16303d8da245  # [Optional] Golden Rule HD
        - trash_id: a3ac6af01d78e4f21fcb75f601ac96df  # [Unwanted] Unwanted Formats
'''


def recyclarr(keys, e):
    p = f'{S}/config/recyclarr/recyclarr.yml'
    if not os.path.exists(p):  # yours once it's made; Recyclarr reads changes within a minute
        owned(p, RECYCLARR.format(**keys), e)
        print('recyclarr: TRaSH Guides profiles WEB-1080p for Sonarr and HD Bluray + WEB for Radarr; first sync tonight')
    else:
        print('recyclarr: keeping your recyclarr.yml')


def jellyfin(user, pw, on, e):
    j = 'http://localhost:8096'
    auth = 'MediaBrowser Client="BenchBox", Device="BenchBox", DeviceId="benchbox", Version="1"'
    info = until(lambda: api(f'{j}/System/Info/Public'), 'jellyfin')
    if not info.get('StartupWizardCompleted'):
        until(lambda: api(f'{j}/Startup/User'), 'jellyfin setup')
        api(f'{j}/Startup/Configuration', None, 'POST', {'UICulture': 'en-US', 'MetadataCountryCode': 'US', 'PreferredMetadataLanguage': 'en'})
        api(f'{j}/Startup/User', None, 'POST', {'Name': user, 'Password': pw})
        api(f'{j}/Startup/RemoteAccess', None, 'POST', {'EnableRemoteAccess': True, 'EnableAutomaticPortMapping': False})
        api(f'{j}/Startup/Complete', None, 'POST')
    tok = api(f'{j}/Users/AuthenticateByName', None, 'POST', {'Username': user, 'Pw': pw}, {'Authorization': auth})['AccessToken']
    h = {'Authorization': f'{auth}, Token="{tok}"'}
    have = {f['Name'] for f in api(f'{j}/Library/VirtualFolders', headers=h)}
    added = False
    for name, (kind, key) in JF_LIBS.items():
        if name not in have and (name != 'Music' or 'lidarr' in on or key in e):
            q = urllib.parse.urlencode(dict(name=name, collectionType=kind, refreshLibrary='false'))
            api(f'{j}/Library/VirtualFolders?{q}', None, 'POST', {'LibraryOptions': {'PathInfos': [{'Path': folder(e, key)}]}}, h)
            added = True
    if added:  # the first scan finds what's already in your folders
        api(f'{j}/Library/Refresh', None, 'POST', None, h)
    print('jellyfin: login and libraries set' + (', scanning your folders' if added else ''))


def first(what, fn):
    """One-time setup that's skipped if you already did it yourself, so it never stops the rest."""
    try:
        return fn()
    except (SystemExit, OSError, ValueError, KeyError):
        print(what)


def navidrome(user, pw, e):
    n = 'http://localhost:4533'
    until(lambda: urllib.request.urlopen(f'{n}/ping', timeout=5), 'navidrome')
    try:  # signs in if the account is already there
        api(f'{n}/auth/login', None, 'POST', {'username': user, 'password': pw})
        made = False
    except SystemExit:  # a new Navidrome has no accounts; the first one made becomes its admin
        made = first('navidrome: already has its own admin, left as it is',
                     lambda: api(f'{n}/auth/createAdmin', None, 'POST', {'username': user, 'password': pw}))
    print(f"navidrome: {'login set, ' if made else ''}playing {e['DATA']}/{e.get('MUSIC_DIR', 'Music')}; checks for new music every hour")


KAVITA = [('Books', 2, [3, 2], 2), ('Comics', 1, [1], 4)]  # name, kind (2 book, 1 comic), file types (3 pdf, 2 epub, 1 archive), metadata source


def kavita(user, pw):
    k = 'http://localhost:5000/api'
    until(lambda: urllib.request.urlopen(f'{k}/health', timeout=5), 'kavita')
    if not api(f'{k}/admin/exists'):  # a new Kavita has no accounts; the first one made becomes its admin
        first('kavita: make your account the first time you open it',
              lambda: api(f'{k}/account/register', None, 'POST', {'username': user, 'password': pw, 'email': ''}))
    tok = first('kavita: signs in with its own account, so add Books and Comics libraries in its page',
                lambda: api(f'{k}/account/login', None, 'POST', {'username': user, 'password': pw})['token'])
    if not tok:
        return
    h = {'Authorization': f'Bearer {tok}'}
    have = {x['name'] for x in api(f'{k}/library/libraries', headers=h)}
    for name, kind, files, meta in KAVITA:
        if name not in have:
            first(f'kavita: add the {name} library in its own page',
                  lambda: api(f'{k}/library/create', None, 'POST', dict(
                      name=name, type=kind, folders=[f'/data/{name}'], fileGroupTypes=files, excludePatterns=[],
                      metadataProvider=meta, includeInDashboard=True, includeInRecommended=True, includeInSearch=True,
                      enableMetadata=True), h))
    print('kavita: login set, Books and Comics libraries')


def browser(base, cookie, header):
    """A sign-in that keeps its cookies, for apps that check a CSRF token the way a browser sends it."""
    jar = __import__('http.cookiejar').cookiejar.CookieJar()
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def call(path, body=None):
        tok = next((c.value for c in jar if c.name == cookie), '')
        req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', header: tok, 'Referer': base + '/', 'Origin': base})
        with web.open(req, timeout=30) as x:
            return json.loads(x.read() or b'null')
    return call


def romm(user, pw):
    r = 'http://localhost:8095'
    until(lambda: urllib.request.urlopen(f'{r}/api/heartbeat', timeout=5), 'romm')
    call = browser(r, 'romm_csrftoken', 'x-csrftoken')
    call('/api/heartbeat')  # hands out the token
    # before RomM has an admin, anyone can make one; after that this is refused, and your account is left as it is
    made = first('romm: already has its own admin, left as it is',
                 lambda: call('/api/users', dict(username=user, password=pw, email=f'{user}@benchbox.home', role='admin')))
    print(f"romm: {'login set, ' if made else ''}put games in Games/roms, one folder per system, like Games/roms/snes")


def node():
    """How far the solo pool's node has caught up, in plain words."""
    r = subprocess.run(['docker', 'exec', 'bchn', 'bitcoin-cli', '-rpcuser=benchbox', f"-rpcpassword={load().get('BCH_RPC_PASS', '')}",
                        'getblockchaininfo'], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return 'The node is starting.'
    if not j.get('headers'):
        return 'The node is looking for other nodes to catch up from.'
    if not j.get('initialblockdownload'):
        return f"The node has caught up (block {j['blocks']:,}), so your miners can mine now."
    return (f"The node is catching up: {100 * j.get('verificationprogress', 0):.1f}% (block {j['blocks']:,} of "
            f"{j['headers']:,}). Until it's done, the pool gives miners no work.")


def minersentinel(user, pw, e):
    """Signs in to MinerSentinel and adds the miners you listed in setup that it doesn't have yet."""
    m = 'http://localhost:3080'
    until(lambda: urllib.request.urlopen(f'{m}/api/auth/csrf/', timeout=5), 'minersentinel')
    call = browser(m, 'csrftoken', 'X-CSRFToken')
    def add():
        call('/api/auth/csrf/')
        call('/api/auth/login/', {'username': user, 'password': pw})
        have = call('/api/devices/')
        have = have.get('results', have) if isinstance(have, dict) else have
        ips = {d.get('ip_address') for d in have}
        new = [ip for ip in filter(None, e.get('MINERS', '').split(',')) if ip not in ips]
        for n, ip in enumerate(new, len(have) + 1):
            call('/api/devices/', dict(device_id=f'miner-{n}', device_name=f'Miner {n}', make='bitaxe', ip_address=ip,
                                       is_active=True))
        return len(have) + len(new), len(new)
    got = first('minersentinel: sign in with the login above and add your miners under Settings, then Devices', add)
    if got:
        print(f"minersentinel: login set, watching {got[0]} miner{'' if got[0] == 1 else 's'}"
              + (f' ({got[1]} added now)' if got[1] else '') + (', alerts go to your phone' if e.get('NTFY_URL') else ''))


# ---------- commands ----------
def logins():
    e = load()
    ip = lanip()
    on = ['dashboard', 'prowlarr', 'sonarr', 'radarr', 'qbittorrent', 'byparr'] + e.get('COMPOSE_PROFILES', '').split(',')
    print(f"\nDashboard: http://{ip}:8888")
    print(f"Login for every app: {e['ADMIN_USER']} / {e['ADMIN_PASS']}")
    for a in filter(None, on):
        if PORTS[a]:
            print(f"  {a:15} {'https' if a == 'vaultwarden' else 'stratum+tcp' if a == 'solopool' else 'http'}://{ip}:{PORTS[a]}")
    notes = {'recyclarr': 'Recyclarr: syncs quality settings every night. To sync now, run: docker exec recyclarr recyclarr sync',
             'cleanuparr': 'Cleanuparr: make your account the first time you open it. Then add Sonarr (http://sonarr:8989),\n'
                           '  Radarr (http://radarr:7878) and qBittorrent (http://gluetun:8080, same login as above).\n'
                           '  To see the keys for Sonarr and Radarr, run: benchbox keys',
             'audiobookshelf': 'Audiobookshelf: make your account the first time you open it, then add libraries for\n'
                               '  /data/Audiobooks and /data/Podcasts (the Audiobooks and Podcasts folders in your media folder).',
             'nextcloud': 'Nextcloud: the first start takes a few minutes. Your files are kept in the Nextcloud folder in your media folder.',
             'home-assistant': 'Home Assistant: make your account the first time you open it. It finds devices on your network.',
             'uptime-kuma': 'Uptime Kuma: make your account the first time you open it, then add the apps and sites to watch.',
             'navidrome': 'Navidrome: signs in with the login above and plays the Music folder. Phone apps that work with\n'
                          '  Subsonic or Navidrome connect with the same address and login.',
             'kavita': 'Kavita: signs in with the login above. Put ebooks (epub, pdf) in the Books folder and comics\n'
                       '  (cbz, cbr) in the Comics folder in your media folder, each series in a folder of its own,\n'
                       '  like Books/Dune or Comics/Saga. Kavita finds new ones by itself.',
             'immich': 'Immich: make your own account the first time you open it.',
             'vaultwarden': "Vaultwarden: make your account on first visit. Your browser warns about the certificate; that's expected at home.",
             'pihole': f'Pi-hole: to block ads on every device, set your router\'s DNS server to {ip}. Its password is the one above.',
             'paperless': 'Paperless-ngx: signs in with the login above. Drop scans and PDFs in the Paperless/Inbox folder in your\n'
                          '  media folder; it reads each page, files it and empties the Inbox.',
             'stirling-pdf': 'Stirling PDF: signs in with the login above. Nothing you open in it leaves your computer.',
             'romm': 'RomM: signs in with the login above. Put games in Games/roms in your media folder, one folder per\n'
                     '  system, like Games/roms/snes or Games/roms/n64, then press Scan in RomM.',
             'dozzle': 'Dozzle: signs in with the login above and shows every app\'s log as it happens.',
             'minersentinel': 'MinerSentinel: signs in with the login above. Add more miners under Settings, then Devices.',
             'solopool': f"Solo pool: in each miner's pool settings, use stratum+tcp://{ip}:3333, your Bitcoin Cash address\n"
                         f"  (starts with 1) as the user, with .name on the end for each miner, like 1abc....bitaxe1, and x as the\n"
                         f"  password. A block it finds pays that address, with no pool fee.\n  {node() if 'solopool' in on else ''}"}
    for a, n in notes.items():
        if a in on:
            print(n)
    if 'tailscale' in on:
        t = tailnet()
        print(f"Tailscale: away from home, use {t['name'] or t['ip']} in place of {ip}, for example http://{t['name'] or t['ip']}:8888"
              if t['ip'] else 'Tailscale: not signed in yet. Run: benchbox tailscale')
    if 'MOVIES_DIR' in e:
        print('Your own movies and shows: Jellyfin is scanning them now. To have Sonarr and Radarr keep track of them too,\n'
              'open each one and choose Library Import (under Series in Sonarr, Movies in Radarr). Your files stay where they are.')
    print('VPN check: docker exec gluetun wget -qO- https://ipinfo.io/ip')


# ---------- backups (taken before every update) ----------
def backup(why='by hand'):
    os.makedirs(f'{S}/backups', exist_ok=True)
    name = f"{S}/backups/benchbox-{time.strftime('%Y-%m-%d-%H%M%S')}.tar.gz"
    def keep(t):
        return None if set(t.name.split('/')) & SKIP or t.name.startswith(SKIP_PATHS) else t
    with tarfile.open(name, 'w:gz') as t:
        for n in ('.env', 'compose.override.yml', 'config'):
            if os.path.exists(f'{S}/{n}'):
                t.add(f'{S}/{n}', n, filter=keep)
    os.chmod(name, 0o600)
    for old in sorted(glob.glob(f'{S}/backups/benchbox-*.tar.gz'))[:-KEEP]:
        os.remove(old)
    print(f'Backup saved ({why}): {name} ({os.path.getsize(name) // 1048576} MB)')
    return name


def restore(name=''):
    have = sorted(glob.glob(f'{S}/backups/benchbox-*.tar.gz'))
    if not have:
        sys.exit('No backups yet. BenchBox makes one before every update, or run: benchbox backup')
    if not name:
        print('Backups, newest last:')
        for h in have:
            print('  ' + os.path.basename(h)[9:-7])
        name = ask('Which one to restore', os.path.basename(have[-1])[9:-7])
    f = next((h for h in have if name in h), None)
    if not f:
        sys.exit(f'No backup called {name}')
    if os.environ.get('BENCHBOX_SURE') != '1' and \
            ask(f'This puts every app back to its settings from {os.path.basename(f)[9:-7]}. Type yes to go on') != 'yes':
        sys.exit('Nothing changed.')
    dc('stop')
    for n in ('.env', 'compose.override.yml', 'config'):
        p = f'{S}/{n}'
        shutil.rmtree(p) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
    with tarfile.open(f) as t:
        t.extractall(S, filter='tar')
    prepare(load())
    dc('up', '-d', '--quiet-pull', '--remove-orphans')
    print('Restored. Your apps are starting with their old settings.')


def uninstall():
    print('This stops and removes every BenchBox app. Your movies, shows, music and photos in '
          f"{load().get('DATA', 'your media folder')} are not touched.")
    if ask('Type yes to remove BenchBox') != 'yes':
        sys.exit('Nothing changed.')
    keep = ask('Keep your settings and backups in /opt/benchbox, so a reinstall picks up where you left off? y/n', 'y')
    images = subprocess.run(['docker', 'compose', 'config', '--images'], cwd=S, capture_output=True, text=True).stdout.split()
    dc('down', '--remove-orphans')
    for i in images:
        if i != 'benchbox':
            subprocess.run(['docker', 'rmi', i], capture_output=True)
    if not keep.lower().startswith('y'):
        for n in os.listdir(S):
            p = f'{S}/{n}'
            shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
    print('BenchBox apps removed.')


# ---------- update check (the benchbox-updates container runs "watch") ----------
def digest(image):
    """The digest a registry serves now for image:tag, or None if it can't tell."""
    if '@' in image:
        return None  # pinned on purpose
    name, tag = (image.rsplit(':', 1) if ':' in image.split('/')[-1] else (image, 'latest'))
    first = name.split('/')[0]
    if '.' in first or ':' in first:
        reg, repo = first, name.split('/', 1)[1]
    else:
        reg, repo = 'docker.io', name if '/' in name else f'library/{name}'
    reg = 'registry-1.docker.io' if reg == 'docker.io' else reg
    url = f'https://{reg}/v2/{repo}/manifests/{tag}'
    h = {'Accept': ', '.join(('application/vnd.oci.image.index.v1+json', 'application/vnd.docker.distribution.manifest.list.v2+json',
                              'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.v2+json'))}
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h, method='HEAD'), timeout=20) as r:
                return r.headers.get('Docker-Content-Digest')
        except urllib.error.HTTPError as x:
            auth = x.headers.get('WWW-Authenticate', '')
            if x.code != 401 or not auth.startswith('Bearer') or 'Authorization' in h:
                return None
            p = dict(re.findall(r'(\w+)="([^"]*)"', auth))
            q = urllib.parse.urlencode({k: v for k, v in p.items() if k in ('service', 'scope')})
            try:
                t = json.load(urllib.request.urlopen(f"{p['realm']}?{q}", timeout=20))
            except (OSError, ValueError, KeyError):
                return None
            h['Authorization'] = 'Bearer ' + (t.get('token') or t.get('access_token', ''))
        except OSError:
            return None
    return None


def check():
    """Writes updates.json: which apps have a newer image, and whether BenchBox itself has a new version."""
    cfg = json.loads(subprocess.run(['docker', 'compose', 'config', '--format', 'json'], cwd=S,
                                    capture_output=True, text=True).stdout or '{}')
    apps = []
    for svc, c in sorted(cfg.get('services', {}).items()):
        img = c.get('image', '')
        if not img or img in ('benchbox', CKPOOL) or svc.startswith(('immich-', 'ms-')):  # built here, or updated with their app
            continue
        r = subprocess.run(['docker', 'image', 'inspect', '-f', '{{json .RepoDigests}}', img], capture_output=True, text=True)
        have = {d.split('@')[-1] for d in json.loads(r.stdout.strip() or 'null') or []}  # empty when the image isn't here yet
        now = digest(img)
        if have and now and now not in have:
            apps.append(svc)
    try:
        latest = urllib.request.urlopen(f'{URL}/VERSION', timeout=20).read().decode().strip()
    except OSError:
        latest = ''
    out = {'checked': int(time.time()), 'apps': apps, 'version': VERSION,
           'benchbox': latest if latest and latest != VERSION else ''}
    with open(f'{S}/updates.json.tmp', 'w') as f:
        json.dump(out, f)
    os.replace(f'{S}/updates.json.tmp', f'{S}/updates.json')
    return out


def notify(text):
    u = load().get('NTFY_URL')
    if u:
        try:
            urllib.request.urlopen(urllib.request.Request(u, text.encode(), {'Title': 'BenchBox', 'Tags': 'package'}), timeout=20)
        except OSError as x:
            print(f'Phone notification failed: {x}')


def watch():
    hours = float(os.environ.get('CHECK_HOURS', '6'))
    told = None
    threading.Thread(target=ThreadingHTTPServer(('', 8899), Runner).serve_forever, daemon=True).start()
    time.sleep(120)  # let the apps start first
    while True:
        try:
            u = check()
            news = [NICE.get(a, a.title()) for a in sorted(u['apps'])] + ([f"BenchBox {u['benchbox']}"] if u['benchbox'] else [])
            if news and news != told:
                notify('Updates ready for ' + ', '.join(news) + '. Run: benchbox update')
            told = news
        except Exception as x:  # keep watching even if one check fails
            print(f'update check failed: {x}', flush=True)
        time.sleep(hours * 3600)


def selfupgrade():
    """What "benchbox upgrade" does, from the dashboard's Upgrade button: the newest BenchBox from the site, settings kept."""
    try:
        latest = urllib.request.urlopen(f'{URL}/VERSION', timeout=20).read().decode().strip()
    except OSError:
        sys.exit("Can't reach kellysworkbench.com to look for a new BenchBox. Try again later.")
    if latest == VERSION:
        print(f'You already have the newest BenchBox ({VERSION}).')
        return
    print(f'Getting BenchBox {latest}. You have {VERSION}.', flush=True)
    data = urllib.request.urlopen(f'{URL}/benchbox.tar.gz', timeout=300).read()
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(f'{S}/app', filter='data')
    if subprocess.run(['docker', 'build', '-q', '-t', 'benchbox', f'{S}/app'], stdout=subprocess.DEVNULL).returncode:
        sys.exit('Building the new BenchBox failed. Nothing else changed.')
    print('Starting your apps with the new BenchBox...', flush=True)
    # the new version starts the apps itself, so its own compose.yml is used
    r = subprocess.run(['docker', 'run', '--rm', '--network', 'host', '-v', '/var/run/docker.sock:/var/run/docker.sock',
                        '-v', f'{S}:{S}', '-e', f"TZ={os.environ.get('TZ', 'UTC')}", '-e', f'BENCHBOX_URL={URL}', 'benchbox', 'up'])
    if r.returncode:
        sys.exit('The new BenchBox is installed, but starting the apps failed. On your server, run: benchbox up')
    print(f'BenchBox {latest} is installed.')


# ---------- the dashboard's buttons ----------
# The dashboard has no Docker access of its own. When someone presses a button and gives the BenchBox password,
# it asks benchbox-updates (here) to run that job in a container of its own, so the job keeps going while
# "update" or "restore" restarts the dashboard and this container.
JOBS = {'update': ['update'], 'upgrade': ['selfupgrade'], 'backup': ['backup'], 'restore': ['restore'], 'status': ['status']}


def job(action, name=''):
    if action not in JOBS:
        return 400, 'Unknown job'
    if action == 'restore' and not re.fullmatch(r'\d{4}-\d\d-\d\d-\d{6}', name):
        return 400, 'Pick a backup'
    r = subprocess.run(['docker', 'inspect', '-f', '{{.State.Running}}', 'benchbox-job'], capture_output=True, text=True)
    if r.stdout.strip() == 'true':
        return 409, 'Another job is still running'
    subprocess.run(['docker', 'rm', '-f', 'benchbox-job'], capture_output=True)
    os.makedirs(f'{S}/jobs', exist_ok=True)
    for n in ('job.log', 'job.exit'):
        if os.path.exists(f'{S}/jobs/{n}'):
            os.remove(f'{S}/jobs/{n}')
    with open(f'{S}/jobs/job.json', 'w') as f:
        json.dump({'action': action, 'name': name, 'started': int(time.time())}, f)
    args = ' '.join(shlex.quote(a) for a in JOBS[action] + ([name] if name else []))
    sh = f'python3 -u /app/benchbox.py {args} > {S}/jobs/job.log 2>&1; echo $? > {S}/jobs/job.exit'
    r = subprocess.run(['docker', 'run', '-d', '--rm', '--name', 'benchbox-job', '--network', 'host',
                        '-v', '/var/run/docker.sock:/var/run/docker.sock', '-v', f'{S}:{S}',
                        '-e', f"TZ={os.environ.get('TZ', 'UTC')}", '-e', f'BENCHBOX_URL={URL}', '-e', 'BENCHBOX_SURE=1',
                        '--entrypoint', 'sh', 'benchbox', '-c', sh], capture_output=True, text=True)
    return (200, 'Started') if r.returncode == 0 else (500, r.stderr.strip()[:300] or 'Could not start the job')


class Runner(BaseHTTPRequestHandler):  # only reachable inside BenchBox's own network, and only with the key
    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            key = load().get('RUNNER_KEY', '')
            code, text = (job(str(body.get('action', '')), str(body.get('name', '')))
                          if key and secrets.compare_digest(self.headers.get('X-Key', ''), key) else (403, 'Wrong key'))
        except (ValueError, OSError) as x:
            code, text = 500, str(x)[:300]
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'message': text}).encode())

    def log_message(self, *a):
        pass


def profiles(op, app):
    if app not in OPTIONAL:
        sys.exit('Optional apps: ' + ' '.join(OPTIONAL))
    e = load()
    p = [a for a in e.get('COMPOSE_PROFILES', '').split(',') if a and a != app] + ([app] if op == 'add' else [])
    e['COMPOSE_PROFILES'] = ','.join(p)
    save(e)


def main(cmd='', app=''):
    if cmd == 'install':
        if not os.path.exists(f'{S}/.env'):
            wizard()
        prepare(load())
        dc('pull', '-q')
        dc('up', '-d', '--quiet-pull', '--remove-orphans')
        wire()
        logins()
        if 'tailscale' in load().get('COMPOSE_PROFILES', '').split(','):
            tailscale()
    elif cmd == 'up':
        prepare(load())
        dc('up', '-d', '--quiet-pull', '--remove-orphans')
    elif cmd == 'update':
        prepare(load())
        dc('pull', '-q')  # download first, so the apps are only stopped for the backup itself
        dc('stop')
        backup('before update')
        dc('up', '-d', '--quiet-pull', '--remove-orphans')
        subprocess.run(['docker', 'image', 'prune', '-f'], stdout=subprocess.DEVNULL)
        u = check()
        if u['benchbox']:
            print(f"BenchBox {u['benchbox']} is out (you have {VERSION}). Get it with: benchbox upgrade")
    elif cmd == 'backup':
        backup()
    elif cmd == 'restore':
        restore(app)
    elif cmd == 'uninstall':
        uninstall()
    elif cmd == 'check':
        u = check()
        print('Updates ready for: ' + ', '.join(u['apps']) if u['apps'] else 'All apps are up to date.')
        if u['benchbox']:
            print(f"BenchBox {u['benchbox']} is out (you have {VERSION}). Get it with: benchbox upgrade")
    elif cmd == 'selfupgrade':
        selfupgrade()
    elif cmd == 'watch':
        watch()
    elif cmd == 'notify':
        e = load()
        if app == 'off':
            e.pop('NTFY_URL', None)
        elif app.startswith('https://'):
            e['NTFY_URL'] = app
        else:
            sys.exit('Usage: benchbox notify https://ntfy.sh/your-own-topic   (or: benchbox notify off)')
        save(e)
        notify('BenchBox will tell you here when updates are ready.')
        print('Saved.' if app != 'off' else 'Phone notifications off.')
    elif cmd == 'wire':
        wire()
    elif cmd == 'enable':
        if app == 'tailscale' and hosttailscale():
            sys.exit("Tailscale is already on this computer, so BenchBox doesn't need its own. Your apps already work away from home.")
        e = load()
        extras(e, {app})
        save(e)
        profiles('add', app)
        prepare(load())
        dc('up', '-d', '--quiet-pull')
        wire()
        if app == 'tailscale':
            tailscale()
        elif app == 'solopool':
            print(f"The solo pool is on. Its node is catching up now; see how far with: benchbox logins\n"
                  f"Point your miners at stratum+tcp://{lanip()}:3333 once it has caught up.")
        elif PORTS[app]:
            print(f"{NICE.get(app, app.title())} is on: http://{lanip()}:{PORTS[app]}   (more: benchbox logins)")
    elif cmd == 'keys':
        for a, v in {**ARRS, 'prowlarr': ('v1',)}.items():
            try:
                k = re.search(r'<ApiKey>(\w+)</ApiKey>', open(f'{S}/config/{a}/config.xml').read()).group(1)
                print(f'{a:10} {k}')
            except (OSError, AttributeError):
                pass
    elif cmd == 'tailscale':
        tailscale()
    elif cmd == 'disable':
        profiles('del', app)
        dc('rm', '-sf', app, *SIDECARS.get(app, []))
    elif cmd == 'status':
        dc('ps', '--format', 'table {{.Name}}\t{{.Status}}')
    elif cmd == 'logins':
        logins()
    else:
        sys.exit('Usage: benchbox install | up | update | upgrade | check | backup | restore [name] | wire | status | logins | keys\n'
                 '       | enable <app> | disable <app> | notify <ntfy url> | tailscale | uninstall')


if __name__ == '__main__':
    main(*sys.argv[1:3])
