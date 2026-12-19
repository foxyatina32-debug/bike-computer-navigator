# v214: the bar under the numbers of the small panel («Зелёный» look) — while navigating it shows the part of the route ridden
# (as «Пройдено» in the big panel), in the route's colour; without a route it is the speed bar again (v206). Old and new view.
# Run: python3 tests/v214.py
import asyncio, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ONE = [[32.09, 34.88 + i * 0.0005, 50] for i in range(41)]   # west → east, ~1.9 km
BAR = """(() => { const b = document.getElementById('m-sbar'), i = b.querySelector('i');
  return { nav: b.classList.contains('nav'), w: parseFloat(i.style.width) || 0, bg: getComputedStyle(i).backgroundImage, col: getComputedStyle(i).backgroundColor,
           disp: getComputedStyle(b).display, r: parseFloat(document.getElementById('r-bar').style.width) || 0, pct: document.getElementById('r-pct').textContent,
           kmh: curSpeed() * 3.6 }; })()"""

async def main():
    url = serve(8860); m = Mocks()
    async with async_playwright() as p:
        for name, st in [('old view', []), ('new view', [['velo:ui2force', 'true']])]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st, geo=(32.09, 34.88))
            if name == 'old view': check('0.1 build 214', await pg.evaluate("+APP_BUILD >= 214"))
            await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#s-theme button[data-t=green]').click()"); await pg.wait_for_timeout(400)
            await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(300)
            a = await pg.evaluate(BAR)
            check(f'[{name}] 1.1 no route: the bar is the speed bar (green → red), as before', not a['nav'] and a['disp'] == 'block' and 'gradient' in a['bg'] and abs(a['w'] - a['kmh'] / 45 * 100) < 1, a)
            await pg.evaluate(f"Nav.set({{ name: 'Т', coords: {json.dumps(ONE)}, noAsk: true }})"); await pg.wait_for_timeout(300)
            a = await pg.evaluate(BAR)
            check(f'[{name}] 1.2 a route set: the bar turns to the way ridden — empty at the start, the route colour, no gradient', a['nav'] and a['w'] == 0 and a['bg'] == 'none', a)
            t0 = int(time.time() * 1000)
            for k, lo in enumerate([34.88, 34.8825, 34.885, 34.8875, 34.89, 34.8925, 34.895]):
                await pg.evaluate(f"onFix({{ coords: {{ latitude: 32.09, longitude: {lo}, accuracy: 5, altitude: 50, altitudeAccuracy: 5, speed: 6, heading: 90 }}, timestamp: {t0 + k * 40000} }})")
                await pg.wait_for_timeout(120)
            await pg.wait_for_timeout(500)
            a = await pg.evaluate(BAR)
            rc = await pg.evaluate("getComputedStyle(document.body).getPropertyValue('--route').trim()")
            check(f'[{name}] 1.3 riding: about three quarters ridden — the bar and «Пройдено» in the big panel agree; not the speed', a['nav'] and 70 < a['w'] < 80 and abs(a['w'] - a['r']) < 0.2 and abs(a['w'] - a['kmh'] / 45 * 100) > 5, a)
            check(f'[{name}] 1.4 … in the route colour', a['bg'] == 'none' and a['col'] != 'rgba(0, 0, 0, 0)', (a['col'], rc))
            await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(300)
            a = await pg.evaluate(BAR)
            check(f'[{name}] 1.5 navigation stopped: the speed bar again', not a['nav'] and 'gradient' in a['bg'] and abs(a['w'] - a['kmh'] / 45 * 100) < 1, a)
            await pg.evaluate(f"Nav.set({{ name: 'Т2', coords: {json.dumps([[32.10, c[1], c[2]] for c in ONE])}, noAsk: true }})"); await pg.wait_for_timeout(300)
            a = await pg.evaluate(BAR)
            check(f'[{name}] 1.6 a new route starts from an empty bar (not the last one\'s share)', a['nav'] and a['w'] == 0, a)
            check(f'[{name}] 1.7 no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
