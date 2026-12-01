# v180 (the owner's screenshots): in the «Как Google Maps» look the stops of a built route under its card were dark rows with dark
# text — nothing could be read; the start ring was white on white. The built route (a loop from «Кольцо от меня») is drawn on the
# map behind the panel and was only seen after «На карту»: the card has «🗺 Посмотреть на карте» — the panel closes, the map shows
# the whole route, the card is there again on the «Маршруты» tab. Run: python3 tests/v180.py
import asyncio, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LUM = """c => { const m = c.match(/[\\d.]+/g).map(Number); if (m.length > 3 && m[3] === 0) return null; const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(m[0]) + .7152 * f(m[1]) + .0722 * f(m[2]); }"""
ROWS = f"""(() => {{ const lum = {LUM}; const bgOf = el => {{ for (let e = el; e; e = e.parentElement) {{ const l = lum(getComputedStyle(e).backgroundColor); if (l != null) return l; }} return 1; }};
  return [...document.querySelectorAll('#r-wps .prw')].map(r => {{ const t = r.querySelector('.t'), a = lum(getComputedStyle(t).color), b = bgOf(r); return +(((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(1)); }}); }})()"""
PV = "(() => { const b = map.getBounds(), L = NPV.layer, lb = L && L.getBounds(); return { closed: document.querySelectorAll('.sheet:not([hidden])').length === 0, card: !document.getElementById('nr-pv').hidden, whole: !!lb && b.pad(0.1).contains(lb), go: document.getElementById('nr-pv-go').textContent, back: document.getElementById('nr-pv-back').textContent, t: document.getElementById('nr-pv-t').textContent, nav: !!Nav.route }; })()"
LINE = [[32.09 + k * 0.0005, 34.88 + k * 0.0003, 50] for k in range(40)]
async def build_loop(pg, theme):
    await pg.evaluate(f"S.theme = '{theme}'; S.mdVariant = 'day'; saveS(); applyTheme(); showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(400)
    await pg.click('#pl-loop'); await pg.wait_for_function("Plan.cand && Plan.cand.name.startsWith('Кольцо')", timeout=20000); await pg.wait_for_timeout(500)
async def main():
    url = serve(9180)
    async with async_playwright() as p:
        for th in ('md', 'dark', 'sun'):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
            await build_loop(pg, th)
            r = await pg.evaluate(ROWS)
            check(f'1. [{th}] the stops under the route card can be read (text contrast ≥ 4.5 on every row)', len(r) >= 4 and min(r) >= 4.5, r)
            if th == 'md':
                c = await pg.evaluate("(() => { const lum = " + LUM + "; const st = document.querySelector('#r-wps .pi.st'); return [lum(getComputedStyle(st).borderTopColor), lum(getComputedStyle(st.closest('.prwps')).backgroundColor)]; })()")
                check('1b. [md] the start ring is seen (not white on white)', c[1] is None or abs(c[0] - c[1]) > 0.5, c)
                # ---- 2. see the built loop on the map before starting it
                await pg.click('#r-view'); await pg.wait_for_timeout(600)
                r = await pg.evaluate(PV)
                check('2. «🗺 Посмотреть на карте»: the panel closes, the loop on the map with its card — «Поехали» and «← Назад»', r['closed'] and r['card'] and r['whole'] and r['go'] == 'Поехали' and r['back'] == '← Назад' and not r['nav'], r)
                await pg.click('#nr-pv-back'); await pg.wait_for_timeout(400)
                check('2b. «← Назад»: the same route card again (nothing lost)', await pg.evaluate("!document.getElementById('sheet-routes').hidden && !document.getElementById('pl-result').hidden && !!Plan.cand && document.getElementById('nr-pv').hidden"))
                await pg.click('#r-view'); await pg.wait_for_timeout(400); await pg.click('#nr-pv-go'); await pg.wait_for_timeout(600)
                check('2c. «Поехали» from the card: the route starts (as «Начать»)', await pg.evaluate("!!Nav.route && Nav.route.name.startsWith('Кольцо') && document.getElementById('nr-pv').hidden"))
                await pg.evaluate("Nav.stop()")
            check(f'[{th}] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
        # ---- 4. everywhere a route is offered: seen first
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate(f"saveRoute('Мой тест', {LINE}, 'Файл: t.gpx').then(() => {{ showTab('routes'); routeSeg('mine'); renderRoutes(); }})"); await pg.wait_for_timeout(800)
        await pg.click('#rt-list [data-see]'); await pg.wait_for_timeout(500); r = await pg.evaluate(PV)
        check('4. «Мои маршруты» → «Смотреть»: on the map with its card, not started', r['card'] and r['closed'] and r['t'] == 'Мой тест' and not r['nav'] and r['whole'], r)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(400)
        check('4b. «← Назад» → «Мои маршруты»', await pg.evaluate("!document.getElementById('sheet-routes').hidden && !document.getElementById('r-mine').hidden"))
        await pg.click('#rt-list [data-see]'); await pg.wait_for_timeout(400); await pg.click('#nr-pv-go'); await pg.wait_for_timeout(600)
        check('4c. «Поехали» → navigation along it', await pg.evaluate("!!Nav.route && Nav.route.name === 'Мой тест'")); await pg.evaluate("Nav.stop()")
        # the saved route's window
        await pg.evaluate("DB.all('routes').then(l => routeMenu(l[0], 'list'))"); await pg.wait_for_timeout(500)
        await pg.click('#rtm-see'); await pg.wait_for_timeout(500); r = await pg.evaluate(PV)
        check('4d. a saved route\'s window → «🗺 Посмотреть на карте»: the card; «← Назад» brings the window back', r['card'] and not r['nav'], r)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(300)
        check('4e. …the window again', await pg.evaluate("!document.getElementById('ask-rt').hidden")); await pg.evaluate("document.getElementById('ask-rt').hidden = true")
        # a file just opened
        gpx = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache', 'v180.gpx')
        open(gpx, 'w').write('<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>Файл тест</name><trkseg>' + ''.join(f'<trkpt lat="{q[0]:.6f}" lon="{q[1]:.6f}"><ele>50</ele></trkpt>' for q in LINE) + '</trkseg></trk></gpx>')
        await pg.set_input_files('#gpx-file', gpx); await pg.wait_for_function("document.querySelector('#gpx-list [data-see]')", timeout=10000)
        await pg.click('#gpx-list [data-see]'); await pg.wait_for_timeout(500); r = await pg.evaluate(PV)
        check('4f. a file just opened → «Смотреть»: the card, not started; «← Назад» → the file\'s list', r['card'] and r['t'] == 'Файл тест' and not r['nav'], r)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(300)
        check('4g. …the file\'s list again', await pg.evaluate("!document.getElementById('sheet-gpx').hidden"))
        # A→B
        await pg.evaluate("openAB(); AB.a = [32.09, 34.88]; AB.b = [32.1, 34.9]; abRender()"); await pg.click('#ab-go'); await pg.wait_for_function("AB.vars.length >= 1", timeout=15000); await pg.wait_for_timeout(300)
        await pg.click('#ab-see'); await pg.wait_for_timeout(500); r = await pg.evaluate(PV)
        check('4h. A→B → «Смотреть»: the chosen variant with its card, not started', r['card'] and not r['nav'] and 'Вариант 1' in await pg.evaluate("document.getElementById('nr-pv-s').textContent"), r)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(400)
        check('4i. «← Назад» → the variants again, drawn on the map', await pg.evaluate("!document.getElementById('sheet-ab').hidden && AB.vars.length >= 1 && AB.lines.length >= 1"))
        await pg.click('#ab-see'); await pg.wait_for_timeout(400); await pg.click('#nr-pv-go'); await pg.wait_for_timeout(700)
        check('4j. «Поехали» → navigation along the variant', await pg.evaluate("!!Nav.route")); await pg.evaluate("Nav.stop()")
        # «🏠 Поехали домой»
        await pg.evaluate("lsSet('home', { ll: [32.1, 34.9], name: 'Дом' }); showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        await pg.click('#rt-home'); await pg.wait_for_function("!document.getElementById('nr-pv').hidden", timeout=20000); r = await pg.evaluate(PV)
        check('4k. «🏠 Поехали домой»: the way home first, with «Поехали» / «← Назад», not started', r['card'] and not r['nav'] and r['go'] == 'Поехали', r)
        await pg.click('#nr-pv-go'); await pg.wait_for_timeout(600)
        check('4l. «Поехали» → home', await pg.evaluate("!!Nav.route")); await pg.evaluate("Nav.stop()")
        check('no JS errors (previews)', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, w in (('en', 'See it on the map'), ('he', 'להציג על המפה')):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            t = await pg.evaluate("document.getElementById('r-view').textContent")
            check(f'3. {lang}: translated', w in t and not re.search('[а-яА-Я]', t), t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
