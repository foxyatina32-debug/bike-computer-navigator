# v204 (audit, the first three items): on iPhone the page can be zoomed with two fingers again (no user-scalable=no in the
# viewport); no text smaller than 12 px (stylesheet and what is really on the map, Routes, History and Settings screens,
# 390 / 375 / 320 px); the legend tab is 34 × 44 with a 44 × 44 tap area; buttons take a double tap as a tap
# (touch-action: manipulation); the labels under the ride numbers do not push the panel wider on a 320 px phone.
# The error journal: a failure the app survives (a loop that fails every second, an error nobody caught, a promise nobody
# waited for) is kept — the same one repeated is one line with a count — written to the phone, still there after a reload,
# listed in Настройки → О приложении → «Журнал ошибок», copied as text, cleared; it is not put in a backup file.
# A Firebase key restricted to the app's site answers «Requests from referer … are blocked» elsewhere: said plainly.
# Run: python3 tests/v204.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# every rule of the app's own stylesheet (media rules included) with a font size in px under 12
RULES = """(() => { const out = [];
  const walk = rules => { for (const r of rules) { if (r.cssRules) walk(r.cssRules);
    if (r.style) { const f = r.style.getPropertyValue('font-size') || '', m = /^([0-9.]+)px$/.exec(f.trim()); if (m && +m[1] < 12) out.push(r.selectorText + ' ' + f); } } };
  for (const sh of document.styleSheets) { if (sh.href) continue; try { walk(sh.cssRules); } catch (e) {} }
  return out; })()"""
# text that is really on the screen, with its computed size (third-party credits of the map libraries left out)
SHOWN = """(() => { const out = [];
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('.leaflet-control-attribution, .maplibregl-ctrl-attrib, script, style, noscript, template, svg')) continue;
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || +cs.opacity === 0) continue;
    let hid = false; for (let a = el; a; a = a.parentElement) { if (a.hidden || getComputedStyle(a).display === 'none') { hid = true; break; } } if (hid) continue;
    const fs = parseFloat(cs.fontSize); if (fs < 11.95) out.push((el.id ? '#' + el.id : el.tagName.toLowerCase() + '.' + [...el.classList].join('.')) + ' ' + fs + 'px «' + el.textContent.trim().slice(0, 20) + '»'); }
  return [...new Set(out)].slice(0, 12); })()"""
TAB = """(() => { const t = document.getElementById('legend-tab'); t.hidden = false; t.classList.remove('ovh');
  const r = t.getBoundingClientRect(), cs = getComputedStyle(t, '::before'), n = v => -parseFloat(v) || 0;
  return { w: Math.round(r.width), h: Math.round(r.height), hw: Math.round(r.width + n(cs.left) + n(cs.right)), hh: Math.round(r.height + n(cs.top) + n(cs.bottom)) }; })()"""

async def screens(pg, name):
    bad = {}
    for tab in ('rec', 'routes', 'history', 'profile'):
        await pg.evaluate(f"document.querySelector('.tabs button[data-tab=\"{tab}\"]').click()"); await pg.wait_for_timeout(500)
        if tab == 'profile':   # every group of Settings open
            await pg.evaluate("document.querySelectorAll('details.grp').forEach(d => d.open = true)"); await pg.wait_for_timeout(300)
        f = await pg.evaluate(SHOWN)
        if f: bad[tab] = f
    await pg.evaluate("document.querySelector('.tabs button[data-tab=\"rec\"]').click()"); await pg.wait_for_timeout(300)
    return bad

