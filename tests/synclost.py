# v158: the phone's storage lost (iOS cleared it, a broken restore…) while the sync record stayed — the account is NOT emptied:
# the rides and routes come back to the phone from the account, a message says so; a deletion made in the app still syncs.
# Firebase is the in-memory fake of tests/account.py.
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks
from account import Firebase, phone, synced
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
RT = lambda i: {'id': f'rt{i}', 'name': f'Маршрут {i}', 'coords': [[32.09, 34.88 + i * 1e-3, 40], [32.1, 34.89 + i * 1e-3, 60]], 'dist': 1500, 'created': i, 'wpts': []}
RD = lambda i: {'id': f'rd{i}', 'name': f'Поездка {i}', 'start': 1.7e12 + i, 'end': 1.7e12 + 3600e3, 'type': 'bike', 'dist': 1500, 'movingMs': 6e5, 'track': [[32.09, 34.88, 40, 1.7e12], [32.1, 34.89, 60, 1.7e12 + 6e5]]}
async def main():
    url = serve(8871); m = Mocks(); fb = Firebase()
    async with async_playwright() as p:
        b, ctx, A, log = await phone(p, url, m, fb)
        await A.evaluate(f"(async () => {{ for (const r of {json.dumps([RT(i) for i in range(4)])}) await DB.put('routes', r); for (const r of {json.dumps([RD(i) for i in range(3)])}) await DB.put('rides', r); }})()")
        await A.fill('#ac-email', 'lost@example.com'); await A.fill('#ac-pass', 'secret77'); await A.evaluate("acctGo('up')")
        await synced(A)
        uid = fb.users['lost@example.com']['uid']
        live = lambda: sorted(k for k, f in fb.items(uid).items() if k != 'ls~all' and not f['d']['booleanValue'])
        check('uploaded: 4 routes and 3 rides', len(live()) == 7, live())
        # the phone's storage is emptied behind the app's back; the sync record in localStorage stays
        await A.evaluate("(async () => { clearTimeout(Sync.t); for (const st of ['rides', 'routes']) await DB.tx(st, 'readwrite', s => s.clear()); window.__lastToasts = ''; })()")
        await A.evaluate("Sync.run()"); await A.wait_for_timeout(300); await A.wait_for_function("!Sync.busy", timeout=20000); await A.wait_for_timeout(4200)
        check('the account is not emptied: all 7 still there, none marked deleted', len(live()) == 7, live())
        got = await A.evaluate("(async () => ({ rt: (await DB.all('routes')).length, rd: (await DB.all('rides')).length, t: window.__lastToasts }))()")
        check('the phone gets them back from the account', got['rt'] == 4 and got['rd'] == 3, got)
        check('a message: restored from the account, nothing deleted there', 'восстановлено из аккаунта' in got['t'], got['t'])
        # an ordinary deletion in the app still reaches the account
        await A.evaluate("DB.del('routes', 'rt1')"); await A.evaluate("Sync.run()"); await A.wait_for_timeout(300); await A.wait_for_function("!Sync.busy")
        check('a deletion in the app still syncs', fb.items(uid)['routes~rt1']['d']['booleanValue'] is True and len(live()) == 6, live())
        await A.evaluate("Sync.run()"); await A.wait_for_timeout(300); await A.wait_for_function("!Sync.busy")
        check('the deleted route does not come back', await A.evaluate("DB.get('routes', 'rt1').then(r => !r)"))
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
asyncio.run(main())
