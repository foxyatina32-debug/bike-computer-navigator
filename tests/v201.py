# v201: the splash comes alive — the picture slowly comes closer (+6% over the splash, clipped to its frame, the frame itself
# stays put above the readout); «reduce motion» → no zoom. The name «ВЕЛОБАНДА» in the team jersey's colours: white letters,
# a red outline, a black edge under it. Run: python3 tests/v201.py
import asyncio, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, launch
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
Z = """(() => { const s = document.getElementById('splash'); if (!s) return null; const e = s.querySelector('.sp-end'), f = s.querySelector('.sp-pic'), m = new DOMMatrix(getComputedStyle(e).transform), r = f.getBoundingClientRect(), i = document.querySelector('#sp-name i');
  return { scale: Math.round(m.a * 1000) / 1000, anim: getComputedStyle(e).animationName, clip: getComputedStyle(f).overflow, frame: [Math.round(r.top), Math.round(r.bottom), Math.round(r.width)],
    hud: Math.round(document.querySelector('.sp-hud').getBoundingClientRect().top), filter: i && getComputedStyle(i).filter, bg: i && getComputedStyle(i).backgroundImage }; })()"""
async def start(p, url, vp, reduced=False):
    b, ctx = await launch(p, viewport={'width': vp[0], 'height': vp[1]}, reduced_motion='reduce' if reduced else 'no-preference')
    await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false })")
    await ctx.route('**/*', Mocks().handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(url + '?lang=ru', wait_until='commit'); await pg.wait_for_selector('#splash .sp-pic', timeout=4000)
    return b, pg, errs
async def main():
    url = serve(9201)
    async with async_playwright() as p:
        for vp in ((390, 844), (1280, 800)):
            b, pg, errs = await start(p, url, vp)
            a = await pg.evaluate(Z); await pg.wait_for_timeout(2500); z = await pg.evaluate(Z)
            check(f'1. [{vp[0]}px] the picture comes closer: it starts near full size and grows (≤ 6%)', a and z and a['anim'] == 'spZoom' and a['scale'] < 1.03 and z['scale'] > a['scale'] + .01 and z['scale'] <= 1.0601, [a and a['scale'], z and z['scale']])
            check(f'2. [{vp[0]}px] the zoom is clipped to the picture\'s frame; the frame stays put, the readout right below it', a and z and z['clip'] == 'hidden' and a['frame'] == z['frame'] and abs(z['frame'][1] - z['hud']) <= 1, [a and a['frame'], z and z['frame'], z and z['hud']])
            f = z and z['filter'] or ''
            reds, blacks = f.count('rgb(212, 20, 28)'), f.count('rgb(17, 17, 17)')
            check(f'3. [{vp[0]}px] the name in the jersey\'s colours: white letters, a red outline, a black edge', z and 'rgb(255, 255, 255)' in z['bg'] and reds >= 4 and blacks >= 1, [z and z['bg'][:60], f[:120]])
            check(f'no JS errors ({vp[0]}px)', not errs, errs[:3])
            await b.close()
        b, pg, errs = await start(p, url, (390, 844), reduced=True); await pg.wait_for_timeout(1000); r = await pg.evaluate(Z)
        check('4. reduce motion: no zoom', r and r['anim'] == 'none' and r['scale'] == 1, r and [r['anim'], r['scale']]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
