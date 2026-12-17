# v209: the folded panel's labels shown whole when the row has room («км/ч» under a lone «0» read «к…», «осталось» was cut);
# the numbers keep their room (tests/minifit.py). iPhone, the app from the home screen (iOS 26, see-through status bar): the page
# may end one status bar short of the screen's bottom — the map is stretched to the screen's edge (emulated here:
# navigator.standalone and a screen taller than the page). A browser tab and a page with no gap: as before.
# Run: python3 tests/v209.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = [[32.09 + i * 0.002, 34.88, 20] for i in range(120)]
# labels: none cut, none on another label, number or button, all inside the panel
LBL = """() => { const m = document.querySelector('#mini'), mr = m.getBoundingClientRect(), box = [], cut = [];
  for (const c of [...m.querySelectorAll('.c')].filter(c => c.offsetParent)) { const s = c.querySelector('span'), b = c.querySelector('b');
    const rt = document.createRange(); rt.selectNodeContents(s); const shortened = rt.getBoundingClientRect().width > s.getBoundingClientRect().width + .01; if (shortened) cut.push(s.textContent);   // to a fraction of a pixel: 28.08 in 28 reads «км…»
    const rg = document.createRange(); rg.selectNodeContents(s); const r = shortened ? s.getBoundingClientRect() : rg.getBoundingClientRect(); box.push(['L:' + s.textContent, r, c]);   // a shortened label: what is seen of it
    const rb = document.createRange(); rb.selectNodeContents(b); box.push(['N:' + b.textContent, rb.getBoundingClientRect(), c]); }
  for (const e of m.querySelectorAll('button')) if (e.offsetParent) box.push(['B:' + e.id, e.getBoundingClientRect(), e]);
  const hit = []; for (let i = 0; i < box.length; i++) for (let j = i + 1; j < box.length; j++) { const [na, a, ca] = box[i], [nb, b, cb] = box[j];
    if (ca !== cb && a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5) hit.push(na + '×' + nb); }
  return { cut, hit, out: box.filter(x => x[1].left < mr.left - .5 || x[1].right > mr.right + .5).map(x => x[0]), labels: box.filter(x => x[0][0] === 'L').map(x => x[0].slice(2)) }; }"""
# iPhone home-screen app with the gap: standalone, the screen 59 px taller than the page
STANDALONE = "Object.defineProperty(navigator, 'standalone', { get: () => true });"
def screen_h(h): return f"Object.defineProperty(screen, 'height', {{ get: () => {h} }}); Object.defineProperty(screen, 'width', {{ get: () => 430 }});"

async def main():
    url = serve(8855); m = Mocks()
    async with async_playwright() as p:
        # ---- 1. the labels, the screen of the report (430 × 932, green look, search on top) and the other phones
        for vw in [(430, 932), (390, 844), (375, 667), (320, 568)]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vw, storage=[['velo:settings', json.dumps({'theme': 'green', 'gsearch': True, 'preRide': False})]])
            await pg.wait_for_timeout(700)
            if vw[0] == 430: check('0.1 build 209', await pg.evaluate("+APP_BUILD >= 209"))
            r = await pg.evaluate(LBL)
            check(f'1.{vw[0]} idle: «км/ч» under «0» whole, nothing cut or overlapping', not r['cut'] and not r['hit'] and not r['out'] and 'км/ч' in r['labels'], r)
            await pg.evaluate(f"Nav.set({{name: 'T', coords: {json.dumps(ROUTE)}, noAsk: true}}); UI2.goOff = Nav.route"); await pg.wait_for_timeout(700)
            await pg.evaluate("setCompact(true)"); await pg.wait_for_timeout(400)
            r = await pg.evaluate(LBL)
            check(f'2.{vw[0]} a route loaded: «осталось» whole too', not r['cut'] and not r['hit'] and not r['out'] and 'осталось' in r['labels'], r)
            # riding, the row tight: whatever is shown is on nothing and inside the panel (a label may be shortened with «…»)
            await pg.evaluate("Ride.start(); Ride.dist = 17100; Ride.movingMs = 4651000; Nav.showRemaining(6210, 0); renderRecUI(); renderDash(); setCompact(true)"); await pg.wait_for_timeout(500)
            r = await pg.evaluate(LBL)
            check(f'3.{vw[0]} riding an hour: nothing on anything, all inside the panel', not r['hit'] and not r['out'], r)
            await pg.evaluate("Ride.stop(false)")
            check(f'4.{vw[0]} no JS errors', not log['errors'], log['errors'][:3])
            await b.close()

        # ---- 5. the map down to the screen's edge (iPhone home-screen app, the page 59 px short)
        # an init script before the page: open_app's own launch() wrapped for these three cases
        cases = [('5.1 home-screen app, the page one status bar short: the map down to the screen\'s edge', STANDALONE + screen_h(932), 873, 932),
                 ('5.2 home-screen app, no gap: the map as before', STANDALONE + screen_h(873), 873, 873),
                 ('5.3 a browser tab (not from the home screen): the map as before', screen_h(932), 873, 873)]
        for name, init, vh, want in cases:
            import harness
            orig = harness.launch
            async def launch2(pp, **opts):
                bb, cc = await orig(pp, **opts); await cc.add_init_script(init); return bb, cc
            harness.launch = launch2
            try:
                b, ctx, pg, log = await harness.open_app(p, url + '?lang=ru', m, viewport=(430, vh))
            finally:
                harness.launch = orig
            await pg.wait_for_timeout(2500)
            r = await pg.evaluate("({ bottom: Math.round(document.getElementById('map').getBoundingClientRect().bottom), lw: map.getSize().y, gap: getComputedStyle(document.documentElement).getPropertyValue('--mapgap').trim(), ih: innerHeight })")
            check(name, r['bottom'] == want and r['lw'] == want, r)
            if want == 932:
                # the tab bar and the panel stay where they were (above the page's bottom), only the map goes under
                t = await pg.evaluate("Math.round(document.querySelector('.tabs').getBoundingClientRect().bottom)")
                check('5.4 the tab bar stays on the page (not pushed off the screen)', t <= vh, t)
            check(f'{name[:3]} no JS errors', not log['errors'], log['errors'][:3])
            await b.close()

    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
