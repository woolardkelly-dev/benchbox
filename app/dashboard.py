#!/usr/bin/env python3
"""BenchBox dashboard: one page with every app, the server's health, the VPN, downloads and new media."""
import base64, collections, glob, hmac, json, os, re, ssl, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

S = '/opt/benchbox'
# id, name, profile (None = always installed), address inside the stack, port on the server, what it does, group
APPS = [('jellyfin', 'Jellyfin', 'jellyfin', 'jellyfin:8096', 8096, 'Watch movies, shows and music', 'Watch'),
        ('seerr', 'Seerr', 'seerr', 'seerr:5055', 5055, 'Request movies and shows', 'Watch'),
        ('audiobookshelf', 'Audiobookshelf', 'audiobookshelf', 'audiobookshelf:80', 13378, 'Audiobooks and podcasts', 'Watch'),
        ('navidrome', 'Navidrome', 'navidrome', 'navidrome:4533', 4533, 'Your music, on your phone and in the browser', 'Watch'),
        ('kavita', 'Kavita', 'kavita', 'kavita:5000', 5000, 'Ebooks, comics and manga', 'Watch'),
        ('romm', 'RomM', 'romm', 'romm:8080', 8095, 'Your retro games, in the browser', 'Watch'),
        ('sonarr', 'Sonarr', None, 'sonarr:8989', 8989, 'TV shows', 'Find'),
        ('radarr', 'Radarr', None, 'radarr:7878', 7878, 'Movies', 'Find'),
        ('lidarr', 'Lidarr', 'lidarr', 'lidarr:8686', 8686, 'Music', 'Find'),
        ('bazarr', 'Bazarr', 'bazarr', 'bazarr:6767', 6767, 'Subtitles', 'Find'),
        ('prowlarr', 'Prowlarr', None, 'prowlarr:9696', 9696, 'Search sources', 'Find'),
        ('recyclarr', 'Recyclarr', 'recyclarr', 'recyclarr:7982', 7982, 'Quality settings from the TRaSH Guides', 'Find'),
        ('qbittorrent', 'qBittorrent', None, 'gluetun:8080', 8080, 'Torrents, through the VPN', 'Download'),
        ('sabnzbd', 'SABnzbd', 'sabnzbd', 'sabnzbd:8080', 8085, 'Usenet downloads', 'Download'),
        ('byparr', 'Byparr', None, 'byparr:8191', 8191, 'Gets past Cloudflare checks', 'Download'),
        ('unpackerr', 'Unpackerr', 'unpackerr', 'unpackerr:5656', None, 'Unzips packed downloads', 'Download'),
        ('cleanuparr', 'Cleanuparr', 'cleanuparr', 'cleanuparr:11011', 11011, 'Clears stuck and fake downloads', 'Download'),
        ('immich', 'Immich', 'immich', 'immich:2283', 2283, 'Photo backup from your phones', 'Home'),
        ('vaultwarden', 'Vaultwarden', 'vaultwarden', 'https://vaultwarden:80', 8443, 'Your password manager', 'Home'),
        ('pihole', 'Pi-hole', 'pihole', 'pihole:80', 8053, 'Blocks ads on your network', 'Home'),
        ('nextcloud', 'Nextcloud', 'nextcloud', 'nextcloud:80', 8090, 'Your files, calendars and contacts', 'Home'),
        ('home-assistant', 'Home Assistant', 'home-assistant', 'LAN:8123', 8123, 'Your smart home', 'Home'),
        ('uptime-kuma', 'Uptime Kuma', 'uptime-kuma', 'uptime-kuma:3001', 3001, 'Tells you when a site goes down', 'Home'),
        ('paperless', 'Paperless-ngx', 'paperless', 'paperless:8000', 8010, 'Your paperwork, filed and searchable', 'Home'),
        ('stirling-pdf', 'Stirling PDF', 'stirling-pdf', 'stirling-pdf:8080', 8070, 'PDF tools in the browser', 'Home'),
        ('dozzle', 'Dozzle', 'dozzle', 'dozzle:8080', 9999, "Every app's log, live", 'Home'),
        ('minersentinel', 'MinerSentinel', 'minersentinel', 'minersentinel:80', 3080, 'Watches your miners', 'Mine'),
        ('solopool', 'Solo pool', 'solopool', 'bchn:8332', None, 'Your own Bitcoin Cash pool and node', 'Mine'),
        ('tailscale', 'Tailscale', 'tailscale', None, None, 'Opens your apps away from home', 'Home')]
