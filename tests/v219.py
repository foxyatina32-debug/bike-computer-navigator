# v219: the route search no longer reads the whole ride history into memory at once (the page restarted on the iPhone during a
# search); the same rides are still offered; the restart log names the search. Run: python3 tests/v219.py
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'))
# 60 round rides from the same start: 12 directions × 5 lengths (8–40 km), each a point a second; two more of one way, one in a car
SEED = """async () => { const P = 1500; let k = 0; const put = (dir, km, day, type, id) => { const s = Date.now() - day * 86400e3, R = km / 6.283 / 111, t0 = dir * Math.PI / 6, tr = [];
  for (let i = 0; i <= P; i++) { const a = i / P * 2 * Math.PI; tr.push([32.09 + R * (Math.cos(a + t0) - Math.cos(t0)), 34.88 + R * 1.18 * (Math.sin(a + t0) - Math.sin(t0)), 40 + Math.sin(a * 5) * 20, s + i * 1000]); }
  return DB.put('rides', { id: id || 'r' + (k++), type: type || 'mtb', start: s, end: s + P * 1000, dist: km * 1000, movingMs: P * 1000, track: tr }); };
  for (let d = 0; d < 12; d++) for (const km of [8, 14, 20, 28, 40]) await put(d, km, 10 + k);
  await put(0, 20, 2, 'mtb', 'a-new'); await put(0, 20, 90, 'mtb', 'z-old'); await put(5, 20, 1, 'car', 'car'); }"""
OLD = """async (q, me) => { const R = genR(q), out = [], same = (a, b) => a.loop === b.loop && Math.abs(a.len - b.len) < a.len * .06 && hav(a.mid, b.mid) < 400 && hav(a.start, b.start) < 400;
  for (const r of (await window.__all('rides')).filter(r => r.track.length > 10 && r.dist >= 2000 && modeOfAct(actOf(r)) === 'bike').sort((a, b) => b.start - a.start)) {
    const c = rideRouteCoords(r); if (!c) continue; const it = genItem({ kind: 'mine', ride: true, name: rideTitle(r) + ' · ' + fmtShortDay(r.start), line: c, src: '' }, me); if (it.d > R || out.some(x => same(x, it))) continue; out.push(it); }
  return out; }"""
async def main():
    url = serve(8419)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate(SEED)
        await ctx.add_init_script("window.__get = []; { const g = IDBObjectStore.prototype.getAll; IDBObjectStore.prototype.getAll = function (r, n) { if (this.name === 'rides') window.__get.push(n || 0); return g.apply(this, arguments); }; }")
        await pg.reload(); await pg.wait_for_function('window.__appReady === true && GPS.fix', timeout=30000); await pg.wait_for_timeout(1500)
        r = await pg.evaluate("window.__get")
        check('1.1 the start: the history never read whole', r and all(0 < n <= 25 for n in r), r)
        # what is offered: the same as when everything was read at once
        r = await pg.evaluate("""async () => { window.__all = DB.all.bind(DB); const old = %s, res = {}, me = [32.09, 34.88]; RO.bike = 'xc'; RO.mode = 'bike';
          for (const km of [10, 20, 40]) { const q = { type: 'loop', km, dir: null, terrain: 'off', climb: 'any', diff: 'any' };
            const top = a => a.map(x => ({ x, s: genScore(q, x, me) })).filter(y => y.s != null).map(y => y.x.name + '|' + Math.round(y.x.len)).sort();
            const o = top(await old(q, me)); window.__get = []; const n0 = await genRidden(q, me, []); res[km] = { same: JSON.stringify(o) === JSON.stringify(top(n0)), n: o.length, get: window.__get.slice(), names: n0.map(x => x.name).length, sorted: n0.every((x, i) => !i || n0[i - 1].at >= x.at), top: n0[0].at }; }
          return res; }""" % OLD)
        check('2.1 10, 20, 40 km: the same rides offered as before', all(x['same'] and x['n'] >= 12 for x in r.values()), r)
        check('2.2 five rides in memory at a time', all(x['get'] and all(n == 5 for n in x['get']) for x in r.values()), r)
        check('2.3 newest first; of one way — the latest ride', r['20']['sorted'] and abs(await pg.evaluate("Date.now()") - r['20']['top'] - 2 * 86400e3) < 600e3, r['20'])
        # the real searches
        await pg.evaluate("window.__get = []; genRun({ type: 'loop', km: 20, dir: null, terrain: 'off', climb: 'any' }); 0")
        c = await pg.evaluate("Life.get().ctx"); await pg.wait_for_function("Gen.st.mine === 'ok'", timeout=60000)
        r = await pg.evaluate("({ g: window.__get, mine: Gen.items.filter(x => x.kind === 'mine').length })")
        check('3.1 «Куда поедем?»: found, never read whole', r['mine'] >= 12 and r['g'] and all(0 < n <= 25 for n in r['g']), r)
        check('3.2 the log knows about the search from its first moment', 'поиск маршрута' in c, c)
        await pg.wait_for_function("!Object.values(Gen.st).includes('run')", timeout=90000)
        await pg.evaluate("window.__get = []; document.getElementById('pl-fromgps').checked = true; document.getElementById('pl-loop-km').value = 20; buildLoop(); 0")
        await pg.wait_for_function("Ready.st.mine === 'ok'", timeout=60000); r = await pg.evaluate("({ g: window.__get, n: (Ready.items.mine || []).length })")
        check('3.3 «Кольцо от меня»: the same', r['n'] >= 12 and r['g'] and all(0 < n <= 25 for n in r['g']), r)
        await pg.wait_for_function("!Object.values(Ready.st).includes('run')", timeout=90000)
        check('3.4 after the search the log no longer names it', 'поиск маршрута' not in await pg.evaluate("Life.ctx()"))
        # history: every ride, greeting's sum
        r = await pg.evaluate("DB.ridesLight().then(a => [a.length, a.every(x => !x.track && x.mm.length > 1)])")
        check('4.1 the history list: all 63 rides, light', r == [63, True], r)
        # the log after a fall-over
        await pg.evaluate("Life.prev = { t: Date.now() - 4000, vis: 'visible', closed: false, ctx: 'Маршруты · поиск маршрута', build: APP_BUILD }; Life.record(APP_BUILD)")
        r = await pg.evaluate("Life.line(Life.list()[0])")
        check('5.1 the log: what was going on and how soon the app was back', 'Закрылось, когда было на экране' in r and 'поиск маршрута' in r and 'снова открылось через 4 с' in r, r)
        check('5.2 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
