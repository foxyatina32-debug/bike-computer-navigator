# v205 «Крупный план манёвра»: in the last metres before a turn (bike: 60 m / ~6 s, car: 120 m / ~8 s) the auto-zoom goes one
# more level closer (up to 19) and the camera glides from the rider to the middle between the rider and the junction, so the
# street to turn into is on the screen; after the manoeuvre it glides back behind the rider. Not before the finish, not with
# «Автомасштаб» off. 3D navigation: the same framing, and the camera less tilted near the junction (60° → 36°), then back.
# Run: python3 tests/v205.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from v3rtl import ensure, body
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
FIX = "((lat, lon, spd, t) => onFix({coords: {latitude: lat, longitude: lon, accuracy: 5, altitude: 30, altitudeAccuracy: 5, speed: spd, heading: null}, timestamp: t}))(%s, %s, %s, %s)"
LAT0, LON0, MLAT, MLON = 32.08, 34.88, 110540, 94300
TURN = 400   # m north, then east
ROUTE = f"Nav.set({{ name: 'Тест', noAsk: true, coords: [[{LAT0}, {LON0}], [{LAT0 + 200 / MLAT}, {LON0}], [{LAT0 + TURN / MLAT}, {LON0}], [{LAT0 + TURN / MLAT}, {LON0 + 300 / MLON}], [{LAT0 + TURN / MLAT}, {LON0 + 600 / MLON}]] }})"
JCT = (LAT0 + TURN / MLAT, LON0)
def hav(a, b):
    la1, la2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    return 2 * 6371008.8 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2))
# the screen: where the rider, the junction and the point between them are, and the visible part of the map
SCR = """(() => { const r = Smooth.ll, q = Nav.nextPt || %s, pad = viewPad(), s = map.getSize();
  const P = ll => { const p = map.latLngToContainerPoint(ll); return [Math.round(p.x), Math.round(p.y)]; };
  return { z: map.getZoom(), w: MvF.w, rider: P(r), jct: P(q), mid: P([(r[0] + q[0]) / 2, (r[1] + q[1]) / 2]), box: [0, pad.top, s.x, s.y - pad.bottom], pt: Nav.nextPt, d: Nav.nextD }; })()""" % json.dumps(list(JCT))
def inside(p, box, m=10): return box[0] + m <= p[0] <= box[2] - m and box[1] + m <= p[1] <= box[3] - m
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])

class Rider:
    def __init__(s, pg): s.pg, s.d = pg, 0.0
    def pos(s):
        if s.d <= TURN: return LAT0 + s.d / MLAT, LON0
        return LAT0 + TURN / MLAT, LON0 + (s.d - TURN) / MLON
    async def ride(s, sec, spd):
        for _ in range(sec):
            s.d += spd; la, lo = s.pos()
            await s.pg.evaluate(FIX % (la, lo, spd, 'Date.now()'))
            await s.pg.wait_for_timeout(1000)
        return await s.pg.evaluate(SCR)

# 3D (the real MapLibre, as tests/nav3d.py)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': 'bg', 'type': 'background', 'paint': {'background-color': '#203040'}}]})
LA3, LO3 = 32.10, 34.88
KY = 110574; NORTH = 13 * 0.0002 * KY
ROUTE3 = [[LA3 + i * 0.0002, LO3, 20] for i in range(14)] + [[LA3 + 13 * 0.0002, LO3 + j * 0.00024, 20] for j in range(1, 110)]
KX = 111320 * math.cos(math.radians(LA3))
def along(d): return (LA3 + d / KY, LO3) if d <= NORTH else (LA3 + NORTH / KY, LO3 + (d - NORTH) / KX)
async def ride3(ctx, pg, d0, d1, step=5, ms=1000):
    for d in range(d0, d1 + 1, step):
        la, lo = along(d); await ctx.set_geolocation({'latitude': la, 'longitude': lo, 'accuracy': 5}); await pg.wait_for_timeout(ms)
CAM = """(() => { const m = N3.map, c = m.getCenter(); return { pitch: m.getPitch(), c: [c.lat, c.lng], ll: Smooth.ll, pt: Nav.nextPt, w: MvF.w, d: Nav.nextD }; })()"""

