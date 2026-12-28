# v226: off the route while the trail server is slow or down → the way back is built by the second server in seconds, for every bike route
# (v225: only for a route that server had built itself). BRouter in time, or a little later, is preferred; a trail route is led back to its
# line, never replaced to the finish by the second server; a choice of the rider (BRouter only, on foot, a car) is not overruled.
# Run: python3 tests/v226.py [part …]
import asyncio, json, os, re, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from v225 import opened, go, line, geo, osrm, pt, HEARD, texts
from playwright.async_api import async_playwright

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
def between(a, b, k=20, side=0):   # a line from a to b ([lon, lat]); side — a bulge, to tell the two servers' ways apart
    return [[a[0] + (b[0] - a[0]) * i / k + side * min(i, k - i) / k, a[1] + (b[1] - a[1]) * i / k] for i in range(k + 1)]
class M(Mocks):   # slow — how long BRouter takes, err — its error; dead2 — the second server refuses; os — the ends the second one was asked for
    slow = 0; err = 0; dead2 = False
    def __init__(s): super().__init__(); s.os = []; s.br = 0
    async def handle(s, route):
        u = urllib.parse.unquote(route.request.url); H = {'Access-Control-Allow-Origin': '*'}
        try:
            if 'brouter.de' in u:
                s.br += 1; p = [list(map(float, x.split(',')[:2])) for x in re.search(r'lonlats=([^&]+)', u).group(1).split('|')]
                if s.slow: await asyncio.sleep(s.slow)
                return await route.fulfill(status=s.err, body='x', headers=H) if s.err else await route.fulfill(json=geo(between(p[0], p[-1], side=2e-4)), headers=H)
            if 'routing.openstreetmap.de' in u:
                p = [list(map(float, x.split(','))) for x in re.search(r'driving/([^?]+)', u).group(1).split(';')]; s.os.append(p[-1]); s.calls.append(u)
                return await route.abort('failed') if s.dead2 else await route.fulfill(json=osrm(between(p[0], p[-1])), headers=H)
        except Exception: return
        return await super().handle(route)
LINE = line((0, 0), (0, 3000), (2000, 3000)); FIN = LINE[-1]
MTB = {'mode': 'bike', 'bike': 'xc', 'terrain': 'off', 'engine': 'auto'}
def near(a, b): return abs(a[0] - b[0]) < 2e-5 and abs(a[1] - b[1]) < 2e-5
async def on(pg, opts=MTB, extra='', at=600, off=140):   # 600 m along the route, then 140 m aside; the reroute is called by the test
    await pg.evaluate("a => { S.reroute = false; S.tofinish = false; Nav.stop(); window.__say.length = 0; Nav.set({ name: 'Лес', noAsk: true, coords: a[0].map(c => [c[1], c[0], 50]), opts: a[1] }); %s; 0 }" % extra, [LINE, opts])
    for y in (at - 30, at - 10, at): await go(pg, 0, y, 5, 0); await pg.wait_for_timeout(700)
    for x in (off - 60, off - 20, off): await go(pg, x, at, 5, 90); await pg.wait_for_timeout(700)
async def call(pg, fn='Nav.rejoin(true)'):   # → seconds, and what is on the screen afterwards
    return await pg.evaluate("""async () => { document.querySelectorAll(".toast").forEach(e => { e.textContent = ""; }); const seen = new Set(), ob = new MutationObserver(() => document.querySelectorAll('.toast').forEach(e => seen.add(e.textContent)));
      ob.observe(document.body, { childList: true, subtree: true, characterData: true }); const t = performance.now(), r0 = Nav.route; await %s; const dt = (performance.now() - t) / 1000; await new Promise(z => setTimeout(z, 300)); ob.disconnect();
      const c = Nav.route.coords; return { dt, new: Nav.route !== r0, total: Math.round(Nav.route.total), warn: engWarn(Nav.route), toast: [...seen].join(' | '), first: hav(c[0], [GPS.fix.lat, GPS.fix.lon]), corner: c.some(p => hav(p, [%f, %f]) < 15), name: Nav.route.name, busy: Nav.rejoining }; }""" % (fn, pt(0, 3000)[1], pt(0, 3000)[0]))

