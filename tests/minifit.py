# v165: the folded ride panel — the numbers never run into each other. Riding, ▶ / ■ take room and «1:17:31» (an hour-long ride)
# with the remaining distance did not fit: the auto-width columns shrank, the numbers did not (the Google look's JetBrains Mono
# is wide; the test's stub font is narrow, so a wide monospace font is forced here). Now a number that does not fit its cell
# gets a smaller font, just enough. Phones 430 / 390 / 375 / 320 px, ru / he / en. Run: python3 tests/minifit.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
ROUTE = [[32.09 + i * 0.002, 34.88, 20] for i in range(120)]
WIDE = "#mini .c b{font-family:'DejaVu Sans Mono','Liberation Mono',monospace!important;letter-spacing:.01em!important}"
FIT = """(() => { const cs = [...document.querySelectorAll('#mini .c')].filter(c => c.offsetParent), out = [];
  for (const c of cs) { const b = c.querySelector('b'), rc = c.getBoundingClientRect(), rb = b.getBoundingClientRect(); out.push({ t: b.textContent, cl: Math.round(rc.left), cr: Math.round(rc.right), bl: Math.round(rb.left), br: Math.round(rb.right), sw: b.scrollWidth, cw: c.clientWidth, fs: parseFloat(getComputedStyle(b).fontSize) }); }
  const inside = out.every(x => x.sw <= x.cw + 1), so = out.slice().sort((a, b) => a.bl - b.bl), apart = so.every((x, i) => i === 0 || so[i - 1].br <= x.bl + 1);   // left to right on the screen (Hebrew: right to left)
  const panel = document.getElementById('mini').getBoundingClientRect(); return { inside, apart, out, fits: out.every(x => x.br <= panel.right) }; })()"""
async def main():
    url = serve(9191)
    async with async_playwright() as p:
        for lang, (w, h) in (('ru', (430, 932)), ('ru', (390, 844)), ('ru', (375, 667)), ('ru', (320, 568)), ('he', (390, 844)), ('en', (375, 667))):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), viewport=(w, h), old=True)   # the small panel of the old view
            await pg.wait_for_timeout(1200); await pg.add_style_tag(content=WIDE)
            await pg.evaluate(f"Nav.set({{name: 'T', coords: {json.dumps(ROUTE)}, noAsk: true}})"); await pg.wait_for_timeout(500)
            await pg.evaluate("Ride.start(); Ride.dist = 17100; Ride.movingMs = 4651000; Nav.showRemaining(6210, 0); renderRecUI(); renderDash()"); await pg.wait_for_timeout(400)
            r = await pg.evaluate(FIT)
            check(f'[{lang} {w}px] riding an hour: «1:17:31» and «6.21» each inside its own cell, nothing overlaps', r['inside'] and r['apart'] and r['fits'], r['out'])
            # short numbers: the normal size (not shrunk for nothing)
            await pg.evaluate("Ride.dist = 3200; Ride.movingMs = 612000; Nav.showRemaining(4100, 0); renderDash()"); await pg.wait_for_timeout(300)
            r2 = await pg.evaluate(FIT)
            big = max(x['fs'] for x in r['out'][1:]); norm = [x['fs'] for x in r2['out'][1:]]
            check(f'[{lang} {w}px] short numbers again: back to the normal size, still apart', r2['inside'] and r2['apart'] and min(norm) >= big - .01, [norm, big])
            check(f'[{lang} {w}px] no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
