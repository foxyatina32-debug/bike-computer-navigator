# v177: one-way ways on a BRouter route. Its MTB profile charges nothing for a one-way path ridden the wrong way, so the route
# is compared with the one-way ways of OpenStreetMap around it: the planned route is asked once more round the wrong-way
# stretches (kept when it has fewer), the card says what is left («⛔ Против одностороннего движения … первый через N км»)
# or «проложен в обход»; the generator's built routes are checked too (marked, last in the list); the pre-ride card warns for
# any route (a file, a link); rerouting on a ride is not slowed by it. Run: python3 tests/v177.py
import asyncio, sys, os, json, math, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
M = 1 / 110540; KX = 1 / (111320 * math.cos(LAT0 * math.pi / 180))
def pt(n, e): return [round(LAT0 + n * M, 7), round(LON0 + e * KX, 7)]
# a one-way singletrack drawn northwards (0 → 1000 m north), a two-way track beside it 300 m east
SINGLE = [pt(n, 0) for n in range(0, 1001, 50)]
TRACK = [pt(n, 300) for n in range(0, 1001, 50)]
def way(i, g, **t): return {'type': 'way', 'id': i, 'tags': t, 'geometry': [{'lat': p[0], 'lon': p[1]} for p in g]}
OWAYS = [way(1, SINGLE, highway='path', oneway='yes', name='Сингл вниз')]
OVR = """([OWAYS]) => { window.__owq = 0; window.__ov0 = window.__ov0 || overpass;
  window.overpass = async (q, ...a) => { if (q.startsWith('/*ow*/')) { window.__owq++; return { elements: OWAYS }; } if (q.includes('shelter')) return { elements: [] }; return { elements: [] }; }; }"""
def gj(coords): return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'track-length': str(int(len(coords) * 50)), 'filtered ascend': '0'}, 'geometry': {'type': 'LineString', 'coordinates': [[p[1], p[0], 50] for p in coords]}}]}
BR = {'n': 0, 'nogo': 0, 'fixable': True}
async def brouter(route):
    u = route.request.url; BR['n'] += 1
    nog = 'nogos=' in u
    if nog: BR['nogo'] += 1
    # from the north end to the south end: down the one-way singletrack (wrong way) unless it is closed, then the track
    down = list(reversed(SINGLE)); via = [pt(1000, 0)] + list(reversed(TRACK)) + [pt(0, 0)]
    await route.fulfill(json=gj(via if (nog and BR['fixable']) else down), headers={'Access-Control-Allow-Origin': '*'})
