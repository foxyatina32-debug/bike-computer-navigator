# v231 (the page fell over on the iPhone with build 230): the Rochvim Kavuh catalogue is read without making a document tree, never while routes are
# being searched for, and its old pages only a few at a time and a day; the facts come from the route itself, not from the page's scripts about other
# routes; the restart log says what the page was loaded with. Run: python3 tests/v231.py [parse wait day log]
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v230 import *
from urllib.parse import urlparse, parse_qs

def page2(name, title, way, grade='', other='נקודה לנקודה'):   # as the site writes it: facts under the name, comments between the numbers, other routes in a script
    return f'''<!doctype html><html><head><title>{title}</title></head><body class="x"><script>self.x="{{\\"direction\\":\\"{other}\\",\\"s\\":\\"<b>\\"}}"</script><style>.a>b{{}}</style>
<h1>{name}</h1><div class="route-key-facts" aria-label="x"><span><b>32</b> ק״מ</span><span><b>1,542</b> מ׳ טיפוס</span>{f"<span><b>{grade}</b></span>" if grade else ""}<span>כ־<b>4</b> ש׳</span></div>
<div class="kv"><span>כיווניות</span><span>{way}</span></div><div class="kv"><span>נקודת התחלה</span><span>31.0392<!-- -->, <!-- -->35.3677</span></div><script>var r="{other} הלוך ושוב"</script></body></html>'''
async def parse(p):
    b, ctx, pg, log = await open_app(p, serve(9871), Mocks()); P = [page2('נחל &quot;א&quot;&gt;ב', 'א — 32 ק״מ, מפה ו-GPX', 'לולאה', 'קשה'), page2('ב', 'ב — 32 ק״מ, בינוני | רוכבים קבוע', 'נקודה לנקודה', other='לולאה'), page2('ג', 'ג (ישן) — 32 ק״מ (קל), מפה ו-GPX', 'הלוך ושוב', 'קשה'), page2('ד', 'ד — 32 ק״מ', 'לולאה')]
    r = await pg.evaluate("P => { let n = 0; const D = DOMParser.prototype.parseFromString; DOMParser.prototype.parseFromString = function () { n++; return D.apply(this, arguments); }; const a = P.map(x => rkParse(x, 'u')); DOMParser.prototype.parseFromString = D; return [a, n, a.map(x => rkLevel(x.df))]; }", P); a = r[0]
    check('1.1 a loop is a loop whatever the scripts say of other routes; A→B and there-and-back too', [x['t'] for x in a] == ['loop', 'one', 'outback', 'loop'], a)
    check('1.2 the grade: from the facts, after the comma, in the brackets; none said — none', r[2] == [2, 1, 0, None], a)
    check('1.3 the name, length, climb and start', a[0]['n'] == 'נחל "א">ב' and all(x['km'] == 32 and x['c'] == 1542 and x['s'] == [31.0392, 35.3677] for x in a), a[0])
    check('1.4 no document tree is made', r[1] == 0, r[1]); r = await pg.evaluate("['', '<html><body>רשימה</body></html>', '<body>נקודת התחלה 12.1, 34.5</body>'].map(x => rkParse(x, 'u'))"); check('1.5 not a route page — so it is said', r == [{'x': 1}] * 3, r); check('1.6 no JS errors', not errs(log), errs(log)[:3]); await b.close()
def site(n, hits, t='loop'):
    U = [RKB + f'{i}.html' for i in range(n)]
    def wk(req):
        u = parse_qs(urlparse(req.url).query).get('url', [''])[0]; hits.append(u)
        if u.endswith('sitemap.xml'): return 200, '<urlset>' + ''.join(f'<url><loc>{x}</loc></url>' for x in U) + '</urlset>', {'Content-Type': 'application/xml'}
        return (200, page(u[-8:-5], 20), {'Content-Type': 'text/html; charset=utf-8'}) if u in U else (404, 'no', {})
    return U, wk
