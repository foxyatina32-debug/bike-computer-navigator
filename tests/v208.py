# v208 «Новый вид»: while riding, the old panel brought out by ⌃ / a swipe up goes away on a swipe down (finger or mouse) or on
# «Свернуть ▼» — the big panel comes back at once (before: the old gesture folded the old panel to its strip, remembered that,
# and the big panel came back only after 20 s untouched). A sideways swipe over the cells does not; paused, or with the new view
# off, «Свернуть» folds the old panel as before.
# Run: python3 tests/v208.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
FIX = "([la, lo, spd]) => onFix({ coords: { latitude: la, longitude: lo, accuracy: 6, altitude: 40, altitudeAccuracy: 5, speed: spd, heading: 0 }, timestamp: Date.now() })"
RECT = "s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; }"
# a finger swipe on an element: touchstart at (x, y0), touchend at (x + dx, y1)
SWIPE = """([s, dy, dx]) => { const el = document.querySelector(s), r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + Math.min(30, r.height / 2);
  const t0 = new Touch({ identifier: 7, target: el, clientX: x, clientY: y }), t1 = new Touch({ identifier: 7, target: el, clientX: x + dx, clientY: y + dy });
  el.dispatchEvent(new TouchEvent('touchstart', { touches: [t0], targetTouches: [t0], changedTouches: [t0], bubbles: true, cancelable: true }));
  el.dispatchEvent(new TouchEvent('touchend', { touches: [], targetTouches: [], changedTouches: [t1], bubbles: true, cancelable: true })); }"""
ST = "({ m: UI2.mode, peek: UI2.peek > Date.now(), compact: document.querySelector('#hud').classList.contains('compact'), Sc: !!S.compact, tabs: getComputedStyle(document.querySelector('.tabs')).visibility })"

