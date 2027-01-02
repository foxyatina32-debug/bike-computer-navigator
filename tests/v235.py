# v235: 1 — while the 3D navigation is drawn the flat map under it holds no pictures and asks for none (nor does Google's), and comes back however 3D
# ends; 2 — the restart log says 2D or 3D and how much the pictures take; 3 — saved roads: the day is said with the route, the list is seen, an area is
# renewed or removed by hand; 4 — a road download nobody needs any more is not in the journal. Parts: python v235.py flat roads
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Mocks
from v3rtl import ensure, body
from v233 import Net, start, SMALL, ROUTE, A
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info is not None else ''), flush=True)
STYLE = json.dumps({'version': 8, 'sources': {}, 'layers': [{'id': i, 'type': 'background', 'paint': {'background-color': '#203040'}} for i in ('bg', 'poi_r1', 'poi_transit', 'highway-name-minor', 'road_one_way_arrow', 'building-3d')]})
TILES = "document.querySelectorAll('#map .leaflet-tile-pane img.leaflet-tile').length"
isTile = lambda u: '2dtiles' in u or 'mtbTiles' in u or 'tile/v1/viewport' in u
MOVE = """async n => { for (let i = 0; i < n; i++) { __i += .3; const g = Nav.route.coords, k = Math.floor(__i), f = __i - k, c = [g[k][0] + (g[k + 1][0] - g[k][0]) * f, g[k][1]];
  onFix({ coords: { latitude: c[0], longitude: c[1], accuracy: 5, altitude: 30, altitudeAccuracy: 5, speed: 6, heading: null }, timestamp: Date.now() });
  map.panBy([0, -250 * (window.__k = (window.__k || 0) + 1)], { animate: false }); await new Promise(r => setTimeout(r, 200)); if (GPS.follow) map.setView(c, map.getZoom(), { animate: false }); await new Promise(r => setTimeout(r, 200)); } }"""   # the flat map is moved too: each time to a new place — it must ask for nothing while 3D is on

