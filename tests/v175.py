# v175 (fourth audit + Gemini audit, honest hints and the screen): the surface shares count the part the map says nothing
# about («нет данных»), not «асфальт 100%»; the pre-ride card gives the real chance of rain (15% is not «без дождя»); the
# Shabbat line does not promise working fountains; a partial map download says «Скачано частично» first; SOS keeps its
# place when the legend tab comes and goes; on a wide screen the panel runs the full height and a map tap does not close
# it; one place once in the search results; ✕ and ⏻ drawn (no font glyph); VoiceOver hears which site «Открыть» / «×» is
# for. Run: python3 tests/v175.py
import asyncio, sys, os, json, math, time, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima', 'index.html'), encoding='utf-8').read()
LAT0, LON0 = 32.09, 34.88
M = 1 / 110540; KX = 1 / (111320 * math.cos(LAT0 * math.pi / 180))
def pt(n, e): return [round(LAT0 + n * M, 7), round(LON0 + e * KX, 7)]
ROUTE = [pt(n, 0) for n in range(0, 3001, 50)] + [pt(3000, e) for e in range(50, 3001, 50)]
# the analysis: half the route on a street with asphalt, half on a road with no surface tag
HALF = len(ROUTE) // 2
INS = [{'type': 'way', 'tags': {'highway': 'residential', 'surface': 'asphalt'}, 'geometry': [{'lat': c[0], 'lon': c[1]} for c in ROUTE[:HALF + 1]]},
       {'type': 'way', 'tags': {'highway': 'unclassified'}, 'geometry': [{'lat': c[0], 'lon': c[1]} for c in ROUTE[HALF:]]}]
FIX = """([INS]) => { window.overpass = async q => q.includes('shelter') ? { elements: INS } : { elements: [] }; }"""
RAIN = {'p': 15}
async def forecast(route):
    now = int(time.time()) // 3600 * 3600 - 7200; n = 48
    h = {'time': [now + k * 3600 for k in range(n)], 'temperature_2m': [24] * n, 'apparent_temperature': [24] * n, 'precipitation_probability': [RAIN['p']] * n,
         'weather_code': [1] * n, 'wind_speed_10m': [5] * n, 'wind_direction_10m': [0] * n, 'uv_index': [3] * n}
    await route.fulfill(json={'hourly': h}, headers={'Access-Control-Allow-Origin': '*'})
