# v174 (fourth audit, safety on a ride): a tap marked «drinking_water=no» is not counted as water; the built-in router's graph
# keeps closed points (a gate with bicycle=no / access=private, a ban «always» as a condition) and goes round them, an open
# gate or a ban only at some hours does not close; older downloaded areas are refreshed first; the start point: a fresh fix
# (≤ 2 min) is «here», an hour-old one is «the last known point · N мин назад» (A→B, the plan, a toast), the generator offers
# it as a choice; the service worker opens the copy of the app when the server answers 5xx; «Трассы рядом» answers within
# 25 s; «нет интернета» only when a real request fails. Run: python3 tests/v174.py
import asyncio, sys, os, json, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
HERE = os.path.dirname(os.path.abspath(__file__))
# a square: 1 → 2 → 3 straight (short), 1 → 4 → 5 → 3 round (long); node 2 carries the gate
def net(gate_tags, way_tags=None):
    nodes = [(1, 32.000, 34.900), (2, 32.002, 34.900), (3, 32.004, 34.900), (4, 32.000, 34.903), (5, 32.004, 34.903)]
    els = [{'type': 'node', 'id': i, 'lat': la, 'lon': lo} for i, la, lo in nodes]
    if gate_tags is not None: els.append({'type': 'node', 'id': 2, 'lat': 32.002, 'lon': 34.900, 'tags': dict(barrier='gate', **gate_tags)})
    els += [{'type': 'way', 'id': 10, 'nodes': [1, 2, 3], 'tags': dict(highway='track', **(way_tags or {}))}, {'type': 'way', 'id': 11, 'nodes': [1, 4, 5, 3], 'tags': {'highway': 'track'}}]
    return {'elements': els}
ROUTE = "j => { const G = makeGraph(compactOverpass(j)); const r = graphRoute(G, [[32.000, 34.900], [32.004, 34.900]], 'xc', 'mixed'); return r ? Math.round(cumDist(r.coords).pop()) : null; }"
SW_TEST = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8'), listeners = {}, store = new Map();
const cacheObj = { match: async k => store.get(typeof k === 'string' ? k : k.url) || null, put: async (k, v) => { store.set(typeof k === 'string' ? k : k.url, v); }, addAll: async () => {} };
class Resp { constructor(body, init = {}) { this.body = body; this.status = init.status || 200; this.ok = this.status >= 200 && this.status < 300; this.redirected = false; this.headers = {}; } clone() { return this; } }
let net = null;
const sb = { self: { addEventListener: (t, f) => { listeners[t] = f; }, location: { origin: 'https://x.test' }, skipWaiting: () => {}, clients: { claim: () => {} } },
  caches: { open: async () => cacheObj, match: async k => store.get(typeof k === 'string' ? k : k.url) || null, keys: async () => [], delete: async () => true },
  fetch: async () => net(), Request: class { constructor(u) { this.url = u; this.method = 'GET'; } }, Response: Resp, URL, setTimeout, Promise, console };
