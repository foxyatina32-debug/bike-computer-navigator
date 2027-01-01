# v230 (audit of build 229): only one tab records, whenever both are started and with or without the browser's locks; the search of routes leads
# them round stretches ridden against one-way traffic by itself, says how much is left or that it was not checked; a hole in an OpenStreetMap
# trail is led by roads, never by a straight line; «Лёгкая» offers no hard route, too short and too long ones stand apart with the reason;
# Space on a focused button, the search of settings, the words «нет GPS», the card of a very long ride, the catalogue read again, the focus in windows.
# Run: python3 tests/v230.py [two nolocks after tags found left planner gaps easy keys gps long rk focus]
import asyncio, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
READY = 'window.__appReady === true'; CORS = {'Access-Control-Allow-Origin': '*'}
U2 = [['velo:ui2force', 'true'], ['velo:onb', 'true']]
DRAFT = "DB.get('kv', 'currentRide').then(v => v && v.v.rideId)"
NOASK = "document.querySelectorAll('.ask').forEach(a => a.hidden = true); 0"
ME = (32.09, 34.88); KX = 111320 * math.cos(ME[0] * math.pi / 180); KY = 110540
def ll(n, e): return [ME[0] + n / KY, ME[1] + e / KX]

# ---------------------------------------------------------------- 1. one recording
async def tabs2(p, port, init=''):
    url = serve(port); b, ctx, A, log = await open_app(p, url, Mocks())
    if init: await ctx.add_init_script(init); await A.reload(); await A.wait_for_function(READY)
    B = await ctx.new_page(); await B.goto(url); await B.wait_for_function(READY); await A.wait_for_timeout(1200)
    return b, A, B, log
async def both(A, B): return [await A.evaluate('Ride.status'), await B.evaluate('Ride.status')]
async def two(p):
    b, A, B, log = await tabs2(p, 9851)
    await asyncio.gather(A.evaluate("Ride.start()"), B.evaluate("Ride.start()")); await A.wait_for_timeout(2500); st = await both(A, B)
    check('1.1 two tabs started at the same moment: one records, the other went back to «ready»', sorted(st) == ['idle', 'rec'], st)
    W, L = (A, B) if st[0] == 'rec' else (B, A); wid = await W.evaluate('Ride.rideId'); d = await L.evaluate(DRAFT)
    check("1.2 the copy kept in the phone is the recording tab's", d == wid, (d, wid)); t = await L.evaluate("document.getElementById('toast').textContent"); check('1.3 the other one says why', 'другой вкладке' in t, t)
    await L.evaluate("window.__r = [Ride.track.length, Ride.stop(false)]; 0"); await L.wait_for_timeout(300); await L.evaluate("RideTabs.heard = 0; Ride.start(); Ride.stop(false); 0"); await L.wait_for_timeout(1500); d = await W.evaluate(DRAFT)
    check("1.4 started and stopped at once in the other tab: the recording tab's copy is still there", d == wid and await both(W, L) == ['rec', 'idle'], (d, wid, await both(W, L)))
    await W.evaluate("Ride.pause()"); await L.evaluate("RideTabs.heard = 0; Ride.start()"); await L.wait_for_timeout(1300); r = await both(W, L); check('1.5 a ride on pause keeps its place too', r == ['paused', 'idle'], r)
    await W.evaluate("Ride.stop(false)"); await W.wait_for_function("Ride.status === 'idle' && !Ride.stopping"); await L.evaluate("Ride.start()"); await L.wait_for_timeout(1300); d = await L.evaluate("DB.get('kv', 'currentRide').then(v => [v && v.v.rideId, Ride.rideId, Ride.status])")
    check('1.6 ended there — the other tab can record at once, and its copy is written', d[0] == d[1] and d[2] == 'rec', d); check('1.7 no JS errors', not errs(log), errs(log)[:3]); await b.close()
    b, A, B, log = await tabs2(p, 9852); await A.evaluate("Ride.start()"); await A.wait_for_timeout(1500); await B.evaluate("RideTabs.heard = 0; Ride.start()"); await B.wait_for_timeout(1500); r = await both(A, B)
    check('1.8 started 1.5 s after the first (before its first signal): refused', r == ['rec', 'idle'], r); await b.close()
