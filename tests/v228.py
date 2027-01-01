# v228 — the other corrections of the audits of builds 226 and 227 (the last one by the documentation of the libraries). D-06: an app killed right after
# a ride is saved does not bring it back a second time. D-07: the app opened twice during a ride. D-08: an unknown height is not 0 m. D-09: a silent proxy.
# D-10: different settings changed on two phones are both kept. D-11 / D-15: one offline copy of the page. D-12 … D-23: small ones. Map files: memory.
# Run: python3 tests/v228.py [ride tabs files link settings sw small life libs mb]
import asyncio, io, json, os, re, shutil, sys, tempfile, zipfile
os.environ.setdefault('PW_EXPERIMENTAL_SERVICE_WORKER_NETWORK_EVENTS', '1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness
from harness import *
from account import Firebase, phone, synced
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
READY = 'window.__appReady === true'
TRK = "Array.from({ length: 60 }, (_, i) => [32.09 + i * 1e-4, 34.88, 50, Date.now() - 600000 + i * 5000])"
async def opened(p, port, m=None, **o):
    b, ctx, pg, log = await open_app(p, serve(port), m or Mocks(), **o); await pg.wait_for_function('!!GPS.fix'); return b, ctx, pg, log

async def ride(p):
    b, ctx, pg, log = await opened(p, 9801)
    put = "Ride.start(); Ride.track = " + TRK + "; Ride.dist = 660; Ride.movingMs = 290000; Ride.persist()"; rides = "DB.all('rides').then(r => r.length)"
    await pg.evaluate(put); await pg.evaluate("(() => { const d = DB.del; DB.del = (s, k) => s === 'kv' && k === 'currentRide' ? new Promise(() => {}) : d.call(DB, s, k); Ride.stop(true); })(); 0")
    await pg.wait_for_timeout(1000); n1 = await pg.evaluate(rides); await pg.reload(); await pg.wait_for_function(READY); await pg.wait_for_timeout(1500)
    st = await pg.evaluate('Ride.status'); dr = await pg.evaluate("DB.get('kv', 'currentRide').then(r => !!r)")
    check('6.1 the app killed right after the ride is saved: it is not brought back as unfinished', n1 == 1 and st == 'idle' and not dr and await pg.evaluate(rides) == 1, (n1, st, dr))
    await pg.evaluate(put); await pg.reload(); await pg.wait_for_function(READY); await pg.wait_for_timeout(1500); st = await pg.evaluate('[Ride.status, Ride.track.length]')
    await pg.evaluate('Ride.stop(true)'); check('6.2 a ride that was not finished is still brought back and saved once', st[0] != 'idle' and st[1] >= 60 and await pg.evaluate(rides) == 2, (st, await pg.evaluate(rides)))
    await pg.evaluate("DB.put('kv', { id: 'currentRide', v: { status: 'paused', savedAt: Date.now(), startTs: Date.now() - 6e5, movingMs: 1000, dist: 660, max: 5, asc: 0, desc: 0, track: " + TRK + " } })"); await pg.reload(); await pg.wait_for_function(READY); await pg.wait_for_timeout(1500)
    st = await pg.evaluate('Ride.status'); await pg.evaluate('Ride.stop(true)'); check('6.3 a draft of an older build (no id in it) too', st == 'paused' and await pg.evaluate(rides) == 3, (st, await pg.evaluate(rides)))
    await pg.evaluate(put); await pg.evaluate("(() => { const q = DB.put; DB.put = (s, v) => s === 'rides' ? new Promise(r => setTimeout(r, 1200)).then(() => q.call(DB, s, v)) : q.call(DB, s, v); })(); Ride.stop(true); 0")
    await pg.wait_for_timeout(200); await pg.evaluate("document.getElementById('c-play').click(); 0"); await pg.wait_for_timeout(2500); r = await pg.evaluate("[Ride.status, Ride.track.length < 60]")
    check('13.1 ▶ while the last ride is being saved: that one is saved, the new one goes on', r == ['rec', True] and await pg.evaluate(rides) == 4, (r, await pg.evaluate(rides)))
    check('ride: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def tabs(p):
    b, ctx, A, log = await opened(p, 9802); await A.evaluate("Ride.start(); Ride.track = " + TRK + "; Ride.dist = 555; Ride.persist()")
    B = await ctx.new_page(); await B.goto(A.url); await B.wait_for_function(READY); await B.wait_for_timeout(2000); r = await B.evaluate("({ st: Ride.status, n: Ride.track.length })")
    await B.evaluate("Ride.start(); 0"); await B.wait_for_timeout(200); s2 = await B.evaluate('Ride.status'); check('7.1 a second copy opened during a ride does not go on with it and does not start its own', r == {'st': 'idle', 'n': 0} and s2 == 'idle', (r, s2))
    await A.evaluate('Ride.stop(true)'); n = await A.evaluate("DB.all('rides').then(r => r.length)"); check('7.2 one ride in the history', n == 1, n)
    await A.evaluate("Ride.start(); Ride.track = " + TRK + "; Ride.persist()"); await B.close(); await A.reload(); await A.wait_for_function(READY); await A.wait_for_timeout(1500); st = await A.evaluate('Ride.status'); check('7.3 the same copy reloaded in a ride: the recording goes on', st == 'rec', st)
    check('tabs: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

GPX = lambda body: f'<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">{body}</gpx>'
def trk(odd): return GPX('<trk><name>E</name><trkseg>' + ''.join(f'<trkpt lat="{32 + i * 1e-3}" lon="34.8">{odd if i % 2 else "<ele>500</ele>"}</trkpt>' for i in range(20)) + '</trkseg></trk>')
async def files(p):
    m = Mocks(); b, ctx, pg, log = await opened(p, 9803, m)
    one = "async t => { const it = (await parseBuffer(new TextEncoder().encode(t).buffer, 'e.gpx'))[0], s = await saveRoute(it.name, it.coords, 'x'); return { e: it.coords.map(c => c[2]).slice(0, 4), asc: s.asc }; }"
    for nm, odd in (('empty', '<ele></ele>'), ('a word', '<ele>n/a</ele>')):
        r = await pg.evaluate(one, trk(odd)); check(f'8. a GPX height that is {nm}: unknown, not 0 m; no false climb', r['e'] == [500, None, 500, None] and r['asc'] is not None and r['asc'] < 50, r)
    r = await pg.evaluate(one, trk('<ele>0</ele>')); check('8.3 a real 0 m stays 0 m', r['e'][1] == 0, r)
    m.pages['files.example/w.gpx'] = (GPX(''.join(f'<wpt lat="{32.05 + i * .01}" lon="34.85"><name>P{i}</name></wpt>' for i in range(3))), 'application/gpx+xml')
    await pg.evaluate("importInput('https://files.example/w.gpx')"); r = await pg.evaluate("document.getElementById('url-stat').textContent"); check('16.1 a link to a GPX with marked points only: a route through them, as for a file', 'Добавлено' in r, r)
    z = io.BytesIO(); zf = zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED); zf.writestr('doc.kml', '<kml><Placemark><name>K</name><LineString><coordinates>34.8,32,1 34.81,32.01,2</coordinates></LineString></Placemark></kml>'); zf.close(); z = z.getvalue()
    fit = bytes([14, 16, 0, 0, 255, 0, 0, 0]) + b'.FIT' + bytes([0, 0, 0x40, 0, 0])
    B = "async a => { try { const r = await parseBuffer(new Uint8Array(a[0]).buffer, a[1]); return 'ok ' + r.length; } catch (e) { return e.message; } }"
    out = {k: await pg.evaluate(B, [list(v), n]) for k, v, n in (('good', z, 'x.kmz'), ('cut', z[:60], 'x.kmz'), ('offsets', z[:-6] + b'\xff\xff\xff\x7f' + z[-2:], 'x.kmz'), ('json', b'{"type":', 'a.geojson'), ('odd json', b'{"type":"FeatureCollection"}', 'b.geojson'), ('fit', fit, 'a.fit'))}
    check('17.1 a good KMZ opens, damaged files are refused in Russian', out.pop('good') == 'ok 1' and all(re.search('[а-я]{4}', v) and not re.search('[A-Za-z]{4,} [a-z]{2,}', v) for v in out.values()), out)
    check('files: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def link(p):
    class M(Mocks):
        async def handle(s, route):
            if 'corsproxy' in route.request.url: s.calls.append('corsproxy'); return   # takes the request and never answers
            return await super().handle(route)
    m = M(); m.fail.add('allorigins'); b, ctx, pg, log = await opened(p, 9804, m)
    # Explicit opt-in: the public proxy timeout is relevant only when the user has enabled it.
    await pg.evaluate("S.urlProxy = true; 0")
    await pg.evaluate("showTab('routes'); routeSeg('mine'); importInput('https://maps.app.goo.gl/AbCdEf'); 0"); await pg.wait_for_function("!document.getElementById('url-go').disabled", timeout=30000)
    r = await pg.evaluate("document.getElementById('url-stat').textContent"); check('9.1 a short Google link and a proxy that keeps silent: an answer in 20 s', 'corsproxy' in m.calls and 'сервер не ответил' in r, (r, m.calls[-3:])); await b.close()
    b, ctx, pg, log = await open_app(p, serve(9805) + '#import=%', Mocks()); await pg.wait_for_timeout(2500); r = await pg.evaluate("({ fix: !!GPS.fix, st: document.getElementById('url-stat').textContent })")
    check('14.1 a broken link «#import=%»: said so, the app starts as usual', r['fix'] and 'Не получилось' in r['st'] and not log['errors'], (r, log['errors'][:2])); await b.close()

async def run(pg):
    await pg.evaluate("clearTimeout(Sync.t); Sync.run(); 0"); await pg.wait_for_timeout(100)
    for k in range(2):   # new settings reload the page: wait for the app again
        try: await pg.wait_for_function(READY + ' && !Sync.busy', timeout=20000); await pg.wait_for_timeout(1200)
        except Exception: pass
    await pg.wait_for_function(READY + ' && !Sync.busy', timeout=20000)
async def sign(pg, how):
    await pg.fill('#ac-email', 'a@example.com'); await pg.fill('#ac-pass', 'secret77'); await pg.evaluate(f"acctGo('{how}'); 0"); await pg.wait_for_timeout(1500); await pg.wait_for_function(READY); await synced(pg)
async def settings(p):
    url = serve(9806); m = Mocks(); fb = Firebase(); quiet = "try { Object.defineProperty(window, '__q', { value: setInterval(() => { try { Sync.soon = () => {}; clearTimeout(Sync.t); } catch {} }, 50) }); } catch {}"
    b1, c1, A, la = await phone(p, url, m, fb); await sign(A, 'up'); b2, c2, B, lb = await phone(p, url, m, fb); await sign(B, 'in'); await A.wait_for_timeout(4500); await B.wait_for_timeout(500)
    for c, q in ((c1, A), (c2, B)): await c.add_init_script(quiet); await q.wait_for_function(READY); await q.evaluate(quiet + '; 0')
    await run(A); await run(B); await run(A)
    G = "({ home: (lsGet('home', null) || {}).name || null, sites: (lsGet('sites', null) || []).length, w: lsGet('settings', {}).weight, v: lsGet('settings', {}).voice, dirty: !!((lsGet('sync', {}).items || {})['ls~all'] || {}).dirty })"
    async def both(): await run(A); await run(B); await run(A); await run(B); return [await A.evaluate(G), await B.evaluate(G)]
    await A.evaluate("lsSet('home', { ll: [32.1, 34.8], name: 'Дом' }); 0"); await B.evaluate("lsSet('sites', [{ name: 'X', url: 'https://x.example/' }]); 0"); r = await both()
    check('10.1 different settings changed on two phones: both are kept on both', all(x['home'] == 'Дом' and x['sites'] == 1 for x in r), r); check('10.2 … and both phones come to rest', not any(x['dirty'] for x in r), r)
    await A.evaluate("S.weight = 71; saveS(); 0"); await B.evaluate("S.voice = false; saveS(); 0"); r = await both(); check('10.3 two switches inside the settings too', all(x['w'] == 71 and x['v'] is False for x in r), r)
    await A.evaluate("S.weight = 60; saveS(); Sync.run(); 0"); await A.wait_for_timeout(1500); await B.evaluate("S.weight = 80; saveS(); 0"); r = await both(); check('10.4 the same one changed on both: one value on both', r[0]['w'] == r[1]['w'] and r[0]['w'] in (60, 80), r)
    # a phone that comes from build 227: there is no memory of the last sync yet
    await B.evaluate("(() => { const m = lsGet('sync', {}); delete m.lsB; if (m.items['ls~all']) delete m.items['ls~all'].s; lsSet('sync', m); })(); 0"); await B.reload(); await B.wait_for_function(READY); await A.evaluate("S.weight = 65; saveS(); 0"); r = await both(); check('10.5 after an update from the build before: a change comes, nothing is lost', all(x['w'] == 65 and x['home'] == 'Дом' and x['sites'] == 1 for x in r), r)
    check('settings: no JS errors', not la['errors'] and not lb['errors'], (la['errors'][:2], lb['errors'][:2])); await b1.close(); await b2.close()

VER = "document.documentElement.dataset.ver || 'old'"
def down_server(port):
    import http.server, threading
    net = {'down': False}
    class D(harness.H):
        def do_GET(s):
            if net['down']: s.close_connection = True; return   # no answer at all: for the browser it is a lost network
            super().do_GET()
    harness.ensure_libs()
    try: srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), D)
    except OSError: srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), D)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return f'http://127.0.0.1:{srv.server_address[1]}/app/', net
