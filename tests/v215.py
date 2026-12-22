# v215: the audit of build 214. 1 — MTB routes by BRouter's «mtb» profile (the server answers 500 to «mtb-zossebart»), «сложный» in
# «Из точки в точку» has BRouter variants again; 2 — the bar of the big riding panel (new view) shows the part of the route ridden;
# 3 — the installed app: the root is 100vh (iPhone opened it one status bar short); 4 — «Повёрнута» under the compass and «MTB XC»;
# 5 — unnamed ways without «без названия»; 6 — «Добавить остановку» readable; 7 — on a pause the big panel with «▶ Продолжить»; 8 — SOS.
# Run: python3 tests/v215.py
import asyncio, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = [[32.09, 34.88 + i * 0.0005, 40] for i in range(41)]
class M(Mocks):   # the public BRouter as it is now
    profs = []
    async def handle(s, route):
        u = route.request.url
        if 'brouter.de' in u:
            pr = u.split('profile=')[1].split('&')[0]; s.profs.append(pr)
            if 'zossebart' in pr: return await route.fulfill(status=500, body='')
        return await super().handle(route)
LUM = """(sel) => { const px = c => c.match(/[\\d.]+/g).map(Number), f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }, L = c => .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]);
  const e = document.querySelector(sel); let bg = null; for (let x = e; x && !bg; x = x.parentElement) { const c = px(getComputedStyle(x).backgroundColor); if (c.length === 3 || c[3] > .85) bg = c; }
  const a = L(px(getComputedStyle(e).color)), b = L(bg); return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(1); }"""
async def routing(p):
    m = M(); m.profs = []; url = serve(9515)
    b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=[['velo:routeOpts', json.dumps({'bike': 'xc', 'terrain': 'mixed', 'engine': 'brouter'})], ['velo:settings', json.dumps({'theme': 'md'})]])
    for bike in ('xc', 'trail', 'emtb'):
        for terr in ('mixed', 'off'):
            m.profs.clear(); r = await pg.evaluate(f"brouterRoute0([[32.09, 34.88], [32.12, 34.9]], '{bike}', '{terr}').then(r => r.engine)")
            check(f'1.1 {bike}, {terr}: by «mtb», in one request', 'BRouter · mtb ·' in r and m.profs == ['mtb'], (r, m.profs))
    for diff in ('medium', 'hard'):
        m.profs.clear()
        await pg.evaluate(f"openAB(); AB.a = [32.09, 34.88]; AB.b = [32.12, 34.9]; AB.kind = 'one'; AB.terr = 'mixed'; AB.diff = '{diff}'; abRender(); $('#ab-go').disabled = false; $('#ab-go').click()")
        await pg.wait_for_function('!AB.busy', timeout=30000)
        v = await pg.evaluate('AB.vars.map(x => x.prof)')
        check(f'1.2 «Из точки в точку», {diff}: BRouter answers by «mtb»', v and set(v) == {'mtb'} and set(m.profs) == {'mtb'}, (v, m.profs))
    await pg.evaluate("showTab('routes'); routeSeg('plan'); Plan.wps = []; addWp([32.1, 34.9], 'Парк'); addWp([32.11, 34.92], 'Кафе'); buildPlan()")
    await pg.wait_for_selector('#r-addstop', state='attached', timeout=20000); await pg.wait_for_timeout(500)
    c = await pg.evaluate(LUM, '#r-addstop')
    check('6. «Добавить остановку» on white: contrast at least 4.5 (was 2.4)', c >= 4.5, c)
    check('1.3 no JS errors', not log['errors'], log['errors'][:3]); await b.close()
