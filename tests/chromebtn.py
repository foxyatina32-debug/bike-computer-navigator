# v171: «Открыть в Chrome» (Settings → About) — the target per device: iPhone (Safari) → googlechromes://…, Android (not Chrome)
# → intent://…;package=com.android.chrome, already in Chrome (iPhone CriOS / Android Chrome) → «Вы уже в Chrome», a computer →
# the address copied with a hint; Chrome not opened within 2 s (the page still on screen) → the reason said and the address
# copied (it used to be a silent link); ru / en / he. Run: python3 tests/chromebtn.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
UA = {
    'iphone_safari': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1',
    'iphone_chrome': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1',
    'android_samsung': 'Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121.0.0.0 Mobile Safari/537.36',
    'android_chrome': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'ipad_desktop_ua': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15',
    'windows': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
}
async def main():
    url = serve(9171)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        r = await pg.evaluate("ua => Object.fromEntries(Object.entries(ua).map(([k, v]) => [k, chromeTarget(v, k === 'ipad_desktop_ua' ? 5 : 0)]))", UA)
        check('iPhone Safari → Chrome\'s own link to the app', r['iphone_safari'].get('url') == 'googlechromes://foxyatina32-debug.github.io/bike-computer-navigator/dima/', r['iphone_safari'])
        check('iPad (desktop-style Safari) → Chrome\'s own link too', (r['ipad_desktop_ua'].get('url') or '').startswith('googlechromes://'), r['ipad_desktop_ua'])
        check('Android, another browser → the intent link with Chrome\'s package', r['android_samsung'].get('url') == 'intent://foxyatina32-debug.github.io/bike-computer-navigator/dima/#Intent;scheme=https;package=com.android.chrome;end', r['android_samsung'])
        check('already in Chrome (iPhone CriOS, Android Chrome) → «already»', r['iphone_chrome'].get('already') and r['android_chrome'].get('already'), [r['iphone_chrome'], r['android_chrome']])
        check('a computer → no link (the address gets copied)', r['windows'].get('url', 1) is None and not r['windows'].get('already'), r['windows'])
        # the click on this (iPhone Safari) test browser: the link goes nowhere here → after 2 s the reason, the address copied
        await ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
        await pg.evaluate("showTab('profile'); document.getElementById('open-chrome').scrollIntoView({ block: 'center' }); window.__lastToasts = ''")
        await pg.wait_for_timeout(300)
        await pg.evaluate("document.getElementById('open-chrome').click()"); await pg.wait_for_timeout(600)
        early = await pg.evaluate("window.__lastToasts")
        await pg.wait_for_timeout(1900)
        t = await pg.evaluate("window.__lastToasts"); clip = await pg.evaluate("navigator.clipboard.readText()")
        check('tap: Chrome\'s link tried first (no message at once)', await pg.evaluate("browserLink.last") == 'googlechromes://foxyatina32-debug.github.io/bike-computer-navigator/dima/' and 'Chrome не открылся' not in early, early)
        check('Chrome did not open in 2 s: the reason said and the address copied (not silent)', 'Chrome не открылся' in t and clip == 'https://foxyatina32-debug.github.io/bike-computer-navigator/dima/', [t[-120:], clip])
        note = await pg.evaluate("document.getElementById('open-chrome').closest('details').textContent")
        check('the note under the button tells what happens without Chrome', 'скажет об этом и скопирует адрес' in note)
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        for lang, word in (('en', 'Chrome did not open'), ('he', 'Chrome לא נפתח')):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks())
            await ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
            await pg.evaluate("showTab('profile'); window.__lastToasts = ''; document.getElementById('open-chrome').click()"); await pg.wait_for_timeout(2500)
            t = await pg.evaluate("window.__lastToasts")
            check(f'{lang}: the message translated', word in t and not log['errors'], [t[-100:], log['errors'][:2]])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
