# v223 (the ride screen of the new view): a big speed, a big arrow and metres. Nothing is cut, touches or covers a button — on small and
# large phones, lying, in every look and language, with long numbers and a long street; the old view and the off-route card as before.
# Run: python3 tests/v223.py [small mid looks langs old low …]
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
WIDE = os.environ.get('VELO_WIDEFONT') == '1'   # as on GitHub: a wide font instead of Roboto
def errs(log): return [e for e in log['errors'] if not (WEBKIT and 'due to access control checks' in e)]
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
A = (32.08, 34.88)
RT = [[32.08 + i * .0002, 34.88] for i in range(21)] + [[32.084, 34.88 + i * .0002] for i in range(1, 200)]
FIX = "([a, o, s, h]) => onFix({ coords: { latitude: a, longitude: o, accuracy: 5, altitude: 34, altitudeAccuracy: 5, speed: s, heading: h }, timestamp: Date.now() })"
# everything that is wrong on the ride screen now, as a list of words
LOOK = """(() => {
  const q = s => document.querySelector(s), R = e => e.getBoundingClientRect(), vis = e => !!e && !e.hidden && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && +getComputedStyle(e).opacity > .05;
  const T = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
  const hit = (a, b, g = 0) => a.left < b.right + g - .5 && b.left < a.right + g - .5 && a.top < b.bottom + g - .5 && b.top < a.bottom + g - .5;
  const bad = [], W = innerWidth, H = innerHeight, p = R(q('#u2p')), put = (n, r, box, m = 0) => { if (r.left < box.left + m - .5 || r.right > box.right - m + .5 || r.top < box.top - .5 || r.bottom > box.bottom + .5) bad.push(n + ' outside'); };
  const N = {}; for (const id of ['u2-spd', 'u2-spu', 'u2-dist', 'u2-3', 'u2-3u', 'u2-pause', 'u2-stop', 'u2-at']) { const e = q('#' + id); if (!vis(e)) { bad.push(id + ' not shown'); continue; } N[id] = T(e); put(id, { left: N[id].left, right: N[id].right, top: R(e).top, bottom: R(e).bottom }, p, 4); }
  for (const id of ['u2-pause', 'u2-stop']) put(id + ' words', N[id], R(q('#' + id)));
  // the numbers: glyphs of a line-height under 1 stand out of their boxes, so the sides are compared, not the heights
  const side = (a, b) => a.right <= b.left + .5 || b.right <= a.left + .5;
  for (const id of ['u2-dist', 'u2-3']) if (!side(N['u2-spu'], N[id]) || !side(N['u2-spd'], N[id])) bad.push('speed touches ' + id);
  if (!side(N['u2-3'], N['u2-3u'])) bad.push('third number touches its word');
  if (N['u2-dist'].bottom > N['u2-3'].top + 2) bad.push('two small numbers touch');
  if (vis(q('.u2p .bar')) && R(q('#u2-spd')).bottom > R(q('.u2p .bar')).top + 1) bad.push('speed over the bar');
  { const u = R(q('#u2-up')), af = getComputedStyle(q('#u2-up'), '::after'), g = k => parseFloat(af[k]), f = { left: u.left + 1 + g('left'), right: u.right - 1 - g('right'), top: u.top + 1 + g('top'), bottom: u.bottom - 1 - g('bottom') }; if (f.bottom - f.top < 44 || f.right - f.left < 44) bad.push('grip small'); for (const id of ['u2-spd', 'u2-dist', 'u2-3', 'u2-pause', 'u2-stop']) if (hit(f, id === 'u2-pause' || id === 'u2-stop' ? R(q('#' + id)) : { ...N[id], top: R(q('#' + id)).top, bottom: R(q('#' + id)).bottom })) bad.push('grip over ' + id); }
  if (p.left < 0 || p.right > W || p.bottom > H) bad.push('panel outside');
  const n = q('#navb');
  if (vis(n)) { const b = R(n), ic = R(q('#nv-icon')), d = T(q('#nv-dist')), x = R(q('#nv-x')), s = R(q('#nv-snd')); let t = T(q('#nv-txt'));
    if (b.left < 0 || b.right > W || b.top < 0) bad.push('card outside');
    for (const [k, r] of [['icon', ic], ['x', x], ['sound', s]]) put(k, r, b); put('metres', d, b); t = { left: Math.max(t.left, R(q('#nv-txt')).left), right: Math.min(t.right, R(q('#nv-txt')).right), top: t.top, bottom: t.bottom }; put('turn text', { left: t.left, right: t.right, top: t.top, bottom: Math.min(t.bottom, R(q('#nv-txt')).bottom) }, b);
    if (hit(d, x) || hit(d, s) || hit(d, ic) || hit(t, x) || hit(t, s) || hit(t, ic)) bad.push('card: text over a button or the arrow');
    if (x.width < 40 || s.width < 40) bad.push('card buttons small');
    if (hit(b, p)) bad.push('card over panel');
    const main = q('#nv-txt .nv-main'); if (main) { const m = T(main), c = R(q('#nv-txt')); if (m.bottom > c.bottom + 2) bad.push('turn words cut'); } }
  for (const id of ['t-sos', 't-mic', 'c-loc', 't-compass', 'z-in', 'z-out', 't-ret']) { const e = q('#' + id); if (!vis(e)) continue; const r = R(e); if (!r.width) continue; if (hit(r, p)) bad.push(id + ' over panel'); if (vis(n) && hit(r, R(n))) bad.push(id + ' over card'); }
  return { bad, spd: parseFloat(getComputedStyle(q('#u2-spd')).fontSize), small: parseFloat(getComputedStyle(q('#u2-3')).fontSize), arrow: vis(n) ? R(q('#nv-icon')).width : 0, metres: vis(n) ? parseFloat(getComputedStyle(q('#nv-dist')).fontSize) : 0, sos: vis(q('#t-sos')), loc: vis(q('#c-loc')) }; })()"""
