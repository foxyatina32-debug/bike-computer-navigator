# v191: a loop stays a loop after a reroute. Off a planned loop once — the way back to it; off again — again the way back,
# never «Маршрут перестроен к финишу» with the rest of the loop dropped (a rerouted line starts where the rider was, so its own
# ends no longer meet; the route's real start tells it is a loop). A route from A to B still gets the new way to its finish
# (tests/ownway.py 1). Off the route the panel has one more button: «🏁 К старту» on a loop (v192; was «🏠 Домой»), «🏁 К финишу» on other routes —
# one tap leads to the finish from here. Run: python3 tests/v191.py
import asyncio, sys, os, json, math
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
KX = 111320 * math.cos(LAT0 * math.pi / 180); KY = 110540
def ll(n, e): return [LAT0 + n / KY, LON0 + e / KX]
def m_of(p): return [round((p[0] - LAT0) * KY), round((p[1] - LON0) * KX)]
# a planned 8 km loop: 2 km north, 2 km east, 2 km south, 2 km west — back at the start
SQ = [(0, 0), (2000, 0), (2000, 2000), (0, 2000), (0, 0)]
LOOP = []
for (n0, e0), (n1, e1) in zip(SQ, SQ[1:]):
    k = int(math.hypot(n1 - n0, e1 - e0) / 50)
    LOOP += [ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k) + [40] for i in range(k)]
LOOP.append(ll(0, 0) + [40])
async def brouter(route):   # a straight way between the asked points, a point every 25 m
    q = parse_qs(urlparse(route.request.url).query)
    pts = [[float(v) for v in p.split(',')] for p in q['lonlats'][0].split('|')]
    line = []
    for (lo0, la0), (lo1, la1) in zip(pts, pts[1:]):
        d = math.hypot((la1 - la0) * KY, (lo1 - lo0) * KX); k = max(1, int(d / 25))
        line += [[lo0 + (lo1 - lo0) * i / k, la0 + (la1 - la0) * i / k, 40] for i in range(k)]
    line.append([pts[-1][0], pts[-1][1], 40])
    await route.fulfill(json={'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'track-length': '1000', 'filtered ascend': '0'},
        'geometry': {'type': 'LineString', 'coordinates': line}}]}, headers={'Access-Control-Allow-Origin': '*'})
SPY = """window.__said = []; { const s = window.say; window.say = function (t) { window.__said.push(t); try { return s.apply(this, arguments); } catch (e) {} }; }
  window.__sets = []; { const s1 = Nav.set.bind(Nav); Nav.set = function (o) { window.__sets.push({ rr: !!o.rr, tot: Math.round(cumDist(o.coords.filter(c => c && isFinite(c[0]))).pop()) }); return s1(o); }; } 0"""
