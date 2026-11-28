# v159: 3D navigation, like Google Maps and Waze — checked with the real MapLibre 5.24.0 (WebGL). During navigation «3D» tilts
# the map (pitch 60°), the camera rides behind the arrow and turns with the direction of travel, the ridden part of the route
# turns grey (by the pixels), «+» / «−» zoom the 3D camera; v161: no internet → 3D on the offline maps (tests/nav3doff.py); v160: the fingers move and turn the 3D map, following stops and comes
# back by «моё место» or 15 s after the last touch; remembered: after a reload the navigation comes back in 3D; no
# internet → 2D with a message, back online → 3D again; «2D» → the normal map; navigation ended → 3D off and the button opens
# the 3D view again; ru / he / en. Run: python3 tests/nav3d.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from v3rtl import ensure, body
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': 'bg', 'type': 'background', 'paint': {'background-color': '#203040'}}]})
BG = [0x20, 0x30, 0x40]
LAT0, LON0 = 32.10, 34.88
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
NORTH = 13 * 0.0002 * KY                                              # ~290 m north, then 2.6 km east
ROUTE = [[LAT0 + i * 0.0002, LON0, 20] for i in range(14)] + [[LAT0 + 13 * 0.0002, LON0 + j * 0.00024, 20] for j in range(1, 110)]
def hav(a, b):
    la1, la2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    return 2 * 6371008.8 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2))
STATE = """(() => { const m = N3.map; if (!m) return { on: false, n3: !document.getElementById('n3').hidden, body: document.body.classList.contains('n3'), btn: document.getElementById('t-3d').textContent, s: S.nav3d };
  const c = m.getCenter(), ll = Smooth.ll || [GPS.fix.lat, GPS.fix.lon], mk = N3.mk && N3.mk.getLngLat();
  return { on: true, ready: N3.ready, n3: !document.getElementById('n3').hidden, body: document.body.classList.contains('n3'), btn: document.getElementById('t-3d').textContent, s: S.nav3d,
    pitch: m.getPitch(), brg: m.getBearing(), zoom: m.getZoom(), zOff: N3.zOff, c: [c.lat, c.lng], ll, mk: mk && [mk.lat, mk.lng], src: !!(m.getSource('n3-rt') && N3.route === Nav.route), panes: getComputedStyle(document.querySelector('#map .leaflet-tile-pane')).visibility }; })()"""
# colour of the route line at d metres along it (the arrow hidden while reading)
PIX = """async (ds) => {
  const m = N3.map; N3.mk.getElement().style.visibility = 'hidden';
  await new Promise(r => setTimeout(r, 300));
  const gl = m.painter.context.gl, cv = m.getCanvas(), dpr = cv.width / cv.clientWidth, r = Nav.route;
  const at = d => { const i = Math.max(1, Math.min(r.cum.length - 1, lowerBound(r.cum, d))), A = r.coords[i - 1], B = r.coords[i], k = Math.max(0, Math.min(1, (d - r.cum[i - 1]) / Math.max(r.cum[i] - r.cum[i - 1], 1e-9))); return [A[0] + (B[0] - A[0]) * k, A[1] + (B[1] - A[1]) * k]; };
  const out = await new Promise(res => { m.once('render', () => res(ds.map(d => { const q = at(Nav.progress + d), sp = m.project([q[1], q[0]]), b = new Uint8Array(4);
    gl.readPixels(Math.round(sp.x * dpr), Math.round(cv.height - sp.y * dpr), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); return [...b].slice(0, 3); }))); m.triggerRepaint(); });
  N3.mk.getElement().style.visibility = ''; return out;
}"""
def h2(c): c = c.lstrip('#'); return [int(c[i:i + 2], 16) for i in (0, 2, 4)]
def near(a, b, t=60): return sum((x - y) ** 2 for x, y in zip(a, b)) < t * t
async def drag(pg, pts, button='left'):   # like a finger: frames pass between the moves (the camera used to cut the gesture off)
    await pg.mouse.move(*pts[0]); await pg.mouse.down(button=button); await pg.wait_for_timeout(150)
    for x, y in pts[1:]: await pg.mouse.move(x, y, steps=6); await pg.wait_for_timeout(120)
    await pg.mouse.up(button=button)
async def ready(pg):   # the test style has no tiles to set off a second frame — MapLibre's «load» waits for one
    await pg.wait_for_function("N3.map && (N3.ready || (N3.map.triggerRepaint(), false))", timeout=90000)
