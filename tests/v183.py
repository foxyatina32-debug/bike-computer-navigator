# v183 (UX audit of build 182): the end window shows every way to save at once (deleting last, still two taps), its main line
# says what the tap really does (a ride on a saved route makes no second copy); the «Сохранено» bar has «Открыть поездку» —
# the ride just saved, opened in History; the assistant's spoken answer does not cut off a turn prompt (it waits behind it)
# and a turn prompt still cuts off an answer; «Игнорировать» is «Скрыть на 2 мин»; «🏠 Домой — выбрать длину и дорогу»
# under «Поехали домой» (no home yet → how to set it); the ways back named by what they do; a compass that does not answer
# is said under the compass button («По GPS»), not by a long message.
# Part 2 — the screen on the bars: while a ride is recorded, a bar with ■ Стоп in every section (and 3D); in the folded panel ■ is
# on the right (where «Стоп» is in the open panel), 48 px, far from ⏸; the turn card bigger (distance ≥ 28 px, instruction ≥ 16 px,
# ✕ / 🔊 40 px, «Перестроить» / «Скрыть» 48 px); the speed in the folded panel ≥ 24 px.
# Part 3 — 🎤 pinned above «где я» while riding (it does not follow the banner); far from a route the card offers «К старту и весь
# маршрут» / «С ближайшей точки · пропустишь N км» (no window after); the Rochvim card says «Только подъезд», «📄 GPX на сайте»
# first; the save bar names the ride and the route apart; the ride just saved outlined in History, a «share» sign on the card;
# the ride settings in four parts. English / Hebrew translated.
# Run: python3 tests/v183.py
import asyncio, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
FIX = "([la, lo, t]) => onFix({ coords: { latitude: la, longitude: lo, accuracy: 5, altitude: 30, altitudeAccuracy: 5, speed: 6, heading: 0 }, timestamp: t })"
VIS = "sel => [...document.querySelectorAll(sel)].filter(b => b.offsetHeight).map(b => b.id)"
# a speech engine that says it is speaking until cancelled, and counts what it was told
SYNTH = """(() => { window.__said = []; window.__cancel = 0; let speaking = false;
  const fake = { get speaking() { return speaking; }, get pending() { return false; }, cancel() { window.__cancel++; speaking = false; },
    speak(u) { window.__said.push(u.text); speaking = true; try { u.onstart && u.onstart(); } catch {} }, getVoices() { return []; } };
  Object.defineProperty(window, 'speechSynthesis', { value: fake, configurable: true }); S.voice = true; })()"""

