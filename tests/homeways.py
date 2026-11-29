# v164: route generator — «🏠 Домой — разными дорогами»: from where you are to the saved home. The option in the first question
# (with the home's name; no home → a hint; at home already → «Кольцо от дома» suggested); no direction question; the length:
# «Самая короткая» or lengths from the distance to home (shown); the shortest → the shortest way and similar ones; a length →
# detours on both sides of the straight line, each about that long; every way starts here and ends at home; «Ещё варианты»;
# «Поехали» → navigation to home; voice «домой 30 км»; ru / he / en.
# v165 (no ways home off road): a slow MTB profile timing out → the next profile is tried (the generator); a detour point off
# the roads (BRouter finds no way near it) → moved towards the straight line and built; Google chosen + off road → BRouter;
# every build failing → the reason in the list, not «try another length». Run: python3 tests/homeways.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ME = (32.09, 34.88)
HOME = [32.144, 34.88]          # 6 km north
OPT = "(() => { const b = document.querySelector('#gq-body [data-v=\"tohome\"]'); return b ? b.textContent : null; })()"
RESULTS = """(() => { const H = Gen.q.to, me = Gen.me; return Gen.shown.map(x => ({ n: x.name, len: Math.round(x.len), direct: !!x.direct,
  s: Math.round(hav(x.line[0], me)), e: Math.round(hav(x.line[x.line.length - 1], H)),
  side: Math.sign(((x.mid[1] - me[1]) * (H[0] - me[0]) - (x.mid[0] - me[0]) * (H[1] - me[1]))) })); })()"""
async def run_q(pg, km):
    await pg.evaluate("showTab('routes'); routeSeg('plan'); genOpen({}, false)"); await pg.wait_for_timeout(200)
    await pg.click('#gq-body [data-v="tohome"]'); await pg.wait_for_timeout(200)
    await pg.click(f'#gq-body [data-km="{km}"]'); await pg.wait_for_timeout(150)
    await pg.click('#gq-body [data-v="mixed"]'); await pg.wait_for_timeout(150)
    await pg.click('#gq-body [data-v="any"]')
    await pg.wait_for_function("Gen.st && !Object.values(Gen.st).includes('run')", timeout=90000); await pg.wait_for_timeout(300)

