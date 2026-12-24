# v194: iPhone SE navigating on the Mapy.com map — SOS lay on the compass (the compass with its label and the Mapy logo fill
# the left column between the banner and the ride panel; the logo pushed SOS up onto the compass). Now SOS goes beside the
# compass, on the map, overlapping nothing (likewise without Mapy, where SOS touched the compass label by 5 px); where the left
# edge has room it stays there.
# Run: python3 tests/v194.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, UI2
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = "Nav.set({ name: 'Тест', noAsk: true, coords: [[32.09, 34.88], [32.10, 34.88], [32.11, 34.89], [32.12, 34.90]] })"
STATE = """(() => { const R = k => { const e = document.querySelector(k); if (!e || e.hidden || e.classList.contains('ovh')) return null; const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return null; const r = e.getBoundingClientRect(); return r.width ? r : null; };
  const s = R('#t-sos'), hit = (a, b, pad = 0) => !!(a && b && a.top < b.bottom + pad && a.bottom > b.top && a.left < b.right && a.right > b.left);
  const over = ['#t-compass', '#mapy-logo', '#locw', '#legend-tab', '#navb', '#hud', '#t-ret', '#t-mic', '#c-loc', '#z-in', '#z-out', '.top'].filter(k => hit(s, R(k), k === '#t-compass' ? 18 : 0));
  const top = s && document.elementFromPoint(s.left + s.width / 2, s.top + s.height / 2);
  return { sos: s && [Math.round(s.left), Math.round(s.top)], over, onTop: !!top && (top.id === 't-sos' || !!top.closest('#t-sos')), inScreen: !!s && s.top >= 0 && s.bottom <= innerHeight }; })()"""
async def main():
    url = serve(9194)
    async with async_playwright() as p:
        for name, vp in (('iPhone SE', (375, 667)), ('iPhone SE 1', (320, 568)), ('iPhone 15', (393, 852))):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=vp)
            await pg.wait_for_timeout(1000)
            # the full panel (iPhone SE 1st gen: the small panel, as riding — with the full one there is no room for SOS on any map)
            await pg.evaluate(f"showTab('rec'); Ride.start(); {ROUTE}; setFollow(true); setCompact({'true' if vp[0] < 330 else 'false'})"); await pg.wait_for_timeout(900)
            before = await pg.evaluate(STATE)
            await pg.evaluate("lsSet('mapykey', 'TEST'); setBase('mapy_basic')"); await pg.wait_for_timeout(1200)
            r = await pg.evaluate(STATE)
            check(f'1. [{name}] navigating on Mapy.com: SOS visible, on top, on nothing (compass and its label, the Mapy logo, the banner, the panel)', r['sos'] and r['onTop'] and r['inScreen'] and not r['over'], r)
            check(f'1b. [{name}] the Mapy logo stays visible (their terms)', await pg.evaluate("(e => !!e && !e.hidden && e.getBoundingClientRect().width > 0 && getComputedStyle(e).visibility !== 'hidden')(document.getElementById('mapy-logo'))"))
            if name == 'iPhone 15': check(f'2. [{name}] room on the left edge: SOS stays there (x = {before["sos"] and before["sos"][0]})', before['sos'] and before['sos'][0] < 20 and not before['over'], before)
            await pg.evaluate("setBase('ihm_mtb_he')"); await pg.wait_for_timeout(1000)
            r = await pg.evaluate(STATE)
            # iPhone SE with the full panel: no room on the left edge on any map (SOS touched the compass label by 5 px) — beside the compass
            check(f'3. [{name}] back on another map: SOS on nothing' + (' — on the left edge' if name != 'iPhone SE' else ' — beside the compass'), r['sos'] and r['onTop'] and not r['over'] and (UI2 or (r['sos'][0] < 20 if name != 'iPhone SE' else r['sos'][0] > 58)), r)   # the new view has a lower panel: only «on nothing»
            check(f'no JS errors ({name})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