async def sw(p):
    tmp = tempfile.mkdtemp(prefix='v228sw-'); app = os.path.join(tmp, 'dima'); shutil.copytree(harness.APP, app); keep = harness.APP; harness.APP = app
    try:
        url, net = down_server(9807); b, ctx, pg, log = await open_app(p, url + '?import=', Mocks(), sw=True); await pg.wait_for_function("navigator.serviceWorker.ready.then(() => true)", timeout=15000); await pg.wait_for_timeout(1500)
        await pg.goto(url + '?from=link'); await pg.wait_for_function(READY, timeout=20000); await pg.wait_for_timeout(800)
        f = os.path.join(app, 'index.html'); s = open(f, encoding='utf-8').read(); open(f, 'w', encoding='utf-8').write(s.replace('<html', '<html data-ver="new"', 1))
        await pg.goto(url); await pg.wait_for_function(READY, timeout=20000); await pg.wait_for_timeout(1500); on = await pg.evaluate(VER)
        keys = await pg.evaluate("caches.keys().then(async n => { const o = []; for (const k of n.filter(x => x.startsWith('velo-me-shell'))) for (const r of await (await caches.open(k)).keys()) { const u = new URL(r.url); if (/\\/(index\\.html)?$/.test(u.pathname)) o.push(u.pathname + u.search); } return o; })")
        net['down'] = True; off = {}   # the server is gone (set_offline breaks the navigation itself in the test WebKit)
        for q in ('', '?from=link', '?other=1', 'index.html'): await pg.goto(url + q, wait_until='commit', timeout=15000); await pg.wait_for_timeout(500); off[q or './'] = await pg.evaluate(VER)
        check('11.1 after an update the start without a network opens the new version by any address', on == 'new' and set(off.values()) == {'new'}, (on, off)); check('15.1 one copy of the page is kept, whatever stands after «?»', len(keys) == 1, keys); await b.close()
    finally: harness.APP = keep; shutil.rmtree(tmp, ignore_errors=True)

