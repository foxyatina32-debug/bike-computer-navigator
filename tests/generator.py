# v157: route generator — questions (loop / one way, length, direction, surface, climbs), then up to 10 routes from
# loops built here, OpenStreetMap routes, my saved routes and the Rochvim Kavuh catalog (read through the own proxy);
# preview / back to the list, «Поехали», «К старту» for a catalog route; voice «кольцо 20 км на север по грунту».
import asyncio, sys, os, json, math, re
from urllib.parse import urlparse, parse_qs, unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''))
ME = (32.09, 34.88)
KX = 111320 * math.cos(ME[0] * math.pi / 180); KY = 110540
def ll(n, e): return [ME[0] + n / KY, ME[1] + e / KX]
def loop_line(cn, ce, r, k=60):   # a circle of radius r (m) around (cn, ce) metres from ME
    return [ll(cn + r * math.cos(2 * math.pi * i / k), ce + r * math.sin(2 * math.pi * i / k)) for i in range(k + 1)]

# OpenStreetMap: an MTB loop 3.2 km round, 6 km north of me → ~20 km; another 20 km loop 6 km south.
OSM_N = loop_line(6000, 0, 3200); OSM_S = loop_line(-6000, 0, 3200)
def overpass(u):
    q = unquote(u)
    if 'out tags bb' in q:
        return {'elements': [{'type': 'relation', 'id': 11, 'tags': {'route': 'mtb', 'name': 'Северное кольцо'}, 'bounds': {'minlat': 32.13, 'minlon': 34.84, 'maxlat': 32.20, 'maxlon': 34.92}},
                             {'type': 'relation', 'id': 12, 'tags': {'route': 'mtb', 'name': 'Южное кольцо'}, 'bounds': {'minlat': 31.98, 'minlon': 34.84, 'maxlat': 32.05, 'maxlon': 34.92}}]}
    out = []
    for rid, name, line in ((11, 'Северное кольцо', OSM_N), (12, 'Южное кольцо', OSM_S)):
        out.append({'type': 'relation', 'id': rid, 'tags': {'route': 'mtb', 'name': name}, 'members': [{'type': 'way', 'role': '', 'geometry': [{'lat': a, 'lon': b} for a, b in line]}]})
    return {'elements': out}

# Rochvim Kavuh pages (only through the proxy): north 20 km loop, south 20 km loop, north 60 km, a category page.
RKB = 'https://rochvim-kavuh.com/tracks/'
def rk_page(name, km, climb, kind, lat, lon):
    t = 'מסלול נקודה לנקודה — אינו חוזר לנקודת ההתחלה.' if kind == 'one' else 'מסלול מעגלי — חוזר לנקודת ההתחלה.'
    return f'<html><head><title>{name} — {km} ק״מ (בינוני), מפה ו-GPX</title></head><body><h1>{name}</h1><div><b>{km}</b>ק״מ</div><div><b>{climb}</b>מ׳ טיפוס</div><p>{t}</p><div>נקודת התחלה{lat:.4f}, {lon:.4f}</div><a href="https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lon:.6f}">נסיעה להתחלה</a></body></html>'
N1, S1, N2 = ll(5000, 500), ll(-5000, 0), ll(6000, -800)
PAGES = {RKB + 'north.html': rk_page('יער צפוני', 21, 240, 'loop', *N1), RKB + 'south.html': rk_page('יער דרומי', 20, 200, 'loop', *S1),
         RKB + 'long.html': rk_page('ארוך', 60, 900, 'one', *N2), RKB + 'cat.html': '<html><head><title>סינגלים במרכז</title></head><body><h1>סינגלים</h1>12 מסלולים</body></html>'}
SITEMAP = '<?xml version="1.0"?><urlset>' + ''.join(f'<url><loc>{u}</loc></url>' for u in ['https://rochvim-kavuh.com/', *PAGES]) + '</urlset>'
WK_HITS = []
def wk(req):
    u = parse_qs(urlparse(req.url).query).get('url', [''])[0]; WK_HITS.append(u)
    if u == 'https://rochvim-kavuh.com/sitemap.xml': return 200, SITEMAP, {'Content-Type': 'application/xml'}
    if u in PAGES: return 200, PAGES[u], {'Content-Type': 'text/html; charset=utf-8'}
    return 404, 'no', {}

MINE = {'id': 'r-mine-1', 'name': 'Моё кольцо на север', 'coords': [p + [30] for p in loop_line(4000, 300, 2900)], 'source': 'Файл: mine.gpx', 'created': 1}

