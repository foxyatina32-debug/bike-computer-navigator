# QA harness for Velokomp: serves index.html from this repo with real Leaflet + leaflet-rotate,
# real Chromium (iPhone viewport, emulated GPS) and mocked external services (map tiles, BRouter, Overpass, Nominatim…).
import asyncio, http.server, threading, os, re, json, base64, sys
import subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
# The app under test: dima/ (the only version). VELO_APP_DIR=<folder> tests another copy.
APP = os.path.normpath(os.path.join(REPO, os.environ.get('VELO_APP_DIR', 'dima')))
SP = os.path.join(HERE, '.cache')          # served root: /libs/... lives here
LIBS = os.path.join(SP, 'libs')
CHROME = os.environ.get('CHROME_PATH', '/opt/pw-browsers/chromium-1194/chrome-linux/chrome')
# 1x1 grey PNG used for every mocked map tile
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPw9vYGAAHbAQe+ZeiyAAAAAElFTkSuQmCC')

def ensure_libs():
    # Leaflet 1.9.4 sources and leaflet-rotate 0.2.8, the same versions index.html loads from the CDN.
    os.makedirs(LIBS, exist_ok=True)
    for name, url, tag in [('leaflet-src', 'https://github.com/Leaflet/Leaflet', 'v1.9.4'), ('lr', 'https://github.com/Raruto/leaflet-rotate', 'v0.2.8')]:
        if not os.path.isdir(os.path.join(LIBS, name)):
            subprocess.run(['git', 'clone', '-q', '--depth', '1', '--branch', tag, url, os.path.join(LIBS, name)], check=True)

def app_html():
    src = open(APP + '/index.html', encoding='utf-8').read()
    # the tag carries integrity / crossorigin (v182) — found by its address
    i = re.search(r'<script src="https://cdn\.jsdelivr\.net/npm/leaflet@1\.9\.4/dist/leaflet\.js"[^>]*></script>', src).start()
    j = src.index('<script>', i); k = src.rindex('</script>')
    main = src[j + len('<script>'):k]
    loader = '''<script type="module">
import * as Lns from '/libs/leaflet-src/src/Leaflet.js';
window.L = Object.assign({}, Lns); for (const k of Object.keys(L)) if (L[k] && L[k][Symbol.toStringTag] === 'Module') L[k] = Object.assign({}, L[k]);
const add = src => new Promise((r, e) => { const s = document.createElement('script'); s.src = src; s.onload = r; s.onerror = e; document.body.appendChild(s); });
await add('/libs/lr/dist/leaflet-rotate.js');
await add('/__main.js');
{ const t = window.toast; window.__lastToasts = ''; window.toast = function (m, ms) { window.__lastToasts += m + ' | '; return t(m, ms); }; }
window.__appReady = true;
</script>'''
    html = src[:i] + loader + src[k + len('</script>'):]
    html = html.replace('https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css', '/libs/leaflet-src/dist/leaflet.css')
    return html, main

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=SP, **k)
    def log_message(s, *a): pass
    def translate_path(s, path):
        if path.startswith('/app/'): return os.path.join(APP, path[5:].split('?')[0])
        fp = super().translate_path(path)
        if not os.path.exists(fp) and os.path.exists(fp + '.js'): return fp + '.js'
        return fp
    def _send(s, body, ctype):
        b = body.encode() if isinstance(body, str) else body
        s.send_response(200); s.send_header('Content-Type', ctype); s.send_header('Content-Length', str(len(b))); s.send_header('Cache-Control', 'no-store'); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        p = s.path.split('?')[0]
        if p in ('/app/', '/app/index.html'): return s._send(app_html()[0], 'text/html; charset=utf-8')
        if p == '/__main.js': return s._send(app_html()[1], 'text/javascript; charset=utf-8')
        if p.endswith('/package.json'): return s._send('export const version="1.9.4";', 'text/javascript')
        return super().do_GET()

def serve(port):
    ensure_libs()
    # the port each test asks for; when another test running at the same time holds it, any free one (tests can run in parallel)
    try: srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), H)
    except OSError: srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}/app/'