async def flat(p):
    ensure(); m = Mocks()
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (body('maplibre', 'dist/maplibre-gl.js').decode(), 'application/javascript')
    m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = (body('maplibre', 'dist/maplibre-gl.css').decode(), 'text/css')
    m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
    b, ctx, pg, log = await start(p, 9981, m, geo=(32.1, 34.88))
    async def ready(): await pg.wait_for_function("N3.map && (N3.ready || (N3.map.triggerRepaint(), false))", timeout=90000); await pg.wait_for_timeout(300)
    async def asked(n=8):   # tiles and Google's credits asked for while riding
        await pg.wait_for_timeout(1200); k = len(m.calls); await pg.evaluate(MOVE, n); await pg.wait_for_timeout(1000); return sum(map(isTile, m.calls[k:]))
    await pg.evaluate("""() => { hasWebGL = () => true; sync3DBtn.gl = true; S.autorec = false; S.nav3d = false; lsSet('gkey', 'k'); navigator.geolocation.clearWatch(GPS.watch); setBase('google_sat'); tileLayers.ihm_ov_mtb.addTo(map); trafficSet(true);
      window.__i = 0; Nav.set({ name: 'т', coords: Array.from({ length: 400 }, (_, i) => [32.1 + i * .0002, 34.88, 20]), noAsk: true }); setFollow(true); showTab('rec'); }""")
    await pg.evaluate(MOVE, 2); await pg.wait_for_timeout(1500)
    n = await pg.evaluate(TILES); k = await asked(); t = await pg.evaluate("Life.more()")
    check('1.1 the flat map: pictures are there and new ones are asked for', n > 10 and k > 0, (n, k))
    check('2.1 the restart log: 2D and how much the pictures take', 'навигация 2D' in t and ' МБ)' in t and 'картинок ' in t, t)
    await pg.click('#t-3d'); await ready(); n = await pg.evaluate(TILES); k = await asked(16); t = await pg.evaluate("Life.more()")
    check('1.2 in 3D: no picture is held under it and none is asked for', n == 0 and k == 0 and await pg.evaluate(TILES) == 0, (n, k))
    check('2.2 the restart log: 3D', 'навигация 3D' in t and '2D' not in t, t)
    r = await pg.evaluate("(() => { const m = N3.map, s = m.getStyle().layers.map(l => l.id); return [m.getPixelRatio(), m.getCanvas().width / m.getCanvas().clientWidth, s, m._maxTileCacheSize, (() => { Object.defineProperty(window, 'devicePixelRatio', { value: 3, configurable: true }); const q = N3_LIGHT.ratio(); delete window.devicePixelRatio; return q; })()]; })()")
    check('1.13 the 3D map is light: sharpness not above 2, no signs of shops; street names, one-way arrows and houses stay', r[0] <= 2 and r[1] <= 2.01 and not [x for x in r[2] if x.startswith('poi')] and all(x in r[2] for x in ('highway-name-minor', 'road_one_way_arrow', 'building-3d', 'n3-rt')) and r[3] in (10, None) and r[4] == 2, r)
    k = len(m.calls); await pg.evaluate("Traffic.layer.redraw(); tileLayers.google_sat.refresh(true).then(() => 1)"); await pg.wait_for_timeout(1200)
    check('1.3 …nor by the traffic renewed every 3 minutes, nor by a new Google session', not [u for u in m.calls[k:] if isTile(u)], [u[:80] for u in m.calls[k:] if isTile(u)][:3])
    check('1.4 the layers stay chosen', await pg.evaluate("map.hasLayer(tileLayers.google_sat) && map.hasLayer(tileLayers.ihm_ov_mtb) && map.hasLayer(Traffic.layer) && Traffic.on && baseKey === 'google_sat'"))
    r = await pg.evaluate("""async () => { const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:0;top:0;width:200px;height:200px'; document.body.appendChild(d); const q = L.map(d, { zoomControl: false }).setView([32.1, 34.88], 13), l = new CachedTileLayer('https://israelhiking.osm.org.il/Hebrew/mtbTiles/{z}/{x}/{y}.png').addTo(q);
      await new Promise(r => setTimeout(r, 800)); const n = d.querySelectorAll('img.leaflet-tile').length; q.remove(); d.remove(); return n; }""")
    check('1.5 a small map of a card still draws itself', r > 0, r)
    IN = "(() => { const c = map.getContainer().getBoundingClientRect(); return [...document.querySelectorAll('#map .leaflet-tile-pane img.leaflet-tile')].filter(i => { const q = i.getBoundingClientRect(); return i.complete && q.right > c.left && q.left < c.right && q.bottom > c.top && q.top < c.bottom; }).length; })()"
    async def back(name):   # the flat map is whole again, in the place where the rider is now
        await pg.wait_for_timeout(1500); n = await pg.evaluate(IN); see = await pg.evaluate("(() => { const q = map.latLngToContainerPoint([GPS.fix.lat, GPS.fix.lon]), s = map.getSize(); return [Math.round(q.x), Math.round(q.y), q.x > 0 && q.y > 0 && q.x < s.x && q.y < s.y, map.getZoom(), GPS.follow]; })()")
        check(name, n > 10 and see[2] and not await pg.evaluate("Flat.off"), (n, see))
    await pg.click('#t-3d'); await back('1.6 «2D»: the pictures are back at the rider'); k = await asked(); check('1.7 …and go on being asked for', k > 0, k)
    await pg.click('#t-3d'); await ready(); await pg.evaluate("N3.map.fire('webglcontextlost')"); await back('1.8 the 3D map fell over: the flat one is back')
    await pg.evaluate("N3.failAt = 0; n3Start(true)"); await ready(); await pg.evaluate("Nav.stop()"); await back('1.9 navigation ended: the flat map is back')
    # another map chosen while 3D was on
    await pg.evaluate("Nav.set({ name: 'т', coords: Array.from({ length: 400 }, (_, i) => [32.1 + i * .0002, 34.88, 20]), noAsk: true }); 0"); await ready()
    await pg.evaluate("setBase('ihm_mtb_he')"); await pg.wait_for_timeout(700); n = await pg.evaluate(TILES); await pg.evaluate("S.nav3d = false; n3Stop(); setFollow(true)"); await pg.evaluate(MOVE, 1); await back('1.10 another map chosen during 3D: that one is drawn afterwards')
    check('1.11 …and was not drawn under 3D', n == 0 and await pg.evaluate("baseKey === 'ihm_mtb_he' && map.hasLayer(tileLayers.ihm_mtb_he) && !map.hasLayer(tileLayers.google_sat)"), n)
    check('1.12 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

REG = "async days => { await DB.put('regions', { id: 'r1', data: compactOverpass(" + SMALL.decode() + ") }); await DB.put('regionsMeta', { id: 'r1', name: 'Дом <b>', bbox: [32, 34.8, 32.046, 34.846], created: Date.now() - days * 864e5, nodes: 1, ways: 1, bytes: 1, v: GRAPH_V }); Graphs.mem.clear(); return regDate(Date.now() - days * 864e5); }"
LIST = "async () => { showTab('profile'); document.querySelectorAll('.grp').forEach(d => d.open = true); await renderRegions(); const v = s => { const e = document.querySelector(s); return !!e && e.offsetHeight > 0; }; return { box: v('#rg-box'), items: document.querySelectorAll('#rg-list .item').length, upd: v('#rg-list [data-upd]'), del: v('#rg-list [data-del]'), dl: v('#rg-go') || v('#prep-go'), t: document.querySelector('#rg-box').textContent }; }"
async def roads(p):
    m = Net(); b, ctx, pg, log = await start(p, 9982, m)
    r = await pg.evaluate(LIST); check('3.1 nothing saved: nothing is shown', not r['box'] and not r['dl'], r['box'])
    await pg.evaluate("showTab('rec')"); d = await pg.evaluate(REG, 400); r = await pg.evaluate(ROUTE)
    check('3.2 the route on roads saved long ago: the day is said', r.get('spare') and 'сохранены на телефоне' in r['warn'] and d in r['warn'] and d in r['eng'] and 'встроенным движком' in r['warn'], (d, r))
    x = await pg.evaluate("""async () => { const r = await routeVia(""" + A + """, { mode: 'bike', bike: 'xc', engine: 'auto', terrain: 'mixed' }, { quiet: true }), q = { eng: engClean(engFlags(r)) }; const gpx = gpxOf ? '' : ''; return [engWarn(q), engWarn({ eng: engParse(engText(r)) }), engClean({ odate: '<b>' }), engClean({ odate: '2025-99-99' }), engWarn(genGot(r))]; }""".replace("const gpx = gpxOf ? '' : ''; ", ''))
    check('3.3 …kept with the route: saved, in a file and a link, in the search; a wrong day is thrown away', all(d in x[i] for i in (0, 1, 4)) and x[2] is None and x[3] is None, x)
    await pg.evaluate(REG, 3); r = await pg.evaluate(ROUTE); check('3.4 saved lately: only in the name of the engine', 'сохранены' not in r['warn'] and 'от ' in r['eng'], r)
    d = await pg.evaluate(REG, 400); r = await pg.evaluate(LIST); check('3.5 Settings → «Хранилище»: the area, its day, «Обновить» and «×»; the old downloading stays hidden', r['box'] and r['items'] == 1 and r['upd'] and r['del'] and not r['dl'] and d in r['t'] and 'лучше обновить' in r['t'] and 'Дом <b>' in r['t'], r)
    n = m.asked; m.status = 500; await pg.click('#rg-list [data-upd]'); await pg.wait_for_function("!regionBusy && /не обновились/.test(document.querySelector('#rg-upd').textContent)", timeout=60000)
    r = await pg.evaluate("async () => [(await DB.get('regionsMeta', 'r1')).created < Date.now() - 300 * 864e5, !!(await DB.get('regions', 'r1')), document.querySelector('#rg-upd').textContent]"); check('3.6 the server refused: the saved roads stay, it is said', m.asked > n and r[0] and r[1] and 'Прежние остались' in r[2], r)
    m.status = 200; n = m.asked; await pg.click('#rg-list [data-upd]'); await pg.wait_for_function("!regionBusy && /обновлены/.test(document.querySelector('#rg-upd').textContent)", timeout=60000); await pg.wait_for_timeout(300)
    r = await pg.evaluate("async () => { const x = await DB.all('regionsMeta'); return [x.length, x[0].name, Date.now() - x[0].created < 60000, document.querySelector('#rg-list').textContent]; }"); check('3.7 «Обновить»: the same area, fresh, asked for once', m.asked == n + 1 and r[0] == 1 and r[1] == 'Дом <b>' and r[2] and 'лучше обновить' not in r[3], (m.asked - n, r))
    await pg.evaluate("showTab('rec')"); r = await pg.evaluate(ROUTE); check('3.8 …and the route no longer warns of old roads', 'сохранены' not in r['warn'], r)
    await pg.evaluate(LIST); await ctx.set_offline(True); await pg.click('#rg-list [data-upd]'); t = await pg.evaluate("document.querySelector('#rg-upd').textContent"); await ctx.set_offline(False); check('3.9 no internet: it is said', 'Нет интернета' in t, t)
    await pg.click('#rg-list [data-del]'); n = await pg.evaluate("DB.all('regionsMeta').then(x => x.length)"); await pg.click('#rg-list [data-del]'); await pg.wait_for_timeout(600)
    r = await pg.evaluate("async () => [(await DB.all('regionsMeta')).length, (await DB.all('regions')).length, document.querySelector('#rg-box').hidden, Off.roads().length]"); check('3.10 «×» asks once more, then the area is gone', n == 1 and r == [0, 0, True, 0], (n, r))
    # 4: a download stopped by the app itself
    r = await pg.evaluate("async () => { ErrLog.clear(); const real = overpass; overpass = (q, a, b, sig) => new Promise((_, no) => sig.addEventListener('abort', () => no(cancelErr()))); const c = new AbortController(); setTimeout(() => c.abort(), 300); let e = ''; try { await builtinRoute(" + A + ", 'xc', 'mixed', { sig: c.signal, quiet: true }); } catch (x) { e = x.code; } await new Promise(r => setTimeout(r, 200)); overpass = real; return [e, ErrLog.list().length, lsGet('roadStop', null), lsGet('roadDl', null), Life.more()]; }")
    check('4.1 a download not needed any more: nothing in the journal, no pause, seen in the restart log', r[0] == 'CANCELLED' and r[1] == 0 and r[2] is None and r[3] is None and 'не понадобилась' in r[4], r)
    check('4.2 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

PARTS = {'flat': flat, 'roads': roads}
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or PARTS: await PARTS[k](p)
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
