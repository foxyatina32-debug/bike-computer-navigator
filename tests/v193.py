# v193 (found with the emulator): SOS above the route card on the map (it lay under it), the other map buttons stay where
# they were (placed again with the card open, all of them were hidden); a phone on its side — the map buttons under an open
# panel or half under the route card are hidden (their edges showed); the smallest iPhone — the map credit is not cut;
# «↻ Повторить маршрут» and «Развернуть панель» are full-size targets. Run: python3 tests/v193.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
KX = 111320 * math.cos(LAT0 * math.pi / 180); KY = 110540
def ll(n, e): return [LAT0 + n / KY, LON0 + e / KX]
LOOP = []
for (n0, e0), (n1, e1) in zip([(0, 0), (1500, 0), (1500, 1200), (0, 1200)], [(1500, 0), (1500, 1200), (0, 1200), (0, 0)]):
    LOOP += [ll(n0 + (n1 - n0) * i / 30, e0 + (e1 - e0) * i / 30) + [40] for i in range(30)]
LOOP.append(ll(0, 0) + [40])
SEED = f"""(async () => {{ const now = Date.now(), c = {json.dumps(LOOP)};
  await DB.put('routes', {{ id: 'rt1', name: 'Кольцо', coords: c, dist: cumDist(c).pop(), asc: 59, created: now, src: 'test', wpts: [] }});
  await DB.put('rides', {{ id: 'rd1', name: 'Поездка', start: now - 3600e3, end: now - 600e3, type: 'bike', dist: cumDist(c).pop(), movingMs: 2400000, max: 31, asc: 59, desc: 58, routeId: 'rt1',
    track: c.map((p, i) => [p[0], p[1], p[2], now - 3600e3 + i * 20000]) }}); }})()"""
VIS = "(k => { const e = document.querySelector(k); if (!e || e.closest('[hidden]')) return false; const cs = getComputedStyle(e); return cs.display !== 'none' && cs.visibility !== 'hidden' && e.getBoundingClientRect().width > 0; })"
HIT = "((a, b) => a.bottom > b.top && a.top < b.bottom && a.right > b.left && a.left < b.right)"
BTNS = "['#t-gpx', '#t-mic', '#z-in', '#z-out', '#t-compass', '#t-sos']"
async def main():
    url = serve(9193)
    async with async_playwright() as p:
        for w, h in ((393, 852), (430, 932), (852, 393)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(w, h))
            await pg.evaluate(SEED); await pg.wait_for_timeout(300)
            await pg.evaluate("DB.get('routes', 'rt1').then(r => routeView({ kind: 'mine', id: r.id, name: r.name, line: r.coords, wpts: r.wpts }, () => {}))"); await pg.wait_for_timeout(1500)
            r = await pg.evaluate(f"""(() => {{ const V = {VIS}, H = {HIT}, R = k => document.querySelector(k).getBoundingClientRect(), pv = R('#nr-pv');
              const under = {BTNS}.filter(k => V(k) && H(R(k), pv)), lw = V('#locw') ? R('#locw') : null, s = R('#t-sos'), cp = R('#t-compass');
              return {{ sos: V('#t-sos'), under, onName: !!(lw && H(s, lw)), onCompass: V('#t-compass') && H(s, {{ top: cp.top, bottom: cp.bottom + 18, left: cp.left, right: cp.right }}), shown: {BTNS}.filter(V) }}; }})()""")
            check(f'1. [{w}×{h}] route card on the map: SOS visible, not under the card, not on the place name or the compass', r['sos'] and not r['under'] and not r['onName'] and not r['onCompass'], r)
            if w < h: check(f'1b. [{w}×{h}] the other map buttons stay (were all hidden once placed again with the card open)', all(k in r['shown'] for k in ('#t-gpx', '#t-mic', '#z-in', '#z-out')), r['shown'])
            if w > h:
                await pg.evaluate("document.getElementById('nr-pv-x') ? document.getElementById('nr-pv-x').click() : 0; NPV.it = null; document.getElementById('nr-pv').hidden = true"); await pg.wait_for_timeout(300)
                await pg.click('.tabs button[data-tab="routes"]'); await pg.wait_for_timeout(1200)
                r = await pg.evaluate(f"""(() => {{ const V = {VIS}, sh = [...document.querySelectorAll('.sheet:not([hidden]):not(.tapmode)')].find(e => e.getClientRects().length).getBoundingClientRect();
                  return ['#t-gpx', '#t-mic', '#z-in', '#z-out'].filter(k => {{ const q = document.querySelector(k).getBoundingClientRect(); return V(k) && q.left < sh.right + 8 && q.right > sh.left && q.bottom > sh.top; }}); }})()""")
                check('2. [852×393] «Маршруты» open: no map button shows its edge beside the panel', not r, r)
                await pg.click('.tabs button[data-tab="rec"]'); await pg.wait_for_timeout(1200)
                r = await pg.evaluate(f"['#t-gpx', '#t-mic', '#z-in', '#z-out'].filter({VIS})")
                check('2b. [852×393] back on the map: the buttons are back', len(r) == 4, r)
            check(f'no JS errors ({w}×{h})', not log['errors'], log['errors'][:3])
            await b.close()
        # ---- 3. the smallest iPhone
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(320, 568), old=True)
        await pg.evaluate(SEED); await pg.evaluate("Ride.start()"); await pg.wait_for_timeout(1200)
        a = await pg.evaluate("(() => { const e = document.getElementById('attr'); return [e.scrollWidth, e.clientWidth, e.offsetHeight > 0]; })()")
        check('3. [320×568] the map credit on the ride panel is not cut', a[2] and a[0] <= a[1] + 1, a)
        await pg.evaluate(f"Nav.set({{ name: 'Кольцо', coords: {json.dumps(LOOP)}, noAsk: true, noPre: true }}); Nav.joined = true; Nav.render(true, 0); setCompact(true, true)"); await pg.wait_for_timeout(1200)
        m = await pg.evaluate("""(() => { const e = document.getElementById('hud-max'), r = e.getBoundingClientRect(), x = r.left + r.width / 2;
          const at = y => { const h = document.elementFromPoint(x, y); return !!h && (h === e || e.contains(h)); };
          return { h: Math.round(r.height), top: at(r.top - 6), bottom: at(r.bottom + 6), side: (() => { const h = document.elementFromPoint(r.left - 2, r.top + r.height / 2); return h && (h.id || h.className || h.tagName); })() }; })()""")
        check('4. [320×568] «Развернуть панель» (28 px) answers a tap 6 px above and below it — 44 px', m['top'] and m['bottom'], m)
        check('4b. … and not wider: the tap on ■ beside it stays ■', m['side'] != 'hud-max', m)
        await pg.evaluate("Nav.stop(); openRide('rd1')"); await pg.wait_for_timeout(1000)
        hgt = await pg.evaluate("document.getElementById('rd-again').getBoundingClientRect().height")
        check('5. «↻ Повторить маршрут» ≥ 44 px tall (was 23)', hgt >= 44, hgt)
        check('no JS errors (320×568)', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
