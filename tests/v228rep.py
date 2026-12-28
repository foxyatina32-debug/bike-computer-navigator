# v228 — reports about failures (Sentry): a failure of the app goes out once, with the place in the code and the build, and with nothing private in it;
# without the internet it waits; the switch in «О приложении» stops it; a copy of the app that is not the published site sends nothing.
# dima/sentry.js is built from the official package: npm i @sentry/browser@11.29.0 esbuild, a file that puts BrowserClient, defaultStackParser,
# makeFetchTransport, makeBrowserOfflineTransport and Scope into window.VeloSentry, then
# esbuild in.js --bundle --minify --format=iife --target=safari15 --define:__SENTRY_DEBUG__=false --define:__SENTRY_TRACING__=false
# Run: python3 tests/v228rep.py [send off crash]
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
READY = 'window.__appReady === true'
async def opened(p, port, on=True):
    b, ctx, pg, log = await open_app(p, serve(port), Mocks()); got = {'raw': [], 'fail': False}
    async def take(route):
        if got['fail']: return await route.abort('failed')
        got['raw'].append((route.request.url, route.request.post_data or '')); await route.fulfill(json={'id': 'x'}, headers={'Access-Control-Allow-Origin': '*'})
    await ctx.route('**://*.ingest.de.sentry.io/**', take)
    if on: await ctx.add_init_script('window.__repTest = true')
    await pg.reload(); await pg.wait_for_function(READY); await pg.wait_for_function('!!GPS.fix'); return b, ctx, pg, log, got
def events(got): return [json.loads(x) for _, d in got['raw'] for x in d.split('\n') if x.startswith('{') and '"event_id"' in x and ('"exception"' in x or '"message"' in x)]
async def until(pg, f, s=12):
    for _ in range(s * 4):
        if f(): return True
        await pg.wait_for_timeout(250)
    return f()

async def send(p):
    b, ctx, pg, log, got = await opened(p, 9821); await pg.wait_for_timeout(4000); check('1 nothing is wrong: nothing is sent, the library is not even loaded', not got['raw'] and not await pg.evaluate('!!window.VeloSentry'), got['raw'][:1])
    await pg.evaluate("""() => { const bad = m => { try { null.x; } catch (e) { e.message = m; errLog('проверка', e); } };
      bad('не нашёл место «Герцль 12, Модиин» у 32.0912345, 34.8812345'); bad('answer "{\\"home\\":[32.1,34.8]}" of https://example.org/a/b?key=AIzaSyA1234567890abcdefghijklmnopqrstu for rider@example.com id 1234567890');
      bad('точка 32.1, 34.8 вне карты, искали «Герцль «дом» 12» и «Модиин»'); for (let i = 0; i < 5; i++) bad('одно и то же'); const n = new Error('нет связи с сервером'); n.code = 'NETWORK'; errLog('карта', n); try { hav(null, null); } catch (x) { errLog('в коде приложения', x); } }""")
    await until(pg, lambda: len(events(got)) >= 5); await pg.wait_for_timeout(1000); E = events(got); raw = json.dumps(got['raw'], ensure_ascii=False)
    check('2 each failure goes out once, a missing connection is not one', len(E) == 5, [e.get('exception') or e.get('message') for e in E])
    leak = [w for w in ('Герцль', 'Модиин', '32.', '34.8', 'дом', 'AIza', 'rider@', 'example.org/a', '1234567890"', 'home') if w in raw]; check('3 no place, position, address, mail or key in it', E and not leak, (leak, raw[:600]))
    own = [x for x in E if x.get('tags', {}).get('where') == 'в коде приложения']; e = own[0] if own else {}; fr = ((e.get('exception') or {}).get('values') or [{}])[0].get('stacktrace', {}).get('frames') or []; check('4 the build, what the app was doing and the place in the code are there', e.get('release', '').startswith('velobanda@') and e.get('tags', {}).get('was') and any(f.get('function') == 'hav' and f.get('lineno') and f.get('filename', '').endswith('/__main.js') for f in fr), e)
    check('5 no other fields (page address, breadcrumbs, contexts)', all(set(x) <= {'event_id', 'timestamp', 'level', 'platform', 'release', 'environment', 'fingerprint', 'sdk', 'message', 'tags', 'exception', 'user', 'contexts'} for x in E), [sorted(x) for x in E])
    check('5b only the versions of the system and the browser; the region is not left for Sentry to work out', all(x['user'] == {'geo': {'region': 'не передаётся'}} and x['contexts'] == {'os': {'name': 'iOS', 'version': '18.5'}, 'browser': {'name': 'Safari', 'version': '18.5'}} for x in E), [(x['user'], x['contexts']) for x in E][:1])
    check('6 Sentry is asked not to keep the network address', all((x.get('sdk', {}).get('settings') or {}).get('infer_ip') == 'never' for x in E), [x.get('sdk') for x in E][:1])
    # no internet: it waits on the phone and goes out at the next start
    got['raw'].clear(); got['fail'] = True; await pg.evaluate("errLog('без сети', new Error('ждёт'))"); await pg.wait_for_timeout(1500); await pg.reload(); await pg.wait_for_function(READY); got['fail'] = False
    await pg.evaluate("errLog('потом', new Error('второй'))"); await until(pg, lambda: any('без сети' in d for _, d in got['raw']), 20); check('7 a report made without the internet goes out later', any('без сети' in d for _, d in got['raw']), len(got['raw']))
    check('send: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def off(p):
    b, ctx, pg, log, got = await opened(p, 9822); r = await pg.evaluate("(() => { const c = document.getElementById('s-errSend'); const was = c.checked; c.checked = false; c.onchange({ target: c }); return [was, S.errSend, lsGet('settings', {}).errSend]; })()")
    await pg.evaluate("errLog('проверка', new Error('выключено'))"); await pg.wait_for_timeout(4500); check('8 the switch is on at first and stops the reports', r == [True, False, False] and not got['raw'], (r, got['raw'][:1]))
    await pg.reload(); await pg.wait_for_function(READY); await pg.evaluate("errLog('проверка', new Error('выключено 2'))"); await pg.wait_for_timeout(4500); check('9 … after a restart too', not got['raw'] and not await pg.evaluate("document.getElementById('s-errSend').checked"), got['raw'][:1]); await b.close()
    b, ctx, pg, log, got = await opened(p, 9823, on=False); await pg.evaluate("errLog('проверка', new Error('другой сайт'))"); await pg.wait_for_timeout(4500); check('10 a copy that is not the published site sends nothing', not got['raw'], got['raw'][:1]); await b.close()

async def crash(p):
    b, ctx, pg, log, got = await opened(p, 9824)
    await pg.evaluate("Life.put({ t: Date.now() - 9000, vis: 'visible', ctx: 'запись поездки · навигация', build: APP_BUILD, id: 'z' }, 'crash', APP_BUILD); Life.put({ t: Date.now() - 9000, id: 'y' }, 'bg', APP_BUILD); 0"); await until(pg, lambda: events(got)); await pg.wait_for_timeout(800); E = events(got)
    check('11 the app restarted by itself: one report with what it was doing; closed in the background: none', len(E) == 1 and 'перезапустилось' in E[0].get('message', '') and 'навигация' in E[0]['tags']['was'], E); check('crash: no JS errors', not log['errors'], log['errors'][:3]); await b.close()

PARTS = dict(send=send, off=off, crash=crash)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
