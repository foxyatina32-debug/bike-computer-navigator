# v172 (third audit + the browser buttons): the saved offline map opens with the tile store slow to open and no network
# for tiles (it opened blank); bicycle=private is closed to the built-in router; the pre-ride card says «not found in the
# map data»; the backup file holds no proxy address (its access key) and no last position, and says what it holds; SOS
# calls an old fix «last known position» with its age beside the coordinates; no automatic update during a ride on a stop;
# the finish dialog says a short ride is not made a route; a second tab cannot start a ride while one records; Space starts
# a ride only on the map, a dialog takes the focus; «Открыть в Chrome» / «Открыть в Safari» lead to the right browser
# (x-safari-https on iPhone), say «already» there and copy the address where it cannot open. Run: python3 tests/v172.py
import asyncio, sys, os, json, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima', 'index.html'), encoding='utf-8').read()
PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPw9vYGAAHbAQe+ZeiyAAAAAElFTkSuQmCC'
STUB = """window.__shared = null; navigator.canShare = () => true; navigator.share = async d => { window.__shared = await d.files[0].text(); window.__fname = d.files[0].name; }; 0"""
UA = {
    'iphone_safari': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1',
    'iphone_chrome': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1',
    'android_chrome': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'mac_safari': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15',
    'windows': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
}
async def main():
    url = serve(9172)
    async with async_playwright() as p:
        # ---- 1. the offline map: the store opens late, the tile servers do not answer → the saved tiles are shown
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate("setBase('ihm_mtb_he'); map.setView([32.09, 34.88], 13, { animate: false })"); await pg.wait_for_timeout(1500)
        tiles = await pg.evaluate("[...document.querySelectorAll('img.leaflet-tile')].map(i => i.src).filter(s => s.startsWith('https://israelhiking'))")
        await pg.evaluate("async ([urls, png]) => { const c = await caches.open('velo-tiles-v1'); const b = Uint8Array.from(atob(png), x => x.charCodeAt(0)); for (const u of urls) await c.put(u, new Response(b, { headers: { 'Content-Type': 'image/png' } })); }", [tiles, PNG])
        await ctx.add_init_script("{ const o = caches.open.bind(caches); caches.open = n => new Promise(r => setTimeout(() => r(o(n)), 1500)); }")
        await ctx.route('https://israelhiking.osm.org.il/**', lambda r: r.abort())
        await pg.reload(); await pg.wait_for_function('window.__appReady === true'); await pg.evaluate("setFollow(false); setBase('ihm_mtb_he'); map.setView([32.09, 34.88], 13, { animate: false })")
        await pg.wait_for_timeout(3500)
        r = await pg.evaluate("(() => { const t = [...document.querySelectorAll('img.leaflet-tile')]; return { n: t.length, blob: t.filter(i => i.src.startsWith('blob:') && i.complete && i.naturalWidth > 0).length }; })()")
        if r['blob'] < len(tiles) * 0.8:   # what each tile got, and whether it is in the store
            r['why'] = await pg.evaluate("(async () => { const c = tileCache, t = [...document.querySelectorAll('img.leaflet-tile')].slice(0, 3), o = { store: !!c, keys: c ? (await c.keys()).length : -1, k0: c && (await c.keys()).map(x => x.url)[0], ms: Math.round(performance.now()), z: map.getZoom(), sw: !!navigator.serviceWorker && !!navigator.serviceWorker.controller, t: t.map(i => [i.src.slice(0, 70), i.complete, i.naturalWidth]) }; return o; })()"); r['log'] = log['errors'][:3]
        check('1. offline map: the store slow to open, no tile server → the saved tiles are shown (not blank)', len(tiles) >= 4 and r['blob'] >= len(tiles) * 0.8, [len(tiles), r])
        await b.close()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        # ---- 2. bicycle=private
        r = await pg.evaluate("[wayCost({ highway: 'residential', bicycle: 'private' }, 'xc', 'mixed'), wayCost({ highway: 'residential' }, 'xc', 'mixed') != null, wayCost({ highway: 'service', access: 'private', bicycle: 'yes' }, 'xc', 'mixed') != null]")
        check('2. the built-in router: bicycle=private closed; a plain street and access=private + bicycle=yes open', r == [None, True, True], r)
        # ---- 3. the pre-ride card wording
        check('3. the pre-ride card: «по данным карты … не найдено», not «на маршруте нет»', 'По данным карты лестниц, бродов и крутых спусков на маршруте не найдено' in SRC and "PR3('Лестниц, бродов и крутых спусков на маршруте нет'" not in SRC)
        # ---- 4. the backup file
        await pg.evaluate("lsSet('worker', 'https://my.example.workers.dev/k/SECRETKEY123'); lsSet('lastFix', { lat: 32.1, lon: 34.9, t: Date.now() }); lsSet('home', { ll: [32.1, 34.9], name: 'Дом' })")
        await pg.evaluate(STUB); await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(300)
        await pg.click('#bk-exp'); await pg.wait_for_timeout(600)
        d = json.loads(await pg.evaluate("window.__shared"))
        note = await pg.evaluate("document.getElementById('bk-exp').closest('details').textContent")
        check('4. the backup file: no proxy address (its key) and no last position; it says what it holds', 'SECRETKEY123' not in json.dumps(d) and 'worker' not in d['ls'] and 'lastFix' not in d['ls'] and 'home' in d['ls'] and 'адрес вашего прокси в файл не попадают' in note, list(d['ls'])[:12])
        # ---- 5. SOS with an old fix
        await pg.evaluate("GPS.fix = Object.assign({}, GPS.fix, { lat: 32.09, lon: 34.88, acc: 8, t: Date.now() - 45 * 60000 }); GPS.good = null; SOS.open()"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("[document.getElementById('sos-lbl').textContent, document.getElementById('sos-ll').textContent]")
        check('5. SOS: a 45-minute-old fix is «Последняя известная позиция · 45 мин назад» right above the coordinates', 'Последняя известная позиция' in r[0] and '45 мин назад' in r[0] and r[1].startswith('32.09'), r)
        await pg.evaluate("GPS.fix.t = Date.now(); SOS.render()"); r = await pg.evaluate("document.getElementById('sos-lbl').textContent")
        check('5b. a fresh fix: «Мои координаты» again', r == 'Мои координаты', r); await pg.evaluate("SOS.close()")
        # ---- 6. no update on a stop during a ride
        r = await pg.evaluate("(() => { Upd.pending = true; Upd.build = '999'; Upd.mv = 0; Ride.status = 'paused'; Ride.autoPaused = true; applyUpdate(); const held = Upd.pending; Ride.status = 'idle'; Ride.autoPaused = false; Upd.pending = false; return held; })()")
        check('6. a ride on a stop (auto-paused, not moving for long): the update waits', r is True)
        # ---- 7. the finish dialog
        await pg.evaluate("Ride.start(); Ride.dist = 222; renderRecUI()"); await pg.wait_for_timeout(200)
        await pg.evaluate("document.getElementById('c-stop').click()"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("[document.querySelector('#st-save span').textContent, document.getElementById('ask-stop').contains(document.activeElement)]")
        check('7. the finish dialog, 222 m: «в Мои маршруты — поездки от 500 м» (not a promise it does not keep)', 'от 500 м' in r[0], r[0])
        check('9b. the finish dialog takes the focus', r[1], r)
        await pg.evaluate("document.getElementById('ask-stop').hidden = true; Ride.dist = 1200; document.getElementById('c-stop').click()"); await pg.wait_for_timeout(200)
        r = await pg.evaluate("document.querySelector('#st-save span').textContent")
        check('7b. 1.2 km: «В Историю и в «Мои маршруты»»', r == 'В Историю и в «Мои маршруты»', r)
        await pg.evaluate("document.getElementById('ask-stop').hidden = true"); await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(500)
        # ---- 8. two tabs
        pg2 = await ctx.new_page(); await pg2.goto(url + '?lang=ru'); await pg2.wait_for_function('window.__appReady === true'); await pg2.wait_for_timeout(800)
        await pg.evaluate("Ride.start()"); await pg.wait_for_timeout(5600)
        await pg2.evaluate("window.__lastToasts = ''; Ride.start()"); await pg2.wait_for_timeout(300)
        r = await pg2.evaluate("[Ride.status, window.__lastToasts]")
        check('8. a second tab cannot start a ride while the first records', r[0] == 'idle' and 'другой вкладке' in r[1], r)
        await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(500); await pg2.close()
        # ---- 9. Space
        await pg.evaluate("showTab('routes')"); await pg.wait_for_timeout(300); await pg.evaluate("document.activeElement && document.activeElement.blur()")
        await pg.keyboard.press('Space'); await pg.wait_for_timeout(300)
        a = await pg.evaluate("Ride.status")
        await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(300); await pg.keyboard.press('Space'); await pg.wait_for_timeout(300)
        z = await pg.evaluate("Ride.status")
        check('9. Space under the «Маршруты» panel does not start a ride; on the map it does', a == 'idle' and z == 'rec', [a, z])
        await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(400)
        # ---- 10. the browser buttons
        r = await pg.evaluate("ua => ({ c: Object.fromEntries(Object.entries(ua).map(([k, v]) => [k, chromeTarget(v, 0)])), s: Object.fromEntries(Object.entries(ua).map(([k, v]) => [k, safariTarget(v, 0, false)])), sa: safariTarget(ua.iphone_safari, 0, true) })", UA)
        check('10. Safari: in Safari\'s own tab «already»; from Chrome on iPhone → x-safari-https:// (opens Safari itself)', r['s']['iphone_safari'].get('already') and r['s']['iphone_chrome'].get('url') == 'x-safari-https://foxyatina32-debug.github.io/bike-computer-navigator/dima/', r['s'])
        check('10b. Safari from the app on the home screen (iPhone): x-safari-https:// too (a plain link stayed inside the app)', r['sa'].get('url', '').startswith('x-safari-https://'), r['sa'])
        check('10c. Safari on Android / Windows: there is none (said, the address copied); on a Mac in Safari «already»', r['s']['android_chrome'].get('none') and r['s']['windows'].get('none') and r['s']['mac_safari'].get('already'), r['s'])
        check('10d. Chrome: iPhone Safari → googlechromes://; already in Chrome → «already»', r['c']['iphone_safari'].get('url', '').startswith('googlechromes://') and r['c']['iphone_chrome'].get('already') and r['c']['android_chrome'].get('already'), r['c'])
        h = await pg.evaluate("[document.getElementById('open-chrome').getAttribute('href'), document.getElementById('open-safari').getAttribute('href'), document.getElementById('open-safari').hasAttribute('target')]")
        check('10e. the buttons are real links to the browsers from the start (a tap opens another app on iPhone)', h[0].startswith('googlechromes://') and (h[1].startswith('x-safari-https://') or h[1].startswith('https://')), h)
        if os.environ.get('VELO_BROWSER') != 'webkit': await ctx.grant_permissions(['clipboard-read', 'clipboard-write'])   # WebKit has no such permission (it allows the copy on a tap)
        await pg.evaluate("showTab('profile'); window.__lastToasts = ''; document.getElementById('open-safari').click()"); await pg.wait_for_timeout(500)
        t = await pg.evaluate("window.__lastToasts")
        check('10f. «Открыть в Safari» in this (iPhone Safari) browser: «Вы уже в Safari»', 'Вы уже в Safari' in t, t[-80:])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # v187: the app is Russian only — the English / Hebrew translation checks are gone
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
