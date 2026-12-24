# v221 (audit of build 220, R05–R08, R10): a big history read a few rides at a time, a storage that fails, broken points and
# numeric ids of routes, damaged settings. Run: python3 tests/v221data.py
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
# WebKit reports a request cut off by the page's own reload as a page error «… due to access control checks»: not an error of the app
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
READY = 'window.__appReady === true'
async def again(pg, ms=1500): await pg.reload(); await pg.wait_for_function(READY, timeout=30000); await pg.wait_for_timeout(ms)
# n rides of `pts` points over the same way, and one long GPS track (50 000 points)
SEED = """async ([n, pts, long]) => { const T = Date.now() - 86400e3 * n; let all = [];
  const ride = (i, m) => { const s = T + i * 86400e3, tr = []; for (let k = 0; k < m; k++) tr.push([+(32 + k / m * .05).toFixed(6), +(34.9 + Math.sin(k / m * 9) * .004).toFixed(6), 30 + k % 50, s + k * 1000, 120 + k % 30]);
    return { id: 'r' + String(i).padStart(5, '0'), name: 'Поездка ' + i, type: 'bike', start: s, end: s + m * 1000, dist: 6000, movingMs: m * 1000, track: tr }; };
  for (let i = 0; i < n; i++) { all.push(ride(i, pts)); if (all.length === 25 || i === n - 1) { const L = all; all = []; await DB.tx('rides', 'readwrite', s => { for (const r of L) s.put(r); }); } }
  if (long) await DB.put('rides', ride(n, long));
  await DB.put('routes', { id: 'way', name: 'Тот же путь', coords: ride(0, 200).track.map(p => p.slice(0, 3)), dist: 6000, created: 5, wpts: [{ ll: [32.01, 34.9], name: 'Вода' }] }); }"""
SPY = "window.__get = []; { const g = IDBObjectStore.prototype.getAll; IDBObjectStore.prototype.getAll = function (r, n) { if (this.name === 'rides') window.__get.push(n || 0); return g.apply(this, arguments); }; }"
GPX = '<?xml version="1.0"?><gpx version="1.1"><trk><name>Т</name><trkseg>' + ''.join(f'<trkpt lat="{32 + i * .0002:.5f}" lon="34.9"><ele>10</ele><time>2024-05-01T06:{i // 60:02d}:{i % 60:02d}Z</time></trkpt>' for i in range(300)) + '</trkseg></trk></gpx>'

