# v233: the road network on the phone. 1 — old saved areas are not downloaded again by themselves, a check cut off is not begun anew at every start;
# 2 — a download that was cut off: the reason in the journal, a pause, no second one at once; 3 — what was downloaded is kept over a restart;
# 4 — too many roads / no roads: the CYCLING roads of the second server, said so, never the car's; 5 — «Из точки в точку» too. Parts: python v233.py update stop keep spare ab
import asyncio, json, os, sys
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info is not None else ''), flush=True)
ST = [('velo:ui2force', 'true'), ('velo:onb', 'true')]
O = "{ mode: 'bike', bike: 'xc', engine: 'auto', terrain: 'mixed' }"
A = '[[32.01, 34.81], [32.03, 34.83]]'
def grid(n=24, a=32.0, o=34.8, d=.002):
    E = [{'type': 'node', 'id': i * n + j + 1, 'lat': a + i * d, 'lon': o + j * d} for i in range(n) for j in range(n)]
    for i in range(n):
        E.append({'type': 'way', 'id': 9000 + i, 'nodes': [i * n + j + 1 for j in range(n)], 'tags': {'highway': 'residential'}})
        E.append({'type': 'way', 'id': 9500 + i, 'nodes': [j * n + i + 1 for j in range(n)], 'tags': {'highway': 'track'}})
    return json.dumps({'elements': E}).encode()
