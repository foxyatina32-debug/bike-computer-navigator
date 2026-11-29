# v169: «Трассы рядом» — a length filter (any / up to 20 / 20–40 / 40+ km) and «Только кольца»; both remembered; a loop is
# marked «⟳ кольцо» in the list; nothing fits → «Под фильтр ничего не подошло · всего рядом: N» (not «no routes nearby»);
# the kind (Все / MTB / Вело / Мои) still works together with them; ru / en / he. Run: python3 tests/v169.py
import asyncio, sys, os, math, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ME = (32.09, 34.88)
def line(km, loop):   # a line km long; a loop ends where it starts
    n = 60; out = []
    for i in range(n + 1):
        if loop:
            r = km * 1000 / (2 * math.pi); a = 2 * math.pi * i / n
            out.append([ME[0] + r * math.sin(a) / 110540, ME[1] + r * (1 - math.cos(a)) / (111320 * math.cos(math.radians(ME[0])))])
        else: out.append([ME[0] + km * 1000 * i / n / 110540, ME[1]])
    return out
ITEMS = [('mtb', 'MTB loop 15', 15, True), ('mtb', 'MTB line 30', 30, False), ('bicycle', 'Bike loop 32', 32, True),
         ('bicycle', 'Bike line 55', 55, False), ('mine', 'My loop 45', 45, True), ('mtb', 'MTB line 8', 8, False)]
SEED = ("Object.assign(Near, { items: %s.map(([k, n, km], i) => ({ kind: k, name: n, line: %s[i], len: km * 1000, d: 100 * i })),"
        " r: 15000, at: Date.now(), from: [32.09, 34.88], fromMap: false }); renderNear()") % (
        json.dumps([[k, n, km] for k, n, km, _ in ITEMS]), json.dumps([line(km, lp) for _, _, km, lp in ITEMS]))
LIST = "[...document.querySelectorAll('#nr-list .nrit .t')].map(e => e.textContent)"
async def open_trails(pg):
    await pg.evaluate("showTab('routes'); routeSeg('trails')"); await pg.wait_for_timeout(300)
async def main():
    url = serve(9169)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=ME)
        await open_trails(pg); await pg.evaluate(SEED); await pg.wait_for_timeout(200)
        vis = await pg.evaluate("[!!document.getElementById('nr-len'), !!document.getElementById('nr-loop'), document.querySelector('#nr-len .on').dataset.l]")
        check('the length filter and «Только кольца» are there; «Любая длина» at first', vis == [True, True, '0'], vis)
        check('any length: all 6', len(await pg.evaluate(LIST)) == 6)
        async def tap_len(l):
            await pg.evaluate("l => document.querySelector('#nr-len [data-l=\"' + l + '\"]').click()", l); await pg.wait_for_timeout(150)
        await tap_len(1); r = sorted(await pg.evaluate(LIST)); check('«до 20 км»: 15 and 8 km only', r == ['MTB line 8', 'MTB loop 15'], r)
        await tap_len(2); r = sorted(await pg.evaluate(LIST)); check('«20–40»: 30 and 32 km', r == ['Bike loop 32', 'MTB line 30'], r)
        await tap_len(3); r = sorted(await pg.evaluate(LIST)); check('«40+ км»: 55 and 45 km', r == ['Bike line 55', 'My loop 45'], r)
        await tap_len(0); await pg.evaluate("document.getElementById('nr-loop').click()"); await pg.wait_for_timeout(150)
        r = sorted(await pg.evaluate(LIST)); check('«Только кольца»: the three loops', r == ['Bike loop 32', 'MTB loop 15', 'My loop 45'], r)
        s = await pg.evaluate("[...document.querySelectorAll('#nr-list .nrit .s')].map(e => e.textContent)")
        check('a loop is marked «⟳ кольцо» in the list', s and all('⟳ кольцо' in x for x in s), s)
        await pg.evaluate("document.querySelector('#nr-k [data-k=\"mtb\"]').click()"); await pg.wait_for_timeout(150)
        r = await pg.evaluate(LIST); check('with the kind: MTB + loops → the MTB loop only', r == ['MTB loop 15'], r)
        await tap_len(3)
        st = await pg.evaluate("[document.getElementById('nr-status').textContent, (document.querySelector('#nr-list .empty') || {}).textContent || '']")
        check('nothing fits: «Под фильтр ничего не подошло · всего рядом: 3», not «no routes nearby»', 'Под фильтр ничего не подошло' in st[0] and 'всего рядом: 3' in st[0] and 'не нашлось' not in st[0] and 'Под фильтр' in st[1], st)
        await pg.reload(); await pg.wait_for_function('window.__appReady === true'); await pg.wait_for_timeout(800)
        await open_trails(pg); await pg.evaluate(SEED); await pg.wait_for_timeout(200)
        r = await pg.evaluate("[document.querySelector('#nr-len .on').dataset.l, document.getElementById('nr-loop').checked, Near.len, Near.loop]")
        check('the filters are remembered after a restart', r == ['3', True, 3, True], r)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, words in (('en', ['Any length', 'Loops only']), ('he', ['כל אורך', 'רק מעגליים'])):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), geo=ME)
            await open_trails(pg)
            t = await pg.evaluate("[document.querySelector('#nr-len [data-l=\"0\"]').textContent, document.getElementById('nr-loop').parentNode.textContent.trim()]")
            check(f'{lang}: translated', t == words and not log['errors'], [t, log['errors'][:2]])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
