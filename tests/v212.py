# v212: «Очистить» in Настройки → «О приложении» → «Перезапуски»: the restart list is emptied (the stored log removed),
# the error journal next to it stays; the next restart is recorded again. Old and new view.
# Run: python3 tests/v212.py
import asyncio, sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
NOW = int(time.time() * 1000)
LOG = [{'t': NOW - 3600e3, 'why': 'bg', 'ctx': 'карта', 'gap': 600000, 'err': '', 'from': '211', 'build': '211'},
       {'t': NOW - 7200e3, 'why': 'update', 'ctx': 'карта', 'gap': 1000, 'err': '', 'from': '210', 'build': '211'}]

async def main():
    url = serve(8858); m = Mocks()
    async with async_playwright() as p:
        for name, st in [('old view', []), ('new view', [['velo:ui2force', 'true']])]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st)
            await pg.evaluate("localStorage.setItem('velo:restarts', " + json.dumps(json.dumps(LOG)) + ")")   # here, not as the start-up storage (that one would put it back on reload)
            if name == 'old view': check('0.1 build 212', await pg.evaluate("+APP_BUILD >= 212"))
            await pg.evaluate("showTab('profile'); const g = document.querySelector('details.grp[data-g=\"about\"]'); g.open = true; renderLife()"); await pg.wait_for_timeout(400)
            n0 = await pg.evaluate("document.querySelectorAll('#life-list p').length")
            check(f'[{name}] 1.1 the restart list shows the stored restarts', n0 >= 2, n0)
            await pg.evaluate("ErrLog.add('тест', new Error('проверочная ошибка')); renderErrLog()")
            e0 = await pg.evaluate("ErrLog.list().length")
            btn = await pg.evaluate("(() => { const b = document.getElementById('life-clear'); const r = b.getBoundingClientRect(); return { txt: b.textContent, vis: r.width > 0 && r.height > 0, near: b.parentElement.contains(document.getElementById('life-copy')) }; })()")
            check(f'[{name}] 1.2 «Очистить» is next to «Скопировать журнал»', btn['txt'] == 'Очистить' and btn['vis'] and btn['near'], btn)
            await pg.evaluate("document.getElementById('life-clear').scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(200)
            await pg.click('#life-clear'); await pg.wait_for_timeout(300)
            r = await pg.evaluate("({ ls: localStorage.getItem('velo:restarts'), list: Life.list().length, txt: document.getElementById('life-list').textContent, toasts: window.__lastToasts, err: ErrLog.list().length, life: !!localStorage.getItem('velo:life') })")
            check(f'[{name}] 1.3 tapped: the list is empty and says so', r['list'] == 0 and r['ls'] is None and 'Перезапусков пока не было' in r['txt'], r)
            check(f'[{name}] 1.4 … «Список перезапусков очищен» is shown', 'Список перезапусков очищен' in r['toasts'], r['toasts'][-120:])
            check(f'[{name}] 1.5 … the error journal and the heartbeat stay', r['err'] == e0 and e0 >= 1 and r['life'], r)
            await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(800)
            n1 = await pg.evaluate("Life.list().length")
            check(f'[{name}] 1.6 the next restart is recorded again (one entry, not the old ones)', n1 == 1, await pg.evaluate("Life.list()"))
            check(f'[{name}] 1.7 no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
