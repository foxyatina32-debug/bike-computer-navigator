# v220: the trail server (BRouter) is overloaded or silent — the search and the planner's loop build on roads by the second
# server and say so; the roads of the whole district are no longer downloaded. Run: python3 tests/v220.py
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'))
# servers: BRouter by window.__br (ok / busy / hang / late / slow1 — all but the first two calls busy up to call __k), the second one by window.__os (ok / fail); both lines go
# straight through the points, the trail one a little longer
INIT = """() => { window.__br = 'ok'; window.__os = 'ok'; window.__n = { br: 0, os: 0, op: 0 };
  const line = (p, k) => { const o = []; for (let i = 0; i < p.length - 1; i++) for (let j = 0; j < 60; j++) { const f = j / 60, w = Math.sin(f * Math.PI * 6) * k; o.push([p[i][0] + (p[i + 1][0] - p[i][0]) * f + w, p[i][1] + (p[i + 1][1] - p[i][1]) * f + w]); } o.push(p[p.length - 1]); return o; };
  const f0 = fetchJSON; fetchJSON = async (u, o, t) => {
    if (/brouter\\.de/.test(u)) { const n = ++window.__n.br, m = window.__br; await new Promise(r => setTimeout(r, 40));
      if (m === 'hang') { await new Promise(r => setTimeout(r, 60000)); }
      if (m === 'late') await new Promise(r => setTimeout(r, Math.max(0, window.__until - Date.now())));
      if (m === 'busy' || (m === 'slow1' && n > 2 && n <= window.__k)) { const e = new Error('operation killed by thread-priority-watchdog after 0 seconds'); e.status = 400; throw e; }
      const p = decodeURIComponent(u).match(/lonlats=([^&]+)/)[1].split('|').map(x => x.split(',').map(Number)), c = line(p, .0012);
      return { features: [{ geometry: { coordinates: c.map(x => [...x, 50]) }, properties: { 'track-length': String(cumDist(c.map(x => [x[1], x[0]])).pop()) } }] }; }
    if (/routing\\.openstreetmap\\.de/.test(u)) { window.__n.os++; if (window.__os === 'fail') throw new Error('HTTP 502');
      const p = u.match(/driving\\/([^?]+)/)[1].split(';').map(x => x.split(',').map(Number)), c = line(p, .0009);
      return { routes: [{ distance: cumDist(c.map(x => [x[1], x[0]])).pop(), geometry: { coordinates: c }, legs: [{ steps: [] }] }] }; }
    return f0(u, o, t); };
  overpass = async q => { if (/highway/.test(String(q)) && /out skel/.test(String(q))) window.__n.op++; throw new Error('OpenStreetMap занят'); };
  lsSet('home', { name: 'Дом', ll: [31.95, 34.95] }); RO.bike = 'xc'; RO.mode = 'bike'; }"""
