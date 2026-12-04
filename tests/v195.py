# v195: the restart log. Every start says what ended the previous run — an update, iPhone closing the app in the background,
# the page opened again, a fall-over while it was on screen, «Выключить» — with what was going on (a ride, navigation, 3D,
# the tab), how long it was in the background and the last error; the list is in Настройки → О приложении → Перезапуски,
# «Скопировать журнал» copies it as text. A fall-over on screen is said once at the start. Run: python3 tests/v195.py
import asyncio, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
# a run that ends without «pagehide» (the page falls over, iPhone kills it): the app's own pagehide listener is kept from running
NOHIDE = "for (const k of ['pagehide', 'visibilitychange']) addEventListener(k, e => e.stopImmediatePropagation(), true); Life.beat = Life.save = () => {}; 0"
async def main():
    url = serve(9195)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        async def restart(prep=None, hide=True):
            if prep: await pg.evaluate(prep)
            if not hide: await pg.evaluate(NOHIDE)
            await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(600)
            return await pg.evaluate("Life.list()")
        L = await pg.evaluate("Life.list()")
        check('0. first start: nothing in the log', L == [], L)
        # the heartbeat keeps what is going on
        await pg.evaluate("Ride.start(); Life.beat()")
        hb = await pg.evaluate("Life.get()")
        check('1. the heartbeat: screen on, «запись поездки», the build', hb['vis'] == 'visible' and 'запись поездки' in hb['ctx'] and hb['build'] == await pg.evaluate("APP_BUILD") and time.time() * 1000 - hb['t'] < 6000, hb)
        # 2. the page opened again (a reload: pagehide on screen)
        L = await restart()
        check('2. opened again: «Страница открыта заново», what was going on', L and L[0]['why'] == 'reload' and 'запись поездки' in L[0]['ctx'], L[:1])
        # 3. a fall-over on screen: no pagehide, the last heartbeat on screen; the last error kept
        await pg.evaluate("setTimeout(() => { throw new Error('проверочная ошибка'); }, 0); 0"); await pg.wait_for_timeout(300)
        L = await restart("Life.beat()", hide=False)
        check('3. fell over on screen: «Закрылось, когда было на экране», the last error', L and L[0]['why'] == 'crash' and 'проверочная ошибка' in L[0]['err'], L[:1])
        await pg.wait_for_timeout(4500)
        check('3b. said once at the start (a toast pointing to the log)', 'перезапустилось после сбоя' in await pg.evaluate("window.__lastToasts"))
        # 4. closed in the background: the last heartbeat hidden, 10 min before
        L = await restart("Life.save({ vis: 'hidden', t: Date.now() - 600000, closed: false })", hide=False)
        check('4. iPhone closed it in the background: «в фоне ~10 мин»', L and L[0]['why'] == 'bg' and 'в фоне ~10 мин' in await pg.evaluate("Life.line(Life.list()[0])"), [L[:1], await pg.evaluate("Life.line(Life.list()[0])")])
        # 5. the app's own update
        L = await restart("Life.plan('update')")
        check('5. an update: «Обновление до новой сборки»', L and L[0]['why'] == 'update', L[:1])
        # 5b. a new build found at the start without the plan (the service worker): an update too, «194 → 195»
        L = await restart("Life.save({ build: '100' })", hide=False)
        line = await pg.evaluate("Life.line(Life.list()[0])")
        check('5b. the build changed: an update, «100 → …»', L and L[0]['why'] == 'update' and '(100 →' in line, line)
        # 6. «Выключить»
        L = await restart("Life.plan('off')")
        check('6. «Выключить»: said so', L and L[0]['why'] == 'off', L[:1])
        # 7. the list in Settings
        await pg.evaluate("showTab('profile'); const g = document.querySelector('details.grp[data-g=\"about\"]'); g.open = true; renderLife()"); await pg.wait_for_timeout(400)
        txt = await pg.evaluate("document.getElementById('life-list').innerText")
        check('7. Настройки → О приложении → Перезапуски: newest first, every case', txt.find('Выключено') < txt.find('Обновление') < txt.find('в фоне') and 'Закрылось, когда было на экране' in txt and 'Страница открыта заново' in txt, txt[:300])
        await pg.evaluate("window.__copied = null; navigator.clipboard.writeText = t => { window.__copied = t; return Promise.resolve(); }; 0")
        await pg.click('#life-copy'); await pg.wait_for_timeout(300)
        cp = await pg.evaluate("window.__copied")
        check('8. «Скопировать журнал»: the build, the phone and every line', cp and 'сборка' in cp and 'Mozilla' in cp and cp.count('\n') >= 6, (cp or '')[:200])
        check('9. kept to 30', await pg.evaluate("for (let i = 0; i < 40; i++) Life.plan('update'), Life.prev = Life.get(), Life.record(APP_BUILD); Life.list().length") == 30)
        check('10. the log belongs to this phone: not in a backup, not synced to the account (the heartbeat would restart the other phone)', await pg.evaluate("BK_SKIP.includes('life') && BK_SKIP.includes('restarts')"))
        check('no JS errors (but the test\'s own)', not [e for e in log['errors'] if 'проверочная' not in e], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