PL = "document.getElementById('pre-list').textContent"
SOS = "(() => { const r = document.getElementById('t-sos').getBoundingClientRect(); return [Math.round(r.top), Math.round(r.left)]; })()"
TAB = "(() => { const t = document.getElementById('legend-tab'), s = document.getElementById('t-sos').getBoundingClientRect(); if (t.hidden || t.classList.contains('ovh')) return 'hidden'; const r = t.getBoundingClientRect(); return { over: r.top < s.bottom && r.bottom > s.top && r.left < s.right && r.right > s.left }; })()"
async def main():
    url = serve(9175)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=(LAT0, LON0))
        # ---- 1. surface: the part the map does not describe
        r = await pg.evaluate("""(() => { const H = ['Longitude', 'Latitude', 'Elevation', 'Distance', 'CostPerKm', 'WayTags'];
          const mix = brMix({ messages: [H, [0, 0, 0, 500, 0, 'highway=residential'], [0, 0, 0, 300, 0, 'highway=unclassified'], [0, 0, 0, 100, 0, 'highway=track'], [0, 0, 0, 100, 0, 'highway=path']] });
          const d = document.createElement('div'); d.innerHTML = mixHtml(mix); return { mix, leg: d.textContent }; })()""")
        check('1. BRouter: a road / track with no surface tag is «нет данных», a street and a path are said (50% асфальт, 40% нет данных, 10% тропа)', r['mix'] == [500, 0, 100, 400] and 'Асфальт 50%' in r['leg'] and 'Нет данных 40%' in r['leg'] and 'Тропа 10%' in r['leg'], r)
        r = await pg.evaluate("[surfKnown({ highway: 'unclassified' }), surfKnown({ highway: 'unclassified', surface: 'asphalt' }), surfKnown({ highway: 'track', tracktype: 'grade3' }), surfKnown({ highway: 'primary' }), surfClass({ highway: 'unclassified' })]")
        check('1b. what the map says: a surface tag, a track grade, a main road; the router still treats an untagged road as paved', r == [False, True, True, True, 0], r)
        # ---- 2. the pre-ride card: rain and the analysis
        await ctx.route('**/v1/forecast**', forecast)
        await pg.evaluate(FIX, [INS]); await pg.evaluate("S.preRide = true; saveS(); setMode('bike', true); lsSet('gkey', '')")
        await pg.evaluate(f"Nav.set({{ name: 'Дождь', coords: {json.dumps(ROUTE)} }})")
        await pg.wait_for_function(f"!document.getElementById('ask-pre').hidden && /°/.test({PL}) && /Асфальт|Нет данных/.test({PL})", timeout=12000)
        tx = await pg.evaluate(PL)
        check('2. 15% chance of rain: said as «вероятность дождя 15%», not «без дождя»', 'вероятность дождя 15%' in tx and 'без дождя' not in tx, tx[:300])
        check('2b. the surface: half asphalt, half «нет данных» (not «Асфальт 100%»)', 'Асфальт 100%' not in tx and re.search(r'Асфальт (4[5-9]|5[0-5])% · Нет данных (4[5-9]|5[0-5])%', tx), tx)
        await pg.evaluate("preHide(true); Nav.stop()")
        RAIN['p'] = 0
        await pg.evaluate(f"Nav.set({{ name: 'Сухо', coords: {json.dumps(ROUTE)} }})")
        await pg.wait_for_function(f"!document.getElementById('ask-pre').hidden && /°/.test({PL})", timeout=12000)
        check('2c. 0%: «без дождя»', 'без дождя' in await pg.evaluate(PL))
        await pg.evaluate("preHide(true); Nav.stop()")
        check('3. Shabbat: no promise that the fountains work — «Возьмите еду и воду с собой»', 'фонтанчики работают' not in SRC and "PR3('Возьмите еду и воду с собой'" in SRC)
        # ---- 4. a partial map download
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(300)
        await pg.evaluate("map.setView([32.09, 34.88], 15, { animate: false })")
        n = {'i': 0}
        async def tiles(route):
            n['i'] += 1
            if n['i'] % 3 == 0: return await route.fulfill(status=503, body='')
            await route.fulfill(status=200, body=b'\x89PNG\r\n\x1a\n', headers={'Content-Type': 'image/png', 'Access-Control-Allow-Origin': '*'})
        await ctx.route(re.compile(r'israelhiking\.osm\.org\.il/'), tiles)
        await pg.evaluate("caches.delete('velo-tiles-v1').then(() => caches.open('velo-tiles-v1')).then(c => { tileCache = c; })")
        await pg.evaluate("document.getElementById('dl-go').click()")
        await pg.wait_for_function("!DL.running && /Скачано частично|Готово/.test(document.getElementById('dl-stat').textContent)", timeout=60000)
        st = await pg.evaluate("document.getElementById('dl-stat').textContent")
        check('4. some tiles failed: «Скачано частично: N из M тайлов» and «ещё раз» first, not «Готово»', st.startswith('Скачано частично:') and ' из ' in st and 'ещё раз' in st and 'Готово' not in st, st)
        await ctx.unroute(re.compile(r'israelhiking\.osm\.org\.il/'))
        await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(300)
        # ---- 5. SOS stays where it is when the legend tab comes and goes
        await pg.evaluate("setBase('osm')"); await pg.wait_for_timeout(600)
        a = await pg.evaluate(SOS); ta = await pg.evaluate("document.getElementById('legend-tab').hidden")
        await pg.evaluate("setBase('ihm_mtb_he')"); await pg.wait_for_timeout(800)
        b2 = await pg.evaluate(SOS); tb = await pg.evaluate("document.getElementById('legend-tab').hidden"); tab = await pg.evaluate(TAB)
        check('5. the legend tab appears with the trail map: SOS does not move, the tab is not on it', ta and not tb and a == b2 and tab != 'hidden' and not tab['over'], [a, b2, ta, tb, tab])
        await pg.evaluate("setBase('osm')"); await pg.wait_for_timeout(600)
        check('5b. and back: SOS still in the same place', await pg.evaluate(SOS) == a, [a, await pg.evaluate(SOS)])
        # ---- 7. one place once in the search results
        r = await pg.evaluate("""dedupPlaces([{ name: 'Модиин-Маккабим-Реут', lat: '31.898', lon: '35.010' }, { name: 'Модиин-Маккабим-Реут', lat: '31.905', lon: '35.007' },
          { display_name: 'Герцль, Хайфа', lat: '32.81', lon: '34.99' }, { display_name: 'Герцль, Тель-Авив', lat: '32.06', lon: '34.77' }, { name: 'Кафе', lat: '32.0601', lon: '34.7701' }, { name: 'Дубль', lat: '32.06002', lon: '34.77002' }, { name: 'Тель-Авив, порт', lat: '32.10', lon: '34.80' }, { name: 'Тель-Авив', lat: '32.0853', lon: '34.7818' }]).map(x => x.name || x.display_name)""")
        check('7. search: the town as a point and as a boundary once; one name in two cities kept; a café 14 m away kept, the very same point dropped; «Тель-Авив» and «Тель-Авив, порт» are two places', r == ['Модиин-Маккабим-Реут', 'Герцль, Хайфа', 'Герцль, Тель-Авив', 'Кафе', 'Тель-Авив, порт', 'Тель-Авив'], r)
        # ---- 8. drawn icons
        r = await pg.evaluate("""['#app-off', '#off-close', '#gs-x', '#vc-x', '#v3-x', '#fx-x', '#sb-x', '#ins-chip'].map(k => { const e = document.querySelector(k); return [k, !!e.querySelector('svg.gi'), /[⏻✕]/.test(e.textContent)]; })""")
        check('8. ⏻ and ✕ drawn (SVG), no font glyph left in those buttons', all(x[1] and not x[2] for x in r), r)
        g = await pg.evaluate("(() => { const s = getComputedStyle(document.querySelector('#app-off svg.gi')); return [s.width, s.stroke !== 'none']; })()")
        check('8b. the icon has the size of the text and its colour', g[1] and g[0] not in ('0px', 'auto'), g)
        # ---- 9. VoiceOver
        await pg.evaluate("lsSet('sites', [{ name: 'Израиль Хайкинг', url: 'https://israelhiking.osm.org.il' }, { name: 'Trailforks', url: 'https://www.trailforks.com' }]); renderSites()")
        r = await pg.evaluate("[...document.querySelectorAll('#st-list a, #st-list [data-sdel]')].map(e => e.getAttribute('aria-label'))")
        check('9. the sites list: each «Открыть» / «×» says which site', r == ['Открыть: Израиль Хайкинг', 'Удалить: Израиль Хайкинг', 'Открыть: Trailforks', 'Удалить: Trailforks'], r)
        # ---- 11. the time of a GPS fix in microseconds (as WebKit gave in the tests) or seconds is read as milliseconds
        r = await pg.evaluate("""(() => { const n = Date.now(); const T = t => posT({ timestamp: t });
          const a = [Math.abs(T(n * 1000) - n) < 2, Math.abs(T(Math.round(n / 1000)) - n) < 1000, T(n) === n];
          GPS.fix = null; onFix({ timestamp: (n - 3600e3) * 1000, coords: { latitude: 32.2, longitude: 34.95, accuracy: 5, altitude: null, altitudeAccuracy: null, speed: null, heading: null } });
          const f = GPS.fix; GPS.fix = Object.assign({}, GPS.fix || {}, { lat: 32.2, lon: 34.95, acc: 5, t: n + 3600e3 }); const fut = startFix(); GPS.fix = null;
          return { a, fix: f ? Math.round((n - f.t) / 60e3) : 'dropped', fut: fut && fut.age }; })()""")
        check('11. a fix time in µs / s is read as ms: an hour-old fix in µs is not taken as new; a time «from the future» is not «here»', r['a'] == [True, True, True] and r['fix'] == 'dropped' and r['fut'] != 0, r)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 6. wide screen: the panel full height, a map tap does not close it
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(1280, 800))
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(500)
        r = await pg.evaluate("(() => { const s = document.getElementById('sheet-profile').getBoundingClientRect(); return { wide: document.body.classList.contains('wide'), top: Math.round(s.top), bottom: Math.round(s.bottom), h: innerHeight }; })()")
        check('6. wide screen: the panel from the top bar to the bottom of the screen', r['wide'] and r['top'] < 90 and r['bottom'] >= r['h'] - 30, r)
        r = await pg.evaluate("['t-compass', 'compass-lbl', 'locw'].map(k => { const e = document.getElementById(k); return !e || getComputedStyle(e).display === 'none'; })")
        check('6f. nothing of the map buttons peeks out from under the panel (compass, place name hidden while it is open)', all(r), r)
        await pg.mouse.click(900, 400); await pg.wait_for_timeout(400)
        check('6b. a tap on the map beside it does not close it', await pg.evaluate("!document.getElementById('sheet-profile').hidden"))
        await pg.evaluate("document.querySelector('#sheet-profile [data-close]').click()"); await pg.wait_for_timeout(300)
        check('6c. its ✕ closes it', await pg.evaluate("document.getElementById('sheet-profile').hidden"))
        await pg.evaluate("showTab('routes')"); await pg.wait_for_timeout(400)
        r = await pg.evaluate("(() => { const s = document.getElementById('sheet-routes').getBoundingClientRect(); return [Math.round(s.top), Math.round(s.bottom), innerHeight]; })()")
        check('6d. another panel the same height', r[0] < 90 and r[1] >= r[2] - 30, r)
        check('no JS errors (wide)', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 6e. phone: a map tap still closes the panel
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(400)
        await pg.evaluate("map.fire('click', { latlng: map.getCenter() })"); await pg.wait_for_timeout(300)
        check('6e. phone: a tap on the map closes the panel as before', await pg.evaluate("document.getElementById('sheet-profile').hidden"))
        await b.close()
        # ---- 10. translations
        for lang, want in (('en', ['Partly downloaded', 'chance of rain']), ('he', ['הורד חלקית', 'סיכוי לגשם'])):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            r = await pg.evaluate("[tr('Скачано частично: 10 из 15 тайлов. Нажмите «Скачать» ещё раз — уже скачанное не повторится'), PR3('вероятность дождя 15%', 'chance of rain 15%', 'סיכוי לגשם 15%'), tr('Нет данных 40%')]")
            check(f'10. {lang}: the new lines translated', want[0] in r[0] and not any('а' <= ch <= 'я' for ch in r[0].lower()) and want[1] in r[1] and not any('а' <= ch <= 'я' for ch in r[2].lower()), r)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
