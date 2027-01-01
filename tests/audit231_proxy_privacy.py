"""Regression A-19: disabled public proxy must not disclose a short map link. All requests mocked."""
import asyncio, sys
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        mock = Mocks()
        url = serve(9901)
        browser, ctx, page, log = await open_app(p, url, mock)
        try:
            await page.evaluate("S.urlProxy = false; lsSet('worker', null)")
            n = len(mock.calls)
            outcome = await page.evaluate("expandGoogleShort('https://maps.app.goo.gl/SyntheticTest').then(() => 'ok', e => e.message)")
            calls = [u for u in mock.calls[n:] if 'allorigins.win' in u or 'corsproxy.io' in u]
            print('public request count when disabled:', len(calls), flush=True)
            assert not calls, 'privacy opt-out sent short link to public proxy'
            assert 'Safari' in outcome, 'manual full-link fallback was not offered'
            await page.evaluate('S.urlProxy = true')
            n = len(mock.calls)
            await page.evaluate("expandGoogleShort('https://maps.app.goo.gl/SyntheticTest').catch(() => null)")
            assert any('allorigins.win' in u or 'corsproxy.io' in u for u in mock.calls[n:]), 'enabled public fallback stopped working'
            assert not log['errors'], log['errors']
            print('PASS: privacy opt-out and opt-in both respected',flush=True)
        finally:
            await browser.close()
asyncio.run(main())