async def main():
    url = serve(8848); m = Mocks()
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true']])
        await pg.wait_for_timeout(600)
        check('0.1 build 208, the new view on', await pg.evaluate("+APP_BUILD >= 208 && document.body.classList.contains('ui2')"))
        await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false")
        await pg.evaluate("$('#c-play').click()"); await pg.wait_for_timeout(200)
        for i in range(8): await pg.evaluate(FIX, [LAT0 + i * 0.00006, LON0, 4.5]); await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(700)
        check('0.2 riding: the big panel', await pg.evaluate("Ride.status === 'rec' && UI2.mode === 'ride'"))

        async def peek():
            await pg.evaluate("$('#u2-up').click()"); await pg.wait_for_timeout(700)
            return await pg.evaluate(ST)

        # 1. finger swipe down on the cells
        k = await peek()
        check('1.1 ⌃: the old panel out', k['m'] == '' and k['peek'] and not k['compact'] and k['tabs'] == 'visible', k)
        await pg.evaluate(SWIPE, ['#pager', 120, 5]); await pg.wait_for_timeout(700)
        k = await pg.evaluate(ST)
        check('1.2 swipe down on the cells: the big panel back at once', k['m'] == 'ride' and not k['peek'] and k['tabs'] == 'hidden', k)
        check('1.3 the folding of the old panel not remembered', not k['Sc'], k)

        # 2. finger swipe down on the buttons row
        await peek()
        await pg.evaluate(SWIPE, ['#hud .ctrls', 90, -10]); await pg.wait_for_timeout(700)
        k = await pg.evaluate(ST)
        check('2.1 swipe down on the buttons row: the big panel back', k['m'] == 'ride' and not k['Sc'], k)

        # 3. a sideways swipe (turning pages of cells) keeps the old panel
        await peek()
        await pg.evaluate(SWIPE, ['#pager', 10, -150]); await pg.wait_for_timeout(700)
        k = await pg.evaluate(ST)
        check('3.1 sideways swipe over the cells: the old panel stays', k['m'] == '' and k['peek'], k)
        # a short swipe down (a tap that slipped) keeps it too
        await pg.evaluate(SWIPE, ['#pager', 20, 0]); await pg.wait_for_timeout(700)
        check('3.2 a short slip of the finger: the old panel stays', await pg.evaluate("UI2.mode") == '')

        # 4. «Свернуть ▼»
        await pg.evaluate("$('#hud-min').click()"); await pg.wait_for_timeout(700)
        k = await pg.evaluate(ST)
        check('4.1 «Свернуть ▼» while it is out: the big panel back, nothing remembered', k['m'] == 'ride' and not k['Sc'], k)

        # 5. mouse drag down
        await peek()
        r = await pg.evaluate(RECT, '#pager'); x = (r[2] + r[3]) / 2; y = r[0] + 20
        await pg.mouse.move(x, y); await pg.mouse.down(); await pg.mouse.move(x, y + 110, steps=6); await pg.mouse.up(); await pg.wait_for_timeout(700)
        check('5.1 mouse dragged down: the big panel back', await pg.evaluate("UI2.mode") == 'ride')

        # 6. swipe up again works after all this; then back again
        p0 = await pg.evaluate(RECT, '#u2p')
        await pg.mouse.move((p0[2] + p0[3]) / 2, p0[0] + 60); await pg.mouse.down(); await pg.mouse.move((p0[2] + p0[3]) / 2, p0[0] - 30, steps=5); await pg.mouse.up(); await pg.wait_for_timeout(700)
        check('6.1 swipe up still brings the old panel out', await pg.evaluate("UI2.mode") == '')
        await pg.evaluate(SWIPE, ['#pager', 120, 0]); await pg.wait_for_timeout(700)
        check('6.2 and a swipe down puts the big panel back', await pg.evaluate("UI2.mode") == 'ride')

        # 7. the 20 s fallback still there
        await peek(); await pg.evaluate("UI2.peek = Date.now() - 1"); await pg.wait_for_timeout(700)
        check('7.1 left alone: back by itself as before', await pg.evaluate("UI2.mode") == 'ride')

        # 8. paused (v215: the big panel stays): the old panel brought out, «Свернуть» goes back to the big one, nothing remembered
        await pg.evaluate("$('#u2-pause').click()"); await pg.wait_for_timeout(700)
        await peek(); await pg.evaluate("$('#hud-min').click()"); await pg.wait_for_timeout(500)
        k = await pg.evaluate(ST)
        check('8.1 paused: «Свернуть» brings the big panel back', k['m'] == 'pause' and not k['Sc'] and await pg.evaluate("Ride.status") == 'paused', k)
        await pg.evaluate("$('#hud-max').click(); Ride.stop(false)"); await pg.wait_for_timeout(500)
        check('8.2 no errors on the page', not log['errors'], log['errors'][-5:])
        await b.close()

        # 9. the new view off: the swipe down folds the old panel as in 206
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), old=True)
        await pg.wait_for_timeout(600)
        await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false; $('#c-play').click()"); await pg.wait_for_timeout(200)
        for i in range(5): await pg.evaluate(FIX, [LAT0 + i * 0.00006, LON0, 4.5]); await pg.wait_for_timeout(100)
        await pg.evaluate("setCompact(false)"); await pg.wait_for_timeout(300)
        await pg.evaluate(SWIPE, ['#pager', 120, 0]); await pg.wait_for_timeout(500)
        k = await pg.evaluate(ST)
        check('9.1 the new view off: swipe down folds the old panel as before', not await pg.evaluate("document.body.classList.contains('ui2')") and k['compact'] and k['Sc'], k)
        await b.close()

        # 10. ⌃ in the middle of the panel's top edge: on nothing (it used to sit 8 px under «где я»), riding and on «Поехали»
        HIT = """() => { const u = document.querySelector('#u2-up').getBoundingClientRect(), out = [];
          for (const s of ['#c-loc', '#t-sos', '#t-mic', '#spdb', '#u2-hint', '#t-ret', '.lg-tab', '#legend', '#t-zoom']) for (const e of document.querySelectorAll(s)) {
            if (e.closest('[hidden]') || getComputedStyle(e).display === 'none' || getComputedStyle(e).visibility === 'hidden' || e.classList.contains('ovh')) continue;
            const r = e.getBoundingClientRect(); if (!r.width) continue;
            if (r.left < u.right && r.right > u.left && r.top < u.bottom && r.bottom > u.top) out.push(s); }
          return out; }"""
        ROUTE = [[LAT0 + i * 0.0006, LON0] for i in range(40)]
        for vw in [(390, 844), (320, 568)]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vw, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true']])
            await pg.wait_for_timeout(600)
            await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false")
            await pg.evaluate("Nav.set({name: 'Т', coords: " + json.dumps(ROUTE) + ", noAsk: true})"); await pg.wait_for_timeout(1000)
            g = await pg.evaluate(HIT); gm = await pg.evaluate("UI2.mode")
            await pg.evaluate("$('#u2-go').click()"); await pg.wait_for_timeout(200)
            for i in range(8): await pg.evaluate(FIX, [LAT0 + i * 0.00006, LON0, 5]); await pg.wait_for_timeout(100)
            await pg.wait_for_timeout(900)
            r = await pg.evaluate(HIT); rm = await pg.evaluate("UI2.mode")
            check(f'10.{1 if vw[0] == 390 else 2} {vw[0]}×{vw[1]}: ⌃ on nothing — «Поехали» and riding', gm == 'go' and rm == 'ride' and not g and not r, [gm, g, rm, r])
            await b.close()

    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