async def nolocks(p):   # an old browser: no Web Locks — the tabs ask each other
    b, A, B, log = await tabs2(p, 9853, "try { Object.defineProperty(Navigator.prototype, 'locks', { value: undefined, configurable: true }); } catch {}")
    no = await A.evaluate("!navigator.locks"); await asyncio.gather(A.evaluate("Ride.start()"), B.evaluate("Ride.start()")); await A.wait_for_timeout(1500); st = await both(A, B)
    check('1.9 without the browser locks: of two started together one records', no and sorted(st) == ['idle', 'rec'], (no, st)); W, L = (A, B) if st[0] == 'rec' else (B, A)
    await L.evaluate("RideTabs.heard = 0; Ride.start()"); await L.wait_for_timeout(900); r = await both(W, L); check('1.10 … and a later one is refused', r == ['rec', 'idle'], r); await b.close()
async def after(p):   # one tab only: nothing may get in its way
    b, ctx, pg, log = await open_app(p, serve(9854), Mocks()); await pg.wait_for_timeout(800)
    r = await pg.evaluate("async () => { Ride.start(); const a = Ride.status; await pause(300); const d = await DB.get('kv', 'currentRide'); return [a, !!d, !Ride.claiming]; }"); check('1.11 alone: recording from the first moment, its copy written within 0.3 s', r == ['rec', True, True], r)
    await pg.evaluate("Ride.track = [[32, 34, 1, Date.now() - 5000], [32.001, 34, 1, Date.now()]]; Ride.dist = 110; Ride.persist()"); await pg.wait_for_timeout(300); await pg.reload(); await pg.wait_for_function(READY); await pg.wait_for_function("Ride.status === 'rec'", timeout=8000)
    r = await pg.evaluate("[Ride.status, Ride.track.length, !!RideTabs.free]"); check('1.12 the page restarted while recording: the ride goes on and keeps its place', r[0] == 'rec' and r[1] >= 2 and r[2], r)
    r = await pg.evaluate("async () => { Ride.start; await Ride.stop(false); Ride.start(); await pause(1200); return [Ride.status, !!(await DB.get('kv', 'currentRide'))]; }"); check('1.13 stopped and started again at once', r == ['rec', True], r)
    await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(300); r = await pg.evaluate("async () => { navigator.locks.request = () => new Promise(() => {}); Ride.start(); await pause(4200); return [Ride.status, !!(await DB.get('kv', 'currentRide'))]; }"); check('1.14 the browser never answers about the place: the ride is recorded and kept all the same', r == ['rec', True], r)
    check('1.15 no JS errors', not errs(log), errs(log)[:3]); await b.close()

# ---------------------------------------------------------------- 2. one-way
HEAD = ["Longitude", "Latitude", "Elevation", "Distance", "CostPerKm", "ElevCost", "TurnCost", "NodeCost", "InitialCost", "WayTags", "NodeTags", "Time", "Energy"]
def msgs(rows): return [HEAD] + [["0", "0", "50", str(d), "0", "0", "0", "0", "0", t, "", "0", "0"] for d, t in rows]
def dist(c): return sum(math.hypot((a[1] - b[1]) * KY, (a[0] - b[0]) * KX) for a, b in zip(c, c[1:]))
class BR:   # wrong: metres against one-way, before and after the way round; tell — the answer has the directions
    def __init__(s, wrong=(300, 0), tell=True, scale=''): s.wrong = wrong; s.tell = tell; s.nogo = 0; s.scale = scale
    def __call__(s, u):
        u = u.replace('%7C', '|').replace('%2C', ','); p = [list(map(float, x.split(','))) for x in re.search(r'lonlats=([^&]+)', u).group(1).split('|')]; nog = 'nogos=' in u; s.nogo += nog; c = []
        for a, b in zip(p, p[1:]): c += [[a[0] + (b[0] - a[0]) * t / 40, a[1] + (b[1] - a[1]) * t / 40, 50] for t in range(40)]
        c.append(p[-1][:2] + [50]); D = dist(c); w = s.wrong[1 if nog else 0]; rd = 'reversedirection=yes ' if s.tell else ''; ow = 'highway=track surface=compacted oneway=yes' + s.scale
        rows = [(1000, 'highway=track surface=compacted' + s.scale), (500, ow), (500, rd + 'highway=track surface=compacted' + s.scale)] + ([(w, (rd or '') + ow)] if w else []) + [(max(1, round(D - 2000 - w)), 'highway=track surface=compacted' + s.scale)]
        return {'type': 'FeatureCollection', 'features': [{'properties': {'track-length': str(round(D)), 'filtered ascend': '40', 'messages': msgs(rows)}, 'geometry': {'type': 'LineString', 'coordinates': c}}]}
