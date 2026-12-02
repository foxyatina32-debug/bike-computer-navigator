# v184: «Куда поедем?» → «Кольцо»: up to 10 routes — built loops fill what the ready routes leave (5 directions × 2 shapes;
# the same roads twice kept once; several the same way numbered); the check for one-way streets (OpenStreetMap) no longer
# holds a loop back from the list; «Ещё варианты» is never off — a press while loops are being built starts a new batch.
# Run: python3 tests/v184.py
import asyncio, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

class SlowOw(Mocks):
    # the one-way check of OpenStreetMap hangs (a busy server): it must not hold the built loops back
    # BRouter answers in 0.4 s (as a real server does, so «loops are being built» lasts a moment)
    def __init__(s): super().__init__(); s.ow = 0; s.late = []
    def later(s, sec, f):   # answered later without holding up the other requests
        async def go():
            await asyncio.sleep(sec)
            try: await f()
            except Exception: pass
        s.late.append(asyncio.ensure_future(go()))
    async def handle(s, route):
        if 'overpass' in route.request.url and '%2F*ow*%2F' in (route.request.post_data or ''):
            s.ow += 1; s.later(40, lambda: route.fulfill(json={'elements': []})); return
        if 'brouter.de' in route.request.url:
            s.later(0.4, lambda: Mocks.handle(s, route)); return
        return await super().handle(route)

SHOWN = "Gen.shown.map(x => ({k: x.kind, n: x.name, len: Math.round(x.len), loop: x.loop}))"
async def main():
    url = serve(9184)
    async with async_playwright() as p:
        m = SlowOw()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(32.09, 34.88))
        await pg.wait_for_timeout(1200)
        await pg.evaluate("RO.engine = 'brouter'; genRun({type: 'loop', km: 20, terrain: 'mixed', climb: 'any'}); 0")
        t0 = time.time()
        await pg.wait_for_function("Gen.st.built !== 'run'", timeout=35000)
        dt = time.time() - t0
        r = await pg.evaluate(SHOWN)
        gen = [x for x in r if x['k'] == 'gen']
        check('1. «Кольцо», no ready routes around: 10 built loops in the list', len(r) == 10 and len(gen) == 10 and all(x['loop'] for x in gen), [x['n'] for x in r])
        check('1b. every loop about 20 km (±12 %)', all(abs(x['len'] - 20000) <= 2400 for x in gen), [x['len'] for x in gen])
        check('1c. names differ (several the same way are numbered)', len({x['n'] for x in gen}) == len(gen), [x['n'] for x in gen])
        mids1 = await pg.evaluate("Gen.shown.filter(x => x.kind === 'gen').map(x => x.mid[0].toFixed(4) + ',' + x.mid[1].toFixed(4))")
        check('2. the one-way check hangs, yet the loops are done in time (not waiting for it)', m.ow > 0 and dt < 30, {'ow_requests': m.ow, 'seconds': round(dt, 1)})
        # «Ещё варианты» while loops are being built
        await pg.evaluate("genMore(); 0"); await pg.wait_for_timeout(50)
        s = await pg.evaluate("({run: Gen.st.built, off: document.getElementById('gen-more').disabled, bt: Gen.bt})")
        check('3. «Ещё варианты» stays on while loops are being built', s['run'] == 'run' and not s['off'], s)
        await pg.click('#gen-more'); await pg.wait_for_timeout(50)
        s2 = await pg.evaluate("Gen.bt")
        check('3b. a press while building starts a new batch (the old one dropped)', s2 == s['bt'] + 1, {'before': s['bt'], 'after': s2})
        await pg.wait_for_function("Gen.st.built === 'ok'", timeout=35000)
        MIDS = "Gen.shown.filter(x => x.kind === 'gen').map(x => x.mid[0].toFixed(4) + ',' + x.mid[1].toFixed(4))"
        r2 = await pg.evaluate(MIDS)
        check('3c. the new batch: 10 loops again, other ones', len(r2) == 10 and len(set(r2) - set(mids1)) >= 8, r2)
        # a direction asked: the loops stay on that side
        await pg.evaluate("genRun({type: 'loop', km: 20, dir: 0, terrain: 'mixed', climb: 'any'}); 0"); await pg.wait_for_timeout(100)
        await pg.wait_for_function("Gen.st.built !== 'run'", timeout=35000)
        nb = await pg.evaluate("Gen.shown.filter(x => x.kind === 'gen').map(x => x.mid[0] > 32.09)")
        check('4. «на север»: 10 loops, all north of the start', len(nb) == 10 and all(nb), nb)
        check('5. no JS errors', not log['errors'], log['errors'][:3])
        for t in m.late: t.cancel()
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
