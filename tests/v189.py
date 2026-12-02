# v189: the turn banner during navigation shows the street you turn onto AND the line «с улицы …» under it — on screen,
# not cut off (before, a street name made the instruction take both of the 2 allowed lines and «с улицы …» was clipped,
# although it was in the page). The instruction may take up to 3 lines (a long street name read whole on a small iPhone);
# a very long name is cut to 3 lines with «…»; iPhone SE and a big iPhone; both looks.
# Run: python3 tests/v189.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
A, C, B = (32.09, 34.88), (32.096, 34.88), (32.096, 34.888)   # north to the corner, then right (east)
ROUTE = [[A[0] + (C[0] - A[0]) * t / 30, A[1], None] for t in range(31)] + [[C[0], C[1] + (B[1] - C[1]) * t / 30, None] for t in range(1, 31)]
def way(i, tags, a, b): return {'type': 'way', 'id': i, 'tags': tags, 'geometry': [{'lat': a[0] - (b[0] - a[0]) * .1, 'lon': a[1] - (b[1] - a[1]) * .1}, {'lat': b[0] + (b[0] - a[0]) * .1, 'lon': b[1] + (b[1] - a[1]) * .1}]}
# what is really seen: each line of the banner text inside the banner's visible box (not clipped by any parent)
SEEN = """(() => { const t = document.getElementById('nv-txt'), m = t.querySelector('.nv-main'), s = t.querySelector('small:not(.nv-lm):not(.nv-then)');
  const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); if (!r.height) return false;
    for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const c = getComputedStyle(x); if (c.overflow !== 'visible' || c.overflowY !== 'visible') { const q = x.getBoundingClientRect(); if (r.top < q.top - 1 || r.bottom > q.bottom + 1) return false; } }
    return true; };
  const lh = m ? parseFloat(getComputedStyle(m).lineHeight) : 0;
  return { main: m ? m.innerText : null, mainSeen: vis(m), mainLines: m ? Math.round(m.getBoundingClientRect().height / lh) : 0, mainCut: m ? m.scrollHeight > m.clientHeight + 1 : null,
           from: s ? s.innerText : null, fromSeen: vis(s), nav: document.getElementById('navb').getBoundingClientRect().bottom, ui: document.getElementById('t-compass') ? document.getElementById('t-compass').getBoundingClientRect().top : null }; })()"""

async def run(p, url, ways, vp, theme='dark'):
    m = Mocks(); m.overpass = lambda u: {'elements': ways}
    b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vp, storage=[['velo:settings', json.dumps({'theme': theme, 'preRide': False, 'gsearch': False})]])
    await pg.evaluate(f"Nav.set({{name: 'T', coords: {json.dumps(ROUTE)}, noAsk: true}})")
    await pg.wait_for_function("Nav.route.cues[0].streets === true", timeout=10000)
    lat = A[0]
    for _ in range(6): lat += 0.0001; await ctx.set_geolocation({'latitude': lat, 'longitude': A[1], 'accuracy': 5}); await pg.wait_for_timeout(1000)
    return b, pg, log, await pg.evaluate(SEEN)

async def main():
    url = serve(9189)
    STREETS = [way(1, {'highway': 'residential', 'name': 'ביאליק', 'name:ru': 'Бялик'}, A, C), way(2, {'highway': 'residential', 'name': "ז'בוטינסקי", 'name:ru': 'Жаботинского'}, C, B)]
    LONG = [way(1, {'highway': 'residential', 'name:ru': 'Бялик'}, A, C), way(2, {'highway': 'residential', 'name:ru': 'Проспект Имени Зеэва Владимира Жаботинского и Менахема Бегина'}, C, B)]
    async with async_playwright() as p:
        for vp, tag in (((390, 844), 'iPhone'), ((375, 667), 'iPhone SE'), ((430, 932), 'iPhone Pro Max')):
            for theme in ('dark', 'md'):
                b, pg, log, s = await run(p, url, STREETS, vp, theme)
                check(f'[{tag}, {theme}] «Поверните направо на улицу Жаботинского» and «с улицы Бялик» both on screen', s['main'] == 'Поверните направо на улицу Жаботинского' and s['mainSeen'] and not s['mainCut'] and s['from'] == 'с улицы Бялик' and s['fromSeen'], s)
                if tag == 'iPhone' and theme == 'dark': await pg.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache', 'v189-banner.png'))
                check(f'[{tag}, {theme}] the banner does not run into the compass below it', s['ui'] is None or s['nav'] <= s['ui'] + 1, (s['nav'], s['ui']))
                check(f'[{tag}, {theme}] no JS errors', not log['errors'], log['errors'][:3]); await b.close()
        b, pg, log, s = await run(p, url, LONG, (375, 667))
        check('[iPhone SE] a very long street name: the instruction cut to 3 lines with «…», «с улицы Бялик» still seen', s['mainLines'] == 3 and s['mainCut'] and s['from'] == 'с улицы Бялик' and s['fromSeen'], s)
        check('no JS errors', not log['errors'], log['errors'][:3]); await b.close()
        b, pg, log, s = await run(p, url, [], (390, 844))
        check('no street data: the plain «Поверните направо», no extra line', s['main'] == 'Поверните направо' and s['mainSeen'] and s['from'] is None, s)
        check('no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)

asyncio.run(main())
