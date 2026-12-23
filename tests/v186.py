# v186: «Маршрут сюда» (a found place or a long press) asks how to go: «→ Туда — разными дорогами» (the shortest and longer
# ways, up to 10), «⟳ Туда и обратно — кольцом» (out one way, back another, through the place, up to 10), «⚡ Сразу самая
# короткая» (one route, shown on the map first — «Поехали» / «Назад»); then the length, surface, climbs; «Изменить запрос»
# asks about the same place; «🗺 Посмотреть на карте» is above «Начать» on the route card.
# Run: python3 tests/v186.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ME = [32.09, 34.88]; P = [32.15, 34.92]   # the place: ~7.7 km away
def d(a, b): return math.hypot((a[0] - b[0]) * 110540, (a[1] - b[1]) * 94300)
ITEMS = "Gen.shown.map(x => ({n: x.name, len: Math.round(x.len), a: x.line[0].slice(0, 2), z: x.line[x.line.length - 1].slice(0, 2), near: Math.round(Math.min(...x.line.map(c => hav(c, %s)))), loop: x.loop, direct: !!x.direct}))" % json.dumps(P)
async def main():
    url = serve(9186)
    async with async_playwright() as p:
        st = [['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'brouter'})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ME), storage=st)
        await pg.wait_for_timeout(1000)
        async def here():
            await pg.evaluate(f"map.closePopup(); placePopup({json.dumps(P)}, 'Парк', true)"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('.leaflet-popup [data-pp=\"here\"]').click()"); await pg.wait_for_timeout(300)
        async def ans(sel): await pg.click('#gq-body ' + sel); await pg.wait_for_timeout(150)
        await here()
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, t: document.getElementById('gq-t').textContent, v: [...document.querySelectorAll('#gq-body [data-v]')].map(x => x.dataset.v), note: document.querySelector('#gq-body .note').textContent})")
        check('1. «Маршрут сюда» asks «Как поедем?»: there by different ways / a loop through it / the shortest at once', s['open'] and s['t'] == 'Как поедем?' and s['v'] == ['topt', 'viapt', 'quick'] and 'Парк' in s['note'], s)
        # ---- there, different ways
        await ans('[data-v="topt"]')
        s = await pg.evaluate("({t: document.getElementById('gq-t').textContent, km: [...document.querySelectorAll('#gq-body [data-km]')].map(x => x.textContent), n: document.getElementById('gq-n').textContent})")
        check('2. then the length: «Самая короткая» or longer (no «which direction» — the place sets it); 5 questions', s['t'] == 'Какой длины?' and s['km'][0] == 'Самая короткая' and len(s['km']) >= 3 and 'из 5' in s['n'], s)
        await ans('[data-km="0"]'); await ans('[data-v="mixed"]'); await ans('[data-v="any"]'); await ans('[data-v="any"]')
        await pg.wait_for_function("Gen.q && Gen.st.built !== 'run'", timeout=40000); await pg.wait_for_timeout(200)
        r = await pg.evaluate(ITEMS); sm = await pg.evaluate("document.getElementById('gen-sum').textContent")
        check('3. several ways there (≥ 6 of up to 10), each from here to the place', 6 <= len(r) <= 10 and all(d(x['a'], ME) < 60 and d(x['z'], P) < 60 for x in r), [(x['n'], x['len']) for x in r])
        check('3b. the first: «Самая короткая дорога»; the summary names the place', r and r[0]['direct'] and r[0]['n'] == 'Самая короткая дорога' and 'Парк' in sm and 'Туда' in sm, {'first': r[0]['n'] if r else None, 'sum': sm})
        await pg.click('#gen-edit'); await pg.wait_for_timeout(300)
        s = await pg.evaluate("({t: document.getElementById('gq-t').textContent, v: [...document.querySelectorAll('#gq-body [data-v]')].map(x => x.dataset.v)})")
        check('4. «Изменить запрос» asks about the same place', s['t'] == 'Как поедем?' and s['v'] == ['topt', 'viapt', 'quick'], s)
        await pg.click('#gq-x'); await pg.wait_for_timeout(200)
        # ---- a loop through the place
        await here(); await ans('[data-v="viapt"]')
        km = await pg.evaluate("[...document.querySelectorAll('#gq-body [data-km]')].map(x => +x.dataset.km)")
        await ans(f'[data-km="{km[1]}"]'); await ans('[data-v="mixed"]'); await ans('[data-v="any"]'); await ans('[data-v="any"]')
        await pg.wait_for_function("Gen.q && Gen.q.type === 'viapt' && Gen.st.built !== 'run'", timeout=60000); await pg.wait_for_timeout(200)
        r = await pg.evaluate(ITEMS)
        check('5. loops through the place (≥ 6 of up to 10): start and finish here, through the place', 6 <= len(r) <= 10 and all(x['loop'] and d(x['a'], ME) < 60 and x['near'] < 60 for x in r), [(x['n'], x['len'], x['near']) for x in r])
        check('5b. about the length chosen (±25 %)', all(abs(x['len'] - km[1] * 1000) <= km[1] * 250 for x in r), {'km': km[1], 'lens': [x['len'] for x in r]})
        # ---- the shortest at once (as before)
        await here(); await ans('[data-v="quick"]')
        await pg.wait_for_function("!document.getElementById('pl-result').hidden && Plan.cand", timeout=20000)
        s = await pg.evaluate("({wps: Plan.wps.map(w => w.name), gps: document.getElementById('pl-fromgps').checked, closed: document.getElementById('ask-gen').hidden})")
        check('6. «⚡ Сразу самая короткая»: one route from here, the card open (as before)', s['wps'] == ['Парк'] and s['gps'] and s['closed'], s)
        await pg.wait_for_function("!document.getElementById('nr-pv').hidden", timeout=5000)
        v = await pg.evaluate("({pv: !document.getElementById('nr-pv').hidden, go: document.getElementById('nr-pv-go').textContent, line: !!NPV.layer && map.hasLayer(NPV.layer), sheet: document.getElementById('sheet-routes').hidden, km: document.getElementById('nr-pv-km').textContent})")
        check('6b. the route is shown on the map first: the whole line, «Поехали» / «Назад», the sheet out of the way', v['pv'] and v['go'] == 'Поехали' and v['line'] and v['sheet'] and v['km'] not in ('', '0'), v)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(400)
        v = await pg.evaluate("({pv: document.getElementById('nr-pv').hidden, card: !document.getElementById('pl-result').hidden && !document.getElementById('sheet-routes').hidden, nav: !Nav.route})")
        check('6c. «← Назад»: back to the route card (change it, «Начать»), nothing started', v['pv'] and v['card'] and v['nav'], v)
        o = await pg.evaluate("(() => { const a = document.getElementById('r-view').getBoundingClientRect().top, b = document.getElementById('r-nav').getBoundingClientRect().top; return a < b; })()")
        check('6d. «🗺 Посмотреть на карте» above «Начать»', o)
        check('7. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
