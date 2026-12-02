# v167: the new name «Веллобанда» and the splash; v168: «the bike computer boots» readout under the video (what it is, the systems
# ticked one by one, «ПОЕХАЛИ»), Russo One kept in the app; the name «ВЕЛЛОБАНДА» in Unbounded over the foot of the video (the video carries no title); — the gang's video (splash.mp4, 720×1280, H.264, no sound, ~5 s): plays
# muted inline, whole on the phone (contain), its last frame blurred fills a wide screen; gone when the video ends (well
# before 6.5 s) or on a tap; not shown again within 30 s; the video not playing (no autoplay — Low Power Mode, an error,
# no network) or «reduce motion» → its last frame (splash-end.jpg) for a moment; the service worker keeps the last frame
# and leaves the video to the browser (Safari asks for it in pieces); the name in the title, the home screen, the manifest.
# Run: python3 tests/splash.py
import asyncio, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, launch
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
DIMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima')
HUD = """(() => { const s = document.getElementById('splash'); if (!s) return null; const t = document.getElementById('sp-tag'), v = s.querySelector('.sp-vid');
  return { tag: t.textContent, chips: [...document.querySelectorAll('#sp-chips span')].map(x => x.textContent), go: document.getElementById('sp-go').textContent, op: Math.min(+getComputedStyle(t).opacity, ...[...document.querySelectorAll('#sp-chips span')].map(x => +getComputedStyle(x).opacity)),
    font: getComputedStyle(t).fontFamily, font_ok: document.fonts.check("20px 'Russo One'", 'ВЕЛО'), tagTop: t.getBoundingClientRect().top, vidBottom: v.getBoundingClientRect().bottom,
    name: document.getElementById('sp-name').textContent, nameOp: Math.min(...[...document.querySelectorAll('#sp-name i')].map(x => +getComputedStyle(x).opacity)), nameFont: getComputedStyle(document.getElementById('sp-name')).fontFamily,
    name_ok: document.fonts.check("900 20px 'Unbounded'", 'ВЕЛО'), nameBottom: document.getElementById('sp-name').getBoundingClientRect().bottom, hudTop: document.querySelector('.sp-hud').getBoundingClientRect().top, vw: innerWidth,
    nameL: document.getElementById('sp-name').getBoundingClientRect().left, nameR: document.getElementById('sp-name').getBoundingClientRect().right }; })()"""
ST = """(() => { const s = document.getElementById('splash'); if (!s) return null; const v = s.querySelector('.sp-vid'), e = s.querySelector('.sp-end'), r = v.getBoundingClientRect();
  return { t: v.currentTime, paused: v.paused, muted: v.muted, inline: v.playsInline, vw: v.videoWidth, vh: v.videoHeight, box: [Math.round(r.width), Math.round(r.height)], fit: getComputedStyle(v).objectFit,
    still: s.classList.contains('still'), endW: e.naturalWidth, endOp: +getComputedStyle(e).opacity }; })()"""
