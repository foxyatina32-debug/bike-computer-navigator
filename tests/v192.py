# v192 (fixes from the external audit of 191): a friend's link opens the route it carries, not another saved one with the same
# name and length; the share window has this route's text at once and its main buttons above the text; a ride is kept from its
# first second; a ride restored on a manual pause promises no automatic resume; GPX keeps the marked points; A→B with points on
# the way keeps «нет данных» of the surface; 3D that cannot start says so; «Проверить обновление» waits for the end of a ride;
# a loop is never switched to «the finish» on its own, its button says «🏁 К старту»; a low screen (a phone on its side):
# the navigation banner compact, SOS in the top bar, no map button over the banner.
# Run: python3 tests/v192.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
KX = 111320 * math.cos(LAT0 * math.pi / 180); KY = 110540
def ll(n, e): return [LAT0 + n / KY, LON0 + e / KX]
def line(pts, step=50):
    out = []
    for (n0, e0), (n1, e1) in zip(pts, pts[1:]):
        k = max(1, int(math.hypot(n1 - n0, e1 - e0) / step))
        out += [ll(n0 + (n1 - n0) * i / k, e0 + (e1 - e0) * i / k) + [40] for i in range(k)]
    return out + [ll(*pts[-1]) + [40]]
NORTH = line([(0, 0), (2000, 0), (2000, 1000)])          # 3 km: north, then east
OTHER = line([(0, 0), (0, 2000), (-1000, 2000)])        # 3 km too, from the same start: east, then south
LOOP = line([(0, 0), (1000, 0), (1000, 1000), (0, 1000), (0, 0)])
STRAIGHT = line([(0, 0), (3000, 0)])
VIS = "(k => { const e = document.querySelector(k); return !!(e && e.offsetHeight && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'); })"
async def main():
    url = serve(9192)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ll(0, 0)))
        await pg.wait_for_timeout(800)
        # ---- 1. a friend's link: the same name and length, another line → its own route
        await pg.evaluate(f"DB.put('routes', {{ id: 'old1', name: 'Кольцо', coords: {json.dumps(NORTH)}, dist: cumDist({json.dumps(NORTH)}).pop(), created: Date.now(), src: 'test', wpts: [] }})")
        async def open_link(coords):
            link = await pg.evaluate(f"routeLink('Кольцо', {json.dumps(coords)})")
            await pg.evaluate(f"location.hash = {json.dumps(link[link.index('#'):])}")
            await pg.wait_for_function("NPV.it && NPV.it.link", timeout=15000); await pg.wait_for_timeout(300)
            return await pg.evaluate("({ id: NPV.it.id, n: 0 })")
        r = await open_link(OTHER); n = await pg.evaluate("DB.all('routes').then(a => a.length)")
        check('1. link «Кольцо» 3 km elsewhere: a new route opened, not the saved «Кольцо» 3 km (audit #2)', r['id'] != 'old1' and n == 2, [r, n])
        await pg.evaluate("NPV.it = null; history.replaceState(null, '', location.pathname + location.search)")
        r = await open_link(NORTH); n = await pg.evaluate("DB.all('routes').then(a => a.length)")
        check('1b. link with the same line: the saved route reused, no copy', r['id'] == 'old1' and n == 2, [r, n])
        # ---- 2. the share window: this route's text at once; the main buttons above the text
        await pg.evaluate("window.shareText = () => new Promise(() => {}); 0")   # the full description never ready (no network)
        await pg.evaluate(f"openShare({{ name: 'Первый', coords: {json.dumps(NORTH)} }}); 0"); await pg.wait_for_timeout(300)
        await pg.evaluate("document.getElementById('ask-share').hidden = true")
        await pg.evaluate(f"openShare({{ name: 'Второй', coords: {json.dumps(OTHER)} }}); 0"); await pg.wait_for_timeout(300)
        t = await pg.evaluate("document.getElementById('sh-txt').value")
        link2 = await pg.evaluate(f"routeLink('Второй', {json.dumps(OTHER)})")
        check('2. «Поделиться» the second route: its name and link in the text at once, not the first route\'s (audit #7)', 'Второй' in t and 'Первый' not in t and link2 in t and 'google.com/maps' in t, t[:120])
        o = await pg.evaluate("!!(document.getElementById('sh-send').compareDocumentPosition(document.getElementById('sh-txt')) & Node.DOCUMENT_POSITION_FOLLOWING)")
        check('2b. «📤 Картинка и ссылка» above the description', o)
        await pg.evaluate("document.getElementById('ask-share').hidden = true")
        # ---- 3. GPX keeps the marked points
        g = await pg.evaluate(f"toGpx('Т', {json.dumps(NORTH[:5])}, false, null, null, [{{ ll: [32.1, 34.9], name: 'Вода' }}, {{ ll: [32.11, 34.91] }}])")
        check('3. GPX: the marked points as <wpt> (audit #8)', g.count('<wpt ') == 2 and '<name>Вода</name>' in g and g.index('<wpt') < g.index('<trk>'), g[:300])
        # ---- 4. A→B with points on the way: «нет данных» kept when the legs are added up
        m = await pg.evaluate(f"abJoin([{{ coords: {json.dumps(NORTH[:3])}, ascent: 1, mix: [100, 200, 300, 400] }}, {{ coords: {json.dumps(NORTH[2:5])}, ascent: 1, mix: [10, 20, 30] }}]).mix")
        check('4. A→B legs added up: surface without NaN, «нет данных» kept (audit #11)', m == [110, 220, 330, 400], m)
        # ---- 5. 3D that cannot start
        await pg.evaluate("window.reallyOffline = async () => false; window.hasWebGL = () => true; window.loadMaplibre = async () => {}; window.v3Build = async () => { throw new Error('webgl'); }; 0")
        await pg.evaluate(f"open3D({json.dumps(NORTH)})"); await pg.wait_for_timeout(500)
        t = await pg.evaluate("document.getElementById('v3-load').textContent")
        check('5. 3D failing to start: said, not «Загружаю 3D…» for ever (audit #16)', 'Не удалось' in t, t)
        await pg.evaluate("close3D()")
        # ---- 6. «Проверить обновление» during a ride waits
        await ctx.route('**/version.json*', lambda r: r.fulfill(json={'build': '999'}))
        await pg.evaluate(f"Nav.set({{ name: 'Т', coords: {json.dumps(STRAIGHT)}, noAsk: true, noPre: true }}); window.__alive = 1; 0")
        await pg.evaluate("manualUpdate()"); await pg.wait_for_timeout(1800)
        u = await pg.evaluate("({ alive: window.__alive, pend: Upd.pending, build: Upd.build, t: window.__lastToasts })")
        check('6. «Проверить обновление» while navigating: no reload, the update waits for the end of the ride (audit #15)', u['alive'] == 1 and u['pend'] and u['build'] == '999' and 'Есть сборка 999' in u['t'] and 'Обновляю' not in u['t'], u)
        await pg.evaluate("Nav.stop(); Upd.pending = false"); await ctx.unroute('**/version.json*')
        # ---- 7. the ride is kept from its first second
        await pg.evaluate("DB.del ? DB.del('kv', 'currentRide') : 0; Ride.start()"); await pg.wait_for_timeout(400)
        k = await pg.evaluate("DB.get('kv', 'currentRide').then(x => x && x.v && x.v.status)")
        check('7. «Старт»: the ride\'s copy written at once (was: 20 s later — a restart before it lost the ride) (audit #4)', k == 'rec', k)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 8. restored after a manual pause: no promise of an automatic resume
        for st, want, bad in (('paused', 'на паузе', 'продолжится сама'), ('rec', None, None)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ll(0, 0)))
            await pg.wait_for_timeout(500)
            await pg.evaluate(f"DB.put('kv', {{ id: 'currentRide', v: {{ status: '{st}', savedAt: Date.now() - (('{st}' === 'rec') ? 5 * 3600e3 : 1000), startTs: Date.now() - 600000, movingMs: 300000, dist: 1200, max: 20, asc: 5, desc: 5, brk: [], est: [], track: {json.dumps([c[:2] + [40, 0] for c in NORTH[:10]])} }} }})")
            await pg.reload(); await pg.wait_for_function("document.getElementById('toast') && !document.getElementById('toast').hidden && /Восстановлена/.test(document.getElementById('toast').textContent)", timeout=15000)
            t = await pg.evaluate("document.getElementById('toast').textContent")
            if want: check('8. a ride paused by hand, restored: «Восстановлена поездка на паузе», no «продолжится сама» (audit #21)', want in t and bad not in t, t)
            else: check('8b. a ride that was recording (old copy), restored: «Начнёте ехать — запись продолжится сама» as before', 'продолжится сама' in t, t)
            await b.close()
        # ---- 9. a loop is not switched to the finish on its own; A→B is
        for name, coords, want in (('Кольцо', LOOP, False), ('Туда', STRAIGHT, True)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=tuple(ll(300, -300)))
            await ctx.route('https://brouter.de/**', lambda r: r.abort())
            await pg.wait_for_timeout(800)
            await pg.evaluate(f"""S.tofinish = false; Nav.set({{ name: '{name}', coords: {json.dumps(coords)}, opts: {{ bike: 'xc', terrain: 'road', engine: 'brouter', mode: 'bike' }}, noAsk: true, noPre: true }});
              Nav.joined = true; Nav.startLL = {json.dumps(coords[0][:2])}; window.__fin = 0; Nav.toFinish = () => {{ window.__fin++; }};
              Nav.offEp = {{ n: 3, at: Date.now() - 120000, from: {json.dumps(ll(0, 0))}, give: true }}; 0""")
            await pg.wait_for_function("GPS.fix", timeout=10000)
            await pg.evaluate("Nav.rejoin(true).catch(() => {})"); await pg.wait_for_timeout(500)
            f = await pg.evaluate("[window.__fin, Nav.loopTrip()]")
            if want: check('9b. A→B: after two offers back and 400 m of own way — to the finish (as before)', f[0] == 1 and not f[1], f)
            else: check('9. a loop: never switched to «the finish» on its own — the rest of the loop is kept (audit #1)', f[0] == 0 and f[1], f)
            if not want:
                await pg.evaluate("Nav.finBtn(true)")
                check('9c. the loop\'s button: «🏁 К старту» (was «🏠 Домой» — not the saved home) (audit #19)', await pg.evaluate("document.getElementById('nv-fin').textContent") == '🏁 К старту')
            await b.close()
        # ---- 10. a phone on its side (568×320), recording and off the route
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(568, 320))
        await pg.evaluate(f"Nav.set({{ name: 'К', coords: {json.dumps(LOOP)}, noAsk: true, noPre: true }}); Nav.joined = true; Nav.render(true, 0); Ride.start()"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.getElementById('navb').classList.add('off'); document.getElementById('nv-act').hidden = false; Nav.finBtn(true); document.getElementById('nv-txt').textContent = 'Вы в стороне от маршрута'; dispatchEvent(new Event('resize'))"); await pg.wait_for_timeout(800)
        r = await pg.evaluate(f"""(() => {{ const V = {VIS}, R = k => document.querySelector(k).getBoundingClientRect(), nb = R('#navb'), H = innerHeight, W = innerWidth;
          const hit = (a, c) => a.bottom > c.top && a.top < c.bottom && a.right > c.left && a.left < c.right;
          const over = ['#t-gpx', '#t-ret', '#t-compass', '#t-mic', '#t-sos', '#z-in', '#z-out', '#z-me', '#t-traffic'].filter(k => V(k) && hit(R(k), nb));
          const act = [...document.querySelectorAll('#nv-act button')].filter(b => b.offsetHeight).map(b => b.getBoundingClientRect());
          const x = R('#nv-x');
          return {{ sos: V('#t-sos'), over, actIn: act.length === 3 && act.every(a => a.bottom <= H && a.right <= W && a.height >= 40), nbH: Math.round(nb.height), xFree: !over.length && x.top >= 0 }}; }})()""")
        check('10. 568×320 off the route: SOS visible (in the top bar), no map button over the banner (audit #3)', r['sos'] and not r['over'] and r['xFree'], r)
        check('10b. the banner compact, its three buttons on the screen, ≥ 40 px', r['actIn'] and r['nbH'] <= 220, r)
        check('no JS errors (low screen)', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
