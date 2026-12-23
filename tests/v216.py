# Build 216: better loops in «Построить». Tails there and back are cut also when the way back is not the very same line (turned round
# at a roundabout, or on the other side of a divided road); a real switchback, and a tail to a place the rider asked for, stay.
# A busy BRouter server («killed by thread-priority-watchdog») is asked again for the same profile, «mtb-zossebart» never.
# Loops are chosen by length, the share ridden twice and asphalt; surfaces are counted again after a cut. Run: python3 tests/v216.py
import asyncio, sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
LIB = """(() => {
  const KX = 111320 * Math.cos(32.09 * Math.PI / 180), KY = 110540, P = (n, e) => [32.09 + n / KY, 34.88 + e / KX, 30];
  const path = pts => { const out = []; for (let i = 1; i < pts.length; i++) { const a = pts[i - 1], b = pts[i], k = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 10)); for (let j = 0; j < k; j++) out.push(P(a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k)); } out.push(P(...pts[pts.length - 1])); return out; };
  // a 2 × 2 km square; at (2000, 1000) a road goes north for `len` metres: out on one side, round a circle of radius R, back `gap` m aside
  const ring = (n, e, R) => { const o = []; for (let a = 200; a >= -20; a -= 20) o.push([n + R * Math.sin(a * Math.PI / 180) + R * .35, e + R * Math.cos(a * Math.PI / 180)]); return o; };
  const loop = (len, gap, R) => path([[0, 0], [2000, 0], [2000, 1000 - 0], [2060, 1000 - gap / 2], [2000 + len, 1000 - gap / 2], ...ring(2000 + len, 1000, R), [2000 + len, 1000 + gap / 2], [2060, 1000 + gap / 2], [2000, 1002], [2000, 2000], [0, 2000], [0, 0]]);
  window.T6 = { P, path, loop, m: c => Math.round(cumDist(c).pop()) };
})()"""
def geo(coords, prof, rows):
    return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': coords},
        'properties': {'track-length': '4000', 'filtered ascend': '10', 'messages': [['Longitude', 'Latitude', 'Elevation', 'Distance', 'WayTags']] + rows}}]}
class M6(Mocks):   # BRouter answers with a given HTTP status first
    def __init__(s): super().__init__(); s.plan = []; s.asked = []
    async def handle(s, route):
        u = route.request.url
        if 'brouter.de' in u:
            prof = re.search(r'profile=([^&]+)', u).group(1); s.asked.append(prof)
            if s.plan:
                st, body = s.plan.pop(0)
                if st != 200: return await route.fulfill(status=st, body=body, headers={'Access-Control-Allow-Origin': '*'})
        return await super().handle(route)
