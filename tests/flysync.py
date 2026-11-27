# v158: in the fly-over the lit part of the line ends where the dot is. Checked with the real MapLibre 5.24.0 (WebGL), by the
# pixels along the drawn line: a ride with two pauses (its pieces used to be a MultiLineString — MapLibre restarted line-progress
# at 0 in every piece, the lit part ran far ahead of the dot or behind it) and a long ride north–south without pauses (MapLibre
# measures in Web Mercator, the dot in metres). The straight lines over the pauses stay hidden, flying and not.
# Run: python3 tests/flysync.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from v3rtl import ensure, body
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': 'bg', 'type': 'background', 'paint': {'background-color': '#203040'}}]})
T0 = 1760000000000
def paused():   # east 4 km · pause (moved 1.2 km) · on 4 km · pause · on 3 km
    T, t, brk = [], T0, []
    for i in range(400): T.append([32.10, 34.80 + i * 1e-4, 50, t]); t += 1000
    a = [32.108, 34.844]; t += 600000; brk.append(t)
    for i in range(400): T.append([a[0] + i * 2e-5, a[1] + i * 1e-4, 50, t]); t += 1000
    a = [T[-1][0] + .003, T[-1][1] + .001]; t += 300000; brk.append(t)
    for i in range(300): T.append([a[0] + i * 8e-5, a[1] + i * 5e-5, 50, t]); t += 1000
    return T, brk, t
def north():    # 60 km straight north, no pauses
    T, t = [], T0
    for i in range(1200): T.append([31.75 + i * 4.5e-4, 34.95 + i * 2e-6, 50, t]); t += 2000
    return T, [], t
# the colour of the line every 10 m from 600 m behind the dot to 600 m ahead of it (the dot hidden while measuring)
MEAS = """async (frac) => {
  const s = V3.fx, m = V3.map; fxPause(); for (const l of ['v3-dot', 'v3-dot-halo']) m.setLayoutProperty(l, 'visibility', 'none');   // the line itself under the dot
  s.d = s.P.total * frac; s.zoom = 14.2; m.jumpTo(fxCam(s, s.d, s.zoom, 0)); fxPaint(true);
  await new Promise(r => setTimeout(r, 900));
  const gl = m.painter.context.gl, cv = m.getCanvas(), dpr = cv.width / cv.clientWidth;
  return await new Promise(res => { m.once('render', () => {
    const out = [];
    for (let off = -600; off <= 600; off += 10) {
      const d = s.d + off; if (d < 0 || d > s.P.total) continue;
      const q = s.P.at(d), sp = m.project([q[1], q[0]]), x = Math.round(sp.x * dpr), y = Math.round(cv.height - sp.y * dpr);
      if (x < 2 || y < 2 || x > cv.width - 3 || y > cv.height - 3) continue;
      const b = new Uint8Array(4); gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); out.push([off, b[0], b[1], b[2]]);
    }
    res(out); }); m.triggerRepaint(); });
}"""
# the middle of the straight line over the first pause
GAP = """async () => {
  const m = V3.map, c = V3.coords, i = [...V3.cuts][0], A = c[i - 1], B = c[i], q = [(A[0] + B[0]) / 2, (A[1] + B[1]) / 2], on = c[i - 30];
  m.jumpTo({ center: [q[1], q[0]], zoom: 14, pitch: 0, bearing: 0, padding: { top: 0, bottom: 0, left: 0, right: 0 } });
  const gl = m.painter.context.gl, cv = m.getCanvas(), dpr = cv.width / cv.clientWidth;
  const read = ll => { const sp = m.project([ll[1], ll[0]]), b = new Uint8Array(4); gl.readPixels(Math.round(sp.x * dpr), Math.round(cv.height - sp.y * dpr), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); return [...b]; };
  // read right after a frame is drawn; again until the frame has the map in it (a busy machine: the first one can be empty)
  for (let k = 0; k < 20; k++) {
    await new Promise(r => setTimeout(r, 300));
    const got = await new Promise(res => { m.once('render', () => res({ gap: read(q), line: read(on) })); m.triggerRepaint(); });
    if (got.gap[3] === 255 && got.line[3] === 255) return { gap: got.gap.slice(0, 3), line: got.line.slice(0, 3) };
  }
  return { gap: null, line: null };
}"""
def h2(c): c = c.lstrip('#'); return [int(c[i:i + 2], 16) for i in (0, 2, 4)]
BG = [0x20, 0x30, 0x40]
async def main():
    ensure()
    url = serve(9071); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = ('', 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    async with async_playwright() as p:
        for name, (T, brk, t) in (('ride with two pauses', paused()), ('60 km north, no pauses', north())):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=[['velo:v3style', json.dumps('map')]])
            await pg.evaluate("hasWebGL = () => true; 0")
            await pg.evaluate("DB.put('rides', {id: 'fs', name: 'T', start: " + str(T0) + ", end: " + str(t) + ", type: 'bike', dist: 9000, movingMs: 1300000, max: 8, asc: 0, desc: 0, brk: " + json.dumps(brk) + ", track: " + json.dumps(T) + "}).then(() => openRide('fs'))")
            await pg.wait_for_timeout(800); await pg.click('#rd-fly')
            # the test style has no tiles to set off a second frame — MapLibre's «load» waits for one
            await pg.wait_for_function("V3.map && (V3.map.getLayer('v3-rt') || (V3.map.triggerRepaint(), false))", timeout=90000); await pg.wait_for_timeout(500)
            if brk:
                await pg.wait_for_function("!!V3.fx", timeout=30000); await pg.evaluate("v3StopFly()")   # it starts by itself on opening: the plain 3D view is checked after it stops
                g = await pg.evaluate(GAP); R = h2(await pg.evaluate("css('--route')"))
                check(f'[{name}] 3D view (fly-over stopped): the line in the route colour, the straight line over a pause not drawn', g['gap'] and sum((x - y) ** 2 for x, y in zip(g['gap'], BG)) < 300 and sum((x - y) ** 2 for x, y in zip(g['line'], R)) < 9000, g)
            await pg.evaluate("V3.fx || v3Fly()"); await pg.wait_for_timeout(3000)
            R = h2(await pg.evaluate("css('--route')")); bad = []
            for frac in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
                cls = []
                for off, *c in await pg.evaluate(MEAS, frac):
                    dr = sum((x - y) ** 2 for x, y in zip(c, R)); dw = sum((x - 230) ** 2 for x in c)
                    cls.append((off, 'D' if dr < dw and dr < 9000 else 'W' if dw < 9000 else '.'))
                behind = [k for o, k in cls if o <= -20]; ahead = [k for o, k in cls if o >= 20]
                if not (behind and ahead and all(k == 'D' for k in behind) and all(k == 'W' for k in ahead)): bad.append((frac, ''.join(k for _, k in cls)))
            check(f'[{name}] fly-over: lit right up to the dot, unlit right after it (6 places, ±20 m)', not bad, bad[:2])
            if brk:
                g = await pg.evaluate(GAP)
                check(f'[{name}] fly-over: the straight line over a pause stays hidden', g['gap'] and sum((x - y) ** 2 for x, y in zip(g['gap'], BG)) < 300, g)
            check(f'[{name}] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
