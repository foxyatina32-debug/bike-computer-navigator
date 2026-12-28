# v229 (audit of build 228, 01–06): one «Удалить участок» takes one section away whatever the numbers in a file; a made number never falls on another
# ride or route; reports that are switched off are not sent — neither the ones collected before nor from another open copy; the text of an unknown
# error is not sent; the library of the reports is asked for again; what is being typed is not lost by an update; no «1 ч 60 мин».
# Run: python3 tests/v229.py [ways old phones ids off tabs text lib typed time]
import asyncio, itertools, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from account import Firebase, phone, synced
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
READY = 'window.__appReady === true'
def W(i, la): return {'id': i, 'coords': [[la, 34], [round(la + .001, 4), 34.001]]}
LIST = "DB.get('kv', 'myWays').then(v => ((v && v.ways) || []).map(w => [w.coords[0][0], String(w.id)]).sort((a, b) => a[0] - b[0]))"
IMP = "o => restoreFile(new File([JSON.stringify({ app: 'velokomp', ver: 2, ...o })], 'b.json')).then(() => true, e => e.message)"
MADE = "a => { const e = { ways: [], gone: {} }; return waysJoin(e, { ways: a.map(fixWay), gone: {} }).ways.map(w => w.id).find(i => i !== '9'); }"
def uniq(l): return len({i for _, i in l}) == len(l)