vm.createContext(sb); vm.runInContext(src, sb);
store.set('https://x.test/app/', new Resp('COPY'));   // v228: one copy of the page, under its address without «index.html»
async function go(fn) {
  net = fn; let p;
  listeners.fetch({ request: { method: 'GET', url: 'https://x.test/app/index.html', mode: 'navigate', headers: { has: () => false } }, respondWith: x => { p = x; }, waitUntil: x => { Promise.resolve(x).catch(() => {}); } });
  const r = await p; return r && r.body;
}
(async () => {
  const out = {};
  out.s503 = await go(async () => new Resp('ERR', { status: 503 }));
  out.s504 = await go(async () => new Resp('ERR', { status: 504 }));
  out.drop = await go(async () => { throw new TypeError('network'); });
  out.s200 = await go(async () => new Resp('FRESH', { status: 200 }));
  console.log(JSON.stringify(out));
})();
"""
async def main():
    url = serve(9174)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        # ---- 1. water
        r = await pg.evaluate("""[opoiType({ amenity: 'water_point', drinking_water: 'no' }), opoiType({ amenity: 'water_point' }), opoiType({ amenity: 'drinking_water' }), opoiType({ amenity: 'drinking_water', drinking_water: 'no' }),
          POI_T.find(x => x[0] === 'water')[3]({ amenity: 'water_point', drinking_water: 'no' }), POI_T.find(x => x[0] === 'water')[3]({ amenity: 'drinking_water' })]""")
        check('1. water: «drinking_water=no» is not water (both searches); a plain tap / water point is', r[0] != 'water' and r[1] == 'water' and r[2] == 'water' and r[3] != 'water' and r[4] is False and r[5] is True, r)
        # ---- 2. closed points
        d_open = await pg.evaluate(ROUTE, net(None)); d_gate = await pg.evaluate(ROUTE, net({}))
        d_no = await pg.evaluate(ROUTE, net({'bicycle': 'no'})); d_priv = await pg.evaluate(ROUTE, net({'access': 'private'}))
        d_privok = await pg.evaluate(ROUTE, net({'access': 'private', 'bicycle': 'yes'}))
        d_cond = await pg.evaluate(ROUTE, net({'bicycle:conditional': 'no @ (24/7)'})); d_cond2 = await pg.evaluate(ROUTE, net({'bicycle:conditional': 'no @ (Mo-Fr 07:00-09:00)'}))
        check('2. a gate with no tags lets the route through (the straight way)', d_gate == d_open and d_open < 500, [d_open, d_gate])
        check('2b. a gate with bicycle=no / access=private: the route goes round it', d_no > d_open + 300 and d_priv > d_open + 300, [d_open, d_no, d_priv])
        check('2c. access=private but bicycle=yes: through', d_privok == d_open, d_privok)
        check('2d. a ban «always» as a condition (no @ 24/7) closes; a ban at some hours does not', d_cond > d_open + 300 and d_cond2 == d_open, [d_cond, d_cond2])
        w = await pg.evaluate("[wayCost({ highway: 'track', 'bicycle:conditional': 'no @ (24/7)' }, 'xc', 'mixed'), wayCost({ highway: 'track', 'access:conditional': 'no @ (Mo-Su 00:00-24:00)' }, 'xc', 'mixed'), wayCost({ highway: 'track', 'bicycle:conditional': 'no @ (Sa)' }, 'xc', 'mixed') != null]")
        check('2e. a way banned «always» by a condition is closed; banned on Saturdays only stays open', w == [None, None, True], w)
        g = await pg.evaluate("[overpassGraphQuery(1, 2, 3, 4, 90).includes('node._[\"barrier\"]'), GRAPH_V, compactOverpass({ elements: [] }).v]")
        check('2f. the download asks for the points\' tags; the graph is version 2 (older areas are refreshed first)', g == [True, 2, 2], g)
        # ---- 3. the start point
        await pg.evaluate("GPS.fix = Object.assign({}, GPS.fix || {}, { lat: 32.2, lon: 34.95, acc: 5, t: Date.now() - 20 * 60e3 }); lsSet('lastFix', null); window.__lastToasts = ''")
        r = await pg.evaluate("(() => { const sf = startFix(); return { age: sf && Math.round(sf.age / 60e3), quiet: planStartQuiet(), ps: planStart(), t: window.__lastToasts }; })()")
        check('3. a 20-minute-old fix: not «here» (no quiet start), the start is «the last known point · 20 мин назад» and said so', r['age'] == 20 and r['quiet'] is None and r['ps'] == [32.2, 34.95] and '20 мин назад' in r['t'], r)
        await pg.evaluate("showTab('ab'); document.getElementById('ab-me').click()"); await pg.wait_for_timeout(200)
        check('3b. A→B «моё место»: called «Последняя известная точка · 20 мин назад»', 'Последняя известная точка · 20 мин назад' in await pg.evaluate("AB.an"), await pg.evaluate("AB.an"))
        await pg.evaluate("GPS.fix.t = Date.now() - 3600e3; window.__lastToasts = ''")
        r = await pg.evaluate("[planStart(), startFix(), window.__lastToasts]")
        check('3f. an hour-old fix: never an automatic start (no route from where you were an hour ago)', r[0] is None and r[1] is None, r)
        await pg.evaluate("showTab('routes'); routeSeg('plan'); genOpen({}, false)"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ t: document.querySelector('.gq-nogps') ? document.querySelector('.gq-nogps').textContent : '', b: !!document.getElementById('gq-last') })")
        check('3c. the generator: «Нет свежего GPS — откуда начать?» with «Последняя точка · 60 мин назад»', 'Нет свежего GPS' in r['t'] and 'Последняя точка · 60 мин назад' in r['t'] and r['b'], r)
        await pg.evaluate("document.getElementById('gq-last').click()"); await pg.wait_for_timeout(200)
        check('3d. chosen: the routes start there', await pg.evaluate("JSON.stringify(Gen.ans.start) === JSON.stringify([32.2, 34.95])"))
        await pg.evaluate("document.getElementById('ask-gen').hidden = true; GPS.fix.t = Date.now()")
        check('3e. a fresh fix: «here» again', await pg.evaluate("JSON.stringify(planStartQuiet()) === JSON.stringify([32.2, 34.95]) && startFix().age === 0"))
        # ---- 5. «Трассы рядом» within 25 s
        await pg.clock.install()
        await pg.evaluate("window.__ov = overpass; overpass = () => new Promise(() => {}); Near.items = []; loadNear()"); await pg.wait_for_timeout(200)
        a = await pg.evaluate("document.getElementById('nr-status').textContent")
        await pg.clock.run_for(26000); await pg.wait_for_timeout(300)
        z = await pg.evaluate("document.getElementById('nr-status').textContent"); await pg.evaluate("() => { overpass = window.__ov; }")
        check('5. «Трассы рядом», the servers silent: after 25 s why and «Обновить» (not endless)', '25 с' in z and 'Обновить' in z, [a, z])
        await b.close()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        # ---- 6. «no internet» only for real
        await pg.evaluate("Object.defineProperty(Navigator.prototype, 'onLine', { get: () => false, configurable: true })")
        r1 = await pg.evaluate("reallyOffline()")
        await ctx.route('**/version.json*', lambda r: r.abort())
        r2 = await pg.evaluate("reallyOffline()")
        check('6. the browser says «offline» but the network works → not offline (no false «нет интернета»); the request fails → offline', r1 is False and r2 is True, [r1, r2])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    # ---- 4. the service worker and a server failure
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f: f.write(SW_TEST); tp = f.name
    out = subprocess.run(['node', tp, os.path.join(HERE, '..', 'dima', 'sw.js')], capture_output=True, text=True, timeout=60)
    r = json.loads(out.stdout.strip() or '{}') if out.returncode == 0 else {'err': out.stderr[-300:]}
    check('4. the app page answered 503 / 504 → the copy on the phone opens (as with a lost network); 200 → the fresh page', r.get('s503') == 'COPY' and r.get('s504') == 'COPY' and r.get('drop') == 'COPY' and r.get('s200') == 'FRESH', r)
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