BUSY = (400, 'operation killed by thread-priority-watchdog after 12 seconds')
async def main():
    url = serve(9216)
    async with async_playwright() as p:
        m = M6()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'auto'})]])
        await pg.wait_for_timeout(1200); await pg.evaluate(LIB)
        # 1 — tails
        for name, a in (('a roundabout, legs 8 m apart', (1300, 8, 16)), ('a divided road, legs 20 m apart', (1500, 20, 18)), ('a short one, 200 m', (200, 8, 14))):
            r = await pg.evaluate("(a) => { const c = T6.loop(...a), v = [T6.P(2000 + a[0] - 30, 1000)], r = noSpurs({ coords: c, ascent: 0 }, v); return { before: T6.m(c), after: T6.m(r.coords), old: cutSpurs(c).cut, cut: r.spurs || 0, rep0: +repShare(c).toFixed(2), rep: +repShare(r.coords).toFixed(2), jump: Math.round(Math.max(...r.coords.slice(1).map((q, i) => hav(q, r.coords[i])))) }; }", list(a))
            check(f'1.1 {name}: the tail is cut, the loop stays', r['cut'] == 1 and r['old'] == 0 and 7950 <= r['after'] <= 8260 and r['jump'] <= 14, r)
        r = await pg.evaluate("(() => { const c = T6.loop(1300, 8, 16), P = T6.P(3300, 1000), r = noSpurs({ coords: c, ascent: 0 }, [T6.P(0, 1000), T6.P(1000, 2000)], [P]); return { same: r.coords.length === c.length }; })()")
        check('1.2 the way there and back to a place the rider asked for stays', r['same'], r)
        r = await pg.evaluate("(() => { const c = T6.loop(1300, 8, 16), r = noSpurs({ coords: c, ascent: 0 }, [T6.P(3200, 1000)], [T6.P(3280, 1000)]); return { same: r.coords.length === c.length }; })()")
        check('1.3 … also when one of the loop’s own points lies on it', r['same'], r)
        r = await pg.evaluate("(() => { const pts = [[0, 0], [0, 1500]]; for (let i = 0; i < 6; i++) { pts.push([10 + i * 15, i % 2 ? 1500 : 1750]); pts.push([10 + (i + 1) * 15, i % 2 ? 1500 : 1750]); } pts.push([1500, 1500], [1500, 0], [0, 0]); const c = T6.path(pts), r = noSpurs({ coords: c, ascent: 0 }, [T6.P(1500, 700), T6.P(700, 1500)]); return { same: r.coords.length === c.length }; })()")
        check('1.4 a mountain switchback is not taken for a tail', r['same'], r)
        r = await pg.evaluate("(() => { const c = T6.path([[0, 0], [2000, 0], [2000, 2000], [0, 2000], [0, 0]]), r = noSpurs({ coords: c, ascent: 0 }, [T6.P(2000, 1000), T6.P(1000, 2000)]); return { same: r.coords === c, rep: repShare(c) }; })()")
        check('1.5 a clean loop is not changed, nothing in it counts as ridden twice', r['same'] and r['rep'] < .02, r)
        r = await pg.evaluate("(() => { const c = T6.path([[0, 0], [30000, 0], [30000, 20000], [0, 20000], [0, 0]]); const t = performance.now(); noSpurs({ coords: c, ascent: 0 }, [T6.P(30000, 10000)]); repShare(c); return Math.round(performance.now() - t); })()")
        check('1.6 a 100 km loop is checked quickly', r < 1500, f'{r} ms')
        # 2 — surfaces after the cut
        r = await pg.evaluate("""(() => { const c = T6.loop(1300, 8, 16), T = T6.m(c), pr = { messages: [['Distance', 'WayTags'], [String(3060), 'highway=track surface=ground'], [String(T - 3060 - 5000), 'highway=residential surface=asphalt'], ['5000', 'highway=track surface=ground']] };
          const mix = brMix(pr, c), r = noSpurs({ coords: c, ascent: 0, mix }, [T6.P(3200, 1000)]), sum = a => a.reduce((x, y) => x + y, 0); return { len: T6.m(r.coords), sum: Math.round(sum(r.mix)), before: mix.map(Math.round), after: r.mix.map(Math.round) }; })()""")
        check('2.1 surfaces add up to the length left; the asphalt of the cut tail is gone', abs(r['len'] - r['sum']) <= 5 and r['before'][0] > 2500 and r['after'][0] < 300, r)
        # 3 — a busy server
        async def one(plan):
            m.plan = list(plan); m.asked = []
            return await pg.evaluate("(async () => { try { const r = await brouterRoute([[32.09, 34.88], [32.10, 34.90]], 'xc', 'mixed', { quiet: true }); return { eng: r.engine, sub: r.sub || null }; } catch (e) { return { err: e.message }; } })()")
        r = await one([BUSY]); check('3.1 dropped by the busy server: asked again for the same profile', m.asked == ['mtb', 'mtb'] and r.get('eng') == 'BRouter · mtb · MTB XC' and not r['sub'], (m.asked, r))
        r = await one([BUSY, (503, 'busy')]); check('3.2 … up to twice', m.asked == ['mtb'] * 3 and 'mtb' in r.get('eng', '') and not r['sub'], (m.asked, r))
        r = await one([BUSY] * 3); check('3.3 still busy: «trekking», and the card says so', m.asked == ['mtb'] * 3 + ['trekking'] and r.get('sub') == 'mtb' and 'вместо mtb' in r['eng'], (m.asked, r))
        r = await one([(500, '')]); check('3.4 a real refusal is not repeated; «mtb-zossebart» is never asked', m.asked == ['mtb', 'trekking'], (m.asked, r))
        r = await pg.evaluate("JSON.stringify([BIKES, AB_PROF]).includes('zossebart')"); check('3.5 no «mtb-zossebart» in the profile lists', not r)
        # 4 — which loop is chosen
        m.plan = []
        await pg.evaluate("""window.__rv = routeVia; window.__n = 0; showTab('routes'); routeSeg('plan'); document.getElementById('pl-fromgps').checked = true; document.getElementById('pl-loop-km').value = 8;
          window.__twice = T6.path([[0, 0], [2000, 0], [2000, 2000], [1940, 2000], [1940, 60], [100, 40], [0, 0]]); window.__there = T6.path([[0, 0], [2000, 0], [2000, 2000], [2000, 0], [0, 0]]); window.__good = T6.path([[0, 0], [2050, 0], [2050, 2050], [0, 2050], [0, 0]]);
          window.cutSpurs0 = cutSpurs; routeVia = async () => { const c = window.__n++ ? window.__good : T6.path([[0, 0], [1500, 0], [1500, 1000], [1500, 0], [1500, -1000], [1500, 5], [0, 5]]); return { coords: c, ascent: 40, mix: [0, 8000, 0, 0], engine: 'BRouter · test' }; }; 0""")
        await pg.evaluate("Plan.cand = null; buildLoop()"); await pg.wait_for_function('Plan.cand && Plan.cand.coords', timeout=15000)
        r = await pg.evaluate("({ n: window.__n, km: +(cumDist(Plan.cand.coords).pop() / 1000).toFixed(1), rep: repShare(Plan.cand.coords) })")
        check('4.1 «Кольцо от меня»: a loop ridden there and back is passed over for a clean one', r['rep'] < .05 and abs(r['km'] - 8.2) < .2 and r['n'] >= 2, r)
        await pg.evaluate("window.__n = 0; routeVia = async () => { window.__n++; return { coords: T6.path([[0, 0], [3000, 0], [3000, 30], [1500, 30], [1500, 1000], [1470, 1000], [1470, 12], [0, 12], [0, 0]]), ascent: 40, mix: [8000, 0, 0, 0], sub: 'mtb', engine: 'BRouter · trekking (вместо mtb) · MTB XC' }; }; Plan.cand = null; window.__lastToasts = ''; buildLoop()")
        await pg.wait_for_function('Plan.cand && Plan.cand.coords', timeout=15000); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ n: window.__n, eng: $('#r-eng').textContent, toast: window.__lastToasts })")
        check('4.2 nothing better around: at most 7 requests, and the card warns about the profile and the road ridden twice', r['n'] <= 7 and 'вместо mtb' in r['eng'] and 'дважды' in r['eng'] and 'дважды' in r['toast'], r)
        r = await pg.evaluate("""(() => { const me = [32.09, 34.88], q = { type: 'loop', km: 8, dir: null }, o = { bike: 'xc', terrain: 'mixed', mode: 'bike' }, mk = (line, x) => genItem({ kind: 'gen', name: 'x', line, asc: 40, mix: [0, 8000, 0, 0], opts: o, ...x }, me);
          const good = mk(window.__good), there = mk(window.__there), road = mk(window.__good, { mix: [8000, 0, 0, 0] }), sub = mk(window.__good, { sub: 'mtb' }); return [good, there, road, sub].map(i => Math.round(genScore(q, i, me))).concat([there.rep]); })()""")
        check('4.3 «Куда поедем?»: ridden twice, all asphalt and a replaced profile go below a clean dirt loop', r[0] < min(r[1:4]) and r[4] > .8, r)
        r = await pg.evaluate("(() => { const m = [8000, 0, 0, 0]; return [asphCost(m, { bike: 'xc', terrain: 'off' }), asphCost(m, { bike: 'road', terrain: 'road' }), asphCost(m, { bike: 'xc', terrain: 'road' }), asphCost(m, { bike: 'xc', terrain: 'mixed', mode: 'foot' })]; })()")
        check('4.4 asphalt counts against a loop only for a dirt bike off the roads', r[0] == 40 and r[1:] == [0, 0, 0], r)
        await pg.evaluate('routeVia = window.__rv; 0')
        # 5 — a loop to a place («Маршрут сюда»)
        r = await pg.evaluate("(async () => { const P = T6.P(3280, 1000); routeVia = async () => ({ coords: T6.loop(1300, 8, 16), ascent: 0, engine: 'x' }); const b = await genViaLoop(T6.P(0, 0), P, 11000, 90, -90, curOpts()); routeVia = window.__rv; return Math.round(Math.min(...b.coords.map(q => hav(q, P)))); })()")
        check('5.1 the loop through a chosen place still reaches it', r <= 40, f'{r} m')
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
