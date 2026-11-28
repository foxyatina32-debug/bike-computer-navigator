# v161: 3D navigation on the offline maps (stage 2) — checked with the real MapLibre 5.24.0, by the pixels. The areas downloaded
# for offline use are tiles in the phone's tile store (here: green tiles under the IHM MTB addresses, as the offline download
# keeps them): with no internet the 3D map is drawn from them (velotile://), with the MTB-trail layer when it is on; an MBTiles
# file chosen as the map (here: blue tiles) is drawn from the file (velomb://); no offline map where the rider is → said once,
# the route still shown; 3D started with no internet goes on the offline maps at once; back online for 30 s → the full map again;
# the service worker keeps MapLibre for the first offline 3D; ru / he / en. Run: python3 tests/nav3doff.py
import asyncio, sys, os, json, math, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from v3rtl import ensure, body
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': 'bg', 'type': 'background', 'paint': {'background-color': '#203040'}}]})
LAT0, LON0 = 32.10, 34.88
ROUTE = [[LAT0 + i * 0.0002, LON0, 20] for i in range(60)]
GREEN, BLUE, OVC = [0, 200, 0], [0, 0, 220], [255, 0, 255]
# tiles «downloaded» for offline use: a solid colour under the exact addresses the offline download keeps them by
PUT = """async ([key, over, rgb, z0, z1]) => {
  const Ly = (over ? OVERS : BASES)[key], c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  if (over) { g.fillStyle = `rgb(${rgb})`; g.fillRect(0, 120, 256, 16); } else { g.fillStyle = `rgb(${rgb})`; g.fillRect(0, 0, 256, 256); }
  const blob = await new Promise(r => c.toBlob(r, 'image/png')); let n = 0;
  for (let z = z0; z <= z1; z++) { const ll = [32.106, 34.88], r = 3, cx = lon2x(ll[1], z), cy = lat2y(ll[0], z);
    for (let x = cx - r; x <= cx + r; x++) for (let y = cy - r; y <= cy + r; y++) { await tileCache.put(n3TileUrl(Ly, z, x, y), new Response(blob, { headers: { 'Content-Type': 'image/png' } })); n++; } }
  return n;
}"""
# the colour 40 m to the side of the route, 60 m ahead of the rider (the arrow hidden)
SIDE = """async () => {
  const m = N3.map; N3.mk.getElement().style.visibility = 'hidden'; await new Promise(r => setTimeout(r, 500));
  const gl = m.painter.context.gl, cv = m.getCanvas(), dpr = cv.width / cv.clientWidth, ll = Smooth.ll || [GPS.fix.lat, GPS.fix.lon];
  const q = [ll[0] + 0.00055, ll[1] + 40 / (111320 * Math.cos(ll[0] * Math.PI / 180))];
  for (let k = 0; k < 20; k++) {
    await new Promise(r => setTimeout(r, 300));
    const px = await new Promise(res => { m.once('render', () => { const sp = m.project([q[1], q[0]]), b = new Uint8Array(4);
      gl.readPixels(Math.round(sp.x * dpr), Math.round(cv.height - sp.y * dpr), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, b); res([...b]); }); m.triggerRepaint(); });
    if (px[3] === 255 && m.areTilesLoaded()) { N3.mk.getElement().style.visibility = ''; return px.slice(0, 3); }
  }
  N3.mk.getElement().style.visibility = ''; return null;
}"""
def near(a, b, t=60): return a is not None and sum((x - y) ** 2 for x, y in zip(a, b)) < t * t
async def ready(pg):   # the test style has no tiles to set off a second frame — MapLibre's «load» waits for one
    await pg.wait_for_function("N3.map && (N3.ready || (N3.map.triggerRepaint(), false))", timeout=90000)
async def offline(ctx, pg, on):
    await ctx.set_offline(on); await pg.evaluate(f"window.dispatchEvent(new Event('{'offline' if on else 'online'}'))")
async def start(p, url, m, lang='ru', ml=True):
    b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, m, geo=(LAT0 + 0.00001, LON0 + 0.00001))
    await pg.evaluate("hasWebGL = () => true; sync3DBtn.gl = true; 0"); await pg.wait_for_timeout(1500)
    if ml: await pg.evaluate("loadMaplibre()")   # on the phone the service worker has it (here the test browser offline has nothing)
    await pg.wait_for_function("!!tileCache", timeout=10000)
    await pg.evaluate(f"Nav.set({{name: 'Север', coords: {json.dumps(ROUTE)}, noAsk: true}})"); await pg.wait_for_timeout(800)
    return b, ctx, pg, log

