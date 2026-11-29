# v167: the animated splash and the new name «Веллобанда». The rider (splash-me.jpg) first, then the gang (splash-gang.jpg)
# with the camera running along the faces, «ВЕЛЛОБАНДА» letter by letter (VELLOBANDA in English / Hebrew) and the subtitle;
# gone by itself after ~3 s or on a tap, not shown again within 30 s; reduced motion → the last frame, shorter; the service
# worker keeps both pictures; the name in the title, the home-screen name, the manifest. Run: python3 tests/splash.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
OUT = os.environ.get('SPLASH_SHOTS')
ST = """(() => { const s = document.getElementById('splash'); if (!s) return null; const op = q => +getComputedStyle(s.querySelector(q)).opacity;
  const me = s.querySelector('.sp-me'), g = s.querySelector('.sp-gang');
  return { me: op('.sp-me'), gang: op('.sp-gang'), name: document.getElementById('sp-name').textContent, letters: [...s.querySelectorAll('#sp-name i')].map(i => +getComputedStyle(i).opacity),
    sub: op('.sp-sub'), nat: [me.naturalWidth, g.naturalWidth], pos: getComputedStyle(g).objectPosition }; })()"""
async def run(p, url, vp, lang='ru', reduced=False):
    b = await p.chromium.launch(); ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, reduced_motion='reduce' if reduced else 'no-preference')
    await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false })")
    await ctx.route('**/*', Mocks().handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(url + f'?lang={lang}')
    return b, pg, errs
async def main():
    url = serve(9167)
    async with async_playwright() as p:
        for vp in ((390, 844), (1280, 800)):
            b, pg, errs = await run(p, url, vp)
            await pg.wait_for_timeout(650); a = await pg.evaluate(ST)
            if OUT: await pg.screenshot(path=f'{OUT}/splash-{vp[0]}-a.png')
            await pg.wait_for_timeout(1150); m = await pg.evaluate(ST)
            if OUT: await pg.screenshot(path=f'{OUT}/splash-{vp[0]}-b.png')
            await pg.wait_for_timeout(650); z = await pg.evaluate(ST)
            if OUT: await pg.screenshot(path=f'{OUT}/splash-{vp[0]}-c.png')
            check(f'[{vp[0]}px] first the rider (the gang not yet)', a and a['nat'] == [900, 1290] and a['me'] > .9 and a['gang'] < .1, a)
            check(f'[{vp[0]}px] then the gang, the camera moving along the faces', m and m['gang'] > .5 and m['pos'] != '88% 50%' and z['pos'] != m['pos'], [m and m['pos'], z and z['pos']])
            check(f'[{vp[0]}px] «ВЕЛЛОБАНДА» letter by letter, then the subtitle', z and z['name'] == 'ВЕЛЛОБАНДА' and min(z['letters']) > .9 and z['sub'] > .5 and a['letters'][0] < .1, z)
            await pg.wait_for_timeout(1100)
            check(f'[{vp[0]}px] gone by itself after ~3 s', await pg.evaluate("!document.getElementById('splash')"))
            await pg.reload(); await pg.wait_for_timeout(400)
            check(f'[{vp[0]}px] not shown again within 30 s', await pg.evaluate("!document.getElementById('splash')"))
            check(f'[{vp[0]}px] the name: title, home-screen name', await pg.evaluate("document.title === 'Веллобанда' && document.querySelector('meta[name=apple-mobile-web-app-title]').content === 'Веллобанда'"))
            check(f'[{vp[0]}px] no JS errors', not errs, errs[:3])
            await b.close()
        b, pg, errs = await run(p, url, (390, 844))
        await pg.wait_for_timeout(700); await pg.mouse.click(200, 400); await pg.wait_for_timeout(600)
        check('a tap ends the splash at once', await pg.evaluate("!document.getElementById('splash')")); await b.close()
        b, pg, errs = await run(p, url, (390, 844), reduced=True)
        await pg.wait_for_timeout(500); r = await pg.evaluate(ST); await pg.wait_for_timeout(1000)
        check('reduced motion: the last frame at once (the gang, the name), gone sooner', r and r['gang'] > .9 and min(r['letters']) > .9 and await pg.evaluate("!document.getElementById('splash')"), r); await b.close()
        for lang in ('en', 'he'):
            b, pg, errs = await run(p, url, (390, 844), lang)
            await pg.wait_for_timeout(2500); r = await pg.evaluate(ST)
            check(f'{lang}: «VELLOBANDA», title translated', r and r['name'] == 'VELLOBANDA' and await pg.evaluate("document.title") == 'Vellobanda' and not errs, [r and r['name'], errs[:2]]); await b.close()
        m = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima', 'manifest.webmanifest'), encoding='utf-8'))
        check('the manifest: «Веллобанда»', m['name'] == 'Веллобанда' and m['short_name'] == 'Веллобанда', m['name'])
        b, ctx, pg, log = await open_app(p, url, Mocks(), sw=True); await pg.wait_for_timeout(2500)
        c = await pg.evaluate("caches.open('velo-me-shell-v2').then(c => c.keys()).then(k => k.map(r => new URL(r.url).pathname.split('/').pop()))")
        check('the service worker keeps both splash pictures for offline starts', 'splash-me.jpg' in c and 'splash-gang.jpg' in c, c)
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