async def main():
    url = serve(9177)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=(LAT0, LON0))
        await ctx.route('https://brouter.de/**', brouter)
        await pg.evaluate(OVR, [OWAYS])
        # ---- 1. the rule
        r = await pg.evaluate("""[owDir({ oneway: 'yes' }), owDir({ oneway: '-1' }), owDir({ oneway: 'yes', 'oneway:bicycle': 'no' }), owDir({ junction: 'roundabout' }), owDir({ oneway: 'yes', cycleway: 'opposite' }), owDir({ 'oneway:bicycle': 'yes' }), owDir({ highway: 'path' })]""")
        check('1. the one-way rule (shared with the built-in router): yes / -1 / bikes allowed back / roundabout / opposite lane / bikes only / none', r == [1, -1, 0, 1, 0, 1, 0], r)
        # ---- 2. the check
        r = await pg.evaluate(f"(async () => [await owViol({json.dumps(SINGLE)}), await owViol({json.dumps(list(reversed(SINGLE)))}), await owViol({json.dumps(TRACK)})])()")
        check('2. along the one-way way: nothing; against it: one stretch of ~1 km with its name; the two-way track beside it: nothing', r[0] == [] and len(r[1]) == 1 and 950 <= r[1][0]['len'] <= 1010 and r[1][0]['name'] == 'Сингл вниз' and r[1][0]['at'] == 0 and r[2] == [], r[1])
        q0 = await pg.evaluate("window.__owq")
        await pg.evaluate(f"owViol({json.dumps(list(reversed(SINGLE)))})")
        check('2b. the one-way ways of the area are asked once and kept (the next routes there ask nothing)', q0 == 1 and await pg.evaluate("window.__owq") == 1, [q0, await pg.evaluate("window.__owq")])
        # ---- 3. BRouter with the fix
        A, Z = SINGLE[-1], SINGLE[0]
        r = await pg.evaluate(f"(async () => {{ const x = await brouterRoute([{A}, {Z}], 'xc', 'off', {{ owFix: true, quiet: true }}); return {{ ow: x.ow, fixed: x.owFixed, east: Math.max(...x.coords.map(c => c[1])) }}; }})()")
        check('3. planning: BRouter led down the one-way singletrack → asked again round it → the two-way track, «проложен в обход»', r['ow'] == [] and r['fixed'] == 1 and r['east'] > LON0 + 200 * KX and BR['nogo'] == 1, [r, BR])
        BR['fixable'] = False
        r = await pg.evaluate(f"(async () => {{ const x = await brouterRoute([{A}, {Z}], 'xc', 'off', {{ owFix: true, quiet: true }}); return {{ n: x.ow.length, fixed: x.owFixed || 0 }}; }})()")
        check('3b. no way round: the route as it was, the wrong-way stretch reported', r == {'n': 1, 'fixed': 0}, r)
        n0 = BR['n']; q0 = await pg.evaluate("window.__owq = 0")
        await pg.evaluate(f"brouterRoute([{A}, {Z}], 'xc', 'off', {{ quiet: true }})")
        check('3c. without the fix (rerouting on a ride): one BRouter request, no check — not slowed', BR['n'] - n0 == 1, BR['n'] - n0)
        # ---- 4. the plan card
        r = await pg.evaluate("""(() => { const el = document.getElementById('r-ow'); owNote(el, { ow: [{ at: 2400, len: 300, name: 'Сингл вниз' }] }); const a = [el.hidden, el.textContent];
          owNote(el, { ow: [], owFixed: 2 }); const b = [el.hidden, el.textContent]; owNote(el, { ow: [] }); return [a, b, el.hidden]; })()""")
        check('4. the plan card: «⛔ Против одностороннего движения: 1 уч. · первый через 2.40 км (Сингл вниз)», or «в обход», or nothing', not r[0][0] and r[0][1].startswith('⛔ Против одностороннего движения: 1 уч. · первый через 2.40 км (Сингл вниз)') and not r[1][0] and 'в обход' in r[1][1] and r[2], r)
        # ---- 5. the generator
        r = await pg.evaluate("""(() => { const q = { km: 1, type: 'any', climb: 'any', terrain: 'off' }, me = [32.09, 34.88], line = [[32.09, 34.88], [32.099, 34.88]];
          const a = genItem({ kind: 'gen', name: 'A', line }, me), b = genItem({ kind: 'gen', name: 'B', line, ow: [{ at: 0, len: 900 }] }, me);
          return [genScore(q, a, me), genScore(q, b, me)]; })()""")
        check('5. the generator: a built route against a one-way way scores far worse (goes down the list)', r[1] - r[0] >= 80, r)
        check('5b. and its line in the list says «⛔ против одностороннего»', "' · ⛔ ' + tr('против одностороннего')" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima', 'index.html'), encoding='utf-8').read())
        # ---- 6. the pre-ride card for any route
        await ctx.route('**/v1/forecast**', lambda r: r.fulfill(json={'hourly': {'time': [], 'temperature_2m': []}}, headers={'Access-Control-Allow-Origin': '*'}))
        await pg.evaluate("S.preRide = true; saveS(); setMode('bike', true); lsSet('gkey', '')")
        long = [pt(n, 0) for n in range(3000, 999, -50)] + list(reversed(SINGLE))[1:]   # 2 km to the singletrack, then down it the wrong way
        await ctx.set_geolocation({'latitude': long[0][0], 'longitude': long[0][1], 'accuracy': 5}); await pg.wait_for_timeout(1500)   # at the start of the file's route
        await pg.evaluate(f"Nav.set({{ name: 'Файл', coords: {json.dumps(long)} }})")
        await pg.wait_for_function("!document.getElementById('ask-pre').hidden && document.getElementById('pre-list').textContent.includes('Против одностороннего')", timeout=12000)
        tx = await pg.evaluate("document.getElementById('pre-list').textContent")
        check('6. «Перед выездом» for a route from a file: «⛔ Против одностороннего движения: 1 · первый через 2.00 км (Сингл вниз)»', re.search(r'Против одностороннего движения: 1 · первый через 2\.0\d км \(Сингл вниз\)', tx) and 'ведите велосипед' in tx, tx[tx.find('⛔'):tx.find('⛔') + 200])
        await pg.evaluate("preHide(true); Nav.stop()")
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, w in (('en', 'Against one-way traffic'), ('he', 'נגד כיוון התנועה')):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), geo=(LAT0, LON0))
            t = await pg.evaluate("(() => { const el = document.getElementById('r-ow'); owNote(el, { ow: [{ at: 2400, len: 300, name: '' }] }); const a = el.textContent; owNote(el, { ow: [], owFixed: 1 }); return [a, el.textContent]; })()")
            check(f'7. {lang}: translated', w in t[0] and not re.search('[а-яА-Я]', t[0] + t[1]) and not log['errors'], t)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