async def main():
    ensure()
    sw = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima', 'sw.js')).read()
    check('0 the service worker keeps MapLibre on the phone (the first 3D without the internet)', 'maplibre-gl@5.24.0/dist/maplibre-gl.js' in sw and 'maplibre-gl@5.24.0/dist/maplibre-gl.css' in sw)
    url = serve(9131); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = (body('maplibre', 'dist/maplibre-gl.css').decode(), 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    async with async_playwright() as p:
        # ---- online first: the full (vector) map; then the internet goes
        b, ctx, pg, log = await start(p, url, m)
        n = await pg.evaluate(PUT, ['ihm_mtb_he', False, GREEN, 12, 16])
        await pg.click('#t-3d'); await ready(pg)
        check('1.1 with the internet: the full map', await pg.evaluate("N3.kind") == 'vec')
        await pg.evaluate("window.__lastToasts = ''"); await offline(ctx, pg, True)
        await pg.wait_for_function("N3.map && N3.kind === 'off'", timeout=20000); await ready(pg)
        st = await pg.evaluate("({ src: N3.map.getStyle().sources.base, btn: document.getElementById('t-3d').textContent, base: N3.base, t: window.__lastToasts })")
        check('1.2 no internet: 3D goes on, made of the offline map (Israel Hiking MTB), with a message', 'velotile://b/ihm_mtb_he/' in st['src']['tiles'][0] and st['btn'] == '2D' and 'офлайн-картах' in st['t'], st)
        px = await pg.evaluate(SIDE)
        check('1.3 the downloaded tiles are drawn in 3D (by the pixels)', near(px, GREEN), {'px': px, 'tiles': n})
        await pg.evaluate("window.__lastToasts = ''"); await pg.wait_for_timeout(1500)
        check('1.4 the offline map is there: no «no offline map» message', 'Офлайн-карты этого места нет' not in await pg.evaluate("window.__lastToasts"))
        # back online: the full map again after 30 s
        await offline(ctx, pg, False); await pg.wait_for_timeout(3000)
        check('2.1 back online: still the offline map for a while (no flicker on a weak signal)', await pg.evaluate("N3.kind") == 'off')
        await pg.wait_for_function("N3.map && N3.kind === 'vec'", timeout=60000); await ready(pg)
        check('2.2 online for 30 s: the full map again', await pg.evaluate("N3.kind") == 'vec')
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- started with no internet; the MTB-trail layer on; then a place with no offline map
        b, ctx, pg, log = await start(p, url, m)
        await pg.evaluate(PUT, ['ihm_mtb_he', False, GREEN, 12, 16]); await pg.evaluate(PUT, ['ihm_ov_mtb', True, OVC, 12, 16])
        await pg.evaluate("tileLayers.ihm_ov_mtb.addTo(map)")
        await offline(ctx, pg, True); await pg.evaluate("window.__lastToasts = ''")
        await pg.click('#t-3d'); await ready(pg)
        st = await pg.evaluate("({ kind: N3.kind, srcs: Object.keys(N3.map.getStyle().sources), t: window.__lastToasts })")
        check('3.1 3D tapped with no internet: on the offline maps at once, the MTB-trail layer with it', st['kind'] == 'off' and 'base' in st['srcs'] and 'ov-ihm_ov_mtb' in st['srcs'] and 'офлайн-картах' in st['t'], st)
        px = await pg.evaluate(SIDE)
        check('3.2 drawn from the phone with no internet', near(px, GREEN) or near(px, OVC), px)
        await pg.evaluate("(async () => { for (const k of await tileCache.keys()) await tileCache.delete(k); window.__lastToasts = ''; N3.hereT = null; N3.told = ''; })()")
        await pg.wait_for_timeout(2500)
        t = await pg.evaluate("window.__lastToasts"); st = await pg.evaluate("({ on: !!N3.map, rt: !!(N3.map && N3.map.getSource('n3-rt')) })")
        check('3.3 no offline map where the rider is: said once, the route still in 3D', 'Офлайн-карты этого места нет' in t and st['on'] and st['rt'], [t, st])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- MapLibre never loaded and no internet: said plainly, navigation in 2D
        b, ctx, pg, log = await start(p, url, m, ml=False)
        await pg.evaluate("loadMaplibre = () => Promise.reject(new Error('load')); 0")   # what a phone without it in its cache gets
        await offline(ctx, pg, True); await pg.evaluate("window.__lastToasts = ''"); await pg.click('#t-3d'); await pg.wait_for_timeout(3000)
        st = await pg.evaluate("({ on: !!N3.map, t: window.__lastToasts })")
        check('3.4 3D never opened before and no internet: a clear message, navigation in 2D', not st['on'] and 'один раз откроется с интернетом' in st['t'], st)
        await b.close()
        # ---- an MBTiles file chosen as the map
        b, ctx, pg, log = await start(p, url, m)
        await pg.evaluate("""(async () => {
          const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d'); g.fillStyle = 'rgb(0,0,220)'; g.fillRect(0, 0, 256, 256);
          const png = new Uint8Array(await (await new Promise(r => c.toBlob(r, 'image/png'))).arrayBuffer()); let row = null; window.__mbAsk = 0;
          const stmt = { bind: a => { row = a; }, step: () => { __mbAsk++; return row[0] >= 10 && row[0] <= 16; }, get: () => [png], reset: () => { row = null; }, free: () => {} };
          tileLayers['mb:t1'] = { options: { stmt, mime: 'image/png', minNativeZoom: 10, maxNativeZoom: 16 } }; MB.layers['mb:t1'] = { name: 'Моя карта' }; baseKey = 'mb:t1';
        })()""")
        await offline(ctx, pg, True); await pg.click('#t-3d'); await ready(pg)
        st = await pg.evaluate("({ kind: N3.kind, src: N3.map.getStyle().sources.base })")
        check('4.1 an MBTiles map: the offline 3D is made of the file', st['kind'] == 'off' and st['src']['tiles'][0].startswith('velomb://t1/'), st)
        px = await pg.evaluate(SIDE)
        check("4.2 the file's tiles are drawn in 3D (by the pixels)", near(px, BLUE) and await pg.evaluate("__mbAsk") > 0, px)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang in ('en', 'he'):
            b, ctx, pg, log = await start(p, url, m, lang)
            await pg.evaluate("window.__shown = []; new MutationObserver(() => { const x = document.getElementById('toast'); if (!x.hidden) __shown.push(x.textContent); }).observe(document.getElementById('toast'), { childList: true, characterData: true, subtree: true, attributes: true })")
            await offline(ctx, pg, True); await pg.click('#t-3d'); await ready(pg); await pg.wait_for_timeout(2500)
            t = ' | '.join(x for x in await pg.evaluate("[...new Set(__shown)]") if '3D' in x or 'ממד' in x)
            check(f'5 {lang}: the offline 3D message translated', t and not any('а' <= ch <= 'я' for ch in t.lower()), t)
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
