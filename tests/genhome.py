# v158: route generator — «🏠 Кольцо от дома»: a loop with its start and finish at the saved home (built from home, no GPS
# needed); without a saved home the option says so and nothing is built; ready routes only when they are loops from home;
# OSM routes and the Rochvim Kavuh catalog are not asked for; voice «кольцо 30 км от дома»; ru / he / en.
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''))
ME = (32.09, 34.88)                 # where the phone is
HOME = [32.15, 34.85]               # home: ~7 km away
KX = 111320 * math.cos(HOME[0] * math.pi / 180); KY = 110540
def ll(c, n, e): return [c[0] + n / KY, c[1] + e / KX]
def loop_from(c, r, k=60):          # a circle of radius r that starts and ends at c
    return [ll(c, r - r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k)) for i in range(k + 1)]
MINE_HOME = {'id': 'r-home', 'name': 'Кольцо у дома', 'coords': [p + [30] for p in loop_from(HOME, 3000)], 'created': 1}
MINE_HERE = {'id': 'r-here', 'name': 'Кольцо у работы', 'coords': [p + [30] for p in loop_from(list(ME), 3000)], 'created': 2}
OVP = []
def overpass(u): OVP.append(u); return {'elements': []}

async def run(p, url, lang):
    m = Mocks(); m.overpass = overpass
    st = [['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'auto'})]]
    b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, m, geo=ME, storage=st)
    await pg.wait_for_timeout(1500)
    await pg.evaluate("showTab('routes'); routeSeg('plan'); genOpen({}, false)"); await pg.wait_for_timeout(200)
    opt = "(() => { const b = document.querySelector('#gq-body [data-v=\"home\"]'); return b ? b.textContent : null; })()"
    return b, ctx, pg, log, opt

async def main():
    url = serve(8861)
    async with async_playwright() as p:
        b, ctx, pg, log, opt = await run(p, url, 'ru')
        t = await pg.evaluate(opt)
        check('1.1 «Какой маршрут?» has «🏠 Кольцо от дома», says home is not set yet', t and 'Кольцо от дома' in t and 'не задан' in t, t)
        n = await pg.evaluate("document.getElementById('gq-n').textContent")
        check('1.2 still 5 questions', '1 из 5' in n, n)
        await pg.click('#gq-body [data-v="home"]'); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, t: document.getElementById('gq-t').textContent, toast: window.__lastToasts})")
        check('1.3 no home: a hint how to set it, the question stays', s['open'] and 'Какой маршрут' in s['t'] and 'Мой дом — здесь' in s['toast'], s)
        r = await pg.evaluate("(() => { window.__lastToasts = ''; genRun({type: 'loop', from: 'home', km: 20}); return {res: !document.getElementById('gen-res').hidden && Gen.q && Gen.q.from, toast: window.__lastToasts}; })()")
        check('1.4 no home: nothing is built (voice / an old request)', 'не задан' in r['toast'], r)
        # ---- home saved
        await pg.evaluate(f"lsSet('home', {{ll: {json.dumps(HOME)}, name: 'Кфар-Сава'}}); DB.put('routes', {json.dumps(MINE_HOME)}); DB.put('routes', {json.dumps(MINE_HERE)})")
        await pg.evaluate("genOpen({}, false)"); await pg.wait_for_timeout(200)
        t = await pg.evaluate(opt)
        check('2.1 with a home: «Старт и финиш — дома: Кфар-Сава»', t and 'Старт и финиш — дома: Кфар-Сава' in t, t)
        await pg.click('#gq-body [data-v="home"]'); await pg.wait_for_timeout(150)
        s = await pg.evaluate("({t: document.getElementById('gq-t').textContent, n: document.getElementById('gq-n').textContent})")
        check('2.2 next question: the length (2 of 5)', 'длины' in s['t'] and '2 из 5' in s['n'], s)
        await pg.click('#gq-body [data-km="20"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v=""]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v="mixed"]'); await pg.wait_for_timeout(150)
        OVP.clear()
        await pg.click('#gq-body [data-v="any"]')
        await pg.wait_for_function("Gen.st && !Object.values(Gen.st).includes('run')", timeout=60000); await pg.wait_for_timeout(300)
        s = await pg.evaluate("""(() => ({ q: Gen.q, me: Gen.me, st: Gen.st, sum: document.getElementById('gen-sum').textContent,
          shown: Gen.shown.map(x => ({ k: x.kind, n: x.name, loop: x.loop, s: [x.start[0], x.start[1]], e: x.line[x.line.length - 1].slice(0, 2) })) }))()""")
        check('2.3 the request: a loop from home', s['q']['from'] == 'home' and s['q']['type'] == 'loop' and abs(s['me'][0] - HOME[0]) < 1e-9 and abs(s['me'][1] - HOME[1]) < 1e-9, [s['q'], s['me']])
        check('2.4 summary «🏠 Кольцо от дома · 20 км»', s['sum'].startswith('🏠 Кольцо от дома · 20 км'), s['sum'])
        check('2.5 OSM routes and the catalog are not asked for', s['st'].get('osm') == 'skip' and s['st'].get('rk') == 'skip' and not any('relation["type"="route"]' in u for u in OVP), [s['st'], len(OVP)])
        def near(a, c, m=300): return math.hypot((a[0] - c[0]) * KY, (a[1] - c[1]) * KX) < m
        built = [x for x in s['shown'] if x['k'] == 'gen']
        check('2.6 built loops start and finish at home', built and all(x['loop'] and near(x['s'], HOME) and near(x['e'], HOME) for x in built), built)
        names = [x['n'] for x in s['shown']]
        check('2.7 my loop from home is offered, my loop elsewhere is not', 'Кольцо у дома' in names and 'Кольцо у работы' not in names, names)
        await pg.click('#gen-edit'); await pg.wait_for_timeout(200)
        pri = await pg.evaluate("[...document.querySelectorAll('#gq-body .pri')].map(b => b.dataset.v)")
        check('2.8 «Изменить запрос»: «Кольцо от дома» is the chosen answer', pri == ['home'], pri)
        await pg.click('#gq-body [data-v="loop"]'); await pg.wait_for_timeout(150)
        check('2.9 picking «Кольцо» instead drops «from home»', await pg.evaluate("Gen.ans.from === undefined && Gen.ans.type === 'loop'"))
        await pg.evaluate("document.getElementById('ask-gen').hidden = true")
        # «Поехали» on a loop from home while away from home: navigation to it (its start is home)
        await pg.evaluate("nearGo(Gen.shown.find(x => x.kind === 'gen'))"); await pg.wait_for_timeout(500)
        st0 = await pg.evaluate("Nav.route && [Nav.route.coords[0][0], Nav.route.coords[0][1]]")
        check('2.10 «Поехали»: the route starts at home', st0 and near(st0, HOME), st0)
        await pg.evaluate("Nav.stop()")
        # ---- voice
        g = await pg.evaluate("[genParse('кольцо 30 км от дома'), genParse('маршрут 20 км из дома на север'), genParse('loop 25 km from home'), genParse('מסלול מעגלי 20 קילומטר מהבית'), genParse('кольцо 30 км на север')]")
        check('3.1 voice «кольцо 30 км от дома» / «из дома» / «from home» / «מהבית»', all(x and x.get('from') == 'home' and x.get('type') == 'loop' for x in g[:4]) and 'from' not in g[4], g)
        check('no JS errors (ru)', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, word in (('en', 'Loop from home'), ('he', 'מעגלי מהבית')):
            b, ctx, pg, log, opt = await run(p, url, lang)
            t = await pg.evaluate(opt)
            check(f'4 {lang}: the option is translated, no Russian', t and word in t and not any('а' <= ch <= 'я' for ch in t.lower()), t)
            await pg.click('#gq-body [data-v="home"]'); await pg.wait_for_timeout(200)
            ts = (await pg.evaluate("window.__lastToasts")).split(' | ')[0]   # this hint only (other messages are logged before translation)
            check(f'4 {lang}: the no-home hint is translated', ts and ('home' in ts if lang == 'en' else 'הבית' in ts) and not any('а' <= ch <= 'я' for ch in ts.lower()), ts)
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
