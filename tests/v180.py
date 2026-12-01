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
                # ---- 2. see the built loop on the map
                await pg.click('#r-view'); await pg.wait_for_timeout(600)
                r = await pg.evaluate("(() => { const b = map.getBounds(), lb = Plan.candLine && Plan.candLine.getBounds(); return { closed: document.getElementById('sheet-routes').hidden, line: !!(Plan.candLine && map.hasLayer(Plan.candLine)), whole: !!lb && b.pad(0.05).contains(lb), t: window.__lastToasts }; })()")
                check('2. «🗺 Посмотреть на карте»: the panel closes, the whole loop on the map, how to come back is said', r['closed'] and r['line'] and r['whole'] and 'вкладка «Маршруты»' in r['t'], r)
                await pg.click('.tabs [data-tab="routes"]'); await pg.wait_for_timeout(400)
                check('2b. «Маршруты» again: the same route card (nothing lost)', await pg.evaluate("!document.getElementById('pl-result').hidden && !!Plan.cand && document.getElementById('r-nav').offsetHeight > 0"))
            check(f'[{th}] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
        for lang, w in (('en', 'See it on the map'), ('he', 'להציג על המפה')):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            t = await pg.evaluate("document.getElementById('r-view').textContent")
            check(f'3. {lang}: translated', w in t and not re.search('[а-яА-Я]', t), t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
