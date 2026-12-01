# v178 (the app's own audit, simpler without losing anything): «Построить» has one way in — «✨ Куда поедем?»; its first question
# also offers A→B, the drawn area and «до адреса или по своим точкам» (the separate buttons for them are gone from the top;
# «Кольцо от меня» with its editable points stays, under «До адреса или по своим точкам»); Settings → Офлайн: one button
# «📥 Подготовить район без сети» downloads the map and the roads of the visible area; all the tests run every night on GitHub.
# Run: python3 tests/v178.py
import asyncio, sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
HERE = os.path.dirname(os.path.abspath(__file__))
VIS = "(k => { const e = document.getElementById(k); return !!(e && e.offsetHeight && getComputedStyle(e).display !== 'none'); })"
# a tiny road net for «roads of the visible area»
NET = {'elements': [{'type': 'node', 'id': 1, 'lat': 32.089, 'lon': 34.879}, {'type': 'node', 'id': 2, 'lat': 32.091, 'lon': 34.881}, {'type': 'node', 'id': 3, 'lat': 32.093, 'lon': 34.879},
                    {'type': 'way', 'id': 10, 'nodes': [1, 2, 3], 'tags': {'highway': 'track'}}]}
async def main():
    url = serve(9178)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(400)
        r = await pg.evaluate(f"[document.getElementById('gen-open').textContent.trim(), {VIS}('gen-area'), {VIS}('pl-ab'), {VIS}('pl-own'), {VIS}('pl-loop'), {VIS}('rt-home')]")
        check('1. «Построить»: one way in «✨ Куда поедем?»; the separate «обведённый участок» and «A→B» buttons gone from the top', r[0] == '✨ Куда поедем?' and not r[1] and not r[2], r)
        check('1b. nothing lost: «Кольцо от меня» (editable points) under «До адреса или по своим точкам»; «🏠 Поехали домой» as before', r[3] and r[4] and r[5], r)
        top = await pg.evaluate("(() => { const a = document.getElementById('pl-own').getBoundingClientRect().top, l = document.getElementById('pl-loop').getBoundingClientRect().top, g = document.getElementById('geo-q').getBoundingClientRect().top; return a < l && l < g; })()")
        check('1c. the order: the heading, the loop, the address search', top)
        await pg.click('#gen-open'); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ t: document.getElementById('gq-t').textContent, v: [...document.querySelectorAll('#gq-body [data-v]')].map(b => b.dataset.v) })")
        check('2. the first question «Куда поедем?»: the loop kinds and, after «Или», A→B, the drawn area, my own points', r['t'] == 'Куда поедем?' and r['v'] == ['loop', 'one', 'home', 'tohome', 'any', 'ab', 'area', 'pts'], r)
        await pg.click('#gq-body [data-v="ab"]'); await pg.wait_for_timeout(500)
        check('2b. «A→B» opens point to point (the questions closed)', await pg.evaluate("!document.getElementById('sheet-ab').hidden && document.getElementById('ask-gen').hidden"))
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        await pg.click('#gen-open'); await pg.wait_for_timeout(300); await pg.click('#gq-body [data-v="area"]'); await pg.wait_for_timeout(500)
        check('2c. «В обведённом участке» starts drawing on the map', await pg.evaluate("!document.getElementById('area-draw').hidden && document.getElementById('ask-gen').hidden"))
        await pg.evaluate("areaShow(null); document.getElementById('area-draw').hidden = true; showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        await pg.click('#gen-open'); await pg.wait_for_timeout(300); await pg.click('#gq-body [data-v="pts"]'); await pg.wait_for_timeout(700)
        r = await pg.evaluate("({ closed: document.getElementById('ask-gen').hidden, plan: !document.getElementById('r-plan').hidden, focus: document.activeElement && document.activeElement.id })")
        check('2d. «До адреса или по своим точкам»: the planner, the address field ready', r['closed'] and r['plan'] and r['focus'] == 'geo-q', r)
        await pg.click('#gen-open'); await pg.wait_for_timeout(300); await pg.click('#gq-body [data-v="loop"]'); await pg.wait_for_timeout(300)
        check('2e. a loop goes on to the questions as before («Какой длины?»)', await pg.evaluate("document.getElementById('gq-t').textContent") == 'Какой длины?')
        await pg.evaluate("document.getElementById('ask-gen').hidden = true; genOpen({ area: [[32.09, 34.88], [32.1, 34.88], [32.1, 34.89]] }, true)"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ t: document.getElementById('gq-t').textContent, v: [...document.querySelectorAll('#gq-body [data-v]')].map(b => b.dataset.v) })")
        check('2f. inside a drawn area: «Какой маршрут?», no A→B / area / points offered', r['t'] == 'Какой маршрут?' and not set(r['v']) & {'ab', 'area', 'pts'}, r)
        await pg.evaluate("document.getElementById('ask-gen').hidden = true; areaShow(null)")
        await pg.evaluate("geoHelp(true, 'denied'); genOpen({}, true)"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("(() => { const g = document.getElementById('geohelp'), x = getComputedStyle(g).display; document.getElementById('ask-gen').hidden = true; return [x, getComputedStyle(g).display]; })()")
        check('3. the location banner does not lie over the route questions (they say «no GPS» themselves); back when they close', r[0] == 'none' and r[1] != 'none', r)
        await pg.evaluate("geoHelp(false)")
        # ---- 5. one button for no network
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(300)
        await pg.evaluate("map.setView([32.09, 34.88], 15, { animate: false })")
        await pg.evaluate("n => { window.__ovp = window.__ovp || overpass; window.overpass = async q => q.includes('way[\"highway\"]') ? n : { elements: [] }; }", NET)
        await pg.evaluate("caches.delete('velo-tiles-v1').then(() => caches.open('velo-tiles-v1')).then(c => { tileCache = c; })")
        await pg.evaluate("document.getElementById('prep-go').click()")
        await pg.wait_for_function("document.getElementById('prep-st').textContent.includes('Дороги:')", timeout=90000)
        st = await pg.evaluate("document.getElementById('prep-st').textContent")
        reg = await pg.evaluate("DB.all('regions').then(r => r.length)")
        check('5. «📥 Подготовить район без сети»: the map tiles and the roads in one go, each said', 'Карта: Готово:' in st and 'Дороги: Готово:' in st and reg == 1, [st, reg])
        check('5b. the separate buttons stay', await pg.evaluate(f"{VIS}('dl-go') && {VIS}('rg-go')"))
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 10. every night
        y = open(os.path.join(HERE, '..', '.github', 'workflows', 'nightly.yml'), encoding='utf-8').read()
        check('10. all the tests every night on GitHub (the list made from tests/, the helpers left out)', "cron: '17 23 * * *'" in y and 'ls tests/*.py' in y and '-e harness -e wkdiag' in y and 'fromJson(needs.list.outputs.tests)' in y)
        for lang, w in (('en', ['Where to?', 'Point to point', 'Prepare the area for no network']), ('he', ['לאן נוסעים?', 'מנקודה לנקודה', 'הכנת האזור לנסיעה בלי רשת'])):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300); await pg.click('#gen-open'); await pg.wait_for_timeout(400)
            t = await pg.evaluate("[document.getElementById('gen-open').textContent, document.getElementById('gq-t').textContent, document.getElementById('gq-body').textContent, document.getElementById('prep-go').textContent, document.getElementById('pl-own').textContent]")
            check(f'11. {lang}: translated, no Russian left', w[0] in t[0] and w[0] in t[1] and w[1] in t[2] and w[2] in t[3] and not re.search('[а-яА-Я]', ' '.join(t)) and not log['errors'], t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
