# v225: «Поехали домой» starts the navigation at once, and the voice does not cut itself off: «Строю маршрут домой» right away; the message about
# the route first and whole, the turn after it; the distance in words; a start off the road is no «Вы не на маршруте»; a slow route server → the
# second one, for the reroutes too. The voice is played by a stand-in that takes time to speak and keeps what was said and what was cut off.
# Run: python3 tests/v225.py [part …]
import asyncio, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
VOICE = r"""(() => {
  window.__say = []; let q = [], cur = null, tm = null; const now = () => performance.now();
  const next = () => { if (cur || !q.length) return; cur = q.shift(); const c = cur; c.rec.start = now(); if (c.u.onstart) c.u.onstart({}); tm = setTimeout(() => { cur = null; c.rec.end = now(); if (!window.__noEnd && c.u.onend) c.u.onend({}); next(); }, 100 + c.u.text.length * 30); };
  window.SpeechSynthesisUtterance = function (t) { this.text = t; };
  const ss = { get speaking() { return !!cur; }, get pending() { return q.length > 0; }, getVoices: () => [], addEventListener() {}, resume() {}, pause() {},
    speak(u) { const rec = { t: now(), text: u.text }; if (u.text) window.__say.push(rec); q.push({ u, rec }); setTimeout(next, 0); },
    cancel() { const all = (cur ? [cur] : []).concat(q); clearTimeout(tm); cur = null; q = []; all.forEach(x => { x.rec.cut = true; setTimeout(() => x.u.onerror && x.u.onerror({ error: 'canceled' }), 0); }); } };
  Object.defineProperty(window, 'speechSynthesis', { value: ss, configurable: true });
  // the position is given by the test, once a second as a phone does
  window.__pos = null; const W = {}; let n = 0;
  const mk = () => ({ timestamp: Date.now(), coords: { latitude: __pos[0], longitude: __pos[1], accuracy: 8, speed: __pos[2] || 0, heading: __pos[3] ?? null, altitude: null, altitudeAccuracy: null } });
  Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { watchPosition(ok) { W[++n] = ok; return n; }, clearWatch(i) { delete W[i]; }, getCurrentPosition(ok, no) { if (__pos) ok(mk()); else if (no) no({ code: 2 }); } } });
  setInterval(() => { if (window.__pos) for (const k in W) W[k](mk()); }, 500);
})()"""
KX = 111320 * math.cos(math.radians(32.09))
def pt(x, y): return [34.88 + x / KX, 32.09 + y / 110540]          # metres east / north of the start → [lon, lat]
def line(*ps):                                                     # corners in metres → a line with a point every 10 m
    out = []
    for a, b in zip(ps, ps[1:]):
        k = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // 10))
        out += [pt(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(k)]
    return out + [pt(*ps[-1])]
def geo(l): return {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'track-length': '4580'}, 'geometry': {'type': 'LineString', 'coordinates': [[*c, 50] for c in l]}}]}
def osrm(l): return {'code': 'Ok', 'routes': [{'distance': 4000, 'duration': 900, 'geometry': {'type': 'LineString', 'coordinates': l}, 'legs': [{'steps': []}]}]}
HOME = pt(1500, 3000)
class M(Mocks):   # slow — how long BRouter takes; line / line2 — what the two servers answer
    slow = 0; line = None; line2 = None; dead2 = False
    async def handle(s, route):
        u = route.request.url; H = {'Access-Control-Allow-Origin': '*'}
        try:
            if 'brouter.de' in u:
                s.calls.append(u)
                if s.slow: await asyncio.sleep(s.slow)
                return await route.fulfill(json=geo(s.line), headers=H)
            if 'routing.openstreetmap.de' in u:
                s.calls.append(u)
                return await route.abort('failed') if s.dead2 else await route.fulfill(json=osrm(s.line2 or s.line), headers=H)
        except Exception: return
        return await super().handle(route)
