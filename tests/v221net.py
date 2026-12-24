# v221 (audit of build 220, R01, R02, R04): network failures of the route servers, the warning about a substituted engine in every
# kind of search, and many quick searches. The failures come over the real network layer of the page (cut connection, 429, 503,
# silence, a web page instead of JSON, JSON without a route, no network). Run: python3 tests/v221net.py
import asyncio, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
# WebKit reports a request cut off by the page's own reload as a page error «… due to access control checks»: not an error of the app
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
CORS = {'Access-Control-Allow-Origin': '*'}
O = "{ bike: 'xc', terrain: 'mixed', engine: '%s', mode: 'bike' }"
RAW = re.compile(r'failed to fetch|load failed|unexpected|json|undefined|not a function|abort|typeerror|network', re.I)   # what a rider must not be shown

class Net:
    """The two route servers: `br` and `os` say how each answers, `n` counts the requests, `slow` — seconds before an answer."""
    def __init__(s): s.br = s.os = 'ok'; s.n = {'br': 0, 'os': 0}; s.slow = 0
    async def bad(s, route, k):
        if k == 'net': await route.abort('failed')
        elif k == 'silent': await asyncio.sleep(40); await route.abort('failed')
        elif k in ('429', '503'): await route.fulfill(status=int(k), body='<html>busy</html>', headers=CORS)
        elif k == 'html': await route.fulfill(body='<!doctype html><p>gateway</p>', content_type='text/html', headers=CORS)
        elif k == 'empty': await route.fulfill(json={'type': 'FeatureCollection', 'features': [], 'routes': []}, headers=CORS)
        elif k == 'junk': await route.fulfill(json={'features': [{'geometry': {'coordinates': [['a', 'b'], [None, 1]]}, 'properties': {}}], 'routes': [{'distance': 5, 'geometry': {'coordinates': [['x', 'y'], [1]]}, 'legs': []}]}, headers=CORS)
    async def handle(s, route):
        try:
            u = route.request.url.replace('%7C', '|').replace('%2C', ','); w = 'br' if 'brouter.de' in u else 'os'; s.n[w] += 1
            if s.slow: await asyncio.sleep(s.slow)
            k = getattr(s, w)
            if k != 'ok': return await s.bad(route, k)
            ll = re.search(r'lonlats=([^&]+)' if w == 'br' else r'/driving/([^?]+)', u).group(1)
            p = [list(map(float, x.split(','))) for x in re.split(r'[|;]', ll)]; c = []
            for a, b in zip(p, p[1:]):
                for t in range(40): c.append([a[0] + (b[0] - a[0]) * t / 40, a[1] + (b[1] - a[1]) * t / 40])
            c.append(p[-1])
            if w == 'br': return await route.fulfill(json={'features': [{'geometry': {'coordinates': [x + [50] for x in c]}, 'properties': {'track-length': '1000', 'filtered ascend': '10'}}]}, headers=CORS)
            return await route.fulfill(json={'code': 'Ok', 'routes': [{'distance': 1000, 'geometry': {'coordinates': c}, 'legs': [{'steps': []}]}]}, headers=CORS)
        except Exception: pass   # the page has cut the request off
async def page(p, port):
    n = Net(); b, ctx, pg, log = await open_app(p, serve(port) + '?lang=ru', Mocks())
    for g in ('**/*brouter.de/**', '**/routing.openstreetmap.de/**'): await ctx.route(g, n.handle)
    await pg.evaluate("lsSet('home', { name: 'Дом', ll: [31.95, 34.95] }); RO.bike = 'xc'; RO.mode = 'bike'; RO.engine = 'auto'; RO.terrain = 'mixed'; 0")
    return n, b, ctx, pg, log

ONE = """async o => { const t = Date.now(); try { const r = await genRoute([[31.95, 34.95], [31.97, 35.0]], o, { quiet: true, timeout: 2500 }); return { n: r.coords.length, warn: engWarn(r), ms: Date.now() - t }; } catch (e) { return { err: genErr(e), code: e.code || '', ms: Date.now() - t }; } }"""
async def one(pg, engine): return await pg.evaluate(ONE, {'bike': 'xc', 'terrain': 'mixed', 'engine': engine, 'mode': 'bike'})
KINDS = [('net', 'the connection is cut'), ('silent', 'no answer'), ('429', '429'), ('503', '503'), ('html', 'a web page instead of JSON'), ('empty', 'JSON without a route'), ('junk', 'JSON with broken coordinates')]