SMALL = grid(); BIG = b'{"padding":"' + b'x' * (13 * 1024 * 1024) + b'","elements":[]}'
class Net(Mocks):   # the road network: what it answers (None — keeps silent), how many times it was asked
    def __init__(s): super().__init__(); s.roads = SMALL; s.asked = 0; s.status = 200; s.fail = {'brouter.de'}
    async def handle(s, route):
        if '/interpreter' in route.request.url:
            if 'motorway_link' not in (route.request.post_data or '').replace('%7C', '|'): return await route.fulfill(json={'elements': []}, headers={'Access-Control-Allow-Origin': '*'})
            s.asked += 1
            if s.roads is None: return
            return await route.fulfill(status=s.status, body=s.roads, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'})
        return await super().handle(route)
    def osrm(s, kind): return sum(f'/routed-{kind}/' in u for u in s.calls)
async def again(pg, extra=0):   # the app is started anew: the same phone, the same storage
    # WebKit reports a request cut off by the page's own reload as a page error «… due to access control checks»: not an error of the app.
    # Only those that come during this very reload are left out; at any other moment the same message fails the test
    E = pg._log['errors']; n = len(E)
    await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(800 + extra)
    if os.environ.get('VELO_BROWSER') == 'webkit': E[n:] = [e for e in E[n:] if 'due to access control checks' not in e]
async def start(p, port, m, **k):
    u = serve(port); b, ctx, pg, log = await open_app(p, u, m, storage=ST, **k); pg._u = u; pg._log = log; return b, ctx, pg, log
ROUTE = "async () => { try { const r = await routeVia(" + A + ", " + O + ", { quiet: true }); return { eng: r.engine, roads: !!r.roads, spare: !!r.spare, warn: engWarn(r), n: r.coords.length }; } catch (e) { return { err: e.message, code: e.code || '' }; } }"
JRN = "() => ErrLog.list().filter(x => x.w === 'загрузка дорог').map(x => x.m)"
OLD = "async () => { await DB.put('regionsMeta', { id: 'r1', name: 'Тест', bbox: [32, 34.8, 32.046, 34.846], created: Date.now() - 40 * 864e5, nodes: 1, ways: 1, bytes: 1, v: 2 }); localStorage.removeItem('velo:mapUpdAt'); return 1; }"

async def update(p):
    m = Net(); b, ctx, pg, log = await start(p, 9971, m); await pg.evaluate(OLD)
    for _ in range(2): await again(pg); await pg.evaluate("localStorage.removeItem('velo:mapUpdAt'); runMapUpdate(false)")
    check('1.1 an old saved area: not downloaded by itself at any start', m.asked == 0, m.asked)
    r = await pg.evaluate("async () => { await runMapUpdate(true); const x = await DB.get('regionsMeta', 'r1'); return Date.now() - x.created < 60000; }"); check('1.2 …by hand it is renewed', r and m.asked == 1, (r, m.asked))
    # a check of the saved pictures cut off: what was renewed stays, the next start does not begin it anew
    r = await pg.evaluate("""async () => { for (let i = 0; i < 3; i++) await tileCache.put('https://tiles.test/' + i + '.png', new Response('x', { headers: { 'X-Velo-At': '1000' } })); localStorage.removeItem('velo:mapUpdAt');
      const f = window.fetch; let n = 0; window.fetch = (u, ...a) => /tiles\\.test/.test(String(u)) ? (n++ ? new Promise(() => {}) : Promise.resolve(new Response('new!'))) : f(u, ...a); runMapUpdate(false); await new Promise(r => setTimeout(r, 900)); return [MU.running, lsGet('mapUpdAt', 0) > 0, Life.more()]; }""")
    check('1.3 a check going on: marked at its beginning, seen in the restart log', r[0] and r[1] and 'обновлялись карты' in r[2], r)
    await again(pg); r = await pg.evaluate("async () => { await runMapUpdate(false); let done = 0; for (let i = 0; i < 3; i++) done += +(await tileCache.match('https://tiles.test/' + i + '.png')).headers.get('X-Velo-At') > 1e6; return [done, MU.running]; }")
    check('1.4 the page ended in the middle: the picture already renewed is kept, not begun anew', r == [1, False], r); check('1.5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def stop(p):
    m = Net(); m.roads = None; b, ctx, pg, log = await start(p, 9972, m)
    await pg.evaluate("window.__p = routeVia(" + A + ", " + O + ", { quiet: true }).catch(() => 0); 0"); await pg.wait_for_timeout(900)
    r = await pg.evaluate("[Life.more(), lsGet('roadDl', null)]"); check('2.1 a download going on is in the restart log', m.asked == 1 and 'дороги: грузились' in r[0] and r[1], (m.asked, r))
    await again(pg); r = await pg.evaluate(ROUTE); check('2.2 cut off by a restart: not begun again at once — the cycling roads instead', m.asked == 1 and r.get('roads') and m.osrm('bike') == 1, (m.asked, r))
    await pg.wait_for_timeout(5500); r = await pg.evaluate(JRN); check('2.3 the reason of the cut is in the journal', len(r) == 1 and 'прервана — ' in r[0] and '30 мин' in r[0] and 'дороги для маршрута' in r[0], r)
    r = await pg.evaluate(ROUTE); check('2.4 …still the pause after the journal is written', m.asked == 1 and r.get('roads'), (m.asked, r))
    r = await pg.evaluate("async () => { try { await routeVia(" + A + ", { mode: 'bike', bike: 'xc', engine: 'builtin', terrain: 'mixed' }, {}); return 'built'; } catch (e) { return e.message; } }"); check('2.5 the built-in engine picked by hand: why and until when', 'недавно не догрузились' in r and 'не раньше' in r, r)
    m.roads = SMALL; await pg.evaluate("{ const s = lsGet('roadStop'); s.t -= 31 * 60e3; lsSet('roadStop', s); }"); r = await pg.evaluate(ROUTE); check('2.6 the pause is over: downloaded and built', m.asked == 2 and r.get('spare') and not r.get('roads'), (m.asked, r))
    # any other end: the server refuses
    await pg.evaluate("async () => { Graphs.online = null; await DB.del('kv', 'roadLastM'); ErrLog.clear(); }"); m.status = 500; n = m.asked
    r = await pg.evaluate(ROUTE); k = m.asked; r2 = await pg.evaluate(ROUTE); j = await pg.evaluate(JRN); check('2.7 the server refused: a minute of pause, the reason in the journal', k > n and m.asked == k and r.get('roads') and r2.get('roads') and len(j) == 1 and 'прервана' in j[0] and '32.0' not in j[0] and 'lat' not in j[0], (n, k, m.asked, j))
    r = await pg.evaluate("async () => { localStorage.removeItem('velo:roadStop'); ErrLog.clear(); const real = overpass; overpass = (q, a, b, sig) => new Promise((_, no) => sig.addEventListener('abort', () => no(cancelErr()))); const c = new AbortController(); setTimeout(() => c.abort(), 300); let e = ''; try { await builtinRoute(" + A + ", 'xc', 'mixed', { sig: c.signal, quiet: true }); } catch (x) { e = x.code; } await new Promise(r => setTimeout(r, 200)); overpass = real; return [e, lsGet('roadStop', null), lsGet('roadDl', null), ErrLog.list().map(x => x.m)]; }")
    check('2.8 stopped by the app itself: no pause, v235: and nothing in the journal', r[0] == 'CANCELLED' and r[1] is None and r[2] is None and r[3] == [], r)
    r = await pg.evaluate("(() => { lsSet('roadStop', { t: 1 }); lsSet('roadDl', { t: 1, id: Life.id }); const o = [BK_SKIP.includes('roadDl') && BK_SKIP.includes('roadStop'), SYNC_SKIP.includes('roadDl') && SYNC_SKIP.includes('roadStop')]; localStorage.removeItem('velo:roadStop'); localStorage.removeItem('velo:roadDl'); return o; })()"); check('2.9 the marks go neither into a copy nor into the account', r == [True, True], r)
    check('2.10 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def keep(p):
    m = Net(); b, ctx, pg, log = await start(p, 9973, m); r = await pg.evaluate(ROUTE); check('3.1 BRouter silent: the built-in engine', r.get('spare') and m.asked == 1, (r, m.asked))
    await again(pg); r = await pg.evaluate(ROUTE); check('3.2 after a restart: the same roads, not downloaded again', r.get('spare') and not r.get('roads') and m.asked == 1, (r, m.asked))
    await again(pg); await ctx.set_offline(True); r = await pg.evaluate("async () => { const on = reallyOffline; reallyOffline = async () => true; try { const x = await routeVia(" + A + ", " + O + ", { quiet: true }); return x.engine; } catch (e) { return e.message; } finally { reallyOffline = on; } }"); await ctx.set_offline(False); check('3.3 …and without the internet', 'Встроенный' in r, r)
    r = await pg.evaluate("async () => { const m = await DB.get('kv', 'roadLastM'); await DB.put('kv', { ...m, t: Date.now() - 15 * 864e5 }); Graphs.online = null; return 1; }"); r = await pg.evaluate(ROUTE); check('3.4 kept for two weeks, then asked anew', r.get('spare') and m.asked == 2, (r, m.asked))
    check('3.5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def spare(p):
    m = Net(); m.roads = BIG; b, ctx, pg, log = await start(p, 9974, m); r = await pg.evaluate(ROUTE)
    check('4.1 too many roads: a route, not an error; by the cycling profile', r.get('roads') and r.get('n', 0) > 1 and m.osrm('bike') == 1 and m.osrm('car') == 0, (r, m.osrm('bike'), m.osrm('car')))
    check('4.2 …the warning: roads, a bicycle, the surface, cars', all(w in r.get('warn', '') for w in ('только по дорогам', 'велосипедный', 'покрытие', 'машины')), r.get('warn'))
    k = m.asked; r = await pg.evaluate(ROUTE); check('4.3 the same place again: not downloaded a second time', m.asked == k == 1 and r.get('roads'), (k, m.asked))
    j = await pg.evaluate(JRN); check('4.4 the reason in the journal', len(j) == 1 and 'Слишком много дорог' in j[0], j)
    r = await pg.evaluate("async () => { const out = {}; for (const [k, o, x] of [['hand', { engine: 'builtin' }, {}], ['round', {}, { avoid: [[32.02, 34.82, 50]] }], ['trails', {}, { trails: true }]]) try { const r = await routeVia(" + A + ", { ..." + O + ", ...o }, { quiet: true, ...x }); out[k] = r.engine; } catch (e) { out[k] = 'ERR'; } return out; }")
    check('4.5 an engine picked by hand, a way round a point, a search on trails are not swapped for roads', r == {'hand': 'ERR', 'round': 'ERR', 'trails': 'ERR'}, r)
    await pg.evaluate("showTab('routes'); routeSeg('plan'); $('#pl-fromgps').checked = false; Plan.wps = " + A + ".map((ll, i) => ({ ll, name: 'т' + i })); planChanged(); renderWps(); buildPlan(); 0"); await pg.wait_for_function("!document.getElementById('pl-result').hidden", timeout=15000); await pg.wait_for_timeout(300)
    r = await pg.evaluate("[document.getElementById('pl-result').innerText, !!Nav.route]"); check('4.6 «Построить»: the warning on the card, the navigation is not started by itself', 'покрытие может смениться' in r[0] and not r[1], (r[0][-400:], r[1]))
    m.fail.add('routing.openstreetmap.de'); r = await pg.evaluate(ROUTE); check('4.7 the second server is silent too: an error with the reason, no car route', 'Слишком много дорог' in r.get('err', '') and m.osrm('car') == 0, r)
    check('4.8 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def ab(p):
    m = Net(); m.roads = BIG; b, ctx, pg, log = await start(p, 9975, m)
    for kind in ('one', 'loop'):
        await pg.evaluate("k => { showTab('ab'); AB.a = " + A + "[0]; AB.b = " + A + "[1]; AB.kind = k; AB.terr = 'mixed'; AB.vars = []; abRender(); $('#ab-go').onclick(); }", kind); await pg.wait_for_function("!AB.busy", timeout=40000)
        r = await pg.evaluate("[AB.vars.length, AB.vars[0] && !!AB.vars[0].roads, document.getElementById('ab-res').innerText]"); check(f'5.1 «Из точки в точку» ({kind}): a cycling route by roads, said so', r[0] >= 1 and r[1] and 'покрытие может смениться' in r[2] and m.osrm('car') == 0, r)
    check('5.2 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

PARTS = {'update': update, 'stop': stop, 'keep': keep, 'spare': spare, 'ab': ab}
async def main():
    async with async_playwright() as p:
        for n in [a for a in sys.argv[1:] if a in PARTS] or PARTS: await PARTS[n](p)
    print(f'{sum(RES)}/{len(RES)} passed', flush=True); sys.exit(0 if RES and all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
