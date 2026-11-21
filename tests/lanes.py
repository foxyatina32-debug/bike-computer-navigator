# v155: lanes at a turn in car mode, like Google Maps. The road you come by has its lanes in OpenStreetMap (turn:lanes): before
# a right turn the banner shows them left to right, the ones leading right bright, the rest dim — a one-way road
# (turn:lanes), a two-way road driven its own way (turn:lanes:forward) and against it (turn:lanes:backward); a left turn
# lights the left lanes; no lane data, a single lane or every lane leading your way: no row; on a bike: no row; Hebrew: the
# same order (lanes are left to right on the road). Speed limits: a limit for each direction (maxspeed:forward / :backward)
# and «50 km/h» are read.
# Run: python3 tests/lanes.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
A, C, B, W = (32.09, 34.88), (32.096, 34.88), (32.096, 34.888), (32.096, 34.872)   # north to the corner, then right (B) or left (W)
def route(to): return [[A[0] + (C[0] - A[0]) * t / 30, A[1], None] for t in range(31)] + [[C[0], C[1] + (to[1] - C[1]) * t / 30, None] for t in range(1, 31)]
def way(i, tags, a, b): return {'type': 'way', 'id': i, 'tags': tags, 'geometry': [{'lat': a[0] - (b[0] - a[0]) * .1, 'lon': a[1] - (b[1] - a[1]) * .1}, {'lat': b[0] + (b[0] - a[0]) * .1, 'lon': b[1] + (b[1] - a[1]) * .1}]}
EAST = way(2, {'highway': 'primary', 'name': 'הרצל'}, C, B); WEST = way(3, {'highway': 'primary', 'name': 'ביאליק'}, C, W)
ROW = "(() => { const el = document.getElementById('nv-lanes'), nb = document.getElementById('navb').getBoundingClientRect(), under = ['t-mic', 't-ret', 't-compass'].map(i => document.getElementById(i)).filter(e => e && !e.hidden && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').every(e => e.getBoundingClientRect().top >= nb.bottom - 1); return { shown: !el.hidden && getComputedStyle(el).display !== 'none', lanes: [...el.querySelectorAll('i')].map(i => i.classList.contains('ok') ? 'ok' : 'no'), dir: getComputedStyle(el).direction, under }; })()"

async def run(p, url, inc, to=B, mode='car', lang='ru'):
    m = Mocks(); m.overpass = lambda u: {'elements': [inc, EAST, WEST]}
    b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', m, geo=A)
    await pg.wait_for_timeout(800)
    await pg.evaluate(f"setMode({json.dumps(mode)}, true); Nav.set({{ name: 'T', coords: {json.dumps(route(to))}, noAsk: true }})")
    await pg.wait_for_function("Nav.route.cues[0].streets === true", timeout=10000)
    lat = A[0]
    for _ in range(4): lat += 0.0002; await ctx.set_geolocation({'latitude': lat, 'longitude': A[1], 'accuracy': 5}); await pg.wait_for_timeout(900)
    r = await pg.evaluate(ROW); r['cue'] = await pg.evaluate("JSON.stringify(Nav.route.cues[0].lanes || null)")
    return b, pg, log, r

async def main():
    url = serve(8965)
    async with async_playwright() as p:
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|through|through;right|right'}, A, C))
        check('one-way road, right turn: 4 lanes left to right, the two leading right bright', r['shown'] and r['lanes'] == ['no', 'no', 'ok', 'ok'] and r['dir'] == 'ltr', r)
        check('…the map\'s buttons (🎤, «Кольцом», compass) stay below the taller banner', r['under'], r)
        await pg.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), '.cache', 'lanes.png'), clip={'x': 0, 'y': 0, 'width': 390, 'height': 260})
        check('no JS errors', not log['errors'], log['errors'][:3]); await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|left;through|through|right'}, A, C), to=W)
        check('left turn: the lanes leading left bright', r['shown'] and r['lanes'] == ['ok', 'ok', 'no', 'no'], r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'secondary', 'turn:lanes:forward': 'left|through|right', 'turn:lanes:backward': 'left|right'}, A, C))
        check('two-way road driven its own way: turn:lanes:forward', r['shown'] and r['lanes'] == ['no', 'no', 'ok'], r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'secondary', 'turn:lanes:forward': 'left|right', 'turn:lanes:backward': 'left|through|through;right'}, C, A))
        check('…driven against its direction: turn:lanes:backward', r['shown'] and r['lanes'] == ['no', 'no', 'ok'], r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes'}, A, C))
        check('no lane data: no row', not r['shown'] and r['cue'] == 'null', r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'right|right'}, A, C))
        check('every lane leads your way: no row (nothing to choose)', not r['shown'], r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|through|through;right|right'}, A, C), mode='bike')
        check('on a bike: no lane row', not r['shown'], r)
        await b.close()
        b, pg, log, r = await run(p, url, way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|through|through;right|right'}, A, C), lang='he')
        check('[he] the same order (left to right on the road)', r['shown'] and r['lanes'] == ['no', 'no', 'ok', 'ok'] and r['dir'] == 'ltr', r)
        check('[he] no JS errors', not log['errors'], log['errors'][:3]); await b.close()
        # ---- speed limits
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=A)
        await pg.wait_for_timeout(800)
        st = await pg.evaluate("""(() => { const r = [maxspeedKmh('50 km/h'), maxspeedKmh('70'), maxspeedKmh('40 mph'), maxspeedKmh('IL:urban'), maxspeedKmh('none')];
          const c = { busy: false, segs: [[32.09, 34.88, 32.1, 34.88, 60, 40]] }; Spd.cells.set(Math.floor(32.095 / SPD_CELL) + ':' + Math.floor(34.88 / SPD_CELL), c);
          const n = spdLimitAt({ lat: 32.095, lon: 34.88, acc: 5, hdg: 0, spd: 10 }), s = spdLimitAt({ lat: 32.095, lon: 34.88, acc: 5, hdg: 180, spd: 10 });
          return { parse: r, north: n, south: s }; })()""")
        check('speed limits: «50 km/h» read; a limit for each direction (north 60, south 40)', st['parse'] == [50, 70, 64, 50, None] and st['north'] == 60 and st['south'] == 40, st)
        check('no JS errors (speed limits)', not log['errors'], log['errors'][:3]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
