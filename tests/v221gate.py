# v221 (audit of build 220, R03, R09): one gate for every reload the app does itself, and a restart log that knows several open
# copies of the app. Run: python3 tests/v221gate.py
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
# WebKit reports a request cut off by the page's own reload as a page error «… due to access control checks»: not an error of the app
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
READY = 'window.__appReady === true'
GPX = '<?xml version="1.0"?><gpx version="1.1"><trk><name>Т</name><trkseg>' + ''.join(f'<trkpt lat="{32 + i * .0002:.5f}" lon="34.9"><ele>10</ele><time>2026-05-01T06:{i // 60:02d}:{i % 60:02d}Z</time></trkpt>' for i in range(300)) + '</trkseg></trk></gpx>'
async def slow_br(route):
    try: await asyncio.sleep(1.2); await route.fallback()
    except Exception: pass

async def r03(p):
    b, ctx, pg, log = await open_app(p, serve(8441) + '?lang=ru', Mocks()); navs = []
    pg.on('framenavigated', lambda f: navs.append(f.url) if f == pg.main_frame else None)
    await ctx.route('**/version.json*', lambda r: r.fulfill(json={'build': '999'})); await ctx.route('**/*brouter.de/**', slow_br)
    alive = "window.__mark === 1"
    # a new version comes out in the middle of a search
    await pg.evaluate("window.__mark = 1; window.__lastToasts = ''; lsSet('home', { name: 'Дом', ll: [31.95, 34.95] }); genRun({ type: 'loop', from: 'home', km: 30, dir: 90, terrain: 'mixed', climb: 'any' }); checkUpdate(true); 0")
    await pg.wait_for_timeout(1500); s = await pg.evaluate("({ run: Gen.st.built, p: Upd.pending, t: window.__lastToasts, why: ReloadGate.why('update') })")
    check('R03.1 a new version during a search: the search goes on, the reason is said', s['run'] == 'run' and s['p'] and s['why'] == 'search' and 'когда закончится поиск' in s['t'], s)
    await pg.wait_for_function("!Object.values(Gen.st).includes('run')", timeout=60000)
    n = await pg.evaluate("Busy.touch = Date.now(), Gen.items.length"); await pg.evaluate("applyUpdate()"); await pg.wait_for_timeout(700)
    check('R03.2 it finished; the results being looked at are not taken away', n >= 1 and await pg.evaluate(alive), n)
    # put off — then a ride starts at the very moment of the reload
    await pg.evaluate("Busy.touch = 0; window.__p = Ride.persist; Ride.persist = async function () { await new Promise(z => setTimeout(z, 300)); Ride.status = 'rec'; }; applyUpdate()"); await pg.wait_for_timeout(1200)
    check('R03.3 a ride started while the reload was being prepared: the reload is cancelled', await pg.evaluate(alive + " && Upd.pending && lsGet('updTried', null) === null"))
    # each kind of work holds it
    await pg.evaluate("Ride.persist = window.__p; Ride.status = 'idle'; 0")
    r = await pg.evaluate("""(async () => { const out = {}, w = k => ReloadGate.why(k); out.free = w('update');
      for (const k of ['rec', 'paused']) { Ride.status = k; out[k] = ['update', 'manual', 'sync', 'restore'].map(w); } Ride.status = 'idle';
      const end = Busy.on('job', 'проба'); out.job = ['update', 'manual', 'sync', 'restore'].map(w); end();
      DL.running = true; out.dl = w('update'); DL.running = false; Sync.busy = true; out.sync = w('update'); Sync.busy = false;
      const e2 = Busy.on('job', 'зависло', -1); out.hung = w('update'); out.said = ErrLog.list().some(e => e.m.includes('зависло')); e2(); out.after = w('update'); return out; })()""")
    check('R03.4 a ride (and its pause), a file, a download, a sync hold it; a job longer than usual still holds it (v222), said in the journal, until it ends', r['free'] is None and r['rec'] == r['paused'] == ['ride'] * 4 and r['job'] == ['job'] * 4 and r['dl'] == r['sync'] == 'job' and r['hung'] == 'job' and r['said'] and r['after'] is None, r)
    # real work: an import and a backup
    r = await pg.evaluate("""async g => { const seen = {}, put = DB.put; DB.put = async (...a) => { seen.imp = ReloadGate.why('update'); return put.apply(DB, a); };
      await document.getElementById('act-file').onchange({ target: { files: [new File([g], 'a.gpx')], value: '' } }); DB.put = put; const each = DB.eachRide; DB.eachRide = async function (...a) { seen.bk = ReloadGate.why('sync'); return each.apply(DB, a); };
      await saveBackup().catch(() => {}); DB.eachRide = each; seen.end = ReloadGate.why('update'); return seen; }""", GPX)
    check('R03.5 the import of a training and the backup hold it while they work, not after', r.get('imp') == 'job' and r.get('bk') == 'job' and r['end'] is None, r)
    # settings from the account: put off by a ride, applied after it
    await pg.evaluate("window.__re = 0; window.__r0 = ReloadGate.reload; ReloadGate.reload = () => { window.__re++; }; Upd.pending = false; Ride.status = 'rec'; 0")
    r = await pg.evaluate("ReloadGate.go('sync', { delay: 10 })"); await pg.evaluate("ReloadGate.retry(); 0"); await pg.wait_for_timeout(200)
    a = await pg.evaluate("window.__re"); await pg.evaluate("Ride.status = 'idle'; ReloadGate.retry(); 0"); await pg.wait_for_timeout(400); c = await pg.evaluate("[window.__re, ReloadGate.want.size]")
    check('R03.6 a restart for the account settings: not during a ride, once after it', r == 'ride' and a == 0 and c == [1, 0], (r, a, c))
    r = await pg.evaluate("(async () => { const L = await Promise.all([1, 2, 3].map(() => ReloadGate.go('sync', { delay: 50 }))); return window.__re; })()")
    check('R03.7 asked three times at once: one reload', r == 2, r)
    # settings that came from the account while it waits are not written over
    r = await pg.evaluate("""(() => { lsSet('settings', { ...S }); sMark(); lsSet('settings', { ...S, weight: 91, dayKm: 70 }); S.dayKm = 100; saveS(); const v = lsGet('settings', {}); return [v.weight, v.dayKm]; })()""")
    check('R03.8 settings of the account waiting for the restart are kept, the one changed here is the newest', r == [91, 100], r)
    # now it is free: exactly one reload for this version, though the site still gives the old page
    navs.clear(); await pg.evaluate("ReloadGate.reload = window.__r0; Upd.pending = true; Upd.build = '999'; Busy.touch = 0; $$('.ask').forEach(x => x.hidden = true); setTimeout(applyUpdate, 0); 0")
    await pg.wait_for_timeout(1500); await pg.wait_for_function(READY, timeout=20000); await pg.wait_for_timeout(1000)
    for _ in range(4): await pg.evaluate("checkUpdate(true)"); await pg.wait_for_timeout(700)
    check('R03.9 nothing in the way: updated by itself, once — no loop when the page is still the old one', len(navs) == 1 and await pg.evaluate("window.__mark === undefined && !Upd.pending"), navs)
    check('R03.10 the ride log: «обновление»', await pg.evaluate("Life.list()[0] && Life.list()[0].why") == 'update', await pg.evaluate("Life.list()"))
    check('R03.11 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def r09(p):
    url = serve(8442) + '?lang=ru'; b, ctx, pg, log = await open_app(p, url, Mocks())
    L = "Life.list().map(e => e.why)"
    async def tab():
        t = await ctx.new_page(); await t.goto(url); await t.wait_for_function(READY, timeout=20000); await t.wait_for_timeout(4200); return t
    await pg.evaluate("Life.beat()")
    t2 = await tab(); check('R09.1 a second copy while the first is alive: nothing in the log', await t2.evaluate(L) == [], await t2.evaluate("Life.list()"))
    t3 = await tab(); check('R09.2 a third one: nothing either', await t3.evaluate(L) == [] and await t3.evaluate("Object.keys(Life.all()).length") == 3, await t3.evaluate("[Life.list(), Life.all()]"))
    # one in the background, then on the screen again
    await pg.evaluate("Life.save({ vis: 'hidden', t: Date.now() - 600000 })"); await t3.reload(); await t3.wait_for_function(READY, timeout=20000); await t3.wait_for_timeout(4200)
    w = await t3.evaluate(L); check('R09.3 a copy reloaded: «открыта заново» about itself; the one asleep in the background is alive, not «closed by iPhone»', w == ['reload'], await t3.evaluate("Life.list()"))
    await t3.evaluate("Life.clear()"); await t2.evaluate("Life.plan('update')"); await t2.reload(); await t2.wait_for_function(READY, timeout=20000); await t2.wait_for_timeout(1500)
    w = await t2.evaluate(L); check('R09.4 an update of one copy: said as an update', w == ['update'], await t2.evaluate("Life.list()"))
    # a real fall-over of one of them (the page's process is killed), the others alive
    await t2.evaluate("Life.clear()"); await t3.close(); await t2.wait_for_timeout(300)
    if not WEBKIT:
        await pg.evaluate("Life.beat()")
        try: await pg.goto('chrome://crash', timeout=4000)
        except Exception: pass
        await asyncio.sleep(1); t4 = await tab(); r = await t4.evaluate("Life.list()")
        check('R09.5 a real fall-over of the page: «Закрылось, когда было на экране», once', [x['why'] for x in r if x['why'] == 'crash'] == ['crash'], r)
        check('R09.6 the live copy keeps its record, the ended ones are gone', await t4.evaluate("Object.keys(Life.all()).length") == 2, await t4.evaluate("Life.all()"))
        pg = t4
    else: pg = t2
    # no lock support (an old iPhone): works as before, from the last record
    r = await pg.evaluate("(async () => { Life.clear(); const q = navigator.locks.query; navigator.locks.query = undefined; Life.prev = { id: 'x1', t: Date.now() - 3000, vis: 'visible', closed: false, ctx: 'карта', build: APP_BUILD }; Life.save({}); const m = Life.all(); m.x1 = Life.prev; localStorage.setItem(Life.K, JSON.stringify(m)); Life.record(APP_BUILD); await new Promise(z => setTimeout(z, 8500)); navigator.locks.query = q; return Life.list().map(e => e.why); })()")
    check('R09.7 a browser without locks: a record that nobody answers for — «not known», not «fell over» (v222)', r == ['unknown'], r)
    c = await pg.evaluate("(() => { const k = Gen.st; Gen.st = { ...k, built: 'run' }; const c = Life.ctx(); Gen.st = k; return c; })()")
    check('R09.8 the log names the phase of the search and the number of requests, no coordinates', 'построение' in c and 'запросов' in c and '32.' not in c and '34.' not in c, c)
    check('R09.9 no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def main():
    async with async_playwright() as p:
        async def run(f):
            try: await f
            except Exception as e: check(f'{f.__name__}: ran to the end', False, str(e)[:400])
        await asyncio.gather(run(r03(p)), run(r09(p)))
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