async def main():
    ensure()
    url = serve(8845); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = (body('maplibre', 'dist/maplibre-gl.css').decode(), 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    async with async_playwright() as p:
        # ---------- 2D ----------
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0))
        await pg.wait_for_timeout(800)
        await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false; setBase('osm'); setOrientation('north', true)")
        await pg.evaluate(FIX % (LAT0, LON0, 0, 'Date.now()'))
        await pg.evaluate(ROUTE); await pg.wait_for_timeout(500)
        await pg.evaluate("setFollow(true); AZ.userAt = 0")
        pts = await pg.evaluate("""(() => { const r = Nav.route, c = r.coords, cum = r.cum, h = (a, b) => hav(a, b);
          return [h(routePtAt(r, 0), c[0]), h(routePtAt(r, cum[2]), c[2]), h(routePtAt(r, (cum[2] + cum[3]) / 2), [c[2][0], (c[2][1] + c[3][1]) / 2]),
            h(routePtAt(r, 1e9), c[c.length - 1]), Math.abs(hav(routePtAt(r, 300), c[0]) - 300)]; })()""")
        check('1.1 routePtAt: the point d metres along the route (vertices, between them, past the end)', all(x < .5 for x in pts), pts)
        r = Rider(pg)
        await r.ride(30, 2.5); s0 = await r.ride(70, 2.5)   # 9 km/h, 250 m along: the turn 150 m ahead
        check('2.1 far from the turn: behind the rider (no framing), zoom 17', s0['w'] == 0 and s0['z'] == 17, s0)
        check('2.2 the junction point is known (Nav.nextPt)', s0['pt'] and hav(s0['pt'], JCT) < 1.5, s0['pt'])
        sa = await r.ride(30, 2.5)   # 325 m: 75 m before the turn — the first step only
        check('2.3 120…60 m before: one step closer (18), not yet the close-up', sa['z'] == 18 and sa['w'] == 0, sa)
        s1 = await r.ride(12, 2.5)   # 355 m: 45 m before the turn
        check('3.1 the last 60 m: the close-up — zoom 19', s1['z'] == 19, s1)
        check('3.2 the camera framed the junction: the point between the rider and it is where the rider was', s1['w'] > .95 and dist(s1['mid'], s0['rider']) < 20, {'mid': s1['mid'], 'rider_before': s0['rider'], 'w': round(s1['w'], 3)})
        check('3.3 the rider and the junction are both on the screen', inside(s1['rider'], s1['box']) and inside(s1['jct'], s1['box']), s1)
        # through the turn and on east
        s2 = await r.ride(25, 2.5)   # 417 m: 17 m past the turn, the finish 583 m on
        check('4.1 after the turn: no junction ahead before the finish (no close-up for the finish)', s2['pt'] is None, s2['pt'])
        check('4.2 the camera glided back behind the rider', s2['w'] == 0 and dist(s2['rider'], s0['rider']) < 20, {'rider': s2['rider'], 'before': s0['rider']})
        check('4.3 the zoom went back (17)', s2['z'] == 17, s2['z'])
        # car thresholds; autozoom off
        car = await pg.evaluate("""(() => { const nd = Nav.nextD, np = Nav.nextPt, out = []; RO.mode = 'car'; GPS.spdEma = 10; Nav.nextPt = [32, 34];
          for (const d of [110, 130]) { Nav.nextD = d; out.push(AZ.target().close); } GPS.spdEma = 20; Nav.nextD = 150; out.push(AZ.target().close);
          RO.mode = 'bike'; GPS.spdEma = 2.5; Nav.nextD = 50; out.push(AZ.target().close); Nav.nextPt = null; out.push(AZ.target().close);
          Nav.nextD = nd; Nav.nextPt = np; return out; })()""")
        check('5.1 car: the close-up from 120 m (or ~8 s at speed); bike 60 m; never without a junction point', car == [True, False, True, True, False], car)
        off = await pg.evaluate("""(() => { const np = Nav.nextPt, nd = Nav.nextD; Nav.nextPt = [32, 34]; Nav.nextD = 30; GPS.spdEma = 2.5; const a = MvF.on(); S.autozoom = false; const b = MvF.on(); S.autozoom = true;
          Nav.nextPt = np; Nav.nextD = nd; return [a, b]; })()""")
        check('5.2 «Автомасштаб» off: no close-up', off == [True, False], off)
        check('5.3 no JS errors (2D)', not log['errors'], log['errors'][:3])
        await b.close()
        # ---------- 3D ----------
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LA3, LO3))
        await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0"); await pg.wait_for_timeout(1500)
        await pg.evaluate(f"Nav.set({{name: 'Север', coords: {json.dumps(ROUTE3)}, noAsk: true}})"); await pg.wait_for_timeout(800)
        await pg.click('#t-3d')
        await pg.wait_for_function("N3.map && (N3.ready || (N3.map.triggerRepaint(), false))", timeout=90000); await pg.wait_for_timeout(600)
        await ride3(ctx, pg, 0, 200)
        c0 = await pg.evaluate(CAM)
        check('6.1 3D far from the turn: tilted 60°, the camera on the rider', abs(c0['pitch'] - 60) < 1 and c0['w'] == 0 and hav(c0['c'], c0['ll']) < 25, c0)
        await ride3(ctx, pg, 205, 255); await pg.wait_for_timeout(2500)
        c1 = await pg.evaluate(CAM)
        mid = [(c1['ll'][0] + c1['pt'][0]) / 2, (c1['ll'][1] + c1['pt'][1]) / 2] if c1['pt'] else None
        check('6.2 3D near the turn: less tilted (36°) — the junction seen more from above', c1['w'] > .95 and abs(c1['pitch'] - 36) < 2, c1)
        check('6.3 3D: the camera aims between the rider and the junction', mid and hav(c1['c'], mid) < 8, {'cam_to_mid_m': mid and round(hav(c1['c'], mid), 1)})
        await ride3(ctx, pg, 300, 360); await pg.wait_for_timeout(3000)
        c2 = await pg.evaluate(CAM)
        check('6.4 3D after the turn: back to 60° behind the rider', c2['w'] == 0 and abs(c2['pitch'] - 60) < 1 and hav(c2['c'], c2['ll']) < 25, c2)
        check('6.5 no JS errors (3D)', not log['errors'], log['errors'][:3])
        b_ = await pg.evaluate("APP_BUILD"); check('7.1 build 205 or later', int(b_) >= 205, b_)
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
