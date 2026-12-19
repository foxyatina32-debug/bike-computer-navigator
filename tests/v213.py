# v213: audit 3, only what was needed — the loop sign is a drawn icon (⟳ is missing from some phone fonts), ✨ and the
# active 🌙 stand out on yellow, a picture that is not made yet takes no room, SOS names 102, the search hint has no
# Hebrew word, the proxy address field has its own line. «Старт отсюда» in the long-press card. Old and new view.
# Run: python3 tests/v213.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

async def main():
    url = serve(8859); m = Mocks()
    async with async_playwright() as p:
        for name, st in [('old view', []), ('new view', [['velo:ui2force', 'true']])]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st)
            if name == 'old view': check('0.1 build 213', await pg.evaluate("+APP_BUILD >= 213"))
            r = await pg.evaluate("""(() => {
              const html = document.documentElement.innerHTML;
              const lp = [...document.querySelectorAll('.lp')];
              const t = document.getElementById('t-ret'); t.hidden = false; t.style.display = 'flex';
              const s = t.querySelector('.lp'), cs = getComputedStyle(s), rc = s.getBoundingClientRect();
              t.style.display = ''; 
              return { glyph: document.body.innerText.includes('\\u27f3') || [...document.querySelectorAll('button,b,i,span')].some(e => e.textContent.includes('\\u27f3')),
                       n: lp.length, w: rc.width, h: rc.height, mask: (cs.webkitMaskImage || cs.maskImage || '').startsWith('url('), aria: s.getAttribute('aria-hidden') };
            })()""")
            check(f'[{name}] 1.1 no ⟳ character anywhere on the buttons', not r['glyph'], r)
            check(f'[{name}] 1.2 the loop icon is drawn (mask), has a size and is hidden from screen readers', r['n'] >= 5 and r['w'] > 5 and r['h'] > 5 and r['mask'] and r['aria'] == 'true', r)
            f = await pg.evaluate("""(() => { const g = document.querySelector('#gen-open > b'); const on = document.querySelector('#s-theme button[data-t="dark"]');
              document.querySelectorAll('#s-theme button').forEach(x => x.classList.toggle('on', x === on));
              return { gen: getComputedStyle(g).filter, dark: getComputedStyle(on.querySelector('.em')).filter, txt: on.textContent.trim() }; })()""")
            check(f'[{name}] 2.1 ✨ on «Куда поедем?» has a dark outline', 'drop-shadow' in f['gen'], f)
            check(f'[{name}] 2.2 the active 🌙 has a dark outline, the label is unchanged', 'drop-shadow' in f['dark'] and f['txt'] == '🌙 Тёмный как Google Maps', f)
            im = await pg.evaluate("['rs2-img', 'sh-img'].map(id => { const e = document.getElementById(id); e.removeAttribute('src'); return getComputedStyle(e).display; })")
            check(f'[{name}] 3.1 a picture without a source takes no room (no empty image frame)', im == ['none', 'none'], im)
            sos = await pg.evaluate("document.querySelector('#ask-sos .note[style*=\"margin:8px\"]').textContent")
            check(f'[{name}] 4.1 SOS names 101, 100 and 102 — пожарные', all(x in sos for x in ['101 — скорая', '100 — полиция', '102 — пожарные']), sos)
            ph = await pg.evaluate("document.getElementById('geo-q').placeholder")
            check(f'[{name}] 5.1 search hint: «Куда? Адрес, место, посёлок…», no Hebrew', ph == 'Куда? Адрес, место, посёлок…' and not any('\u0590' <= c <= '\u05ff' for c in ph), ph)
            wk = await pg.evaluate("""(() => { showTab('profile'); document.querySelectorAll('details.grp').forEach(g => g.open = true);
              const i = document.getElementById('wk-url'), s = document.getElementById('wk-save'); i.scrollIntoView({ block: 'center' });
              const a = i.getBoundingClientRect(), c = s.getBoundingClientRect(), p = i.parentElement.getBoundingClientRect();
              return { below: c.top >= a.bottom - 1, full: a.width >= p.width - 40, w: a.width, pw: p.width }; })()""")
            check(f'[{name}] 6.1 the proxy address has its own full-width line, «Сохранить» under it', wk['below'] and wk['full'], wk)
            # 8. «Старт отсюда» from a long press
            await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(200)
            await pg.evaluate("placePopup([32.1, 34.89])"); await pg.wait_for_timeout(300)
            bt = await pg.evaluate("(() => { const b = document.querySelector('.leaflet-popup [data-pp=\"start\"]'); return b ? b.textContent.trim() : null; })()")
            check(f'[{name}] 8.1 the long-press card has «📍 Старт отсюда»', bt == '📍 Старт отсюда', bt)
            await pg.evaluate("map.closePopup()")
            ONE = [[32.09, 34.88 + i * 0.0005, 50] for i in range(41)]            # one way, west → east, ~1.9 km
            ST = "(() => { const c = Nav.route.coords, h = (a, b) => Math.round(hav(a, b)); return { n: c.length, s: [c[0][0], c[0][1]], e: [c[c.length-1][0], c[c.length-1][1]], tot: Math.round(Nav.route.total), w: (Nav.wpts || []).length, name: Nav.route.name }; })()"
            async def press_start(ll):
                await pg.evaluate(f"placePopup({json.dumps(ll)})"); await pg.wait_for_timeout(250)
                await pg.evaluate("document.querySelector('.leaflet-popup [data-pp=\"start\"]').click()"); await pg.wait_for_timeout(1500)
            d = lambda a, b: ((a[0] - b[0]) * 110540) ** 2 + ((a[1] - b[1]) * 94300) ** 2
            await pg.evaluate(f"Nav.set({{ name: 'Т', coords: {json.dumps(ONE)}, noAsk: true, wpts: [{{ ll: [32.09, 34.885], name: 'до' }}, {{ ll: [32.09, 34.895], name: 'после' }}] }})"); await pg.wait_for_timeout(300)
            t0 = await pg.evaluate("Math.round(Nav.route.total)")
            await press_start([32.09, 34.89])
            a = await pg.evaluate(ST)
            check(f'[{name}] 8.2 on the line of a one-way route: it starts here, the same finish, about half as long', d(a['s'], [32.09, 34.89]) < 25 and d(a['e'], [32.09, 34.90]) < 25 and abs(a['tot'] - t0 / 2) < 40, (t0, a))
            check(f'[{name}] 8.3 … the stop passed over is dropped, the one ahead stays; the name says «новый старт»', a['w'] == 1 and a['name'] == 'Т · новый старт', a)
            await pg.evaluate(f"Nav.set({{ name: 'Т', coords: {json.dumps(ONE)}, noAsk: true }})"); await pg.wait_for_timeout(300)
            await press_start([32.095, 34.89])
            a = await pg.evaluate(ST)
            check(f'[{name}] 8.4 away from the line: a way to the route is laid first, then on to the same finish', d(a['s'], [32.095, 34.89]) < 25 and d(a['e'], [32.09, 34.90]) < 25 and abs(a['tot'] - (553 + t0 / 2)) < 60, a)
            LOOP = [[32.09, 34.88 + i * 0.001, 50] for i in range(11)] + [[32.09 + i * 0.001, 34.89, 50] for i in range(1, 11)] + [[32.1, 34.89 - i * 0.001, 50] for i in range(1, 11)] + [[32.1 - i * 0.001, 34.88, 50] for i in range(1, 11)]
            await pg.evaluate(f"Nav.set({{ name: 'К', coords: {json.dumps(LOOP)}, noAsk: true }})"); await pg.wait_for_timeout(300)
            t1 = await pg.evaluate("Math.round(Nav.route.total)")
            await press_start([32.1, 34.885])
            a = await pg.evaluate(ST)
            check(f'[{name}] 8.5 a loop is turned round: start and finish here, the same length', d(a['s'], [32.1, 34.885]) < 25 and d(a['e'], [32.1, 34.885]) < 25 and abs(a['tot'] - t1) < 15, (t1, a))
            await pg.evaluate("window.__lastToasts = ''")
            await press_start([32.1, 34.885])
            b2 = await pg.evaluate(ST); tt = await pg.evaluate("window.__lastToasts")
            check(f'[{name}] 8.6 the same point again: «Это и так старт маршрута», nothing changed', 'Это и так старт маршрута' in tt and b2 == a, tt[-100:])
            # without a route: the planner gets this start; «Маршрут сюда» then goes from it
            await pg.evaluate("Nav.stop(); showTab('rec')"); await pg.wait_for_timeout(300)
            await press_start([32.08, 34.87])
            pl = await pg.evaluate("({ gps: document.getElementById('pl-fromgps').checked, tap: document.getElementById('pl-tap').checked, wps: Plan.wps.map(w => w.ll), open: !document.getElementById('sheet-routes').hidden && !document.getElementById('r-plan').hidden })")
            check(f'[{name}] 8.7 no route: the planner opens with this start instead of «my location»', not pl['gps'] and pl['open'] and len(pl['wps']) == 1 and d(pl['wps'][0], [32.08, 34.87]) < 1 and pl['tap'], pl)
            await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(200)
            await pg.evaluate("placePopup([32.08, 34.9])"); await pg.wait_for_timeout(250)
            await pg.evaluate("document.querySelector('.leaflet-popup [data-pp=\"here\"]').click()"); await pg.wait_for_timeout(2500)
            c = await pg.evaluate("Plan.cand ? { s: Plan.cand.coords[0], e: Plan.cand.coords[Plan.cand.coords.length - 1], n: Plan.wps.length } : null")
            check(f'[{name}] 8.8 then «Маршрут сюда» builds the route from that start, not from me', c and c['n'] == 2 and d(c['s'], [32.08, 34.87]) < 25 and d(c['e'], [32.08, 34.9]) < 25, c)
            await pg.evaluate("showTab('routes'); routeSeg('plan')"); await pg.wait_for_timeout(300)
            await press_start([32.085, 34.875]); await pg.wait_for_timeout(1500)
            c = await pg.evaluate("Plan.cand ? { s: Plan.cand.coords[0], n: Plan.wps.length } : null")
            check(f'[{name}] 8.9 with the planner open: the start is replaced and the route rebuilt', c and c['n'] == 2 and d(c['s'], [32.085, 34.875]) < 25, c)
            # 9. a ready route seen on its card (before «Поехали»): the card shows it from the new start, «Поехали» rides that
            await pg.evaluate("Nav.stop(); showTab('rec')"); await pg.wait_for_timeout(200)
            await pg.evaluate(f"window.__went = null; routeView({{ kind: 'mine', id: 'r1', name: 'Мой', line: {json.dumps(ONE)}, wpts: [] }}, null, it => {{ window.__went = 'own'; }})"); await pg.wait_for_timeout(500)
            await press_start([32.09, 34.89])
            pv = await pg.evaluate("({ open: !document.getElementById('nr-pv').hidden, t: document.getElementById('nr-pv-t').textContent, s: NPV.it && NPV.it.line[0], e: NPV.it && NPV.it.line[NPV.it.line.length - 1], km: document.getElementById('nr-pv-km').textContent, nav: !!Nav.route })")
            check(f'[{name}] 9.1 a route on its card: the card stays, the line starts here, the same finish, the length shown is new', pv['open'] and not pv['nav'] and d(pv['s'], [32.09, 34.89]) < 25 and d(pv['e'], [32.09, 34.90]) < 25 and pv['t'] == 'Мой · новый старт' and pv['km'] in ('0.94', '0.9', '0.95'), pv)
            await pg.evaluate("document.getElementById('nr-pv-go').click()"); await pg.wait_for_timeout(500)
            a = await pg.evaluate(ST)
            check(f'[{name}] 9.2 «Поехали» rides the moved line (not the saved one)', d(a['s'], [32.09, 34.89]) < 25 and abs(a['tot'] - t0 / 2) < 40 and await pg.evaluate("window.__went") is None, a)
            await pg.evaluate(f"Nav.stop(); routeView({{ kind: 'gen', name: 'Кольцо', line: {json.dumps(LOOP)}, loop: true }}, null, null)"); await pg.wait_for_timeout(500)
            await press_start([32.105, 34.885])
            pv = await pg.evaluate("({ s: NPV.it && NPV.it.line[0], e: NPV.it && NPV.it.line[NPV.it.line.length - 1], len: Math.round(cumDist(NPV.it.line).pop()) })")
            check(f'[{name}] 9.3 a loop on its card from a point beside it: to the loop, round it, back — start and finish here', d(pv['s'], [32.105, 34.885]) < 25 and d(pv['e'], [32.105, 34.885]) < 25 and abs(pv['len'] - (t1 + 2 * 553)) < 80, pv)
            await pg.evaluate("nearPvClose()")
            check(f'[{name}] 7.1 no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
