# v176: Rochvim Kavuh routes (rochvim-kavuh.com, the catalog read gently and kept on the phone) in «Трассы рядом» — by the
# start within the radius, marked «Rochvim Kavuh · difficulty · до старта N», their own «Rochvim Kavuh» filter, «Смотреть»
# shows the start and the numbers with «На сайте» and «К старту», «← К списку» back to the list — and in «Поиск по всему
# Израилю» by name, before OpenStreetMap (also when OpenStreetMap does not answer). Run: python3 tests/v176.py
import asyncio, sys, os, json, math, re
from urllib.parse import unquote_plus
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ME = (32.09, 34.88)
KX = 111320 * math.cos(ME[0] * math.pi / 180); KY = 110540
def ll(n, e): return [round(ME[0] + n / KY, 6), round(ME[1] + e / KX, 6)]
def line(n0, e0, n1, e1, k=20): return [ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k) for i in range(k + 1)]
OSM = {101: ('mtb', 'סינגל בן שמן', line(1000, -500, 1000, 1500))}
def bounds(g): la = [p[0] for p in g]; lo = [p[1] for p in g]; return {'minlat': min(la), 'minlon': min(lo), 'maxlat': max(la), 'maxlon': max(lo)}
B = 'https://rochvim-kavuh.com/tracks/'
RK = {B + 'a.html': {'u': B + 'a.html', 'n': 'יער בן שמן — סינגל', 'km': 18, 'c': 320, 't': 'loop', 'df': 'בינוני', 's': ll(3000, 0)},
      B + 'b.html': {'u': B + 'b.html', 'n': 'Modiin hills', 'km': 32, 'c': 540, 't': 'one', 'df': 'קשה', 's': ll(-8000, 2000)},
      B + 'c.html': {'u': B + 'c.html', 'n': 'Far north', 'km': 40, 'c': 900, 't': 'loop', 'df': '', 's': ll(90000, 0)},
      B + 'x.html': {'x': 1}}
CAT = {'id': 'rkCat', 'urls': list(RK), 'mapAt': 0, 'r': RK}
class M(Mocks):
    def __init__(s): super().__init__(); s.ovfail = False; s.rk = 0
    async def handle(s, route):
        u = route.request.url
        if 'rochvim-kavuh.com' in u: s.rk += 1; return await route.abort('failed')
        if 'overpass' not in u: return await super().handle(route)
        q = unquote_plus((route.request.post_data or '')[5:])
        if s.ovfail: return await route.abort('failed')
        if re.search(r'around:(\d+)', q):
            return await route.fulfill(json={'elements': [{'type': 'relation', 'id': i, 'bounds': bounds(g), 'tags': {'type': 'route', 'route': r, 'name': n}} for i, (r, n, g) in OSM.items()]}, headers={'Access-Control-Allow-Origin': '*'})
        m = re.search(r'relation\(id:([\d,]+)\)', q)
        if m:
            return await route.fulfill(json={'elements': [{'type': 'relation', 'id': i, 'tags': {'type': 'route', 'route': OSM[i][0], 'name': OSM[i][1]},
                'members': [{'type': 'way', 'ref': i * 10, 'role': '', 'geometry': [{'lat': p[0], 'lon': p[1]} for p in OSM[i][2]]}]} for i in map(int, m.group(1).split(','))]}, headers={'Access-Control-Allow-Origin': '*'})
        if 'area.il' in q:   # the name search
            return await route.fulfill(json={'elements': [{'type': 'relation', 'id': 555, 'tags': {'type': 'route', 'route': 'mtb', 'name': 'Ben Shemen MTB'}, 'center': {'lat': 31.95, 'lon': 34.93}}] if 'Shemen' in q or 'שמן' in q else []}, headers={'Access-Control-Allow-Origin': '*'})
        return await route.fulfill(json={'elements': []}, headers={'Access-Control-Allow-Origin': '*'})