Q = {'type': 'loop', 'km': 20, 'dir': None, 'terrain': 'mixed', 'climb': 'any', 'diff': 'easy'}
DONE = "Gen.st.built !== 'run' && Gen.items.filter(x => x.kind === 'gen').length > 0 && Gen.items.every(x => x.kind !== 'gen' || (!x.owst || x.owst === 'no'))"
async def search(p, port, br, q=None, ow=None, **k):
    m = Mocks(); m.brouter = br
    if ow == 'silent': m.fail = {'overpass', 'interpreter'}
    elif ow: m.overpass = ow
    b, ctx, pg, log = await open_app(p, serve(port), m, geo=ME, **k); await pg.wait_for_timeout(1000); await pg.evaluate("RO.bike = 'xc'; RO.engine = 'auto'; RO.mode = 'bike'; RO.terrain = 'mixed'; rkSync = async () => {}; showTab('routes'); routeSeg('plan'); 0")
    await pg.evaluate("q => { genRun(q); }", {**Q, **(q or {})}); await pg.wait_for_function(DONE, timeout=60000); await pg.wait_for_timeout(400); return b, ctx, pg, log, m
ITEMS = "Gen.items.filter(x => x.kind === 'gen').map(x => ({ n: x.ow ? x.ow.length : -1, m: owSum(x.ow || []), st: x.owst || '', km: x.len / 1000 }))"
LIST = "document.getElementById('gen-list').textContent"
async def tags(p):
    b, ctx, pg, log = await open_app(p, serve(9855), Mocks()); c = [[32 + i * .0001, 34] for i in range(201)]
    f = lambda rows, line=c: pg.evaluate("([m, c]) => brOw({ messages: m }, c)", [msgs(rows), line])
    a = await f([(500, 'highway=track'), (200, 'reversedirection=yes highway=path oneway=yes'), (1511, 'highway=track')]); check('2.1 against the drawing of a one-way way: one stretch, where it is and how long', a and len(a) == 1 and abs(a[0]['at'] - 500) < 5 and abs(a[0]['len'] - 200) < 3 and abs(a[0]['ll'][0] - 32.00543) < .0002, a)
    L = [await f([(1000, t), (1000, 'reversedirection=yes highway=track')]) for t in ('highway=path oneway=yes', 'highway=path oneway=-1', 'reversedirection=yes highway=path oneway=-1', 'reversedirection=yes highway=residential oneway=yes oneway:bicycle=no', 'reversedirection=yes highway=residential oneway=yes cycleway=opposite', 'reversedirection=yes highway=residential junction=roundabout')]
    check('2.2 along it, a way drawn backwards, bikes allowed back, an opposite lane, a roundabout', [len(x) for x in L] == [0, 1, 0, 0, 0, 1], [x and len(x) for x in L])
    a = await f([(1000, 'highway=path oneway=yes'), (1211, 'highway=track')]); z = await f([(1000, 'reversedirection=yes highway=track'), (10, 'reversedirection=yes highway=path oneway=yes'), (1000, 'highway=track')]); w = await f([(100, 'reversedirection=yes highway=path oneway=yes')] * 3 + [(1900, 'highway=track')])
    check('2.3 no directions in the answer → not known; under 15 m is not counted; one stretch out of three pieces', a is None and z == [] and len(w) == 1 and abs(w[0]['len'] - 300) < 5, (a, z, w)); await b.close()
