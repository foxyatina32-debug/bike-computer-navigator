# v197: the speedometer («Авто») at the side, not out on the map. On a wide screen it stood beside the place card, out on
# the map, though under SOS there was room — now it goes in the left column under SOS (the legend tab gives way: under it,
# or out of the way). On every screen: the left column first (above SOS, under it, anywhere in it), then the right column
# under the zoom buttons; only a small screen with no room at either edge puts it just beside the column. Never on another
# button or card; the legend tab never on it. Run: python3 tests/v197.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, UI2
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = "Nav.set({ name: 'Тест', noAsk: true, coords: [[32.09, 34.88], [32.10, 34.88], [32.11, 34.89], [32.12, 34.90]] }); setFollow(true)"
GEO = """(() => { const R = q => { const e = document.querySelector(q); if (!e || e.hidden || e.classList.contains('ovh')) return null; const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return null; const b = e.getBoundingClientRect(); return b.width ? [b.left, b.top, b.right, b.bottom] : null; };
  const o = {}; for (const k of ['#spdb', '#t-sos', '#hud', '#locw', '#t-compass', '#legend-tab', '#navb', '#z-in', '#z-out', '#c-loc', '#t-mic', '#t-ret', '#t-traffic', '#mapy-logo', '.top', '#nr-pv']) o[k] = R(k);
  o.wide = document.body.classList.contains('wide'); return o; })()"""
def hit(a, b): return bool(a and b and a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1])
# screens and states where the left or right edge has room (measured): the speedometer must be there
SMALL = {('iPhone SE 1', 'ride'), ('iPhone SE 1', 'nav'), ('iPhone SE лёжа', 'idle'), ('iPhone 15 лёжа', 'nav')}
async def main():
    url = serve(9197)
    async with async_playwright() as p:
        for name, vp in (('iPhone SE 1', (320, 568)), ('iPhone SE', (375, 667)), ('iPhone 15', (393, 852)), ('iPad', (820, 1180)),
                         ('iPhone SE лёжа', (667, 375)), ('iPhone 15 лёжа', (852, 393)), ('iPhone Pro Max лёжа', (932, 430)), ('iPad лёжа', (1180, 820)), ('ноутбук', (1366, 768))):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=vp)
            await pg.wait_for_timeout(800)
            await pg.evaluate("setMode('car', true); GPS.fix = { lat: 32.09, lon: 34.88, spd: 14, hdg: 0, acc: 5, t: Date.now() }; Spd.onFix(GPS.fix); placeGpxBtn()"); await pg.wait_for_timeout(500)
            for st, js in (('idle', '0'), ('ride', "showTab('rec'); Ride.start()"), ('nav', ROUTE)):
                await pg.evaluate(js + "; Spd.onFix(GPS.fix); placeGpxBtn()"); await pg.wait_for_timeout(900)
                g = await pg.evaluate(GEO); s, sos, hud = g['#spdb'], g['#t-sos'], g['#hud']
                mapw = hud[0] if g['wide'] and hud else vp[0]
                if not s:   # hidden only where the full panel leaves no map (the speed is in the panel)
                    check(f'[{name}, {st}] hidden only where the panel leaves no map', (name == 'iPhone SE лёжа' and st != 'idle') or (UI2 and (name, st) == ('iPhone SE 1', 'nav')), g); continue   # the new panel shows the speed in large figures
                over = [k for k in g if k not in ('#spdb', 'wide', '#hud' if g['wide'] else '') and isinstance(g[k], list) and hit(s, g[k])]
                check(f'[{name}, {st}] on no button or card; the legend tab not on it', not over and not hit(g['#legend-tab'], s), over)
                left = sos and abs(s[0] - sos[0]) < 2; right = s[2] >= mapw - 70
                if (name, st) in SMALL | ({('iPhone SE', 'nav'), ('iPhone SE лёжа', 'ride'), ('iPhone SE лёжа', 'nav')} if UI2 else set()):
                    edge = max([r[2] for r in (g['#locw'], sos) if r] + [g['#t-compass'][2] + 12 if g['#t-compass'] else 0]) + 12   # the left column's right edge (fonts change the place card's width)
                    check(f'[{name}, {st}] no room at either edge: just beside the left column', abs(s[0] - edge) <= 1 and not left or (UI2 and left), (s, edge))
                else: check(f'[{name}, {st}] at the side (left column, else right)', left or right, (s, sos))
                if g['wide'] and (name, st) not in SMALL:
                    check(f'[{name}, {st}] wide screen: in the column with SOS, right under it', left and 0 <= s[1] - sos[3] <= 16, (s, sos))
            check(f'no JS errors ({name})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