async def riding(p):
    url = serve(9516)
    for theme in ('md', 'green'):
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', M(), viewport=(430, 932), storage=[['velo:settings', json.dumps({'theme': theme, 'preRide': False})], ['velo:ui2force', 'true']])
        await pg.evaluate('navigator.geolocation.clearWatch(GPS.watch)')
        BAR = "({ mode: UI2.mode, nav: $('#u2-bar').classList.contains('nav'), w: parseFloat($('#u2-bar').style.width), pct: Nav.pctDone || 0, bg: getComputedStyle($('#u2-bar')).backgroundImage, shown: $('#u2-bar').offsetParent !== null })"
        await pg.evaluate(f"Nav.set({{ name: 'Т', coords: {json.dumps(ROUTE)}, noAsk: true }}); showTab('rec')"); await pg.wait_for_timeout(700)
        await pg.tap('#u2-go'); await pg.wait_for_timeout(300); t0 = int(time.time() * 1000)
        for k in range(16):
            await pg.evaluate(f"onFix({{ coords: {{ latitude: 32.09, longitude: {34.88 + k * 0.001}, accuracy: 5, altitude: 50, altitudeAccuracy: 5, speed: {0 if k == 15 else 5}, heading: 90 }}, timestamp: {t0 + k * 20000} }})"); await pg.wait_for_timeout(60)
        await pg.wait_for_timeout(900); a = await pg.evaluate(BAR)
        check(f'[{theme}] 2.1 the big panel: the bar is the part of the route ridden (about 75 %), not the speed', a['mode'] == 'ride' and a['shown'] and a['nav'] and 65 < a['w'] < 85 and abs(a['w'] - a['pct']) < 1 and a['bg'] == 'none', a)
        # 7: a pause
        await pg.tap('#u2-pause'); await pg.wait_for_timeout(500)
        P = "(() => { const r = s => { const e = $(s).getBoundingClientRect(); return [Math.round(e.width), Math.round(e.height), Math.round(e.top), Math.round(e.bottom)]; }; return { st: Ride.status, mode: UI2.mode, txt: $('#u2-pause').textContent, label: $('#u2-pause').getAttribute('aria-label'), p: r('#u2-pause'), stop: r('#u2-stop'), tabs: getComputedStyle($('.tabs')).visibility, tt: r('.tabs'), panel: r('#u2p'), over: $('#u2-pause').scrollWidth > $('#u2-pause').clientWidth }; })()"
        a = await pg.evaluate(P)
        check(f'[{theme}] 7.1 on a pause the big panel stays: «▶ Продолжить» and ■ Стоп at least 60 px high', a['st'] == 'paused' and a['mode'] == 'pause' and 'Продолжить' in a['txt'] and 'Продолжить' in a['label'] and a['p'][1] >= 60 and a['stop'][1] >= 60 and not a['over'], a)
        check(f'[{theme}] 7.2 … and the tabs are in sight under it', a['tabs'] == 'visible' and a['panel'][3] <= a['tt'][2], (a['panel'], a['tt']))
        await pg.tap('#u2-up'); await pg.wait_for_timeout(300); a = await pg.evaluate("({ m: UI2.mode, old: $('#hud-panel').offsetParent !== null })")
        check(f'[{theme}] 7.3 ⌃ on a pause still brings the old panel with all the numbers', a['m'] == '' and a['old'], a)
        await pg.evaluate("UI2.peek = 0; u2Sync()"); await pg.wait_for_timeout(200)
        await pg.tap('#u2-pause'); await pg.wait_for_timeout(400); a = await pg.evaluate(P)
        check(f'[{theme}] 7.4 «Продолжить» goes on recording, the button is «Пауза» again', a['st'] == 'rec' and a['mode'] == 'ride' and 'Пауза' in a['txt'] and a['label'] == 'Пауза' and a['tabs'] == 'hidden', a)
        await pg.evaluate('Nav.stop()'); await pg.wait_for_timeout(700); a = await pg.evaluate(BAR)
        check(f'[{theme}] 2.2 no route: the speed bar as before', not a['nav'] and 'gradient' in a['bg'], a)
        # 4: the label under the compass, the bike's name
        await pg.evaluate("$('#compass-lbl').textContent = 'Повёрнута'"); a = await pg.evaluate("(r => [r.left, r.right])($('#compass-lbl').getBoundingClientRect())")
        check(f'[{theme}] 4.1 «Повёрнута» stays on the screen (was 6 px off the left edge)', a[0] >= 0, a)
        a = await pg.evaluate("(() => { const e = $('#t-mode'); e.style.maxWidth = (e.getBoundingClientRect().width - 3) + 'px'; const s = [...e.children].find(x => /MTB/.test(x.textContent)) || e, h = s.getBoundingClientRect().height; e.style.maxWidth = ''; return h; })()")
        check(f'[{theme}] 4.2 «MTB XC» stays on one line when a few pixels short', a < 30, a)
        # 8: SOS
        await pg.evaluate('SOS.open()'); await pg.wait_for_timeout(300)
        a = await pg.evaluate("[...document.querySelectorAll('.sos-call .btn, #sos-share, #sos-copy')].map(e => Math.round(e.getBoundingClientRect().height))")
        check(f'[{theme}] 8. SOS: the calls at least 52 px high, the others 48', len(a) == 5 and min(a[2:]) >= 52 and min(a[:2]) >= 48, a)
        check(f'[{theme}] 9. no JS errors', not log['errors'], log['errors'][:3]); await b.close()