# ---- mocked external services (the real ones are not reachable from this sandbox) ----
def enc_poly(pts):
    # Google encoded polyline (precision 5)
    out, plat, plng = [], 0, 0
    for lat, lng in pts:
        for v, prev in ((round(lat * 1e5), plat), (round(lng * 1e5), plng)):
            d = v - prev; d = ~(d << 1) if d < 0 else d << 1
            while d >= 0x20: out.append(chr((0x20 | (d & 0x1f)) + 63)); d >>= 5
            out.append(chr(d + 63))
        plat, plng = round(lat * 1e5), round(lng * 1e5)
    return ''.join(out)

def g_routes(body):
    # Fake Routes API answer: A → corner (turn) → B, densified; a second variant turns the other way.
    o = body['origin']['location']['latLng']; d = body['destination']['location']['latLng']
    a, b = (o['latitude'], o['longitude']), (d['latitude'], d['longitude'])
    out = []
    for k, (corner, man, txt) in enumerate([((b[0], a[1]), 'TURN_RIGHT', 'Поверните направо на улицу Тестовую'), ((a[0], b[1]), 'TURN_LEFT', 'Поверните налево на улицу Запасную')]):
        if k and not body.get('computeAlternativeRoutes'): break
        pts = []
        for p0, p1 in ((a, corner), (corner, b)):
            for t in range(20): pts.append((p0[0] + (p1[0] - p0[0]) * t / 20, p0[1] + (p1[1] - p0[1]) * t / 20))
        pts.append(b)
        out.append({'distanceMeters': 1000 + k * 50, 'duration': f'{300 + k * 20}s', 'polyline': {'encodedPolyline': enc_poly(pts)},
                    'legs': [{'steps': [{'startLocation': {'latLng': {'latitude': a[0], 'longitude': a[1]}}, 'navigationInstruction': {'maneuver': 'DEPART', 'instructions': 'Двигайтесь на север'}},
                                        {'startLocation': {'latLng': {'latitude': corner[0], 'longitude': corner[1]}}, 'navigationInstruction': {'maneuver': man, 'instructions': txt + '\nВпереди светофор'}}]}]})
    return {'routes': out}

