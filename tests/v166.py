# v166 (audit): no location access → ▶ does not start a ride that records nothing (a just-started one goes back to «ready»;
# a ride already under way is kept); SOS with no location access says so inside its own window (no second window on top),
# «Повторить» there picks the position up once allowed; the compass diagnostics line is folded under «Диагностика компаса».
# Drawing an area: two fingers turn the map too (a twist over 12°), the area drawn on the turned map lies where the finger drew it,
# the turn goes back when drawing ends. ru / en / he. Run: python3 tests/v166.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app, geo_deny, geo_allow
from areagen import draw, fingers2, open_area, TOUCH
from playwright.async_api import async_playwright
import math
async def twist(pg, cx, cy, r, a0, a1, steps=10):   # two fingers on a circle of r px about (cx, cy), turned from a0° to a1°
    P = lambda a, s: (cx + s * r * math.cos(math.radians(a)), cy + s * r * math.sin(math.radians(a)))
    await pg.evaluate(TOUCH, ['pointerdown', [[11, *P(a0, -1)], [12, *P(a0, 1)]]])
    for i in range(1, steps + 1):
        a = a0 + (a1 - a0) * i / steps; await pg.evaluate(TOUCH, ['pointermove', [[11, *P(a, -1)], [12, *P(a, 1)]]]); await pg.wait_for_timeout(30)
    await pg.evaluate(TOUCH, ['pointerup', [[11, *P(a1, -1)], [12, *P(a1, 1)]]]); await pg.wait_for_timeout(300)
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
FRESH = "navigator.geolocation.clearWatch(GPS.watch); GPS.watch = null; GPS.fix = null; GPS.good = null; GPS.denied = false; geoHelp(false)"
ST = "({ st: Ride.status, ban: !document.getElementById('geohelp').hidden, denied: GPS.denied, t: window.__lastToasts || '' })"

