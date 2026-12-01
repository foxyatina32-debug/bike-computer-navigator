# v162: routes inside an area drawn with a finger. «✏️ Маршруты в обведённом участке» → the map, one finger draws the area
# (a scribble too small is refused), «Готово» → the generator's questions without the direction and without «from home», the
# length question tells the area's size → up to 10 routes mostly inside the area: loops built on its roads (their points kept
# inside), my saved routes that lie in it (one outside it is not offered); the area's outline on the map, gone on «Поехали»;
# the start: where you are when inside, else the area's point nearest to you; «Ещё варианты»; ru / he / en.
# Run: python3 tests/areagen.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ME = (32.09, 34.88)
KX = 111320 * math.cos(math.radians(ME[0])); KY = 110540
def ll(c, n, e): return [c[0] + n / KY, c[1] + e / KX]
def loop(c, r, k=48): return [ll(c, r * math.cos(2 * math.pi * i / k), r * math.sin(2 * math.pi * i / k)) + [30] for i in range(k + 1)]
async def draw(pg, cx, cy, r, n=40):   # one finger around a circle of r px
    await pg.mouse.move(cx + r, cy); await pg.mouse.down()
    for i in range(1, n + 1):
        a = 2 * math.pi * i / n; await pg.mouse.move(cx + r * math.cos(a), cy + r * math.sin(a), steps=2)
    await pg.mouse.up(); await pg.wait_for_timeout(300)
TOUCH = """([kind, pts]) => { const el = document.getElementById('area-draw');   // fingers as pointer events: [[id, x, y], ...]
  for (const [id, x, y] of pts) el.dispatchEvent(new PointerEvent(kind, { pointerId: id, pointerType: 'touch', isPrimary: id === 11, clientX: x, clientY: y, bubbles: true, cancelable: true })); }"""
async def fingers2(pg, a0, b0, a1, b1, steps=8):   # two fingers from (a0, b0) to (a1, b1)
    await pg.evaluate(TOUCH, ['pointerdown', [[11, *a0], [12, *b0]]])
    for i in range(1, steps + 1):
        t = i / steps; await pg.evaluate(TOUCH, ['pointermove', [[11, a0[0] + (a1[0] - a0[0]) * t, a0[1] + (a1[1] - a0[1]) * t], [12, b0[0] + (b1[0] - b0[0]) * t, b0[1] + (b1[1] - b0[1]) * t]]]); await pg.wait_for_timeout(30)
    await pg.evaluate(TOUCH, ['pointerup', [[11, *a1], [12, *b1]]]); await pg.wait_for_timeout(300)
async def open_area(pg):
    await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
    await pg.click('#gen-open'); await pg.wait_for_timeout(300); await pg.click('#gq-body [data-v="area"]'); await pg.wait_for_timeout(400)   # v178: from «Куда поедем?»

