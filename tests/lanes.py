# v155: lanes at a turn in car mode, like Google Maps. The road you come by has its lanes in OpenStreetMap (turn:lanes): before
# a right turn the banner shows them left to right, the ones leading right bright, the rest dim — a one-way road
# (turn:lanes), a two-way road driven its own way (turn:lanes:forward) and against it (turn:lanes:backward); a left turn
# lights the left lanes; no lane data, a single lane or every lane leading your way: no row; on a bike: no row; Hebrew: the
# same order (lanes are left to right on the road). Speed limits: a limit for each direction (maxspeed:forward / :backward)
# and «50 km/h» are read.
# Like Google Maps: the arrows curve the way the lane goes, and inside a lane of two ways (straight and right) the way you go is
# lit, the other dim. Like Waze: going straight on through a junction where some lanes only turn, the lanes show too (within
# 600 m). The voice says the lane with the turn: «…, держитесь двух правых полос».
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
        # ---- inside a lane of two ways, the way you go lit (Google Maps style)
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=A)
        await pg.wait_for_timeout(600)
        h = await pg.evaluate("""(() => { const L = laneSet({ ln: { t: 'left|through|through;right|right', ow: 'yes' } }, true, 90); const d = document.createElement('div'); d.innerHTML = laneRow(L);
          return [...d.querySelectorAll('i')].map(i => ({ ok: i.className, on: i.querySelectorAll('path.on').length, off: i.querySelectorAll('path.off').length })); })()""")
        check('a lane «straight + right» before a right turn: the right arrow lit, the straight one dim; the other lanes dim', h == [{'ok': 'no', 'on': 0, 'off': 1}, {'ok': 'no', 'on': 0, 'off': 1}, {'ok': 'ok', 'on': 1, 'off': 1}, {'ok': 'ok', 'on': 1, 'off': 0}], h)
        await b.close()
        # ---- straight on through a junction where some lanes only turn (Waze)
        N = (32.104, 34.88)
        m = Mocks(); m.overpass = lambda u: {'elements': [way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|through|through|right'}, A, C), way(4, {'highway': 'primary', 'oneway': 'yes'}, C, N), EAST, WEST]}
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=A)
        await pg.wait_for_timeout(800)
        straight = [[A[0] + (N[0] - A[0]) * t / 60, A[1], None] for t in range(61)]
        await pg.evaluate(f"setMode('car', true); Nav.set({{ name: 'S', coords: {json.dumps(straight)}, noAsk: true, opts: {{ mode: 'car' }} }})")
        await pg.wait_for_function("Nav.route && Nav.route.lanePts !== undefined", timeout=10000)
        lat = A[0]
        for _ in range(8): lat += 0.0002; await ctx.set_geolocation({'latitude': lat, 'longitude': A[1], 'accuracy': 5}); await pg.wait_for_timeout(900)
        r = await pg.evaluate(ROW)
        check('straight on through a junction with turn-only lanes: the lanes show, the straight ones lit', r['shown'] and r['lanes'] == ['no', 'ok', 'ok', 'no'], (r, await pg.evaluate("JSON.stringify(Nav.route.lanePts)")))
        check('no JS errors (straight on)', not log['errors'], log['errors'][:3]); await b.close()
        # ---- the voice says the lane
        m = Mocks(); m.overpass = lambda u: {'elements': [way(1, {'highway': 'primary', 'oneway': 'yes', 'turn:lanes': 'left|through|through;right|right'}, A, C), EAST, WEST]}
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=A)
        await pg.wait_for_timeout(800)
        await pg.evaluate("S.voice = true; window.__said = []; say = (t) => { window.__said.push(t); }; 0")
        await pg.evaluate(f"setMode('car', true); Nav.set({{ name: 'T', coords: {json.dumps(route(B))}, noAsk: true, opts: {{ mode: 'car' }} }})")
        await pg.wait_for_function("Nav.route.cues[0].streets === true", timeout=10000)
        lat = A[0]
        for _ in range(5): lat += 0.0002; await ctx.set_geolocation({'latitude': lat, 'longitude': A[1], 'accuracy': 5}); await pg.wait_for_timeout(900)
        said = await pg.evaluate("window.__said.join(' | ')")
        check('the voice with the turn: «…, держитесь двух правых полос»', 'держитесь двух правых полос' in said, said[-200:])
        await b.close()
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
