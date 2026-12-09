# v200: the new splash — the gang's picture (splash.jpg, 720×1280: the team in «Велобанда» jerseys on the coast road at
# sunset) instead of the 5 s video; the name «ВЕЛОБАНДА» stands in the picture's sky, the light sweep runs inside the name
# (no box sliding past it over the sky); ≈4 s or a tap. Run: python3 tests/v200.py
import asyncio, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, launch
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
APP = os.environ.get('VELO_APP_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima')
GEO = """(() => { const s = document.getElementById('splash'); if (!s) return null; const e = s.querySelector('.sp-end'), r = s.querySelector('.sp-pic').getBoundingClientRect(), k = e.naturalWidth / e.naturalHeight;
  const w = Math.min(r.width, r.height * k), h = w / k, left = r.left + (r.width - w) / 2, top = r.top + (r.height - h) / 2, n = document.getElementById('sp-name').getBoundingClientRect(),
    a = getComputedStyle(document.getElementById('sp-name'), '::after');
  return { pic: [Math.round(left), Math.round(top), Math.round(w), Math.round(h)], name: [Math.round(n.left), Math.round(n.top), Math.round(n.right), Math.round(n.bottom)],
    op: Math.min(...[...document.querySelectorAll('#sp-name i')].map(x => +getComputedStyle(x).opacity)), sweepT: a.transform, sweepA: a.animationName }; })()"""
async def start(p, url, vp, reduced=False):
    b, ctx = await launch(p, viewport={'width': vp[0], 'height': vp[1]}, reduced_motion='reduce' if reduced else 'no-preference')
    await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false })")
    await ctx.route('**/*', Mocks().handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(url + '?lang=ru', wait_until='commit')
    return b, pg, errs
async def main():
    url = serve(9200)
    src = open(os.path.join(APP, 'index.html'), encoding='utf-8').read(); sw = open(os.path.join(APP, 'sw.js'), encoding='utf-8').read()
    check('1. the page preloads splash.jpg and the service worker keeps it; no splash video in the page', 'href="splash.jpg"' in src and "'./splash.jpg'" in sw and 'class="sp-vid"' not in src and 'splash.mp4' not in src and 'splash-end.jpg' not in src + sw)
    async with async_playwright() as p:
        for vp in ((390, 844), (375, 667), (1280, 800), (430, 932)):
            b, pg, errs = await start(p, url, vp); t0 = time.monotonic()
            try: h = await pg.wait_for_function(f"(() => {{ const g = {GEO}; return g && g.op > .9 && g.pic[2] > 0 ? g : false; }})()", timeout=4000, polling=50); g = await h.json_value()
            except Exception as e: g = None
            ok = g and g['name'][0] >= g['pic'][0] - 2 and g['name'][2] <= g['pic'][0] + g['pic'][2] + 2 and g['name'][1] >= g['pic'][1] and g['name'][3] <= g['pic'][1] + g['pic'][3] * .33
            check(f'2. [{vp[0]}×{vp[1]}] the name stands in the picture\'s sky (its top third), within the picture\'s width', ok, g)
            check(f'3. [{vp[0]}×{vp[1]}] the light sweep runs inside the name (no sliding box)', g and g['sweepT'] == 'none' and g['sweepA'] == 'spSweep', g and [g['sweepT'], g['sweepA']])
            await pg.wait_for_timeout(max(0, 3000 - (time.monotonic() - t0) * 1000))
            here = await pg.evaluate("!!document.getElementById('splash') && !document.querySelector('#splash.out')")
            gone = None
            while time.monotonic() - t0 < 5.5:
                if await pg.evaluate("!document.getElementById('splash')"): gone = round(time.monotonic() - t0, 1); break
                await pg.wait_for_timeout(100)
            check(f'4. [{vp[0]}×{vp[1]}] still on at 3 s, gone by ~4.5 s (it was ~5 s with the video)', here and gone is not None, [here, gone])
            check(f'no JS errors ({vp[0]}×{vp[1]})', not errs, errs[:3])
            await b.close()
        b, pg, errs = await start(p, url, (390, 844)); await pg.wait_for_selector('#splash .sp-end', timeout=4000); await pg.wait_for_timeout(700)
        await pg.mouse.click(200, 400); await pg.wait_for_timeout(600)
        check('5. a tap ends the splash at once', await pg.evaluate("!document.getElementById('splash')")); await b.close()
        b, pg, errs = await start(p, url, (390, 844), reduced=True); await pg.wait_for_selector('#splash.still', timeout=4000)
        r = await pg.evaluate(f"(() => {{ const g = {GEO}; return g && g.op; }})()")
        check('6. reduce motion: the picture and the name at once', r and r > .9, r); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
