# v210: a card on the map clear of the plates and buttons floating over it. In Safari's engine the place-name plate on the left
# lay on «➕ Заехать сюда» of a «Что по пути» card and caught the tap (the audit of 209). Now, after Leaflet's own pan, the map
# moves up or down just enough for the card to sit in a free band of its column; its buttons take the tap. Old and new view,
# the map turned (the heading up), a small phone; a card that is clear already does not move the map.
# Run: python3 tests/v210.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
# a marker placed so that its card (it opens above the marker) lies on the place plate; returns where the plate is
OPEN = """async ([dx, dy]) => {
  const lw = document.querySelector('#locw'); lw.hidden = false; document.getElementById('locw-cur').textContent = 'Петах-Тиква';
  const r = lw.getBoundingClientRect(), p = L.point(r.left + dx, r.bottom + dy), ll = map.containerPointToLatLng(p);
  window.__mk && map.removeLayer(window.__mk);
  window.__mk = L.marker(ll).addTo(map).bindPopup('<div class="pop"><h4>Кафе Тест</h4><div class="meta">через 1.2 км по маршруту</div><div class="row"><button class="btn pri sm" id="tp-via" onclick="window.__via=(window.__via||0)+1">➕ Заехать сюда</button></div></div>');
  window.__via = 0; window.__mk.openPopup(); return [r.left, r.top, r.right, r.bottom]; }"""
STATE = """() => { const el = document.querySelector('.leaflet-popup'), r = el.getBoundingClientRect(), b = document.querySelector('#tp-via').getBoundingClientRect();
  const hits = POPOBST.flatMap(q => [...document.querySelectorAll(q)]).filter(e => { if (e.closest('[hidden]') || e.classList.contains('ovh')) return false; const c = getComputedStyle(e); if (c.display === 'none' || c.visibility === 'hidden') return false;
    const o = e.getBoundingClientRect(); return o.width && o.height && o.left < r.right && o.right > r.left && o.top < r.bottom && o.bottom > r.top; }).map(e => e.id || e.className.split(' ')[0]);
  const at = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2);
  return { pop: [Math.round(r.top), Math.round(r.bottom)], hits, onBtn: !!(at && at.closest('#tp-via')) }; }"""

async def main():
    url = serve(8856); m = Mocks()
    async with async_playwright() as p:
        for name, vw, st, prep in [
            ('390, old view', (390, 844), [], None),
            ('390, new view', (390, 844), [['velo:ui2force', 'true']], None),
            ('320 × 568, new view, search on top', (320, 568), [['velo:ui2force', 'true'], ['velo:settings', json.dumps({'gsearch': True, 'preRide': False})]], None),
            ('390, map turned 90°', (390, 844), [], "map.setBearing(90)"),
        ]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vw, geo=(LAT0, LON0), storage=st)
            await pg.wait_for_timeout(700)
            if prep: await pg.evaluate(prep); await pg.wait_for_timeout(400)
            if name.startswith('390, old'): check('0.1 build 210', await pg.evaluate("+APP_BUILD >= 210"))
            plate = await pg.evaluate(OPEN, [40, 60]); await pg.wait_for_timeout(150)
            before = await pg.evaluate(STATE)
            await pg.wait_for_timeout(1100)
            after = await pg.evaluate(STATE)
            check(f'[{name}] the card opened on the place plate …', 'locw' in before['hits'], [plate, before])
            check(f'[{name}] … and moved clear of it and of every floating button', not after['hits'], after)
            check(f'[{name}] «➕ Заехать сюда» takes the tap', after['onBtn'], after)
            await pg.click('#tp-via'); check(f'[{name}] tapped: its action runs', await pg.evaluate("window.__via") == 1)
            # a card already clear: the map does not move
            await pg.evaluate("map.closePopup(); map.setView([32.09, 34.88], 15, { animate: false })"); await pg.wait_for_timeout(300)
            c0 = await pg.evaluate("(() => { const c = map.getCenter(); return [c.lat, c.lng]; })()")
            await pg.evaluate("""() => { const p = L.point(innerWidth / 2, innerHeight * .62), ll = map.containerPointToLatLng(p); window.__mk2 = L.marker(ll).addTo(map).bindPopup('<div class="pop"><h4>Вода</h4></div>', { autoPan: false }).openPopup(); }""")
            await pg.wait_for_timeout(120)
            free = await pg.evaluate("""() => { const r = document.querySelector('.leaflet-popup').getBoundingClientRect(); return POPOBST.flatMap(q => [...document.querySelectorAll(q)]).filter(e => !e.closest('[hidden]') && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && !e.classList.contains('ovh')).some(e => { const o = e.getBoundingClientRect(); return o.width && o.left < r.right && o.right > r.left && o.top < r.bottom && o.bottom > r.top; }); }""")   # on something as it opened?
            await pg.wait_for_timeout(1000)
            c1 = await pg.evaluate("(() => { const c = map.getCenter(); return [c.lat, c.lng]; })()")
            check(f'[{name}] a card that opens on nothing: the map stays put', free or (abs(c0[0] - c1[0]) < 1e-9 and abs(c0[1] - c1[1]) < 1e-9), [c0, c1, free])
            check(f'[{name}] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
