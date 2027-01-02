# v234: a press is seen. Whatever can be pressed lights up at the touch, stays lit at least 0.2 s and goes out; a scroll puts it out; the frame
# takes no touches and moves nothing; the tap does what it did before. Parts: python v234.py tap all ride
import asyncio, json, os, sys
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info is not None else ''), flush=True)
ST = [('velo:ui2force', 'true'), ('velo:onb', 'true')]
SHOT = os.environ.get('SHOT')
ON = "() => { const e = document.getElementById('press'); if (!e || getComputedStyle(e).visibility !== 'visible') return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height, +getComputedStyle(e).opacity].map(x => Math.round(x * 10) / 10); }"
# the log of the frame: when it came on and went out, and over what
WATCH = "() => { window.__p = []; const s = Press.show, o = Press.off; Press.show = function (n) { const r = s.call(Press, n); __p.push({ on: performance.now(), id: n.id || n.className || n.tagName }); return r; }; Press.off = function () { const was = Press.el && Press.el.classList.contains('on'); const r = o.call(Press); if (was) __p.push({ off: performance.now() }); return r; }; }"
VIS = "(sel) => [...document.querySelectorAll(sel)].filter(e => { const b = e.getBoundingClientRect(); if (b.width < 8 || b.height < 8) return false; const x = b.left + b.width / 2, y = b.top + b.height / 2; if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return false; const h = document.elementFromPoint(x, y); return h && e.contains(h); })"