async def main():
    url = serve(9171)
    async with async_playwright() as p:
        st = [['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'auto'})]]
        m = Mocks()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=ME, storage=st)
        await pg.wait_for_timeout(1500)
        await pg.evaluate("showTab('routes'); routeSeg('plan'); genOpen({}, false)"); await pg.wait_for_timeout(200)
        t = await pg.evaluate(OPT)
        check('1.1 «Какой маршрут?» has «🏠 Домой — разными дорогами» (home not set yet)', t and 'Домой — разными дорогами' in t and 'не задан' in t, t)
        await pg.evaluate("window.__lastToasts = ''"); await pg.click('#gq-body [data-v="tohome"]'); await pg.wait_for_timeout(200)
        check('1.2 no home: a hint how to set it, the question stays', 'Мой дом — здесь' in await pg.evaluate("window.__lastToasts") and 'Какой маршрут' in await pg.evaluate("document.getElementById('gq-t').textContent"))
        await pg.evaluate(f"lsSet('home', {{ll: {json.dumps(HOME)}, name: 'Кфар-Сава'}}); genOpen({{}}, false)"); await pg.wait_for_timeout(200)
        t = await pg.evaluate(OPT)
        check('1.3 with a home: «Отсюда до дома: Кфар-Сава»', t and 'Отсюда до дома: Кфар-Сава' in t, t)
        await pg.click('#gq-body [data-v="tohome"]'); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({ t: document.getElementById('gq-t').textContent, n: document.getElementById('gq-n').textContent, body: document.getElementById('gq-body').textContent, kms: [...document.querySelectorAll('#gq-body [data-km]')].map(b => +b.dataset.km) })")
        check('1.4 next: the length — 4 questions (no direction), the distance to home, «Самая короткая» and longer lengths', 'длины' in s['t'] and '2 из 4' in s['n'] and 'До дома по прямой: 6' in s['body'] and 'Самая короткая' in s['body'] and s['kms'][0] == 0 and all(k >= 8 for k in s['kms'][1:]) and len(s['kms']) >= 3, s)
        await pg.evaluate("document.getElementById('ask-gen').hidden = true")
        # the shortest
        await run_q(pg, 0)
        r = await pg.evaluate(RESULTS); sm = await pg.evaluate("document.getElementById('gen-sum').textContent")
        check('2.1 «Самая короткая»: the shortest way first, then similar ones; all from here to home', r and r[0]['direct'] and len(r) >= 3 and all(x['s'] <= 30 and x['e'] <= 30 for x in r) and 'самая короткая' in sm, {'sum': sm, 'r': r[:4]})
        d0 = r[0]['len']
        check('2.2 the similar ones are a little longer than the shortest (≤ 1.6×)', all(d0 <= x['len'] <= d0 * 1.6 for x in r[1:]), [x['len'] for x in r])
        # a detour of 15 km
        await run_q(pg, 15)
        r = await pg.evaluate(RESULTS); sides = {x['side'] for x in r if not x['direct']}
        check('3.1 15 km: several detours, each about 15 km, all from here to home', len(r) >= 4 and all(11000 <= x['len'] <= 19000 for x in r if not x['direct']) and all(x['s'] <= 30 and x['e'] <= 30 for x in r), r)
        check('3.2 the detours go both ways round (left and right of the straight line)', sides >= {1, -1}, sides)
        await pg.click('#gen-more'); await pg.wait_for_function("Gen.st.built !== 'run'", timeout=90000); await pg.wait_for_timeout(300)
        r2 = await pg.evaluate(RESULTS)
        check('3.3 «Ещё варианты»: more ways home', len(r2) >= 4 and all(x['e'] <= 30 for x in r2), len(r2))
        await pg.evaluate("nearGo(Gen.shown[0])"); await pg.wait_for_timeout(500)
        e = await pg.evaluate(f"(() => {{ const c = Nav.route.coords; return Math.round(hav(c[c.length - 1], {json.dumps(HOME)})); }})()")
        check('3.4 «Поехали»: navigation that ends at home', e <= 30, e)
        await pg.evaluate("Nav.stop()")
        # at home already
        await ctx.set_geolocation({'latitude': HOME[0] + 0.0005, 'longitude': HOME[1], 'accuracy': 5}); await pg.wait_for_timeout(2500)
        await pg.evaluate("window.__lastToasts = ''; genOpen({}, false)"); await pg.wait_for_timeout(200); await pg.click('#gq-body [data-v="tohome"]'); await pg.wait_for_timeout(200)
        check('4.1 at home already: «Кольцо от дома» suggested, the question stays', 'уже у дома' in await pg.evaluate("window.__lastToasts") and 'Какой маршрут' in await pg.evaluate("document.getElementById('gq-t').textContent"))
        await pg.evaluate("document.getElementById('ask-gen').hidden = true")
        g = await pg.evaluate("[genParse('домой 30 км'), genParse('дорога домой 20 km'), genParse('home 25 km'), genParse('הביתה 20 קילומטר'), genParse('домой'), genParse('кольцо 30 км от дома')]")
        check('5.1 voice «домой 30 км» → the way home of 30 km; «домой» alone stays the plain way home; «от дома» stays the loop', g[0] == {'type': 'tohome', 'km': 30} and g[1]['type'] == 'tohome' and g[2]['type'] == 'tohome' and g[3]['type'] == 'tohome' and g[4] is None and g[5]['type'] == 'loop', g)
        # ---- v165: off road
        await ctx.set_geolocation({'latitude': ME[0], 'longitude': ME[1], 'accuracy': 5}); await pg.wait_for_timeout(2500)
        async def slow(route):   # the slow MTB profile does not answer in time; the others do
            if 'profile=mtb-zossebart' in route.request.url:
                await asyncio.sleep(3)
                try: return await route.abort('timedout')
                except Exception: return   # the app gave up waiting already
            return await route.fallback()
        await pg.route('**/brouter.de/**', slow)
        r = await pg.evaluate("brouterRoute([[32.09, 34.88], [32.1, 34.88]], 'xc', 'off', { quiet: true, timeout: 1500 }).then(x => x.engine, e => 'ERR ' + e.name)")
        check('7.1 the generator: the slow MTB profile times out → the next profile (trekking) builds it', 'trekking' in r, r)
        r = await pg.evaluate("brouterRoute([[32.09, 34.88], [32.1, 34.88]], 'xc', 'off', { timeout: 1500 }).then(x => x.engine, e => 'ERR ' + e.name)")
        check('7.2 a route built by a tap keeps stopping on a timeout (as before)', r == 'ERR AbortError', r)
        await pg.unroute('**/brouter.de/**', slow)
        # a detour point more than 3.5 km off the straight line: «no way near it»
        async def field(route):
            u = route.request.url; import re as _re
            pts = [list(map(float, x.split(','))) for x in _re.search(r'lonlats=([^&]+)', u).group(1).replace('%7C', '|').split('|')]
            if len(pts) == 3 and abs(pts[1][0] - ME[1]) * 111320 * math.cos(math.radians(ME[0])) > 3500:
                return await route.fulfill(status=400, body='via-position not mapped in existing datafile', headers={'Access-Control-Allow-Origin': '*'})
            return await route.fallback()
        await pg.route('**/brouter.de/**', field)
        await pg.evaluate("RO.terrain = 'off'"); await run_q(pg, 15)
        r = await pg.evaluate(RESULTS)
        check('7.3 detour points off the roads: moved closer to the straight line and built — ways home found, all ending at home', len([x for x in r if not x['direct']]) >= 3 and all(x['e'] <= 30 for x in r), [(x['n'], x['len']) for x in r])
        await pg.unroute('**/brouter.de/**', field)
        # Google chosen as the engine, off road: built with BRouter (Google knows no trails)
        n0 = len(m.calls); await pg.evaluate("lsSet('gkey', 'AIza-test'); RO.engine = 'google'; RO.terrain = 'off'")
        await run_q(pg, 0)
        calls = m.calls[n0:]
        check('7.4 Google chosen + off road: the ways home built with BRouter, not Google', any('brouter.de' in c for c in calls) and not any('routes.googleapis.com' in c for c in calls) and len(await pg.evaluate(RESULTS)) >= 1, [len([c for c in calls if 'brouter' in c]), len([c for c in calls if 'routes.googleapis' in c])])
        await pg.evaluate("RO.engine = 'auto'")
        # every build failing: the reason in the list
        m.fail.update({'brouter.de', 'overpass'})
        await run_q(pg, 0)
        t = await pg.evaluate("document.getElementById('gen-list').textContent")
        check('7.5 nothing could be built: the list says why, not «try another length»', 'Не удалось построить маршруты' in t and 'другую длину' not in t, t[:140])
        m.fail.difference_update({'brouter.de', 'overpass'})
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, word in (('en', 'home'), ('he', 'הביתה')):
            b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, Mocks(), geo=ME, storage=st)
            await pg.wait_for_timeout(1200)
            await pg.evaluate(f"lsSet('home', {{ll: {json.dumps(HOME)}, name: 'K'}}); showTab('routes'); routeSeg('plan'); genOpen({{}}, false)"); await pg.wait_for_timeout(200)
            t = await pg.evaluate(OPT); await pg.click('#gq-body [data-v="tohome"]'); await pg.wait_for_timeout(200)
            t2 = await pg.evaluate("document.getElementById('gq-body').textContent"); txt = (t or '') + ' ' + t2
            check(f'6 {lang}: the option and the length question translated', word in txt.lower() and not any('а' <= ch <= 'я' for ch in txt.lower()), txt[:160])
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
