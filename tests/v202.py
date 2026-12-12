# v202: the marker sits on the route line while navigating (like Google Maps).
# GPS 10 m beside the route (riding along it) → the marker is drawn on the line; 60 m away (off the route) → the real
# position (auto-reroute off, so the route stays the same); no route → the real position; the ride log keeps the real fixes; a stopped route clears the snap.
# Run: python3 tests/v202.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.10, 34.88
KX = 111320 * math.cos(LAT0 * math.pi / 180); KY = 110540
def ll(n, e): return [LAT0 + n / KY, LON0 + e / KX]
STRAIGHT = [ll(i * 50, 0) + [20] for i in range(61)]                 # 3 km straight north along e = 0
MK = "(() => { const q = meMarker.getLatLng(); return [(q.lat - %r) * %r, (q.lng - %r) * %r]; })()" % (LAT0, KY, LON0, KX)

async def main():
    url = serve(8992)
    async with async_playwright() as p:
        m = Mocks()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=tuple(ll(0, 10)), storage=[['velo:settings', json.dumps({'orient': 'north', 'reroute': False})]])
        await pg.wait_for_timeout(1200)
        async def go(pts, step=8, wait=700, acc=8):
            for (n0, e0), (n1, e1) in zip(pts, pts[1:]):
                d = math.hypot(n1 - n0, e1 - e0); k = max(1, round(d / step))
                for i in range(1, k + 1):
                    la, lo = ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k)
                    await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': acc}); await pg.wait_for_timeout(wait)
        # 1. No route: the marker is where GPS says (10 m east)
        await go([(0, 10), (40, 10)])
        e = (await pg.evaluate(MK))[1]
        check('1 no route: the marker is at the real position', 7 < e < 13, f'{e:.1f} м east')
        # 2. Route along e = 0, GPS 10 m east of it → the marker on the line
        await pg.evaluate(f"Nav.set({{name: 'Трек', coords: {json.dumps(STRAIGHT)}}})"); await pg.wait_for_timeout(400)
        await go([(40, 10), (200, 10)])
        e = (await pg.evaluate(MK))[1]; sn = await pg.evaluate("!!Nav.snap")
        check('2.1 navigating 10 m beside the line: the marker is on the line', abs(e) < 1.5 and sn, f'{e:.1f} м east, snap {sn}')
        g = await pg.evaluate("[(GPS.fix.lon - %r) * %r]" % (LON0, KX))
        check('2.2 …the GPS fix itself is untouched (ride log / navigation get the real point)', 7 < g[0] < 13, f'{g[0]:.1f} м')
        # 3. Weak GPS (acc 15 → limit 22 m), 18 m beside: still on the line
        await go([(200, 10), (200, 18), (260, 18)], acc=15)
        e = (await pg.evaluate(MK))[1]
        check('3 weaker GPS, 18 m beside: still drawn on the line', abs(e) < 1.5, f'{e:.1f} м')
        # 4. Off the route (60 m east): the real position at once
        await go([(260, 18), (260, 60), (320, 60)], acc=8)
        e = (await pg.evaluate(MK))[1]; sn = await pg.evaluate("!!Nav.snap")
        check('4 60 m away from the route: the marker shows the real position', e > 50 and not sn, f'{e:.1f} м, snap {sn}')
        # 5. Back on the line: snapped again
        await go([(320, 60), (320, 5), (400, 5)])
        e = (await pg.evaluate(MK))[1]
        check('5 back on the route: on the line again', abs(e) < 1.5, f'{e:.1f} м')
        # 6. Route stopped: no snap, real position
        await pg.evaluate("Nav.stop()"); await go([(400, 5), (420, 5)])
        e = (await pg.evaluate(MK))[1]; sn = await pg.evaluate("Nav.snap")
        check('6 route stopped: the real position, snap cleared', 3 < e < 7 and sn is None, f'{e:.1f} м, snap {sn}')
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'\n{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)

asyncio.run(main())