SELF = ssl.create_default_context()
SELF.check_hostname, SELF.verify_mode = False, ssl.CERT_NONE  # Vaultwarden's own certificate, made by benchbox
HERE = os.path.dirname(__file__)
PAGE = open(os.path.join(HERE, 'dashboard.html'), 'rb').read().replace(b'data-app=""', b'data-app="live"', 1)
FILES = {'/' + n: (open(os.path.join(HERE, n), 'rb').read(), t) for n, t in (
    ('manifest.webmanifest', 'application/manifest+json'), ('icon.svg', 'image/svg+xml'),
    ('icon-192.png', 'image/png'), ('icon-512.png', 'image/png'))}
cpu = {'pct': 0, 'hist': collections.deque(maxlen=72)}  # 6 minutes of 5-second readings


def env():
    try:
        with open(f'{S}/.env') as f:
            return {k: v.strip().strip("'") for k, v in (l.rstrip('\n').split('=', 1) for l in f if '=' in l)}
    except OSError:
        return {}


def get(url, headers=None, data=None, timeout=4):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout, context=SELF if url.startswith('https://vaultwarden') else None) as r:
        return r.read(), r.headers


def getj(url, **kw):
    return json.loads(get(url, **kw)[0])


def up(addr):
    try:
        get(addr if '://' in addr else f'http://{addr}/', timeout=3)
    except urllib.error.HTTPError:
        pass  # any answer means it's running
    except OSError:
        return False
    return True


def cpu_loop():  # the whole server's CPU, sampled every 5 seconds
    def read():
        f = [int(x) for x in open('/proc/stat').readline().split()[1:]]
        return sum(f), f[3] + f[4]
    t0, i0 = read()
    while True:
        time.sleep(5)
        t1, i1 = read()
        cpu['pct'] = round(100 * (1 - (i1 - i0) / max(t1 - t0, 1)))
        cpu['hist'].append(cpu['pct'])
        t0, i0 = t1, i1


def system():
    m = dict(re.findall(r'(\w+):\s+(\d+)', open('/proc/meminfo').read()))
    d = os.statvfs('/data')
    return dict(cpu=cpu['pct'], cpu_hist=list(cpu['hist']), cores=os.cpu_count(),
                mem_used=(int(m['MemTotal']) - int(m['MemAvailable'])) * 1024, mem_total=int(m['MemTotal']) * 1024,
                disk_free=d.f_bavail * d.f_frsize, disk_total=d.f_blocks * d.f_frsize)


def vpn(e):
    h = {'X-API-Key': e.get('GLUETUN_KEY', '')}
    v = {'provider': e.get('VPN_PROVIDER', ''), 'type': e.get('VPN_TYPE', ''), 'on': False,
         'want': e.get('SERVER_REGIONS') or e.get('SERVER_COUNTRIES') or e.get('WG_ENDPOINT_IP') or ''}
    if v['provider'] == 'custom':
        v['provider'] = 'Your own server'
    try:
        ip = getj('http://gluetun:8000/v1/publicip/ip', headers=h)
        v.update(on=bool(ip.get('public_ip')), ip=ip.get('public_ip', ''), host=ip.get('organization', ''),
                 place=', '.join(x for x in (ip.get('city'), ip.get('region'), ip.get('country')) if x))
    except (OSError, ValueError):
        return v
    for path in ('/v1/portforward', '/v1/openvpn/portforwarded'):
        try:
            v['port'] = getj('http://gluetun:8000' + path, headers=h).get('port') or 0
            break
        except (OSError, ValueError):
            pass
    if not v.get('port') and e.get('VPN_PORT', '').isdigit():  # a port you opened on your own VPN server
        v['port'] = int(e['VPN_PORT'])
    return v