async def found(p):   # the way round exists
    br = BR((300, 0)); b, ctx, pg, log, m = await search(p, 9856, br); r = await pg.evaluate(ITEMS); t = await pg.evaluate(LIST)
    check('2.4 the loops are led round by themselves, nothing is left against the traffic', r and all(x['n'] == 0 for x in r) and br.nogo >= len(r) and 'одностор' not in t, (r, br.nogo, t[:300]))
    check('2.5 they are still about 20 km, and OpenStreetMap was not asked for the check', all(15 < x['km'] < 25 for x in r) and not any('/*ow*/' in unq(c) for c in m.calls), r); check('2.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()
def unq(u):
    from urllib.parse import unquote
    return unquote(u)
async def left(p):   # no way round / no answer
    br = BR((1300, 240)); b, ctx, pg, log, m = await search(p, 9857, br); r = await pg.evaluate(ITEMS); t = await pg.evaluate(LIST)
    check('2.7 no clean way round: the better one is taken and the metres are said', r and all(x['n'] == 1 and abs(x['m'] - 240) < 25 for x in r) and re.search(r'против одностороннего: 1 уч\., 2[2-6]\d м', t), (r, t[:400]))
    await pg.evaluate("nearPreview(Gen.shown[0], genBack)"); w = await pg.evaluate("document.getElementById('nr-pv-w').textContent"); check('2.8 … on the card of the route too', 'против одностороннего' in w, w); await b.close()
    br = BR((0, 0), tell=False); b, ctx, pg, log, m = await search(p, 9858, br, ow='silent'); r = await pg.evaluate(ITEMS); t = await pg.evaluate(LIST)
    check('2.9 the directions are not known and OpenStreetMap is silent: «не проверено»', r and all(x['st'] == 'no' for x in r) and t.count('одностороннее движение не проверено') >= 1, (r, t[:400]))
    check('2.10 no JS errors', not errs(log), errs(log)[:3]); await b.close()
async def planner(p):
    br = BR((300, 0)); m = Mocks(); m.brouter = br; m.fail = {'overpass', 'interpreter'}; b, ctx, pg, log = await open_app(p, serve(9859), m, geo=ME); A, Z = ll(0, 0), ll(6000, 0)
    go = f"brouterRoute([{A}, {Z}], 'xc', 'mixed', {{ owFix: true, quiet: true }}).then(r => {{ const e = document.getElementById('r-ow'); owNote(e, r); return [r.ow ? r.ow.length : -1, r.owFixed || 0, !!r.owNo, e.hidden ? '' : e.textContent]; }})"
    r = await pg.evaluate(go); check('2.11 «Построить»: led round without OpenStreetMap', r[:3] == [0, 1, False] and 'в обход' in r[3], r)
    br.tell = False; br.wrong = (0, 0); r = await pg.evaluate(go); check('2.12 not checked — said on the card', r[2] is True and 'не проверено' in r[3], r)
    await pg.evaluate("S.preRide = true; Nav.set({ name: 'x', coords: [[32.09, 34.88], [32.1, 34.88], [32.11, 34.88]], opts: null, noAsk: true }); document.getElementById('ask-pre').hidden = false; preArm(); document.getElementById('ask-pre').hidden = false; preRender(); 0")
    try: await pg.wait_for_function("document.getElementById('pre-list').textContent.includes('не проверено')", timeout=30000); ok = True
    except Exception: ok = False
    check('2.13 «Перед выездом»: not checked — said too', ok, await pg.evaluate("document.getElementById('pre-list').textContent")); await b.close()

# ---------------------------------------------------------------- 3. holes in trails
def rel(ways, rid=77): return {'elements': [{'type': 'relation', 'id': rid, 'tags': {'type': 'route', 'route': 'mtb', 'name': 'С разрывом'}, 'members': [{'type': 'way', 'role': '', 'geometry': [{'lat': a, 'lon': b} for a, b in w]} for w in ways]}]}
W1 = [ll(i * 100, 0) for i in range(21)]; W2 = [ll(2236 + i * 100, 0) for i in range(11)]; W3 = [ll(3250 + i * 100, 0) for i in range(6)]
def side(u):   # the road between the pieces goes 200 m to the east
    p = [list(map(float, x.split(','))) for x in re.search(r'lonlats=([^&]+)', u.replace('%7C', '|').replace('%2C', ',')).group(1).split('|')]; a, z = p[0], p[-1]; e = 200 / KX
    c = [a, [a[0] + e, a[1]], [z[0] + e, z[1]], z]; return {'features': [{'geometry': {'coordinates': [q[:2] + [50] for q in c]}, 'properties': {'track-length': '700', 'filtered ascend': '0'}}]}
JUMP = "c => { let m = 0; for (let i = 1; i < c.length; i++) if (Math.abs(c[i][1] - 34.88) < 1e-6 && Math.abs(c[i - 1][1] - 34.88) < 1e-6) m = Math.max(m, hav(c[i - 1], c[i])); return Math.round(m); }"   # the longest straight step along the trail itself
async def gaps(p):
    m = Mocks(); m.brouter = side; b, ctx, pg, log = await open_app(p, serve(9860), m, geo=ME); J = json.dumps(rel([W1, W2, W3])); K = json.dumps(rel([W1, [ll(2000 + i * 100, 0) for i in range(6)]]))
    r = await pg.evaluate(f"(() => {{ const it = itemsFromOverpass({J})[0], ok = itemsFromOverpass({K})[0]; window.__it = genItem({{ ...it, name: 'С разрывом' }}, null); return [it.line.segs && it.line.segs.length, gapLen(it), gapTxt(it), !!ok.line.segs, gapTxt(ok)]; }})()")
    check('3.1 a hole of 236 m is known and said, 14 m is not a hole, a whole trail has none', r[0] == 2 and r[1] in (230, 240) and 'разрыв' in r[2] and r[3] is False and r[4] == '', r)
    await pg.evaluate("nearPreview(window.__it); 0"); t = await pg.evaluate("document.getElementById('nr-pv-w').textContent"); check('3.2 the card says so before the start', 'разрыв' in t and '2' in t, t)
    await pg.click('#nr-pv-go'); await pg.wait_for_function("Nav.route && Nav.route.name === 'С разрывом'", timeout=15000); r = await pg.evaluate(f"[({JUMP})(Nav.route.coords), Math.round(Nav.route.total), Math.round((Math.max(...Nav.route.coords.map(c => c[1])) - {ME[1]}) * {KX})]")
    check('3.3 «Поехали»: the hole is led by the road, no straight line over it, nothing of the trail is lost', r[0] <= 105 and abs(r[1] - (3750 + 400)) < 60 and abs(r[2] - 200) < 5, r)
    await pg.evaluate("Nav.stop(); window.__sv = null; 0"); r = await pg.evaluate(f"(async () => {{ const it = itemsFromOverpass({J})[0]; const c = await gapFill(it.line, true); await saveRoute('S', c, 'OSM'); const s = (await DB.all('routes')).find(x => x.name === 'S'); return ({JUMP})(s.coords); }})()"); check('3.4 saved the same way', r <= 105, r)
    # no way between the pieces
    m.brouter = None; m.fail = {'brouter.de', 'routing.openstreetmap.de'}; r = await pg.evaluate(f"(async () => {{ window.__lastToasts = ''; const it = itemsFromOverpass({J})[0]; const c = await gapFill(it.line); return [({JUMP})(c), Math.round(cumDist(c).pop()), document.getElementById('toast').textContent]; }})()")
    check('3.5 no road found: the longest whole piece is ridden, and it is said', r[0] <= 105 and abs(r[1] - 2000) < 20 and 'целый кусок' in r[2], r); check('3.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()

# ---------------------------------------------------------------- 4. the list
async def easy(p):
    b, ctx, pg, log = await open_app(p, serve(9861), Mocks(), geo=ME); await pg.wait_for_timeout(800)
    r = await pg.evaluate("""([me]) => { const mk = (name, km, mix, asc, x) => { const line = Array.from({ length: 200 }, (_, i) => { const t = i / 199 * 2 * Math.PI, n = +name.slice(1) * .0005; return [me[0] + n + .028 * Math.sin(t), me[1] + .033 * Math.cos(t), 50]; }); return genItem({ kind: 'gen', name, line, opts: {}, mix, scale: [1, 0, 0], ow: [], len: km * 1000, asc, ...x }, me); };
      const E = [14000, 6000, 0, 0], H = [1000, 5000, 14000, 0];
      Gen.me = me; Gen.st = { built: 'ok', osm: 'ok', mine: 'ok', rk: 'skip' }; const run = (q, L) => { Gen.q = { type: 'loop', km: 20, dir: null, terrain: 'mixed', climb: 'any', diff: 'easy', ...q }; Gen.items = L.map(x => ({ ...x, gsrc: 'built' })); genRenderList(); const el = document.getElementById('gen-list'); return { n: Gen.shown.map(x => x.name), t: el.textContent, off: [...el.children].findIndex(x => x.classList.contains('gen-off')), why: [...el.querySelectorAll('.item')].map(x => (x.querySelector('.gen-why') || {}).textContent || '') }; };
      const L = [mk('A1', 20, E, 60), mk('B2', 11, E, 30), mk('C3', 30, E, 60), mk('D4', 21, H, 900, { scale: [0, 0, 1] }), mk('E5', 23, E, 60)];
      return { lv: L.map(genLevel), a: run({}, L), hard: run({}, [L[3]]), far: run({}, [L[1]]), any: run({ diff: 'any' }, L), want: run({ diff: 'hard' }, L), short: run({ short: true, km: 0, type: 'topt' }, L) }; }""", [list(ME)])
    a = r['a']; check('4.1 «Лёгкая»: the hard route is not offered, and it is said that one is hidden', r['lv'][3] == 2 and 'D4' not in a['n'] and 'Сложные маршруты скрыты: 1' in a['t'], r)
    check('4.2 the fitting ones first, then «Отличаются от запроса» with 11 and 30 km', set(a['n'][:2]) == {'A1', 'E5'} and set(a['n'][2:]) == {'B2', 'C3'} and a['off'] == 2 and a['why'][:2] == ['', ''], a)
    w = dict(zip(a['n'], a['why'])); check('4.3 each says why: shorter, longer, instead of how much', 'короче' in w['B2'] and '11' in w['B2'] and 'вместо 20' in w['B2'] and 'длиннее' in w['C3'] and '30' in w['C3'], w)
    check('4.4 only hard ones were found: said so, with what to do', r['hard']['n'] == [] and 'только сложные' in r['hard']['t'], r['hard']); check('4.5 none fits: the others are shown, and it is said', r['far']['n'] == ['B2'] and 'Точно подходящих нет' in r['far']['t'], r['far'])
    check('4.6 any difficulty: the hard one is there, nothing hidden', 'D4' in r['any']['n'] and 'скрыты' not in r['any']['t'], r['any']); i = r['want']['n'].index('A1'); check('4.7 «Сложная»: easy ones stand below with the reason', r['want']['n'][0] == 'D4' and 'лёгкий' in r['want']['why'][i], r['want'])
    check('4.8 «Самая короткая»: no length was asked — no reason about it', not any(r['short']['why']), r['short']); check('4.9 no JS errors', not errs(log), errs(log)[:3]); await b.close()

# ---------------------------------------------------------------- 5. small ones
async def keys(p):
    b, ctx, pg, log = await open_app(p, serve(9862), Mocks(), viewport=(400, 760), storage=U2); await pg.evaluate(NOASK + "; showTab('rec'); 0"); await pg.wait_for_timeout(300)
    for key in ('Space', 'Enter'):
        await pg.keyboard.press('Tab'); await pg.evaluate("document.getElementById('t-sos').focus()"); await pg.keyboard.press(key); await pg.wait_for_timeout(400)
        r = await pg.evaluate("[Ride.status, [...document.querySelectorAll('.ask')].filter(a => !a.hidden).map(a => a.id).join()]"); check(f'5.1 «SOS» reached with Tab, {key}: the SOS window, no recording', r[0] == 'idle' and 'sos' in r[1], r); await pg.evaluate(NOASK)
    await pg.evaluate("document.activeElement.blur(); 0"); await pg.keyboard.press('Space'); await pg.wait_for_timeout(300); r = await pg.evaluate("Ride.status"); check('5.2 Space on the map still starts recording', r == 'rec', r); await pg.evaluate("Ride.stop(false)")
    # the search of settings
    await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(400)
    SEEN = "() => [...document.querySelectorAll('#sheet-profile details.grp')].filter(g => !g.classList.contains('u2sh')).map(g => [g.querySelector('summary').textContent.trim().slice(0, 30), [...g.querySelectorAll('*')].some(x => !x.closest('summary') && !x.children.length && x.textContent.trim() && x.getClientRects().length)])"
    for w in ('офлайн', 'голос', 'вес', 'sentry'):
        await pg.fill('#u2-sq', w); await pg.wait_for_timeout(150); r = await pg.evaluate(SEEN); none = await pg.evaluate("!document.getElementById('u2-sqn').hidden"); check(f'5.3 «{w}»: every group opened by the search has something to see (or «Ничего не нашлось»)', all(v for _, v in r) and none == (not r), (r, none))
    await pg.fill('#u2-sq', 'голос'); r = await pg.evaluate(SEEN); n0 = len(r); await pg.fill('#u2-sq', ''); r = await pg.evaluate("document.querySelectorAll('#sheet-profile .u2sh').length"); check('5.4 a real setting is found; cleared — all is back', n0 >= 1 and r == 0, (n0, r)); check('5.5 no JS errors', not errs(log), errs(log)[:3]); await b.close()
async def gps(p):
    for w, ui in ((400, U2), (320, U2), (390, None)):
        b, ctx, pg, log = await open_app(p, serve(9863), Mocks(), viewport=(w, 740), storage=ui); await pg.evaluate(NOASK); await pg.wait_for_function("!!GPS.fix"); await pg.wait_for_timeout(1200); T = "(() => { const e = document.getElementById('gps-txt'); return [e.hidden ? '' : e.textContent, e.getClientRects().length]; })()"; ok = await pg.evaluate(T)
        r = []
        for js in ("GPS.denied = true; gpsTxt(); 0", "GPS.denied = false; GPS.fix = null; gpsTxt(); 0"):
            await pg.evaluate(js); r.append(await pg.evaluate("(() => { placeGpxBtn(); const e = document.getElementById('gps-txt'), m = document.getElementById('t-mode').getBoundingClientRect(), hit = ['t-sos', 't-layers'].filter(i => { const q = document.getElementById(i), b = q.getBoundingClientRect(); return !q.classList.contains('ovh') && b.width && b.right > m.left + 1 && b.left < m.right - 1 && b.bottom > m.top + 1 && b.top < m.bottom - 1; }); return [e.textContent, m.left >= 0 && m.right <= innerWidth, hit]; })()"))
        check(f'5.6 [{w} px] no word with a fresh position; «нет GPS» when refused, «ищу GPS» while there is none; the button fits', ok[0] == '' and [x[0] for x in r] == ['нет GPS', 'ищу GPS'] and all(x[1] and not x[2] for x in r), (ok, r)); await b.close()
async def long(p):
    b, ctx, pg, log = await open_app(p, serve(9864), Mocks(), storage=U2)
    r = await pg.evaluate("""async n => { lsSet('sumforce', true); const t = Date.now() - n * 1000, track = Array.from({ length: n }, (_, i) => [32 + i * 1e-6, 34.8 + i * 1e-6, 50, t + i * 1000]); try { await u2Summary({ id: 'z', start: t, end: Date.now(), dist: 90000, movingMs: n * 1000, asc: 100, track, type: 'bike' }); return ['ok', document.querySelectorAll('#u2-svg polyline').length]; } catch (e) { return [String(e)]; } }""", 200000)
    check('5.7 the card of a ride of 200 000 points opens with its track', r == ['ok', 1], r); await b.close()
RKB = 'https://rochvim-kavuh.com/tracks/'
def page(name, km): return f'<html><head><title>{name} — {km} ק״מ (בינוני)</title></head><body><h1>{name}</h1><b>{km}</b>ק״מ<div><b>100</b>מ׳ טיפוס</div>מסלול מעגלי<div>נקודת התחלה32.1000, 34.9000</div></body></html>'
async def rk(p):
    P = {RKB + f'{i}.html': page(f'n{i}', 20) for i in range(5)}; hits = []; bad = set()
    def wk(req):
        from urllib.parse import urlparse, parse_qs
        u = parse_qs(urlparse(req.url).query).get('url', [''])[0]; hits.append(u)
        if u in bad: return 500, 'x', {}
        if u.endswith('sitemap.xml'): return 200, '<urlset>' + ''.join(f'<url><loc>{x}</loc></url>' for x in P) + '</urlset>', {'Content-Type': 'application/xml'}
        return (200, P[u], {'Content-Type': 'text/html; charset=utf-8'}) if u in P else (404, 'no', {})
    m = Mocks(); m.wk = wk; b, ctx, pg, log = await open_app(p, serve(9865), m, storage=[['velo:worker', json.dumps('https://wk.test.workers.dev')]])
    SY = "async () => { RK.gap = 5; while (RK.busy) await pause(50); await rkSync(); return [Object.values(RK.cat.r).map(x => x.km), RK.err]; }"
    await pg.evaluate(SY); hits.clear(); await pg.evaluate(SY); fresh = len(hits); check('5.8 read today — not asked for again', fresh == 0, hits)
    P[RKB + '1.html'] = page('n1', 33); P[RKB + '2.html'] = '<html><title>x</title>captcha</html>'; bad.add(RKB + '3.html'); gone = P.pop(RKB + '4.html')
    await pg.evaluate("for (const k in RK.cat.r) { RK.cat.r[k].at -= 40 * 864e5; RK.cat.r[k].nx -= 40 * 864e5; } RK.cat.mapAt = 0; 0"); await pg.evaluate(SY); r = await pg.evaluate("[RK.cat.r, rkAll().map(x => [x.u.slice(-6, -5), x.km]).sort()]")
    check('5.9 a month later: the changed page is taken, the old data stays when the page is broken or silent, the page gone from the site is not offered', r[1] == [['0', 20], ['1', 33], ['2', 20], ['3', 20]], r[1])
    await pg.evaluate("(() => { for (const k in RK.cat.r) { RK.cat.r[k].nx = 0; } RK.again = 2; })()"); hits.clear(); await pg.evaluate(SY); check('5.10 not more than the set number of old pages in one go', len([h for h in hits if h in P]) <= 2, hits)
    await pg.evaluate("rkPreview(rkIt(rkAll()[0], [32.1, 34.9]), null); 0"); t = await pg.evaluate("document.getElementById('nr-pv-d').textContent"); check('5.11 the card says of what day the data is', re.search(r'Сведения с сайта от \d', t), t); await b.close()
async def focus(p):
    b, ctx, pg, log = await open_app(p, serve(9866), Mocks(), viewport=(400, 760), storage=U2); await pg.evaluate(NOASK + "; showTab('routes'); routeSeg('plan'); 0"); await pg.wait_for_timeout(300); AE = "(() => { const a = document.activeElement; return [a.id || a.tagName, !!a.closest('#ask-gen')]; })()"
    await pg.evaluate("document.getElementById('gen-open').focus()"); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#gq-body [data-v]').focus()"); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(200); r = await pg.evaluate(AE)
    check('5.12 the next question takes the focus (it fell to the page)', r == ['gq-t', True], r); out = []
    for k in ['Tab'] * 25 + ['Shift+Tab'] * 25: await pg.keyboard.press(k); out.append((await pg.evaluate(AE))[1])
    check('5.13 Tab and Shift+Tab stay in the window', all(out), out); await pg.keyboard.press('Escape'); await pg.wait_for_timeout(300); r = await pg.evaluate("[document.activeElement.id, document.getElementById('ask-gen').hidden]"); check('5.14 closed: the focus is back on the button that opened it', r == ['gen-open', True], r)
    check('5.15 no JS errors', not errs(log), errs(log)[:3]); await b.close()

PARTS = dict(two=two, nolocks=nolocks, after=after, tags=tags, found=found, left=left, planner=planner, gaps=gaps, easy=easy, keys=keys, gps=gps, long=long, rk=rk, focus=focus)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
