# Error reports to Sentry («Отправлять ошибки разработчику»): nothing leaves the phone until the rider turns it on; what is sent
# has no coordinates, links, e-mails, names in quotes or IP inference; the same failure goes once; without a network it waits;
# a refusal stops the sending; turned off — nothing more is sent; the consent does not get into a backup file or the account.
# Run: python3 tests/errsend.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

async def main():
    url = serve(9227); m = Mocks(); got = []; mode = {'v': 200}
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, viewport=(390, 844))
        async def sentry(route):
            if mode['v'] == 'off': return await route.abort('failed')
            got.append(route.request); await route.fulfill(status=mode['v'], json={}, headers={'Access-Control-Allow-Origin': '*'})
        await ctx.route('**/*.sentry.io/**', sentry)
        async def fail(where, text): await pg.evaluate("([w, t]) => { errLog(w, new TypeError(t)); }", [where, text])
        async def go(): await pg.evaluate("ErrSend.run()"); await pg.wait_for_timeout(300)

        await fail('до согласия', 'раз'); await go()
        check('1. off by default: nothing is sent', not got and not await pg.evaluate("document.getElementById('err-send').checked"))
        await pg.evaluate("document.querySelector('details.grp[data-g=\"about\"]').open = true; document.getElementById('err-send').click()"); await go()
        check('2. turned on: failures from before are not sent', not got and await pg.evaluate("ErrSend.on()"))
        await fail('сохранение поездки', 'Тест «Дом Димы» "secret" 32.0871,34.8875 a@b.com https://x.com/?lat=32.08&k=KEY конец'); await go()
        check('3. a new failure is sent once', len(got) == 1, len(got))
        if got:
            r = got[0]; L = r.post_data.strip().split('\n'); ev = json.loads(L[2]); raw = L[2]
            check('4. the address and the envelope', r.method == 'POST' and r.url.endswith('/api/4512677685887056/envelope/') and json.loads(L[0])['event_id'] == ev['event_id'] and json.loads(L[1]) == {'type': 'event'}, r.url)
            check('5. no coordinates, names, links, e-mail', not any(t in raw for t in ('32.08', '34.88', 'Дом Димы', 'secret', 'a@b.com', 'x.com', 'KEY', '127.0.0.1')) and 'конец' in raw, ev['exception']['values'][0]['value'])
            check('6. no IP, user, address of the page; no referrer', ev['sdk']['settings']['infer_ip'] == 'never' and 'user' not in ev and 'url' not in ev['request'] and 'referer' not in await r.all_headers())
            build = await pg.evaluate("APP_BUILD"); check('7. the build and where it failed', ev['release'] == 'velobanda@' + build and ev['tags']['where'] == 'сохранение поездки', ev['release'])
        await fail('сохранение поездки', 'Тест «Дом Димы» "secret" 32.0871,34.8875 a@b.com https://x.com/?lat=32.08&k=KEY конец'); await go()
        check('8. the same failure again is not sent', len(got) == 1, len(got))
        await pg.evaluate("setTimeout(() => { (function brokenStep() { null.x; })(); }, 0)"); await pg.wait_for_timeout(200); await go()
        ev = json.loads(got[-1].post_data.strip().split('\n')[2])['exception']['values'][0]
        check('9. an error nobody caught: marked so, with the place in the code', len(got) == 2 and ev['mechanism']['handled'] is False and ev['type'] == 'TypeError', ev.get('type'))
        fr = await pg.evaluate("""[ErrSend.frames('TypeError: x\\n    at saveRide (https://a.io/app/index.html?v=1:120:7)\\n    at https://a.io/app/index.html:9:3'), ErrSend.frames('saveRide@https://a.io/app/:120:7\\n@https://a.io/app/index.html:9:3')]""")
        check('10. the stack is read in Chrome and Safari form', all(len(f) == 2 and f[-1]['function'] == 'saveRide' and f[-1]['lineno'] == 120 and f[-1]['filename'] == 'index.html' for f in fr), fr[1])
        mode['v'] = 'off'; await fail('без сети', 'ждёт'); await go(); n = len(got)
        kept = await pg.evaluate("ErrLog.list().filter(x => x.q).length"); mode['v'] = 200; await go()
        check('11. without a network it waits, then goes', n == 2 and kept == 1 and len(got) == 3, [n, kept, len(got)])
        bk = await pg.evaluate("[BK_SKIP.includes('errsend'), SYNC_SKIP.includes('errsend')]"); check('12. the consent is not in a backup or the account', all(bk), bk)
        mode['v'] = 429; await fail('лимит', 'один'); await go(); await go(); check('13. a refusal stops the sending', len(got) == 4, len(got))
        await pg.evaluate("ErrSend.stop = false; document.getElementById('err-send').click()"); mode['v'] = 200; await fail('после', 'два'); await go()
        check('14. turned off: nothing is sent, nothing waits', len(got) == 4 and await pg.evaluate("ErrLog.list().every(x => !x.q && !x.s) && localStorage.getItem('velo:errsend') === null"))
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