async def ways(p):
    b, ctx, pg, log = await open_app(p, serve(9831), Mocks()); await pg.wait_for_function('!!DB.db'); x = await pg.evaluate(MADE, [W(9, 32), W('9', 31)]); three = [W(9, 32), W('9', 31), W(x, 33)]; seen = []
    for o in itertools.permutations(three):
        await pg.evaluate("DB.del('kv', 'myWays')"); ok = await pg.evaluate(IMP, {'myWays': list(o)}); a = await pg.evaluate(LIST); again = await pg.evaluate(IMP, {'myWays': list(o)[::-1]}); seen.append((ok, a, again, await pg.evaluate(LIST)))
    check('1.1 three sections, a made number taken by the third: three numbers in any order, the same ones', all(len(a) == 3 and uniq(a) for _, a, _, _ in seen) and len({json.dumps(a) for _, a, _, _ in seen}) == 1, seen)
    check('1.2 the same file once more adds and changes nothing', all(a == c for _, a, _, c in seen), seen[:2])
    # the button on the map
    await pg.evaluate("document.querySelectorAll('.ask').forEach(a => a.hidden = true); showTab('map'); map.setView([32.0005, 34.0005], 16, { animate: false }); NewWays.draw(); 0")
    await pg.evaluate("(() => { let l = null; NewWays.layer.eachLayer(q => { const c = q.getLatLngs && q.getLatLngs(); if (c && Math.abs(c[0].lat - 32) < 1e-6) l = q; }); l.openPopup([32.0005, 34.0005]); })()"); await pg.wait_for_selector('[data-del]')
    await pg.evaluate("document.querySelector('[data-del]').click()"); await pg.wait_for_timeout(700); r = await pg.evaluate(LIST)
    check('1.3 «Удалить участок» on the map takes one away, two stay', [a for a, _ in r] == [31, 33], r); check('1.4 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def old(p):   # a list with two sections under one number, as build 228 could leave it
    b, ctx, pg, log = await open_app(p, serve(9832), Mocks()); await pg.wait_for_function('!!DB.db')
    await pg.evaluate("a => DB.put('kv', { id: 'myWays', ways: a, gone: { abc: 5 } })", [{**W('n', 32), 'len': 140, 'at': 1}, {**W('m', 31), 'len': 140, 'at': 1}, {**W('n', 33), 'len': 140, 'at': 1}, {'id': 'broken', 'coords': [None, [1, 2]]}])
    amb = await pg.evaluate("async () => { NewWays.take((await DB.get('kv', 'myWays')).ways.slice(0, 3)); await NewWays.remove('n'); return NewWays.ways.length; }"); check('1.5 a number two sections share removes neither', amb == 3, amb)
    await pg.evaluate("NewWays.inited = false; NewWays.init()"); r = await pg.evaluate("DB.get('kv', 'myWays')"); L = [w for w in r['ways'] if w['id'] != 'broken']
    check('1.6 such a list is put right when it is read: numbers of their own, the marks and the damaged one kept', len(L) == 3 and len({w['id'] for w in L}) == 3 and len(r['ways']) == 4 and r['gone'].get('abc') == 5, r)
    await pg.evaluate("NewWays.remove(NewWays.ways.find(w => w.coords[0][0] === 33))"); r = await pg.evaluate("DB.get('kv', 'myWays').then(v => v.ways.filter(w => w.coords[0]).map(w => w.coords[0][0]).sort())"); check('1.7 … one is removed, two stay', r == [31, 32], r); await b.close()

async def run(pg):
    await pg.evaluate("clearTimeout(Sync.t); Sync.run(); 0"); await pg.wait_for_timeout(100); await pg.wait_for_function('!Sync.busy', timeout=30000); await pg.wait_for_timeout(300)
async def phones(p):
    url = serve(9833); m = Mocks(); fb = Firebase(); L = []
    for how in ('up', 'in'):
        b, ctx, P, log = await phone(p, url, m, fb); await P.wait_for_function('!!DB.db')
        if how == 'up': x = await P.evaluate(MADE, [W(9, 32), W('9', 31)]); await P.evaluate(IMP, {'myWays': [W(9, 32), W('9', 31), W(x, 33)]})
        await P.fill('#ac-email', 'a@example.com'); await P.fill('#ac-pass', 'secret77'); await P.evaluate(f"acctGo('{how}')"); await synced(P); await P.wait_for_function('performance.now() > 5000'); await P.evaluate("Sync.soon = () => {}; clearTimeout(Sync.t); 0"); await P.wait_for_function('!Sync.busy'); L.append((b, P, log))
    (b1, A, la), (b2, B, lb) = L; await run(A); await run(B); r = [await A.evaluate(LIST), await B.evaluate(LIST)]; check('1.8 two phones: the same three sections with the same numbers', r[0] == r[1] and len(r[0]) == 3 and uniq(r[0]), r)
    await A.evaluate("NewWays.init().then(() => NewWays.remove(NewWays.ways.find(w => w.coords[0][0] === 32)))"); await run(A); await run(B); await run(A); r = [[a for a, _ in await q.evaluate(LIST)] for q in (A, B)]
    check('1.9 one removed on the first phone: two stay on both', r == [[31, 33]] * 2, r); check('1.10 no JS errors', not errs(la) and not errs(lb), (errs(la)[:2], errs(lb)[:2])); await b1.close(); await b2.close()

async def ids(p):   # rides and routes: the number made for one is taken by another one on the phone
    b, ctx, pg, log = await open_app(p, serve(9834), Mocks()); await pg.wait_for_function('!!DB.db')
    r = await pg.evaluate("""async () => { const R = (id, name, la) => ({ id, name, created: la, coords: [[la, 34.8], [la + .01, 34.81]] }), one = R('5', 'one', 32), two = R('5', 'two', 31), n = recAlias('5', recHash(two));
      const names = async () => (await DB.all('routes')).filter(x => String(x.id).startsWith('5')).map(x => x.name).sort(), imp = l => restoreFile(new File([JSON.stringify({ app: 'velokomp', ver: 2, routes: l })], 'b.json')).then(() => 1, e => e.message);
      await DB.put('routes', R(n, 'mine', 30)); const a = await imp([one, two]), first = await names(), b = await imp([one, two]); return { a, b, first, again: await names() }; }""")
    check('1.11 a route already under the made number is not written over; the file read again adds nothing', r['first'] == ['mine', 'one', 'two'] == r['again'], r); await b.close()

async def reports(p, port, js=None):
    b, ctx, pg, log = await open_app(p, serve(port), Mocks()); got = {'raw': [], 'net': True, 'lib': True, 'asked': 0}
    async def take(route):
        if not got['net']: return await route.abort('failed')
        got['raw'].append(route.request.post_data or ''); await route.fulfill(json={'id': 'x'}, headers={'Access-Control-Allow-Origin': '*'})
    async def lib(route):
        got['asked'] += 1
        if not got['lib']: return await route.abort('failed')
        await route.fallback()
    await ctx.route('**://*.ingest.de.sentry.io/**', take); await ctx.route('**/sentry.js*', lib); await ctx.add_init_script('window.__repTest = true'); await pg.reload(); await pg.wait_for_function(READY); return b, ctx, pg, log, got
SW = "on => { const c = document.getElementById('s-errSend'); c.checked = on; c.onchange({ target: c }); }"
ERR = "w => errLog(w, new Error('x'))"
QUEUE = "new Promise(ok => { const r = indexedDB.open('velo-reports'); r.onupgradeneeded = () => r.transaction.abort(); r.onerror = e => { e.preventDefault(); ok(-1); }; r.onsuccess = () => { const d = r.result, q = d.transaction('queue').objectStore('queue').count(); q.onsuccess = () => { d.close(); ok(q.result); }; }; })"
def said(got, w): return sum(w in d for d in got['raw'])
async def until(pg, f, s=15):
    for _ in range(s * 4):
        if f(): return True
        await pg.wait_for_timeout(250)
    return f()

async def off(p):
    b, ctx, pg, log, got = await reports(p, 9835); got['net'] = False; await pg.evaluate(ERR, 'СТАРЫЙ'); await pg.wait_for_timeout(5500); q0 = await pg.evaluate(QUEUE)
    await pg.evaluate(SW, False); await pg.wait_for_timeout(600); q1 = await pg.evaluate(QUEUE); got['net'] = True; await pg.evaluate("window.dispatchEvent(new Event('online')); 0"); await pg.evaluate(ERR, 'ПОСЛЕ'); await pg.wait_for_timeout(7000)
    check('2.1 switched off with a report waiting: the waiting ones are thrown away, nothing is sent when the internet is back', q0 == 1 and q1 == 0 and not got['raw'], (q0, q1, got['raw'][:1]))
    await pg.reload(); await pg.wait_for_function(READY); await pg.evaluate(ERR, 'ПОСЛЕ2'); await pg.evaluate("window.dispatchEvent(new Event('online')); document.dispatchEvent(new Event('visibilitychange')); 0"); await pg.wait_for_timeout(5000); check('2.2 … nor after a restart and a return to the app', not got['raw'], got['raw'][:1])
    # one that slipped back into the queue all the same (it was on its way): the last gate holds it, also after the switch is on again
    await pg.evaluate(SW, True); await pg.evaluate(ERR, 'НОВЫЙ'); await until(pg, lambda: said(got, 'НОВЫЙ')); await pg.wait_for_timeout(1500); check('2.3 switched on again: exactly the new report goes, none of the old ones', said(got, 'НОВЫЙ') == 1 == len(got['raw']), got['raw'])
    r = await pg.evaluate("(() => { const at = ms => [{}, [[{ type: 'event' }, { timestamp: ms / 1000 }]]], t = Rep.from(); return [t > 0, Rep.may(at(t - 5000)), Rep.may(at(t + 5000))]; })()"); check('2.4 a report older than the switching on does not pass', r == [True, False, True], r)
    s = await pg.evaluate("JSON.stringify(Sync.lsMap())"); check('2.5 the marks of this phone do not go to the account', 'repOff' not in s and 'repFrom' not in s, s[:200]); check('2.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def tabs(p):
    b, ctx, pg, log, got = await reports(p, 9836); p2 = await ctx.new_page(); await p2.goto(pg.url); await p2.wait_for_function(READY); await p2.evaluate(ERR, 'ВТОРАЯ-ДО'); await until(p2, lambda: said(got, 'ВТОРАЯ-ДО')); got['raw'].clear()
    await pg.evaluate(SW, False); await p2.evaluate("setTimeout(() => { throw new Error('y'); }, 0)"); await p2.evaluate(ERR, 'ВТОРАЯ'); await p2.wait_for_timeout(4000); r = await p2.evaluate("[S.errSend, document.getElementById('s-errSend').checked]")
    check('2.7 switched off in one open copy: the other one, already sending, sends nothing more and shows it', not got['raw'] and r == [False, False], (got['raw'][:1], r))
    k = await p2.evaluate("(saveS(), lsGet('settings', {}).errSend)"); check('2.8 a setting saved in the other copy does not switch the reports on', k is False, k)
    await pg.evaluate(SW, True); await p2.wait_for_timeout(300); await p2.evaluate(ERR, 'СНОВА'); await until(p2, lambda: said(got, 'СНОВА')); await p2.wait_for_timeout(800); check('2.9 switched on: one report for one failure', said(got, 'СНОВА') == 1 == len(got['raw']), got['raw']); await b.close()

async def text(p):
    b, ctx, pg, log, got = await reports(p, 9837)
    await pg.evaluate("""() => { const T = (m, o) => { try { null.x; } catch (e) { e.message = m; Object.assign(e, o || {}); errLog('текст', e); } };
      T('адрес Demo Riverstreet 12 не найден'); T('Herzl street seven'); T('с кодом Demo Riverstreet', { code: 'BAD_PAYLOAD' }); T('код из текста', { code: 'Demo Riverstreet' }); errLog('строкой', 'Demo Riverstreet 12'); try { hav(null, null); } catch (e) { errLog('настоящая', e); } }""")
    await until(pg, lambda: len(got['raw']) >= 6); await pg.wait_for_timeout(500); raw = ''.join(got['raw']); leak = [w for w in ('Demo', 'Riverstreet', 'Herzl', 'street') if w in raw]
    check('4.1 the text of an unknown error is not in any report', len(got['raw']) == 6 and not leak, (len(got['raw']), leak))
    e = [json.loads(l) for d in got['raw'] for l in d.split('\n') if '"exception"' in l]; own = [x for x in e if x['tags']['where'] == 'настоящая']; v = own and own[0]['exception']['values'][0]
    check('4.2 the browser’s own words about a mistake in the code and the place in it are there', v and v['type'] == 'TypeError' and ('null' in v['value']) and any(f.get('function') == 'hav' and f.get('lineno') for f in v['stacktrace']['frames']), v)
    check('4.3 a known code is there, a free text instead of a code is not', [x['tags'].get('code') for x in e if x['tags']['where'] == 'текст'].count('BAD_PAYLOAD') == 1 and 'BAD_PAYLOAD' in raw, [x['tags'] for x in e]); await b.close()

async def lib(p):
    b, ctx, pg, log, got = await reports(p, 9838); got['lib'] = False; await pg.evaluate(ERR, 'ПЕРВЫЙ'); await pg.wait_for_timeout(3800); n = got['asked']; got['lib'] = True; await pg.evaluate("window.dispatchEvent(new Event('online')); 0"); await pg.evaluate(ERR, 'ВТОРОЙ')
    await until(pg, lambda: len(got['raw']) >= 2); check('5.1 the library did not load: asked for again, both reports go', n == 1 and said(got, 'ПЕРВЫЙ') == 1 == said(got, 'ВТОРОЙ'), (n, got['asked'], len(got['raw']))); await b.close()
    b, ctx, pg, log, got = await reports(p, 9839); got['lib'] = False; await pg.evaluate("(() => { const st = window.setTimeout; window.setTimeout = (f, ms, ...a) => st(f, ms >= 1000 ? 60 : ms, ...a); })(); 0"); await pg.evaluate(ERR, 'НИКОГДА'); await pg.wait_for_timeout(4000)
    a = got['asked']; await pg.wait_for_timeout(1000); check('5.2 … but not without end: 7 times', a == 7 == got['asked'], (a, got['asked'])); await pg.evaluate(SW, False); await pg.evaluate("window.dispatchEvent(new Event('online')); 0"); await pg.wait_for_timeout(500); check('5.3 switched off: it is not even asked for', got['asked'] == 7, got['asked']); await b.close()

OPEN = "id => { showTab('profile'); const i = document.getElementById(id); let d = i.closest('details'); while (d) { d.open = true; d = d.parentElement.closest('details'); } i.scrollIntoView({ block: 'center' }); }"
WHY = "() => { Busy.touch = Date.now() - 200000; return ReloadGate.why('update'); }"
async def typed(p):
    b, ctx, pg, log = await open_app(p, serve(9840), Mocks()); await pg.wait_for_timeout(500); await pg.evaluate("Nav.route && Nav.stop(); window.__re = 0; ReloadGate.reload = () => { window.__re++; }; document.querySelectorAll('.ask').forEach(a => a.hidden = true); 0"); free = await pg.evaluate(WHY)
    await pg.evaluate(OPEN, 's-weight'); await pg.click('#s-weight'); look = await pg.evaluate(WHY); await pg.keyboard.type('88'); quiet = await pg.evaluate("ReloadGate.why('update')")
    r = await pg.evaluate("async () => { Busy.touch = Date.now() - 200000; Upd.pending = true; Upd.build = '999'; window.__lastToasts = ''; applyUpdate(); await pause(900); return [ReloadGate.why('update'), __re, document.getElementById('s-weight').value, window.__lastToasts, ReloadGate.why('sync')]; }")
    check('3.1 a number typed and left for more than three minutes: no restart, it is said why', free is None and look is None and quiet == 'use' and r[:3] == ['typed', 0, '88'] and 'начатый ввод' in r[3] and r[4] == 'typed', (free, look, quiet, r))
    await pg.evaluate("document.activeElement.blur(); 0"); await pg.wait_for_timeout(200); r = await pg.evaluate("async () => { Busy.touch = Date.now() - 200000; const w = ReloadGate.why('update'); applyUpdate(); await pause(900); return [w, S.weight, __re]; }"); check('3.2 the field is left: it is saved, the update goes on', r == [None, 88, 1], r)
    await pg.evaluate("Upd.pending = false; 0"); await pg.click('#s-weight'); await pg.keyboard.press('End'); await pg.keyboard.type('1'); await pg.keyboard.press('Backspace'); r = await pg.evaluate(WHY); check('3.3 typed and taken back: nothing to protect', r is None, r); await pg.evaluate("document.activeElement.blur(); 0")
    await pg.evaluate(OPEN, 'k-tf'); await pg.click('#k-tf'); await pg.keyboard.type('abc'); await pg.evaluate("document.activeElement.blur(); 0"); await pg.wait_for_timeout(100); a = await pg.evaluate(WHY); await pg.evaluate("document.getElementById('k-tf-save').click(); 0"); await pg.wait_for_timeout(300); r = await pg.evaluate(WHY)
    check('3.4 a key typed but not saved holds the update also after the field is left; saved — no more', [a, r] == ['typed', None], (a, r))
    await pg.evaluate("showTab('map'); document.getElementById('ask-share').hidden = false; 0"); await pg.click('#sh-txt'); await pg.keyboard.type('привет'); await pg.evaluate("document.activeElement.blur(); 0"); a = await pg.evaluate(WHY); await pg.evaluate("document.getElementById('ask-share').hidden = true; 0"); r = await pg.evaluate(WHY)
    check('3.5 a text changed in an open window — until the window is closed', [a, r] == ['typed', None], (a, r)); m = await pg.evaluate("ReloadGate.why('manual')"); check('3.6 no JS errors', not errs(log) and m is None, (errs(log)[:3], m)); await b.close()

async def time(p):
    b, ctx, pg, log = await open_app(p, serve(9841), Mocks()); r = await pg.evaluate("[[1770, 3569, 3570, 3599, 3600, 7169, 7170, 7199, 7200].map(fmtHM), [3599000, 7170000, 7200000].map(fmtHrs)]")
    check('6.1 the time is rounded to minutes first', r == [['30 мин', '59 мин', '1 ч 0 мин', '1 ч 0 мин', '1 ч 0 мин', '1 ч 59 мин', '2 ч 0 мин', '2 ч 0 мин', '2 ч 0 мин'], ['1 ч 0 мин', '2 ч 0 мин', '2 ч 0 мин']], r); await b.close()

PARTS = dict(ways=ways, old=old, phones=phones, ids=ids, off=off, tabs=tabs, text=text, lib=lib, typed=typed, time=time)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
