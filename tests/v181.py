# v181 (the owner: «I can't see which way to ride, and on a loop it tells me to turn round»): white chevrons «›» along the route —
# the one ridden, the one on the preview card, the one just built — pointing the way, denser or sparser with the zoom; the preview
# card has «⇆ Обратно» (the same route from its finish, seen again, «Поехали» rides it that way); a loop built here (with its
# options) ridden the other way at the start is turned round like a file's track, not «развернитесь»; a one-way built route still
# says «развернитесь». Run: python3 tests/v181.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
import ride
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LINE = [[32.09 + k * 0.0004, 34.88 + k * 0.0002, 50] for k in range(60)]   # ~3 km to the north-north-east
# the chevrons of one set: how many, and whether each points the way of the line (its tip further along than its arms)
ARR = """key => { const o = RArrows.get(key); if (!o) return null; const pl = o.layer.getLayers()[0]; if (!pl) return { n: 0 };
  const ll = pl.getLatLngs(), along = q => nearOn(o.c, o.cum, [q.lat, q.lng]).along;
  return { n: ll.length, fwd: ll.filter(a => along(a[1]) > (along(a[0]) + along(a[2])) / 2).length }; }"""
OPTS = {'bike': 'xc', 'terrain': 'mixed', 'engine': 'brouter', 'mode': 'bike'}
async def main():
    url = serve(9181)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        # ---- 1. the route being ridden
        await pg.evaluate(f"map.setView([32.1, 34.885], 15, {{ animate: false }}); Nav.set({{ name: 'Стрелки', coords: {json.dumps(LINE)}, noAsk: true }})"); await pg.wait_for_timeout(500)
        await pg.evaluate("map.setZoom(15, { animate: false })"); await pg.wait_for_timeout(400)
        a15 = await pg.evaluate(ARR, 'nav')
        check('1. the route being ridden: chevrons along it, every one pointing the way of the route', a15 and a15['n'] >= 5 and a15['fwd'] == a15['n'], a15)
        await pg.evaluate("map.setZoom(17, { animate: false })"); await pg.wait_for_timeout(400)
        a17 = await pg.evaluate(ARR, 'nav')
        check('1b. zoomed in: more of them (the same spacing on the screen)', a17['n'] > a15['n'] * 2, [a15['n'], a17['n']])
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(200)
        check('1c. navigation ended: the chevrons gone', await pg.evaluate("!RArrows.has('nav')"))
        # ---- 2. the preview card: the arrows and «⇆ Обратно»
        await pg.evaluate(f"saveRoute('Туда', {json.dumps(LINE)}, 'Файл: t.gpx').then(() => {{ showTab('routes'); routeSeg('mine'); renderRoutes(); }})"); await pg.wait_for_timeout(700)
        await pg.click('#rt-list [data-see]'); await pg.wait_for_timeout(600)
        a = await pg.evaluate(ARR, 'pv')
        check('2. the preview card: chevrons pointing the way; «⇆ Обратно» on the card', a and a['n'] >= 3 and a['fwd'] == a['n'] and await pg.evaluate("document.getElementById('nr-pv-rev').offsetHeight > 0"), a)
        await pg.click('#nr-pv-rev'); await pg.wait_for_timeout(500)
        r = await pg.evaluate(f"(() => {{ const it = NPV.it, o = RArrows.get('pv'); return {{ t: document.getElementById('nr-pv-t').textContent, first: it.line[0], startAtEnd: Math.abs(it.line[0][0] - {LINE[-1][0]}) < 1e-6, arrowsFrom: o && Math.abs(o.c[0][0] - {LINE[-1][0]}) < 1e-6 }}; }})()")
        a = await pg.evaluate(ARR, 'pv')
        check('2b. «⇆ Обратно»: the same route from its finish, named «(обратно)», the chevrons turned round', r['t'] == 'Туда (обратно)' and r['startAtEnd'] and r['arrowsFrom'] and a['fwd'] == a['n'], [r, a])
        await pg.click('#nr-pv-go'); await pg.wait_for_timeout(600)
        r = await pg.evaluate(f"({{ name: Nav.route && Nav.route.name, s: Nav.route && Math.abs(Nav.route.coords[0][0] - {LINE[-1][0]}) < 1e-6 }})")
        check('2c. «Поехали»: ridden that way (from the old finish)', r['name'] == 'Туда (обратно)' and r['s'], r)
        await pg.evaluate("Nav.stop()")
        await pg.click('.tabs [data-tab="routes"]'); await pg.wait_for_timeout(300); await pg.click('#rt-list [data-see]'); await pg.wait_for_timeout(400)
        await pg.click('#nr-pv-rev'); await pg.wait_for_timeout(300); await pg.click('#nr-pv-rev'); await pg.wait_for_timeout(300)
        check('2d. «⇆ Обратно» twice: back to the original way and name', await pg.evaluate(f"document.getElementById('nr-pv-t').textContent === 'Туда' && Math.abs(NPV.it.line[0][0] - {LINE[0][0]}) < 1e-6 && !NPV.it.rev"))
        await pg.evaluate("nearPvClose()")
        # ---- 3. the route just built
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        await pg.click('#pl-loop'); await pg.wait_for_function("Plan.cand && Plan.cand.name.startsWith('Кольцо')", timeout=20000); await pg.wait_for_timeout(500)
        a = await pg.evaluate(ARR, 'cand')
        check('3. the route just built: chevrons pointing the way', a and a['n'] >= 3 and a['fwd'] == a['n'], a)
        await pg.evaluate("clearCandidate()")
        check('3b. cleared: the chevrons gone', await pg.evaluate("!RArrows.has('cand')"))
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 4. riding the other way at the start
        m = Mocks()
        for kind in ('loop', 'one'):
            b, ctx, pg, log = await ride.open_app(p, url + '?lang=ru', m)
            rd = ride.Rider(pg); rd.x, rd.y = 0, -5
            await rd.fix(0, -5, 0)
            way = [(0, 0), (0, 400), (400, 400), (400, 0), (0, 0)] if kind == 'loop' else [(0, 0), (0, 400), (400, 400), (400, 900)]
            c = [ride.ll(x, y) + [40] for x, y in ride.dense(way)]
            await pg.evaluate(f"Nav.set({{ name: 'Построен', coords: {json.dumps(c)}, opts: {json.dumps(OPTS)} }})"); await pg.clock.run_for(1500)
            # loop: off the start, along its last side the other way; one way: from the start backwards on the same street
            await rd.go([(0, -5), (0, 0), (400, 0), (400, 200)] if kind == 'loop' else [(0, -5), (0, 0), (0, 150), (0, 40), (0, 5)], v=6)
            s = await pg.evaluate("({ said: window.__said.slice(), name: Nav.route && Nav.route.name, opts: Nav.route && Nav.route.opts, wrong: !!Nav.wrongWay })")
            if kind == 'loop':
                check('4. a loop built here (with its options), ridden the other way at the start: turned round, not «развернитесь»', any('развёрнут' in x.lower() for x in s['said'] if x) and not any('развернитесь' in x.lower() for x in s['said'] if x) and 'обратно' in (s['name'] or '') and s['opts'] == OPTS, {k: (v[-3:] if k == 'said' else v) for k, v in s.items()})
            else:
                check('4b. a one-way built route ridden backwards: still «развернитесь» (its way matters)', not any('развёрнут' in x.lower() for x in s['said'] if x) and (s['name'] or '') == 'Построен', s)
            check(f'no JS errors ({kind})', not log['errors'], log['errors'][:3])
            await b.close()
        for lang, w in (('en', 'Reverse'), ('he', 'הפוך')):   # «⇆ Обратно» was translated before (the routes list)
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            t = await pg.evaluate("document.getElementById('nr-pv-rev').textContent")
            check(f'5. {lang}: «⇆ Обратно» translated', w in t, t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