class Mocks:
    def __init__(s): s.calls = []; s.fail = set(); s.brouter = None; s.overpass = None; s.pages = {}; s.gerr = None; s.bodies = []; s.nominatim = None; s.photon = None; s.wk = None; s.gemini = None
    async def handle(s, route):
        u = route.request.url; s.calls.append(u)
        host = re.sub(r'^https?://([^/]+).*', r'\1', u)
        if '127.0.0.1' in host: return await route.continue_()
        if any(f in u for f in s.fail): return await route.abort('failed')
        if s.wk and 'wk.test.workers.dev' in host:
            st, body, hdr = s.wk(route.request)
            return await route.fulfill(status=st, body=body if isinstance(body, (bytes, str)) else json.dumps(body), headers={'Access-Control-Allow-Origin': '*', 'Access-Control-Expose-Headers': 'X-Final-URL', **hdr})
        if 'cdn.jsdelivr.net/npm/@fontsource/' in u:   # Roboto / JetBrains Mono of the Google-style looks: no network here, an empty stylesheet
            return await route.fulfill(body='/* font stub */', content_type='text/css', headers={'Access-Control-Allow-Origin': '*'})
        if 'generativelanguage.googleapis.com' in u:   # v211: the AI helper (Gemini); s.gemini(url, headers, body) → (status, json)
            body = json.loads(route.request.post_data or '{}'); s.bodies.append((u, dict(route.request.headers), body))
            st, js = s.gemini(u, dict(route.request.headers), body) if s.gemini else (404, {'error': {'code': 404, 'message': 'no mock', 'status': 'NOT_FOUND'}})
            return await route.fulfill(status=st, json=js, headers={'Access-Control-Allow-Origin': '*'})
        if 'routes.googleapis.com' in u:
            body = json.loads(route.request.post_data or '{}'); s.bodies.append((u, dict(route.request.headers), body))
            if s.gerr: return await route.fulfill(status=s.gerr[0], json=s.gerr[1], headers={'Access-Control-Allow-Origin': '*'})
            return await route.fulfill(json=g_routes(body), headers={'Access-Control-Allow-Origin': '*'})
        if 'places:searchNearby' in u:
            body = json.loads(route.request.post_data or '{}'); s.bodies.append((u, dict(route.request.headers), body))
            c = body['locationRestriction']['circle']['center']; la, lo = c['latitude'], c['longitude']
            pl = [{'id': f'p{k}{la:.3f}', 'displayName': {'text': n}, 'location': {'latitude': la + dy, 'longitude': lo + dx}, 'primaryType': t, 'regularOpeningHours': {'openNow': op}, 'formattedAddress': 'Тестовая 1'}
                  for k, (n, t, dy, dx, op) in enumerate([('Велосклад', 'bicycle_store', .004, .002, True), ('AM:PM', 'convenience_store', -.003, .004, True), ('Паз', 'gas_station', .006, -.003, False)])]
            return await route.fulfill(json={'places': pl}, headers={'Access-Control-Allow-Origin': '*'})
        if 'places.googleapis.com' in u:
            s.bodies.append((u, dict(route.request.headers), json.loads(route.request.post_data or '{}')))
            return await route.fulfill(json={'places': [{'displayName': {'text': 'Парк Яркон'}, 'formattedAddress': 'Тель-Авив, Израиль', 'location': {'latitude': 32.1, 'longitude': 34.81}}]}, headers={'Access-Control-Allow-Origin': '*'})
        if 'api.open-meteo.com/v1/elevation' in u:
            n = len(re.search(r'latitude=([^&]+)', u).group(1).split(','))
            return await route.fulfill(json={'elevation': [50 + i * 0.5 for i in range(n)]}, headers={'Access-Control-Allow-Origin': '*'})
        if 'tile.googleapis.com/v1/createSession' in u:
            return await route.fulfill(json={'session': 'sess1', 'expiry': '9999999999'}, headers={'Access-Control-Allow-Origin': '*'})
        if 'tile.googleapis.com/tile/v1/viewport' in u:
            return await route.fulfill(json={'copyright': 'Map data ©2026 Google'}, headers={'Access-Control-Allow-Origin': '*'})
        if 'brouter.de' in u:
            if s.brouter: return await route.fulfill(json=s.brouter(u), headers={'Access-Control-Allow-Origin': '*'})
            ll = re.search(r'lonlats=([^&]+)', u).group(1).replace('%7C', '|')
            pts = [list(map(float, x.split(','))) for x in ll.split('|')]
            coords = []
            for a, b in zip(pts, pts[1:]):
                for t in range(10): coords.append([a[0] + (b[0]-a[0])*t/10, a[1] + (b[1]-a[1])*t/10, 50 + t])
            coords.append([pts[-1][0], pts[-1][1], 60])
            msgs = [["Longitude","Latitude","Elevation","Distance","CostPerKm","ElevCost","TurnCost","NodeCost","InitialCost","WayTags","NodeTags","Time","Energy"],
                    [str(pts[0][0]), str(pts[0][1]), "50", "1000", "0","0","0","0","0","highway=residential surface=asphalt","","0","0"]]
            return await route.fulfill(json={"type":"FeatureCollection","features":[{"type":"Feature","properties":{"track-length":"1000","filtered ascend":"10","messages":msgs},"geometry":{"type":"LineString","coordinates":coords}}]}, headers={'Access-Control-Allow-Origin': '*'})
        if 'nominatim' in u and '/reverse' in u:
            ru = 'accept-language=ru' in u
            return await route.fulfill(json={'address': {'road': 'Тестовая улица' if ru else 'Test Street', 'city': 'Петах-Тиква' if ru else 'Petah Tikva'}}, headers={'Access-Control-Allow-Origin': '*'})
        if 'nominatim' in u:
            if s.nominatim: return await route.fulfill(json=s.nominatim(u), headers={'Access-Control-Allow-Origin': '*'})
            return await route.fulfill(json=[{"lat":"32.0853","lon":"34.7818","display_name":"Тель-Авив, Израиль","name":"Тель-Авив"}], headers={'Access-Control-Allow-Origin': '*'})
        if 'photon.komoot.io' in u:
            return await route.fulfill(json=s.photon(u) if s.photon else {'type': 'FeatureCollection', 'features': []}, headers={'Access-Control-Allow-Origin': '*'})
        if 'overpass' in u:
            # v210: with the CORS header the real services send — WebKit (Safari) drops a cross-site answer without it (Chromium let it pass)
            return await route.fulfill(json=s.overpass(u) if s.overpass else {"elements": []}, headers={'Access-Control-Allow-Origin': '*'})
        if 'routing.openstreetmap.de/routed-' in u:
            return await route.fulfill(json={"code":"Ok","routes":[{"distance":1500,"geometry":{"type":"LineString","coordinates":[[34.88,32.09],[34.89,32.095],[34.9,32.1]]},"legs":[{"steps":[]}]}]}, headers={'Access-Control-Allow-Origin': '*'})
        for k, v in s.pages.items():
            if k in u: return await route.fulfill(body=v[0], content_type=v[1], headers={'Access-Control-Allow-Origin': '*'})
        if re.search(r'\.(png|jpg|jpeg)(\?|$)|/tile/|tiles?\.|Tiles/|mtbTiles|2dtiles', u):
            return await route.fulfill(body=PNG, content_type='image/png', headers={'Access-Control-Allow-Origin': '*'})
        return await route.fulfill(status=404, body='')