async def run(p, url, vp, lang='ru', reduced=False, block_video=False):
    b, ctx = await launch(p, viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, reduced_motion='reduce' if reduced else 'no-preference')
    await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false })")
    m = Mocks()
    async def handle(route):
        if block_video and route.request.url.endswith('/splash.mp4'): return await route.abort()
        return await m.handle(route)
    await ctx.route('**/*', handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    # WebKit fires «load» late on a cold start (the splash is half over by then): the clock starts when the page arrives
    await pg.goto(url + f'?lang={lang}', wait_until='commit' if os.environ.get('VELO_BROWSER') == 'webkit' else 'load')
    return b, pg, errs
# The state taken in the same step that sees the condition (the splash can go between a wait and a separate read); the splash
# going away (.out) or showing its still frame does not count as success; a JS error is raised, only a timeout gives None.
async def splash_sample(pg, snapshot, condition, *, timeout, polling):
    try:
        handle = await pg.wait_for_function(f"""() => {{ const state = {snapshot};
            return state && !document.querySelector('#splash.out') && ({condition}) ? state : false; }}""", timeout=timeout, polling=polling)
    except PlaywrightTimeoutError:
        return None
    try: return await handle.json_value()
    finally: await handle.dispose()
async def gone_within(pg, ms):
    t0 = time.time()
    while time.time() - t0 < ms / 1000:
        if await pg.evaluate("!document.getElementById('splash')"): return round((time.time() - t0) * 1000)
        await pg.wait_for_timeout(100)
    return None
async def main():
    sz = os.path.getsize(os.path.join(DIMA, 'splash.mp4')); head = open(os.path.join(DIMA, 'splash.mp4'), 'rb').read(64)
    check('splash.mp4: small (< 1 MB), ready to start playing at once (moov before mdat)', sz < 1_000_000 and b'moov' in open(os.path.join(DIMA, 'splash.mp4'), 'rb').read(4096), sz)
    url = serve(9167)
    async with async_playwright() as p:
        if os.environ.get('VELO_BROWSER') == 'webkit':   # WebKit's first video decode on a cold machine is slow: one start to warm it up
            b, pg, errs = await run(p, url, (390, 844)); await pg.wait_for_timeout(3000); await b.close()
        for vp in ((390, 844), (1280, 800)):
            b, pg, errs = await run(p, url, vp); t0 = time.monotonic()
            await pg.wait_for_timeout(1500); r = await pg.evaluate(ST)
            check(f'[{vp[0]}px] the video plays, muted, inline, 720×1280', r and not r['paused'] and r['t'] > .3 and r['muted'] and r['inline'] and [r['vw'], r['vh']] == [720, 1280] and not r['still'], r)
            check(f'[{vp[0]}px] the video is whole (contain) above the readout (172 px kept below it)', r and r['fit'] == 'contain' and r['box'] == [vp[0], vp[1] - 172], r)
            # the readout fades in on its own CSS clock (the last chip 3.85–4.15 s from when its animation is applied); a slow
            # machine applies it late (WebKit on GitHub), so the state is taken once it is shown, not after a fixed 2.9 s.
            # («ПОЕХАЛИ» fades in 4.15–5.15 s, about when the video ends — its text is checked, not its fade.)
            h = await splash_sample(pg, HUD, """state.op > .9 && !document.querySelector('#splash.still')
              && +getComputedStyle(document.querySelector('.sp-hud')).opacity > .9""", timeout=4000, polling=50)
            check(f'[{vp[0]}px] «the bike computer boots»: what it is, 4 systems ticked, «ПОЕХАЛИ», in Russo One, below the video', h and h['tag'] == 'MTB-ВЕЛОКОМПЬЮТЕР + НАВИГАТОР' and h['chips'] == ['✓GPS', '✓ТРОПЫ', '✓КАРТЫ ОФЛАЙН', '✓SOS'] and h['go'] == 'ПОЕХАЛИ ▶' and h['op'] > .9 and 'Russo One' in h['font'] and h['font_ok'] and h['tagTop'] >= h['vidBottom'] - 2, h)
            check(f'[{vp[0]}px] the name «ВЕЛЛОБАНДА» in Unbounded at the foot of the video, above the line, whole on the screen', h and h['name'] == 'ВЕЛЛОБАНДА' and h['nameOp'] > .9 and 'Unbounded' in h['nameFont'] and h['name_ok'] and h['nameBottom'] <= h['hudTop'] + 2 and h['nameL'] >= 0 and h['nameR'] <= h['vw'], h)
            g = await gone_within(pg, max(0, 6900 - (time.monotonic() - t0) * 1000))   # the same 6.9 s in all as before
            check(f'[{vp[0]}px] gone when the video ends (~5 s in all)', g is not None, g)
            await pg.reload(); await pg.wait_for_timeout(400)
            check(f'[{vp[0]}px] not shown again within 30 s', await pg.evaluate("!document.getElementById('splash')"))
            check(f'[{vp[0]}px] the name: title, home-screen name', await pg.evaluate("document.title === 'Веллобанда' && document.querySelector('meta[name=apple-mobile-web-app-title]').content === 'Веллобанда'"))
            check(f'[{vp[0]}px] no JS errors', not errs, errs[:3])
            await b.close()
        # v170: an iPhone with the island — the status bar (59 px) is see-through over the app: the whole frame below it
        for vp in ((390, 844), (430, 932), (375, 667)):
            b, pg, errs = await run(p, url, vp)
            await pg.evaluate("document.getElementById('splash').style.setProperty('--sat', '59px')"); await pg.wait_for_timeout(1200)
            g = await pg.evaluate("""(() => { const v = document.querySelector('.sp-vid'), r = v.getBoundingClientRect(), k = v.videoWidth / v.videoHeight;
              const w = Math.min(r.width, r.height * k), h = w / k, top = r.top + (r.height - h) / 2, hud = document.querySelector('.sp-hud').getBoundingClientRect().top;
              return { boxTop: r.top, top: Math.round(top), bottom: Math.round(top + h), hud: Math.round(hud), h: Math.round(h) }; })()""")
            check(f'[{vp[0]}×{vp[1]}] iPhone status bar 59 px: the whole frame is below it (the head at the top not hidden) and above the readout', g['boxTop'] >= 59 and g['top'] >= 59 and g['bottom'] <= g['hud'] + 1 and g['h'] > 300, g)
            await b.close()
        b, pg, errs = await run(p, url, (390, 844))
        await pg.wait_for_timeout(900); await pg.mouse.click(200, 400); await pg.wait_for_timeout(600)
        check('a tap ends the splash at once', await pg.evaluate("!document.getElementById('splash')")); await b.close()
        b, pg, errs = await run(p, url, (390, 844), block_video=True); t0 = time.monotonic()
        # the last frame fades in (.35 s) once the video gives up — the state taken when it is shown, not after a fixed 0.6 s
        r = await splash_sample(pg, ST, "state.still && state.endW == 720 && state.endOp > .5", timeout=2000, polling=50)
        g = await gone_within(pg, max(0, 3100 - (time.monotonic() - t0) * 1000))   # the same 3.1 s in all as before
        check('the video does not load: its last frame instead, gone soon', r and r['still'] and r['endW'] == 720 and r['endOp'] > .5 and g is not None, [r, g]); await b.close()
        b, pg, errs = await run(p, url, (390, 844), reduced=True)
        await pg.wait_for_timeout(500); r = await pg.evaluate(ST); g = await gone_within(pg, 2000)
        check('reduce motion: no video, the last frame for a moment', r and r['still'] and g is not None, [r, g]); await b.close()
        for lang, name in (('en', 'Vellobanda'), ('he', 'Vellobanda')):
            b, pg, errs = await run(p, url, (390, 844), lang)
            await pg.wait_for_timeout(1500)
            check(f'{lang}: the title «{name}», the video plays', await pg.evaluate("document.title") == name and (await pg.evaluate(ST) or {}).get('t', 0) > .3 and not errs, errs[:2])
            h = await pg.evaluate(HUD)
            check(f'{lang}: the name in Latin letters', h and h['name'] == 'VELLOBANDA', h and h['name'])
            check(f'{lang}: the readout translated', h and (h['tag'], h['go']) == {'en': ('MTB BIKE COMPUTER + NAVIGATOR', "LET'S RIDE ▶"), 'he': ('מחשב רכיבה MTB + ניווט', 'יוצאים לדרך ◀')}[lang], h and [h['tag'], h['go']]); await b.close()
        m = json.load(open(os.path.join(DIMA, 'manifest.webmanifest'), encoding='utf-8'))
        check('the manifest: «Веллобанда»', m['name'] == 'Веллобанда' and m['short_name'] == 'Веллобанда', m['name'])
        b, ctx, pg, log = await open_app(p, url, Mocks(), sw=True); await pg.wait_for_timeout(2500)
        await pg.evaluate("fetch('splash.mp4', { headers: { Range: 'bytes=0-1000' } }).then(r => r.status)"); await pg.wait_for_timeout(500)
        c = await pg.evaluate("caches.open('velo-me-shell-v3').then(c => c.keys()).then(k => k.map(r => new URL(r.url).pathname.split('/').pop()))")
        check('the service worker keeps the last frame and the font for offline starts and leaves the video alone', 'splash-end.jpg' in c and 'russo-cyr.woff2' in c and 'russo-lat.woff2' in c and 'unbounded-cyr.woff2' in c and 'unbounded-lat.woff2' in c and 'splash.mp4' not in c, c)
        check('no JS errors (service worker page)', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
