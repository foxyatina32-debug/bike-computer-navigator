# v156: a reroute while riding does not wait for the slowest request, retries soon after a failure;
# «Старт и финиш — где я сейчас» in the «Вы не на маршруте» dialog: from here to the start, the whole route, back here.
import asyncio, sys, os, json, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''))
LAT0, LON0 = 32.10, 34.88
KX = 111320 * math.cos(LAT0 * math.pi / 180); KY = 110540
def ll(n, e): return [LAT0 + n / KY, LON0 + e / KX]
STRAIGHT = [ll(i * 50, 0) + [20] for i in range(61)]   # 3 km straight north

class SlowMocks(Mocks):
    # The variants that avoid the road behind the rider («nogos») answer only after 12 s — a busy router.
    def __init__(s, delay=12): super().__init__(); s.delay = delay; s.times = []
    async def handle(s, route):
        u = route.request.url
        if 'brouter.de' in u:
            s.times.append(time.time())
            if 'nogos=' in u: await asyncio.sleep(s.delay)
        return await super().handle(route)

async def ride(ctx, pg, pts, step=8, wait=1000):
    for (n0, e0), (n1, e1) in zip(pts, pts[1:]):
        d = math.hypot(n1 - n0, e1 - e0); k = max(1, round(d / step))
        for i in range(1, k + 1):
            la, lo = ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k)
            await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(wait)

