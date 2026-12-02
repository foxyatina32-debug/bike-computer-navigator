# v188: simpler still — no manual offline downloads (Settings: «💾 Хранилище» only — the map cache, its size, «Очистить кэш
# карт»; no «📥 Офлайн» buttons on the route card, the navigation panel and «Перед выездом»; «Новое устройство» offers only
# location and compass and no longer opens by itself); Pro always on (no switch: every map, the keys, the engine choice);
# no «Тёмная карта» switch — «Тёмный» darkens the map, «Как Google Maps» keeps it light (the mini maps too).
# Run: python3 tests/v188.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = [[32.09 + i * 0.0003, 34.88 + i * 0.0001, 40 + i] for i in range(40)]
VIS = "(sel => { const e = document.querySelector(sel); if (!e) return false; for (let x = e; x && x.nodeType === 1; x = x.parentElement) { const c = getComputedStyle(x); if (c.display === 'none' || c.visibility === 'hidden' || x.hidden) return false; } return e.getClientRects().length > 0; })"

async def main():
    url = serve(9188)
    async with async_playwright() as p:
        # a rider who had switched Pro off and the dark map off, no keys
        st = [['velo:pro', 'false'], ['velo:settings', json.dumps({'darkmap': False, 'preRide': False, 'gsearch': False})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), storage=st)
        await pg.evaluate("showTab('profile'); document.querySelectorAll('details.grp').forEach(d => d.open = true)"); await pg.wait_for_timeout(300)
        s = await pg.evaluate("({ sum: document.querySelector('details.grp[data-g=off] summary').innerText, txt: document.querySelector('details.grp[data-g=off]').innerText })")
        check('1. Settings: «💾 Хранилище» — the cache size and «Очистить кэш карт»; no downloads, no MBTiles, no offline routing',
              'Хранилище' in s['sum'] and 'Очистить кэш карт' in s['txt'] and not any(w in s['txt'] for w in ('Подготовить район', 'MBTiles', 'Офлайн-маршрутизация', 'Скачать дороги', 'Офлайн-карта видимой')), s)
        v = await pg.evaluate("[...['#prep-go', '#dl-go', '#rg-go', '#mb-file', '#mu-go', '#s-mapupd']].map(x => [x, (" + VIS + ")(x)])")
        check('2. the old download controls are not on screen', not any(x[1] for x in v), v)
        a = await pg.evaluate("({ pro: isPro(), sw: !!document.getElementById('s-pro'), keys: (" + VIS + ")('#k-tf') && (" + VIS + ")('#g-key'), adv: document.querySelector('details.grp[data-g=adv] summary').innerText })")
        check('3. Pro always on (even if it was off), no switch; the keys are shown', a['pro'] and not a['sw'] and a['keys'] and 'Pro' not in a['adv'], a)
        d = await pg.evaluate("({ sw: !!document.getElementById('s-darkmap'), map: document.getElementById('map').classList.contains('darkmap'), on: darkMapOn() })")
        check('4. no «Тёмная карта» switch; «Тёмный» darkens the map (even if it was off)', not d['sw'] and d['map'] and d['on'], d)
        await pg.click('#s-theme [data-t="md"]'); await pg.wait_for_timeout(300)
        check('5. «Как Google Maps» — the map light', not await pg.evaluate("document.getElementById('map').classList.contains('darkmap')"))
        await pg.click('#s-theme [data-t="dark"]'); await pg.wait_for_timeout(300)
        check('6. back to «Тёмный» — the map dark again', await pg.evaluate("document.getElementById('map').classList.contains('darkmap')"))
        # route card and navigation: no «📥» buttons
        await pg.evaluate(f"DB.put('routes', {{ id: 'r1', name: 'Сингл', coords: {json.dumps(ROUTE)}, dist: 4000, asc: 40, created: Date.now(), src: 'test', source: 'GPX', wpts: [] }})")
        await pg.evaluate(f"Nav.set({{ name: 'Сингл', coords: {json.dumps(ROUTE)}, noAsk: true }})"); await pg.wait_for_timeout(500)
        c = await pg.evaluate("[...document.querySelectorAll('.cordl')].map(e => [e.id, (" + VIS + ")('#' + e.id)])")
        check('7. no «📥 Офлайн» / «Карта вдоль маршрута» buttons anywhere', c and not any(x[1] for x in c), c)
        await pg.evaluate("Nav.stop()")
        # «Новое устройство»: only location and compass
        await pg.evaluate("newDevOpen()"); await pg.wait_for_timeout(400)
        n = await pg.evaluate("({ rows: document.getElementById('nd-rows').innerText, all: (" + VIS + ")('#nd-all') })")
        check('8. «Новое устройство»: location and compass only, no «Скачать всё»', 'Геолокация' in n['rows'] and 'Компас' in n['rows'] and 'Офлайн' not in n['rows'] and 'Дороги' not in n['rows'] and not n['all'], n)
        await pg.evaluate("document.getElementById('ask-newdev').hidden = true")
        # the built-in engine offline: the message does not send you to the removed settings
        await pg.evaluate("window.__ro = window.reallyOffline; reallyOffline = async () => true; Graphs.online = null")
        e = await pg.evaluate("builtinRoute([[32.09, 34.88], [32.1, 34.89]], 'xc', 'mixed').then(() => '', e => e.message)")
        await pg.evaluate("reallyOffline = window.__ro")
        check('9. built-in engine with no internet: a plain reason, no «Настройки → Офлайн»', e and 'Офлайн' not in e and 'нет интернета' in e, e)
        check('10. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # the app opened in «Как Google Maps»: the mini map in History is light too
        st = [['velo:settings', json.dumps({'theme': 'md', 'preRide': False, 'gsearch': False})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), storage=st)
        await pg.evaluate(f"DB.put('rides', {{ id: 'rd1', name: 'Утро', start: 1.7e12, end: 1.7e12 + 3600e3, type: 'bike', dist: 4000, movingMs: 9e5, track: {json.dumps([[c[0], c[1], c[2], 1.7e12 + i * 20000] for i, c in enumerate(ROUTE)])} }})")
        await pg.evaluate("showTab('history')"); await pg.wait_for_timeout(500); await pg.evaluate("openRide('rd1')"); await pg.wait_for_timeout(800)
        mm = await pg.evaluate("[...document.querySelectorAll('.leaflet-container')].filter(e => e.id !== 'map').map(e => e.classList.contains('darkmap'))")
        check('11. «Как Google Maps»: the big map and the ride\'s mini map light', not await pg.evaluate("document.getElementById('map').classList.contains('darkmap')") and mm and not any(mm), mm)
        check('12. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)

asyncio.run(main())