async def main():
    url = serve(9191)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ll(0, 0)))
        await ctx.route('https://brouter.de/**', brouter)
        await pg.evaluate("window.overpass = async () => ({ elements: [] }); S.reroute = true; S.tofinish = false; saveS(); 0")
        await pg.wait_for_timeout(1000)
        await pg.evaluate(f"Nav.set({{ name: 'Кольцо', coords: {json.dumps(LOOP)}, opts: {{ bike: 'xc', terrain: 'road', engine: 'brouter', mode: 'bike' }}, noAsk: true, noPre: true }})")
        await pg.wait_for_timeout(500); await pg.evaluate(SPY)
        async def go(pts, step=7):
            for (n0, e0), (n1, e1) in zip(pts, pts[1:]):
                k = max(1, round(math.hypot(n1 - n0, e1 - e0) / step))
                for i in range(1, k + 1):
                    la, lo = ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k)
                    await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(1000)
        # along the loop 600 m, then off to the west (away from the loop)
        await go([(0, 0), (600, 0)])
        check('0. riding the loop', await pg.evaluate("Math.round(Nav.progress)") > 450 and await pg.evaluate("Nav.loopy"), await pg.evaluate("[Math.round(Nav.progress), Nav.loopy]"))
        await go([(600, 0), (600, -250)])
        await pg.wait_for_function("window.__sets.some(s => s.rr)", timeout=40000)
        s1 = await pg.evaluate("({ sets: window.__sets.slice(), said: window.__said.slice(), loopy: Nav.loopy, start: Nav.startLL })")
        check('1. off the loop once: the way back to it, the rest of the loop kept', s1['sets'][-1]['tot'] > 6000 and not any('к финишу' in (x or '') for x in s1['said']), s1)
        check('1b. the rerouted line no longer meets at its ends — the route\'s start is still the loop\'s', not s1['loopy'] and m_of(s1['start']) == [0, 0], [s1['loopy'], m_of(s1['start'])])
        # keep going away: off the rerouted line too — the second reroute
        n1 = len(s1['sets'])
        await pg.evaluate("Nav.lastReroute = 0")
        await go([(600, -250), (500, -450)])
        await pg.wait_for_function(f"window.__sets.length > {n1}", timeout=40000)
        s2 = await pg.evaluate("({ sets: window.__sets.slice(), said: window.__said.slice(), total: Math.round(Nav.route.total), end: Nav.route.coords[Nav.route.coords.length - 1] })")
        check('2. off it again: still the way back to the loop and the rest of it (was: «Маршрут перестроен к финишу», 600 m to go)', s2['total'] > 6000 and not any('к финишу' in (x or '') for x in s2['said']), s2)
        check('2b. it still ends at the loop\'s start', m_of(s2['end']) == [0, 0], m_of(s2['end']))
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 3. the button «🏁 К старту» / «🏁 К финишу» on the off-route panel (automatic rerouting off: the panel stays)
        VIS = "(k => { const e = document.getElementById(k); return !!(e && e.offsetHeight && !e.closest('[hidden]')); })"
        STRAIGHT = [ll(i * 50, 0) + [40] for i in range(61)]   # A→B: 3 km north
        for name, line, want in (('Кольцо', LOOP, '🏁 К старту'), ('Туда', STRAIGHT, '🏁 К финишу')):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ll(0, 0)))
            await ctx.route('https://brouter.de/**', brouter)
            await pg.evaluate("window.overpass = async () => ({ elements: [] }); S.reroute = false; S.tofinish = false; saveS(); 0")
            await pg.wait_for_timeout(1000)
            await pg.evaluate(f"Nav.set({{ name: '{name}', coords: {json.dumps(line)}, opts: {{ bike: 'xc', terrain: 'road', engine: 'brouter', mode: 'bike' }}, noAsk: true, noPre: true }})")
            await pg.wait_for_timeout(500); await pg.evaluate(SPY)
            async def go(pts, step=7):
                for (n0, e0), (n1, e1) in zip(pts, pts[1:]):
                    k = max(1, round(math.hypot(n1 - n0, e1 - e0) / step))
                    for i in range(1, k + 1):
                        la, lo = ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k)
                        await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(1000)
            await go([(0, 0), (500, 0)])
            check(f'3. [{name}] on the route: no extra button', not await pg.evaluate(f"{VIS}('nv-fin')"))
            await go([(500, 0), (500, -200)])
            await pg.wait_for_function("!document.getElementById('nv-act').hidden", timeout=30000)
            r = await pg.evaluate(f"[{VIS}('nv-fin'), document.getElementById('nv-fin').textContent, [...document.querySelectorAll('#nv-act button')].filter(b => b.offsetHeight).map(b => b.textContent)]")
            check(f'3b. [{name}] off the route: «{want}» next to «Перестроить» / «Скрыть на 2 мин»', r[0] and r[1] == want, r)
            box = await pg.evaluate("[...document.querySelectorAll('#nv-act button')].map(b => { const q = b.getBoundingClientRect(); return [Math.round(q.width), Math.round(q.height)]; })")
            check(f'3c. [{name}] the three buttons fit, each a big target', all(w >= 80 and h >= 48 for w, h in box), box)
            await pg.click('#nv-fin')
            await pg.wait_for_function("window.__sets.some(s => s.rr)", timeout=30000)
            s3 = await pg.evaluate("({ tot: Math.round(Nav.route.total), end: Nav.route.coords[Nav.route.coords.length - 1], said: window.__said.slice() })")
            fin = line[-1]
            check(f'3d. [{name}] the tap: a new way from here straight to the finish', m_of(s3['end']) == m_of(fin) and s3['tot'] < (900 if name == 'Кольцо' else 2900) and any(('к старту' if name == 'Кольцо' else 'к финишу') in (x or '') for x in s3['said']), s3)
            await pg.evaluate("S.tofinish = true; Nav.finBtn(true)")
            check(f'3e. [{name}] «always to the finish» in the settings: the button is not needed, not shown', not await pg.evaluate(f"{VIS}('nv-fin')"))
            check(f'no JS errors ({name})', not log['errors'], log['errors'][:3])
            await b.close()
        # ---- 4. a small phone (320 px): the three buttons stay inside the panel, no word cut
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(320, 640))
        await pg.evaluate(f"Nav.set({{ name: 'Кольцо', coords: {json.dumps(LOOP)}, noAsk: true, noPre: true }}); Nav.joined = true; Nav.render(true, 0)"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.getElementById('navb').classList.add('off'); document.getElementById('nv-act').hidden = false; Nav.finBtn(true)"); await pg.wait_for_timeout(300)
        # the widest common font (GitHub's runner falls back to DejaVu Sans)
        await pg.add_style_tag(content="#nv-act button{font-family:'DejaVu Sans',sans-serif !important}")
        r = await pg.evaluate("(() => { const n = document.getElementById('navb').getBoundingClientRect(), B = [...document.querySelectorAll('#nv-act button')].filter(b => b.offsetHeight); return { n: B.length, inside: B.every(b => b.getBoundingClientRect().right <= n.right - 8), whole: B.every(b => b.scrollWidth <= b.clientWidth + 1), h: B.map(b => Math.round(b.getBoundingClientRect().height)) }; })()")
        check('4. [320 px] «Перестроить», «Скрыть на 2 мин», «🏁 К старту» inside the panel, no word cut, 48 px tall', r['n'] == 3 and r['inside'] and r['whole'] and min(r['h']) >= 48, r)
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