LIST = "[...document.querySelectorAll('#nr-list .item')].map(x => ({t: x.querySelector('.t').textContent, s: x.querySelector('.s').textContent}))"
TR = "[...document.querySelectorAll('#tr-list .item')].map(x => x.querySelector('.t').textContent + ' | ' + x.querySelector('.s').textContent)"
async def main():
    url = serve(9176)
    async with async_playwright() as p:
        m = M(); b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=ME)
        await pg.evaluate("c => DB.put('kv', Object.assign(c, { mapAt: Date.now() })).then(() => { RK.cat = null; })", CAT)
        await pg.evaluate("showTab('routes'); routeSeg('trails')")
        await pg.wait_for_function("document.querySelectorAll('#nr-list .item').length > 1", timeout=15000)
        L = await pg.evaluate(LIST)
        check('1. «Трассы рядом»: the Rochvim Kavuh routes whose start is within 15 km join the OSM ones, nearest first; the far one not', [x['t'] for x in L] == ['סינגל בן שמן', 'יער בן שמן — סינגל', 'Modiin hills'], [x['t'] for x in L])
        check('1b. marked «Rochvim Kavuh · difficulty», the length, «⟳ кольцо», «до старта»', L[1]['s'].startswith('Rochvim Kavuh · בינוני · 18.0 км · ⟳ кольцо · до старта 3') and 'до старта 8' in L[2]['s'], [L[1]['s'], L[2]['s']])
        check('1c. a full catalog read this week: nothing more asked from the site', m.rk == 0, m.rk)
        await pg.click('#nr-k [data-k="rk"]'); await pg.wait_for_timeout(200)
        check('2. the «Rochvim Kavuh» filter: only theirs', [x['t'] for x in await pg.evaluate(LIST)] == ['יער בן שמן — סינגל', 'Modiin hills'])
        await pg.click('#nr-k [data-k="bike"]'); await pg.wait_for_timeout(200)
        check('2b. «Вело» (OSM bike routes) does not take them in', not any('Rochvim' in x['s'] for x in await pg.evaluate(LIST)))
        await pg.click('#nr-k [data-k="mtb"]'); await pg.wait_for_timeout(200)
        check('2c. «MTB» shows the OSM MTB route only', [x['t'] for x in await pg.evaluate(LIST)] == ['סינגל בן שמן'])
        await pg.click('#nr-k [data-k="all"]'); await pg.wait_for_timeout(200)
        await pg.click('#nr-list [data-nm="1"]'); await pg.wait_for_timeout(500)
        r = await pg.evaluate("({ vis: !document.getElementById('nr-pv').hidden, t: document.getElementById('nr-pv-t').textContent, s: document.getElementById('nr-pv-s').textContent, site: !document.getElementById('nr-pv-site').hidden, go: document.getElementById('nr-pv-go').textContent, km: document.getElementById('nr-pv-km').textContent })")
        check('3. «Смотреть»: its start and numbers, «GPX на сайте», «Только подъезд» (v183)', r['vis'] and r['t'] == 'יער בן שמן — סינגל' and 'Rochvim Kavuh' in r['s'] and r['site'] and r['go'] == 'Только подъезд' and r['km'].startswith('18'), r)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(400)
        check('3b. «← К списку» back to «Трассы рядом» (not the generator)', await pg.evaluate("!document.getElementById('sheet-routes').hidden && document.getElementById('nr-pv').hidden && document.querySelectorAll('#nr-list .item').length === 3 && document.getElementById('ask-gen').hidden"))
        # ---- 4. the name search
        await pg.fill('#tr-q', 'בן שמן'); await pg.wait_for_timeout(2500)
        t = await pg.evaluate(TR)
        check('4. «Поиск по всему Израилю»: the Rochvim Kavuh route by name first, then OpenStreetMap', len(t) == 2 and t[0].startswith('יער בן שמן — סינגל | Rochvim Kavuh') and t[1].startswith('Ben Shemen MTB'), t)
        await pg.fill('#tr-q', 'modiin'); await pg.wait_for_timeout(2500)
        t = await pg.evaluate(TR)
        check('4b. any letter case; OSM found nothing — no «Не найдено» under it', len(t) == 1 and t[0].startswith('Modiin hills') and 'Не найдено' not in await pg.evaluate("document.getElementById('tr-list').textContent"), t)
        await pg.click('#tr-list [data-trk="0"]'); await pg.wait_for_timeout(400)
        check('4c. «Смотреть» from the search: the card', await pg.evaluate("!document.getElementById('nr-pv').hidden && document.getElementById('nr-pv-t').textContent === 'Modiin hills'"))
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(300)
        m.ovfail = True; await pg.fill('#tr-q', 'Modiin hills')
        try: await pg.wait_for_function("document.getElementById('tr-list').textContent.includes('не ответил')", timeout=90000)
        except Exception: pass
        txt = await pg.evaluate("document.getElementById('tr-list').textContent")
        check('4d. OpenStreetMap does not answer: their route is still found, and it says OSM did not answer', 'Modiin hills' in txt and 'OpenStreetMap не ответил' in txt, txt[:200])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang in ('en', 'he'):
            m = M(); b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', m, geo=ME)
            await pg.evaluate("c => DB.put('kv', Object.assign(c, { mapAt: Date.now() })).then(() => { RK.cat = null; })", CAT)
            await pg.evaluate("showTab('routes'); routeSeg('trails')")
            await pg.wait_for_function("document.querySelectorAll('#nr-list .item').length > 1", timeout=15000)
            s = (await pg.evaluate(LIST))[1]['s']
            check(f'5. {lang}: translated, no Russian left', 'Rochvim Kavuh' in s and not re.search('[а-яА-Я]', s) and not log['errors'], [s, log['errors'][:2]])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
