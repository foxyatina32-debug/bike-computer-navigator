# v167: the splash is a picture (splash.jpg — the rider with his Trek and «Веллобанда»): loaded and shown whole on the phone,
# a blurred copy fills a wide screen, gone by itself after ~1.8 s (or on a tap), not shown again within 30 s; the service
# worker keeps the picture for offline starts. Run: python3 tests/splash.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
OUT = os.environ.get('SPLASH_SHOTS')
ST = """(() => { const s = document.getElementById('splash'); if (!s) return null; const i = s.querySelector('.sp-img'), r = i.getBoundingClientRect(), k = s.getBoundingClientRect();
  return { ld: s.classList.contains('ld'), nat: [i.naturalWidth, i.naturalHeight], img: [i.clientWidth, i.clientHeight], scr: [k.width, k.height], op: getComputedStyle(i).opacity }; })()"""
async def main():
    url = serve(9167)
    async with async_playwright() as p:
        for vp in ((390, 844), (1280, 800)):
            b = await p.chromium.launch(); ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2)
            await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false })")
            await ctx.route('**/*', Mocks().handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto(url + '?lang=ru'); await pg.wait_for_timeout(700)
            r = await pg.evaluate(ST)
            if OUT: await pg.screenshot(path=f'{OUT}/splash-{vp[0]}.png')
            check(f'[{vp[0]}px] the splash picture is loaded and shown', r and r['ld'] and r['nat'] == [1080, 2160] and float(r['op']) > .9, r)
            check(f'[{vp[0]}px] the picture is whole on the screen (contain)', r and abs(r['img'][0] - r['scr'][0]) < 1 and abs(r['img'][1] - r['scr'][1]) < 1, r)
            await pg.wait_for_timeout(1800)
            check(f'[{vp[0]}px] gone by itself after ~1.8 s', await pg.evaluate("!document.getElementById('splash')"))
            await pg.reload(); await pg.wait_for_timeout(400)
            check(f'[{vp[0]}px] not shown again within 30 s', await pg.evaluate("!document.getElementById('splash')"))
            check(f'[{vp[0]}px] no JS errors', not errs, errs[:3])
            await b.close()
        b, ctx, pg, log = await open_app(p, url, Mocks(), sw=True); await pg.wait_for_timeout(2500)
        c = await pg.evaluate("caches.open('velo-me-shell-v2').then(c => c.keys()).then(k => k.map(r => new URL(r.url).pathname.split('/').pop()))")
        check('the service worker keeps splash.jpg for offline starts', 'splash.jpg' in c, c)
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