async def settled(pg):   # SOS and «где я» go to their new places in a moment
    for _ in range(12):
        r = await pg.evaluate(LOOK)
        if not r['bad']: break
        await pg.wait_for_timeout(200)
    return r
# numbers put where the screen takes them from: the real filling and fitting work
def say(speed, dist, third, then): return f"(() => {{ $('#m-speed').textContent = '{speed}'; $('#m-dist').textContent = '{dist}'; $('#m-time').textContent = '{third}'; $('#m-rem').textContent = '{third}'; u2Fill(); return {then}; }})()"
LONG = {False: [('7.4', '0.03', '00:07'), ('38', '84.32', '2:34:56'), ('100', '104.3', '12:34:56')], True: [('7.4', '0.03', '7.74'), ('38', '84.32', '102.4'), ('100', '104.3', '250.6')]}   # without a route the third number is the time, with it — km left

# the voice is off: this WebKit build for Linux now and then freezes inside its own speechSynthesis.speak() (seen in 14 rides of 18, old view too; 0 of 9 without the voice)
async def go(p, port, w, h, lang='ru', theme='dark', nav=True, old=False):
    b, ctx, pg, log = await open_app(p, serve(port) + '?lang=' + lang, Mocks(), geo=A, viewport=(w, h), old=old, storage=[['velo:settings', json.dumps({'theme': theme, 'preRide': False, 'voice': False})]] + ([] if old else [['velo:ui2force', 'true']]))
    await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false; S.autopause = false; showTab('rec'); document.querySelectorAll('.toast, #hello').forEach(e => e.style.display = 'none'); 0")
    if WIDE: await pg.add_style_tag(content=':root,body,body.md{--f:DejaVu Sans,sans-serif!important}body :not(#_#_):not(svg *){font-family:DejaVu Sans,sans-serif!important}')
    if nav: await pg.evaluate("c => { Nav.set({ name: 'Круг', noAsk: true, coords: c }); return 0; }", RT)
    await pg.evaluate("Ride.start(); 0")
    for i in range(6): await pg.evaluate(FIX, [32.08 + i * .0004, 34.88, 6.9, 0]); await pg.wait_for_timeout(260)
    await pg.wait_for_timeout(900)
    return b, ctx, pg, log

