# v199: the name is spelt right — «Велобанда» (вело- with one «л», as on the team's jerseys), «Velobanda» in English and Hebrew:
# the tab and home-screen name, the manifest, the splash, the offline page; the old «Веллобанда» left nowhere on show
# (the voice wake word still hears both). Run: python3 tests/v199.py
import asyncio, sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
OLD = re.compile(r'[Вв]елло|ВЕЛЛО|[Vv]ellob|VELLOB')
APP = os.environ.get('VELO_APP_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'dima')
async def main():
    url = serve(9199)
    async with async_playwright() as p:
        for lang in ('ru', 'en', 'he'):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), viewport=(393, 852), storage=[['velo:settings', json.dumps({'preRide': False})]])
            await pg.wait_for_timeout(500)
            if lang == 'ru':
                t = await pg.evaluate("[document.title, document.querySelector('meta[name=apple-mobile-web-app-title]').content]")
                check('2. the tab and the home-screen name: «Велобанда»', t == ['Велобанда', 'Велобанда'], t)
                m = await pg.evaluate("fetch('manifest.webmanifest').then(r => r.json())")
                check('3. the manifest: «Велобанда»', m['name'] == 'Велобанда' and m['short_name'] == 'Велобанда', [m['name'], m['short_name']])
                vis = await pg.evaluate("document.body.innerText + ' ' + document.title")
                check('4. the old «Веллобанда» nowhere on the screen', not OLD.search(vis), OLD.findall(vis)[:3])
            check(f'no JS errors ({lang})', not log['errors'], log['errors'][:3])
            await b.close()
    src = open(os.path.join(APP, 'index.html'), encoding='utf-8').read()
    left = [l.strip()[:80] for l in src.split('\n') if OLD.search(l) and 'const WAKE' not in l]
    check('5. index.html: the old name only in the voice wake word (it still hears «велло»)', not left, left[:3])
    sp = next((l for l in src.split('\n') if "getElementById('sp-name')" in l), '')
    check('1. the splash name: «ВЕЛОБАНДА» in Russian, «VELOBANDA» in English and Hebrew (drawn on screen: tests/splash.py)', "'ВЕЛОБАНДА' : 'VELOBANDA'" in sp, sp.strip()[:90])
    wake = next(l for l in src.split('\n') if 'const WAKE' in l)
    check('6. the wake word hears both «вело» and «велло»', 'вело' in wake and 'велло' in wake)
    for f in ('off.html', 'manifest.webmanifest'):
        s = open(os.path.join(APP, f), encoding='utf-8').read()
        check(f'7. {f}: the new name, no old one', 'Велобанда' in s and not OLD.search(s), OLD.findall(s)[:3])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