async def r01(p):
    n, b, ctx, pg, log = await page(p, 8431)
    r = await one(pg, 'auto'); check('R01.0 both servers work: the trail server, no warning', r.get('n', 0) > 10 and r['warn'] == '' and n.n['os'] == 0, (r, n.n))
    for k, name in KINDS:
        n.br, n.os, n.n = k, 'ok', {'br': 0, 'os': 0}
        r = await one(pg, 'auto'); check(f'R01.1 trail server: {name} → the roads of the second server, said so', r.get('n', 0) > 10 and 'только по дорогам' in r.get('warn', '') and n.n['os'] == 1, (r, n.n))
        n.n = {'br': 0, 'os': 0}
        r = await one(pg, 'brouter'); check(f'R01.2 chosen by hand, {name}: a clear refusal, no other engine', r.get('err') and not RAW.search(r['err']) and n.n['os'] == 0 and n.n['br'] >= 1, (r, n.n))
        n.os = k
        r = await one(pg, 'auto'); check(f'R01.3 both servers: {name} → a clear reason', r.get('err') and not RAW.search(r['err']) and r['ms'] < 25000, r)
    n.br, n.os, n.n = 'ok', 'net', {'br': 0, 'os': 0}
    r = await one(pg, 'osrm'); check('R01.4 OSRM chosen by hand and down: a clear refusal, BRouter not asked', r.get('err') and not RAW.search(r['err']) and n.n['br'] == 0, (r, n.n))
    await b.close()

LOOP = "{ type: 'loop', from: 'home', km: 30, dir: 90, terrain: 'mixed', climb: 'any', diff: 'any' }"
async def search(pg, q, tmo=60000):
    await pg.evaluate(f"window.__lastToasts = ''; genRun({q}); 0"); await pg.wait_for_function("Gen.st.built !== 'run'", timeout=tmo); await pg.wait_for_timeout(200)
    return await pg.evaluate("({ st: Gen.st.built, n: Gen.items.filter(x => x.kind === 'gen').length, warn: Gen.items.filter(x => x.kind === 'gen' && engWarn(x)).length, shown: Gen.shown.filter(x => x.kind === 'gen').length, txt: document.getElementById('gen-list').innerText, all: document.getElementById('gen-res').innerText })")
async def r01s(p):
    n, b, ctx, pg, log = await page(p, 8432)
    for k in ('net', '503', 'html'):
        n.br, n.os = k, 'ok'; r = await search(pg, LOOP)
        check(f'R01.5 the search of loops, trail server «{k}»: loops on roads', r['st'] == 'ok' and r['n'] >= 1 and r['warn'] == r['n'], r)
        n.os = k; r = await search(pg, LOOP)
        check(f'R01.6 the same with both down: finished, a clear reason on the screen', r['st'].startswith('err:') and not RAW.search(r['st'] + r['all']) and 'сервер' in r['all'], r)
    n.br = n.os = 'ok'; await ctx.set_offline(True)
    r = await search(pg, LOOP); await ctx.set_offline(False)
    check('R01.7 no network at all: finished, a clear reason', r['st'].startswith('err:') and not RAW.search(r['st'] + r['all']), r)
    r = await search(pg, LOOP); check('R01.8 the network is back: trails again, no warning', r['st'] == 'ok' and r['n'] >= 3 and r['warn'] == 0, r)
    check('R01.9 no JS errors', not errs(log), errs(log)[:3]); await b.close()

W = 'построено только по дорогам'
DEST = "dest: { name: 'Лес', ll: [31.99, 35.0] }"
MODES = [('loop from home', LOOP), ('one way', "{ type: 'one', km: 15, dir: 90, terrain: 'mixed', climb: 'any' }"), ('home', "{ type: 'tohome' }"), ('to a place', "{ type: 'topt', %s }" % DEST),
         ('through a place', "{ type: 'viapt', %s }" % DEST), ('inside an area', "{ type: 'loop', km: 12, area: [[32.05, 34.85], [32.05, 34.93], [32.12, 34.93], [32.12, 34.85]] }")]