async def opened(p, url, m, view=None, at=(0, 0)):
    import harness
    keep = harness.launch
    async def l2(p, **o): b, ctx = await keep(p, **o); await ctx.add_init_script(VOICE); return b, ctx
    harness.launch = l2
    try: r = await open_app(p, url, m, storage=[['velo:home', json.dumps({'ll': [HOME[1], HOME[0]], 'name': 'Дом'})]] + ([['velo:ui2force', view]] if view else []))
    finally: harness.launch = keep
    await go(r[2], *at); await r[2].evaluate("startGPS(); 0"); await r[2].wait_for_function('!!GPS.fix', timeout=8000)
    return r
async def go(pg, x, y, v=0, h=None): c = pt(x, y); await pg.evaluate("v => { window.__pos = v; }", [c[1], c[0], v, h])
HEARD = "window.__say.map(x => ({ text: x.text, t: Math.round(x.t), start: Math.round(x.start || 0), cut: !!x.cut }))"
def texts(h): return [x['text'] for x in h]
HOMEBTN = "(document.body.classList.contains('ui2') ? document.querySelector('[data-u2=\"home\"]') : document.getElementById('rt-home')).click(); 0"

async def start(p, url):
    # the road goes by the rider; the first turn is 150 m ahead
    for view in ('false', 'true'):
        nm = 'new view' if view == 'true' else 'old view'; m = M(); m.line = line((0, 0), (0, 150), (400, 150), (400, 3000), (1500, 3000)); m.slow = 1.2
        b, ctx, pg, log = await opened(p, url, m, view)
        await pg.evaluate("window.__say.length = 0; window.__card = 0; new MutationObserver(() => { if (!document.getElementById('nr-pv').hidden) window.__card++; }).observe(document.getElementById('nr-pv'), { attributes: true }); 0")
        await pg.evaluate(HOMEBTN); await pg.wait_for_timeout(500); h = await pg.evaluate(HEARD)
        check(f'1.1 {nm}: the button answers by voice at once, while the server is still working', texts(h) == ['Строю маршрут домой'] and not await pg.evaluate('!!Nav.route'), h)
        await pg.wait_for_function("Nav.route && Nav.route.name === 'Домой'", timeout=8000); await pg.wait_for_timeout(5000)
        h = await pg.evaluate(HEARD); s = await pg.evaluate("({ card: window.__card, nav: !!Nav.route, join: document.getElementById('ask-join').hidden, vc: document.getElementById('vc').hidden })")
        check(f'1.2 {nm}: one tap — the navigation is on, no card and no question', s['nav'] and not s['card'] and s['join'], s)
        t = texts(h)
        check(f'1.3 {nm}: «Строю…», «Маршрут построен…», then the turn — in this order, none cut off', t[:3] == ['Строю маршрут домой', 'Маршрут построен. 4 с половиной километра', 'Через 150 метров поверните направо'] and not any(x['cut'] for x in h), h)
        check(f'1.4 {nm}: each said once', len(t) == len(set(t)), t)
        check(f'1.5 {nm}: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def offroad(p, url):
    m = M(); m.line = line((60, 0), (60, 400), (400, 400), (400, 3000), (1500, 3000))   # the road is 60 m to the east of the rider
    b, ctx, pg, log = await opened(p, url, m); await pg.evaluate("window.__say.length = 0; 0")
    await pg.evaluate("Voice.open(false); Voice.run(['поехали домой']); 0"); await pg.wait_for_function('!!Nav.route', timeout=8000); await pg.wait_for_timeout(5000)
    s = await pg.evaluate("({ join: document.getElementById('ask-join').hidden, ch: Nav.choosing, j: Nav.joined, txt: document.getElementById('nv-txt').innerText, d0: hav(Nav.route.coords[0], [GPS.fix.lat, GPS.fix.lon]), cues: Nav.route.cues.slice(0, 2).map(c => [Math.round(c.d), c.spoken]) })")
    check('2.1 60 m off the road: no «Вы не на маршруте», the route starts where the rider is', s['join'] and not s['ch'] and s['j'] and s['d0'] < 3, s)
    check('2.2 …the banner leads to the road, no false turn', 'Выезжайте на дорогу' in s['txt'] and s['cues'][0] == [60, 'выезжайте на дорогу'] and s['cues'][1][1] == 'поверните направо' and abs(s['cues'][1][0] - 460) < 15, s)
    h = await pg.evaluate(HEARD); check('2.3 …and says so after «Маршрут построен»', texts(h)[1].startswith('Маршрут построен') and texts(h)[2] == 'Через 50 метров выезжайте на дорогу', h)
    # to the road not straight, partly the other way: neither «развернитесь» nor a reroute; the first turn is said in time
    n = len(m.calls)
    for x, y, d in ((10, -8, 130), (25, -15, 120), (45, -8, 80), (58, 5, 60), (60, 30, 0), (60, 60, 0), (60, 90, 0)): await go(pg, x, y, 4, d); await pg.wait_for_timeout(1000)
    h = await pg.evaluate(HEARD); s = await pg.evaluate("({ off: document.getElementById('navb').classList.contains('off'), p: Math.round(Nav.progress), txt: document.getElementById('nv-txt').innerText })")
    check('2.4 the way to the road on foot of a curve: no «развернитесь», no reroute', not any('азвернитесь' in x or 'перестроен' in x or 'сошли' in x for x in texts(h)) and not s['off'] and not any('brouter.de' in c for c in m.calls[n:]), (s, texts(h)))
    check('2.5 on the road: followed from there', 130 < s['p'] < 170 and 'Поверните направо' in s['txt'], s)
    await pg.evaluate("0"); a = await pg.evaluate("lsGet('activeNav', null).lead"); check('2.6 the first stretch is kept for a reload', a is True, a)
    check('2.7 no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    # moved on while the server was working: no way back to where the tap was
    m = M(); m.slow = 3; m.line = line((0, 0), (0, 400), (400, 400), (400, 3000), (1500, 3000)); b, ctx, pg, log = await opened(p, url, m)
    await pg.evaluate("Voice.open(false); Voice.run(['поехали домой']); 0"); await go(pg, 2, 70); await pg.wait_for_function('!!Nav.route', timeout=9000); await pg.wait_for_timeout(1500)
    s = await pg.evaluate("({ lead: Nav.route.leadM, p: Math.round(Nav.progress), join: document.getElementById('ask-join').hidden })")
    check('2.8 rode 70 m along the road while it was being built: goes on from there', s['lead'] == 0 and 60 < s['p'] < 80 and s['join'], s); await b.close()

async def reroute(p, url):
    m = M(); m.line = line((0, 0), (0, 600), (400, 600), (400, 3000), (1500, 3000)); b, ctx, pg, log = await opened(p, url, m)
    await pg.evaluate("S.reroute = true; Voice.open(false); Voice.run(['поехали домой']); 0"); await pg.wait_for_function('!!Nav.route', timeout=8000)
    for y in (0, 40, 80, 120): await go(pg, 0, y, 6, 0); await pg.wait_for_timeout(900)
    await pg.evaluate("window.__say.length = 0; window.__toasts0 = window.__lastToasts.length; 0")
    m.line = line((150, 132), (150, 300), (400, 300), (400, 3000), (1500, 3000))   # from the place of the wrong turn the road is 12 m aside: a made-up «turn right now»
    for x in (40, 80, 120, 150): await go(pg, x, 120, 6, 90); await pg.wait_for_timeout(900)
    await pg.wait_for_function("window.__say.some(x => /перестроен|вернитесь/.test(x.text))", timeout=15000); await go(pg, 150, 135, 6, 0); await pg.wait_for_timeout(4500)
    h = await pg.evaluate(HEARD); k = next(i for i, x in enumerate(h) if re.search('перестроен|вернитесь', x['text']))
    check('3.1 a reroute: its message is said whole', not h[k]['cut'] and h[k]['start'], h)
    near = [x for x in h if x is not h[k] and abs(x['t'] - h[k]['t']) < 900]
    check('3.2 …no other phrase at the same moment', not near, h)
    after = [x for x in h[k + 1:] if 'поверните' in x['text']]
    check('3.3 …then the real turn of the new road, once, not cut off', len(after) == 1 and after[0]['text'].startswith('Через') and not after[0]['cut'], h)
    check('3.4 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def slow(p, url):
    m = M(); m.slow = 14; m.line = line((0, 0), (0, 600), (400, 600), (400, 3000), (1500, 3000)); b, ctx, pg, log = await opened(p, url, m)
    t = await pg.evaluate("performance.now()"); await pg.evaluate("S.reroute = true; Voice.open(false); Voice.run(['поехали домой']); 0"); await pg.wait_for_function('!!Nav.route', timeout=12000)
    dt = (await pg.evaluate("performance.now()") - t) / 1000; w = await pg.evaluate("engWarn(Nav.route)")
    check('4.1 BRouter silent: the navigation is on in 4–7 s by the second server', 3.5 < dt < 7, dt); check('4.2 …and it is said that it is by roads', 'только по дорогам' in w, w)
    for y in (0, 40, 80, 120): await go(pg, 0, y, 6, 0); await pg.wait_for_timeout(900)
    m.line2 = line((150, 120), (150, 300), (400, 300), (400, 3000), (1500, 3000))
    for x in (40, 80, 120, 150): await go(pg, x, 120, 6, 90); await pg.wait_for_timeout(900)
    try: await pg.wait_for_function("window.__say.some(x => /перестроен|вернитесь/.test(x.text))", timeout=9000); ok = True
    except Exception: ok = False
    check('4.3 a wrong turn: rerouted by the second server too', ok and 'только по дорогам' in await pg.evaluate("engWarn(Nav.route)"), await pg.evaluate(HEARD)); await b.close()
    # quick: the second server is not asked; the second one refuses → the first is waited for
    m = M(); m.slow = 1; m.line = line((0, 0), (0, 600), (1500, 3000)); b, ctx, pg, log = await opened(p, url, m)
    await pg.evaluate("Voice.open(false); Voice.run(['поехали домой']); 0"); await pg.wait_for_function('!!Nav.route', timeout=8000); await pg.wait_for_timeout(4000)
    check('4.4 BRouter in time: the second server is not asked', not any('routing.openstreetmap' in c for c in m.calls) and not await pg.evaluate("engWarn(Nav.route)"), m.calls[-3:]); await pg.evaluate("Nav.stop()")
    m.slow = 6; m.dead2 = True; await pg.evaluate("Voice.open(false); Voice.run(['поехали домой']); 0"); await pg.wait_for_function('!!Nav.route', timeout=12000)
    check('4.5 the second one refuses: BRouter is waited for', not await pg.evaluate("engWarn(Nav.route)")); check('4.6 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def voice(p, url):
    m = M(); m.line = line((0, 0), (0, 150), (400, 150), (400, 3000), (1500, 3000)); b, ctx, pg, log = await opened(p, url, m)
    run = "Voice.open(false); Voice.run(['поехали домой']); 0"
    await pg.evaluate("window.__noEnd = true; window.__say.length = 0; 0"); await pg.evaluate(run); await pg.wait_for_function('!!Nav.route', timeout=8000); await pg.wait_for_timeout(10500)
    h = await pg.evaluate(HEARD); check('5.1 the phone does not tell that a phrase is over (iOS): the turn is still said', 'Через 150 метров поверните направо' in texts(h), h)
    await pg.evaluate("window.__noEnd = false; Nav.stop(); S.voice = false; speechSynthesis.cancel(); window.__say.length = 0; 0"); await pg.evaluate(run); await pg.wait_for_function('!!Nav.route', timeout=8000); await pg.wait_for_timeout(4000)
    h = await pg.evaluate(HEARD); check('5.2 «Звук» off: only the answers to the rider, no turns', texts(h) == ['Строю маршрут домой', 'Маршрут построен. 4 с половиной километра'], h)
    await pg.evaluate("S.voice = true; window.__say.length = 0; Nav.stop(); lsSet('home', { ll: [GPS.fix.lat, GPS.fix.lon], name: 'Дом' }); 0"); await pg.evaluate(run); await pg.wait_for_timeout(2500)
    check('5.3 at home already: says only that', texts(await pg.evaluate(HEARD)) == ['Вы уже на месте'] and not await pg.evaluate('!!Nav.route'), await pg.evaluate(HEARD))
    check('5.4 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

PARTS = {'start': start, 'offroad': offroad, 'reroute': reroute, 'slow': slow, 'voice': voice}
async def main():
    url = serve(8925)
    async with async_playwright() as p:
        for k in sys.argv[1:] or PARTS:
            try: await PARTS[k](p, url)
            except Exception as e: check(f'{k}: ran to the end', False, repr(e)[:500])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