WEBKIT = os.environ.get('VELO_BROWSER') == 'webkit'
async def launch(p, **opts):
    # v175: WebKit gets a profile on disk, as Safari on the phone has: Playwright's default WebKit context keeps nothing — the
    # saved offline tiles (Cache Storage) were gone after a reload, so the offline-map check saw a blank map that a phone never
    # shows. Returns (closable, context); `closable.close()` ends it either way.
    if WEBKIT:
        import tempfile
        ctx = await p.webkit.launch_persistent_context(tempfile.mkdtemp(prefix='velo-wk-'), **opts)
        return ctx, ctx
    b = await p.chromium.launch(executable_path=CHROME if os.path.exists(CHROME) else None)
    return b, await b.new_context(**opts)
# WebKit cannot play a refused location (with the permission taken away it times out instead): there the refusal is played
# by the page itself — geo_deny / geo_allow switch it (in Chromium they take / give the real permission)
GEO_WRAP = """(() => { const g = navigator.geolocation; if (!g) return; const w = g.watchPosition.bind(g), c = g.getCurrentPosition.bind(g), cw = g.clearWatch.bind(g);
  const E = () => ({ code: 1, message: 'User denied Geolocation', PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 }); let k = 1e6;
  g.watchPosition = (ok, err, o) => { if (window.__geoDeny) { setTimeout(() => err && err(E()), 30); return ++k; } const id = w(p => { if (!window.__geoDeny) ok(p); }, e => err && err(window.__geoDeny ? E() : e), o);
    c(p => { if (!window.__geoDeny) ok(p); }, () => {}, { maximumAge: 0, timeout: 8000 });   // the first fix at once, as a phone gives it (WebKit waits for a change)
    return id; };
  g.getCurrentPosition = (ok, err, o) => { if (window.__geoDeny) { setTimeout(() => err && err(E()), 30); return; } c(ok, err, o); };
  g.clearWatch = id => { if (id <= 1e6) cw(id); };
  if (navigator.permissions) { const q = navigator.permissions.query.bind(navigator.permissions); navigator.permissions.query = d => d && d.name === 'geolocation' && window.__geoDeny ? Promise.resolve({ state: 'denied', onchange: null }) : q(d); } })()"""
async def geo_deny(ctx, pg):
    if WEBKIT: await pg.evaluate("window.__geoDeny = true")
    else: await ctx.clear_permissions()