async def tap(p):
    b, ctx, pg, log = await open_app(p, serve(9981), Mocks(), storage=ST); await pg.evaluate(WATCH)
    async def quick(sel, n):
        await pg.evaluate("__p.length = 0"); bx = await pg.evaluate("s => { const e = document.querySelector(s); e.scrollIntoView({ block: 'center' }); const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.left, b.top, b.width, b.height]; }", sel)
        await pg.touchscreen.tap(bx[0], bx[1]); await pg.wait_for_timeout(60); now = await pg.evaluate(ON); await pg.wait_for_timeout(700)
        L = await pg.evaluate("__p"); gone = await pg.evaluate(ON)
        ok = now and abs(now[2] - bx[4]) < 3 and abs(now[3] - bx[5]) < 3 and len(L) == 2 and L[1]['off'] - L[0]['on'] >= 190 and gone is None
        check(f'1 a quick tap on {n}: lit over the whole of it, at least 0.2 s, then gone', ok, (now, [round(x) for x in bx[2:]], L, gone))
    tabs = await pg.evaluate("[...document.querySelectorAll('.tabs button')].map(x => x.dataset.tab || x.id)"); print('tabs', tabs)
    await quick('.tabs button:nth-of-type(2)', 'a tab'); r = await pg.evaluate("document.querySelectorAll('.tabs button')[1].className"); check('1.1 …and the tab is opened as before', 'on' in r or 'act' in r, r)
    await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(400)
    await quick('#set-body summary, .grp > summary', 'a group of the settings')
    await pg.evaluate("document.querySelectorAll('.grp').forEach(d => { d.open = true; })"); await pg.wait_for_timeout(200)
    sel = await pg.evaluate("(() => { const l = [...document.querySelectorAll('label.chk')].find(x => x.getBoundingClientRect().height > 8 && x.querySelector('input')); l.id = 'tst-l'; l.querySelector('input').id = l.querySelector('input').id || 'tst-i'; return l.querySelector('input').id; })()")
    v = await pg.evaluate("i => document.getElementById(i).checked", sel); await quick('#tst-l', 'a tick'); check('1.2 …and the tick is changed once', await pg.evaluate("i => document.getElementById(i).checked", sel) != v)
    # a button that is drawn anew by its own press, and one whose window closes at once
    await pg.evaluate("{ const d = document.createElement('div'); d.id = 'tst'; d.style.cssText = 'position:fixed;left:40px;top:200px;z-index:99999'; d.innerHTML = '<button class=btn id=tst-b style=\"width:120px;height:48px\">А</button>'; document.body.appendChild(d); d.querySelector('button').onclick = () => { window.__clicks = (window.__clicks || 0) + 1; d.innerHTML = ''; }; } 0")
    await pg.evaluate("__p.length = 0"); await pg.touchscreen.tap(100, 224); await pg.wait_for_timeout(80); r = await pg.evaluate(ON); check('1.3 the button is gone at once: its press is still seen, the tap worked once', r and r[2] == 120 and await pg.evaluate("window.__clicks") == 1, (r, await pg.evaluate("[window.__clicks, __p]")))
    await pg.wait_for_timeout(600)
    # the finger held; taken away by a scroll
    r = await pg.evaluate("""async () => { const t = document.querySelector('.tabs button'), ev = (k, o) => t.dispatchEvent(new PointerEvent(k, { bubbles: true, isPrimary: true, ...o })), on = () => !!(Press.el && Press.el.classList.contains('on')), w = ms => new Promise(r => setTimeout(r, ms)), out = [];
      ev('pointerdown'); await w(700); out.push(on()); ev('pointerup'); await w(30); out.push(on()); ev('pointerdown'); await w(20); ev('pointercancel'); out.push(on());
      const c = document.querySelector('.grp > summary'); c.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, isPrimary: true })); await w(20); c.dispatchEvent(new PointerEvent('pointercancel', { bubbles: true, isPrimary: true })); await w(120); out.push(on());
      const b = document.createElement('button'); b.disabled = true; document.body.appendChild(b); out.push(Press.find(b)); b.remove(); out.push(Press.find(document.getElementById('u2-stop')), Press.find(document.querySelector('input[type=text], input:not([type])')), Press.find(document.getElementById('map')), getComputedStyle(Press.el).pointerEvents); return out; }""")
    check('1.4 held: lit while it is held, out after; a scroll puts it out, a card at the start of a scroll does not light; off for a disabled button, «Стоп», a text field, the map', r == [True, False, False, False, None, None, None, None, 'none'], r)
    check('1.5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def all_(p):   # every screen: whatever is seen and can be pressed has an answer; the frame is different enough from what is under it
    b, ctx, pg, log = await open_app(p, serve(9982), Mocks(), storage=ST); n = 0; bad = []
    await pg.evaluate("async () => { const c = Array.from({ length: 60 }, (_, i) => [32.09 + i * .0005, 34.88 + (i % 7) * .0002]); await DB.put('routes', { id: 'x1', name: 'Тест', coords: c, dist: 3500, created: Date.now(), source: 'Построенный' }); await DB.put('rides', { id: 'r1', name: 'Поездка', start: Date.now() - 36e5, end: Date.now(), dist: 3500, movingMs: 9e5, elapsedMs: 1e6, maxSpd: 8, asc: 10, pts: c.map((p, i) => [p[0], p[1], 50, Date.now() - 36e5 + i * 15e3, 4]) }); }")
    by = {}
    for tab, part in (('rec', ''), ('routes', 'plan'), ('routes', 'trails'), ('routes', 'mine'), ('ab', ''), ('gpx', ''), ('history', ''), ('profile', ''), ('layers', '')):
        await pg.evaluate("([t, s]) => { showTab(t); if (s) routeSeg(s); document.querySelectorAll('#sheet-' + t + ' details').forEach(d => { d.open = true; }); }", [tab, part]); await pg.wait_for_timeout(450)
        # everything that is drawn on the screen, also below the fold; the ticks of iOS size inside their own line are part of that line
        r = await pg.evaluate("t => { const V = [...document.querySelectorAll('button, summary, a[href], [role=button], input[type=checkbox], select, .slot, .item[data-id], .rtit, .rcard, .opt')].filter(e => { const b = e.getBoundingClientRect(); return b.width > 7 && b.height > 7 && (t === 'rec' || e.closest('#sheet-' + t)); }); return [V.length, V.filter(e => !e.disabled && e.id !== 'u2-stop' && !Press.find(e)).map(e => e.id || e.outerHTML.slice(0, 90))]; }", tab)
        by[tab + part] = r[0]; n += r[0]; bad += [f'{tab}/{part}: {x}' for x in r[1]]
    print(by)
    check('2.1 every button that is seen on the screens lights up', n > 150 and min(by.values()) > 0 and not bad, (n, bad[:12]))
    check('2.2 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def ride(p):   # the riding screen, day and night, and on its side: the frame lies on the button and the button is where it was
    for name, vp in (('portrait', (390, 844)), ('landscape', (844, 390))):
        b, ctx, pg, log = await open_app(p, serve(9983), Mocks(), viewport=vp, storage=ST); await pg.evaluate("showTab('map')"); await pg.wait_for_timeout(500)
        for sun in (False, True):
            await pg.evaluate("s => document.body.classList.toggle('sun', s)", sun); await pg.wait_for_timeout(150)
            r = await pg.evaluate("async () => { const V = (" + VIS + ")('button').filter(e => !e.disabled && e.id !== 'u2-stop'), out = []; for (const e of V) { const a = e.getBoundingClientRect(); Press.show(e); const f = Press.el.getBoundingClientRect(), c = e.getBoundingClientRect(); const h = document.elementFromPoint(a.left + a.width / 2, a.top + a.height / 2); if (Math.abs(f.left - a.left) > 2 || Math.abs(f.top - a.top) > 2 || f.width > a.width + 1 || c.left !== a.left || c.top !== a.top || !e.contains(h)) out.push(e.id || e.className); Press.off(); } return [V.length, out]; }")
            check(f'3 {name}{", sun" if sun else ""}: the frame is on each button, under the finger is still the button', r[0] >= 4 and not r[1], r)
            if SHOT:
                await pg.evaluate("() => { const V = (" + VIS + ")('button'); Press.show(V.find(e => e.id !== 'u2-stop' && e.getBoundingClientRect().width > 40)); clearTimeout(Press.safe); }"); await pg.screenshot(path=f'{SHOT}/press_{name}_{int(sun)}.png'); await pg.evaluate("Press.off()")
        check(f'3.1 {name}: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def shots(p):   # only by hand, SHOT=folder
    b, ctx, pg, log = await open_app(p, serve(9984), Mocks(), storage=ST)
    for i, (pre, sel) in enumerate((("showTab('rec')", "[...document.querySelectorAll('button')].find(x => /Маршрут/.test(x.innerText) && x.getBoundingClientRect().width > 80 && !x.closest('.tabs'))"), ("showTab('rec')", "document.querySelectorAll('.tabs button')[1]"), ("showTab('profile')", "document.querySelectorAll('.grp > summary')[1]"))):
        await pg.evaluate(pre); await pg.wait_for_timeout(500); await pg.evaluate("() => { Press.show(" + sel + "); clearTimeout(Press.safe); }"); await pg.screenshot(path=f'{SHOT}/s{i}.png'); await pg.evaluate("Press.off()")
    await b.close()

PARTS = {'tap': tap, 'all': all_, 'ride': ride}
async def main():
    async with async_playwright() as p:
        if SHOT and 'shots' in sys.argv: return await shots(p)
        for n in [a for a in sys.argv[1:] if a in PARTS] or PARTS: await PARTS[n](p)
    print(f'{sum(RES)}/{len(RES)} passed', flush=True); sys.exit(0 if RES and all(RES) else 1)
asyncio.run(main())
