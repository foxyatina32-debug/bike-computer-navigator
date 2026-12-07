# v198 (audit of 197): with the location refused, the warning «Нет доступа к геолокации» lay over the search results and took
# the tap meant for a place — now it steps away while the results are open. VoiceOver says «SOS» as written; the position
# marker is a picture, not a nameless button. The map's 40 px buttons (the search bar's 38) take a tap 44 px wide — Apple's
# minimum, a glove — while they look and stand as before. Run: python3 tests/v198.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, launch
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
TOP = """(() => { const b = document.querySelector('#gs-res [data-gi]'); if (!b) return null; const q = b.getBoundingClientRect(), t = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
  return t ? (t.closest('#gs-res') ? 'result' : t.closest('.geohelp') ? 'warning' : t.className || t.tagName) : null; })()"""
async def main():
    url = serve(9198); m = Mocks()
    m.photon = lambda u: {'features': [{'geometry': {'coordinates': [34.80, 32.10]}, 'properties': {'name': 'פארק הירקון', 'city': 'תל אביב', 'country': 'Israel'}}]}
    async with async_playwright() as p:
        # 1. location refused → search → the first result
        for vp in ((375, 667), (393, 852), (852, 393)):
            b, ctx = await launch(p, viewport={'width': vp[0], 'height': vp[1]}, is_mobile=True, has_touch=True, locale='ru-RU', service_workers='block')   # no geolocation permission
            await ctx.add_init_script("localStorage.setItem('velo:settings', JSON.stringify({ gsearch: true, preRide: false }))")
            await ctx.route('**/*', m.handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto(url + '?lang=ru'); await pg.wait_for_function('window.__appReady === true', timeout=20000)
            await pg.wait_for_function("!document.getElementById('geohelp').hidden", timeout=10000)
            await pg.fill('#gs-q', 'פארק הירקון'); await pg.press('#gs-q', 'Enter'); await pg.wait_for_selector('#gs-res [data-gi]', timeout=10000); await pg.wait_for_timeout(300)
            check(f'1. {vp[0]}×{vp[1]}, location refused: the first result is on top (not the warning)', await pg.evaluate(TOP) == 'result', await pg.evaluate(TOP))
            name = await pg.evaluate("document.querySelector('#gs-res [data-gi] b').textContent.split(',')[0]")
            await pg.tap('#gs-res [data-gi]'); await pg.wait_for_timeout(800)
            st = await pg.evaluate("({ closed: document.getElementById('gs-res').hidden, pop: (document.querySelector('.leaflet-popup') || {}).textContent || '' })")
            check(f'1b. {vp[0]}×{vp[1]}: the tap picks the place (the list closes, the place «{name}» is shown on the map)', st['closed'] and name and name in st['pop'], st)
            check(f'1c. {vp[0]}×{vp[1]}: the warning back once the list is closed (still no location)', await pg.evaluate("(e => !e.hidden && getComputedStyle(e).display !== 'none')(document.getElementById('geohelp'))"))
            check(f'no JS errors ({vp[0]}×{vp[1]})', not errs, errs[:3])
            await b.close()
        # 2. VoiceOver and the finger
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(375, 667), storage=[['velo:settings', json.dumps({'gsearch': True, 'preRide': False})]])
        await pg.wait_for_timeout(800)
        check('2. SOS: VoiceOver says what is written («SOS — экстренно»)', (await pg.get_attribute('#t-sos', 'aria-label')).startswith('SOS'))
        check('3. the position marker is not a nameless button (not focusable)', await pg.evaluate("![...document.querySelectorAll('.leaflet-marker-icon.me')].some(e => e.hasAttribute('tabindex') || e.getAttribute('role') === 'button')"))
        r = await pg.evaluate("""(() => { const out = {};
          for (const k of ['#z-in', '#z-out', '#t-mic', '#c-loc', '#t-layers', '#gs-mic', '#gs-add']) { const e = document.querySelector(k); const q = e && e.getBoundingClientRect(); if (!q || !q.width) { out[k] = 'hidden'; continue; }
            const ex = Math.max(0, (44 - q.width) / 2) - 0.5, ey = Math.max(0, (44 - q.height) / 2) - 0.5, hits = [[q.left - ex, q.top + q.height / 2], [q.right + ex - 1, q.top + q.height / 2], [q.left + q.width / 2, q.top - ey], [q.left + q.width / 2, q.bottom + ey - 1]]
              .map(([x, y]) => { const t = document.elementFromPoint(x, y); return !!t && (t === e || e.contains(t) || !!t.closest('button') && t.closest('button').parentElement === e.parentElement); });   // or the neighbour right beside it (the search bar: 4 px apart)
            out[k] = { size: [Math.round(q.width), Math.round(q.height)], hits }; }
          return out; })()""")
        bad = {k: v for k, v in r.items() if v != 'hidden' and not all(v['hits'])}
        check('4. the map buttons take a tap 44 px wide on every side (they look 40 / 38 px)', not bad and all(v == 'hidden' or min(v['size']) <= 44 for v in r.values()), bad or r)
        z = await pg.evaluate("(() => { const a = document.getElementById('z-in').getBoundingClientRect(), b = document.getElementById('z-out').getBoundingClientRect(), t = document.elementFromPoint(a.left + a.width / 2, (a.bottom + b.top) / 2); return { gap: b.top - a.bottom, mid: t && t.id }; })()")
        check('5. «+» and «−» still apart: between them neither takes the other\'s tap', z['gap'] >= 4 and z['mid'] not in ('z-in', 'z-out') or z['gap'] < 4 and z['mid'] in ('z-in', 'z-out', None), z)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