SEED = """async ([U, t]) => { RK.gap = 5; while (RK.busy) await pause(50); const c = { id: 'rkCat', urls: U, mapAt: Date.now(), r: {} }; U.forEach((u, i) => c.r[u] = { u, n: 'o' + i, km: 20, c: 1, t: i >= U.length - 3 ? 'one' : t, df: '', s: [32.1, 34.9] }); await DB.put('kv', c); RK.cat = null; RK.n = 0; }"""
WK = [['velo:worker', json.dumps('https://wk.test.workers.dev')]]
async def wait(p):
    hits = []; U, wk = site(30, hits); m = Mocks(); m.wk = wk; m.brouter = BR((0, 0)); b, ctx, pg, log = await open_app(p, serve(9872), m, geo=ME, storage=U2 + WK); await pg.wait_for_timeout(800); await pg.evaluate(SEED, [U, 'loop']); hits.clear()
    await pg.evaluate("""q => { RO.bike = 'xc'; RO.engine = 'auto'; RO.mode = 'bike'; RO.terrain = 'mixed'; window.__bad = 0; window.__n = 0; const f = rkText; rkText = u => { __n++; if (RQ.run || OVQ.run || Object.values(Gen.st).includes('run')) __bad++; return f(u); }; genRun(q); }""", Q)
    await pg.wait_for_function("RQ.run > 0", timeout=20000); await pg.wait_for_timeout(300); r = await pg.evaluate("[RK.busy, __n]"); check('2.1 while routes are being built not a page is read', r == [True, 0], r)
    await pg.wait_for_function("!RK.busy", timeout=90000); r = await pg.evaluate("[__bad, __n, Gen.shown.length]"); check('2.2 they are read after it, ten old ones at most', r[0] == 0 and r[1] == 10 and r[2] > 0, r)
    await pg.evaluate("RQ.run++; window.__p = rkSync(); 0"); await pg.wait_for_timeout(1500); n = await pg.evaluate("[__n, RK.on]"); await pg.evaluate("RQ.run--; 0"); await pg.evaluate("__p"); r = await pg.evaluate("[__n, RK.on]"); check('2.3 another search goes on — it waits; over — it reads on', n == [10, False] and r == [20, False], (n, r)); check('2.4 no JS errors', not errs(log), errs(log)[:3]); await b.close()
async def day(p):
    hits = []; U, wk = site(60, hits); m = Mocks(); m.wk = wk; b, ctx, pg, log = await open_app(p, serve(9873), m, storage=WK); await pg.evaluate(SEED, [U, 'loop']); hits.clear()
    await pg.evaluate("rkSync()"); check('3.1 first those that may be written down wrongly as «from A to B»', len(hits) == 10 and set(hits[:3]) == set(U[-3:]), hits[:4]); r = await pg.evaluate("rkAll().filter(x => x.t === 'one').length"); check('3.2 … and they are put right', r == 0, r)
    for _ in range(6): await pg.evaluate("rkSync()")
    check('3.3 forty old pages a day, however many searches', len(hits) == 40 and len(set(hits)) == 40, len(hits)); await pg.reload(); await pg.wait_for_function(READY); await pg.evaluate("RK.gap = 5; rkSync()"); check('3.4 a restart of the app does not begin the day again', len(hits) == 40, len(hits))
    await pg.evaluate("RK.cat.dn.d = 'x'; rkSync()"); check('3.5 the next day it goes on', len(hits) == 50 and len(set(hits)) == 50, len(hits))
    await pg.evaluate("RK.cat.r = {}; rkSync()"); check('3.6 pages never read yet are not held back by it', len(hits) == 110, len(hits)); check('3.7 no JS errors', not errs(log), errs(log)[:3]); await b.close()
async def log(p):
    b, ctx, pg, lg = await open_app(p, serve(9874), Mocks()); await pg.evaluate("RK.n = 7; RK.on = true; Gen.seq = 2; Life.beat(); 0"); r = await pg.evaluate("Life.get().more")
    check('4.1 the heartbeat says how the page was loaded', all(x in r for x in ('слой ihm_mtb_he', 'картинок ', 'каталог: 7 стр., читался', 'поисков 2')), r); check('4.2 no places in it', not re.search(r'\d\d\.\d{2,}', r), r)
    await pg.evaluate("Life.put({ t: Date.now() - 1000, ctx: 'карта', more: 'открыто 5 мин, картинок 40' }, 'crash', '231'); 0"); r = await pg.evaluate("Life.line(Life.list()[0])"); check('4.3 the log shows it beside what was going on', 'было: карта (открыто 5 мин, картинок 40) · снова открылось через 1 с' in r, r)
    await pg.evaluate("Life.put({ t: Date.now() - 1000, ctx: 'карта', more: 'открыто 5 мин' }, 'update', '231'); 0"); r = await pg.evaluate("Life.line(Life.list()[0])"); check('4.4 not for an update', 'открыто' not in r, r)
    await pg.evaluate("Life.put({ t: Date.now() - 1000, ctx: 'карта' }, 'crash', '231'); 0"); r = await pg.evaluate("Life.line(Life.list()[0])"); check('4.5 a record of an older build reads as before', 'было: карта · снова' in r, r); check('4.6 no JS errors', not errs(lg), errs(lg)[:3]); await b.close()
PARTS = dict(parse=parse, wait=wait, day=day, log=log)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