Q = "{ type: 'loop', from: 'home', km: 60, dir: 90, terrain: 'mixed', climb: 'any', diff: 'any' }"
ST = "({ st: Gen.st.built, n: { ...window.__n }, it: Gen.items.filter(x => x.kind === 'gen').map(x => ({ roads: !!x.roads, km: x.len / 1000 })), top: Gen.shown.length ? !!Gen.shown[0].roads : null, txt: document.getElementById('gen-list').innerText, head: document.getElementById('gen-st').innerText })"
async def main():
    url = serve(8420)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate(INIT)
        async def run(br, os_='ok', wait="Gen.st.built !== 'run'", tmo=60000, extra=''):
            await pg.evaluate(f"window.__br = '{br}'; window.__os = '{os_}'; window.__n = {{ br: 0, os: 0, op: 0 }}; {extra}; genRun({Q}); 0")
            await pg.wait_for_function(wait, timeout=tmo); await pg.wait_for_timeout(150); return await pg.evaluate(ST)
        r = await run('ok')
        check('1.1 the server answers: loops on trails, the second server not asked', len(r['it']) >= 8 and not any(x['roads'] for x in r['it']) and r['n']['os'] == 0 and 'только по дорогам' not in r['txt'], r)
        r = await run('busy')
        check('2.1 overloaded: three loops of about 60 km on roads', r['st'] == 'ok' and len(r['it']) == 3 and all(x['roads'] and 50 < x['km'] < 70 for x in r['it']), r)
        check('2.2 the card says it', r['txt'].count('сервер троп не ответил — построено только по дорогам') == 3, r['txt'][:300])
        check('2.3 the roads of the district are not downloaded', r['n']['op'] == 0, r['n'])
        r = await run('busy', 'fail')
        check('3.1 both servers down: a plain reason, no English', r['st'].startswith('err:') and 'сервер маршрутов сейчас перегружен' in r['txt'] and 'watchdog' not in r['txt'] + r['head'] and r['n']['op'] == 0, r)
        r = await run('late', wait="Gen.items.some(x => x.kind === 'gen')", tmo=22000, extra="window.__until = Date.now() + 19000")
        check('4.1 silent for 15 s: something to ride is already shown while the search goes on', r['st'] == 'run' and r['it'][0]['roads'], r)
        await pg.wait_for_function("Gen.st.built !== 'run'", timeout=60000); await pg.wait_for_timeout(150); r = await pg.evaluate(ST)
        check('4.2 it answers later: the loops on trails stand first', sum(not x['roads'] for x in r['it']) >= 5 and r['top'] is False, r)
        r = await run('slow1', extra='window.__k = 50')
        check('5.1 only two loops got through while it was busy: the failed ones are asked again', sum(not x['roads'] for x in r['it']) >= 4, r)
        # one answer missing in the other builders: Area / Via / to a place use genRoute
        r = await pg.evaluate("(async () => { window.__br = 'busy'; window.__n.op = 0; const a = await genRoute([[31.95, 34.95], [31.97, 35.0]], { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: 'bike' }, { quiet: true }); const n = window.__n.br, mem = { down: true }; await genRoute([[31.95, 34.95], [31.97, 35.0]], { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: 'bike' }, { quiet: true, mem }); return [a.roads, window.__n.br - n, window.__n.op]; })()")
        check('5.2 a single route: roads instead of nothing; a server that failed is not waited for again', r == [True, 0, 0], r)
        r = await pg.evaluate("(async () => { const f = routeVia; routeVia = async () => { const e = new Error('via1-position not mapped in existing datafile'); e.status = 400; throw e; }; const n = window.__n.os, o = { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: 'bike' }; let e0 = null; try { await genRoute([[31.95, 34.95], [31.97, 35.0]], o, { quiet: true }); } catch (e) { e0 = e.message; } routeVia = f; return [e0, window.__n.os - n]; })()")
        check('5.4 «no road near this point» is not a broken server: the point is moved, the second server not asked', 'not mapped' in (r[0] or '') and r[1] == 0, r)
        r = await pg.evaluate("(async () => { let e0 = null; try { await genRoute([[31.95, 34.95], [31.97, 35.0]], { bike: 'xc', terrain: 'mixed', engine: 'brouter', mode: 'bike' }, { quiet: true }); } catch (e) { e0 = e.message; } return [e0, window.__n.os]; })()")
        check('5.3 a chosen engine stays the chosen one', r[0] and 'watchdog' in r[0], r)
        # the planner's loop
        await pg.evaluate("Plan.wps = [{ ll: [31.95, 34.95], name: 'Дом' }]; document.getElementById('pl-fromgps').checked = false; document.getElementById('pl-loop-km').value = 60; window.__n = { br: 0, os: 0, op: 0 }; 0")
        r = await pg.evaluate("buildLoop().then(() => ({ n: window.__n, eng: document.getElementById('r-eng').textContent, km: Plan.route && cumDist(Plan.route.coords).pop() / 1000 }))")
        check('6.1 «Кольцо» in the planner: built on roads, said so, nothing downloaded', 'только по дорогам' in r['eng'] and r['n']['op'] == 0 and r['n']['os'] >= 1, r)
        check('6.2 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
