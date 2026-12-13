# v203: 3D navigation can be flat — a button beside «2D» lays the map flat (seen from above, 0°): it still turns with the road
# and follows the rider, and on the vector map every street name stays upright whichever way the road goes (Google's map is
# pictures with the names drawn in: they turn upside down heading south). Tap again → tilted (60°) as before; the choice is
# remembered, also after a reload. Checked with the real MapLibre 5.24.0 (WebGL). Run: python3 tests/v203.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from v3rtl import ensure, body
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': 'bg', 'type': 'background', 'paint': {'background-color': '#203040'}}]})
LAT0, LON0 = 32.10, 34.88
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
SOUTH = 13 * 0.0002 * KY                                              # ~290 m south, then 2.6 km east
ROUTE = [[LAT0 - i * 0.0002, LON0, 20] for i in range(14)] + [[LAT0 - 13 * 0.0002, LON0 + j * 0.00024, 20] for j in range(1, 110)]
def hav(a, b):
    la1, la2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    return 2 * 6371008.8 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2))
ST = """(() => { const m = N3.map, b = document.getElementById('t-tilt'), vis = !b.hidden && getComputedStyle(b).display !== 'none' && b.getBoundingClientRect().width > 0;
  if (!m) return { on: false, btn: vis, flat: !!S.nav3dFlat };
  const c = m.getCenter(), ll = Smooth.ll || [GPS.fix.lat, GPS.fix.lon];
  return { on: true, btn: vis, cls: b.classList.contains('flat'), aria: b.getAttribute('aria-label'), flat: !!S.nav3dFlat, pitch: Math.round(m.getPitch() * 10) / 10, brg: m.getBearing(), zoom: m.getZoom(), c: [c.lat, c.lng], ll,
    r: b.getBoundingClientRect().right, vw: innerWidth }; })()"""
def along(d): return (LAT0 - d / KY, LON0) if d <= SOUTH else (LAT0 - SOUTH / KY, LON0 + (d - SOUTH) / KX)
async def ride(ctx, pg, d0, d1, step=5, ms=700):
    for d in range(d0, d1 + 1, step):
        la, lo = along(d); await ctx.set_geolocation({'latitude': la + 0.00001, 'longitude': lo + 0.00001, 'accuracy': 5}); await pg.wait_for_timeout(ms)
async def ready(pg): await pg.wait_for_function("N3.map && (N3.ready || (N3.map.triggerRepaint(), false))", timeout=90000)
async def main():
    ensure()
    url = serve(9203); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = (body('maplibre', 'dist/maplibre-gl.css').decode(), 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    async with async_playwright() as p:
        for vp in ((390, 844), (375, 667)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vp, geo=(LAT0 + 0.00001, LON0 + 0.00001))
            await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0"); await pg.wait_for_timeout(1200)
            st = await pg.evaluate(ST)
            check(f'1. [{vp[0]}px] no 3D navigation: no flat / tilt button', not st['btn'], st)
            await pg.evaluate(f"Nav.set({{name: 'Юг', coords: {json.dumps(ROUTE)}, noAsk: true}})"); await pg.wait_for_timeout(800)
            await pg.click('#t-3d'); await ready(pg); await pg.wait_for_timeout(800)
            st = await pg.evaluate(ST)
            check(f'2. [{vp[0]}px] 3D navigation: tilted (60°) as before, the button «плоская карта» beside «2D», on the screen', st['on'] and abs(st['pitch'] - 60) < 1 and st['btn'] and not st['cls'] and 'Плоская' in st['aria'] and st['r'] <= st['vw'], st)
            z60 = st['zoom']
            await pg.click('#t-tilt'); await pg.wait_for_timeout(2500)
            st = await pg.evaluate(ST)
            toasts = await pg.evaluate("window.__lastToasts || ''")
            check(f'3. [{vp[0]}px] tap: the map lies flat (0°), the camera a little higher, remembered; the button now offers «наклонить»', st['on'] and st['pitch'] < 1 and st['flat'] and st['cls'] and 'Наклонить' in st['aria'] and st['zoom'] < z60 - .5, [st, round(z60, 2)])
            check(f'3b. [{vp[0]}px] a message says what it is for (the street names upright)', 'названия улиц всегда ровные' in toasts, toasts[-160:])
            if vp[0] == 390:
                await ride(ctx, pg, 0, 150)
                st = await pg.evaluate(ST)
                check('4. flat: the camera follows the rider and turns with the road — heading south, the map turned 180°', st['pitch'] < 1 and hav(st['c'], st['ll']) < 40 and abs(abs(((st['brg'] + 540) % 360) - 180) - 180) < 20, {'brg': round(st['brg'], 1), 'cam_m': round(hav(st['c'], st['ll'])), 'pitch': st['pitch']})
                await ride(ctx, pg, 300, 480); await pg.wait_for_timeout(1500)
                st = await pg.evaluate(ST)
                check('5. flat: the turn east — the map turns with it', st['pitch'] < 1 and abs(((st['brg'] + 540) % 360) - 180 - 90) < 20, round(st['brg'], 1))
                await pg.reload(); await pg.wait_for_function("window.__appReady === true", timeout=20000)
                await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0")
                await pg.evaluate(f"Nav.set({{name: 'Юг', coords: {json.dumps(ROUTE)}, noAsk: true}})")
                await ready(pg); await pg.wait_for_timeout(1500)
                st = await pg.evaluate(ST)
                check('6. after a reload: navigation comes back in 3D, flat as chosen', st['on'] and st['pitch'] < 1 and st['cls'], st)
            await pg.click('#t-tilt'); await pg.wait_for_timeout(2500)
            st = await pg.evaluate(ST)
            check(f'7. [{vp[0]}px] tap again: tilted (60°) again, remembered', st['on'] and abs(st['pitch'] - 60) < 1 and not st['flat'] and not st['cls'], st)
            await pg.click('#t-3d'); await pg.wait_for_timeout(800)
            st = await pg.evaluate(ST)
            check(f'8. [{vp[0]}px] «2D»: the normal map, the button gone', not st['on'] and not st['btn'], st)
            check(f'no JS errors ({vp[0]}px)', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
