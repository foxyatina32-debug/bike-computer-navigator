# v222 (repeat audit of build 221, A–H): several open copies of the app and one restore, records with one id, the warning about another
# route engine kept with the route, work that is protected until it ends, the limit of requests, the restart log without locks,
# settings from outside, own sections that could not be read. Run: python3 tests/v222.py [part …]
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
READY = 'window.__appReady === true'
NOLOCKS = "Object.defineProperty(navigator, 'locks', { value: undefined, configurable: true });"
async def again(pg, ms=1200): await pg.reload(); await pg.wait_for_function(READY, timeout=30000); await pg.wait_for_timeout(ms)
async def tab(ctx, url, ms=1500):
    t = await ctx.new_page(); await t.goto(url); await t.wait_for_function(READY, timeout=30000); await t.wait_for_timeout(ms); return t
# records: «big» ones make several pieces of a restore
MK = """window.__mk = (tag, n, pts) => Array.from({ length: n }, (_, i) => ({ id: encodeURIComponent(tag).replace(/%/g, '') + i, name: tag + ' ' + i, created: 1000 + i, dist: 100, coords: Array.from({ length: pts }, (_, k) => [+(32 + i * .01 + k * .00001).toFixed(6), 34.9, 10]), wpts: [] }));
  window.__file = o => new File([JSON.stringify({ app: 'velokomp', ver: 2, rides: [], routes: [], ...o })], 'b.json');
  window.__names = async () => (await DB.allStrict('routes')).map(r => r.name).sort(); window.__left = () => DB.tx('kv', 'readonly', s => s.count(RS_STAGE())); window.__lease = () => DB.get('kv', RS.LEASE).then(x => !!x);
  window.__marks = []; { const m = Sync.mark; Sync.mark = function (st, id, d) { window.__marks.push(st + '~' + id); return m.call(this, st, id, d); }; }
  window.__try = p => p.then(r => ({ ok: true, ...r }), e => ({ ok: false, code: e.code || '', m: e.message })); 0"""
from urllib.parse import quote
ID = quote('один').replace('%', '')
def names(tag, n): return sorted(f'{tag} {i}' for i in range(n))

