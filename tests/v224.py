# v224 (audit of build 223): own sections of way are never lost — a damaged list from the account changes nothing, the lists of two phones are
# joined, a removed one does not come back, different lines under one id both stay, a missing point is not [0, 0], long ones reach the second
# phone; a shared link does not save a route twice after a read error. What is checked is the storage itself, not only the messages.
# Firebase is the in-memory fake of tests/account.py. Run: python3 tests/v224.py [part …]
import asyncio, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from account import CFG, FB_HOSTS, Firebase, phone, synced
from playwright.async_api import async_playwright

RES = []
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
def W(i, la=32, **k): return {'id': i, 'coords': [[la, 34], [round(la + .001, 4), 34.001]], 'len': 140, 'at': 1, **k}
IDS = "DB.tx('kv', 'readonly', s => s.get('myWays')).then(v => ((v && v.ways) || []).map(w => String(w.id)).sort())"
RAW = "DB.tx('kv', 'readonly', s => s.get('myWays')).then(v => (v && v.ways) || [])"
CLOUD = "Sync.down('kv~myWays').then(o => o.ways.map(w => w && String(w.id)).sort())"
IMP = "o => restoreFile(new File([JSON.stringify({ app: 'velokomp', ver: 2, ...o })], 'b.json')).then(r => ({ ok: true, ...r }), e => ({ ok: false, m: e.message }))"
async def run(pg, auto=False):
    await pg.evaluate(f"clearTimeout(Sync.t); window.__lastToasts = ''; Sync.run({'true' if auto else ''}); 0"); await pg.wait_for_timeout(100)
    await pg.wait_for_function('!Sync.busy', timeout=30000); await pg.wait_for_timeout(400)
async def add(pg, w): await pg.evaluate("async w => { await NewWays.init(); NewWays.ways.push(w); return NewWays.store(); }", w)
async def rm(pg, i): await pg.evaluate("async i => { await NewWays.init(); return NewWays.remove(i); }", i)
async def sign(pg, how, mail='a@example.com'):
    await pg.fill('#ac-email', mail); await pg.fill('#ac-pass', 'secret77'); await pg.evaluate(f"acctGo('{how}')"); await synced(pg)
async def calm(pg):   # only the syncs of the test: the app's own one, 3 s after the start, is over
    await pg.wait_for_function('performance.now() > 5000'); await pg.evaluate("Sync.soon = () => {}; clearTimeout(Sync.t); 0"); await pg.wait_for_function('!Sync.busy')
async def cloud(pg, ways, **k): await pg.evaluate("o => Sync.up('kv~myWays', Date.now() + 5000, o)", {'id': 'myWays', 'ways': ways, **k})