async def main():
    url = serve(9166)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await geo_deny(ctx, pg)
        # ---- 1. ▶ with no location access
        await pg.evaluate(FRESH); await pg.evaluate("window.__lastToasts = ''; document.getElementById('c-play').click()"); await pg.wait_for_timeout(1200)
        r = await pg.evaluate(ST)
        check('1.1 ▶, the phone refuses the location: back to «ready», the banner says how to allow it', r['st'] == 'idle' and r['ban'] and r['denied'], r)
        check('1.2 …and says the ride was not started', 'Запись не начата' in r['t'], r['t'][-160:])
        check('1.3 nothing left to restore after a restart', await pg.evaluate("DB.get('kv', 'currentRide').then(x => !x)"))
        await pg.evaluate("geoHelp(false); document.getElementById('c-play').click()"); await pg.wait_for_timeout(500)
        r = await pg.evaluate(ST)
        check('1.4 ▶ again while still refused: stays «ready», the banner comes back', r['st'] == 'idle' and r['ban'], r)
        # a ride already under way (paused, with a track) is never thrown away by a refusal
        await pg.evaluate("geoHelp(false); Object.assign(Ride, { status: 'rec', track: [[32.09, 34.88, 20, Date.now() - 60000], [32.1, 34.88, 20, Date.now()]], dist: 1100 }); Ride.unstart()")
        check('1.5 a ride with a track is kept (only a just-started empty one goes back)', await pg.evaluate("Ride.status === 'rec' && Ride.track.length === 2"))
        await pg.evaluate("Ride.stop(false)"); await pg.wait_for_timeout(500)
        # ---- 2. SOS with no location access
        await pg.evaluate(FRESH); await pg.evaluate("document.getElementById('t-sos').click()"); await pg.wait_for_timeout(1200)
        r = await pg.evaluate("({ sos: !document.getElementById('ask-sos').hidden, ban: !document.getElementById('geohelp').hidden, ll: document.getElementById('sos-ll').textContent, meta: document.getElementById('sos-meta').textContent, retry: !document.getElementById('sos-geo').hidden, call: [...document.querySelectorAll('#ask-sos .sos-call a')].map(a => a.offsetParent ? a.getAttribute('href') : '') })")
        check('2.1 SOS, location refused: one window — the location banner does not open over it', r['sos'] and not r['ban'], r)
        check('2.2 the SOS window itself says there is no location access, how to allow it, «Повторить»', 'Нет доступа к геолокации' in r['ll'] and len(r['meta']) > 20 and r['retry'], r)
        check('2.3 the emergency numbers stay there', r['call'] == ['tel:101', 'tel:100', 'tel:102'], r['call'])
        await geo_allow(ctx, pg)
        await pg.evaluate("document.getElementById('sos-geo').click()"); await pg.wait_for_function("!!GPS.fix", timeout=8000); await pg.wait_for_timeout(2300)
        r = await pg.evaluate("({ ll: document.getElementById('sos-ll').textContent, retry: !document.getElementById('sos-geo').hidden, wa: document.getElementById('sos-wa').disabled })")
        check('2.4 allowed, «Повторить»: the coordinates appear, sending works', r['ll'].startswith('32.09') and not r['retry'] and not r['wa'], r)
        await pg.evaluate("SOS.close()")
        await geo_deny(ctx, pg); await pg.evaluate(FRESH); await pg.evaluate("geoRetry()"); await pg.wait_for_timeout(800)
        check('2.5 SOS closed: the usual location banner still opens', await pg.evaluate("!document.getElementById('geohelp').hidden"))
        await pg.evaluate("geoHelp(false)"); await geo_allow(ctx, pg); await pg.evaluate("geoRetry()"); await pg.wait_for_function("!!GPS.fix", timeout=8000)
        # ---- 3. compass diagnostics folded
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(400)
        r = await pg.evaluate("(() => { const d = document.getElementById('compass-diag'), det = d.closest('details.diag'); return { det: !!det, open: det && det.open, vis: d.checkVisibility(), sum: det && det.querySelector('summary').textContent, sumVis: det && !!det.querySelector('summary').offsetParent }; })()")
        check('3.1 the compass diagnostics line is folded under «Диагностика компаса» (closed, the heading visible)', r['det'] and not r['open'] and not r['vis'] and r['sum'] == 'Диагностика компаса' and r['sumVis'], r)
        await pg.evaluate("document.querySelector('details.diag summary').click()"); await pg.wait_for_timeout(900)
        check('3.2 opened: the line is there and filled', await pg.evaluate("(() => { const d = document.getElementById('compass-diag'); return !!d.offsetParent && /v\\d+/.test(d.textContent); })()"))
        # ---- 4. drawing an area: two fingers turn the map too
        await pg.evaluate("showTab('rec'); setOrientation('north', true); map.setView([32.09, 34.88], 14, {animate: false}); setFollow(false)"); await pg.wait_for_timeout(300)
        await open_area(pg)
        h0 = await pg.evaluate("mapHdg")
        await twist(pg, 195, 420, 60, 0, 8)   # a pinch that twists a little: no turn
        check('4.1 a slight twist (8°) does not turn the map', abs(await pg.evaluate("norm180(mapHdg)")) < .5)
        await twist(pg, 195, 420, 60, 0, 60)
        r = await pg.evaluate("({ h: norm180(mapHdg), rot: RotMan.on, line: !!AreaD.stroke || !!AreaD.line, draw: !document.getElementById('area-draw').hidden, hint: document.getElementById('ad-hint').textContent })")
        check('4.2 two fingers turned 60°: the map turns (~48° after the 12° dead zone), nothing drawn, still drawing', 40 < abs(r['h']) < 56 and not r['line'] and r['draw'], r)
        check('4.3 while drawing the compass / course leave the turn alone (turned by hand)', r['rot'], r)
        check('4.4 the hint tells two fingers turn the map', 'поворачивать' in r['hint'], r['hint'])
        X = await pg.evaluate("(() => { const l = map.containerPointToLatLng([110, 330]); return [l.lat, l.lng]; })()")
        Y = await pg.evaluate("(() => { const l = map.containerPointToLatLng([300, 640]); return [l.lat, l.lng]; })()")
        await draw(pg, 110, 330, 55)
        r = await pg.evaluate(f"(() => {{ const P = AreaD.poly || []; const inside = ([y, x]) => {{ let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) {{ const [yi, xi] = P[i], [yj, xj] = P[j]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) c = !c; }} return c; }}; return {{ n: P.length, x: inside({X}), y: inside({Y}), ok: !document.getElementById('ad-ok').hidden }}; }})()")
        check('4.5 an area drawn on the turned map lies where the finger drew it', r['n'] >= 8 and r['x'] and not r['y'] and r['ok'], r)
        h1 = await pg.evaluate("norm180(mapHdg)")
        await fingers2(pg, (150, 450), (240, 450), (150, 520), (240, 520))
        check('4.6 after drawing, two fingers still move the turned map; the area stays', await pg.evaluate("!!AreaD.poly && !document.getElementById('ad-ok').hidden") and abs(await pg.evaluate("norm180(mapHdg)") - h1) < .5)
        await pg.click('#ad-x'); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ h: norm180(mapHdg), rot: RotMan.on })")
        check('4.7 drawing closed: the map back to north up, as before drawing', abs(r['h'] - h0) < .5 and not r['rot'], [h0, r])
        await open_area(pg); await twist(pg, 195, 420, 60, 0, 50); await draw(pg, 195, 420, 70)
        await pg.click('#ad-ok'); await pg.wait_for_timeout(500)
        r = await pg.evaluate("({ h: norm180(mapHdg), rot: RotMan.on, gen: !document.getElementById('ask-gen').hidden })")
        check('4.8 «Готово» on a turned map: the questions open, the map back to north up', r['gen'] and abs(r['h']) < .5 and not r['rot'], r)
        await pg.evaluate("document.getElementById('ask-gen').hidden = true")
        # ---- 5. audit 2
        # 5.1 one climb count and one riding time for the summary and the analysis
        r = await pg.evaluate("""(async () => {
          const c = []; for (let i = 0; i <= 200; i++) c.push([32.09 + i * 0.0005, 34.88, 20 + 15 * Math.sin(i / 9) + i * 0.1]);
          const f = { geometry: { coordinates: c.map(p => [p[1], p[0], p[2]]) } }, br = brAscent(f, { 'filtered ascend': '23' });
          await openRouteInfo(null, 'rec', { name: 'T', coords: c }); await new Promise(r => setTimeout(r, 300));
          const st = [...document.querySelectorAll('#ri-body .stats b')].map(b => b.textContent);
          const cl = climbOf(c), mix = [6000, 4000, 1100], tot = cumDist(c).pop();
          return { br, up: Math.round(cl.up), down: Math.round(cl.down), st, rt: Math.round(rideTime({ distance: tot, mix, ascent: ascentOf(c) }, 'xc', 'bike')), it: Math.round(insTime(c, mix, 'xc', S.fit ?? 1) / 1000) };
        })()""")
        check('5.1 the climb: BRouter’s own figure not used when the line has heights; the analysis shows the same up / down', abs(r['br'] - r['up']) < 1 and r['st'][1] == str(r['up']) and r['st'][2] == str(r['down']), r)
        check('5.2 the riding time: the summary’s formula is the analysis’ one (climbing and fitness counted)', abs(r['rt'] - r['it']) <= 1, r)
        await pg.evaluate("document.querySelectorAll('.sheet').forEach(s => s.hidden = true); showTab('rec')")
        # 5.3 the ride panel says what the GPS does (a fresh fix first: the emulated GPS sends one only when the position changes,
        # a phone keeps sending — on a slow machine the last one had grown old and the panel rightly said «Ищу спутники…»)
        await ctx.set_geolocation({'latitude': 32.09001, 'longitude': 34.88, 'accuracy': 5}); await pg.wait_for_timeout(600)
        await ctx.set_geolocation({'latitude': 32.09, 'longitude': 34.88, 'accuracy': 5}); await pg.wait_for_timeout(1600)
        a = await pg.evaluate("document.getElementById('hud-st').textContent")
        await geo_deny(ctx, pg); await pg.evaluate(FRESH); await pg.wait_for_timeout(2200)
        b1 = await pg.evaluate("document.getElementById('hud-st').textContent")
        await pg.evaluate("geoRetry()"); await pg.wait_for_timeout(2400)
        c1 = await pg.evaluate("document.getElementById('hud-st').textContent")
        await pg.evaluate("geoHelp(false)")
        check('5.3 before a ride: «Готов к записи · GPS ±5 м» / «Ищу спутники…» / «GPS недоступен»', a.startswith('Готов к записи · GPS ±') and b1 == 'Ищу спутники…' and c1 == 'GPS недоступен', [a, b1, c1])
        # 5.4 the generator with no position: said on the first question, a start on the map
        await pg.evaluate("lsSet('lastFix', null); GPS.fix = null; geoHelp(false); showTab('routes'); routeSeg('plan'); genOpen({}, false)"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ n: document.getElementById('gq-n').textContent, t: document.querySelector('.gq-nogps') ? document.querySelector('.gq-nogps').textContent : '' })")
        check('5.4 no position: the first question says so and offers a start on the map', '1 из' in r['n'] and 'GPS недоступен' in r['t'] and 'точка на карте' in r['t'], r)
        await pg.click('#gq-mapstart'); await pg.wait_for_timeout(300)
        hid = await pg.evaluate("document.getElementById('ask-gen').hidden")
        await pg.evaluate("map.fire('click', { latlng: L.latLng(32.12, 34.9), containerPoint: L.point(10, 10), originalEvent: {} })"); await pg.wait_for_timeout(300)
        r = await pg.evaluate("({ vis: !document.getElementById('ask-gen').hidden, t: document.querySelector('.gq-nogps').textContent, s: Gen.ans.start })")
        check('5.5 «Старт — точка на карте»: the questions hide, a tap on the map, they come back with the start chosen', hid and r['vis'] and 'выбранная точка' in r['t'] and abs(r['s'][0] - 32.12) < 1e-6, r)
        await pg.evaluate("document.getElementById('ask-gen').hidden = true; genRun(Object.assign(Gen.ans, { type: 'loop', km: 10, terrain: 'road', climb: 'any' }))"); await pg.wait_for_timeout(600)
        check('5.6 the routes are built from that point', await pg.evaluate("!!Gen.me && Math.abs(Gen.me[0] - 32.12) < 1e-6 && Math.abs(Gen.me[1] - 34.9) < 1e-6"))
        await pg.evaluate("Gen.seq++"); await geo_allow(ctx, pg); await pg.evaluate("geoRetry()"); await pg.wait_for_function("!!GPS.fix", timeout=8000)
        # 5.7 «Трассы рядом» with no GPS: a result for another part of the map is not shown again
        r = await pg.evaluate("""(() => { let n = 0; const ln = loadNear; window.loadNear = () => { n++; }; const g = GPS.fix; GPS.fix = null;
          Object.assign(Near, { items: [{ kind: 'mine', d: 1 }], r: nearR(), at: Date.now(), from: [32.09, 34.88], fromMap: true });
          map.setView([32.09, 34.88], 13, { animate: false }); nearAuto(); const a = n;
          map.setView([32.4, 34.95], 13, { animate: false }); nearAuto(); const b = n;
          GPS.fix = g; window.loadNear = ln; return [a, b]; })()""")
        check('5.7 «Трассы рядом», no GPS: same place → the result shown again; the map moved 35 km → searched again', r == [0, 1], r)
        # 5.8 loading the trails of the visible area: why it takes long, «Отменить»
        await pg.evaluate("window.__ov = overpass; overpass = () => new Promise(() => {}); map.setZoom(13, { animate: false }); showTab('routes')"); await pg.wait_for_timeout(200)
        await pg.evaluate("document.getElementById('tr-load').click()"); await pg.wait_for_timeout(200)
        r = await pg.evaluate("({ st: document.getElementById('tr-status').textContent, can: !document.getElementById('tr-cancel').hidden, dis: document.getElementById('tr-load').disabled })")
        await pg.evaluate("document.getElementById('tr-cancel').click()"); await pg.wait_for_timeout(200)
        r2 = await pg.evaluate("({ st: document.getElementById('tr-status').textContent, can: !document.getElementById('tr-cancel').hidden, dis: document.getElementById('tr-load').disabled })")
        await pg.evaluate("overpass = window.__ov")
        check('5.8 loading trails: says it can take up to a minute, «Отменить» → cancelled, «Загрузить» works again', 'до минуты' in r['st'] and r['can'] and r['dis'] and r2['st'] == 'Отменено' and not r2['can'] and not r2['dis'], [r, r2])
        # 5.9 the offline download follows the map shown until a layer is picked there
        r = await pg.evaluate("""(() => { setBase('ihm_mtb_he'); const a = document.getElementById('dl-layer').value; setBase('ihm_mtb_en'); const b = document.getElementById('dl-layer').value;
          const s = document.getElementById('dl-layer'); s.value = 'ihm_mtb_he'; s.onchange(); setBase('ihm_mtb_en'); const c = s.value; S.dl.pick = false; saveS(); return [a, b, c]; })()""")
        check('5.9 the offline download offers the map shown (Hebrew → English); a layer picked there stays', r == ['ihm_mtb_he', 'ihm_mtb_en', 'ihm_mtb_he'], r)
        # 5.10 the map keys note tells the truth (the keys go to the account when signed in, not into the backup file)
        t = await pg.evaluate("[...document.querySelectorAll('#sheet-profile p.note')].map(p => p.textContent).filter(t => /Ключ/.test(t)).join(' | ')")
        check('5.10 the map keys: no «только на этом телефоне», the account and the backup file told', 'только на этом телефоне' not in t and 'в аккаунт' in t and 'резервной копии' in t, t[:200])
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, words in (('en', ('Compass diagnostics', 'No access to location', 'Recording not started', 'Auto')), ('he', ('אבחון מצפן', 'אין גישה למיקום', 'ההקלטה לא התחילה', 'אוטומטי'))):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            await geo_deny(ctx, pg); await pg.evaluate(FRESH)
            await pg.evaluate("window.__lastToasts = ''; document.getElementById('c-play').click()"); await pg.wait_for_timeout(1200)
            t = await pg.evaluate("window.__lastToasts || ''")
            await pg.evaluate("geoHelp(false); document.getElementById('t-sos').click()"); await pg.wait_for_timeout(800)
            ll = await pg.evaluate("document.getElementById('sos-ll').textContent")
            sm = await pg.evaluate("document.querySelector('details.diag summary').textContent")
            check(f'{lang}: translated', sm == words[0] and words[1] in ll and words[2] in t, [sm, ll, t[-80:]])
            au = await pg.evaluate("[document.querySelector('#s-extnav [data-n=auto]').textContent, document.querySelector('#pl-engine [data-e=auto]').textContent]")
            check(f'{lang}: the automatic choice reads «{words[3]}», not «car»', au == [words[3], words[3]], au)
            check(f'{lang}: no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
        # ---- 6. wide screen (audit 1): the search over the map only, the legend tab whole, the legend with ×
        G = """(() => { const R = s => { const e = document.querySelector(s); if (!e || getComputedStyle(e).display === 'none' || e.hidden) return null; const r = e.getBoundingClientRect(); return r.width ? { l: r.left, r: r.right, t: r.top, b: r.bottom } : null; };
          const sh = [...document.querySelectorAll('.sheet')].find(s => !s.hidden); return { gs: R('#gsearch'), res: R('#gs-res'), hud: R('#hud'), leg: R('#legend-tab'), x: R('#legend .lg-x'), sh: sh ? R('#' + sh.id) : null }; })()"""
        NOM = lambda u: [{'lat': str(32.09 + i * 0.01), 'lon': str(34.88), 'display_name': f'Бен Шемен {i}', 'name': f'Бен Шемен {i}', 'type': 'village', 'class': 'place', 'address': {}} for i in range(5)]
        for vp in ((1280, 800), (1024, 768), (844, 390)):
            m = Mocks(); m.nominatim = NOM
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vp)
            await pg.evaluate("delete S.gsearch; saveS(); applyTheme(); setBase('ihm_mtb_he'); updateLegend()"); await pg.wait_for_timeout(600)
            await pg.fill('#gs-q', 'Бен Шемен'); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(1200)
            g = await pg.evaluate(G)
            check(f'6.1 [{vp[0]}px] the search bar, its «+» and its results end before the instruments', g['gs'] and g['res'] and g['gs']['r'] <= g['hud']['l'] - 4 and g['res']['r'] <= g['hud']['l'] - 4, g)
            check(f'6.2 [{vp[0]}px] the legend tab is whole on the screen', g['leg'] and g['leg']['l'] >= 4, g['leg'])
            await pg.evaluate("document.getElementById('gs-res').hidden = true; document.getElementById('legend-tab').click()"); await pg.wait_for_timeout(300)
            g = await pg.evaluate(G); await pg.evaluate("document.querySelector('#legend .lg-x').click()"); await pg.wait_for_timeout(300)
            check(f'6.3 [{vp[0]}px] the legend has × and it closes it', g['x'] and await pg.evaluate("document.getElementById('legend').hidden"), g['x'])
            for t in ('routes', 'profile', 'layers'):
                await pg.evaluate(f"showTab('{t}')"); await pg.wait_for_timeout(300)
                g = await pg.evaluate(G)
                ok = (g['gs'] is None or (g['gs']['l'] >= g['sh']['r'] + 4 and g['gs']['r'] <= g['hud']['l'] - 4 and g['gs']['r'] - g['gs']['l'] >= 280)) and g['leg'] is None
                check(f'6.4 [{vp[0]}px] «{t}» open: the search beside the panel (or hidden when no room), never under it; the legend tab hidden', ok, g)
            check(f'[{vp[0]}px] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