async def back(p, url):
    m = M(); b, ctx, pg, log = await opened(p, url, m); m.slow = 14
    await on(pg); m.os.clear(); r = await call(pg)
    check('1.1 the trail server is silent: the way back is there in 2.5–6 s', r['new'] and 2 < r['dt'] < 6.5, r)
    check('1.2 …from the rider to the line, the rest of the route stays', r['first'] < 3 and r['corner'] and 4200 < r['total'] < 4700 and r['name'] == 'Лес', r)
    check('1.3 …said that the second server did it; the route itself is not marked as built by roads', 'запасной сервер' in r['toast'] and not r['warn'], r)
    check('1.4 …a trail route: the second server is not asked for a way of its own to the finish', m.os and not any(near(x, FIN) for x in m.os), m.os)
    check('1.5 …the voice says it as usual', any('аршрут' in x for x in texts(await pg.evaluate(HEARD))), await pg.evaluate(HEARD))
    m.slow = 4; await on(pg); r = await call(pg)
    check('1.6 the trail server a little late (4 s): its way is preferred', r['new'] and r['dt'] < 7.5 and 'запасной' not in r['toast'] and m.os, r)
    m.slow = .8; await on(pg); m.os.clear(); r = await call(pg)
    check('1.7 in time: the second server is not asked', r['new'] and r['dt'] < 4 and not m.os, (r, m.os))
    m.slow = 0; m.err = 500; await on(pg); m.os.clear(); r = await call(pg)
    check('1.8 it answers with an error: the second one at once', r['new'] and 'запасной сервер' in r['toast'] and m.os, r); print('     ', round(r['dt'], 1), 's')
    m.dead2 = True; await on(pg); t0 = await pg.evaluate("Math.round(Nav.route.total)"); r = await call(pg)
    check('1.9 both down: the route stays, the next try is free to start', not r['new'] and r['total'] == t0 and not r['busy'], (r, t0))
    check('1.10 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def finish(p, url):
    m = M(); b, ctx, pg, log = await opened(p, url, m); m.slow = 14
    await on(pg); r = await call(pg, 'Nav.toFinish(false)')
    check('2.1 «к финишу», the trail server is silent: built by the second one, marked «по дорогам»', r['new'] and r['dt'] < 6.5 and not r['corner'] and 'только по дорогам' in r['warn'] and 'запасной сервер' in r['toast'], r)
    m.slow = 0; r = await call(pg, 'Nav.toFinish(false)')
    check('2.2 …the next time by the trail server: the mark is gone', r['new'] and not r['warn'] and 'запасной' not in r['toast'], r)
    m.slow = 14; await on(pg, {**MTB, 'bike': 'road', 'terrain': 'road'}); m.os.clear(); r = await call(pg)
    check('2.3 a road bike: the way to the finish competes too', r['new'] and any(near(x, FIN) for x in m.os), (r, m.os))
    await on(pg, extra="Nav.route.ap = 200; Nav.route.apTo = 'start'"); r = await call(pg)
    check('2.4 on the way to the start: rebuilt by the second server, the route stays whole', r['new'] and r['dt'] < 6.5 and r['corner'] and await pg.evaluate("Nav.route.ap > 0 && Nav.route.apTo === 'start'"), r)
    check('2.5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def choice(p, url):
    m = M(); b, ctx, pg, log = await opened(p, url, m); m.slow = 3.2
    for nm, o in (('BRouter chosen', {**MTB, 'engine': 'brouter'}),):
        await on(pg, o); m.os.clear(); r = await call(pg)
        check(f'3.1 {nm}: the second server is not asked', r['new'] and not m.os, (r, m.os))
    await pg.evaluate("setRO({ mode: 'foot' }); 0"); await on(pg, {**MTB, 'mode': 'foot'}); m.os.clear(); r = await call(pg)
    check('3.2 on foot: goes the usual way, no bicycle roads', r['new'] and not any('routed-bike' in c for c in m.calls), r)
    check('3.3 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def ride(p, url):   # as on the road: the app itself notices and rebuilds
    m = M(); b, ctx, pg, log = await opened(p, url, m); await on(pg, off=60); m.slow = 14
    await pg.evaluate("S.reroute = true; Nav.lastReroute = 0; window.__say.length = 0; window.__r0 = Nav.route; window.__off = performance.now(); 0")
    for x in (70, 85, 100, 115, 130, 145, 160): await go(pg, x, 600, 5, 90); await pg.wait_for_timeout(900)
    try: await pg.wait_for_function("Nav.route !== window.__r0", timeout=12000); ok = True
    except Exception: ok = False
    dt = await pg.evaluate("(performance.now() - window.__off) / 1000"); print('     ', round(dt, 1), 's after leaving the route')
    s = await pg.evaluate("({ total: Math.round(Nav.route.total), off: document.getElementById('navb').classList.contains('off') })")
    check('4.1 a wrong turn on a trail route, the server silent: rebuilt by itself', ok and s['total'] > 4000, s)
    await pg.wait_for_timeout(2500); h = await pg.evaluate(HEARD); check('4.2 …and said', any(re.search('перестроен|вернитесь', x) for x in texts(h)), h)
    check('4.3 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

PARTS = {'back': back, 'finish': finish, 'choice': choice, 'ride': ride}
async def main():
    url = serve(8926)
    async with async_playwright() as p:
        for k in sys.argv[1:] or PARTS:
            try: await PARTS[k](p, url)
            except Exception as e: check(f'{k}: ran to the end', False, repr(e)[:500])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