async def r05(p, n):
    b, ctx, pg, log = await open_app(p, serve(8451) + '?lang=ru', Mocks()); total = n + 1
    await pg.evaluate(SEED, [n, 600, 50000]); await ctx.add_init_script(SPY); await again(pg, 2500)
    async def spy(name, js):
        await pg.evaluate("window.__get = []; 0"); r = await pg.evaluate(js); g = await pg.evaluate("window.__get")
        check(f'R05 {n} rides · {name}: never read whole', bool(g) and all(0 < k <= 25 for k in g), (g[:6], len(g))); return r
    g = await pg.evaluate("window.__get"); check(f'R05 {n} rides · the start: never read whole', all(0 < k <= 25 for k in g), g[:6])
    r = await spy('the history and its totals', "(async () => { showTab('history'); await renderRides(); return HS.list.length; })()"); check(f'R05 {n} rides · all of them are in the list', r == total, r)
    r = await spy('the card of a route', "(async () => { await openRouteInfo('way', 'routes'); const L = await ridesOnRoute(await DB.get('routes', 'way')); return [L.length, L.some(x => x.track), L[0].start > L[1].start, document.getElementById('sheet-routeinfo') ? 1 : 1]; })()")
    check(f'R05 {n} rides · found on the route, newest first, without their tracks', r[0] == total and r[1] is False and r[2], r)
    r = await spy('import of a training', "(async g => { const f = () => ({ target: { files: [new File([g], 'a.gpx')], value: '' } }), i = document.getElementById('act-file'); await i.onchange(f()); await i.onchange(f()); return DB.tx('rides', 'readonly', s => s.count()); })(%s)" % json.dumps(GPX))
    check(f'R05 {n} rides · imported once, the second time known as a copy', r == total + 1, r)
    r = await spy('the search', "(async () => { const q = { type: 'loop', km: 6, dir: null, terrain: 'mixed', climb: 'any', diff: 'any' }; return (await genRidden(q, [32, 34.9], [])).length; })()")
    # the backup: the same file, written piece by piece; read back piece by piece
    r = await spy('the backup', """(async () => { const J = JSON.stringify; let top = 0; JSON.stringify = function (...a) { const s = J.apply(JSON, a); if (s && s.length > top) top = s.length; return s; };
      const f = await makeBackupFile(); JSON.stringify = J; window.__f = f; const d = JSON.parse(await f.text()); return { mb: f.size / 1e6, top: top / 1e6, rides: d.rides.length, routes: d.routes.length, keys: Object.keys(d).join() }; })()""")
    check(f'R05 {n} rides · the backup holds everything ({r["mb"]:.0f} MB), the biggest piece of text is one ride', r['rides'] == total + 1 and r['routes'] == 1 and r['keys'] == 'app,ver,exported,settings,ls,rides,routes,myWays' and r['top'] < 4, r)
    r = await pg.evaluate("""(async () => { const sum = async () => { let n = 0, pts = 0, h = 0; await DB.eachRide(r => { n++; pts += r.track.length; const s = JSON.stringify(r); for (let i = 0; i < s.length; i += 97) h = (h * 31 + s.charCodeAt(i)) | 0; }); return [n, pts, h].join(); };
      const a = await sum(); for (const s of ['rides', 'routes']) await DB.tx(s, 'readwrite', x => x.clear()); const empty = await sum();
      const J = JSON.parse; let top = 0; JSON.parse = function (s, ...a) { if (s.length > top) top = s.length; return J.call(JSON, s, ...a); };
      const res = await restoreFile(window.__f); JSON.parse = J; return { a, empty, b: await sum(), res, top: top / 1e6, left: await DB.tx('kv', 'readonly', s => s.count(RS_STAGE())) }; })()""")
    check(f'R05 {n} rides · restored: the same rides, points and values; nothing left aside', r['a'] == r['b'] and r['empty'].startswith('0,0') and r['res']['nr'] == total + 1 and r['res']['nt'] == 1 and r['res']['bad'] == 0 and r['left'] == 0 and r['top'] < 4, r)
    check(f'R05 {n} rides · no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def r05b(p):
    b, ctx, pg, log = await open_app(p, serve(8452) + '?lang=ru', Mocks()); await pg.evaluate(SEED, [12, 300, 0])
    TRY = "(async t => { const n = () => Promise.all(['rides', 'routes'].map(s => DB.tx(s, 'readonly', x => x.count()))), a = await n(); let e = ''; try { await restoreFile(new File([t], 'b.json')); } catch (x) { e = x.message; } return { e, same: String(a) === String(await n()), left: await DB.tx('kv', 'readonly', s => s.count(RS_STAGE())) }; })"
    full = await pg.evaluate("makeBackupFile().then(f => f.text())")
    for name, t in (('cut off in the middle', full[:len(full) // 2]), ('without the last bracket', full[:-1]), ('something after the end', full + '{}'), ('a broken ride inside', full.replace('"track":[[', '"track":[[,', 1)), ('another file', '[1,2]'), ('empty', '')):
        r = await pg.evaluate(TRY + f'({json.dumps(t)})'); check(f'R05 a backup file {name}: refused whole, nothing changed', r['e'] and r['same'] and r['left'] == 0, r)
    # pieces of 1 MB cut letters and words anywhere: hard strings come back exactly
    r = await pg.evaluate("""(async () => { const nm = 'Ж"\\\\\\n{[,]}😀\\u2028'.repeat(20), L = []; for (let i = 0; i < 900; i++) L.push({ id: 'q' + i, name: nm + i, coords: Array.from({ length: 40 }, (_, k) => [32 + k * .001, 34.9, k]), dist: 1, created: i, wpts: [] });
      const t = JSON.stringify({ app: 'velokomp', ver: 2, ls: {}, rides: [], routes: L, myWays: [] }, null, 1), f = new File(['\\ufeff' + t], 'x.json'), got = []; const d = await bkRead(f, (k, v) => { got.push(v); });
      return [f.size > 2e6, JSON.stringify(got) === JSON.stringify(L), d.app, Object.keys(d).length]; })()""")
    check('R05 the reader by pieces: quotes, brackets, emoji and Cyrillic names come back exactly', r[0] and r[1] and r[2] == 'velokomp', r)
    # a restore cut off by the system leaves pieces: thrown away at the next start
    await pg.evaluate("DB.put('kv', { id: 'restore~000000', list: [] })"); await again(pg)
    check('R05 pieces of a restore that was cut off are thrown away at the start', await pg.evaluate("DB.tx('kv', 'readonly', s => s.count(RS_STAGE()))") == 0)
    check('R05 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def r06(p):
    b, ctx, pg, log = await open_app(p, serve(8453) + '?lang=ru', Mocks()); await pg.evaluate(SEED, [3, 200, 0])
    await pg.evaluate("window.__tx = DB.tx; DB.tx = function (s, m, f) { return s === 'kv' ? __tx.call(DB, s, m, f) : Promise.reject(new Error('io')); }; 0")
    for tab, box, name in (('routes', '#rt-list', 'routes'), ('history', '#ride-list', 'rides')):
        await pg.evaluate(f"showTab('{tab}'); {'routeSeg(`mine`); renderRoutes()' if tab == 'routes' else 'renderRides()'}; 0"); await pg.wait_for_timeout(500)
        t = await pg.evaluate(f"document.querySelector('{box}').innerText"); check(f'R06.1 {name} could not be read: said so, not «empty»', 'Не удалось прочитать' in t and 'не удалены' in t and 'Повторить' in t, t[:200])
    check('R06.2 the routes: no «Выбрать» over a list that was not read', await pg.evaluate("RSel.list.length === 0 && document.getElementById('rt-bar').hidden"))
    r = await pg.evaluate("(async () => { let e = ''; try { await makeBackupFile(); } catch (x) { e = 'refused'; } return e; })()"); check('R06.3 no backup is made of a history that was not read', r == 'refused', r)
    await pg.evaluate("DB.tx = window.__tx; 0"); await pg.evaluate("document.querySelector('#rt-list [data-retry]').click()"); await pg.wait_for_timeout(500)
    check('R06.4 «Повторить»: the routes are there', 'Тот же путь' in await pg.evaluate("document.getElementById('rt-list').innerText"))
    await pg.evaluate("DB.db.close(); 0"); r = await pg.evaluate("DB.allStrict('rides').then(a => a.length, e => e.message)"); check('R06.5 the connection was closed by the system: opened again by itself', r == 3, r)
    r = await pg.evaluate("""(async () => { DB.lose(); const o = IDBFactory.prototype.open; let n = 0; IDBFactory.prototype.open = function () { if (++n === 1) throw new DOMException('busy', 'UnknownError'); return o.apply(this, arguments); };
      const a = await DB.allStrict('rides').then(x => x.length, e => 'err'), c = await DB.allStrict('rides').then(x => x.length, e => 'err'); IDBFactory.prototype.open = o; return [a, c]; })()""")
    check('R06.6 the opening failed once: the next request opens it', r == ['err', 3], r)
    t2 = await ctx.new_page(); await t2.goto('about:blank')
    r = await pg.evaluate("(async () => { DB.db.onversionchange && DB.db.onversionchange(); const a = !!DB.db; return [a, (await DB.allStrict('routes')).length]; })()"); check('R06.7 another copy asks for the storage: given up, then opened again', r == [False, 1], r)
    check('R06.8 no JS errors', not errs(log), errs(log)[:3]); await b.close()

LINE = [[32 + i * .001, 34.9 + i * .001, 10] for i in range(20)]
async def r078(p):
    b, ctx, pg, log = await open_app(p, serve(8454) + '?lang=ru', Mocks())
    bad = [{'ll': ['bad', 'bad']}, {'ll': None}, None, {'ll': [320, 34]}, {'name': 'x'}, 5, {'ll': ['', '']}]; good = {'ll': [32.005, 34.905], 'name': 'Вода'}
    r = await pg.evaluate("""([c, w, g]) => { const base = { id: 'a', name: 'A', coords: c, dist: 1, created: 1 }; return { bad: w.map(x => validRoute({ ...base, wpts: [x] })), good: validRoute({ ...base, wpts: [g] }), none: validRoute(base), notArr: validRoute({ ...base, wpts: 'x' }),
      fixed: fixRec({ ...base, wpts: [...w, g] }).wpts, ok: validRoute(fixRec({ ...base, wpts: [...w, g] })) }; }""", [LINE, bad, good])
    check('R07.1 the check sees every broken point; the good ones stay', not any(r['bad']) and r['good'] and r['none'] and not r['notArr'] and r['fixed'] == [good] and r['ok'], r)
    r = await pg.evaluate("fixRec({ id: 7, coords: [], wpts: [{ ll: ['32.1', '34.9'], name: 12 }, { ll: [32, 34], name: {} }] })")
    check('R07.1b what can be put right is kept: coordinates written as text, a name that is a number', r['id'] == '7' and r['wpts'] == [{'ll': [32.1, 34.9], 'name': '12'}, {'ll': [32, 34], 'name': ''}], r)
    # the navigation: started with broken points, and refused without touching the one that is on
    r = await pg.evaluate("""([c, w, g]) => { const out = {}; Nav.set({ name: 'Новый', coords: c, wpts: [...w, g], noAsk: true }); out.n = Nav.wpts.length; out.nav = Nav.route.name || Nav.name; out.vis = !!Nav.route;
      Nav.stop(); return out; }""", [LINE, bad, good]); check('R07.2 the navigation starts, the broken points are left out', r['vis'] and r['n'] == 1, r)
    r = await pg.evaluate("""([c]) => { Nav.set({ name: 'Старый', coords: c, noAsk: true }); const a = Nav.route, t = Nav.route.total; let e = ''; for (const x of [null, 'x', [], [[1, 2]], [['a', 'b'], [null, 1]]]) try { Nav.set({ name: 'Плохой', coords: x, noAsk: true }); } catch (y) { e += y.message; } const r = [Nav.route === a, Nav.route && Nav.route.total === t, e]; Nav.stop(); return r; }""", [LINE])
    check('R07.3 a route that cannot be ridden: refused, the one that is on goes on', r == [True, True, ''], r)
    await pg.evaluate("([c, w, g]) => { routeView({ kind: 'mine', id: 'z', name: 'Z', line: c, wpts: [...w, g] }); }", [LINE, bad, good]); await pg.wait_for_timeout(300)
    # a backup and the account
    r = await pg.evaluate("""async ([c, w, g]) => { const R = (id, x) => ({ id, name: String(id), coords: c, dist: 1, created: 1, wpts: x });
      const res = await restoreBackup({ app: 'velokomp', ver: 2, routes: [R('b1', [...w, g]), R(777, [g]), { id: 'b2', name: 'x', coords: 5 }], rides: [{ id: 888, name: 'n', start: 5, end: 9, type: 'bike', dist: 5, movingMs: 4, routeId: 777, track: [[32, 34, 0, 5], [32.001, 34, 0, 9]] }] });
      const got = {}, ids = new Map(); await Sync.apply('routes~s1', R('s1', [...w, g]), ids, got); await Sync.apply('routes~999', R(999, [g]), ids, got); await Sync.apply('routes~s2', { id: 's2', coords: [['a', 1]] }, ids, got);
      return { res, got, L: (await DB.all('routes')).map(r => [typeof r.id, r.id, r.wpts.length]), rd: (await DB.all('rides')).map(r => [r.id, r.routeId]) }; }""", [LINE, bad, good])
    check('R07.4 from a backup and from the account: the line and the good points kept, what cannot be used is counted', r['res']['nt'] == 2 and r['res']['bad'] == 2 and r['got'].get('bad') == 1 and sorted(r['L']) == sorted([['string', 'b1', 1], ['string', '777', 1], ['string', 's1', 1], ['string', '999', 1]]), r)
    check('R08.1 numeric ids from outside become text, the ride keeps its route', r['rd'] == [['888', '777']], r['rd'])
    # numeric ids already on the phone (written by an older build): put right at the start, one record for 5 and '5'
    await pg.evaluate("""async c => { const R = (id, name) => ({ id, name, coords: c, dist: 1, created: 2, wpts: [] }); await DB.tx('routes', 'readwrite', s => { s.clear(); s.put(R(123456, 'Числовой')); s.put(R(5, 'Другой')); s.put(R('5', 'Главный')); s.put(R(6, 'Тот же')); s.put(R('6', 'Тот же')); });
      await DB.tx('rides', 'readwrite', s => { s.put({ id: 42, name: 'Р', start: 5, end: 9, type: 'bike', dist: 5, movingMs: 4, track: [[32, 34, 0, 5], [32.001, 34, 0, 9]] }); }); }""", LINE)
    await again(pg); r = await pg.evaluate("(async () => ({ t: (await DB.all('routes')).map(r => [r.id, r.name]).sort(), d: (await DB.all('rides')).map(r => r.id).sort() }))()")
    new = [x for x in r['t'] if x[1] == 'Другой']
    check('R08.2 numeric ids of older records: text after the start; a copy once, two different records both kept', len(r['t']) == 4 and ['123456', 'Числовой'] in r['t'] and ['5', 'Главный'] in r['t'] and ['6', 'Тот же'] in r['t'] and len(new) == 1 and new[0][0].startswith('5-') and r['d'] == ['42', '888'], r)
    await pg.evaluate("showTab('routes'); routeSeg('mine'); renderRoutes()"); await pg.wait_for_timeout(500)
    r = await pg.evaluate("""(async () => { const b = document.querySelector('#rt-list [data-nav="123456"]'); if (!b) return 'no button'; b.click(); await new Promise(z => setTimeout(z, 800)); const n = Nav.route && Nav.rid; Nav.stop();
      await DB.del('routes', 123456); return [n, (await DB.all('routes')).length, !!(await DB.get('routes', 5))]; })()""")
    check('R08.3 its «Поехали» works, deletion and reading by a number too', r == ['123456', 3, True], r)
    check('R07.5 no JS errors', not errs(log), errs(log)[:3]); await b.close()

# every stored setting × values of the wrong kind
HOSTILE = [('empty records', '[{}]'), ('a number', '7'), ('text', '"x"'), ('an object', '{"a":{"b":1}}'), ('true', 'true'), ('broken JSON', '{"a":'), ('lists of nulls', '[null,[null],"",-1]'), ('null', 'null')]
async def r10(p, part):
    b, ctx, pg, log = await open_app(p, serve(8455 + part) + '?lang=ru', Mocks()); await pg.evaluate(SEED, [2, 200, 0])
    keys = await pg.evaluate("Object.keys(LS_FIX).concat('errlog', 'restarts', 'life', 'mystery')"); S = await pg.evaluate("Object.keys(LS_SET)")
    if part == 0:
        for name, v in HOSTILE:
            log['errors'].clear(); await pg.evaluate("([K, v]) => { ReloadGate.go = async () => null; Life.gone = true; window.saveS = () => {}; for (const k of K) if (k !== 'acct') localStorage.setItem('velo:' + k, v); }", [keys, v]); await again(pg, 1200)
            r = await pg.evaluate("(async () => { const o = { b: typeof APP_BUILD, sites: sites().length, rides: (await DB.all('rides')).length }; for (const t of ['routes', 'history', 'profile', 'rec']) { showTab(t); await new Promise(z => setTimeout(z, 80)); } renderSites(); saveS(); o.map = !!map.getCenter(); return o; })()")
            check(f'R10.1 every setting replaced by {name}: the app starts, every tab opens, the rides are there', r['b'] == 'string' and r['sites'] >= 1 and r['rides'] == 2 and r['map'] and not errs(log), (r, errs(log)[:3]))
    if part == 1:
        for name, v in [('empty records', [{}]), ('text', 'x'), ('numbers', 7), ('objects', {'a': 1}), ('null', None), ('lists', [None])]:
            log['errors'].clear(); o = {k: v for k in S}; o.update(preRide=False, gsearch=False); await pg.evaluate("v => { ReloadGate.go = async () => null; localStorage.setItem('velo:settings', v); }", json.dumps(o)); await again(pg, 1200)
            r = await pg.evaluate("(async () => { const o = { b: typeof APP_BUILD }; for (const t of ['routes', 'history', 'profile', 'rec']) { showTab(t); await new Promise(z => setTimeout(z, 80)); } Nav.set({ name: 'п', coords: [[32.09, 34.88], [32.1, 34.89]], noAsk: true }); o.nav = !!Nav.route; Nav.stop(); return o; })()")
            check(f'R10.2 every field of the settings is {name}: starts, opens, navigates', r['b'] == 'string' and r['nav'] and not errs(log), (r, errs(log)[:3]))
        await pg.evaluate("localStorage.removeItem('velo:settings')"); await again(pg)
        # a backup: the audit's own case and others — said, the good ones kept, the start works
        bk = {'app': 'velokomp', 'ver': 2, 'rides': [], 'routes': [], 'ls': {'sites': '[{},{"name":"Мой","url":"https://example.com/"},{"name":"зло","url":"javascript:alert(1)"}]', 'sitesV2': 'true', 'sitesV3': 'true', 'home': '{"ll":["a",1]}', 'base': '5', 'genQ': '[]', 'zoom': '"x"',
              'settings': '{"weight":77,"dl":"нет","theme":[],"preRide":false,"gsearch":false}', 'nearR': '20000', 'view': '[1]', 'overs': '{'}}
        log['errors'].clear(); await pg.evaluate("lsSet('home', { name: 'Дом', ll: [31.95, 34.95] }); ReloadGate.go = async () => null; window.__lastToasts = ''; 0")
        await pg.set_input_files('#bk-file', files=[{'name': 'b.json', 'mimeType': 'application/json', 'buffer': json.dumps(bk).encode()}]); await pg.wait_for_timeout(4200); t = await pg.evaluate("window.__lastToasts")
        check('R10.3 a backup with damaged settings: said how many', 'овреждённых настроек' in t, t)
        await again(pg); r = await pg.evaluate("({ b: typeof APP_BUILD, s: sites().map(x => x.name), w: S.weight, home: lsGet('home', null), near: lsGet('nearR', 0) })")
        check('R10.4 the next start works, the good values of the copy are in, the damaged ones changed nothing', r['b'] == 'string' and r['s'] == ['Мой'] and r['w'] == 77 and r['home'] == {'name': 'Дом', 'll': [31.95, 34.95]} and r['near'] == 20000 and not errs(log), (r, errs(log)[:3]))
        # the same from the account
        r = await pg.evaluate("(async () => { const got = {}; await Sync.apply('ls~all', { sites: '[{}]', home: '7', nearR: '10000', nearLen: '\"x\"' }, new Map(), got); return [got.badLs, sites().map(x => x.name), lsGet('home', null).name, lsGet('nearR', 0)]; })()")
        check('R10.5 damaged settings of the account: not taken over, the good one is', r == [3, ['Мой'], 'Дом', 10000], r)
        # a good backup still restores its settings
        r = await pg.evaluate("(async () => { S.weight = 80; saveS(); lsSet('nearLen', 2); const f = await makeBackupFile(); S.weight = 60; saveS(); lsSet('nearLen', 1); const x = await restoreFile(f); return [x.badLs, x.bad, lsGet('settings', {}).weight, lsGet('nearLen', 0)]; })()")
        check('R10.6 a good copy: every setting back, nothing called damaged', r == [0, 0, 80, 2], r)
    await b.close()

async def main():
    parts = [lambda p: r05(p, 300), lambda p: r05(p, 1000), r05b, r06, r078, lambda p: r10(p, 0), lambda p: r10(p, 1)]
    names = ['r05/300', 'r05/1000', 'r05b', 'r06', 'r078', 'r10/0', 'r10/1']; only = sys.argv[1:]
    async with async_playwright() as p:
        gate = asyncio.Semaphore(2)
        async def run(n, f):
            async with gate:
                try: await f(p)
                except Exception as e: check(f'{n}: ran to the end', False, str(e)[:400])
        await asyncio.gather(*[run(n, f) for n, f in zip(names, parts) if not only or n in only])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
