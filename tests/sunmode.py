# v117: «Яркое солнце» (light ride screen), «По солнцу» (light from sunrise to sunset), the route card with one main button,
# the legend tab's 44 × 44 tap area, the greeting gone when a section opens. v187: the light looks and EN / HE are gone.
# Run: python3 tests/sunmode.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = [[32.09 + i * 0.0002, 34.88 + (i // 20) * 0.001, 40 + i] for i in range(60)]
LUM = """(sel => { const el = document.querySelector(sel); let c = getComputedStyle(el).backgroundColor; const m = c.match(/[\\d.]+/g).map(Number);
  return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255; })"""
INK = """(sel => { const m = getComputedStyle(document.querySelector(sel)).color.match(/[\\d.]+/g).map(Number); return (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255; })"""

async def main():
    url = serve(8871); m = Mocks()
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=(375, 667))
        check('default: dark screen as before', not await pg.evaluate("document.body.classList.contains('sun')") and await pg.evaluate(LUM + "('.tabs')") < 0.4)
        # v187: «Яркое солнце» and «По солнцу» are gone (tests/v187.py: a saved one opens as «Тёмный»); the rest stays

        # route card: one main button, the rest under «⋯»
        await pg.evaluate(f"DB.put('routes', {{ id: 'r1', name: 'Бен-Шемен', coords: {json.dumps(ROUTE)}, dist: 1500, created: Date.now(), src: 'test', source: 'GPX', wpts: [] }})")
        await pg.evaluate("showTab('routes'); routeSeg('mine')"); await pg.wait_for_timeout(500)
        vis = await pg.evaluate("[...document.querySelectorAll('#rt-list .rtit button')].filter(b => b.offsetParent).map(b => b.textContent.trim())")
        check('route card (v136): «Смотреть» (v180), «▶ Поехали», «⋯» and the other navigators on view', vis == ['Смотреть', '▶ Поехали', '⋯', 'Google Maps', 'Waze', 'GPX'], vis)
        big = await pg.evaluate("(() => { const r = document.querySelector('#rt-list [data-nav]').getBoundingClientRect(), m = document.querySelector('#rt-list [data-more]').getBoundingClientRect(); return [r.height, m.width, m.height]; })()")
        check('route card: buttons big enough for gloves (44 px)', all(v >= 44 for v in big), big)
        await pg.click('#rt-list [data-more]'); await pg.wait_for_timeout(200)
        vis = await pg.evaluate("[...document.querySelectorAll('#rt-list .rtit .a2 button')].filter(b => b.offsetParent).map(b => b.textContent.trim())")
        check('«⋯» opens: ⇆ Обратно (v120), Свой старт, Карта, Удалить', vis == ['⇆ Развернуть', 'Свой старт', 'Карта', 'Удалить'], vis)
        await pg.click('#rt-list [data-del]'); await pg.click('#rt-list [data-del]'); await pg.wait_for_timeout(300)
        check('«Удалить» asks once more, then deletes', await pg.evaluate("DB.all('routes').then(r => r.length)") == 0)
        await pg.evaluate(f"DB.put('routes', {{ id: 'r2', name: 'Яркон', coords: {json.dumps(ROUTE)}, dist: 1500, created: Date.now(), src: 'test', source: 'GPX', wpts: [] }}).then(renderRoutes)"); await pg.wait_for_timeout(300)
        await pg.click('#rt-list [data-nav]'); await pg.wait_for_timeout(600)
        check('«▶ Поехали» starts navigation on the map', await pg.evaluate("!!Nav.route && $('#sheet-routes').hidden"))
        # legend tab tap area
        hit = await pg.evaluate("(() => { const t = document.getElementById('legend-tab'), cs = getComputedStyle(t, '::before'), r = t.getBoundingClientRect(), n = v => -parseFloat(v) || 0; return [Math.round(r.width + n(cs.left) + n(cs.right)), Math.round(r.height + n(cs.top) + n(cs.bottom))]; })()")
        check('legend tab: tap area at least 44 × 44', hit[0] >= 44 and hit[1] >= 44, hit)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()

        # greeting goes away when a section opens
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=(375, 667))
        await pg.evaluate("greet()"); await pg.wait_for_timeout(300)
        shown = await pg.evaluate("!document.getElementById('hello').hidden")
        await pg.evaluate("showTab('routes')"); await pg.wait_for_timeout(200)
        check('the greeting is not left over a section', shown and await pg.evaluate("document.getElementById('hello').hidden"))
        await b.close()

        # v187: the app is Russian only — the English / Hebrew translation checks are gone
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