async def r02(p, part):
    n, b, ctx, pg, log = await page(p, 8433 + part); n.br = '503'
    for name, q in MODES[part::2]:
        r = await search(pg, q)
        check(f'R02.1 {name}: every substituted route is marked, the list says so', r['n'] >= 1 and r['warn'] == r['n'] and r['txt'].count(W) == r['shown'], r)
        i = await pg.evaluate("Gen.shown.findIndex(x => x.kind === 'gen')")
        s = await pg.evaluate("i => { document.querySelector(`#gen-list [data-gv=\"${i}\"]`).click(); return new Promise(r => setTimeout(() => r(document.getElementById('nr-pv-s').textContent), 500)); }", i)
        check(f'R02.2 {name}: the preview says so', W in s, s)
        await pg.evaluate("window.__lastToasts = ''; document.getElementById('nr-pv-go').click()"); await pg.wait_for_timeout(1500)
        s = await pg.evaluate("({ nav: !!Nav.route, src: (Nav.route && Nav.route.source) || Nav.source || '', saved: JSON.stringify(lsGet('activeNav', null) || {}).includes('⚠'), t: window.__lastToasts })")
        check(f'R02.3 {name}: said again at the start', s['nav'] and W in s['t'], s)
        await pg.evaluate("Nav.stop(); nearPvClose(); 0"); await pg.wait_for_timeout(200)
    if part == 0:
        # the planner; saving keeps the mark
        await pg.evaluate("Plan.wps = [{ ll: [31.95, 34.95], name: 'А' }, { ll: [31.97, 35.0], name: 'Б' }]; document.getElementById('pl-fromgps').checked = false; builtinRoute = async p => ({ coords: Array.from({ length: 30 }, (_, i) => [p[0][0] + i * .0007, p[0][1] + i * .0017, 10]), distance: 5000, engine: 'Встроенный движок', ascent: 5 }); 0")
        eng = await pg.evaluate("buildPlan().then(() => document.getElementById('r-eng').textContent)")
        check('R02.4 the planner: «построено встроенным движком» by the route', 'построено встроенным движком' in eng, eng)
        await pg.evaluate("document.getElementById('r-save').onclick()"); await pg.wait_for_timeout(500)
        src = await pg.evaluate("DB.all('routes').then(l => l.map(r => r.source))"); check('R02.5 the saved route keeps the mark', len(src) == 1 and '⚠' in src[0], src)
        # there and back another way: the substituted piece marks the whole
        eng = await pg.evaluate("(async () => { const f = returnRoute; returnRoute = async c => ({ coords: c.concat(c.slice(0, -1).reverse()), note: '', back: { roads: true } }); Plan.base.r = { ...Plan.base.r, spare: undefined }; Plan.ret = 'one'; const b = document.querySelector('#r-ret [data-k=loop]'); b.disabled = false; await b.onclick(); returnRoute = f; return document.getElementById('r-eng').textContent; })()")
        check('R02.7 «кольцом»: the way back built by another server marks the route', W in eng, eng)
        # point to point: the sheet, the start, the saved copy
        await pg.evaluate("(async () => { openAB(); AB.a = [31.95, 34.95]; AB.b = [31.97, 35.0]; AB.kind = 'one'; await document.getElementById('ab-go').onclick(); })()")
        t = await pg.evaluate("document.getElementById('ab-res').innerText"); check('R02.8 «Из точки в точку»: the variant is marked', 'построено встроенным движком' in t, t[:300])
        await pg.evaluate("window.__lastToasts = ''; document.getElementById('ab-ride').onclick(); 0"); await pg.wait_for_timeout(800); t = await pg.evaluate("window.__lastToasts"); check('R02.9 … and said at the start', 'построено встроенным движком' in t, t); await pg.evaluate("Nav.stop()")
        # on foot and by car: the other server
        n.os = 'ok'; r = await pg.evaluate("(async () => { const w = async m => engWarn(await routeVia([[31.95, 34.95], [31.97, 35.0]], { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: m }, { quiet: true, timeout: 3000 })); return [await w('foot'), await w('car')]; })()")
        n.br, n.os = 'ok', '503'; r += await pg.evaluate("(async () => { const w = async m => engWarn(await routeVia([[31.95, 34.95], [31.97, 35.0]], { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: m }, { quiet: true, timeout: 3000 })); return [await w('foot'), await w('car')]; })()")
        check('R02.10 on foot and by car: marked when the other server built it, not marked when the usual one did', 'другим' in r[0] and r[1] == '' and r[2] == '' and 'другим' in r[3], r)
    check('R02.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def r04(p):
    n, b, ctx, pg, log = await page(p, 8436); n.slow = .25
    await pg.evaluate("""(() => { window.__a = { now: 0, top: 0 }; const f = window.fetch; window.fetch = (u, o) => { const mine = /brouter|routing\\.openstreetmap/.test(String((u && u.url) || u)); if (!mine) return f(u, o);
      __a.top = Math.max(__a.top, ++__a.now); return f(u, o).finally(() => __a.now--); }; })()""")
    await pg.evaluate("window.__lastToasts = ''; window.__stale = 0; 0")
    for i in range(10): await pg.evaluate(f"genRun({{ type: 'loop', from: 'home', km: {20 + i * 5}, dir: {i * 30}, terrain: '{('mixed', 'off')[i % 2]}', climb: 'any', diff: 'any' }}); 0"); await pg.wait_for_timeout(120)
    a = await pg.evaluate("({ ...__a, run: RQ.run, q: RQ.q.length, max: RQ.max })")
    check('R04.1 ten quick changes of the request: never more requests at once than the limit', a['top'] <= a['max'] and a['run'] <= a['max'], a)
    check('R04.2 what waited for the old searches is thrown away', a['q'] <= 12, a)
    await pg.wait_for_function("Gen.st.built !== 'run'", timeout=60000); await pg.wait_for_timeout(300)
    r = await pg.evaluate("({ km: Gen.q.km, kms: Gen.items.filter(x => x.kind === 'gen').map(x => Math.round(x.len / 1000)), t: window.__lastToasts, now: __a.now })")
    check('R04.3 only results of the last request (65 km), nothing from the stopped ones, no messages', r['km'] == 65 and r['kms'] and all(45 < k < 90 for k in r['kms']) and not r['t'] and r['now'] == 0, r)
    await pg.evaluate("__a.top = 0; for (let i = 0; i < 6; i++) genMore(); 0"); await pg.wait_for_timeout(1200)
    a = await pg.evaluate("({ ...__a, run: RQ.run, max: RQ.max })"); check('R04.4 «Ещё варианты» six times in a row: within the limit', 0 < a['top'] <= a['max'], a)
    await pg.wait_for_function("Gen.st.built !== 'run'", timeout=60000)
    # the Overpass queue: a stopped request leaves it
    r = await pg.evaluate("""(async () => { const c = new AbortController(), f0 = fetchJSON; let hung = 0; fetchJSON = (u, o) => new Promise((_, no) => { hung++; o && o.signal && o.signal.addEventListener('abort', () => no(cancelErr())); });
      const L = [1, 2, 3, 4, 5, 6].map(i => overpass('[out:json];node(' + i + ');out;', false, '', c.signal).then(() => 'ok', e => isCancel(e) ? 'cancel' : 'err ' + e.message)); await new Promise(z => setTimeout(z, 300)); c.abort();
      const out = await Promise.race([Promise.all(L), new Promise(z => setTimeout(() => z('hangs'), 4000))]); fetchJSON = f0; return { out, run: OVQ.run, q: OVQ.q.length, hung }; })()""")
    check('R04.5 OpenStreetMap requests of a stopped search end at once and free their places', r['out'] == ['cancel'] * 6 and r['run'] == 0 and r['q'] == 0, r)
    check('R04.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def main():
    async with async_playwright() as p:
        # the parts do not depend on one another: two at a time (each has a browser of its own)
        gate = asyncio.Semaphore(2)
        async def run(f):
            async with gate:
                try: await f
                except Exception as e: check(f'{f.__name__}: ran to the end', False, str(e)[:400])
        parts = {'r01': lambda: r01(p), 'r01s': lambda: r01s(p), 'r02/0': lambda: r02(p, 0), 'r02/1': lambda: r02(p, 1), 'r04': lambda: r04(p)}
        await asyncio.gather(*[run(f()) for k, f in parts.items() if not sys.argv[1:] or k in sys.argv[1:]])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
