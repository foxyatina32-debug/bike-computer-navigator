# Temporary: why the saved offline map stays blank in WebKit (the v172 check gave 0 of 15 tiles). Prints what happens to each tile.
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPw9vYGAAHbAQe+ZeiyAAAAAElFTkSuQmCC'
async def main():
    url = serve(9198)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        print('env', await pg.evaluate("({ canCache, sec: isSecureContext, store: !!tileCache, ua: navigator.userAgent.slice(0, 40) })"))
        await pg.evaluate("setBase('ihm_mtb_he'); map.setView([32.09, 34.88], 13, { animate: false })"); await pg.wait_for_timeout(1500)
        tiles = await pg.evaluate("[...document.querySelectorAll('img.leaflet-tile')].map(i => i.src).filter(s => s.startsWith('https://israelhiking'))")
        print('first load tiles', len(tiles), tiles[:2])
        r = await pg.evaluate("""async ([urls, png]) => { const c = await caches.open('velo-tiles-v1'); const b = Uint8Array.from(atob(png), x => x.charCodeAt(0));
          for (const u of urls) await c.put(u, new Response(b, { headers: { 'Content-Type': 'image/png' } }));
          const m = await c.match(urls[0]); const k = await c.keys(); return { keys: k.length, hit: !!m, type: m && m.type, size: m ? (await m.blob()).size : -1 }; }""", [tiles, PNG])
        print('stored', r)
        # one blob URL into an <img> by hand
        r = await pg.evaluate("""async u => { const c = await caches.open('velo-tiles-v1'); const m = await c.match(u); const bl = await m.blob(); const src = URL.createObjectURL(bl);
          return await new Promise(res => { const i = new Image(); i.onload = () => res({ ok: true, w: i.naturalWidth, t: bl.type }); i.onerror = e => res({ ok: false, t: bl.type }); i.src = src; setTimeout(() => res({ timeout: true }), 3000); }); }""", tiles[0])
        print('blob img by hand', r)
        await ctx.route('https://israelhiking.osm.org.il/**', lambda r: r.abort())
        for delay in (False, True):
            if delay: await ctx.add_init_script("{ const o = caches.open.bind(caches); caches.open = n => new Promise(r => setTimeout(() => r(o(n)), 1500)); window.__delayOk = caches.open !== o; }")
            await pg.reload(); await pg.wait_for_function('window.__appReady === true'); await pg.evaluate("setBase('ihm_mtb_he'); map.setView([32.09, 34.88], 13, { animate: false })")
            await pg.wait_for_timeout(3500)
            r = await pg.evaluate("""async (urls) => { const t = [...document.querySelectorAll('img.leaflet-tile')]; const c = await caches.open('velo-tiles-v1');
              const k = (await c.keys()).length, srcs = t.slice(0, 3).map(i => ({ src: i.src.slice(0, 70), complete: i.complete, w: i.naturalWidth, cls: i.className }));
              const inCache = []; for (const i of t.slice(0, 3)) inCache.push(!!(await c.match(i.src)));
              const sameUrl = t.filter(i => urls.includes(i.src)).length;
              return { delayOk: window.__delayOk, store: !!tileCache, keys: k, n: t.length, blob: t.filter(i => i.src.startsWith('blob:')).length, blobOk: t.filter(i => i.src.startsWith('blob:') && i.complete && i.naturalWidth > 0).length, sameUrl, srcs, inCache }; }""", tiles)
            print('reload' + (' (slow store)' if delay else ''), json.dumps(r, ensure_ascii=False))
        print('errors', log['errors'][:5], [c for c in log['console'] if 'tile' in c[1].lower() or 'cache' in c[1].lower()][:5])
        # GPS in this engine: what watchPosition gets after set_geolocation, and what a refused permission does
        await pg.evaluate("window.__fx = []; navigator.geolocation.watchPosition(p => window.__fx.push([p.timestamp, Date.now(), p.coords.latitude, p.coords.accuracy]), e => window.__fx.push(['err', e.code]), { enableHighAccuracy: true, maximumAge: 0 })")
        lat = 32.09
        for _ in range(5): lat += 0.00005; await ctx.set_geolocation({'latitude': lat, 'longitude': 34.88, 'accuracy': 5}); await pg.wait_for_timeout(1000)
        print('watch fixes', await pg.evaluate("window.__fx"))
        print('app GPS', await pg.evaluate("({ fix: GPS.fix && [GPS.fix.lat, GPS.fix.t, Date.now()], st: Ride.status })"))
        await ctx.clear_permissions()
        print('refused', await pg.evaluate("new Promise(r => { navigator.geolocation.getCurrentPosition(p => r(['pos', p.coords.latitude]), e => r(['err', e.code, e.message]), { timeout: 4000, maximumAge: 0 }); setTimeout(() => r('no answer 5 s'), 5000); })"))
        try: await ctx.grant_permissions(['clipboard-write']); print('clipboard-write ok')
        except Exception as e: print('clipboard-write', str(e)[:80])
        await b.close()
if __name__ == '__main__': asyncio.run(main())