async def small(p):
    url = serve(9517)
    for vp in ((320, 568), (375, 667)):
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', M(), viewport=vp, storage=[['velo:settings', json.dumps({'theme': 'md', 'preRide': False})], ['velo:ui2force', 'true']])
        await pg.evaluate("Ride.start()"); await pg.wait_for_timeout(700); await pg.tap('#u2-pause'); await pg.wait_for_timeout(500)
        a = await pg.evaluate("(() => { const e = $('#u2-pause'), r = document.createRange(); r.selectNodeContents(e); const t = r.getBoundingClientRect(), q = e.getBoundingClientRect(); return { fit: t.left >= q.left + 2 && t.right <= q.right - 2, top: Math.round($('#u2p').getBoundingClientRect().top) }; })()")
        check(f'7.5 {vp[0]} px: «▶ Продолжить» fits its button', a['fit'] and a['top'] > 0, a)
        for fam in ('Roboto, sans-serif', 'DejaVu Sans, Verdana, sans-serif'):   # the phone's font and a wide fallback
            a = await pg.evaluate("(fam) => { const e = $('#u2-pause'); e.style.fontFamily = fam; const r = document.createRange(); r.selectNodeContents(e); const t = r.getBoundingClientRect(), q = e.getBoundingClientRect(); e.style.fontFamily = ''; return { text: Math.round(t.width), button: Math.round(q.width) }; }", fam)
            check(f'7.6 {vp[0]} px, {fam.split(",")[0]}: «▶ Продолжить» with room to spare', a['text'] + 4 <= a['button'], a)
        await pg.evaluate('SOS.open()'); await pg.wait_for_timeout(300)
        a = await pg.evaluate("(() => { const x = $('#ask-sos .box'); x.scrollTop = 1e6; const r = $('#sos-x').getBoundingClientRect(); return { bottom: Math.round(r.bottom), h: innerHeight }; })()")
        check(f'8.1 {vp[0]} px: «Закрыть» of the SOS window can be reached', a['bottom'] <= a['h'], a); await b.close()
    # 3: the installed app
    b, ctx, pg, log = await open_app(p, url + '?lang=ru', M(), viewport=(430, 873))
    a = await pg.evaluate("[...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch { return []; } }).filter(r => r.media && /display-mode/.test(r.media.mediaText) && /100vh/.test(r.cssText)).map(r => r.cssText.replace(/\\s+/g, ' '))")
    check('3.1 the installed app: html and body are 100vh; nothing left of the longer map of v209', len(a) == 1 and 'standalone' in a[0] and 'fullscreen' in a[0] and await pg.evaluate("typeof mapGap === 'undefined'"), a)
    await pg.set_viewport_size({'width': 430, 'height': 932}); await pg.wait_for_timeout(500)
    a = await pg.evaluate("[$('#map').getBoundingClientRect().bottom, map.getSize().y, innerHeight - $('.tabs').getBoundingClientRect().bottom]")
    check('3.2 iOS grows the page a moment after the start: the map and the tabs follow to the new bottom', a[0] == 932 and a[1] == 932 and a[2] < 20, a); await b.close()
async def main():
    async with async_playwright() as p: await asyncio.gather(routing(p), riding(p), small(p))
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)
asyncio.run(main())