async def a(p, locks):
    url = serve(8461 + locks) + '?lang=ru'; b, ctx, pg, log = await open_app(p, url, Mocks()); w = 'with locks' if locks else 'without locks'
    if not locks: await ctx.add_init_script(NOLOCKS); await again(pg)
    t2 = await tab(ctx, url); await pg.evaluate(MK); await t2.evaluate(MK)
    for what, n, pts, port in [('one piece', 3, 20, 0), ('several pieces', 9, 15000, 1)]:
        await pg.evaluate("DB.tx('routes', 'readwrite', s => s.clear())"); await pg.evaluate("window.__marks = []; 0")
        # the first copy is held in the middle of its reading, its pieces already in the storage
        await pg.evaluate("""([n, pts]) => { window.__go = null; const L = __mk('один', n, pts), gate = new Promise(z => { window.__go = z; }); window.__stage = 0;
          window.__one = __try(restoreFrom(async item => { for (const x of L) { const q = item('routes', x); if (q) await q; } window.__stage = 1; await gate; return { app: 'velokomp', ver: 2 }; })); return 0; }""", [n, pts])
        await pg.wait_for_function('window.__stage === 1', timeout=30000); left = await pg.evaluate('__left()')
        r2 = await t2.evaluate("([n, pts]) => __try(restoreFile(__file({ routes: __mk('два', n, pts) })))", [n, pts])
        same = await pg.evaluate("__try(restoreFile(__file({ routes: __mk('три', 2, 5) })))")
        check(f'A {w}, {what}: the second copy and a second choice in the same one are refused at once, by reason', not r2['ok'] and r2['code'] == 'BUSY' and not same['ok'] and same['code'] == 'BUSY', (r2, same))
        t3 = await tab(ctx, url); l3 = await t3.evaluate("DB.tx('kv', 'readonly', s => s.count(RS_STAGE()))"); await t3.close()
        check(f'A {w}, {what}: a third copy that starts leaves the pieces of the first alone', l3 == left and (left >= 2 if port else left == 0), (left, l3))
        await pg.evaluate("window.__go(); 0"); r1 = await pg.evaluate('window.__one'); L = await pg.evaluate('__names()'); m = await pg.evaluate('window.__marks')
        check(f'A {w}, {what}: the storage holds exactly the first file, whole', r1['ok'] and r1['nt'] == n and L == names('один', n), (r1, L))
        check(f'A {w}, {what}: only the records really written are told to the account', sorted(m) == sorted(f'routes~{ID}{i}' for i in range(n)), m)
        r2 = await t2.evaluate("([n, pts]) => __try(restoreFile(__file({ routes: __mk('два', n, pts) })))", [n, pts]); L = await t2.evaluate('__names()')
        check(f'A {w}, {what}: afterwards the second file goes in, both whole, nothing left over', r2['ok'] and L == sorted(names('один', n) + names('два', n)) and await t2.evaluate('__left()') == 0 and not await t2.evaluate('__lease()'), (r2, L, await t2.evaluate('__left()')))
    # both at the very same moment
    await pg.evaluate("DB.tx('routes', 'readwrite', s => s.clear())")
    r = await asyncio.gather(*[t.evaluate("tag => __try(restoreFile(__file({ routes: __mk(tag, 6, 15000) })))", tag) for t, tag in ((pg, 'лево'), (t2, 'право'))]); L = await pg.evaluate('__names()')
    want = sorted((names('лево', 6) if r[0]['ok'] else []) + (names('право', 6) if r[1]['ok'] else []))
    check(f'A {w}: started at the same moment: what was said to be restored is there, and nothing else', (r[0]['ok'] or r[1]['ok']) and L == want, (r, L))
    # cancelled by a broken file; closed in the middle
    await pg.evaluate("DB.tx('routes', 'readwrite', s => s.clear())")
    r = await pg.evaluate("async () => { const t = await __file({ routes: __mk('битый', 9, 15000) }).text(); return __try(restoreFile(new File([t.slice(0, -40)], 'b.json'))); }")
    check(f'A {w}: a file cut short: refused, nothing written, nothing left', not r['ok'] and await pg.evaluate('__names()') == [] and await pg.evaluate('__left()') == 0 and not await pg.evaluate('__lease()'), r)
    t4 = await tab(ctx, url); await t4.evaluate(MK)
    await t4.evaluate("""() => { const L = __mk('закрыт', 9, 15000); window.__stage = 0; restoreFrom(async item => { for (const x of L) { const q = item('routes', x); if (q) await q; } window.__stage = 1; await new Promise(() => {}); }); return 0; }""")
    await t4.wait_for_function('window.__stage === 1', timeout=30000); await t4.close(run_before_unload=False); await pg.wait_for_timeout(600)
    if not locks: await pg.evaluate("DB.write(['kv'], async s => { const l = await idbRq(s('kv').get(RS.LEASE)); if (l) s('kv').put({ ...l, t: Date.now() - RS.STALE - 1000 }); })")
    r = await pg.evaluate("__try(restoreFile(__file({ routes: __mk('после', 4, 20) })))"); L = await pg.evaluate('__names()')
    check(f'A {w}: a copy closed in the middle: the next restore goes on, none of its pieces come in', r['ok'] and L == names('после', 4) and await pg.evaluate('__left()') == 0, (r, L))
    # the right taken away in the middle: a clear refusal, not a mixture
    r = await pg.evaluate("""async () => { const L = __mk('чужой', 3, 10); return __try(restoreFrom(async item => { for (const x of L) item('routes', x); await DB.write(['kv'], async s => { s('kv').put({ id: RS.LEASE, op: 'другой', life: 'x', t: Date.now() }); }); return { app: 'velokomp', ver: 2 }; })); }""")
    check(f'A {w}: the right taken over by another copy: refused, nothing written', not r['ok'] and 'в другой вкладке' in r['m'] and await pg.evaluate('__names()') == names('после', 4), r)
    check(f'A {w}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

R = "(id, name, x) => ({ id, name, created: 7, dist: 100, coords: [[32 + x, 34.9, 1], [32 + x, 34.91, 2], [32.01 + x, 34.92, 3]], wpts: [] })"
D = "(id, name, x, routeId) => ({ id, name, start: 1000, end: 2000 + Math.round(x * 1e4), dist: 100, movingMs: 900, type: 'bike', track: [[32 + x, 34.9, 1, 1000], [32 + x, 34.91, 2, 1500], [32.01 + x, 34.92, 3, 2000]], routeId })"
async def b_(p):
    b, ctx, pg, log = await open_app(p, serve(8463) + '?lang=ru', Mocks()); await pg.evaluate(MK); await pg.evaluate(f"window.__R = {R}; window.__D = {D}; 0")
    ALL = """async () => ({ t: (await DB.allStrict('routes')).map(r => [r.id, r.name]).sort(), d: (await DB.allStrict('rides')).map(r => [r.id, r.name, r.routeId]).sort() })"""
    clear = "(async () => { for (const s of ['routes', 'rides']) await DB.tx(s, 'readwrite', o => o.clear()); })()"
    def ok(r, extra=0):   # both routes and both rides are there, each ride names its own route
        t = {n: i for i, n in r['t']}; d = {x[1]: x for x in r['d']}
        return len(r['t']) == 2 + extra and len(r['d']) == 2 and {'Число', 'Текст'} <= set(t) and set(d) == {'По числу', 'По тексту'} and d['По числу'][2] == t['Число'] and d['По тексту'][2] == t['Текст']
    for far in (0, 1):
        for order in (0, 1):
            await pg.evaluate(clear); await pg.evaluate("window.__marks = []; 0")
            js = """async ([far, order]) => { const t = [__R(5, 'Число', 0), __R('5', 'Текст', .2)], d = [__D(9, 'По числу', 0, 5), __D('9', 'По тексту', .2, '5')]; if (order) { t.reverse(); d.reverse(); }
              const fill = far ? { ...__mk('между', 1, 45000)[0] } : null; const f = __file({ rides: d, routes: fill ? [t[0], fill, t[1]] : t }); return __try(restoreFile(f)); }"""
            r = await pg.evaluate(js, [far, order]); s1 = await pg.evaluate(ALL); m = set(await pg.evaluate("window.__marks")); r2 = await pg.evaluate(js, [far, order]); s2 = await pg.evaluate(ALL)
            nm = f"B 5 and «5» ({'different pieces' if far else 'one piece'}, {'text' if order else 'number'} first)"
            check(f'{nm}: both routes and both rides, each ride with its own route', r['ok'] and r['nt'] == 2 + far and r['nr'] == 2 and r.get('apart') == 2 and ok(s1, far), (r, s1))
            check(f'{nm}: the account is told the final ids; read again — the same records, none added', m == {'routes~' + x[0] for x in s1['t']} | {'rides~' + x[0] for x in s1['d']} and s2 == s1 and r2.get('apart') == 0, (m, s1, s2, r2))
            # what the ids give does not depend on the order
            if order == 0: first = s1
            else: check(f'{nm}: the same ids as in the other order', s1 == first, (first, s1))
    # a phone that already has something under this id
    for kind in ('5', 'Число'):
        await pg.evaluate(clear); await pg.evaluate("k => DB.raw.put('routes', k === '5' ? __R('5', 'Мой старый', .5) : __R('5', 'Число', 0))", kind)
        r = await pg.evaluate("async () => __try(restoreFile(__file({ routes: [__R(5, 'Число', 0), __R('5', 'Текст', .2)] })))"); s = await pg.evaluate(ALL); await pg.evaluate("async () => __try(restoreFile(__file({ routes: [__R('5', 'Текст', .2), __R(5, 'Число', 0)] })))"); s2 = await pg.evaluate(ALL)
        want = sorted(['Число', 'Текст'] + (['Мой старый'] if kind == '5' else []))
        check(f'B a phone with another «5» ({kind}): nothing on it is lost, nothing twice', sorted(x[1] for x in s['t']) == want and s2 == s, (r, s, s2))
    # the same record: kept once, a renamed one is put back as in the copy
    await pg.evaluate(clear); r = await pg.evaluate("async () => __try(restoreFile(__file({ routes: [__R(5, 'Тот же', 0), __R('5', 'Тот же', 0)] })))"); s = await pg.evaluate(ALL)
    await pg.evaluate("DB.raw.put('routes', __R('5', 'Переименован', 0))"); await pg.evaluate("async () => restoreFile(__file({ routes: [__R('5', 'Тот же', 0)] }))"); s2 = await pg.evaluate(ALL)
    check('B one record twice in the file: once in the phone; the copy brings back the old name, not a double', r['nt'] == 1 and s['t'] == [['5', 'Тот же']] == s2['t'], (r, s, s2))
    # the same rule for the ids of an older build at the start
    await pg.evaluate(clear); await pg.evaluate("(async () => { for (const r of [__R(5, 'Число', 0), __R('5', 'Текст', .2)]) await DB.tx('routes', 'readwrite', o => o.put(r)); for (const r of [__D(9, 'По числу', 0, 5), __D('9', 'По тексту', .2, '5')]) await DB.tx('rides', 'readwrite', o => o.put(r)); })()")
    await again(pg); s = await pg.evaluate(ALL); check('B ids of an older build at the start: by the same rule, the rides follow their routes', ok(s), s); await pg.evaluate(MK); await pg.evaluate(f"window.__R = {R}; window.__D = {D}; 0")
    await pg.evaluate("async () => restoreFile(__file({ rides: [__D(9, 'По числу', 0, 5), __D('9', 'По тексту', .2, '5')], routes: [__R(5, 'Число', 0), __R('5', 'Текст', .2)] }))"); check('B … and the old copy after it adds nothing', await pg.evaluate(ALL) == s, await pg.evaluate(ALL))
    check('B no JS errors', not errs(log), errs(log)[:3]); await b.close()

W = 'построено только по дорогам'
async def c(p):
    b, ctx, pg, log = await open_app(p, serve(8464) + '?lang=ru', Mocks())
    LINE = [[31.95 + i * .0005, 34.95 + i * .0008, 20] for i in range(40)]
    await pg.evaluate("l => { Plan.cand = { name: 'Кольцо на восток', coords: l, engine: 'OSRM · велосипед, длинное имя источника', roads: true }; return document.getElementById('r-save').onclick(); }", LINE)
    await again(pg); rec = await pg.evaluate("DB.allStrict('routes').then(l => l[0])"); check('C the mark is kept as data, the short label is not mixed with it', rec.get('eng') == {'roads': True} and '⚠' not in rec['source'], rec.get('eng'))
    CARD = "(() => { const w = document.getElementById('nr-pv-w'); return { w: w.hidden ? '' : w.textContent, fit: w.scrollWidth <= w.clientWidth + 1 && getComputedStyle(w).textOverflow !== 'ellipsis', s: document.getElementById('nr-pv-s').textContent }; })()"
    await pg.evaluate("showTab('routes'); routeSeg('mine'); renderRoutes()"); await pg.wait_for_timeout(600); t = await pg.evaluate("document.getElementById('rt-list').textContent"); check('C the list says it whole', W in t, t[:200])
    await pg.evaluate("document.querySelector('#rt-list [data-see]').click()"); await pg.wait_for_timeout(500); s = await pg.evaluate(CARD); check('C after a reload the card says it whole', W in s['w'] and s['fit'] and '⚠' not in s['s'], s)
    await pg.evaluate("document.getElementById('nr-pv-rev').click()"); await pg.wait_for_timeout(500); s = await pg.evaluate(CARD); check('C «Обратно» on the card: still there', W in s['w'], s)
    async def start(name, js):
        await pg.evaluate("Nav.stop(); window.__lastToasts = ''; 0"); await pg.evaluate(js); await pg.wait_for_timeout(900)
        r = await pg.evaluate("({ nav: !!Nav.route, t: window.__lastToasts, eng: Nav.route && Nav.route.eng, an: (lsGet('activeNav', null) || {}).eng })"); check(f'C {name}: said at the start, kept with the navigation', r['nav'] and W in r['t'] and r['eng'] == r['an'] == {'roads': True}, r)
    await start('from the card', "document.getElementById('nr-pv-go').click()")
    GET = "DB.allStrict('routes').then(l => { RI.menu = l[0]; %s; return 0; })"
    for nm, how in (('▶ from the menu', "routeGo(l[0], 'go')"), ('⇆ from the menu', "routeGo(l[0], 'rev')"), ('own start', "routeGo(l[0], 'own')")): await start(nm, GET % how)
    for sel, nm in (('[data-nav]', '▶ in the list'), ('[data-rev]', '⇆ in the list')): await start(nm, f"document.querySelector('#rt-list {sel}').click()")
    # the restart in the middle of it
    await pg.evaluate("Nav.stop(); 0"); await pg.evaluate(GET % "routeGo(l[0], 'go')"); await pg.wait_for_timeout(500); await again(pg, 2500)
    r = await pg.evaluate("({ open: !document.getElementById('ask-resume').hidden, src: document.getElementById('rs-src').textContent })"); check('C «Продолжить этот маршрут» after a restart says it', r['open'] and W in r['src'], r)
    await pg.evaluate("document.getElementById('rs-cont').click()"); await pg.wait_for_timeout(500); check('C … and the route that goes on keeps it', await pg.evaluate("[Nav.route.eng, lsGet('activeNav', {}).eng]") == [{'roads': True}] * 2, await pg.evaluate("Nav.route.eng")); await pg.evaluate("Nav.stop(); 0")
    await pg.evaluate("DB.allStrict('routes').then(l => openRouteInfo(l[0].id, 'routes'))"); await pg.wait_for_timeout(600); check('C the page of the route says it', W in await pg.evaluate("(document.getElementById('ri-warn') || {}).textContent || ''"))
    # out and in again: GPX, a link, the copy
    await pg.evaluate("window.__f = null; navigator.canShare = () => true; navigator.share = async x => { window.__f = x.files ? await x.files[0].text() : null; }; showTab('routes'); routeSeg('mine'); 0"); await pg.wait_for_timeout(300)
    await pg.evaluate("document.querySelector('#rt-list [data-gpx]').click()"); await pg.wait_for_timeout(500); g = await pg.evaluate("window.__f"); check('C the GPX says it in words and as data', W in g and 'velobanda' not in g[:5] and '<extensions>' in g, g[:500])
    await pg.evaluate("g => openRouteFiles([new File([g], 'назад.gpx')])", g); await pg.wait_for_timeout(900); r = await pg.evaluate("DB.allStrict('routes').then(l => l.map(x => [x.source, x.eng]))")
    check('C the GPX read back: marked again', ['Файл: назад.gpx', {'roads': True}] in r, r)
    h = await pg.evaluate("DB.allStrict('routes').then(l => routeLink('По ссылке', l[0].coords, l[0]))"); await pg.goto(h.replace('#', '?lang=ru&again=1#', 1)); await pg.wait_for_function(READY, timeout=30000); await pg.wait_for_timeout(2500)
    r = await pg.evaluate("DB.allStrict('routes').then(l => (l.find(x => x.name === 'По ссылке') || {}).eng)"); s = await pg.evaluate(CARD); check('C a route from a link: marked, the card says so', r == {'roads': True} and W in s['w'], (r, s))
    r = await pg.evaluate("(async () => { const f = await makeBackupFile(); await DB.tx('routes', 'readwrite', s => s.clear()); await restoreFile(f); return (await DB.allStrict('routes')).map(x => x.eng); })()"); check('C the copy and back: every one is marked', len(r) == 3 and all(x == {'roads': True} for x in r), r)
    # a route saved by build 221 (words in «source»), and marks that are not marks
    r = await pg.evaluate("l => { const o = { id: 'x', name: 'ст', coords: l, source: 'Построенный: OSRM · ⚠ сервер троп не ответил — построено только по дорогам' }; return [engWarn(o), engSrc(o.source), engWarn(fixRec({ ...o, source: 'Файл: a.gpx', eng: { roads: 'x', sub: 5, other: {}, zzz: 1 } })), fixRec({ id: 'x', eng: [1] }).eng === undefined]; }", LINE)
    check('C a route saved by build 221 still says it; nonsense from a file is dropped', W in r[0] and r[1] == 'Построенный: OSRM' and r[2] == '' and r[3], r)
    check('C no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def de(p):
    b, ctx, pg, log = await open_app(p, serve(8465) + '?lang=ru', Mocks()); await pg.evaluate("window.__re = 0; ReloadGate.reload = () => { window.__re++; }; 0")
    r = await pg.evaluate("""(async () => { const o = {}, real = Date.now, t0 = real(); let sh = 0; Date.now = () => real() + sh; try {
      const end = Busy.on('job', 'импорт тренировок', 900000); sh = 40 * 60000; o.imp = ReloadGate.why('update'); o.go = await ReloadGate.go('sync', {}); o.said = ErrLog.list().filter(e => e.m.includes('импорт тренировок')).length; ReloadGate.why('update'); end(); o.free = ReloadGate.why('update');
      const e2 = Busy.on('search', 'построение маршрута'); sh += 30 * 60000; o.plan = ReloadGate.why('manual'); e2();
      Gen.st = { built: 'run' }; Gen.t0 = t0; o.find = ReloadGate.why('update'); Gen.st = {}; o.free2 = ReloadGate.why('update'); } finally { Date.now = real; } o.re = window.__re; ReloadGate.want.clear(); return o; })()""")
    check('D an import of 40 minutes, a long building and a long search still hold every restart; one line in the journal', r['imp'] == r['go'] == 'job' and r['plan'] == r['find'] == 'search' and r['said'] == 1 and r['re'] == 0 and r['free'] is None and r['free2'] is None, r)
    r = await pg.evaluate("""(async () => { const o = {}, P = Ride.persist; window.__re = 0; let end; Ride.persist = async () => { end = Busy.on('job', 'начато в это время'); }; o.a = await ReloadGate.go('sync', { delay: 5 }); end(); Ride.persist = P;
      const q = ReloadGate.go('restore', { delay: 300 }); const e2 = Busy.on('job', 'во время ожидания'); o.b = await q; e2(); o.re = window.__re; ReloadGate.want.clear(); return o; })()""")
    check('D work that starts while the restart is being prepared cancels it', r == {'a': 'job', 'b': 'job', 're': 0}, r)
    r = await pg.evaluate("""(async () => { const w = ms => new Promise(z => setTimeout(z, ms)), o = { live: 0, top: 0 }, ends = [];
      const hung = () => { o.live++; o.top = Math.max(o.top, o.live); return new Promise(z => ends.push(() => { o.live--; z(1); })); };   // does not react to the stop
      const a = new AbortController(), t = Date.now(), L = [0, 1, 2, 3, 4, 5].map(() => rqRun(a.signal, hung).catch(e => e.code)); await w(30); a.abort(); o.codes = await Promise.all(L); o.ms = Date.now() - t;
      const c = new AbortController(), M = [0, 1, 2, 3, 4].map(() => rqRun(c.signal, hung).catch(e => e.code)); await w(10600); o.held = [o.live, RQ.run, RQ.q.length];
      ends.splice(0, 4).forEach(f => f()); await w(50); o.next = [o.live, RQ.run, RQ.q.length]; while (o.live || RQ.q.length) { ends.splice(0).forEach(f => f()); await w(20); } await Promise.all(M); o.end = [RQ.run, RQ.q.length]; return o; })()""")
    check('E six stopped: the answer is at once; work that does not react keeps its place — never more than 4 at a time', r['codes'] == ['CANCELLED'] * 6 and r['ms'] < 1000 and r['top'] == 4 and r['held'] == [4, 4, 5], r)
    check('E the places come back when the work has really ended, the queue goes on', r['next'] == [4, 4, 1] and r['end'] == [0, 0], r)
    r = await pg.evaluate("""(async () => { const w = ms => new Promise(z => setTimeout(z, ms)), a = new AbortController(); let read; const p = rqRun(a.signal, async () => { await w(20); await new Promise(z => { read = z; }); throw new Error('поздно'); }).catch(e => e.code); await w(60); a.abort(); const code = await p, held = RQ.run; read(); await w(20); return [code, held, RQ.run]; })()""")
    check('E stopped while the answer is being read: the same', r == ['CANCELLED', 1, 0], r)
    check('D, E no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def f(p):
    L = "Life.list().map(e => e.why)"
    for i, (nm, init) in enumerate([('no locks', NOLOCKS), ('locks.query refuses', "if (window.LockManager) LockManager.prototype.query = () => Promise.reject(new Error('нет'));"), ('locks.query never answers', "if (window.LockManager) LockManager.prototype.query = () => new Promise(() => {});")]):
        url = serve(8466 + i) + '?lang=ru'; b, ctx, pg, log = await open_app(p, url, Mocks()); await ctx.add_init_script(init); await again(pg, 4500); await pg.evaluate("Life.clear(); Life.beat()")
        t2 = await tab(ctx, url, 10500); r = await t2.evaluate("({ w: Life.list().map(e => e.why), n: Object.keys(Life.all()).length })"); check(f'F {nm}: a second copy next to a living one writes nothing about it', r == {'w': [], 'n': 2}, r)
        await t2.evaluate("Life.clear()"); await t2.reload(); await t2.wait_for_function(READY, timeout=30000); await t2.wait_for_timeout(10500); r = await t2.evaluate(L); check(f'F {nm}: a copy opened again says so itself', r in (['reload'], ['bg']), r)
        # a record nobody answers for: no proof — not called a crash
        await t2.evaluate("(() => { Life.clear(); const m = Life.all(); m.zz = { id: 'zz', t: Date.now() - 4000, vis: 'visible', closed: false, ctx: 'карта', build: APP_BUILD }; localStorage.setItem(Life.K, JSON.stringify(m)); Life.settle(APP_BUILD); })()"); await t2.wait_for_timeout(9500)
        r = await t2.evaluate("({ w: Life.list().map(e => e.why), l: Life.list().map(e => Life.line(e)).join(), zz: !!Life.all().zz })"); check(f'F {nm}: a record without an owner: «not known», never «fell over»', r['w'] == ['unknown'] and 'сбой' not in r['l'] and not r['zz'], r)
        if i == 0:   # with locks: a page that fell over gives its lock back later than one that was closed (seen on a slow computer)
            r = await t2.evaluate("""(async () => { Life.clear(); const m = Life.all(), now = Date.now(); m.c1 = { id: 'c1', t: now - 2000, vis: 'visible', closed: true, build: APP_BUILD }; m.c2 = { id: 'c2', t: now - 1500, vis: 'visible', closed: false, build: APP_BUILD }; localStorage.setItem(Life.K, JSON.stringify(m));
              const h = Life.held; let k = 0; Life.held = async () => new Set(Object.keys(Life.all()).filter(x => x !== 'c1' && !(x === 'c2' && k >= 2)).map(x => 'velo-life:' + x).concat((k++, []))); await Life.settle(APP_BUILD); Life.held = h; return [Life.list().map(e => e.why), Object.keys(Life.all()).filter(x => x[0] === 'c' && x.length === 2)]; })()"""); check('F a crash seen a moment after another copy was closed is written down too', r == [['crash', 'reload'], []], r)
        check(f'F {nm}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def g(p):
    b, ctx, pg, log = await open_app(p, serve(8469) + '?lang=ru', Mocks()); await pg.evaluate(MK); await pg.evaluate("ReloadGate.go = async () => null; S.weight = 80; S.theme = 'md'; S.voice = false; saveS(); lsSet('routeOpts', { ...RO, bike: 'trail' }); lsSet('nearLen', 2); 0")
    ls = {'auditUnknown': '"x"', 'settings': json.dumps({'auditUnknown': 1, 'weight': 9000, 'theme': 'evil', 'voice': 'yes', 'dayKm': 70, 'dl': {'pick': True, 'zzz': 1}, 'constructor': 1}), 'genQ': '{"type":"bad","km":-10}', 'routeOpts': '{"bike":"ship","terrain":"off","zzz":1}', 'nearLen': '9', 'base': '"нет"', 'overs': '["ihm_ov_mtb","zzz"]', 'vcLang': '"xx"'}
    await pg.evaluate("window.__lastToasts = ''; 0"); await pg.set_input_files('#bk-file', files=[{'name': 'b.json', 'mimeType': 'application/json', 'buffer': json.dumps({'app': 'velokomp', 'ver': 2, 'rides': [], 'routes': [], 'ls': ls}).encode()}]); await pg.wait_for_timeout(4300)
    r = await pg.evaluate("({ t: window.__lastToasts, un: localStorage.getItem('velo:auditUnknown'), s: JSON.parse(localStorage.getItem('velo:settings')), q: localStorage.getItem('velo:genQ'), ro: lsGet('routeOpts', {}), nl: lsGet('nearLen', 0), base: lsGet('base', ''), ov: localStorage.getItem('velo:overs'), vc: localStorage.getItem('velo:vcLang') })"); s = r['s']
    check('G unknown settings are not taken in, their number is said', r['un'] is None and 'auditUnknown' not in s and 'constructor' not in s and 'zzz' not in r['ro'] and 'езнакомых настроек пропущено: 4' in r['t'], r)
    check('G values out of range: the ones on the phone stay, the good ones of the copy come in, said how many', s.get('weight') == 80 and s.get('theme') == 'md' and s.get('voice') is False and s.get('dayKm') == 70 and r['ro']['bike'] == 'trail' and r['ro']['terrain'] == 'off' and r['q'] is None and r['nl'] == 2 and r['base'] != 'нет' and 'zzz' not in (r['ov'] or '') and r['vc'] is None and 'овреждённых настроек в копии: 11' in r['t'], r)
    r = await pg.evaluate("(async () => { const got = {}; await Sync.apply('ls~all', { auditUnknown: '1', settings: '{\"weight\":1,\"auditUnknown\":2,\"dayKm\":50}' }, new Map(), got); const s = JSON.parse(localStorage.getItem('velo:settings')); return [localStorage.getItem('velo:auditUnknown'), s.weight, s.dayKm, 'auditUnknown' in s]; })()")
    check('G the same from the account', r == [None, 80, 50, False], r)
    r = await pg.evaluate("""(async () => { const bad = [], F = { type: 'loop', km: 30, dir: null, terrain: 'mixed', climb: 'any', diff: 'any' }; for (const t of ['any', 'loop', 'one', 'tohome', 'topt', 'viapt']) if (lsClean('genQ', JSON.stringify({ ...F, type: t, to: [32, 34], dest: { ll: [32, 34], name: 'x' }, destName: 'x', short: true })).bad) bad.push(t);
      const x = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i).replace(/^velo:/, ''); if (BK_SKIP.includes(k) || !localStorage.key(i).startsWith('velo:')) continue; const c = lsClean(k, localStorage.getItem('velo:' + k)); if (c.bad || c.unk) x[k] = c; } for (const [k, v] of [['base', 'mb:моя карта'], ['settings', { mdVariant: 'b', theme: 'md' }]]) { const c = lsClean(k, JSON.stringify(v)); if (c.bad || c.unk) x['*' + k] = c; } return { bad, x }; })()""")
    check('G everything the app itself writes passes', r == {'bad': [], 'x': {}}, r)
    # a storage that is taken by another copy: said, and it goes on by itself
    r = await pg.evaluate("""(async () => { window.__lastToasts = ''; const open = indexedDB.open.bind(indexedDB); let real; const fake = {}; IDBFactory.prototype.open = function (...a) { const r = {}; real = () => { const q = open(...a); q.onsuccess = () => { r.result = q.result; r.onsuccess(); }; q.onerror = () => { r.error = q.error; r.onerror(); }; }; setTimeout(() => r.onblocked(), 10); return r; };
      const P = IDBFactory.prototype; DB.lose(); const got = DB.allStrict('routes').then(l => l.length); await new Promise(z => setTimeout(z, 2200)); const t = window.__lastToasts; P.open = window.__open0; real(); return [t, await got]; })()""") if await pg.evaluate("window.__open0 = IDBFactory.prototype.open, 1") else None
    check('R06 the storage is held by another copy: said what to do, the reading goes on when it is free', 'занята другой вкладкой' in r[0] and r[1] == 0, r)
    check('G no JS errors', not errs(log), errs(log)[:3]); await b.close()

WAY = "(id, x) => ({ id, coords: [[32.09 + x, 34.88], [32.091 + x, 34.881]], len: 140, at: 1 })"
FAIL = "window.__get0 = IDBObjectStore.prototype.get; IDBObjectStore.prototype.get = function (k) { if (String(k).startsWith('myWays')) { const r = window.__get0.call(this, k); const t = this.transaction; const e = new DOMException('сбой чтения', 'UnknownError'), f = {}; setTimeout(() => { }, 0); queueMicrotask(() => { try { f.error = e; Object.defineProperty(f, 'result', { get() { throw e; } }); } catch {} }); r.onsuccess = r.onerror = null; r.addEventListener('success', () => { f.onerror ? f.onerror() : t.abort(); }); return f; } return window.__get0.call(this, k); }; 0"
OKAY = "IDBObjectStore.prototype.get = window.__get0; 0"
async def h(p):
    url = serve(8470) + '?lang=ru'; b, ctx, pg, log = await open_app(p, url, Mocks()); await pg.evaluate(MK); await pg.evaluate(f"window.__W = {WAY}; 0"); INB = "DB.tx('kv', 'readonly', s => s.get('myWays')).then(v => ((v || {}).ways || []).map(w => w.id))"
    # through the transaction itself: a failing get rejects as the storage would
    await pg.evaluate("(async () => { await NewWays.init(); NewWays.ways.push(__W('old1', 0)); await NewWays.store(); })()")
    await pg.evaluate("NewWays.inited = false; NewWays.ways = []; NewWays.known = new Set(); 0"); await pg.evaluate(FAIL)
    r = await pg.evaluate("(async () => ({ i: await NewWays.init(), f: NewWays.inited, res: await __try(restoreFile(__file({ routes: __mk('р', 2, 5), myWays: [__W('new1', .1)] }))) }))()"); await pg.evaluate(OKAY)
    n = await pg.evaluate("__names()"); check('H the sections cannot be read: not «ready», the restore is refused whole, by reason', r['i'] is False and r['f'] is False and not r['res']['ok'] and 'участки' in r['res']['m'].lower() and n == [], (r, n))
    check('H … the section on the phone is still there', await pg.evaluate(INB) == ['old1'], await pg.evaluate(INB))
    r = await pg.evaluate("__try(restoreFile(__file({ routes: __mk('р', 2, 5), myWays: [__W('new1', .1)] })))"); check('H tried again when it reads: joined, both are there', r['ok'] and r['nw'] == 1 and await pg.evaluate(INB) == ['old1', 'new1'], (r, await pg.evaluate(INB)))
    # another copy of the app adds one between the reading and the commit
    t2 = await tab(ctx, url); await t2.evaluate(f"window.__W = {WAY}; 0")
    await pg.evaluate("window.__stage = 0; window.__one = __try(restoreFrom(async item => { await NewWays.init(); window.__stage = 1; await new Promise(z => { window.__go = z; }); return { app: 'velokomp', ver: 2, myWays: [__W('copy1', .2)] }; })); 0"); await pg.wait_for_function('window.__stage === 1')
    await t2.evaluate("(async () => { await NewWays.init(); NewWays.ways.push(__W('tab2', .3)); await NewWays.store(); })()"); await pg.evaluate("window.__go(); 0"); r = await pg.evaluate("window.__one"); L = await pg.evaluate(INB)
    check('H a section added in another copy just before the commit is kept', r['ok'] and sorted(L) == sorted(['old1', 'new1', 'tab2', 'copy1']), (r, L))
    # saving and removing in one copy keep what the other did
    await t2.evaluate("(async () => { NewWays.ways.push(__W('more1', .4)); await NewWays.store(); await NewWays.remove('old1'); })()"); await pg.evaluate("(async () => { NewWays.ways.push(__W('tab1', .5)); await NewWays.store(); })()"); L = await pg.evaluate(INB)
    check('H saving and removing in two copies: nothing of the other one is lost or comes back', sorted(L) == sorted(['new1', 'tab2', 'copy1', 'more1', 'tab1']), L)
    # a save that fails: said, the question comes again
    await pg.evaluate("NewWays.inited = false; window.__lastToasts = ''; 0"); await pg.evaluate(FAIL)
    r = await pg.evaluate("(async () => { NewWays.ask = { coords: [[32.2, 34.8], [32.21, 34.81]], len: 900 }; await NewWays.answer(true); return { t: window.__lastToasts, again: !!NewWays.ask && !document.getElementById('ask-nw').hidden }; })()"); await pg.evaluate(OKAY)
    check('H a section that was not saved: said, asked again', 'попробуйте ещё раз' in r['t'] and r['again'], r)
    await pg.evaluate("NewWays.answer(true)"); L2 = await pg.evaluate(INB); check('H … saved at the second try, the others are there', len(L2) == 6 and set(L) < set(L2), L2)
    # the change of the account: nothing is written over when it cannot be read
    await pg.evaluate("lsSet('syncOwn', { 'kv~myWays': 'A' }); 0"); await pg.evaluate(FAIL); r = await pg.evaluate("waysSwap('B').then(() => 'ok', () => 'err')"); await pg.evaluate(OKAY); check('H another account while the sections cannot be read: stopped, they are all there', r == 'err' and len(await pg.evaluate(INB)) == 6, r)
    r = await pg.evaluate("(async () => { await waysSwap('B'); const a = [((await DB.get('kv', 'myWays@A')) || {}).ways.length, !!(await DB.get('kv', 'myWays'))]; await waysSwap('A'); return [...a, (await DB.get('kv', 'myWays')).ways.length]; })()"); check('H … and put aside and brought back when it reads', r == [6, False, 6], r)
    # R05: the copy reads the routes a few at a time too
    r = await pg.evaluate("(async () => { const g = IDBObjectStore.prototype.getAll, n = []; IDBObjectStore.prototype.getAll = function (q, k) { n.push([this.name, k || 0]); return g.apply(this, arguments); }; const f = await makeBackupFile(); IDBObjectStore.prototype.getAll = g; const d = JSON.parse(await f.text()); return { n, t: d.routes.length, w: d.myWays.length }; })()")
    check('R05 the copy reads rides and routes a few at a time', {x[0] for x in r['n']} == {'rides', 'routes'} and all(0 < x[1] <= 25 for x in r['n']) and r['t'] == 2 and r['w'] == 6, r)
    check('H no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def ui(p):   # what the older tests in the new view showed: cut words, a button over a name, small targets
    NM = 'Кольцо на восток через лес и вдоль ручья'
    for i, (new, w, h_) in enumerate([(0, 320, 568), (0, 390, 844), (1, 320, 568), (1, 390, 844)]):
        b, ctx, pg, log = await open_app(p, serve(8471 + i) + '?lang=ru', Mocks(), viewport=(w, h_), old=not new, storage=[['velo:ui2force', 'true']] if new else None); v = f"{'new' if new else 'old'} view, {w} px"
        r = await pg.evaluate("(() => { const e = document.getElementById('hello'); e.innerHTML = '<i>🌇</i><span><b>Добрый вечер!</b><small>Хорошей поездки!</small></span>'; e.hidden = false; const a = e.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(e.querySelector('b')); const q = t.getBoundingClientRect(); e.hidden = true; return [Math.round(q.right), Math.round(a.right)]; })()")
        check(f'UI {v}: the greeting stays inside its card', 0 < r[0] <= r[1], r)
        await pg.evaluate("n => DB.put('routes', { id: 'a', name: n, created: 1, dist: 12900, asc: 39, source: 'Построенный: OSRM', eng: { roads: true }, coords: Array.from({ length: 40 }, (_, i) => [32 + i * .002, 34.9, 20]), wpts: [] }).then(() => { showTab('routes'); routeSeg('mine'); })", NM); await pg.wait_for_timeout(900)
        r = await pg.evaluate("(() => { const it = document.querySelector('#rt-list .rtit'), R = e => e.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(it.querySelector('.t')); const q = [...t.getClientRects()], B = [...it.querySelectorAll('.a button')].map(R), I = R(it); return { over: B.filter(x => q.some(y => x.left < y.right && x.right > y.left && x.top < y.bottom && x.bottom > y.top)).length, n: B.length, in: B.every(x => x.left >= I.left && x.right <= I.right + 1), hit: B.some((x, i) => i && x.left < B[i - 1].right) }; })()")
        check(f'UI {v}: a route in the list: no button over its name, all inside, none over another', r == {'over': 0, 'n': 3, 'in': True, 'hit': False}, r)
        if new:
            await pg.evaluate("showTab('rec'); Ride.start()"); await pg.wait_for_timeout(1000)
            r = await pg.evaluate("(() => { const $1 = q => document.querySelector(q), R = q => $1(q).getBoundingClientRect(), a = $1('#u2-at'), u = R('#u2-up'), x = u.left + u.width / 2, at = y => { const h = document.elementFromPoint(x, y); return !!h && !!h.closest('#u2-up'); }; return { credit: a.scrollWidth <= a.clientWidth && a.scrollHeight <= a.clientHeight + 1 && a.textContent.includes('OpenStreetMap') && R('#u2-at').bottom <= innerHeight, up: at(u.top - 5) && at(u.bottom + 5), gap: Math.round(R('#u2-stop').left - R('#u2-pause').right) }; })()")
            check(f'UI {v}: the credit of the map is whole; the grip answers a finger 44 px tall; ■ apart from ❚❚', r['credit'] and r['up'] and r['gap'] >= 10, r)
        check(f'UI {v}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def main():
    parts = {'a/1': lambda p: a(p, 1), 'a/0': lambda p: a(p, 0), 'b': b_, 'c': c, 'de': de, 'f': f, 'g': g, 'h': h, 'ui': ui}
    async with async_playwright() as p:
        for k in sys.argv[1:] or parts: await parts[k](p)
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
