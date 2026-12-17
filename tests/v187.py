# v187: a simpler app — Russian only (no English / Hebrew interface, ?lang=en and an English phone stay Russian);
# no «Зарегистрироваться» button (sign-in and «Забыли пароль?» stay); two looks in Settings — «Тёмный» and «Как Google Maps»
# (a saved «Яркое солнце» / «По солнцу» opens as «Тёмный», Google is its light day look); ride types to pick — Вело, Ходьба,
# Авто (a saved «Бег» / «Поход» records as «Ходьба»; old rides with those types still open and keep their type).
# Run: python3 tests/v187.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

LOOK = "({b: [...document.body.classList].filter(c => ['md','mdk','mdn','mdc','sun'].includes(c)).sort().join(' '), on: [...document.querySelectorAll('#s-theme button.on')].map(x => x.dataset.t)})"

async def main():
    url = serve(9187)
    async with async_playwright() as p:
        # ---- English phone, ?lang=en, old settings: «Яркое солнце» + «Бег»
        st = [['velo:settings', json.dumps({'theme': 'sun', 'act': 'run', 'mdVariant': 'contrast', 'preRide': False, 'gsearch': False})]]
        b, ctx, pg, log = await open_app(p, url + '?lang=en', Mocks(), storage=st, locale='en-US')
        s = await pg.evaluate("({lang: document.documentElement.lang, dir: document.documentElement.dir, L: LANG, tr: tr('Настройки'), tabs: document.querySelector('.tabs') ? document.querySelector('.tabs').innerText : ''})")
        check('1. English phone and ?lang=en: the app stays Russian, no right-to-left', s['lang'] == 'ru' and s['dir'] != 'rtl' and s['L'] == 'ru' and s['tr'] == 'Настройки' and 'История' in s['tabs'], s)
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(300)
        s = await pg.evaluate("({reg: !!document.getElementById('ac-reg'), login: !!document.getElementById('ac-login'), forgot: !!document.getElementById('ac-forgot'), txt: document.getElementById('ac-in').innerText})")
        check('2. no «Зарегистрироваться»; «Войти» and «Забыли пароль?» stay', not s['reg'] and s['login'] and s['forgot'] and 'Зарегистр' not in s['txt'] and 'зарегистр' not in s['txt'], s)
        s = await pg.evaluate("[...document.querySelectorAll('#s-theme button')].map(x => x.dataset.t + ':' + x.textContent.trim())")
        check('3. looks: «Тёмный» and «Как Google Maps» (v206: + «Зелёный»); no Google variants row', [x.split(':')[0] for x in s] == ['dark', 'md', 'green'] and not await pg.evaluate("!!document.getElementById('s-mdv')"), s)
        s = await pg.evaluate(LOOK)
        check('4. a saved «Яркое солнце» opens as «Тёмный» (dark Google-like layout)', s == {'b': 'md mdk mdn', 'on': ['dark']}, s)
        s = await pg.evaluate("[...document.querySelectorAll('#s-act button')].map(x => x.dataset.a)")
        a = await pg.evaluate("({act: S.act, mode: curMode(), on: [...document.querySelectorAll('#s-act button.on')].map(x => x.dataset.a)})")
        check('5. ride types: Вело, Ходьба, Авто; a saved «Бег» records as «Ходьба»', s == ['bike', 'walk', 'car'] and a['act'] == 'walk' and a['on'] == ['walk'], f'{s} · {a}')
        # Google look: light, search bar option visible, no contrast / night
        await pg.click('#s-theme [data-t="md"]'); await pg.wait_for_timeout(300)
        s = await pg.evaluate(LOOK); gs = await pg.is_visible('#s-gs-wrap')
        check('6. «Как Google Maps» — its light day look; «Строка поиска сверху» still there', s == {'b': 'md sun', 'on': ['md']} and gs and await pg.evaluate("JSON.parse(localStorage.getItem('velo:settings')).theme") == 'md', f'{s} · {gs}')
        await pg.click('#s-theme [data-t="dark"]'); await pg.wait_for_timeout(300)
        check('7. back to «Тёмный»', await pg.evaluate(LOOK) == {'b': 'md mdk mdn', 'on': ['dark']}, await pg.evaluate(LOOK))
        # the look survives the minute timer
        await pg.evaluate("applyTheme()"); check('8. the minute re-check keeps the look', await pg.evaluate(LOOK) == {'b': 'md mdk mdn', 'on': ['dark']})
        # old rides: «Бег» keeps its type and icon; the type row offers Вело / Ходьба / Авто + its own
        await pg.evaluate("""(async () => {
          await DB.put('rides', { id: 'oldRun', name: 'Старый бег', start: 1.7e12, end: 1.7e12 + 1800e3, type: 'run', dist: 5000, movingMs: 1.5e6, track: [[32.09,34.88,40,1.7e12],[32.1,34.89,50,1.7e12+1.5e6]] });
          await DB.put('rides', { id: 'newBike', name: 'Вело', start: 1.71e12, end: 1.71e12 + 3600e3, type: 'bike', dist: 20000, movingMs: 3e6, track: [[32.09,34.88,40,1.71e12],[32.12,34.9,60,1.71e12+3e6]] });
        })()""")
        await pg.evaluate("showTab('history')"); await pg.wait_for_timeout(600)
        h = await pg.evaluate("document.getElementById('h-types') ? document.getElementById('h-types').innerText : ''")
        await pg.evaluate("openRide('oldRun')"); await pg.wait_for_timeout(600)
        t = await pg.evaluate("[...document.querySelectorAll('#rd-type button')].map(x => x.dataset.t + (x.classList.contains('on') ? '*' : ''))")
        check('9. an old «Бег» ride opens with its type; types offered: Вело, Ходьба, Авто and its own', t == ['bike', 'run*', 'walk', 'car'] and 'Бег' in h, f'{t} · {h!r}')
        await pg.evaluate("openRide('newBike')"); await pg.wait_for_timeout(600)
        t = await pg.evaluate("[...document.querySelectorAll('#rd-type button')].map(x => x.dataset.t + (x.classList.contains('on') ? '*' : ''))")
        check('10. a bike ride: only Вело, Ходьба, Авто', t == ['bike*', 'walk', 'car'], t)
        check('11. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- a saved «По солнцу» + «Поход» → «Тёмный» + «Ходьба»; Google look with an old «Ночь» variant → light day
        st = [['velo:settings', json.dumps({'theme': 'auto', 'act': 'hike', 'preRide': False, 'gsearch': False})]]
        b, ctx, pg, log = await open_app(p, url, Mocks(), storage=st, locale='he-IL')
        s = await pg.evaluate(LOOK); a = await pg.evaluate("({act: S.act, lang: document.documentElement.lang, dir: document.documentElement.dir})")
        check('12. «По солнцу» → «Тёмный», «Поход» → «Ходьба», a Hebrew phone stays Russian', s == {'b': 'md mdk mdn', 'on': ['dark']} and a == {'act': 'walk', 'lang': 'ru', 'dir': ''}, f'{s} · {a}')
        check('13. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        st = [['velo:settings', json.dumps({'theme': 'md', 'mdVariant': 'night', 'preRide': False, 'gsearch': False})]]
        b, ctx, pg, log = await open_app(p, url, Mocks(), storage=st)
        s = await pg.evaluate(LOOK)
        check('14. «Как Google Maps» saved with «Ночь» opens in its light day look', s == {'b': 'md sun', 'on': ['md']}, s)
        check('15. no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)

asyncio.run(main())