async def geo_allow(ctx, pg):
    await ctx.grant_permissions(['geolocation'])
    if WEBKIT:
        await pg.evaluate("window.__geoDeny = false")
        # WebKit sends a position only when it changes; a phone keeps sending — the next fixes arrive (a hair apart) as the test
        # asks for the location again
        la, lo = getattr(ctx, '_velo_geo', (32.09, 34.88))
        async def nudge():
            for k in range(1, 9):
                await asyncio.sleep(0.4)
                try: await ctx.set_geolocation({'latitude': la + (k % 2) * 1e-6, 'longitude': lo, 'accuracy': 5})
                except Exception: return
        asyncio.ensure_future(nudge())
UI2 = os.environ.get('VELO_UI2') == '1'
# the buttons of a ride in the view being tested: pause / go on, stop (the new view: held for a second)
async def press_pause(pg): await pg.click('#u2-pause' if UI2 else '#c-play')
async def press_stop(pg):
    if UI2: await pg.click('#u2-stop', delay=1300)
    else: await pg.click('#c-stop')
async def open_app(p, url, mocks, viewport=(390, 844), geo=(32.09, 34.88), storage=None, sw=False, locale='ru-RU', old=False):   # old: the test is about the old screens, whatever VELO_UI2 says
    # VELO_BROWSER=webkit runs the same test in WebKit — the engine of Safari on iPhone (GitHub: the «WebKit» group)
    opts = dict(viewport={'width': viewport[0], 'height': viewport[1]}, device_scale_factor=2, is_mobile=True, has_touch=True,
                user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1',
                geolocation={'latitude': geo[0], 'longitude': geo[1], 'accuracy': 5}, permissions=['geolocation'],
                service_workers='allow' if sw else 'block', accept_downloads=True, locale=locale)
    b, ctx = await launch(p, **opts)
    if storage: await ctx.add_init_script('(' + json.dumps(storage) + ').forEach(([k,v])=>{ if(!localStorage.getItem(k)) localStorage.setItem(k,v) })')
    # Settings groups all unfolded, so tests can reach every control (a test can preset velo:sgrp itself).
    await ctx.add_init_script("if(!localStorage.getItem('velo:sgrp')) localStorage.setItem('velo:sgrp', JSON.stringify(['ride','map','off','data','adv','about']))")
    # «Перед выездом» (v130) is a dialog over the map at the start of a route: off unless a test turns it on (tests/preride.py).
    # The search bar on top (v143, every look) moves the top buttons and takes «+ Маршрут» and 🎤: off unless a test turns it
    # on (tests/gmsearch.py, tests/audit142.py, tests/screens.py), so the older tests keep the layout they were written for.
    await ctx.add_init_script("try { const k = 'velo:settings', v = JSON.parse(localStorage.getItem(k) || '{}'); let ch = false; if (!('preRide' in v)) { v.preRide = false; ch = true; } if (!('gsearch' in v)) { v.gsearch = false; ch = true; } if (ch) localStorage.setItem(k, JSON.stringify(v)); } catch (e) {}")
    # v207: VELO_UI2=1 runs any test with the new screens («Новый вид») — to check they break nothing
    if UI2 and not old: await ctx.add_init_script("localStorage.setItem('velo:ui2force', 'true')")
    if WEBKIT: await ctx.add_init_script(GEO_WRAP)
    # v228: the app checks the fingerprint of MapLibre; a short stand-in of a test cannot have the real one (tests with the real file, as nav3d.py, and v228.py keep the check on)
    st = mocks.pages.get('maplibre-gl@5.24.0/dist/maplibre-gl.js')
    if st and len(st[0]) < 100000: await ctx.add_init_script("Object.defineProperty(HTMLScriptElement.prototype, 'integrity', { configurable: true, set() {}, get() { return ''; } })")
    ctx._velo_geo = geo
    await ctx.route('**/*', mocks.handle)
    pg = await ctx.new_page()
    log = {'errors': [], 'console': []}
    pg.on('pageerror', lambda e: log['errors'].append(str(e)))
    pg.on('console', lambda m: log['console'].append((m.type, m.text)) if m.type in ('error', 'warning') else None)
    await pg.goto(url); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(800)
    return b, ctx, pg, log