async def main():
    url = serve(8983)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=(32.09, 34.88))
        await pg.wait_for_timeout(1200)
        await pg.evaluate("navigator.geolocation.clearWatch(GPS.watch); S.autopause = false; 0")
        t = [await pg.evaluate("Date.now()")]
        async def ride(n, lat0):
            await pg.evaluate("Ride.start()")
            for i in range(n):
                t[0] += 1000; await pg.evaluate(FIX, [lat0 + i * 6 / 110540, 34.88, t[0]])

        # ---- 1. the end window
        await ride(120, 32.09)
        await pg.evaluate("document.getElementById('c-stop').click()"); await pg.wait_for_timeout(300)
        vis = await pg.evaluate(VIS, '#ask-stop button')
        check('1.1 every way to save at once, deleting last', vis == ['st-save', 'st-hist', 'st-file', 'st-cont', 'st-del'], vis)
        g = await pg.evaluate("""(() => { const r = id => document.getElementById(id).getBoundingClientRect();
          return { delBelow: r('st-del').top > r('st-cont').bottom, saveH: r('st-save').height, histH: r('st-hist').height, fileH: r('st-file').height }; })()""")
        check('1.2 «Удалить» under «Продолжить поездку»; the three ways to save are full buttons (≥ 44 px)', g['delBelow'] and min(g['saveH'], g['histH'], g['fileH']) >= 44, g)
        sub = await pg.evaluate("document.querySelector('#st-save span').textContent")
        check('1.3 a ride of 700 m: «В Историю и в «Мои маршруты»»', sub == 'В Историю и в «Мои маршруты»', sub)
        await pg.click('#st-del'); await pg.wait_for_timeout(150)
        st = await pg.evaluate("({ open: !document.getElementById('ask-stop').hidden, txt: document.querySelector('#st-del b').textContent, st: Ride.status })")
        check('1.4 deleting still asks twice (one tap: the window stays, the ride goes on)', st['open'] and 'ещё раз' in st['txt'] and st['st'] != 'idle', st)
        await pg.click('#st-cont'); await pg.wait_for_timeout(150)
        await pg.evaluate("Nav.rid = 'r-test'; document.getElementById('c-stop').click()"); await pg.wait_for_timeout(250)
        sub = await pg.evaluate("document.querySelector('#st-save span').textContent")
        check('1.5 riding a saved route: «маршрут уже есть в «Мои маршруты»» (no promise of a second copy)', 'уже есть' in sub, sub)
        await pg.evaluate("Nav.rid = null; document.getElementById('ask-stop').hidden = true; 0")

        # ---- 2. «Сохранено» → «Открыть поездку»
        await pg.evaluate("document.getElementById('c-stop').click()"); await pg.wait_for_timeout(250)
        await pg.click('#st-hist'); await pg.wait_for_timeout(2500)
        bar = await pg.evaluate("({ vis: !document.getElementById('savebar').hidden, open: !document.getElementById('sb-open').hidden, id: Ride.lastSaved && Ride.lastSaved.id })")
        check('2.1 the bar after saving has «Открыть поездку»', bar['vis'] and bar['open'] and bar['id'], bar)
        geo = await pg.evaluate("""(() => { const s = document.getElementById('savebar').getBoundingClientRect(), r = [...document.querySelectorAll('#savebar .sb-row .btn')].filter(b => b.offsetHeight).map(b => b.getBoundingClientRect());
          return { inside: r.every(x => x.left >= s.left - 1 && x.right <= s.right + 1), tall: r.every(x => x.height >= 44), one: new Set(r.map(x => Math.round(x.top))).size === 1 }; })()""")
        check('2.2 its row fits the bar on one line, buttons ≥ 44 px', geo['inside'] and geo['tall'] and geo['one'], geo)
        await pg.click('#sb-open'); await pg.wait_for_timeout(1200)
        o = await pg.evaluate("({ sheet: !document.getElementById('sheet-ride').hidden, cur: HS.cur && HS.cur.id, bar: document.getElementById('savebar').hidden })")
        check('2.3 «Открыть поездку»: that ride opened, the bar gone', o['sheet'] and o['cur'] == bar['id'] and o['bar'], o)
        await pg.evaluate("closeRide()"); await pg.wait_for_timeout(600)
        h = await pg.evaluate("!document.getElementById('sheet-history').hidden")
        check('2.4 closing it leads to History (where the ride lives)', h, h)
        await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(500)

        # ---- 3. the assistant's voice and the turn prompts
        await pg.evaluate(SYNTH)
        # the mic press itself hushes the phone (the recognizer must not hear it) — the answer comes later, maybe over a new turn prompt
        await pg.evaluate("Voice.open()"); await pg.wait_for_timeout(400)
        await pg.evaluate("Voice.close()"); await pg.wait_for_timeout(300)   # heard: no longer listening (prompts are held while it listens)
        await pg.evaluate("window.__said = []; say('Через 200 метров поверните направо', true)")
        c0 = await pg.evaluate("window.__cancel")
        await pg.evaluate("Voice.run('когда закат')"); await pg.wait_for_timeout(600)
        r = await pg.evaluate("({ said: window.__said.slice(), cancel: window.__cancel })")
        check('3.1 an answer while a turn prompt is spoken: not cut off, the answer waits behind it', r['cancel'] == c0 and len(r['said']) >= 2 and 'направо' in r['said'][0], r)
        await pg.evaluate("speechSynthesis.cancel(); window.__said = []; window.__cancel = 0; say('Точка маршрута пройдена')")
        await pg.evaluate("Voice.run('когда закат')"); await pg.wait_for_timeout(600)
        r = await pg.evaluate("({ said: window.__said.slice(), cancel: window.__cancel })")
        check('3.2 an answer over an ordinary message: it may cut it off (as before)', r['cancel'] >= 1 and len(r['said']) >= 2, r)
        c1 = r['cancel']
        await pg.evaluate("say('Через 100 метров поверните налево', true)")
        r = await pg.evaluate("({ said: window.__said.slice(-1)[0], cancel: window.__cancel })")
        check('3.3 a turn prompt cuts off a long answer', r['cancel'] > c1 and 'налево' in r['said'], r)
        await pg.evaluate("Voice.close && Voice.close(); 0")

        # ---- 4. labels: «Скрыть на 2 мин», the ways back, «⇆ Развернуть»
        lab = await pg.evaluate("""({ ign: document.getElementById('nv-ignore').textContent, back: document.getElementById('nav-back').textContent, ret: document.getElementById('nav-ret').textContent,
          rb: document.querySelector('#rt-back b').textContent, rl: document.querySelector('#rt-loop b').textContent, rev: document.getElementById('nr-pv-rev').textContent })""")
        check('4.1 «Скрыть на 2 мин» instead of «Игнорировать»', lab['ign'] == 'Скрыть на 2 мин', lab['ign'])
        check('4.2 the ways back say what they do', lab['back'] == lab['rb'] == '⇄ Вернуться той же дорогой' and lab['ret'] == lab['rl'] == '⟳ Вернуться другой дорогой', lab)
        check('4.3 the preview turns the route round: «⇆ Развернуть»', lab['rev'] == '⇆ Развернуть', lab['rev'])
        await pg.evaluate("Nav.ignoreOffUntil = 0; 0")
        src = await pg.evaluate("document.getElementById('nv-ignore').onclick.toString()")
        check('4.4 «Скрыть на 2 мин» still hides the warning for 120 s', '120000' in src, src[:120])

        # ---- 5. home: the quick way and the way of a chosen length side by side
        await pg.evaluate("lsSet('home', null); showTab('routes')"); await pg.wait_for_timeout(400)
        g = await pg.evaluate("""(() => { const a = document.getElementById('rt-home').getBoundingClientRect(), b = document.getElementById('rt-home2').getBoundingClientRect();
          return { vis: b.height > 0, below: b.top >= a.bottom, h: b.height, txt: document.getElementById('rt-home2').textContent }; })()""")
        check('5.1 «🏠 Домой — выбрать длину и дорогу» right under «Поехали домой», ≥ 44 px', g['vis'] and g['below'] and g['h'] >= 44, g)
        await pg.click('#rt-home2'); await pg.wait_for_timeout(500)
        st = await pg.evaluate("({ vc: !document.getElementById('vc').hidden, st: document.getElementById('vc-st').textContent, gen: !document.getElementById('ask-gen').hidden })")
        check('5.2 no home yet: the panel says how to set it (no questions about a way to nowhere)', st['vc'] and 'Дом' in st['st'] and not st['gen'], st)
        await pg.evaluate("Voice.close && Voice.close(); lsSet('home', { name: 'Дом', ll: [32.10, 34.90] }); showTab('routes')"); await pg.wait_for_timeout(400)
        await pg.click('#rt-home2'); await pg.wait_for_timeout(500)
        st = await pg.evaluate("({ gen: !document.getElementById('ask-gen').hidden, type: Gen.ans.type, q: document.getElementById('gq-n').textContent, step: genSteps()[Gen.step] })")
        check('5.3 home set: the questions start at the length, the way home already chosen', st['gen'] and st['type'] == 'tohome' and st['step'] == 'km', st)
        await pg.evaluate("document.getElementById('ask-gen').hidden = true; showTab('rec')"); await pg.wait_for_timeout(300)

        # ---- 6. the compass that does not answer: said under the button
        await pg.evaluate("Compass.on = false; Compass.hdg = null; S.orient = 'compass'; renderCompass()")
        l1 = await pg.evaluate("document.getElementById('compass-lbl').textContent")
        await pg.evaluate("Compass.on = true; Compass.hdg = 90; Compass.t = Date.now(); window.__ct = setInterval(() => { Compass.t = Date.now(); }, 300)"); await pg.wait_for_timeout(1900)
        l2 = await pg.evaluate("document.getElementById('compass-lbl').textContent")
        await pg.evaluate("clearInterval(window.__ct); Compass.on = false"); await pg.wait_for_timeout(3600)
        l3 = await pg.evaluate("document.getElementById('compass-lbl').textContent")
        check('6.1 «По GPS» under the compass while it does not answer, «Компас» once it does, back to «По GPS»', (l1, l2, l3) == ('По GPS', 'Компас', 'По GPS'), (l1, l2, l3))
        await pg.evaluate("toast('x', 10); setOrientation('compass')"); await pg.wait_for_timeout(700)
        tt = await pg.evaluate("document.getElementById('toast').textContent")
        check('6.2 the message is short (≤ 45 characters)', len(tt) <= 45 and 'GPS' in tt, tt)
        await pg.evaluate("setOrientation('north', true)")
        # ---- 8. part 2: ■ Стоп in every section
        await pg.evaluate("Ride.start()")
        for i in range(30):
            t[0] += 1000; await pg.evaluate(FIX, [32.2 + i * 6 / 110540, 34.88, t[0]])
        await pg.evaluate("showTab('routes')"); await pg.wait_for_timeout(1300)
        g = await pg.evaluate("""(() => { const b = document.getElementById('recbar'), s = document.getElementById('rb-stop').getBoundingClientRect(), tb = document.querySelector('.tabs').getBoundingClientRect();
          return { vis: !b.hidden && s.height > 0, h: s.height, right: s.right > innerWidth - 30, aboveTabs: s.bottom <= tb.top, num: document.getElementById('rb-num').textContent, st: document.getElementById('rb-st').textContent }; })()""")
        check('8.1 «Маршруты» while recording: the ride bar, ■ Стоп ≥ 52 px on the right, above the tab bar', g['vis'] and g['h'] >= 52 and g['right'] and g['aboveTabs'] and 'км' in g['num'], g)
        clr = await pg.evaluate("""(() => { const sh = document.getElementById('sheet-routes'); sh.scrollTop = 1e6; const kids = [...sh.querySelectorAll('*')].filter(e => e.offsetHeight && getComputedStyle(e).position !== 'sticky');
          const last = Math.max(...kids.map(e => e.getBoundingClientRect().bottom)); return { last, bar: document.getElementById('recbar').getBoundingClientRect().top }; })()""")
        check('8.2 the end of the section scrolls clear of the bar', clr['last'] <= clr['bar'] + 1, clr)
        await pg.click('#rb-stop'); await pg.wait_for_timeout(300)
        check('8.3 ■ in the bar opens «Завершить поездку?»', await pg.is_visible('#st-save'))
        await pg.click('#st-cont'); await pg.wait_for_timeout(200)
        for tab in ('history', 'settings'):
            await pg.evaluate(f"showTab('{tab}')"); await pg.wait_for_timeout(300)
            check(f'8.4 «{tab}»: the bar is there too', await pg.evaluate("!document.getElementById('recbar').hidden"))
        await pg.evaluate("Ride.pause()"); await pg.wait_for_timeout(1200)
        check('8.5 paused: the bar says «Пауза»', await pg.evaluate("document.getElementById('rb-st').textContent === 'Пауза' && document.getElementById('recbar').classList.contains('paused')"))
        await pg.click('#rb-map'); await pg.wait_for_timeout(400)
        st = await pg.evaluate("({ bar: document.getElementById('recbar').hidden, hud: !document.getElementById('hud').hidden })")
        check('8.6 a tap on the bar: the map with its panel, the bar gone', st['bar'] and st['hud'], st)
        await pg.evaluate("document.getElementById('v3d').hidden = false; renderRecBar()")
        z = await pg.evaluate("({ vis: !document.getElementById('recbar').hidden, z: +getComputedStyle(document.getElementById('recbar')).zIndex })")
        check('8.7 in 3D the bar is above the 3D view (below the windows)', z['vis'] and 88 < z['z'] < 90, z)
        await pg.evaluate("document.getElementById('v3d').hidden = true; renderRecBar(); Ride.start()"); await pg.wait_for_timeout(300)

        # ---- 9. part 2: the folded panel and the turn card
        await pg.evaluate("setCompact(true); placeGpxBtn()"); await pg.wait_for_timeout(500)
        g = await pg.evaluate("""(() => { const r = id => document.getElementById(id).getBoundingClientRect(), cells = [...document.querySelectorAll('#mini .c')].filter(c => c.offsetHeight).map(c => c.getBoundingClientRect());
          const ms = r('m-stop'), mp = r('m-play'), ex = r('hud-max');
          return { right: cells.every(c => ms.left >= c.right - 1) && ex.left >= ms.right - 1, h: ms.height, apart: ms.left - mp.right, sp: parseFloat(getComputedStyle(document.querySelector('#mini .c.sp b')).fontSize) }; })()""")
        check('9.1 folded panel: ■ right of the numbers (before ⌃), 48 px, far from ⏸', g['right'] and g['h'] >= 48 and g['apart'] > 100, g)
        check('9.2 the speed in the folded panel ≥ 24 px', g['sp'] >= 24, g['sp'])
        import json, math
        k = 111320 * math.cos(32.2 * math.pi / 180); la = 32.2 + 29 * 6 / 110540
        rt = [[la + i * 20 / 110540, 34.88, 50] for i in range(30)] + [[la + 580 / 110540, 34.88 + d / k, 50] for d in range(20, 400, 20)]
        await pg.evaluate(f"Nav.set({{name: 'Т', coords: {json.dumps(rt)}, noAsk: true}})"); await pg.wait_for_timeout(600)
        t[0] += 1000; await pg.evaluate(FIX, [la + 0.00002, 34.88, t[0]]); await pg.wait_for_timeout(700)
        g = await pg.evaluate("""(() => { const f = q => parseFloat(getComputedStyle(document.querySelector(q)).fontSize); const x = document.getElementById('nv-x').getBoundingClientRect(), sn = document.getElementById('nv-snd').getBoundingClientRect();
          return { d: f('#navb .d'), t: f('#navb .t'), x: Math.min(x.width, x.height), snd: Math.min(sn.width, sn.height), gap: sn.top - x.bottom }; })()""")
        check('9.3 the turn card: distance ≥ 28 px, instruction ≥ 16 px', g['d'] >= 28 and g['t'] >= 16, g)
        check('9.4 ✕ and 🔊 are 40 px targets, apart', g['x'] >= 40 and g['snd'] >= 40 and g['gap'] >= 6, g)
        await pg.evaluate("document.getElementById('nv-act').hidden = false")
        h = await pg.evaluate("Math.min(...[...document.querySelectorAll('#nv-act button')].map(b => b.getBoundingClientRect().height))")
        check('9.5 «Перестроить» / «Скрыть на 2 мин» 48 px', h >= 48, h)
        await pg.evaluate("document.getElementById('nv-act').hidden = true")

        # ---- 10. part 3: 🎤 pinned above «где я»
        await pg.evaluate("placeGpxBtn()"); await pg.wait_for_timeout(300)
        m1 = await pg.evaluate("(() => { const m = document.getElementById('t-mic').getBoundingClientRect(), l = document.getElementById('c-loc').getBoundingClientRect(); return { top: m.top, gap: l.top - m.bottom, right: Math.abs(m.right - l.right) < 12, vis: !document.getElementById('t-mic').classList.contains('ovh') }; })()")
        check('10.1 riding: 🎤 right above «где я», bottom right', 0 <= m1['gap'] <= 24 and m1['right'] and m1['vis'], m1)
        await pg.evaluate("document.getElementById('navb').classList.add('off'); document.getElementById('nv-act').hidden = false; placeGpxBtn()"); await pg.wait_for_timeout(400)
        m2 = await pg.evaluate("document.getElementById('t-mic').getBoundingClientRect().top")
        check('10.2 the banner grows (off the route): 🎤 stays where it was', abs(m2 - m1['top']) < 2, (m1['top'], m2))
        ov = await pg.evaluate("""(() => { const m = document.getElementById('t-mic').getBoundingClientRect(); return ['#z-in', '#z-out', '#z-me', '#t-compass', '#t-sos'].map(q => document.querySelector(q)).filter(e => e && e.offsetHeight && !e.classList.contains('ovh') && !e.hidden)
          .filter(e => { const r = e.getBoundingClientRect(); return r.bottom > m.top && r.top < m.bottom && r.right > m.left && r.left < m.right; }).map(e => e.id); })()""")
        check('10.3 nothing on top of 🎤', not ov, ov)
        await pg.evaluate("document.getElementById('navb').classList.remove('off'); document.getElementById('nv-act').hidden = true; Nav.stop(); placeGpxBtn()")

        # ---- 11. part 3: where the ride begins, chosen on the card
        t[0] += 1000; await pg.evaluate(FIX, [32.2, 34.90, t[0]]); await pg.wait_for_timeout(300)   # ~1.9 km east of the line
        line = [[32.19 + i * 0.0005, 34.88, 40] for i in range(60)]
        await pg.evaluate(f"routeView({{ name: 'Тестовый', line: {json.dumps(line)}, kind: 'mine' }}, null, it => Nav.set({{ name: it.name, coords: it.line }}))"); await pg.wait_for_timeout(500)
        j = await pg.evaluate("({ vis: !document.getElementById('nr-pv-join').hidden, s: document.getElementById('nr-pv-near-s').textContent, go: !document.getElementById('nr-pv-go').hidden })")
        check('11.1 far from the route: «К старту и весь маршрут» / «С ближайшей точки · пропустишь N км» on the card, «Поехали» stays', j['vis'] and 'пропустишь' in j['s'] and 'км' in j['s'] and j['go'], j)
        await pg.evaluate("window.__jc = []; const o = Nav.joinChoice.bind(Nav); Nav.joinChoice = k => { window.__jc.push(k); return o(k); }; 0")
        await pg.click('#nr-pv-near')
        for _ in range(4):
            t[0] += 1000; await pg.evaluate(FIX, [32.2, 34.90, t[0]]); await pg.wait_for_timeout(500)
        st = await pg.evaluate("({ jc: window.__jc, ask: !document.getElementById('ask-join').hidden, route: !!Nav.route })")
        check('11.2 «С ближайшей точки»: navigation from the nearest point, no window «Вы не на маршруте»', st['jc'] == ['near'] and not st['ask'] and st['route'], st)
        await pg.evaluate("Nav.stop(); window.__jc = []")
        await pg.evaluate(f"routeView({{ name: 'Тестовый', line: {json.dumps(line)}, kind: 'mine' }}, null, it => Nav.set({{ name: it.name, coords: it.line }}))"); await pg.wait_for_timeout(400)
        await pg.click('#nr-pv-go')
        for _ in range(4):
            t[0] += 1000; await pg.evaluate(FIX, [32.2, 34.90, t[0]]); await pg.wait_for_timeout(500)
        st = await pg.evaluate("({ jc: window.__jc, ask: !document.getElementById('ask-join').hidden })")
        check('11.3 «Поехали» still asks in the window (every choice there)', st['ask'] and st['jc'] == [], st)
        await pg.evaluate("document.getElementById('ask-join').hidden = true; Nav.stop()")
        await pg.evaluate(f"routeView({{ name: 'Рядом', line: {json.dumps([[32.2 + i * 0.0003, 34.90, 40] for i in range(40)])}, kind: 'mine' }})"); await pg.wait_for_timeout(400)
        check('11.4 at the start already: no choice on the card', await pg.evaluate("document.getElementById('nr-pv-join').hidden"))
        await pg.evaluate("nearPvClose(); rkPreview({ name: 'רוכבים', start: [32.21, 34.9], len: 22000, asc: 300, d: 1200, rtype: 'loop', url: 'https://example.com' }, null)"); await pg.wait_for_timeout(400)
        rk = await pg.evaluate("({ go: document.getElementById('nr-pv-go').textContent, site: document.getElementById('nr-pv-site').textContent, sitePri: document.getElementById('nr-pv-site').classList.contains('pri'), goPri: document.getElementById('nr-pv-go').classList.contains('pri'), join: document.getElementById('nr-pv-join').hidden })")
        check('11.5 Rochvim card: «Только подъезд», «📄 GPX на сайте» first', rk['go'] == 'Только подъезд' and 'GPX' in rk['site'] and rk['sitePri'] and not rk['goPri'] and rk['join'], rk)
        await pg.evaluate("nearPvClose()")
        rk = await pg.evaluate("({ go: document.getElementById('nr-pv-go').textContent, goPri: document.getElementById('nr-pv-go').classList.contains('pri'), site: document.getElementById('nr-pv-site').classList.contains('pri') })")
        check('11.6 the next card is an ordinary one again', rk['go'] == 'Поехали' and rk['goPri'] and not rk['site'], rk)

        # ---- 12. part 3: the save bar, History, the settings
        await pg.evaluate("document.getElementById('c-stop').click()"); await pg.wait_for_timeout(250)
        await pg.click('#st-save')
        await pg.wait_for_function("!document.getElementById('savebar').hidden && !document.getElementById('savebar').dataset.pending", timeout=20000); await pg.wait_for_timeout(300)
        sub = await pg.evaluate("document.getElementById('sb-sub').textContent")
        check('12.1 the bar names the ride and the route apart', ('Поездка:' in sub and 'Маршрут:' in sub) or sub.startswith('В Истории'), sub)
        rid = await pg.evaluate("Ride.lastSaved && Ride.lastSaved.id")
        await pg.evaluate("showTab('history')"); await pg.wait_for_timeout(800)
        h = await pg.evaluate(f"(() => {{ const c = document.querySelector('#ride-list .rideit[data-open=\"{rid}\"]'); return {{ fresh: !!(c && c.classList.contains('fresh')), others: document.querySelectorAll('#ride-list .rideit.fresh').length, svg: !!(c && c.querySelector('.rcgo svg')) }}; }})()")
        check('12.2 History: the ride just saved outlined (only it), the share sign on its card', h['fresh'] and h['others'] == 1 and h['svg'], h)
        hs = await pg.evaluate("[...document.querySelectorAll('details[data-g=ride] h3')].map(h => h.textContent)")
        check('12.3 the ride settings in parts: Запись, Навигация, Экран на руле, Авто', hs[:4] == ['Запись', 'Навигация', 'Экран на руле', 'Авто'], hs)
        check('12.4 «🔊 Проверить подсказки поворотов»', await pg.evaluate("document.getElementById('voice-test').textContent") == '🔊 Проверить подсказки поворотов')
        await b.close()

        # ---- 7. English and Hebrew
        for lang in ('en', 'he'):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), geo=(32.09, 34.88))
            await pg.wait_for_timeout(1200)
            txt = await pg.evaluate("""['sb-open', 'nv-ignore', 'rt-home2', 'nav-back', 'nav-ret', 'nr-pv-rev', 'nr-pv-start', 'nr-pv-near', 'rb-stop', 'voice-test'].map(id => document.getElementById(id).textContent).join(' | ')
              + ' | ' + document.getElementById('ver-note').textContent + ' | ' + [...document.querySelectorAll('details[data-g=ride] h3')].map(h => h.textContent).join(' | ')""")
            check(f'7 [{lang}] the new words translated, no Russian left', not re.search('[А-Яа-яЁё]', txt), txt)
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