async def main():
    url = serve(8851)
    async with async_playwright() as p:
        m = Mocks(); m.overpass = overpass; m.wk = wk
        st = [['velo:worker', json.dumps('https://wk.test.workers.dev')], ['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'auto'})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=ME, storage=st)
        await pg.wait_for_timeout(1500)
        await pg.evaluate(f"DB.put('routes', {json.dumps(MINE)})"); await pg.evaluate("RK.gap = 30")
        # ---- the questions
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        vis = await pg.evaluate("!!document.getElementById('gen-open').offsetHeight")
        check('1.1 «✨ Куда поедем?» (the generator) at the top of «Построить»', vis)
        await pg.click('#gen-open'); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, t: document.getElementById('gq-t').textContent, n: document.getElementById('gq-n').textContent, back: document.getElementById('gq-back').hidden})")
        check('1.2 question 1 of 5: what kind of route', s['open'] and s['t'] == 'Куда поедем?' and '1 из 5' in s['n'] and s['back'], s)
        await pg.click('#gq-body [data-v="loop"]'); await pg.wait_for_timeout(150)
        t2 = await pg.evaluate("document.getElementById('gq-t').textContent")
        check('1.3 then the length', 'длины' in t2, t2)
        await pg.click('#gq-back'); await pg.wait_for_timeout(150)
        s = await pg.evaluate("({t: document.getElementById('gq-t').textContent, pri: document.querySelector('#gq-body [data-v=\"loop\"]').classList.contains('pri')})")
        check('1.4 «← Назад» goes back, the answer is marked', s['t'] == 'Куда поедем?' and s['pri'], s)
        await pg.click('#gq-body [data-v="loop"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-km="20"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v="0"]'); await pg.wait_for_timeout(150)
        t4 = await pg.evaluate("document.getElementById('gq-t').textContent")
        check('1.5 direction, then the surface (MTB)', 'покрытие' in t4, t4)
        await pg.click('#gq-body [data-v="off"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v="any"]'); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, res: !document.getElementById('gen-res').hidden, sum: document.getElementById('gen-sum').textContent, q: Gen.q})")
        check('1.6 after the last answer: the search starts, the request is summed up', not s['open'] and s['res'] and 'Кольцо' in s['sum'] and '20 км' in s['sum'] and 'на север' in s['sum'] and s['q']['terrain'] == 'off', s)
        await pg.wait_for_function("!Object.values(Gen.st).includes('run') && !RK.busy && rkStats().done === rkStats().total && rkStats().total > 0", timeout=60000)
        await pg.wait_for_timeout(300)
        r = await pg.evaluate("Gen.shown.map(x => ({k: x.kind, n: x.name, len: Math.round(x.len), d: Math.round(x.d), loop: x.loop}))")
        kinds = {x['k'] for x in r}; names = [x['n'] for x in r]
        check('2.1 built loops, OSM, my route and the Rochvim Kavuh catalog are all in the list', {'gen', 'mtb', 'mine', 'rk'} <= kinds, r)
        check('2.2 ≤ 10 routes', 0 < len(r) <= 10, len(r))
        check('2.3 north only: the southern OSM loop and the southern catalog route are not offered', 'Южное кольцо' not in names and 'יער דרומי' not in names, names)
        check('2.4 length: the 60 km catalog route (asked 20 km) is not offered', 'ארוך' not in names, names)
        check('2.5 built loops start where I am, length near 20 km', all(x['d'] < 50 and 12000 < x['len'] < 30000 and x['loop'] for x in r if x['k'] == 'gen'), [x for x in r if x['k'] == 'gen'])
        cat = await pg.evaluate("(async () => { const c = await DB.get('kv', 'rkCat'); return {urls: c.urls.length, r: Object.values(c.r).map(x => x.x ? 'skip' : x.n + '|' + x.km + '|' + x.c + '|' + x.t)}; })()")
        check('2.6 catalog: sitemap read, route pages parsed (name, km, climb, loop / one way), the list page skipped', cat['urls'] == 4 and 'יער צפוני|21|240|loop' in cat['r'] and 'ארוך|60|900|one' in cat['r'] and 'skip' in cat['r'], cat)
        check('2.7 catalog pages went through the own proxy', any('north.html' in h for h in WK_HITS), WK_HITS[:3])
        st_txt = await pg.evaluate("document.getElementById('gen-st').textContent")
        check('2.8 status names the sources', 'OpenStreetMap' in st_txt and 'Rochvim Kavuh' in st_txt and 'Подбираю' not in st_txt, st_txt)
        # ---- a page read once is not read again
        n0 = len(WK_HITS); await pg.evaluate("rkSync()"); await pg.wait_for_function("!RK.busy", timeout=10000)
        check('2.9 the catalog is kept: nothing is read again', len(WK_HITS) == n0, len(WK_HITS) - n0)
        # ---- preview and back
        i_osm = next(i for i, x in enumerate(r) if x['k'] == 'mtb')
        await pg.click(f'#gen-list [data-gm="{i_osm}"]'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("({pv: !document.getElementById('nr-pv').hidden, t: document.getElementById('nr-pv-t').textContent, site: document.getElementById('nr-pv-site').hidden})")
        check('3.1 «Смотреть»: the route on the map with its card', s['pv'] and s['t'] == 'Северное кольцо' and s['site'], s)
        await pg.click('#nr-pv-back'); await pg.wait_for_timeout(300)
        s = await pg.evaluate("({pv: !document.getElementById('nr-pv').hidden, plan: !document.getElementById('r-plan').hidden, res: !document.getElementById('gen-res').hidden})")
        check('3.2 «← К списку» returns to the generator list', not s['pv'] and s['plan'] and s['res'], s)
        i_rk = next(i for i, x in enumerate(r) if x['k'] == 'rk')
        await pg.click(f'#gen-list [data-gm="{i_rk}"]'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("({t: document.getElementById('nr-pv-t').textContent, site: !document.getElementById('nr-pv-site').hidden, go: document.getElementById('nr-pv-go').textContent, d: document.getElementById('nr-pv-d').textContent, km: document.getElementById('nr-pv-km').textContent})")
        check('3.3 catalog route: card with «📄 GPX на сайте» and «Только подъезд» (v183), the GPX is on the site', s['t'] == 'יער צפוני' and s['site'] and s['go'] == 'Только подъезд' and 'GPX' in s['d'] and s['km'].startswith('21'), s)
        await pg.click('#nr-pv-go'); await pg.wait_for_function("!document.getElementById('nr-pv').hidden && /До старта/.test(document.getElementById('nr-pv-t').textContent) && !Nav.route", timeout=15000)   # v180: the way to the start seen first
        await pg.click('#nr-pv-go'); await pg.wait_for_function("Nav.route && /До старта/.test(Nav.route.name)", timeout=15000)
        e = await pg.evaluate(f"(() => {{ const c = Nav.route.coords; return {{first: hav(c[0], {json.dumps(list(ME))}), last: hav(c[c.length - 1], {json.dumps(N1)})}}; }})()")
        check('3.4 «К старту»: navigation from me to the catalog route start', e['first'] < 30 and e['last'] < 30, e)
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(300)
        s = await pg.evaluate("({site: document.getElementById('nr-pv-site').hidden, go: document.getElementById('nr-pv-go').textContent})")
        check('3.5 the card is back to normal for other routes', s['site'] and s['go'] == 'Поехали', s)
        # ---- «Поехали» on a built loop
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
        i_gen = next(i for i, x in enumerate(r) if x['k'] == 'gen')
        await pg.click(f'#gen-list [data-gg="{i_gen}"]'); await pg.wait_for_timeout(600)
        s = await pg.evaluate(f"({{name: Nav.route && Nav.route.name, loopy: Nav.loopy, first: Nav.route && hav(Nav.route.coords[0], {json.dumps(list(ME))}), opts: Nav.route && Nav.route.opts && Nav.route.opts.terrain}})")
        check('4.1 «Поехали» on a built loop: navigation starts here, the surface kept for reroutes', s['name'] and 'Кольцо' in s['name'] and s['loopy'] and s['first'] < 30 and s['opts'] == 'off', s)
        await pg.evaluate("Nav.stop()")
        # ---- «Ещё варианты» turns the built loops
        a0 = await pg.evaluate("Gen.items.filter(x => x.kind === 'gen').map(x => x.mid[0].toFixed(4) + x.mid[1].toFixed(4)).join()")
        await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.click('#gen-more')
        await pg.wait_for_function("Gen.st.built !== 'run'", timeout=30000)
        a1 = await pg.evaluate("Gen.items.filter(x => x.kind === 'gen').map(x => x.mid[0].toFixed(4) + x.mid[1].toFixed(4)).join()")
        check('4.2 «Ещё варианты»: other built loops, the rest of the list stays', a1 and a1 != a0 and await pg.evaluate("Gen.items.some(x => x.kind === 'rk') && Gen.items.some(x => x.kind === 'mtb')"), (a0[:30], a1[:30]))
        # ---- «Изменить запрос» opens the questions with the last answers
        await pg.click('#gen-edit'); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, pri: document.querySelector('#gq-body [data-v=\"loop\"]').classList.contains('pri')})")
        check('4.3 «Изменить запрос»: from question 1, the last answers marked', s['open'] and s['pri'], s)
        await pg.click('#gq-x')
        check('4 no JS errors', not log['errors'], log['errors'][:3])

        # ---- voice
        v = await pg.evaluate("""[['кольцо 30 км на север по грунту', 1], ['маршрут на 2 часа на восток', 1], ['поехали в модиин', 0], ['поехали домой', 0], ['построй маршрут в одну сторону 40 км на юг по асфальту ровно', 1], ['מסלול מעגלי 20 ק"מ צפונה', 1], ['loop 25 km west with hills', 1], ['где вода', 0]].map(([t]) => [t, genParse(t.toLowerCase())])""")
        def g(i): return v[i][1] or {}
        check('5.1 «кольцо 30 км на север по грунту»', g(0) == {'type': 'loop', 'km': 30, 'dir': 0, 'terrain': 'off'}, g(0))
        check('5.2 «маршрут на 2 часа на восток» → length from time', g(1).get('dir') == 90 and 25 <= g(1).get('km', 0) <= 40, g(1))
        check('5.3 places and «домой» are not the generator', v[2][1] is None and v[3][1] is None and v[7][1] is None, [v[2][1], v[3][1], v[7][1]])
        check('5.4 one way, 40 km, south, asphalt, flat', g(4) == {'type': 'one', 'km': 40, 'dir': 180, 'terrain': 'road', 'climb': 'flat'}, g(4))
        check('5.5 Hebrew and English', g(5) == {'type': 'loop', 'km': 20, 'dir': 0} and g(6) == {'type': 'loop', 'km': 25, 'dir': 270, 'climb': 'hill'}, [g(5), g(6)])
        await pg.evaluate("Voice.run('кольцо 15 км на север')"); await pg.wait_for_timeout(500)
        s = await pg.evaluate("({q: Gen.q, vc: document.getElementById('vc').hidden, res: !document.getElementById('gen-res').hidden})")
        check('5.6 said with a length: the generator builds at once, the voice panel closes', s['q'] and s['q']['km'] == 15 and s['q']['dir'] == 0 and s['q']['type'] == 'loop' and s['vc'] and s['res'], s)
        await pg.wait_for_function("!Object.values(Gen.st).includes('run')", timeout=60000)
        await pg.evaluate("Voice.run('подбери маршрут на запад')"); await pg.wait_for_timeout(400)
        s = await pg.evaluate("({open: !document.getElementById('ask-gen').hidden, t: document.getElementById('gq-t').textContent, ans: Gen.ans})")
        check('5.7 said without a length: the questions open, the direction already answered', s['open'] and s['ans'].get('dir') == 270 and s['t'] == 'Куда поедем?', s)
        await pg.click('#gq-body [data-v="one"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-km="10"]'); await pg.wait_for_timeout(150)
        t = await pg.evaluate("document.getElementById('gq-t').textContent")
        check('5.8 …the direction question is skipped', 'покрытие' in t, t)
        await pg.click('#gq-x')
        check('5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- no proxy: the catalog says what is needed, the rest works; a city bike: no catalog, no surface question
        m = Mocks(); m.overpass = overpass
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=ME, storage=[['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'off', 'engine': 'auto'})]])
        await pg.wait_for_timeout(1500)
        await pg.evaluate("genRun({type: 'any', km: 20, dir: null, terrain: 'off', climb: 'any'})")
        await pg.wait_for_function("!Object.values(Gen.st).includes('run') && !RK.busy", timeout=60000); await pg.wait_for_timeout(200)
        s = await pg.evaluate("({st: document.getElementById('gen-st').textContent, kinds: [...new Set(Gen.shown.map(x => x.kind))], one: Gen.shown.some(x => x.kind === 'gen' && !x.loop), loop: Gen.shown.some(x => x.kind === 'gen' && x.loop)})")
        check('6.1 no proxy: the status says a proxy is needed for Rochvim Kavuh', 'прокси' in s['st'], s['st'])
        check('6.2 …built loops and one-way rides (any direction) and OSM still offered', 'gen' in s['kinds'] and 'mtb' in s['kinds'] and s['one'] and s['loop'], s)
        await pg.evaluate("RO.bike = 'city'; Gen.st = {}; genOpen({}, true)"); await pg.wait_for_timeout(200)
        n = await pg.evaluate("document.getElementById('gq-n').textContent")
        check('6.3 city bike: 4 questions (no surface)', '1 из 4' in n, n)
        await pg.click('#gq-x')
        check('6 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- English / Hebrew texts
        for lang, word in (('en', 'Where to?'), ('he', 'לאן נוסעים?')):   # v178: «Куда поедем?»
            m = Mocks(); b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, m, geo=ME)
            await pg.wait_for_timeout(1200); await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(200)
            await pg.click('#gen-open'); await pg.wait_for_timeout(200)
            s = await pg.evaluate("({btn: document.getElementById('gen-open').innerText, t: document.getElementById('gq-t').textContent, body: document.getElementById('gq-body').innerText})")
            cyr = bool(re.search('[А-Яа-я]', s['btn'] + s['t'] + s['body']))
            check(f'7 [{lang}] generator translated', word in s['btn'] and not cyr, s)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