def along(d): return (LAT0 + d / KY, LON0) if d <= NORTH else (LAT0 + NORTH / KY, LON0 + (d - NORTH) / KX)
async def ride(ctx, pg, d0, d1, step=5, ms=1000):   # along the route at a bike's pace: 5 m a second
    for d in range(d0, d1 + 1, step):
        la, lo = along(d); await ctx.set_geolocation({'latitude': la + 0.00001, 'longitude': lo + 0.00001, 'accuracy': 5}); await pg.wait_for_timeout(ms)

async def main():
    ensure()
    url = serve(9101); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = (body('maplibre', 'dist/maplibre-gl.css').decode(), 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0 + 0.00001, LON0 + 0.00001))
        await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0")
        await pg.wait_for_timeout(1500)
        lbl = await pg.evaluate("document.getElementById('t-3d').getAttribute('aria-label')")
        check('1.1 no navigation: «3D» is the 3D view as before', '3D-вид' in lbl, lbl)
        await pg.evaluate(f"Nav.set({{name: 'Север', coords: {json.dumps(ROUTE)}, noAsk: true}})"); await pg.wait_for_timeout(800)
        lbl = await pg.evaluate("document.getElementById('t-3d').getAttribute('aria-label')")
        check('1.2 navigating: «3D» is 3D navigation', 'Навигация в 3D' in lbl, lbl)
        await pg.click('#t-3d'); await ready(pg); await pg.wait_for_timeout(600)
        st = await pg.evaluate(STATE)
        check('2.1 tap «3D»: the tilted map is shown, the button says «2D», remembered', st['on'] and st['n3'] and st['body'] and st['btn'] == '2D' and st['s'] is True, st)
        check('2.2 the camera is tilted like a navigator (60°), the 2D map underneath is not painted', abs(st['pitch'] - 60) < 1 and st['panes'] == 'hidden', st)
        check('2.3 the route is on the 3D map', st['src'], st)
        # ride north along the route
        await ride(ctx, pg, 0, 200)
        st = await pg.evaluate(STATE)
        check('3.1 the camera follows the rider and the arrow is on the rider', hav(st['c'], st['ll']) < 25 and st['mk'] and hav(st['mk'], st['ll']) < 3, {'cam_m': round(hav(st['c'], st['ll'])), 'mk': st['mk'], 'll': st['ll']})
        check('3.2 the camera looks the way of travel (north)', abs(((st['brg'] + 540) % 360) - 180) < 15, round(st['brg'], 1))
        prog = await pg.evaluate("Nav.progress")
        R = h2(await pg.evaluate("css('--route')"))
        px = await pg.evaluate(PIX, [-60, -30, 40, 90])
        check('3.3 the ridden part is grey, the way ahead in the route colour', prog > 100 and all(near(c, [0x9a, 0xa0, 0xa6]) for c in px[:2]) and all(near(c, R) for c in px[2:]), {'progress': round(prog), 'px': px, 'route': R})
        # the turn east: the camera turns with it
        await ride(ctx, pg, 205, 420); await pg.wait_for_timeout(1500)
        st = await pg.evaluate(STATE)
        check('3.4 after the turn east the camera looks east', abs(((st['brg'] - 90 + 540) % 360) - 180) < 15 and hav(st['c'], st['ll']) < 25, round(st['brg'], 1))
        z0 = st['zoom']; await pg.click('#z-in'); await pg.wait_for_timeout(2500)
        st = await pg.evaluate(STATE)
        check('4.1 «+» zooms the 3D camera in', st['zOff'] == 1 and st['zoom'] > z0 + .5, [round(z0, 2), round(st['zoom'], 2), st['zOff']])
        await pg.click('#z-out'); await pg.click('#z-out'); await pg.wait_for_timeout(300)
        check('4.2 «−» zooms out', await pg.evaluate("N3.zOff") == -1)
        # v160: the fingers move and turn the 3D map, as in 2D
        await pg.click('#z-out'); await pg.wait_for_timeout(1500)   # back to zoom offset 0
        st0 = await pg.evaluate(STATE)
        await drag(pg, [(200, 560), (150, 450), (110, 320)]); await pg.wait_for_timeout(600)
        st = await pg.evaluate(STATE); fol = await pg.evaluate("GPS.follow")
        check('10.1 a drag moves the 3D map, following the arrow stops (as in 2D)', not fol and hav(st['c'], st['ll']) > 40, {'cam_m': round(hav(st['c'], st['ll'])), 'follow': fol})
        c1 = st['c']; await ride(ctx, pg, 425, 440); st = await pg.evaluate(STATE)
        check('10.2 new GPS fixes do not pull the map back while you look around', hav(st['c'], c1) < 3 and st['mk'] and hav(st['mk'], st['ll']) < 3, {'moved_m': round(hav(st['c'], c1), 1)})
        b0 = st['brg']; await drag(pg, [(200, 500), (260, 500), (320, 500)], 'right'); await pg.wait_for_timeout(500)
        b1 = (await pg.evaluate(STATE))['brg']
        check('10.3 the map turns by hand (two fingers / right mouse button)', abs(((b1 - b0 + 540) % 360) - 180) > 10, [round(b0, 1), round(b1, 1)])
        await pg.evaluate("document.getElementById('z-me').click()"); await pg.wait_for_timeout(1800)
        st = await pg.evaluate(STATE); fol = await pg.evaluate("GPS.follow")
        check('10.4 «моё место»: the camera glides back behind the arrow, tilted, looking the way of travel', fol and hav(st['c'], st['ll']) < 25 and abs(st['pitch'] - 60) < 1 and abs(((st['brg'] - 90 + 540) % 360) - 180) < 15, {'cam_m': round(hav(st['c'], st['ll'])), 'pitch': st['pitch'], 'brg': round(st['brg'], 1)})
        await drag(pg, [(200, 560), (160, 450), (120, 330)]); await pg.wait_for_timeout(300)
        await ride(ctx, pg, 445, 530)   # 18 s riding, no touch
        st = await pg.evaluate(STATE); fol = await pg.evaluate("GPS.follow")
        check('10.5 15 s after the last touch the camera comes back by itself (the 2D rule)', fol and hav(st['c'], st['ll']) < 25, {'cam_m': round(hav(st['c'], st['ll'])), 'follow': fol})
        # reload in the middle of navigation: navigation comes back, in 3D by itself
        await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; (() => { const b = document.getElementById('rs-cont'); if (b && !document.getElementById('ask-resume').hidden) b.click(); })()")
        await ready(pg); await pg.wait_for_timeout(500)
        st = await pg.evaluate(STATE)
        check('5.1 after a reload: navigation in 3D again by itself', st['on'] and st['btn'] == '2D' and await pg.evaluate("!!Nav.route"), st)
        # v161: no internet → 3D goes on, on the offline maps (tests/nav3doff.py checks them); back online → still 3D
        await pg.evaluate("window.__lastToasts = ''"); await ctx.set_offline(True); await pg.evaluate("window.dispatchEvent(new Event('offline'))")
        await pg.wait_for_function("N3.map && N3.kind === 'off'", timeout=20000); await ready(pg)
        st = await pg.evaluate(STATE); t = await pg.evaluate("window.__lastToasts")
        check('6.1 no internet: 3D goes on, on the offline maps, with a message', st['on'] and st['btn'] == '2D' and 'офлайн-картах' in t, [st, t])
        await ctx.set_offline(False); await pg.evaluate("window.dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1500)
        st = await pg.evaluate(STATE)
        check('6.2 back online: still 3D', st['on'], st)
        # «2D»
        await pg.click('#t-3d'); await pg.wait_for_timeout(600)
        st = await pg.evaluate(STATE)
        check('7.1 «2D»: the normal map, the 2D map painted again, remembered', not st['on'] and not st['n3'] and st['btn'] == '3D' and st['s'] is False and await pg.evaluate("getComputedStyle(document.querySelector('#map .leaflet-tile-pane')).visibility") == 'visible', st)
        await pg.wait_for_timeout(1500)
        check('7.2 stays 2D (not switched on again by itself)', not (await pg.evaluate(STATE))['on'])
        # 3D again, then navigation ends
        await pg.click('#t-3d'); await ready(pg)
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(500)
        st = await pg.evaluate(STATE); lbl = await pg.evaluate("document.getElementById('t-3d').getAttribute('aria-label')")
        check('8.1 navigation ended: 3D off, the button is the 3D view again', not st['on'] and not st['n3'] and '3D-вид' in lbl and st['s'] is True, [st, lbl])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, word in (('en', 'navigation'), ('he', 'ניווט')):
            b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, m, geo=(LAT0 + 0.00001, LON0 + 0.00001))
            await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0"); await pg.wait_for_timeout(1200)
            await pg.evaluate(f"Nav.set({{name: 'N', coords: {json.dumps(ROUTE)}, noAsk: true}})"); await pg.wait_for_timeout(600)
            lbl = await pg.evaluate("document.getElementById('t-3d').getAttribute('aria-label')")
            await pg.evaluate("window.__lastToasts = ''"); await pg.click('#t-3d'); await ready(pg); await pg.wait_for_timeout(300)
            t = await pg.evaluate("document.getElementById('toast').textContent")
            check(f'9 {lang}: the button and the message translated', word in lbl.lower() and t and not any('а' <= ch <= 'я' for ch in (lbl + t).lower()), [lbl, t])
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
