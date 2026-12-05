# v196: «Из точки в точку» — «➕ Ещё варианты» under the variants: each press adds new routes (through new points on both
# sides of the straight A–B line), as many presses as wanted; not the same as one already shown, not a dead-end spur to the
# point and back, not a huge detour; the new one is chosen, colours go round. On foot / by car too. Run: python3 tests/v196.py
import asyncio, sys, os, math
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
def hav(a, b):
    R = 6371000; p1, p2 = math.radians(a[1]), math.radians(b[1]); dp = p2 - p1; dl = math.radians(b[0] - a[0])
    return 2 * R * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))
SPUR = {'on': False, 'A': None, 'B': None}
def foot(v):   # the nearest point of the A–B road to v
    A, B = SPUR['A'], SPUR['B']; dx, dy = B[0] - A[0], B[1] - A[1]; t = ((v[0] - A[0]) * dx + (v[1] - A[1]) * dy) / (dx * dx + dy * dy)
    return (A[0] + dx * t, A[1] + dy * t)
def line(a, b, alt=0, n=30):
    return [[a[0] + (b[0] - a[0]) * k / n + math.sin(k / n * math.pi) * 0.004 * alt * (1 if alt % 2 else -1), a[1] + (b[1] - a[1]) * k / n, 20] for k in range(n + 1)]
def brouter(u):   # straight lines through the points (alternatives a little bent), or — SPUR — along the A–B road and a side road to the point and back
    q = parse_qs(urlparse(u).query); P = [tuple(map(float, x.split(','))) for x in q['lonlats'][0].split('|')]; alt = int(q.get('alternativeidx', ['0'])[0])
    pts = []
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        if SPUR['on']:
            ends = (SPUR['A'], SPUR['B']); near = lambda x: any(hav(x, e) < 5 for e in ends)
            if not near(b): seg = line(a, foot(b)) + line(foot(b), b)[1:]   # along the road, then the side road to the point
            elif not near(a): seg = line(a, foot(a)) + line(foot(a), b)[1:]   # back the side road, then along the road
            else: seg = line(a, b)
        else: seg = line(a, b, alt)
        pts += seg if not pts else seg[1:]
    L = sum(hav(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'track-length': str(round(L))}, 'geometry': {'type': 'LineString', 'coordinates': pts}}]}
async def main():
    url = serve(9196); m = Mocks(); m.brouter = brouter
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m)
        await pg.evaluate("setMode('bike', true); openAB(); AB.a = [32.08, 34.78]; AB.b = [32.12, 34.84]; abClear(); abRender()")
        await pg.click('#ab-go'); await pg.wait_for_function("AB.vars.length && !AB.busy", timeout=20000); await pg.wait_for_timeout(300)
        n0 = await pg.evaluate("AB.vars.length")
        check('0. the variants as before, «➕ Ещё варианты» under them', n0 == 3 and await pg.is_visible('#ab-more'), n0)
        seen = n0
        for press in range(1, 5):
            await pg.click('#ab-more'); await pg.wait_for_function("!AB.moreBusy", timeout=30000); await pg.wait_for_timeout(200)
            n = await pg.evaluate("AB.vars.length")
            check(f'{press}. press {press}: more variants ({seen} → {n}), the first new one chosen', n > seen and await pg.evaluate("AB.sel") == seen, n)
            seen = n
        r = await pg.evaluate("""(() => { const V = AB.vars, same = V.some((x, i) => V.some((y, k) => k > i && abSame(x, y)));
          const rows = document.querySelectorAll('#ab-res .abv'), cols = [...rows].map(e => e.querySelector('.sw').style.background);
          return { same, rows: rows.length, lines: AB.lines.length, cols: new Set(cols).size, short: Math.min(...V.map(v => v.distance)), long: Math.max(...V.map(v => v.distance)),
                   names: [...rows].map(e => e.querySelector('.t').textContent) }; })()""")
        check('5. none the same as another; every one listed and drawn, colours go round', not r['same'] and r['rows'] == seen == r['lines'] and r['cols'] == min(seen, 10), r)
        check('6. no huge detour (not over 2.5 × the shortest); numbered on', r['long'] <= r['short'] * 2.5 and r['names'][-1].startswith(f'Вариант {seen} '), r)
        check('7. the new variant rides like the others: «Ехать» takes the chosen one', await pg.evaluate("(() => { const v = AB.vars[AB.sel]; document.getElementById('ab-ride').click(); return !!Nav.route && Nav.route.coords.length === v.coords.length; })()"))
        # 8. new start/finish: the counter and the list start again
        await pg.evaluate("Nav.stop(); document.getElementById('ask-join').hidden = true; openAB(); AB.b = [32.13, 34.80]; abClear(); abRender()")
        check('8. moved B: the variants (and the extra ones) are cleared', await pg.evaluate("AB.vars.length === 0 && AB.more === 0 && !document.getElementById('ab-more')"))
        # 9. dead-end spurs are not offered
        await pg.click('#ab-go'); await pg.wait_for_function("AB.vars.length && !AB.busy", timeout=20000)
        SPUR.update(on=True, A=(34.78, 32.08), B=(34.80, 32.13)); k0 = await pg.evaluate("AB.vars.length")
        await pg.click('#ab-more'); await pg.wait_for_function("!AB.moreBusy", timeout=30000); await pg.wait_for_timeout(300)
        check('9. routes that go to the point and straight back are not added; it says so', await pg.evaluate("AB.vars.length") == k0 and 'Новых вариантов не нашлось' in await pg.evaluate("window.__lastToasts"), await pg.evaluate("AB.vars.length"))
        SPUR['on'] = False
        await pg.click('#ab-more'); await pg.wait_for_function("!AB.moreBusy", timeout=30000)
        check('9b. pressed again: it searches further and finds', await pg.evaluate("AB.vars.length") > k0)
        # 10. on foot: through our router
        await pg.evaluate("setMode('foot', true); openAB(); abClear(); abRender()")
        await pg.click('#ab-go'); await pg.wait_for_function("AB.vars.length && !AB.busy", timeout=20000)
        f0 = await pg.evaluate("AB.vars.length")
        await pg.click('#ab-more'); await pg.wait_for_function("!AB.moreBusy", timeout=30000)
        check('10. on foot: «Ещё варианты» adds too', await pg.evaluate("AB.vars.length") > f0, [f0, await pg.evaluate("AB.vars.length"), await pg.evaluate("window.__lastToasts")])
        await pg.evaluate("setMode('bike', true); openAB(); abClear(); abRender()"); await pg.click('#ab-go'); await pg.wait_for_function("AB.vars.length && !AB.busy", timeout=20000)
        await pg.click('#ab-more'); await pg.wait_for_function("!AB.moreBusy", timeout=30000); await pg.wait_for_timeout(500)
        check('11. the list shows the new variant (not scrolled back to the top)', await pg.evaluate("(() => { const e = document.querySelector('#ab-res .abv.on').getBoundingClientRect(), s = document.getElementById('sheet-ab').getBoundingClientRect(); return e.top >= s.top && e.bottom <= s.bottom; })()"))
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
