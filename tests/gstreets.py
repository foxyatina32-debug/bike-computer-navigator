# v154: a route by Google whose instructions have no street name (Google often says just «Поверните направо», in Israel by
# bike most of all) gets the street from OpenStreetMap, like every other route: «Поверните направо на улицу Жаботинского»
# and «с улицы Бялик» in the banner and the voice (it used to stay «Поверните направо»). An instruction that names the street
# keeps Google's own words (nothing added twice); the street on Google's second line is joined; Hebrew UI likewise.
# Run: python3 tests/gstreets.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, g_routes
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
A, B = (32.09, 34.88), (32.096, 34.888)
C = (B[0], A[1])                       # Google's fake route: north to the corner, then right (east)
def way(i, tags, a, b): return {'type': 'way', 'id': i, 'tags': tags, 'geometry': [{'lat': a[0] - (b[0] - a[0]) * .1, 'lon': a[1] - (b[1] - a[1]) * .1}, {'lat': b[0] + (b[0] - a[0]) * .1, 'lon': b[1] + (b[1] - a[1]) * .1}]}
WAYS = [way(1, {'highway': 'residential', 'name': 'ביאליק', 'name:ru': 'Бялик'}, A, C), way(2, {'highway': 'residential', 'name': "ז'בוטינסקי", 'name:ru': 'Жаботинского'}, C, B)]

async def run(p, url, instr, lang='ru'):
    m = Mocks(); m.overpass = lambda u: {'elements': WAYS}
    b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', m, geo=A)
    async def google(route):
        body = json.loads(route.request.post_data or '{}'); j = g_routes(body)
        for r in j['routes']:
            for st in r['legs'][0]['steps']:
                if st['navigationInstruction']['maneuver'] != 'DEPART': st['navigationInstruction']['instructions'] = instr
        await route.fulfill(json=j, headers={'Access-Control-Allow-Origin': '*'})
    await ctx.route('**/routes.googleapis.com/**', google)
    await pg.wait_for_timeout(800)
    await pg.evaluate(f"""(async () => {{ lsSet('gkey', 'AIza-test'); const r = await googleRoute([[{A[0]}, {A[1]}], [{B[0]}, {B[1]}]], {{ mode: 'bike' }}, {{ quiet: true }});
      Nav.set({{ name: 'G', coords: r.coords, osrmSteps: r.osrmSteps, noAsk: true }}); }})()""")
    await pg.wait_for_function("Nav.route && Nav.route.cues[0] && Nav.route.cues[0].streets === true", timeout=10000)
    q = await pg.evaluate("({ txt: Nav.route.cues[0].txt, sp: Nav.route.cues[0].spoken, from: Nav.route.cues[0].from || '' })")
    lat = A[0]
    for _ in range(5): lat += 0.0001; await ctx.set_geolocation({'latitude': lat, 'longitude': A[1], 'accuracy': 5}); await pg.wait_for_timeout(900)
    banner = await pg.evaluate("document.getElementById('nv-txt').innerText")
    return b, log, q, banner

async def main():
    url = serve(8963)
    async with async_playwright() as p:
        b, log, q, banner = await run(p, url, 'Поверните направо')
        check('Google says only «Поверните направо»: the street is added from OSM (text, voice, «с улицы»)', q['txt'] == 'Поверните направо на улицу Жаботинского' and q['sp'] == 'поверните направо на улицу Жаботинского' and q['from'] == 'с улицы Бялик', q)
        check('…and the banner shows it', 'на улицу Жаботинского' in banner and 'с улицы Бялик' in banner, banner)
        check('no JS errors', not log['errors'], log['errors'][:3]); await b.close()
        b, log, q, banner = await run(p, url, 'Поверните направо на ул. Герцль\nВпереди светофор')
        check('Google names the street: its own words kept, nothing added twice', q['txt'] == 'Поверните направо на ул. Герцль', q)
        await b.close()
        b, log, q, banner = await run(p, url, 'Поверните направо\nна улицу Герцль')
        check('the street on Google\'s second line: joined into one instruction', q['txt'] == 'Поверните направо на улицу Герцль', q)
        await b.close()
        b, log, q, banner = await run(p, url, 'פנה ימינה', lang='he')
        check('[he] Google says only «פנה ימינה»: the street is added from OSM', q['txt'] != 'פנה ימינה' and "ז'בוטינסקי" in q['txt'] + banner, (q, banner))
        check('[he] no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