BROKEN = {'id': 'damaged', 'coords': [None, [32, 34]]}
async def damaged(p):
    url = serve(8481); m = Mocks()
    for nm, bad in (('all of it damaged', {'ways': [BROKEN]}), ('one of two damaged', {'ways': [BROKEN, W('good', 31)]}), ('not a list', {'ways': 'x'}), ('no list', {}), ('damaged marks', {'ways': [], 'gone': 5})):
        fb = Firebase(); b, ctx, A, log = await phone(p, url, m, fb); await add(A, W('local')); await sign(A, 'up'); await calm(A)
        before = await A.evaluate("[Sync.meta().items['kv~myWays'], 0][0]"); await A.evaluate("o => Sync.up('kv~myWays', Date.now() + 5000, { id: 'myWays', ...o })", bad); doc = json.dumps(fb.items('u1')['kv~myWays'])
        await run(A); r = await A.evaluate("({ v: Sync.meta().items['kv~myWays'], t: window.__lastToasts, on: NewWays.ways.map(w => w.id), row: !document.getElementById('ac-ways').hidden && document.getElementById('ac-ways').textContent })")
        check(f'{nm}: the section here stays, on the map too; the version is not accepted', await A.evaluate(IDS) == ['local'] == r['on'] and r['v'] == before, (r, before))
        check(f'{nm}: said at once and in «Аккаунт», with a button', 'повреждены' in r['t'] and r['row'] and 'повреждены' in r['row'] and 'Исправить' in r['row'], r)
        await add(A, W('later', 30)); await run(A)
        check(f'{nm}: a new section is kept here, the account is not written over', await A.evaluate(IDS) == ['later', 'local'] and json.dumps(fb.items('u1')['kv~myWays']) == doc, await A.evaluate(IDS))
        if nm == 'all of it damaged':   # a whole version comes later
            await run(A, True); t = await A.evaluate('window.__lastToasts'); check('an automatic sync does not repeat the message', 'повреждены' not in t, t)
            await A.evaluate("Sync.up('kv~myWays', Date.now() + 9000, { id: 'myWays', ways: [{ id: 'fixed', coords: [[29, 34], [29.001, 34.001]], len: 140, at: 1 }] })"); await run(A)
            want = ['fixed', 'later', 'local']; r = [await A.evaluate(IDS), await A.evaluate(CLOUD), await A.evaluate("document.getElementById('ac-ways').hidden")]
            check('… a whole version afterwards: joined on both sides, the message is gone', r == [want, want, True], r)
        else:
            says = []; A.on('dialog', lambda d: (says.append(d.message), asyncio.ensure_future(d.dismiss() if len(says) == 1 else d.accept())))
            await A.evaluate("document.getElementById('ac-ways-b').click()"); await A.wait_for_timeout(600); same = json.dumps(fb.items('u1')['kv~myWays']) == doc
            await A.evaluate("document.getElementById('ac-ways-b').click()"); await A.wait_for_timeout(300); await A.wait_for_function('!Sync.busy'); await A.wait_for_timeout(300)
            want = sorted(['later', 'local'] + (['good'] if nm.startswith('one') else [])); r = [await A.evaluate(IDS), await A.evaluate(CLOUD), await A.evaluate("document.getElementById('ac-ways').hidden")]
            check(f'{nm}: «Исправить»: «no» changes nothing; «yes» — the good ones of both sides in both places', same and len(says) == 2 and r == [want, want, True], (same, says, r))
        check(f'{nm}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def two(p):
    url = serve(8482); m = Mocks(); fb = Firebase()
    b1, _, A, la = await phone(p, url, m, fb); await add(A, W('old')); await sign(A, 'up'); await calm(A)
    b2, _, B, lb = await phone(p, url, m, fb); await add(B, W('mine', 29)); await sign(B, 'in'); await calm(B); await run(B)
    r = [await B.evaluate(IDS), await B.evaluate(CLOUD)]; check('signing in on a phone with its own section: both stay, both are in the account', r == [['mine', 'old']] * 2, r)
    await run(A); check('… and it comes to the first phone', await A.evaluate(IDS) == ['mine', 'old'], await A.evaluate(IDS))
    await add(A, W('fromA', 31)); await add(B, W('fromB', 30)); await run(A); await run(B); await run(A)
    want = ['fromA', 'fromB', 'mine', 'old']; r = [await A.evaluate(IDS), await B.evaluate(IDS), await A.evaluate(CLOUD)]; check('a section made on each phone before a sync: all on both and in the account', r == [want] * 3, r)
    # the other phone writes between the reading of the list and the upload
    await add(A, W('raceA', 28)); await add(B, W('raceB', 27)); await A.evaluate("{ const l = Sync.list; Sync.list = async function () { const r = await l.call(this); if (!window.__go) await new Promise(z => { window.__go = z; }); return r; }; } 0")
    await A.evaluate("Sync.run(); 0"); await A.wait_for_function('!!window.__go'); await run(B); await A.evaluate('window.__go(); 0'); await A.wait_for_function('!Sync.busy'); c = await A.evaluate(CLOUD)
    await run(A); await run(B); r = [await A.evaluate(IDS), await B.evaluate(IDS)]; want = sorted(want + ['raceA', 'raceB'])
    check('the other phone wrote in between: not written over, then all on both', 'raceB' in c and r == [want] * 2, (c, r))
    await rm(A, 'old'); await add(B, W('new', 26)); await run(B); await run(A); await run(B); await run(A); want = sorted([x for x in want if x != 'old'] + ['new']); r = [await A.evaluate(IDS), await B.evaluate(IDS), await A.evaluate(CLOUD)]
    check('removed on one phone while the other one adds: gone on both, does not come back, the new one is there', r == [want] * 3, r)
    # a phone with an older build: its list has no marks, and lacks what it never took over
    await cloud(A, [W('old'), W('fromB', 30)]); await run(A); await run(B); r = [await A.evaluate(IDS), await B.evaluate(IDS), await A.evaluate(CLOUD)]; check('a list of an older build: the removed one stays removed, nothing else is lost', r == [want] * 3, r)
    n = len([1]); u = fb.items('u1')['kv~myWays']['u']; await run(A); await run(B); await run(A); check('nothing changed: nothing is written again', fb.items('u1')['kv~myWays']['u'] == u, n)
    for i in want: await rm(A, i)
    await run(A); await run(B); r = [await A.evaluate(IDS), await B.evaluate(IDS), await B.evaluate(CLOUD), await B.evaluate('window.__lastToasts')]; check('all removed on purpose: an empty list is taken over without a warning', r[:3] == [[]] * 3 and 'поврежд' not in r[3], r)
    # put back from a file after that
    x = await B.evaluate(IMP, {'myWays': [W('old')]}); await run(B); await run(A); r = [await A.evaluate(IDS), await B.evaluate(IDS)]; check('restored from a file after it was removed: back on both phones', x['nw'] == 1 and r == [['old']] * 2, (x, r))
    await rm(A, 'old'); await run(A); await run(B); check('… and can be removed again', await B.evaluate(IDS) == [], await B.evaluate(IDS))
    check('two phones: no JS errors', not errs(la) and not errs(lb), (errs(la)[:2], errs(lb)[:2])); await b1.close(); await b2.close()

async def owner(p):
    url = serve(8483); m = Mocks(); fb = Firebase(); b, _, A, log = await phone(p, url, m, fb); A.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
    await add(A, W('a1')); await add(A, W('a2', 31)); await sign(A, 'up'); await calm(A); await rm(A, 'a2'); await run(A)
    out = "document.getElementById('ac-out').click()"
    await A.evaluate(out); await A.wait_for_timeout(300); await sign(A, 'up', 'b@example.com'); await calm(A); check('another account: the sections of the first one are not seen', await A.evaluate(IDS) == [], await A.evaluate(IDS)); await add(A, W('b1', 30)); await run(A)
    await A.evaluate(out); await A.wait_for_timeout(300); await sign(A, 'in', 'a@example.com'); await calm(A); await cloud(A, [W('a1'), W('a2', 31)]); await run(A)
    r = [await A.evaluate(IDS), await A.evaluate(CLOUD)]; check('back to the first account: its own only, the mark of the removed one has not been lost', r == [['a1']] * 2, r)
    # the sections of another account could not be put aside at the sign-in: nothing is joined, the next sync does it
    await A.evaluate("{ const o = lsGet('syncOwn', {}); o['kv~myWays'] = 'u2'; lsSet('syncOwn', o); const w = DB.write; let k = 0; DB.write = function (s, f) { return k++ < 1 ? Promise.reject(new Error('сбой')) : w.call(this, s, f); }; } 0")
    c = json.dumps(fb.items('u1')['kv~myWays']); await run(A); r = [await A.evaluate('Sync.err'), json.dumps(fb.items('u1')['kv~myWays']) == c]; check('sections of another account that cannot be put aside: the sync stops, says so', 'Мои участки' in r[0] and r[1], r)
    check('accounts: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def files(p):
    url = serve(8484) + '?lang=ru'; L9, S9 = W(9), W('9', 31); done = []
    for ui in (False, True):
        b, ctx, pg, log = await open_app(p, url, Mocks(), old=not ui); v = 'new view' if ui else 'old view'
        for nm, o in (('number first', [L9, S9]), ('text first', [S9, L9])):
            await pg.evaluate("DB.tx('kv', 'readwrite', s => s.delete('myWays')).then(() => { NewWays.inited = false; return NewWays.init(); })"); await pg.evaluate("window.__lastToasts = ''; 0")
            bad = [{'id': 'bad', 'coords': c} for c in ([None, [.001, .002]], [[None, 1], [.001, .002]], [[True, False], [1, 1]], [['', ' '], [1, 1]], [[1, 2]], 'x')] + [None, {'coords': [[1, 2], [1, 3]]}]
            f = {'name': 'b.json', 'mimeType': 'application/json', 'buffer': json.dumps({'app': 'velokomp', 'ver': 2, 'myWays': o + bad}).encode()}
            async def pick(): await pg.set_input_files('#bk-file', f); await pg.wait_for_function("/Восстановлено|не восстановлена/.test(window.__lastToasts)", timeout=15000)
            await pick(); r = await pg.evaluate(RAW); s = sorted((w['id'], w['coords'][0][0], w['len']) for w in r); done.append(s)
            check(f'{v}, {nm}: both lines under «9» are there, no line from [0, 0]', len(r) == 2 and sorted(x[1] for x in s) == [31, 32] and '9' in [x[0] for x in s], r)
            await pg.wait_for_timeout(3600); t = await pg.evaluate('window.__lastToasts'); check(f'{v}, {nm}: said how many were left out and that two shared a number', 'поврежд' in t and str(len(bad)) in t and 'одинаковым номером' in t and '2 участка' in t, t)
            await pg.evaluate("window.__lastToasts = ''; 0"); await pick(); check(f'{v}, {nm}: the same file again adds nothing', sorted((w['id'], w['coords'][0][0], w['len']) for w in await pg.evaluate(RAW)) == s)
        r = await pg.evaluate("(async () => { const f = await makeBackupFile(); await DB.tx('kv', 'readwrite', s => s.delete('myWays')); NewWays.inited = false; await NewWays.init(); await restoreFile(f); })().then(() => " + RAW + ")")
        check(f'{v}: a copy made here and restored: the same two', sorted((w['id'], w['coords'][0][0], w['len']) for w in r) == s, r)
        await pg.evaluate("DB.tx('kv', 'readwrite', s => s.put({ id: 'myWays', ways: [{ id: '9', coords: [[25, 34], [25.001, 34.001]], len: 140, at: 1 }] }))"); x = await pg.evaluate(IMP, {'myWays': [L9, S9]}); r = await pg.evaluate(RAW)
        check(f'{v}: a third line under «9» on the phone: all three stay, each with an id of its own', x['nw'] == 2 and len({w['id'] for w in r}) == 3 and sorted(w['coords'][0][0] for w in r) == [25, 31, 32], r)
        check(f'{v}: no JS errors', not errs(log), errs(log)[:3]); await b.close()
    check('the ids do not depend on the order in the file or on the view', all(x == done[0] for x in done), done)

async def long(p):
    url = serve(8485); m = Mocks(); fb = Firebase(); mk = "([i, n, la]) => ({ id: i, coords: Array.from({ length: n }, (_, k) => [+(la + k * 1e-6).toFixed(6), 34]), len: 0, at: 1 })"
    b1, _, A, la = await phone(p, url, m, fb); ways = [await A.evaluate(mk, a) for a in (['s', 20000, 32], ['l', 20001, 31], ['xl', 60000, 30])]; n = "DB.get('kv', 'myWays').then(v => Object.fromEntries(v.ways.map(w => [w.id, w.coords.length])))"
    r = await A.evaluate(IMP, {'myWays': ways}); await sign(A, 'up'); b2, _, B, lb = await phone(p, url, m, fb); await sign(B, 'in'); want = {'s': 20000, 'l': 20001, 'xl': 60000}
    check('long sections from a file reach the second phone whole', r['nw'] == 3 and await A.evaluate(n) == want == await B.evaluate(n), (r, await B.evaluate(n)))
    r = await A.evaluate("[WAY_MAX, WAY_MAX + 1].map(k => !!fixWay({ id: 'q', coords: Array.from({ length: k }, () => [32, 34]) }))"); check('one limit for a file and the account', r == [True, False], r)
    check('long: no JS errors', not errs(la) and not errs(lb), (errs(la)[:2], errs(lb)[:2])); await b1.close(); await b2.close()

def enc(pts):
    o, last = '', [0, 0]
    for q in pts:
        for i in (0, 1):
            v = round(q[i] * 1e5); d = v - last[i]; last[i] = v; d = ~(d << 1) if d < 0 else d << 1
            while d >= 32: o += chr((32 | (d & 31)) + 63); d >>= 5
            o += chr(d + 63)
    return o
async def link(p):
    url = serve(8486) + '?lang=ru'; b, ctx, pg, log = await open_app(p, url, Mocks()); says = []; yes = [False]
    pg.on('dialog', lambda d: (says.append(d.message), asyncio.ensure_future(d.accept() if yes[0] else d.dismiss())))
    H = enc([[32, 34], [32.01, 34.01], [32.02, 34.02]]); N = "DB.tx('routes', 'readonly', s => s.count())"
    async def go(fail): await pg.evaluate("n => { window.__s = window.__s || DB.allStrict; let k = 0; DB.allStrict = st => st === 'routes' && k++ < n ? Promise.reject(new Error('сбой')) : window.__s.call(DB, st); window.__lastToasts = ''; }", fail); await pg.evaluate("h => { location.hash = 'share&n=demo&p=' + encodeURIComponent(h); return openSharedLink(); }", H); await pg.wait_for_timeout(300); return [await pg.evaluate(N), len(says), await pg.evaluate('window.__lastToasts')]
    r = [await go(0), await go(0)]; check('a link opened twice: one route', [x[:2] for x in r] == [[1, 0]] * 2, r)
    r = await go(1); check('a passing read error: read again by itself, no double', r[:2] == [1, 0] and 'сохранён' in r[2], r)
    r = await go(99); check('a lasting one, «no» to one more try: nothing saved, said so', r[:2] == [1, 1] and 'не сохранён' in r[2] and 'Попробовать' in says[0], (r, says))
    yes[0] = True; r = await go(4); check('«yes»: read again, the saved route is opened, no double', r[:2] == [1, 2] and 'не сохранён' not in r[2], r)
    check('link: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def texts(p):
    m = Mocks()
    for i, (w, h, old) in enumerate(((320, 568, False), (390, 844, True), (844, 390, False))):
        fb = Firebase(); url = serve(8487 + i); b, ctx, A, log = await open_app(p, url + '?lang=ru', m, viewport=(w, h), storage=[('velo:fbcfg', CFG)], old=old); await ctx.route(FB_HOSTS, fb.handle)
        await A.evaluate("showTab('profile'); document.querySelector('details.grp[data-g=acct]').open = true"); await sign(A, 'up'); await calm(A); await cloud(A, [BROKEN]); await run(A)
        r = await A.evaluate("(() => { const e = document.getElementById('ac-ways-b'), t = document.getElementById('ac-ways-t'); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(), q = t.getBoundingClientRect(), o = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return { in: b.left >= 0 && b.right <= innerWidth && q.right <= innerWidth && t.scrollWidth <= t.clientWidth + 1, h: b.height, as: document.getElementById('ac-sync').getBoundingClientRect().height, hit: o === e, gap: b.top - q.bottom }; })()")
        check(f'{w}×{h}, {"old" if old else "new"} view: the message and «Исправить список» are whole, the button is as tall as its neighbours, nothing over it', r['in'] and r['h'] >= r['as'] - 1 and r['hit'] and r['gap'] >= 0, r); await b.close()

async def main():
    parts = {'damaged': damaged, 'two': two, 'owner': owner, 'files': files, 'long': long, 'link': link, 'texts': texts}
    async with async_playwright() as p:
        for k in sys.argv[1:] or parts: await asyncio.wait_for(parts[k](p), 300)
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
