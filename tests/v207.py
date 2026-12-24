# v207 «Новый вид» — one switch (Настройки → Карта и вид → Экран, a copy in «Основное»); off = the screens of build 206.
# On: the «▶ Поехали» card for a loaded route; while recording a big panel (speed, km, «осталось» or time, speed bar,
# «Пауза», «Стоп» held for 1 s) with the tab bar hidden — ⌃ / swipe up brings back the old panel with all cells and the tabs;
# «Куда едем?» tiles on the Routes tab that press the very same old buttons; search and «Основное» in Settings (copies of
# the same switches); the first-launch questions (once, fresh installs only); the ride summary after «Стоп → Сохранить».
# Run: python3 tests/v207.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
ROUTE = [[LAT0 + i * 0.0002, LON0 + (i // 20) * 0.001, 40 + i] for i in range(60)]
SEED = f"""(async () => {{ const now = Date.now();
  await DB.put('routes', {{ id: 'rt1', name: 'Бен-Шемен кольцо', coords: {json.dumps(ROUTE)}, dist: 1500, asc: 59, created: now, src: 'test', wpts: [] }}); }})()"""
FIX = "([la, lo, spd]) => onFix({ coords: { latitude: la, longitude: lo, accuracy: 6, altitude: 40, altitudeAccuracy: 5, speed: spd, heading: 0 }, timestamp: Date.now() })"
VIS = "s => { const e = document.querySelector(s); if (!e || e.closest('[hidden]')) return false; const r = e.getBoundingClientRect(); if (!r.width || !r.height) return false; for (let x = e; x && x.nodeType === 1; x = x.parentElement) { const c = getComputedStyle(x); if (c.display === 'none' || c.visibility === 'hidden') return false; } return true; }"
RECT = "s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; }"

async def main():
    url = serve(8847); m = Mocks()
    async with async_playwright() as p:
        # ---- 0. tests (automated browser) get the old screens unless asked
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), old=True)
        await pg.wait_for_timeout(600)
        o = await pg.evaluate("({ ui2: document.body.classList.contains('ui2'), qa: getComputedStyle(document.querySelector('#r-mine > .qa')).display, b: APP_BUILD })")
        check('0.1 build 207; the old screens without the switch (automated browser)', int(o['b']) >= 207 and not o['ui2'], o)
        await b.close()

        # ---- 1. the new view on
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true'], ['velo:settings', json.dumps({'theme': 'green', 'preRide': True})]])
        await pg.wait_for_timeout(600)
        await pg.evaluate(SEED); await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false")
        for i in range(3): await pg.evaluate(FIX, [LAT0 + i * 0.00002, LON0, 0])
        check('1.1 the switch on: body.ui2, the switch shown on', await pg.evaluate("document.body.classList.contains('ui2') && $('#s-ui2').checked"))
        check('1.2 no route, nothing riding: the old panel, the new one hidden', await pg.evaluate("UI2.mode === '' && !document.body.classList.contains('u2r')") and not await pg.evaluate(VIS, '#u2p'))

        # «▶ Поехали»
        await pg.evaluate("Nav.set({name: 'Бен-Шемен кольцо', coords: " + json.dumps(ROUTE) + ", rid: 'rt1', noAsk: true})"); await pg.wait_for_timeout(1100)
        g = await pg.evaluate("({ m: UI2.mode, n: $('#u2-gn').textContent, s: $('#u2-gs').textContent, pre: $('#u2-pre').hidden })")
        check('2.1 a route loaded: the «Поехали» card with its name and length', g['m'] == 'go' and g['n'] == 'Бен-Шемен кольцо' and '1.' in g['s'] and 'км' in g['s'] and await pg.evaluate(VIS, '#u2-go'), g)
        check('2.2 «Перед выездом» offered only for routes ≥ 2 km (this one 1.4 km)', g['pre'] is True, g)
        check('2.3 the old panel hidden under the card, the tabs still there', not await pg.evaluate(VIS, '#mini') and await pg.evaluate(VIS, '.tabs'))
        pos = await pg.evaluate("[" + ",".join(f"({RECT})('{s}')" for s in ['#u2p', '#t-sos', '#c-loc']) + "]")
        check('2.4 SOS and «где я» above the card, not on it', pos[1][1] <= pos[0][0] + 1 and pos[2][1] <= pos[0][0] + 1, pos)
        await pg.evaluate("$('#u2-up').click()"); await pg.wait_for_timeout(700)
        check('2.5 ⌃ on the card: the card goes for this route, the old panel back', await pg.evaluate("UI2.mode === ''") and await pg.evaluate(VIS, '#mini') or await pg.evaluate(VIS, '#hud-panel'))
        await pg.evaluate("UI2.goOff = null"); await pg.wait_for_timeout(700)
        await pg.click('#u2-go'); await pg.wait_for_timeout(300)
        for i in range(3, 14): await pg.evaluate(FIX, [LAT0 + i * 0.00006, LON0, 4.5]); await pg.wait_for_timeout(120)
        await pg.wait_for_timeout(800)
        r = await pg.evaluate("({ st: Ride.status, nav: !!Nav.route, m: UI2.mode, tabs: getComputedStyle(document.querySelector('.tabs')).visibility, spd: $('#u2-spd').textContent, mspd: $('#m-speed').textContent, d: $('#u2-dist').textContent, md: $('#m-dist').textContent, t3: $('#u2-3').textContent, rem: $('#m-rem').textContent, u3: $('#u2-3u').textContent, bar: $('#u2-bar').style.width, at: $('#u2-at').textContent })")
        check('3.1 «Поехали» starts the ride with the route', r['st'] == 'rec' and r['nav'], r)
        check('3.2 riding: the big panel, the tab bar hidden', r['m'] == 'ride' and r['tabs'] == 'hidden' and await pg.evaluate(VIS, '#u2-stop'), r)
        check('3.3 the panel shows what the old one counts: speed, km, «осталось»', r['spd'] == r['mspd'] and r['d'] == r['md'] and r['t3'] == r['rem'] and r['u3'] == 'осталось', r)
        check('3.4 the speed bar and the map credits line there', r['bar'].endswith('%') and r['bar'] != '0%' and 'Карты' in r['at'], r)
        pos = await pg.evaluate("[" + ",".join(f"({RECT})('{s}')" for s in ['#u2p', '#t-sos', '#c-loc', '#t-mic']) + "]")
        check('3.5 SOS, «где я» and 🎤 above the panel, not on it', all(pos[k][1] <= pos[0][0] + 1 for k in (1, 2, 3)), pos)
        check('3.6 the hint «смахните вверх» on the screen', await pg.evaluate(VIS, '#u2-hint'))

        # «Стоп»: a tap does not stop; held 1 s → the usual dialog
        sb = await pg.evaluate(RECT, '#u2-stop'); cx, cy = (sb[2] + sb[3]) / 2, (sb[0] + sb[1]) / 2
        await pg.mouse.move(cx, cy); await pg.mouse.down(); await pg.wait_for_timeout(250); await pg.mouse.up(); await pg.wait_for_timeout(300)
        t = await pg.evaluate("({ ask: !$('#ask-stop').hidden, toast: window.__lastToasts || '' })")
        check('4.1 a short tap on «Стоп» does not stop — it says to hold', not t['ask'] and 'Держите' in t['toast'] and await pg.evaluate("Ride.status") == 'rec', t)
        await pg.mouse.down(); await pg.wait_for_timeout(1250); await pg.mouse.up(); await pg.wait_for_timeout(300)
        check('4.2 held 1 s: «Завершить поездку?» opens (the old dialog)', await pg.evaluate("!$('#ask-stop').hidden && Ride.status === 'rec'"))
        await pg.evaluate("$('#st-cont').click()"); await pg.wait_for_timeout(200)
        await pg.evaluate("$('#u2-stop').click()"); await pg.wait_for_timeout(200)
        check('4.3 a keyboard / switch-control press opens it at once', await pg.evaluate("!$('#ask-stop').hidden"))
        await pg.evaluate("$('#st-cont').click()"); await pg.wait_for_timeout(200)

        # ⌃ / swipe up: the old panel with all the cells and the tabs
        await pg.click('#u2-up'); await pg.wait_for_timeout(700)
        k = await pg.evaluate("({ m: UI2.mode, tabs: getComputedStyle(document.querySelector('.tabs')).visibility, cells: document.querySelectorAll('#pager .slot').length })")
        check('5.1 ⌃: the old panel with the cells and the tabs back', k['m'] == '' and k['tabs'] == 'visible' and await pg.evaluate(VIS, '#hud-panel') and k['cells'] == 12, k)
        await pg.evaluate("UI2.peek = Date.now() - 1"); await pg.wait_for_timeout(700)
        check('5.2 then back to the big panel', await pg.evaluate("UI2.mode") == 'ride')
        p0 = await pg.evaluate(RECT, '#u2p')
        await pg.mouse.move((p0[2] + p0[3]) / 2, p0[0] + 60); await pg.mouse.down(); await pg.mouse.move((p0[2] + p0[3]) / 2, p0[0] - 30, steps=5); await pg.mouse.up(); await pg.wait_for_timeout(700)
        check('5.3 a swipe up on the panel does the same', await pg.evaluate("UI2.mode") == '' and await pg.evaluate("getComputedStyle(document.querySelector('.tabs')).visibility") == 'visible')
        await pg.evaluate("UI2.peek = Date.now() - 1"); await pg.wait_for_timeout(700)
        await pg.click('#u2-pause'); await pg.wait_for_timeout(700)
        check('6.1 «Пауза»: paused, the big panel stays with «Продолжить» (v215), the tabs in sight', await pg.evaluate("Ride.status === 'paused' && UI2.mode === 'pause' && $('#u2-pause').textContent.includes('Продолжить') && getComputedStyle(document.querySelector('.tabs')).visibility === 'visible'"))
        await pg.evaluate("$('#c-play').click()"); await pg.wait_for_timeout(700)
        check('6.2 going on: the big panel again', await pg.evaluate("Ride.status === 'rec' && UI2.mode === 'ride'"))
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(700)
        check('6.3 without a route the third number is the time', await pg.evaluate("$('#u2-3u').textContent") == 'время')
        await pg.evaluate("showTab('routes')"); await pg.wait_for_timeout(500)
        check('6.4 another tab: the big panel steps aside (the ride bar as before)', await pg.evaluate("UI2.mode === ''") and await pg.evaluate(VIS, '.tabs'))
        await pg.evaluate("showTab('rec'); Ride.stop(false)"); await pg.wait_for_timeout(700)

        # «Только запись»
        await pg.evaluate("Nav.set({name: 'Т2', coords: " + json.dumps(ROUTE) + ", noAsk: true})"); await pg.wait_for_timeout(900)
        await pg.evaluate("$('#u2-rec').click()"); await pg.wait_for_timeout(600)
        check('7.1 «Только запись»: recording without navigation', await pg.evaluate("Ride.status === 'rec' && !Nav.route"))
        await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(300)
        LONG = [[LAT0 + i * 0.0006, LON0] for i in range(60)]
        await pg.evaluate("S.preRide = true; Nav.set({name: 'Длинный', coords: " + json.dumps(LONG) + ", noAsk: true})"); await pg.wait_for_timeout(900)
        check('7.2 a route ≥ 2 km: «Перед выездом» on the card, opens the briefing', await pg.evaluate("!$('#u2-pre').hidden") and (await pg.evaluate("$('#u2-pre').click(); !$('#ask-pre').hidden")))
        await pg.evaluate("preHide(true); Nav.stop()"); await pg.wait_for_timeout(300)

        # ---- Routes: «Куда едем?»
        await pg.evaluate("showTab('routes'); routeSeg('mine')"); await pg.wait_for_timeout(800)
        h = await pg.evaluate("({ qa: getComputedStyle(document.querySelector('#r-mine > .qa')).display, home: getComputedStyle($('#rt-home')).display, tiles: [...document.querySelectorAll('#u2-home [data-u2]')].map(b => b.dataset.u2), rec: [...document.querySelectorAll('#u2-rl .it b')].map(b => b.textContent) })")
        check('8.1 «Куда едем?» on top; the old quick buttons folded into it', h['qa'] == 'none' and h['home'] == 'none' and await pg.evaluate(VIS, '#u2-home'), h)
        check('8.2 a tile for every old button + search, saved, «Ещё»', all(x in h['tiles'] for x in ['home', 'home2', 'loop', 'plan', 'ab', 'area', 'file', 'link', 'trails', 'poi', 'sites', 'saved', 'q']), h['tiles'])
        check('8.3 «Недавние»: the saved route with ▶', 'Бен-Шемен кольцо' in h['rec'], h['rec'])
        await pg.evaluate("routeSeg('plan')"); await pg.wait_for_timeout(300)
        check('8.4 in «Построить» the home buttons stay as before', await pg.evaluate("getComputedStyle($('#rt-home')).display") != 'none')
        hits = await pg.evaluate("""(() => { const ids = { home: 'rt-home', home2: 'rt-home2', plan: 'qa-plan', ab: 'qa-ab', area: 'gen-area', file: 'qa-file', link: 'qa-link', trails: 'qa-trails', poi: 'qa-poi' }, got = {};
          for (const [k, id] of Object.entries(ids)) { const e = document.getElementById(id), o = e.onclick; let n = 0; e.onclick = () => { n++; }; document.querySelector(`#u2-home [data-u2="${k}"]`).click(); e.onclick = o; got[k] = n; }
          return got; })()""")
        check('8.5 each tile presses the very same old button', all(v == 1 for v in hits.values()), hits)
        await pg.evaluate("showTab('routes'); routeSeg('mine')"); await pg.wait_for_timeout(300)
        await pg.evaluate("document.querySelector('#u2-home [data-u2=loop]').click()"); await pg.wait_for_timeout(500)
        check('8.6 «Кольцо от меня» opens the generator with «Кольцо» chosen', await pg.evaluate("!$('#ask-gen').hidden && Gen.ans.type === 'loop'"))
        await pg.evaluate("$('#ask-gen').hidden = true; showTab('routes'); routeSeg('mine')"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.querySelector('#u2-rl [data-nav]').click()"); await pg.wait_for_timeout(600)
        check('8.7 ▶ on a recent route starts it on the map', await pg.evaluate("!!Nav.route && Nav.rid === 'rt1' && !$('#hud').hidden"))
        await pg.evaluate("Nav.stop()")

        # ---- Settings: search and «Основное»
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(500)
        v0 = await pg.evaluate("S.voice")
        await pg.click('#u2-main [data-px="s-voice"]'); await pg.wait_for_timeout(200)
        check('9.1 «Основное»: the voice switch is the same setting', await pg.evaluate("S.voice") == (not v0) and await pg.evaluate("$('#s-voice').checked") == (not v0))
        await pg.click('#u2-main [data-px="s-voice"]'); await pg.wait_for_timeout(200)
        await pg.click('#u2-theme [data-t=md]'); await pg.wait_for_timeout(400)
        check('9.2 the look chosen there is the look', await pg.evaluate("S.theme === 'md' && document.body.classList.contains('sun')"))
        await pg.click('#u2-theme [data-t=green]'); await pg.wait_for_timeout(400)
        await pg.fill('#u2-sq', 'автопауз'); await pg.wait_for_timeout(300)
        s = await pg.evaluate("""({ open: [...document.querySelectorAll('#sheet-profile details.grp')].filter(g => g.open && !g.classList.contains('u2sh')).map(g => g.dataset.g),
          ap: (() => { const e = $('#s-autopause').closest('label'); return !e.classList.contains('u2sh'); })(), voice: !$('#s-voice').closest('label').classList.contains('u2sh'), main: $('#u2-main').classList.contains('u2sh') })""")
        check('9.3 search: «автопауз» shows the autopause switch in its open section, hides the rest', s['open'] == ['ride'] and s['ap'] and not s['voice'] and s['main'], s)
        await pg.fill('#u2-sq', 'zzzz'); await pg.wait_for_timeout(200)
        check('9.4 nothing found — it says so', await pg.evaluate("!$('#u2-sqn').hidden"))
        await pg.fill('#u2-sq', ''); await pg.wait_for_timeout(200)
        check('9.5 the search cleared: everything back', await pg.evaluate("!document.querySelector('#sheet-profile .u2sh')"))

        # ---- the switch off: build 206 screens; and on again
        await pg.evaluate("$('#s-ui2').checked = false; $('#s-ui2').dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(700)
        off = await pg.evaluate("({ ui2: document.body.classList.contains('ui2'), S: S.ui2, qa: getComputedStyle(document.querySelector('#r-mine > .qa')).display, home: getComputedStyle(document.querySelector('#u2-home')).display, set: getComputedStyle(document.querySelector('#u2-set')).display, saved: JSON.parse(localStorage.getItem('velo:settings')).ui2 })")
        check('10.1 «Новый вид» off: the old screens, saved', not off['ui2'] and off['S'] is False and off['saved'] is False and off['qa'] != 'none' and off['home'] == 'none' and off['set'] == 'none', off)
        await pg.evaluate("showTab('rec'); Nav.set({name: 'Т3', coords: " + json.dumps(ROUTE) + ", noAsk: true}); Ride.start()"); await pg.wait_for_timeout(900)
        check('10.2 off: riding shows the old panel and the tabs', await pg.evaluate("UI2.mode === '' && getComputedStyle(document.querySelector('.tabs')).visibility === 'visible'") and not await pg.evaluate(VIS, '#u2p'))
        await pg.evaluate("Ride.stop(false); Nav.stop(); $('#s-ui2').checked = true; $('#s-ui2').dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(500)
        check('10.3 on again', await pg.evaluate("document.body.classList.contains('ui2') && S.ui2 === true"))
        check('10.4 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()

        # ---- summary after «Стоп → Сохранить»
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true'], ['velo:sumforce', 'true'], ['velo:settings', json.dumps({'theme': 'green'})]])
        await pg.wait_for_timeout(600); await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autorec = false; S.autopause = false")
        await pg.evaluate(FIX, [LAT0, LON0, 0]); await pg.evaluate("Ride.start()")
        for i in range(1, 40): await pg.evaluate(FIX, [LAT0 + i * 0.0001, LON0 + (i // 20) * 0.0005, 5]); await pg.wait_for_timeout(40)
        await pg.evaluate("$('#c-stop').click()"); await pg.wait_for_timeout(200); await pg.evaluate("$('#st-hist').click()"); await pg.wait_for_timeout(1500)
        sm = await pg.evaluate("({ on: !$('#u2-sum').hidden, km: $('#u2-sk').textContent, mv: $('#u2-sm').textContent, line: !!document.querySelector('#u2-svg polyline'), bar: !$('#savebar').hidden })")
        check('11.1 after «Стоп → В Историю»: the summary with km, time and the track drawn', sm['on'] and sm['km'].endswith('км') and sm['line'], sm)
        check('11.2 the «Сохранено» bar stays as before (rename, file…)', sm['bar'], sm)
        await pg.evaluate("$('#u2-sopen').click()"); await pg.wait_for_timeout(700)
        check('11.3 «Подробнее» opens the ride in History', await pg.evaluate("$('#u2-sum').hidden && !$('#sheet-ride').hidden"))
        check('11.4 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()

        # ---- first launch: three questions, once
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true'], ['velo:onbforce', 'true']])
        await ctx.add_init_script("if (!sessionStorage.getItem('k')) { sessionStorage.setItem('k', 1); localStorage.removeItem('velo:settings'); localStorage.removeItem('velo:onb'); }")
        await pg.reload(); await pg.wait_for_timeout(5500)
        check('12.1 a fresh install: «На чём ездишь?» after the splash', await pg.evaluate("!$('#u2-onb').hidden") and 'На чём ездишь' in await pg.evaluate("$('#u2-onb').textContent"))
        await pg.click('#u2-onb [data-v="b:road"]'); await pg.click('#onb-next'); await pg.wait_for_timeout(200)
        await pg.click('#u2-onb [data-v="green"]'); await pg.click('#onb-next'); await pg.wait_for_timeout(200)
        await pg.click('#u2-onb [data-v="off"]'); await pg.click('#onb-next'); await pg.wait_for_timeout(300)
        o = await pg.evaluate("({ hid: $('#u2-onb').hidden, bike: RO.bike, mode: curMode(), th: S.theme, v: S.voice, onb: localStorage.getItem('velo:onb') })")
        check('12.2 the answers applied: Шоссе, «Зелёный», no voice; asked once', o['hid'] and o['bike'] == 'road' and o['mode'] == 'bike' and o['th'] == 'green' and o['v'] is False and o['onb'] == '1', o)
        await pg.reload(); await pg.wait_for_timeout(5500)
        check('12.3 not asked again', await pg.evaluate("$('#u2-onb').hidden"))
        await b.close()
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), storage=[['velo:ui2force', 'true'], ['velo:onbforce', 'true'], ['velo:settings', json.dumps({'theme': 'dark'})]])
        await pg.wait_for_timeout(5500)
        check('12.4 a rider from before build 207 is never asked', await pg.evaluate("$('#u2-onb').hidden && localStorage.getItem('velo:onb') === '1'"))
        await b.close()

        # ---- wide screen (tablet landscape): the side panel as before
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, geo=(LAT0, LON0), viewport=(1180, 820), storage=[['velo:ui2force', 'true']])
        await pg.wait_for_timeout(600); await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch)"); await pg.evaluate(FIX, [LAT0, LON0, 0])
        await pg.evaluate("Ride.start()"); await pg.wait_for_timeout(900)
        check('13.1 wide screen: the side panel as before, no big panel', await pg.evaluate("document.body.classList.contains('wide') && UI2.mode === ''"))
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