async def small(p):
    class S(Mocks):
        async def handle(s, route):
            if 'brouter.de' in route.request.url: await asyncio.sleep(1.2)
            try: return await super().handle(route)
            except Exception: pass
    b, ctx, pg, log = await opened(p, 9808, S())
    await pg.evaluate("showTab('routes'); routeSeg('plan'); Plan.wps = []; addWp([32.10, 34.89], 'A'); addWp([32.11, 34.90], 'B'); document.getElementById('pl-go').click(); setTimeout(() => document.getElementById('pl-clear').click(), 400); 0"); await pg.wait_for_timeout(4000)
    r = await pg.evaluate("({ cand: !!Plan.cand, wps: Plan.wps.length, dis: document.getElementById('pl-go').disabled })"); check('12.1 «Очистить» while a route is being built: no late route', r == {'cand': False, 'wps': 0, 'dis': False}, r)
    r = await pg.evaluate("""async () => { map.setView([32.09, 34.88], 14, { animate: false }); showTab('profile'); let got = null; const o = Off.addMap; Off.addMap = x => { got = x; }; document.querySelector('#dl-depth [data-z]').click(); $('#dl-go').click();
      await new Promise(r => setTimeout(r, 300)); map.setView([31.25, 34.79], 14, { animate: false }); for (let i = 0; i < 300 && DL.running; i++) await new Promise(r => setTimeout(r, 100)); await new Promise(r => setTimeout(r, 200)); Off.addMap = o; return got; }""")
    check('20.1 the map moved during a download: the downloaded area is the one remembered', bool(r) and 32 < r['bbox'][0] < 32.2, r)
    r = await pg.evaluate("""async () => { const f = window.fetchJSON; let n = 0; fetchJSON = async (u, ...a) => String(u).startsWith('version.json') ? (n++, { build: '999' }) : f(u, ...a); applyUpdate = () => {}; const go = async born => { Upd.born = born; lsSet('updTried', '999'); Upd.pending = false; Upd.t = 0; await checkUpdate(true); return Upd.pending; };
      const now = await go(Date.now()), later = await go(Date.now() - 3601e3); Upd.pending = false; lsSet('updTried', null); fetchJSON = f; return { now, later }; }""")
    check('21.1 an update that did not take: not again at once (no loop), again after an hour', r == {'now': False, 'later': True}, r)
    r = await pg.evaluate("""async () => { Nav.set({ name: 'R', coords: Array.from({ length: 80 }, (_, i) => [32.09 + i * 2e-4, 34.88, 50]), noAsk: true }); let n = 0; const o = Nav.onFix, q = Ride.onFix; Nav.onFix = function (...a) { n++; return o.apply(this, a); }; Ride.onFix = () => { throw new Error('test'); };
      let e = ''; try { onFix({ coords: { latitude: 32.0901, longitude: 34.88, accuracy: 5, altitude: 50, speed: 5, heading: 0 }, timestamp: Date.now() + 1500 }); } catch (x) { e = x.message; } Ride.onFix = q; Nav.onFix = o; return { n, e }; }""")
    check('22.1 an error in the recording does not leave the navigation without the fix', r['n'] >= 1 and not r['e'], r); check('small: no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    b, ctx, pg, log = await opened(p, 9809, viewport=(320, 568)); await pg.evaluate("Voice.open ? Voice.open() : 0; document.getElementById('vc').hidden = false; 0"); await pg.wait_for_timeout(300)
    r = await pg.evaluate("(() => { const v = document.getElementById('vc'); return [...v.querySelectorAll('button, input')].filter(x => x.offsetParent).map(x => Math.round(x.getBoundingClientRect().right)); })()"); check('23.1 the voice window on a 320 px screen: nothing out of the edge', bool(r) and max(r) <= 320, r); await b.close()

ML = """window.__ml = []; window.maplibregl = { getRTLTextPluginStatus: () => 'loaded', Map: class { constructor() { this.dead = false; __ml.push(this); } on() {} remove() { this.dead = true; } getSource() {} addSource() {} addLayer() {} }, NavigationControl: class {} };"""
async def life(p):
    class T(Mocks):
        async def handle(s, route):
            if 'openfreemap' in route.request.url: await asyncio.sleep(.8); return await route.fulfill(json={'version': 8, 'sources': {'o': {'type': 'vector'}}, 'layers': [{'id': 'bg', 'type': 'background'}]}, headers={'Access-Control-Allow-Origin': '*'})
            return await super().handle(route)
    b, ctx, pg, log = await opened(p, 9810, T()); await pg.evaluate(ML + '; 0'); await pg.evaluate("window.hasWebGL = () => true; open3D(null); 0"); await pg.wait_for_timeout(200)
    await pg.evaluate("(() => { const s = [...document.querySelectorAll('#v3-seg button')]; s[1].click(); setTimeout(() => s[0].click(), 60); })(); 0"); await pg.wait_for_timeout(2600)
    r = await pg.evaluate("({ made: __ml.length, alive: __ml.filter(x => !x.dead).length })"); await pg.evaluate("close3D(); 0"); z = await pg.evaluate("__ml.filter(x => !x.dead).length"); check('19.1 «Спутник» / «Карта» pressed quickly: one 3D map, none after closing', r['alive'] == 1 and z == 0, (r, z)); await b.close()

async def libs(p):
    # the libraries loaded on demand are asked for with their fingerprint: a changed file is not run by the browser
    b, ctx, pg, log = await opened(p, 9811); evil = []
    async def bad(route): evil.append(route.request.url); await route.fulfill(body="window.__evil = 1; window.initSqlJs = async () => ({}); window.maplibregl = {};", content_type='application/javascript', headers={'Access-Control-Allow-Origin': '*'})
    await ctx.route('**/sql-wasm.js', bad); await ctx.route('**/maplibre-gl.js', bad)
    r = await pg.evaluate("async () => { delete window.maplibregl; delete window.initSqlJs; const o = {}; try { await sql(); o.sql = 'ran'; } catch { o.sql = 'refused'; } try { await loadMaplibre(); o.ml = 'ran'; } catch { o.ml = 'refused'; } o.evil = !!window.__evil; return o; }")
    check('L1 a changed file of a library is not run', len(evil) >= 2 and r == {'sql': 'refused', 'ml': 'refused', 'evil': False}, (r, evil)); await b.close()
    import base64, hashlib, urllib.request   # the real files, where the network lets them be read (GitHub does; a closed network skips it)
    html = open(os.path.join(harness.APP, 'index.html'), encoding='utf-8').read()
    for nm, u, pat in (('sql.js', 'https://cdn.jsdelivr.net/npm/sql.js@1.8.0/dist/sql-wasm.js', r"sc\.integrity = '(sha256-[^']+)'"), ('MapLibre', 'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.0/dist/maplibre-gl.js', r"s\.integrity = '(sha256-[^']+)'")):
        try: body = await asyncio.to_thread(lambda: urllib.request.urlopen(u, timeout=20).read())
        except Exception as e: print(f'SKIP L2 {nm}: not reachable from here ({str(e)[:60]})', flush=True); continue
        h = 'sha256-' + base64.b64encode(hashlib.sha256(body).digest()).decode(); check(f'L2 {nm}: the fingerprint in the app is the one of the real file', h == re.search(pat, html).group(1), h)

async def mb(p):
    b, ctx, pg, log = await opened(p, 9812)
    r = await pg.evaluate("""async () => { let open = 0; const mk = bad => class { constructor() { open++; } exec(q) { return /metadata/.test(q) ? [{ values: [['minzoom', '10'], ['maxzoom', '14'], ['format', bad || 'png']] }] : []; } prepare() { return { free() {}, bind() {}, step: () => false, getAsObject: () => ({}), get: () => [] }; } close() { open--; } };
      const rec = (id, mbs) => ({ id, name: id, size: mbs * 1e6, blob: new Blob(['x']) }), o = {}; window.sql = async () => ({ Database: mk('pbf') }); try { sql = window.sql; } catch {}
      try { await openMb(rec('bad', 10)); o.bad = 'opened'; } catch { o.bad = open; } sql = async () => ({ Database: mk() });
      await openMb(rec('a', 60)); await openMb(rec('b', 30)); o.two = open; baseKey = 'mb:b'; await openMb(rec('c', 50)); o.kept = Object.keys(MB.layers).sort(); o.three = open; baseKey = 'ihm_mtb_he'; return o; }""")
    check('M1 a map file that does not open gives its memory back', r['bad'] == 0, r); check('M2 small map files stay open together', r['two'] == 2, r); check('M3 over 100 MB: the ones not on the screen are closed, the one shown stays', r['kept'] == ['mb:b', 'mb:c'] and r['three'] == 2, r); await b.close()

PARTS = dict(ride=ride, tabs=tabs, files=files, link=link, settings=settings, sw=sw, small=small, life=life, libs=libs, mb=mb)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