async def main():
    html = open(os.path.join(ROOT, 'dima', 'index.html'), encoding='utf-8').read()
    vp_tag = [l for l in html.split('\n') if 'name="viewport"' in l][0]
    check('1. the viewport lets the page be zoomed (no user-scalable=no, no maximum-scale)', 'user-scalable' not in vp_tag and 'maximum-scale' not in vp_tag, vp_tag.strip())
    rules = open(os.path.join(ROOT, 'firestore.rules'), encoding='utf-8').read()
    check('2. firestore.rules in the repository: each account only its own users/{uid}', "match /users/{uid}/{document=**}" in rules and 'request.auth.uid == uid' in rules and 'allow read, write: if false' in rules)
    url = serve(9204); m = Mocks()
    async with async_playwright() as p:
        for vp in ((390, 844), (375, 667)):
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=vp)
            r = await pg.evaluate(RULES)
            check(f'3. [{vp[0]}px] the stylesheet has no font size under 12 px', not r, r[:8])
            bad = await screens(pg, vp[0])
            check(f'4. [{vp[0]}px] no text on the map, Routes, History or Settings is smaller than 12 px', not bad, bad)
            t = await pg.evaluate(TAB)
            check(f'5. [{vp[0]}px] the legend tab is 34 × 44, its tap area at least 44 × 44', t['w'] >= 34 and t['h'] >= 44 and t['hw'] >= 44 and t['hh'] >= 44, t)
            ta = await pg.evaluate("[...document.querySelectorAll('.tabs button, .btn')].slice(0, 6).map(e => getComputedStyle(e).touchAction)")
            check(f'6. [{vp[0]}px] a double tap on a button is a tap, not a zoom (touch-action: manipulation)', ta and all(x == 'manipulation' for x in ta), ta)
            check(f'no JS errors ({vp[0]}px)', not log['errors'], log['errors'][:3])
            await b.close()

        # ---- the smallest phone: riding, the panel's labels do not push it wider
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), viewport=(320, 568))
        await pg.evaluate("Ride.start()"); await pg.wait_for_timeout(1500)
        ov = await pg.evaluate("(() => { const mi = document.getElementById('mini'); return { page: document.documentElement.scrollWidth - innerWidth, mini: mi && mi.offsetParent ? mi.scrollWidth - mi.clientWidth : 0, small: [...document.querySelectorAll('#mini .c span')].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 11.95).length }; })()")
        check('7. [320px] riding: the panel fits (no wider than the screen), no label under 12 px', ov['page'] <= 1 and ov['mini'] <= 1 and ov['small'] == 0, ov)
        await pg.evaluate("Ride.stop(false)")
        check('no JS errors (320px)', not log['errors'], log['errors'][:3])
        await b.close()

        # ---- the error journal
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        L = await pg.evaluate("ErrLog.list()")
        check('8. first start: the journal is empty, «Ошибок пока не было»', L == [] and 'Ошибок пока не было' in await pg.evaluate("document.getElementById('err-list').textContent"), L)
        # a loop the app keeps running though a step fails: once a second, one line with a count
        await pg.evaluate("window.__azTick = AZ.tick; AZ.tick = () => { throw new Error('сбой автопаузы (проверка)'); }; 0"); await pg.wait_for_timeout(3300)
        await pg.evaluate("AZ.tick = window.__azTick; 0")
        L = await pg.evaluate("ErrLog.list()")
        az = [e for e in L if e['w'] == 'автопауза']
        check('9. a failing step in a loop (autopause, every second): one line with a count, the app goes on', len(az) == 1 and az[0].get('n', 1) >= 2 and 'сбой автопаузы' in az[0]['m'] and az[0]['b'] == await pg.evaluate('APP_BUILD'), az)
        # an error nobody caught, a promise nobody waited for
        await pg.evaluate("setTimeout(() => { throw new Error('необработанная ошибка (проверка)'); }, 0); Promise.reject(new Error('отклонённый запрос (проверка)')); 0"); await pg.wait_for_timeout(600)
        L = await pg.evaluate("ErrLog.list()")
        check('10. an uncaught error and an unhandled rejection are in the journal', any(e['w'] == 'ошибка на странице' and 'необработанная ошибка' in e['m'] for e in L) and any(e['w'] == 'необработанный сбой' and 'отклонённый запрос' in e['m'] for e in L), L[:4])
        await pg.evaluate("errLog('сохранение поездки', new Error('хранилище переполнено (проверка)'))"); await pg.wait_for_timeout(2600)
        stored = await pg.evaluate("JSON.parse(localStorage.getItem('velo:errlog') || '[]')")
        check('11. the journal is written to the phone (within 2 s), at most 50 lines', len(stored) >= 4 and len(stored) <= 50, len(stored))
        many = await pg.evaluate("(() => { for (let i = 0; i < 80; i++) errLog('проверка ' + i, new Error('сбой ' + i)); return ErrLog.list().length; })()")
        check('12. a flood of different failures keeps only the last 50', many == 50, many)
        await pg.evaluate("ErrLog.clear(); errLog('GPS → автозапись', new Error('проверка после перезапуска')); ErrLog.flush()")
        await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(600)
        L = await pg.evaluate("ErrLog.list()")
        check('13. after a reload the journal is still there', any('проверка после перезапуска' in e['m'] for e in L), L[:2])
        await pg.evaluate("document.querySelectorAll('details.grp').forEach(d => d.open = true); renderErrLog()"); await pg.wait_for_timeout(200)
        ui = await pg.evaluate("({ h: document.getElementById('err-h').textContent, t: document.getElementById('err-list').textContent })")
        check('14. Настройки → О приложении: «Журнал ошибок (N)», each line says where and what', ui['h'].startswith('Журнал ошибок (') and 'GPS → автозапись: проверка после перезапуска' in ui['t'], ui)
        await pg.evaluate("window.__copied = null; navigator.clipboard.writeText = t => (window.__copied = t, Promise.resolve()); document.getElementById('err-copy').click()"); await pg.wait_for_timeout(300)
        cp = await pg.evaluate("window.__copied || ''")
        check('15. «Скопировать журнал ошибок»: the build, the phone and every line as text', cp.startswith('Велобанда, сборка ' + await pg.evaluate('APP_BUILD')) and 'проверка после перезапуска' in cp, cp[:160])
        await pg.evaluate("document.getElementById('err-clear').click()"); await pg.wait_for_timeout(300)
        ui = await pg.evaluate("({ n: ErrLog.list().length, s: localStorage.getItem('velo:errlog'), t: document.getElementById('err-list').textContent, h: document.getElementById('err-h').textContent })")
        check('16. «Очистить» empties the journal on the phone too', ui['n'] == 0 and ui['s'] == '[]' and 'Ошибок пока не было' in ui['t'] and ui['h'] == 'Журнал ошибок', ui)
        check('17. the journal is this phone\'s, not a setting: not in a backup file, not synced', await pg.evaluate("BK_SKIP.includes('errlog') && SYNC_SKIP.includes('errlog')"))
        msg = await pg.evaluate("Acct.err('Requests from referer https://example.org/ are blocked.')")
        check('18. a Firebase key restricted to the app\'s site: the sign-in says so plainly', 'Ключ Firebase не разрешён' in msg, msg)
        msg2 = await pg.evaluate("Acct.err('INVALID_PASSWORD')")
        check('18b. other sign-in errors as before', msg2 == 'Неверная почта или пароль', msg2)
        errs = [e for e in log['errors'] if '(проверка)' not in e]
        check('no JS errors (besides the deliberate ones)', not errs, errs[:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