async def one(p, port, w, h, tag, lang='ru', theme='dark'):
    for nav in (True, False):
        b, ctx, pg, log = await go(p, port, w, h, lang, theme, nav); n = f"{tag}, {'route' if nav else 'no route'}"
        r = await pg.evaluate(LOOK); check(f'{n}: all in its place', not r['bad'] and r['sos'] and (r['arrow'] > 0) == nav, r)
        for v in LONG[nav]:
            r = await pg.evaluate(say(*v, LOOK))
            check(f"{n}: {' · '.join(v)} fits, the speed is still the biggest", not r['bad'] and r['spd'] >= r['small'] * 2 and r['spd'] >= 44, r)
        await pg.evaluate("$('#u2-pause').click(); 0"); await pg.wait_for_function("UI2.mode === 'pause'", timeout=5000); await pg.wait_for_timeout(300)
        r = await settled(pg); check(f'{n}: paused — the same', not r['bad'], r)
        check(f'{n}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def small(p): await one(p, 8481, 320, 568, '320×568')
async def mid(p):
    await one(p, 8482, 360, 640, '360×640'); await one(p, 8483, 430, 932, '430×932')
async def looks(p):
    for i, t in enumerate(['dark', 'md', 'green']):
        b, ctx, pg, log = await go(p, 8484 + i, 390, 844, theme=t); r = await pg.evaluate(LOOK)
        # GitHub has only a wide font: the numbers are made a little smaller there
        wf = await pg.evaluate("(() => { const r = document.createRange(); r.selectNodeContents($('#u2-3u')); return r.getBoundingClientRect().width > 68; })()")
        check(f'{t}: big speed, arrow and metres, all in its place', not r['bad'] and r['spd'] >= (76 if wf else 88) and r['arrow'] >= 78 and r['metres'] >= 43, r)
        c = await pg.evaluate("""(() => { const rgb = s => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = s; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data]; };
          const L = c => { const f = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
          const ic = document.querySelector('#nv-icon'), a = rgb(getComputedStyle(ic.querySelector('svg')).color), n = rgb(getComputedStyle(document.querySelector('#navb')).backgroundColor), g = rgb(getComputedStyle(ic).backgroundColor), k = g[3] / 255, bg = [0, 1, 2].map(i => g[i] * k + n[i] * (1 - k)), x = [L(a), L(bg)].sort((p, q) => q - p); return (x[0] + .05) / (x[1] + .05); })()""")
        check(f'{t}: the arrow is clearly seen on its square (3:1 or more)', c >= 3, round(c, 2))
        # a long street, a landmark and what comes next under the words
        await pg.evaluate("(() => { const h = '<span class=\"nv-main\">Поверните направо</span><small class=\"nv-lm\">⛲ у фонтана на площади Независимости</small><small>улица Академика Менахема Усышкина Северная</small><small class=\"nv-then\">затем поверните налево на шоссе</small>'; const t = document.querySelector('#nv-txt'); t.innerHTML = h; document.querySelector('#nv-dist').textContent = '12.4 км'; return 0; })()"); await pg.wait_for_timeout(100)
        r = await settled(pg); check(f'{t}: a long street and «12.4 км» — nothing over the buttons', not r['bad'], r)
        # off the route: the card with its buttons is as it was
        await pg.evaluate("S.reroute = false; 0")
        for k in range(1, 13): await pg.evaluate(FIX, [32.0820, 34.88 + k * .0001, 6.9, 90]); await pg.wait_for_timeout(300)
        await pg.wait_for_timeout(900)
        r = await pg.evaluate("(() => { const n = document.querySelector('#navb'); return { off: n.classList.contains('off'), icon: document.querySelector('#nv-icon').getBoundingClientRect().width, d: parseFloat(getComputedStyle(document.querySelector('#nv-dist')).fontSize), act: !document.querySelector('#nv-act').hidden }; })()")
        check(f'{t}: off the route — the card of before with its buttons', r['off'] and r['icon'] == 50 and r['d'] == 30 and r['act'], r)
        # swipe up: the old panel, the card of before
        await pg.evaluate("u2Peek(); 0"); await pg.wait_for_timeout(300)
        check(f'{t}: the old panel comes out and the big one comes back', await pg.evaluate("UI2.mode === '' && getComputedStyle(document.querySelector('#u2p')).display === 'none' && (u2Back(), UI2.mode === 'ride')"))
        check(f'{t}: no JS errors', not errs(log), errs(log)[:3]); await b.close()
async def langs(p):
    await one(p, 8487, 390, 844, 'Hebrew 390×844', lang='he'); await one(p, 8488, 390, 844, 'English 390×844', lang='en')
async def old(p):   # the switch off: nothing of it
    b, ctx, pg, log = await go(p, 8489, 390, 844, old=True)
    r = await pg.evaluate("({ p: getComputedStyle($('#u2p')).display, i: $('#nv-icon').getBoundingClientRect().width, d: parseFloat(getComputedStyle($('#nv-dist')).fontSize), c: getComputedStyle($('#nv-icon svg')).color, t: parseFloat(getComputedStyle($('#nv-txt')).fontSize), m: !$('#mini').hidden })")
    check('old view: the panel and the turn card exactly as before', r == {'p': 'none', 'i': 50, 'd': 30, 'c': 'rgb(255, 255, 255)', 't': 17, 'm': True}, r); check('old view: no JS errors', not errs(log), errs(log)[:3]); await b.close()
    # the size does not jump as the speed passes 10 km/h, and long numbers give their size back
    b, ctx, pg, log = await go(p, 8490, 390, 844, nav=False)
    f = "parseFloat(getComputedStyle($('#u2-spd')).fontSize)"
    z = [await pg.evaluate(say(s, '84.32', t, f)) for s, t in [('9.8', '2:34:56'), ('10', '2:34:56'), ('38', '2:34:56'), ('38', '00:07')]]
    check('the size does not jump at 10 km/h and grows back after long numbers', z[0] == z[1] == z[2] and z[3] >= z[2], z)
    k0 = await pg.evaluate("(() => { const w = $('#u2p .rw'), k = w.style.getPropertyValue('--k'); w.style.setProperty('--k', .5); return k; })()")
    try: await pg.wait_for_function("k => $('#u2p .rw').style.getPropertyValue('--k') === k", arg=k0, timeout=8000); r = True
    except Exception: r = await pg.evaluate("$('#u2p .rw').style.getPropertyValue('--k')")
    check('a font that came later: the numbers are measured again by themselves', k0 != '0.5' and r is True, (k0, r)); await b.close()
async def low(p):   # the phone turned on its side (under 700 px wide: the narrow layout stays)
    for i, (w, h) in enumerate([(667, 375), (568, 320), (844, 390)]):
        b, ctx, pg, log = await go(p, 8491 + i, w, h)
        r = await pg.evaluate("({ big: UI2.mode, wide: document.body.classList.contains('wide'), icon: $('#nv-icon').getBoundingClientRect().width })")
        check(f'{w}×{h}: the turn card stays small', r['icon'] <= 50 and (r['big'] == 'ride') != r['wide'], r)
        if not r['wide']:
            r = await pg.evaluate(LOOK); m = await pg.evaluate("$('#u2p').getBoundingClientRect().top - $('#navb').getBoundingClientRect().bottom")
            check(f'{w}×{h}: numbers and buttons in one row, the map is seen between', not r['bad'] and r['spd'] >= 40 and m >= 40, (r, m))
            for v in LONG[True]: r = await pg.evaluate(say(*v, LOOK)); check(f"{w}×{h}: {' · '.join(v)} fits", not r['bad'], r)
            await pg.evaluate("$('#u2-pause').click(); 0"); await pg.wait_for_timeout(300); r = await settled(pg); check(f'{w}×{h}: paused — the same', not r['bad'], r); await pg.evaluate("$('#u2-pause').click(); 0"); await pg.wait_for_timeout(600)
        await pg.set_viewport_size({'width': h, 'height': w}); await pg.wait_for_timeout(1200); r = await pg.evaluate(LOOK)
        check(f'{w}×{h} turned upright: the big screen, all in its place', not r['bad'] and r['arrow'] > 60, r)
        check(f'{w}×{h}: no JS errors', not errs(log), errs(log)[:3]); await b.close()

async def main():
    parts = {'small': small, 'mid': mid, 'looks': looks, 'langs': langs, 'old': old, 'low': low}
    async with async_playwright() as p:
        for k in sys.argv[1:] or parts: await asyncio.wait_for(parts[k](p), 240)   # a frozen page fails, not waits for hours
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
