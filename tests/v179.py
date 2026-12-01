# v179 (the app's own audit, what really helps): the offline map along a route — a strip of ±1 km round its line (zoom 11–16, the
# base map and the MTB trails), from the plan card, the navigation panel and «Перед выездом», which says whether it is on the phone;
# remembered in the account as a strip (a new device downloads the strip, not a rectangle); ■ Стоп a little apart from ⏸ in the
# folded panel; the windows «Вы не на маршруте» and «Завершить поездку?» show the main choices, the rest under «Ещё варианты»;
# the automatic start refused by another tab writes nothing. Run: python3 tests/v179.py
import asyncio, sys, os, json, math, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
M = 1 / 110540; KX = 1 / (111320 * math.cos(LAT0 * math.pi / 180))
def pt(n, e): return [round(LAT0 + n * M, 7), round(LON0 + e * KX, 7)]
ROUTE = [pt(n, n) for n in range(0, 10001, 100)]   # ~14 km to the north-east: a long diagonal, the worst case for a rectangle
VIS = "(k => { const e = document.getElementById(k); return !!(e && e.offsetHeight && !e.closest('[hidden]')); })"
async def main():
    url = serve(9179)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=(LAT0, LON0))
        await pg.evaluate("setBase('ihm_mtb_he'); document.getElementById('dl-overlay').checked = true; caches.delete('velo-tiles-v1').then(() => caches.open('velo-tiles-v1')).then(c => { tileCache = c; })"); await pg.wait_for_timeout(300)
        # ---- 1. the strip
        r = await pg.evaluate(f"""(() => {{ const c = {json.dumps(ROUTE)}, L = corridorList(c), u = L.urls;
          const z16 = u.filter(x => /\\/16\\//.test(x)), ov = u.filter(x => x.includes('OverlayMTB')).length;
          // the rectangle round the same route at zoom 16 (what the screen's download would take)
          const xs = c.map(q => lon2x(q[1], 16)), ys = c.map(q => lat2y(q[0], 16)), rect = (Math.max(...xs) - Math.min(...xs) + 1) * (Math.max(...ys) - Math.min(...ys) + 1);
          const far = 'https://israelhiking.osm.org.il/Hebrew/mtbTiles/16/' + lon2x(34.88 + 5000 * {KX}, 16) + '/' + lat2y(32.09 + 1000 * {M}, 16) + '.png';
          return {{ n: u.length, key: L.key, z16: z16.length / 2, rect, ov, zs: [...new Set(u.map(x => +x.split('/').slice(-3)[0]))].sort((a, b) => a - b), far: u.includes(far) }}; }})()""")
        check('1. the strip along a 14 km diagonal route: zoom 11–16, the base map and the MTB trails, far fewer tiles than the rectangle round it', r['key'] == 'ihm_mtb_he' and r['zs'] == [11, 12, 13, 14, 15, 16] and r['ov'] > 0 and r['z16'] < r['rect'] * 0.6 and not r['far'], r)
        # ---- 2. «Перед выездом» says it is not on the phone, one tap downloads it
        await ctx.route('**/v1/forecast**', lambda r: r.fulfill(json={'hourly': {'time': [], 'temperature_2m': []}}, headers={'Access-Control-Allow-Origin': '*'}))
        await pg.evaluate("window.overpass = async () => ({ elements: [] }); S.preRide = true; saveS(); setMode('bike', true); lsSet('gkey', '')")
        await pg.evaluate(f"Nav.set({{ name: 'Полоса', coords: {json.dumps(ROUTE)} }})")
        await pg.wait_for_function("!document.getElementById('ask-pre').hidden && document.getElementById('pre-list').textContent.includes('вдоль маршрута')", timeout=15000)
        r = await pg.evaluate(f"({{ t: document.getElementById('pre-list').textContent, b: {VIS}('pre-off') }})")
        check('2. «Перед выездом»: «Офлайн-карты вдоль маршрута нет — без сети карта будет пустой», the button to download it', 'Офлайн-карты вдоль маршрута нет' in r['t'] and 'будет пустой' in r['t'] and r['b'], r['t'][r['t'].find('Офлайн'):][:120])
        await pg.click('#pre-off')
        await pg.wait_for_function("(window.__lastToasts || '').includes('Карта вдоль маршрута скачана')", timeout=120000)
        await pg.wait_for_function("document.getElementById('pre-list').textContent.includes('вдоль маршрута скачана')", timeout=15000)
        r = await pg.evaluate(f"(async () => ({{ have: await corridorHave(Nav.route.coords), b: {VIS}('pre-off'), keys: (await tileCache.keys()).length, n: corridorList(Nav.route.coords).urls.length, off: Off.maps()[0] }}))()")
        check('2b. downloaded: all the strip on the phone, the card says «скачана», the button gone', r['have'] == 1 and not r['b'] and r['keys'] >= r['n'], {k: r[k] for k in ('have', 'b', 'keys', 'n')})
        check('2c. remembered in the account as a strip (a new device downloads the strip)', r['off'] and r['off'].get('cor') and len(r['off']['cor']) > 10 and r['off']['layer'] == 'ihm_mtb_he' and r['off']['depth'] == 0, {k: (len(v) if isinstance(v, list) else v) for k, v in (r['off'] or {}).items()})
        r = await pg.evaluate("(() => { const a = Off.maps()[0]; return [tileList(a).length, corridorList(Nav.route.coords).urls.length]; })()")
        check('2d. the new-device list makes the same strip from it', r[0] == r[1], r)
        await pg.evaluate("preHide(true)")
        check('2e. the buttons on the plan card and the navigation panel', await pg.evaluate("!!document.getElementById('r-off') && !!document.getElementById('nav-off') && document.getElementById('nav-off').classList.contains('cordl')"))
        # ---- 3. «Вы не на маршруте» / «Завершить поездку?»
        await pg.evaluate("document.getElementById('ask-join').hidden = false"); await pg.wait_for_timeout(200)
        vis = await pg.evaluate("[...document.querySelectorAll('#ask-join button')].filter(b => b.offsetHeight).map(b => b.id)")
        check('3. «Вы не на маршруте»: the three main choices and «Ещё варианты»', vis == ['aj-start', 'aj-near', 'aj-no', 'aj-more'], vis)
        await pg.click('#aj-more'); await pg.wait_for_timeout(200)
        vis2 = await pg.evaluate("[...document.querySelectorAll('#ask-join button')].filter(b => b.offsetHeight).map(b => b.id)")
        check('3b. «Ещё варианты»: «Старт и финиш — где я», Google Maps when it applies (⇆ the other way stays in the main list when it applies)', 'aj-here' in vis2 and 'aj-more' not in vis2, vis2)
        await pg.evaluate("document.getElementById('ask-join').hidden = true"); await pg.wait_for_timeout(100); await pg.evaluate("document.getElementById('ask-join').hidden = false"); await pg.wait_for_timeout(200)
        check('3c. opened again: folded again', await pg.evaluate("[...document.querySelectorAll('#ask-join button')].filter(b => b.offsetHeight).map(b => b.id)") == vis)
        await pg.evaluate("document.getElementById('ask-join').hidden = true; document.getElementById('ask-stop').hidden = false"); await pg.wait_for_timeout(200)
        vis = await pg.evaluate("[...document.querySelectorAll('#ask-stop button')].filter(b => b.offsetHeight).map(b => b.id)")
        check('3d. «Завершить поездку?»: Сохранить, Удалить, «Ещё варианты», Продолжить', vis == ['st-save', 'st-del', 'st-more', 'st-cont'], vis)
        await pg.click('#st-more'); await pg.wait_for_timeout(200)
        vis = await pg.evaluate("[...document.querySelectorAll('#ask-stop button')].filter(b => b.offsetHeight).map(b => b.id)")
        check('3e. «Ещё варианты»: «Сохранить + файл GPX», «Только в Историю»', 'st-file' in vis and 'st-hist' in vis, vis)
        await pg.evaluate("document.getElementById('ask-stop').hidden = true; Nav.stop()")
        # ---- 4. the automatic start refused by another tab
        r = await pg.evaluate("""(() => { RideTabs.busy = () => true; let saved = 0; const ps = Ride.persist; Ride.persist = () => { saved++; };
          const t0 = Date.now() - 30000; AutoRec.quietUntil = 0; AutoRec.buf = [];
          for (let k = 0; k < 8; k++) AutoRec.onFix({ lat: 32.09 + k * 0.0002, lon: 34.88, alt: null, acc: 5, spd: 4, t: t0 + k * 4000 });
          Ride.persist = ps; return { st: Ride.status, n: (Ride.track || []).length, saved }; })()""")
        check('4. another tab records: the automatic start writes nothing (no track, no saved copy over theirs)', r['st'] == 'idle' and r['n'] == 0 and r['saved'] == 0, r)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 5. ■ apart from ⏸
        for vp in ((390, 844), (320, 640)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=vp)
            await pg.evaluate("Ride.start(); setCompact(true, true)"); await pg.wait_for_timeout(500)
            r = await pg.evaluate("(() => { const a = document.querySelector('#mini .mp').getBoundingClientRect(), b = document.querySelector('#mini .ms').getBoundingClientRect(), m = document.getElementById('mini').getBoundingClientRect(); return { gap: Math.round(b.left - a.right), in: b.right <= m.right + 1 && a.left >= m.left - 1, w: Math.round(b.width) }; })()")
            check(f'5. [{vp[0]} px] ■ Стоп at least 10 px from ⏸ (was 6, 3 on a small phone), both inside the panel', r['gap'] >= 10 and r['in'] and r['w'] >= 34, r)
            await b.close()
        for lang, w in (('en', ['More options', 'Map along the route']), ('he', ['אפשרויות', 'מפה לאורך המסלול'])):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            t = await pg.evaluate("[document.getElementById('aj-more').textContent, document.getElementById('nav-off').textContent, document.getElementById('st-more').textContent]")
            check(f'6. {lang}: translated', w[0] in t[0] and w[1] in t[1] and w[0] in t[2] and not re.search('[а-яА-Я]', ' '.join(t)) and not log['errors'], t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