def torrents(e):
    try:
        _, hd = get('http://gluetun:8080/api/v2/auth/login', headers={'Referer': 'http://gluetun:8080'},
                    data=urllib.parse.urlencode({'username': e['ADMIN_USER'], 'password': e['ADMIN_PASS']}).encode())
        c = {'Cookie': (hd.get('Set-Cookie') or '').split(';')[0]}
        t = getj('http://gluetun:8080/api/v2/transfer/info', headers=c)
        active = getj('http://gluetun:8080/api/v2/torrents/info?filter=downloading', headers=c)
        prefs = getj('http://gluetun:8080/api/v2/app/preferences', headers=c)
        # connected = peers can reach the port, firewalled = they can't, disconnected = no network
        return dict(down=t['dl_info_speed'], up=t['up_info_speed'], active=len(active),
                    listen=prefs.get('listen_port'), reach=t.get('connection_status', ''))
    except (OSError, ValueError, KeyError):
        return None


def usenet(e):
    try:
        key = re.search(r'^api_key = (\w+)', open(f'{S}/config/sabnzbd/sabnzbd.ini').read(), re.M).group(1)
        q = getj(f'http://sabnzbd:8080/api?mode=queue&output=json&apikey={key}')['queue']
        return dict(down=float(q['kbpersec']) * 1024, active=int(q['noofslots']))
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def key(app, file='config.xml', pattern=r'<ApiKey>(\w+)</ApiKey>'):
    try:
        return re.search(pattern, open(f'{S}/config/{app}/{file}').read(), re.M).group(1)
    except (OSError, AttributeError):
        return ''


ARR = {'sonarr': ('sonarr:8989', 'v3'), 'radarr': ('radarr:7878', 'v3'), 'lidarr': ('lidarr:8686', 'v1'),
       'prowlarr': ('prowlarr:9696', 'v1')}


def arr(app, path):
    addr, ver = ARR[app]
    return getj(f'http://{addr}/api/{ver}/{path}', headers={'X-Api-Key': key(app)})


def total(app, path):
    return arr(app, path + ('&' if '?' in path else '?') + 'pageSize=1').get('totalRecords', 0)


PH = {}
KV = {}


def kavita(e):  # Kavita's API with a reused sign-in, signing in again when it lapses
    for _ in range(2):
        if not KV.get('token'):
            KV['token'] = getj('http://kavita:5000/api/account/login', data=json.dumps(
                {'username': e['ADMIN_USER'], 'password': e['ADMIN_PASS']}).encode(),
                headers={'Content-Type': 'application/json'})['token']
        try:
            return getj('http://kavita:5000/api/stats/server/stats', headers={'Authorization': 'Bearer ' + KV['token']})
        except urllib.error.HTTPError as x:
            if x.code != 401:
                raise
            KV.clear()


def pihole(path, e):  # Pi-hole's API with one reused session (it allows only a few at a time)
    for _ in range(2):
        if not PH.get('sid'):
            a = getj('http://pihole:80/api/auth', data=json.dumps({'password': e.get('ADMIN_PASS', '')}).encode(),
                     headers={'Content-Type': 'application/json'})
            PH['sid'] = a['session']['sid']
        try:
            return getj('http://pihole:80/api/' + path, headers={'X-FTL-SID': PH['sid']})
        except urllib.error.HTTPError as x:
            if x.code != 401:
                raise
            PH.clear()


def tailscale(e):  # Tailscale runs on the server's own network, so its health check is at the server's address
    try:
        get(f"http://{e.get('LAN_IP', '127.0.0.1')}:9002/healthz", timeout=3)
        return True, 'Connected', [['From', 'Anywhere', 'text']]
    except urllib.error.HTTPError:
        return True, 'Sign in', [['Run', 'benchbox tailscale', 'text']]
    except OSError:
        return False, None, []


def backups():
    """When the newest backup was made, how many are kept, and their names for the Restore button."""
    have = sorted(glob.glob(f'{S}/backups/benchbox-*.tar.gz'))
    return dict(last=int(os.path.getmtime(have[-1])) if have else None, count=len(have),
                names=[os.path.basename(h)[9:-7] for h in reversed(have)])