async def main():
    url = serve(9161)
    async with async_playwright() as p:
        st = [['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'auto'})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=ME, storage=st)
        await pg.wait_for_timeout(1500)
        await pg.evaluate(f"map.setView([{ME[0]}, {ME[1]}], 14, {{animate: false}}); setFollow(false)")
        # my saved routes: a loop inside the area-to-be, one far outside it
        await pg.evaluate(f"(async () => {{ await DB.put('routes', {{ id: 'in1', name: 'Моё кольцо внутри', coords: {json.dumps(loop(ll(ME, 200, 300), 700))}, created: 1 }}); await DB.put('routes', {{ id: 'out1', name: 'Моё кольцо снаружи', coords: {json.dumps(loop(ll(ME, 6000, 0), 700))}, created: 2 }}); }})()")
        await open_area(pg)
        s = await pg.evaluate("({ draw: !document.getElementById('area-draw').hidden, sheet: !document.getElementById('sheet-routes').hidden, hint: document.getElementById('ad-hint').textContent })")
        check('1.1 «✏️ Маршруты в обведённом участке»: the map with the drawing layer and a hint', s['draw'] and not s['sheet'] and 'Обведите пальцем' in s['hint'], s)
        # v163: while drawing, «+» / «−» work, two fingers move and zoom the map (nothing drawn)
        z0 = await pg.evaluate("map.getZoom()"); await pg.click('#z-in'); await pg.wait_for_timeout(700)
        s = await pg.evaluate("({ z: map.getZoom(), line: !!(AreaD.line || AreaD.stroke), draw: !document.getElementById('area-draw').hidden })")
        check('1.11 «+» works while drawing, nothing drawn, the drawing layer stays', s['z'] == z0 + 1 and not s['line'] and s['draw'], [z0, s])
        await pg.click('#z-out'); await pg.wait_for_timeout(700)
        z0 = await pg.evaluate("map.getZoom()"); await fingers2(pg, (175, 420), (215, 420), (95, 420), (295, 420))
        s = await pg.evaluate("({ z: map.getZoom(), line: !!(AreaD.line || AreaD.stroke) })")
        check('1.12 two fingers apart: the map zooms in, nothing drawn', s['z'] > z0 and not s['line'], [z0, s])
        c0 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]"); await fingers2(pg, (150, 380), (240, 380), (150, 500), (240, 500))
        c1 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]"); line = await pg.evaluate("!!(AreaD.line || AreaD.stroke)")
        check('1.13 two fingers moved together: the map moves (north comes into view), nothing drawn', c1[0] > c0[0] + 1e-4 and not line, [c0, c1])
        await pg.evaluate(f"map.setView([{ME[0]}, {ME[1]}], 14, {{animate: false}})"); await pg.wait_for_timeout(300)
        await draw(pg, 195, 420, 12)
        s = await pg.evaluate("({ hint: document.getElementById('ad-hint').textContent, ok: !document.getElementById('ad-ok').hidden })")
        check('1.2 a tiny scribble: «too small», no «Готово»', 'маленький' in s['hint'] and not s['ok'], s)
        await draw(pg, 195, 400, 150)
        s = await pg.evaluate("({ hint: document.getElementById('ad-hint').textContent, ok: !document.getElementById('ad-ok').hidden, redo: !document.getElementById('ad-redo').hidden, n: AreaD.poly && AreaD.poly.length, km2: AreaD.poly && areaKm2Of(AreaD.poly) })")
        check('1.3 a circle drawn: the area closed, its size shown, «Готово» and «Заново»', s['ok'] and s['redo'] and s['n'] and s['n'] >= 8 and 'км²' in s['hint'] and s['km2'] > 0.5, s)
        p0 = await pg.evaluate("JSON.stringify(AreaD.poly)"); c0 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]")
        await fingers2(pg, (150, 300), (240, 300), (150, 360), (240, 360))
        s = await pg.evaluate("({ same: JSON.stringify(AreaD.poly), ok: !document.getElementById('ad-ok').hidden, c: [map.getCenter().lat, map.getCenter().lng], onMap: !!(AreaD.line && map.hasLayer(AreaD.line)) })")
        check('1.4 after drawing two fingers move the map; the drawn area stays (moves with the map)', s['same'] == p0 and s['ok'] and s['onMap'] and s['c'] != c0, s['c'])
        await pg.click('#ad-ok'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("({ open: !document.getElementById('ask-gen').hidden, n: document.getElementById('gq-n').textContent, home: !!document.querySelector('#gq-body [data-v=\"home\"]'), drawn: document.getElementById('area-draw').hidden })")
        check('2.1 «Готово»: the questions — 4 (no direction), no «Кольцо от дома»', s['open'] and '1 из 4' in s['n'] and not s['home'] and s['drawn'], s)
        await pg.click('#gq-body [data-v="loop"]'); await pg.wait_for_timeout(200)
        t = await pg.evaluate("document.getElementById('gq-body').textContent")
        check('2.2 the length question tells the area’s size', 'Участок' in t and 'км по краю' in t, t[:90])
        await pg.fill('#gq-kmin', '5'); await pg.click('#gq-kmok'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v="mixed"]'); await pg.wait_for_timeout(150)
        await pg.click('#gq-body [data-v="any"]')
        await pg.wait_for_function("Gen.st && !Object.values(Gen.st).includes('run')", timeout=90000); await pg.wait_for_timeout(400)
        s = await pg.evaluate("""(() => { const q = Gen.q, A = q.area; return { area: !!A, sum: document.getElementById('gen-sum').textContent, me: Gen.me, meIn: inPoly(Gen.me, A), layer: !!AreaD.layer,
          shown: Gen.shown.map(x => ({ k: x.kind, n: x.name, ins: Math.round(insideFrac(x.line, A) * 100), len: Math.round(x.len) })), list: document.querySelectorAll('#gen-list [data-gv]').length }; })()""")
        built = [x for x in s['shown'] if x['k'] == 'gen']
        check('3.1 routes in the area: the summary says so, the outline on the map, start where I am (inside)', s['area'] and s['sum'].startswith('✏️ В участке') and s['layer'] and s['meIn'], {k: s[k] for k in ('sum', 'meIn', 'layer')})
        check('3.2 up to 10 routes, several built loops, every one mostly inside the area', 0 < s['list'] <= 10 and len(built) >= 3 and all(x['ins'] >= 60 for x in s['shown']), s['shown'])
        names = [x['n'] for x in s['shown']]
        check('3.3 my saved loop inside the area is offered, the one outside is not', 'Моё кольцо внутри' in names and 'Моё кольцо снаружи' not in names, names)
        # asked longer than the area holds: said so
        await pg.evaluate("window.__lastToasts = ''; genRun({ ...Gen.q, km: 40 })")
        await pg.wait_for_function("Gen.st && !Object.values(Gen.st).includes('run')", timeout=90000); await pg.wait_for_timeout(300)
        tt = await pg.evaluate("window.__lastToasts")
        ed = await pg.evaluate("Gen.shown.filter(x => /по краю/.test(x.name)).map(x => [Math.round(x.len), Math.round(insideFrac(x.line, Gen.q.area) * 100)])")
        per = await pg.evaluate("areaPerim(Gen.q.area)")
        check('3.35 asked 40 km in a small area: the longest it holds — loops along its edge — and told so', 'Участок небольшой' in tt and ed and all(l >= per * .6 and i >= 60 for l, i in ed), {'edge': ed, 'perim': round(per), 'toast': tt[:100]})
        n0 = len(built); await pg.click('#gen-more'); await pg.wait_for_function("Gen.st.built !== 'run'", timeout=90000); await pg.wait_for_timeout(300)
        s2 = await pg.evaluate("Gen.shown.filter(x => x.kind === 'gen').map(x => Math.round(insideFrac(x.line, Gen.q.area) * 100))")
        check('3.4 «Ещё варианты»: new loops, still inside', len(s2) >= 3 and all(x >= 60 for x in s2), s2)
        await pg.evaluate("nearGo(Gen.shown.find(x => x.kind === 'gen'))"); await pg.wait_for_timeout(500)
        check('3.5 «Поехали»: navigation on, the area’s outline gone', await pg.evaluate("!!Nav.route && !AreaD.layer"))
        await pg.evaluate("Nav.stop()")
        # start from outside the area: the area's point nearest to me
        A = await pg.evaluate("Gen.q.area")
        await ctx.set_geolocation({'latitude': ME[0] - 0.05, 'longitude': ME[1], 'accuracy': 5}); await pg.wait_for_timeout(2500)
        s = await pg.evaluate("(() => { const A = Gen.q.area, st = areaStart(A), me = [GPS.fix.lat, GPS.fix.lon]; let edge = Infinity; for (const p of A) edge = Math.min(edge, hav(me, p)); return { inside: inPoly(st, A), d: Math.round(hav(me, st)), edge: Math.round(edge) }; })()")
        check('4.1 I am outside the area: the start is inside it, at its side nearest to me', s['inside'] and s['d'] <= s['edge'] + 150, s)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, word in (('en', 'area'), ('he', 'אזור')):
            b, ctx, pg, log = await open_app(p, url + '?lang=' + lang, Mocks(), geo=ME, storage=st)
            await pg.wait_for_timeout(1200); await pg.evaluate(f"map.setView([{ME[0]}, {ME[1]}], 14, {{animate: false}}); setFollow(false)")
            await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
            await pg.click('#gen-open'); await pg.wait_for_timeout(300)
            btn = await pg.evaluate("document.querySelector('#gq-body [data-v=\"area\"]').textContent")
            await pg.click('#gq-body [data-v="area"]'); await pg.wait_for_timeout(300); await draw(pg, 195, 400, 150)
            hint = await pg.evaluate("document.getElementById('ad-hint').textContent")
            txt = btn + ' ' + hint
            check(f'5 {lang}: the button and the drawing hint translated', word in txt.lower() and not any('а' <= ch <= 'я' for ch in txt.lower()), txt)
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