async def main():
    url = serve(8841)
    async with async_playwright() as p:
        # ---- 1. A slow router: the reroute is used once the quick answers are in, not after the slowest one.
        m = SlowMocks(); st = [['velo:settings', json.dumps({'orient': 'compass'})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=tuple(ll(0, 0)), storage=st)
        await pg.wait_for_timeout(1200)
        await pg.evaluate(f"Nav.set({{name: 'Трек', coords: {json.dumps(STRAIGHT)}}})"); await pg.wait_for_timeout(300)
        await ride(ctx, pg, [(0, 0), (300, 0)])
        await pg.evaluate("window.__rrAt = 0; (() => { const o = Nav.rejoin.bind(Nav); Nav.rejoin = function (a) { if (!window.__rrAt) window.__rrAt = performance.now(); return o(a); }; })()")
        # off to the east, one fix a second, until the reroute starts
        for k in range(1, 15):
            la, lo = ll(300, k * 15); await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(1000)
            if await pg.evaluate("!!window.__rrAt"): break
        await pg.wait_for_function("Nav.route && Nav.route.rr", timeout=20000)
        dt = await pg.evaluate("(performance.now() - window.__rrAt) / 1000")
        check('1.1 slow router (avoid variants answer after 12 s): rerouted in ≤ 5 s', 0 < dt <= 5, f'{dt:.1f} s')
        s = await pg.evaluate("({name: Nav.route.name, n: Nav.route.coords.length, rej: Nav.rejoining})")
        check('1.2 …the route is kept (way back + rest of the route)', s['name'] == 'Трек' and s['n'] > 20 and not s['rej'], s)
        check('1 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- 2. The router fails: the next try comes in ~6 s, not after the full pause.
        m = SlowMocks(); m.fail.add('brouter.de'); m.fail.add('overpass'); m.fail.add('routing.openstreetmap.de')
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=tuple(ll(0, 0)), storage=st)
        await pg.wait_for_timeout(1200)
        await pg.evaluate(f"Nav.set({{name: 'Трек', coords: {json.dumps(STRAIGHT)}}})"); await pg.wait_for_timeout(300)
        await ride(ctx, pg, [(0, 0), (300, 0)])
        await pg.evaluate("window.__rr = []; window.__end = []; (() => { const o = Nav.rejoin.bind(Nav); Nav.rejoin = function (a) { window.__rr.push(performance.now()); return Promise.resolve(o(a)).finally(() => window.__end.push(performance.now())); }; })()")
        for k in range(1, 30):
            la, lo = ll(300, 60 + k * 4); await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(1000)
            if await pg.evaluate("window.__rr.length >= 2"): break
        rr, en = await pg.evaluate("[window.__rr, window.__end]")
        gap = round((rr[1] - en[0]) / 1000, 1) if len(rr) >= 2 and en else None
        tot = round((rr[1] - rr[0]) / 1000, 1) if len(rr) >= 2 else None
        check('2.1 reroute failed: tried again ~6 s after the failure (was: 20 s after the previous try)', gap is not None and gap <= 7.5 and tot < 20, {'after failure': gap, 'between tries': tot})
        s = await pg.evaluate("({name: Nav.route.name, total: Math.round(Nav.route.total)})")
        check('2.2 …the route stays meanwhile', s['name'] == 'Трек' and abs(s['total'] - 3000) < 30, s)
        check('2 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- 3. Far from the route: «Старт и финиш — где я сейчас».
        ROUTE = [[32.10 + i * 0.001, 34.88, 20] for i in range(30)]
        HERE = (32.115, 34.8901)
        for lang, word in (('ru', 'где я сейчас'), ('en', 'where I am now'), ('he', 'איפה שאני עכשיו')):
            m = Mocks()
            b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, m, geo=HERE)
            await pg.wait_for_timeout(1500)
            await pg.evaluate(f"Nav.set({{name: 'Маршрут', coords: {json.dumps(ROUTE)}}})"); await pg.wait_for_timeout(300)
            await ctx.set_geolocation({'latitude': HERE[0], 'longitude': HERE[1], 'accuracy': 5}); await pg.wait_for_timeout(1500)
            await pg.click('#aj-more'); await pg.wait_for_timeout(150)   # v179: under «Ещё варианты»
            d = await pg.evaluate("({open: !document.getElementById('ask-join').hidden, vis: !document.getElementById('aj-here').hidden && document.getElementById('aj-here').offsetHeight > 0, txt: document.getElementById('aj-here').innerText, ids: [...document.querySelectorAll('#ask-join .btn')].filter(x => !x.hidden).map(x => x.id)})")
            check(f'3.1 [{lang}] the dialog has the «start and finish here» row (under «Ещё варианты»)', d['open'] and d['vis'] and word in d['txt'], d)
            if lang != 'ru': await b.close(); continue
            await pg.click('#aj-here'); await pg.wait_for_function("Nav.route && Nav.route.rr && Nav.startAt > 0", timeout=15000)
            r = await pg.evaluate(f"""(() => {{ const c = Nav.route.coords, me = {json.dumps(list(HERE))}, s = [32.10, 34.88], e = [32.129, 34.88];
                const ks = c.findIndex(p => hav(p, s) < 5), ke = c.findIndex(p => hav(p, e) < 5);
                return {{n: c.length, ks, ke, ap: Nav.route.ap, apTo: Nav.route.apTo, first: hav(c[0], me), last: hav(c[c.length - 1], me), approaching: Nav.approaching(), startAt: Math.round(Nav.startAt), loopy: Nav.loopy, ask: !document.getElementById('ask-join').hidden}}; }})()""")
            check('3.2 route: from here to the start, the whole route, then back here', r['first'] < 3 and r['last'] < 3 and r['ap'] > 1 and r['ks'] in (r['ap'] - 1, r['ap']) and r['ke'] - r['ap'] == 29 and r['n'] > r['ke'] + 1, r)
            check('3.3 …on the way to the start (start announced there), finish = here, dialog closed', r['apTo'] == 'start' and r['approaching'] and r['startAt'] > 0 and r['loopy'] and not r['ask'], r)
            an = await pg.evaluate("JSON.parse(localStorage.getItem('velo:activeNav') || 'null')")
            check('3.4 survives a reload (way-to-start mark, way back kept)', an and an.get('ap') == r['ap'] and an.get('apTo') == 'start' and len(an['coords']) == r['n'], an and {k: an.get(k) for k in ('ap', 'apTo')})
            check('3 no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
