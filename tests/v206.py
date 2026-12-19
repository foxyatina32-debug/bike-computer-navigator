# v206 «Зелёный» look (Настройки → Экран): the dark slate layout with an emerald accent, a light map, the numbers in colour
# (speed amber, distance green, «осталось» blue), a speed bar under them (0…45 km/h), the route green unless a colour was
# chosen, the ridden line blue. «Тёмный» and «Как Google Maps» are unchanged; the choice survives a reload.
# Run: python3 tests/v206.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.08, 34.88
ROUTE = [[LAT0, LON0], [LAT0 + 0.004, LON0], [LAT0 + 0.004, LON0 + 0.004]]
FIX = "((a,o,s)=>onFix({coords:{latitude:a,longitude:o,accuracy:5,altitude:30,altitudeAccuracy:5,speed:s,heading:0},timestamp:Date.now()}))(%r,%r,%r)"
ST = """(() => { const b = document.body, cs = e => getComputedStyle(e), q = s => document.querySelector(s), bar = q('#m-sbar');
  return { body: ['md', 'mdk', 'vp', 'sun'].filter(c => b.classList.contains(c)), html: document.documentElement.classList.contains('vp'),
    dark: q('#map').classList.contains('darkmap'), meta: q('meta[name=theme-color]').getAttribute('content'),
    accent: cs(b).getPropertyValue('--gm-blue').trim(), route: css('--route'), track: css('--track'), line: Nav.line && Nav.line.options.color,
    speed: cs(q('#m-speed')).color, dist: cs(q('#m-dist')).color, rem: cs(q('#m-rem')).color,
    bar: cs(bar).display, barW: bar.querySelector('i').style.width,
    btns: [...document.querySelectorAll('#s-theme button')].map(x => [x.dataset.t, x.textContent.trim(), x.classList.contains('on')]) }; })()"""

async def main():
    url = serve(8846); m = Mocks()
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0))
        await pg.wait_for_timeout(800)
        await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false")
        await pg.evaluate(f"Nav.set({{name: 'Тест', noAsk: true, coords: {json.dumps(ROUTE)}}})"); await pg.wait_for_timeout(300)
        await pg.evaluate(FIX % (LAT0 + 0.0005, LON0, 5.0)); await pg.wait_for_timeout(600)
        s0 = await pg.evaluate(ST)
        check('1.1 Settings → Экран: three looks, «Зелёный» new, «Тёмный» chosen by default', [x[0] for x in s0['btns']] == ['dark', 'md', 'green'] and 'Зелёный' in s0['btns'][2][1] and s0['btns'][0][2], s0['btns'])
        check('1.2 «Тёмный» unchanged: dark map, yellow accent, pink route, no speed bar', s0['dark'] and s0['accent'] == '#fde047' and s0['route'] == '#ff5fae' and s0['bar'] == 'none' and s0['body'] == ['md', 'mdk'], s0)
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(300)
        await pg.click('#s-theme button[data-t=green]'); await pg.wait_for_timeout(500)
        await pg.evaluate("showTab('rec')"); await pg.evaluate(FIX % (LAT0 + 0.0010, LON0, 5.0)); await pg.wait_for_timeout(600)
        s1 = await pg.evaluate(ST)
        check('2.1 «Зелёный»: the dark layout with the green look, chosen and saved', s1['body'] == ['md', 'mdk', 'vp'] and s1['html'] and s1['btns'][2][2] and await pg.evaluate("S.theme") == 'green', s1['body'])
        check('2.2 the accent emerald, the phone bar colour dark', s1['accent'] == '#10b981' and s1['meta'] == '#020617', (s1['accent'], s1['meta']))
        check('2.3 the map light (not inverted)', s1['dark'] is False, s1['dark'])
        check('2.4 the route green (no colour chosen), the line on the map too; the ridden line blue', s1['route'] == '#34c759' and s1['line'] == '#34c759' and s1['track'] == '#38bdf8', (s1['route'], s1['line'], s1['track']))
        check('2.5 the numbers in colour: speed amber, distance green, «осталось» blue', s1['speed'] == 'rgb(251, 191, 36)' and s1['dist'] == 'rgb(52, 211, 153)' and s1['rem'] == 'rgb(125, 211, 252)', (s1['speed'], s1['dist'], s1['rem']))
        sp = await pg.evaluate("[parseFloat(document.querySelector('#m-sbar i').style.width), parseFloat(document.getElementById('r-bar').style.width) || 0, document.getElementById('m-sbar').classList.contains('nav')]")
        check('2.6 the bar under the numbers: navigating — the part of the route ridden (v214; the speed without a route)', s1['bar'] == 'block' and sp[2] and abs(sp[0] - sp[1]) < 0.2, sp)
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(200)
        for k in range(6): await pg.evaluate(FIX % (LAT0 + 0.0016 + k * 0.00015, LON0, 15.0)); await pg.wait_for_timeout(400)
        w = await pg.evaluate("[parseFloat(document.querySelector('#m-sbar i').style.width), curSpeed() * 3.6]")
        check('2.7 no route, faster than 45 km/h: the speed bar full, never past it', w[1] > 45 and w[0] == 100, w)
        await pg.evaluate(f"Nav.set({{name: 'Тест', noAsk: true, coords: {json.dumps(ROUTE)}}})"); await pg.wait_for_timeout(300)
        # a colour the rider chose stays
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(200)
        await pg.click('#s-rcol [data-c="#0a84ff"]'); await pg.wait_for_timeout(200)
        await pg.click('#s-theme button[data-t=dark]'); await pg.wait_for_timeout(300); await pg.click('#s-theme button[data-t=green]'); await pg.wait_for_timeout(300)
        r = await pg.evaluate("[css('--route'), Nav.line.options.color]")
        check('3.1 a route colour chosen by hand stays in «Зелёный»', r == ['#0a84ff', '#0a84ff'], r)
        await pg.evaluate("S.routeColor = null; saveS(); applyRouteColor(null)")
        await pg.click('#s-theme button[data-t=dark]'); await pg.wait_for_timeout(500)
        s2 = await pg.evaluate(ST)
        check('3.2 back to «Тёмный»: dark map, yellow accent, pink route, the bar and the colours gone', s2['dark'] and s2['accent'] == '#fde047' and s2['route'] == '#ff5fae' and s2['line'] == '#ff5fae' and s2['bar'] == 'none' and not s2['html'] and s2['body'] == ['md', 'mdk'] and s2['speed'] != s1['speed'], s2)
        await pg.click('#s-theme button[data-t=md]'); await pg.wait_for_timeout(400)
        s3 = await pg.evaluate(ST)
        check('3.3 «Как Google Maps» unchanged (no green look)', 'vp' not in s3['body'] and s3['bar'] == 'none', s3['body'])
        await pg.click('#s-theme button[data-t=green]'); await pg.wait_for_timeout(300)
        await pg.reload(); await pg.wait_for_timeout(1500)
        s4 = await pg.evaluate("[document.body.classList.contains('vp'), document.getElementById('map').classList.contains('darkmap'), S.theme]")
        check('4.1 after a reload: still «Зелёный», the map light', s4 == [True, False, 'green'], s4)
        check('4.2 no JS errors', not log['errors'], log['errors'][:3])
        bd = await pg.evaluate("APP_BUILD"); check('4.3 build 206 or later', int(bd) >= 206, bd)
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