def job():
    """The last job a button started, and what it printed."""
    try:
        j = json.load(open(f'{S}/jobs/job.json'))
    except (OSError, ValueError):
        return None
    try:
        log = open(f'{S}/jobs/job.log', errors='replace').read()[-12000:]
    except OSError:
        log = ''
    try:
        j['exit'] = int(open(f'{S}/jobs/job.exit').read().strip())
    except (OSError, ValueError):
        j['exit'] = None  # still running
    j['log'] = log
    return j


def run(body):
    """A button press: checks the BenchBox password, then asks benchbox-updates to run the job."""
    e = env()
    if not hmac.compare_digest(str(body.get('password', '')).encode(), e.get('ADMIN_PASS', '').encode()) or not e.get('ADMIN_PASS'):
        time.sleep(2)  # slows down guessing
        return 403, {'message': "That password isn't right. Type benchbox logins on your server to see it."}
    req = urllib.request.Request('http://benchbox-updates:8899/run', json.dumps(
        {'action': body.get('action', ''), 'name': body.get('name', '')}).encode(),
        {'Content-Type': 'application/json', 'X-Key': e.get('RUNNER_KEY', '')}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as x:
        return x.code, json.loads(x.read() or b'{}')
    except OSError:
        return 503, {'message': "BenchBox's update helper isn't answering. Wait a minute and try again."}


def updates():
    try:
        with open(f'{S}/updates.json') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def miners(e):  # straight from each miner's own AxeOS page, the way MinerSentinel reads them
    ips = [x for x in e.get('MINERS', '').split(',') if x]
    def one(ip):
        try:
            return getj(f'http://{ip}/api/system/info', timeout=3)
        except (OSError, ValueError):
            return None
    with ThreadPoolExecutor(max(1, len(ips))) as ex:
        got = [x for x in ex.map(one, ips) if x]
    return ips, got


def node(e):  # the solo pool's node: how far it has caught up
    body = json.dumps({'method': 'getblockchaininfo', 'params': [], 'id': 1}).encode()
    auth = base64.b64encode(f"benchbox:{e.get('BCH_RPC_PASS', '')}".encode()).decode()
    return getj('http://bchn:8332/', data=body, headers={'Authorization': 'Basic ' + auth, 'Content-Type': 'application/json'})['result']


def hashrate(gh):  # GH/s in the biggest unit that reads well
    return f'{gh / 1000:.2f} TH/s' if gh >= 1000 else f'{gh:.0f} GH/s'


def stats(app, e):
    """A few numbers for each app's status box, as [label, value, kind]."""
    try:
        if app == 'minersentinel':
            ips, got = miners(e)
            if not ips:
                return []
            return [['Miners', f'{len(got)} of {len(ips)}', 'text'],
                    ['Hashrate', hashrate(sum(float(x.get('hashRate') or 0) for x in got)), 'text']]
        if app == 'solopool':
            n = node(e)
            out = [['Node', 'Caught up' if not n.get('initialblockdownload') else f"{100 * n.get('verificationprogress', 0):.1f}%", 'text']]
            try:  # ckpool's own status file: miners connected, then the pool's hashrate
                lines = [json.loads(l) for l in open(f'{S}/config/ckpool/logs/pool/pool.status')]
                out += [['Miners', lines[0].get('Workers', 0), 'num'], ['Hashrate', lines[1].get('hashrate5m', '0') + 'H/s', 'text']]
            except (OSError, ValueError, IndexError):
                pass
            return out
        if app == 'pihole':
            q = pihole('stats/summary', e)['queries']
            return [['Blocked today', q['blocked'], 'num'], ['Of all', f"{q['percent_blocked']:.0f}%", 'text']]
        if app == 'sonarr':
            return [['Shows', len(arr(app, 'series')), 'num'], ['Missing', total(app, 'wanted/missing'), 'warn'],
                    ['Queued', total(app, 'queue'), 'num']]
        if app == 'radarr':
            m = arr(app, 'movie')
            return [['Movies', len(m), 'num'],
                    ['Missing', sum(1 for x in m if x.get('monitored') and not x.get('hasFile') and x.get('isAvailable')), 'warn'],
                    ['Queued', total(app, 'queue'), 'num']]
        if app == 'lidarr':
            return [['Artists', len(arr(app, 'artist')), 'num'], ['Missing', total(app, 'wanted/missing'), 'warn'],
                    ['Queued', total(app, 'queue'), 'num']]
        if app == 'prowlarr':
            ix = arr(app, 'indexer')
            failing = [x for x in arr(app, 'indexerstatus') if x.get('disabledTill')]
            return [['Indexers', sum(1 for x in ix if x.get('enable')), 'num'], ['Failing', len(failing), 'bad']]
        if app == 'bazarr':
            k = key('bazarr', 'config/config.yaml', r'^\s*apikey:\s*["\']?(\w+)')
            b = getj('http://bazarr:6767/api/badges', headers={'X-API-KEY': k})
            return [['Episode subs', b.get('episodes', 0), 'warn'], ['Movie subs', b.get('movies', 0), 'warn']]
        if app == 'seerr':
            k = json.load(open(f'{S}/config/seerr/settings.json')).get('main', {}).get('apiKey', '')
            c = getj('http://seerr:5055/api/v1/request/count', headers={'X-Api-Key': k})
            return [['Pending', c.get('pending', 0), 'warn'], ['Requests', c.get('total', 0), 'num']]
        if app == 'navidrome':  # the Subsonic API that Navidrome's phone apps use
            q = urllib.parse.urlencode(dict(u=e['ADMIN_USER'], p='enc:' + e['ADMIN_PASS'].encode().hex(), v='1.16.1', c='benchbox', f='json'))
            s = getj(f'http://navidrome:4533/rest/getScanStatus?{q}')['subsonic-response']['scanStatus']
            return [['Songs', s.get('count', 0), 'num']] + ([['Now', 'Scanning', 'text']] if s.get('scanning') else [])
        if app == 'kavita':
            k = kavita(e)
            return [['Series', k.get('seriesCount', 0), 'num'], ['Files', k.get('totalFiles', 0), 'num']]
        if app == 'jellyfin':
            c = jf('/Items/Counts')
            return [['Movies', c.get('MovieCount', 0), 'num'], ['Shows', c.get('SeriesCount', 0), 'num'],
                    ['Albums', c.get('AlbumCount', 0), 'num']]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return []


def coming(on):
    """What's due in the next 7 days, from Sonarr, Radarr and Lidarr's calendars."""
    start, end = time.strftime('%Y-%m-%d'), time.strftime('%Y-%m-%d', time.localtime(time.time() + 7 * 86400))
    out = []
    for app in ('sonarr', 'radarr', 'lidarr'):
        if app not in on:
            continue
        try:
            for x in arr(app, f'calendar?start={start}&end={end}&includeSeries=true&includeArtist=true'):
                if app == 'sonarr':
                    out.append(dict(kind='Show', when=x.get('airDateUtc', ''), title=x.get('series', {}).get('title', ''),
                                    sub='S%02dE%02d · %s' % (x.get('seasonNumber', 0), x.get('episodeNumber', 0), x.get('title', '')),
                                    have=x.get('hasFile', False)))
                elif app == 'radarr':
                    dates = [(x[k], n) for k, n in (('digitalRelease', 'Digital release'), ('physicalRelease', 'Disc release'),
                                                     ('inCinemas', 'In cinemas')) if x.get(k) and start <= x[k][:10] <= end]
                    when, sub = min(dates) if dates else ('', '')
                    out.append(dict(kind='Movie', when=when, title=x.get('title', ''), sub=sub, have=x.get('hasFile', False)))
                else:
                    out.append(dict(kind='Album', when=x.get('releaseDate', ''), title=x.get('title', ''),
                                    sub=x.get('artist', {}).get('artistName', ''), have=False))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return sorted((x for x in out if x['when']), key=lambda x: x['when'])[:8]


JF = {}


HDR = 'MediaBrowser Client="BenchBox Dashboard", Device="BenchBox", DeviceId="benchbox-dash", Version="1"'


def jf(path, e=None):  # a Jellyfin request as the admin user, signing in again if the token lapsed
    e = e or env()
    for attempt in (1, 2):
        if not JF:
            a = getj('http://jellyfin:8096/Users/AuthenticateByName', data=json.dumps(
                {'Username': e['ADMIN_USER'], 'Pw': e['ADMIN_PASS']}).encode(),
                headers={'Authorization': HDR, 'Content-Type': 'application/json'})
            JF.update(token=a['AccessToken'], user=a['User']['Id'])
        try:
            return getj('http://jellyfin:8096' + path.replace('{user}', JF['user']),
                        headers={'Authorization': f'{HDR}, Token="{JF["token"]}"'})
        except urllib.error.HTTPError as err:
            if err.code == 401 and attempt == 1:
                JF.clear()
                continue
            raise


def latest(e):  # newest movies and shows in Jellyfin
    try:
        items = jf('/Users/{user}/Items/Latest?Limit=8&Fields=ProductionYear&IncludeItemTypes=Movie,Series,MusicAlbum', e)
        return [dict(id=i['Id'], name=i['Name'], year=i.get('ProductionYear'), kind=i['Type']) for i in items]
    except (OSError, ValueError, KeyError):
        return []


def status():
    e = env()
    on = set(e.get('COMPOSE_PROFILES', '').split(',')) | {a[0] for a in APPS if a[2] is None}
    live = [a for a in APPS if a[0] in on and a[3]]
    with ThreadPoolExecutor(2 * len(APPS) + 6) as ex:
        lan = e.get('LAN_IP', '127.0.0.1')  # Home Assistant shares the server's network, so it's at the server's address
        ups = dict(zip([a[0] for a in live], ex.map(up, [a[3].replace('LAN:', lan + ':', 1) for a in live])))
        st = {a[0]: ex.submit(stats, a[0], e) for a in live}
        v, t, g = ex.submit(vpn, e), ex.submit(torrents, e), ex.submit(up, 'gluetun:8000')
        u = ex.submit(usenet, e) if 'sabnzbd' in on else None
        new = ex.submit(latest, e) if 'jellyfin' in on else None
        cal = ex.submit(coming, on)
        ts = ex.submit(tailscale, e) if 'tailscale' in on else None
        v, t = v.result(), t.result()
        if t:  # whether the forwarded port actually reaches qBittorrent
            v['reach'], v['listen'] = t['reach'], t['listen']
        apps = [dict(id='gluetun', name='Gluetun', port=None, about='The VPN your downloads go through', group='Download',
                     on=True, up=v['on'], state='Connected' if v['on'] else 'No VPN' if g.result() else 'Down',
                     stats=[['Server', v.get('place', '').split(',')[0] or '–', 'text'],
                            ['Port', v.get('port') or '–', 'text']])]
        for a in APPS:
            x = dict(id=a[0], name=a[1], port=a[4], about=a[5], group=a[6], on=a[0] in on)
            if x['on'] and a[3]:
                x.update(up=ups[a[0]], stats=st[a[0]].result())
            if x['id'] == 'tailscale' and x['on']:
                x['up'], x['state'], x['stats'] = ts.result()
            if x['id'] == 'qbittorrent' and t:
                x['stats'] = [['Down', t['down'], 'speed'], ['Active', t['active'], 'num']]
            if x['id'] == 'sabnzbd' and u and u.result():
                x['stats'] = [['Down', u.result()['down'], 'speed'], ['Queue', u.result()['active'], 'num']]
            apps.append(x)
        return dict(user=e.get('ADMIN_USER', 'admin'), system=system(), vpn=v,
                    torrents=t, usenet=u and u.result(), latest=new.result() if new else [],
                    coming=cal.result(), apps=apps, updates=updates(), backups=backups())


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/api/run':
            self.send_error(404)
            return
        try:
            n = int(self.headers.get('Content-Length') or 0)
            code, out = run(json.loads(self.rfile.read(n) if 0 < n < 10000 else b'{}'))
        except ValueError:
            code, out = 400, {'message': 'Bad request'}
        body = json.dumps(out).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/api/job':
            body, kind = json.dumps(job()).encode(), 'application/json'
        elif self.path == '/api/status':
            body, kind = json.dumps(status()).encode(), 'application/json'
        elif self.path == '/health':
            body, kind = b'ok', 'text/plain'
        elif self.path in FILES:
            body, kind = FILES[self.path]
        else:
            body, kind = PAGE, 'text/html'
        self.send_response(200)
        self.send_header('Content-Type', f'{kind}; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


threading.Thread(target=cpu_loop, daemon=True).start()
ThreadingHTTPServer(('', 8888), H).serve_forever()
