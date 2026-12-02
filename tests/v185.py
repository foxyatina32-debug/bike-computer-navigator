# v185: «Маршрут сюда» (a point on the map) on an MTB: BRouter has no «mtb-zossebart» answer («…недоступен — построено по
# «trekking»») and the one-way check of OpenStreetMap hangs (a busy server) — the route card still opens within seconds,
# the route unchecked; when the check answers in time, the wrong-way stretches are still shown on the card (v177).
# Run: python3 tests/v185.py
import asyncio, sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

class M(Mocks):
    def __init__(s): super().__init__(); s.ow = 0; s.late = []; s.hang = True; s.profs = []
    def later(s, sec, f):
        async def go():
            await asyncio.sleep(sec)
            try: await f()
            except Exception: pass
        s.late.append(asyncio.ensure_future(go()))
    async def handle(s, route):
        u = route.request.url
        if 'overpass' in u and '%2F*ow*%2F' in (route.request.post_data or ''):
            s.ow += 1
            if s.hang: s.later(60, lambda: route.fulfill(json={'elements': []})); return
            return await route.fulfill(json={'elements': []})
        if 'brouter.de' in u:
            s.profs.append(u.split('profile=')[1].split('&')[0])
            if 'profile=mtb-zossebart' in u: return await route.fulfill(status=500, body='profile not found')
        return await super().handle(route)

TOASTS = "[...document.querySelectorAll('.toast, #toast')].map(e => e.textContent).join(' | ')"
async def main():
    url = serve(9185)
    async with async_playwright() as p:
        m = M()
        st = [['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'brouter'})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(32.09, 34.88), storage=st)
        await pg.wait_for_timeout(1000)
        await pg.evaluate("window.__t = []; const t0 = toast; toast = (...a) => { window.__t.push(a[0]); return t0(...a); }")
        async def route_here(ll):
            await pg.evaluate(f"placePopup({json.dumps(ll)})"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('.leaflet-popup [data-pp=\"here\"]').click()")   # the card's «Маршрут сюда» (under the open sheet the 2nd time)
            await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#gq-body [data-v=\"quick\"]').click()")   # v186: «⚡ Сразу самая короткая»
        t0 = time.time(); await route_here([32.18782, 34.84673])
        ok = True
        try: await pg.wait_for_function("!document.getElementById('pl-result').hidden", timeout=20000)
        except Exception: ok = False
        dt = time.time() - t0
        ts = await pg.evaluate("window.__t")
        check('1. «mtb-zossebart» does not answer: built by «trekking», said so', 'trekking' in m.profs and any('trekking' in str(t) for t in ts), {'profiles': m.profs, 'toasts': ts})
        check('2. the one-way check hangs, yet the route card opens within seconds', ok and dt < 15 and m.ow > 0, {'card': ok, 'seconds': round(dt, 1), 'ow_requests': m.ow})
        s = await pg.evaluate("({nav: !document.getElementById('r-nav').hidden, dist: document.getElementById('r-dist').textContent, ow: document.getElementById('r-ow').hidden, go: document.getElementById('pl-go').textContent})")
        check('2b. the card: «Начать», the length; the button «Построить» back', s['nav'] and s['dist'] not in ('', '—') and s['go'] == 'Построить', s)
        # the check answering in time: the result as before (no stretches here → nothing on the card)
        m.hang = False; await pg.evaluate("OW.tiles.clear()")
        t0 = time.time(); await route_here([32.12, 34.90])
        await pg.wait_for_function("Plan.cand && Plan.cand.name === 'Точка на карте' && Plan.cand.coords[Plan.cand.coords.length - 1][0] < 32.13", timeout=20000)
        dt = time.time() - t0
        r = await pg.evaluate("({ow: Plan.cand.ow, card: !document.getElementById('pl-result').hidden})")
        check('3. the check answers: the route checked (ow = []), card open, fast', r['card'] and r['ow'] == [] and dt < 10, {'r': r, 'seconds': round(dt, 1)})
        check('4. no JS errors', not log['errors'], log['errors'][:3])
        for t in m.late: t.cancel()
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
