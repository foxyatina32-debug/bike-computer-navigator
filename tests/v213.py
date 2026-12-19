# v213: audit 3, only what was needed — the loop sign is a drawn icon (⟳ is missing from some phone fonts), ✨ and the
# active 🌙 stand out on yellow, a picture that is not made yet takes no room, SOS names 102, the search hint has no
# Hebrew word, the proxy address field has its own line. Old and new view.
# Run: python3 tests/v213.py
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)

async def main():
    url = serve(8859); m = Mocks()
    async with async_playwright() as p:
        for name, st in [('old view', []), ('new view', [['velo:ui2force', 'true']])]:
            b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st)
            if name == 'old view': check('0.1 build 213', await pg.evaluate("+APP_BUILD >= 213"))
            r = await pg.evaluate("""(() => {
              const html = document.documentElement.innerHTML;
              const lp = [...document.querySelectorAll('.lp')];
              const t = document.getElementById('t-ret'); t.hidden = false; t.style.display = 'flex';
              const s = t.querySelector('.lp'), cs = getComputedStyle(s), rc = s.getBoundingClientRect();
              t.style.display = ''; 
              return { glyph: document.body.innerText.includes('\\u27f3') || [...document.querySelectorAll('button,b,i,span')].some(e => e.textContent.includes('\\u27f3')),
                       n: lp.length, w: rc.width, h: rc.height, mask: (cs.webkitMaskImage || cs.maskImage || '').startsWith('url('), aria: s.getAttribute('aria-hidden') };
            })()""")
            check(f'[{name}] 1.1 no ⟳ character anywhere on the buttons', not r['glyph'], r)
            check(f'[{name}] 1.2 the loop icon is drawn (mask), has a size and is hidden from screen readers', r['n'] >= 5 and r['w'] > 5 and r['h'] > 5 and r['mask'] and r['aria'] == 'true', r)
            f = await pg.evaluate("""(() => { const g = document.querySelector('#gen-open > b'); const on = document.querySelector('#s-theme button[data-t="dark"]');
              document.querySelectorAll('#s-theme button').forEach(x => x.classList.toggle('on', x === on));
              return { gen: getComputedStyle(g).filter, dark: getComputedStyle(on.querySelector('.em')).filter, txt: on.textContent.trim() }; })()""")
            check(f'[{name}] 2.1 ✨ on «Куда поедем?» has a dark outline', 'drop-shadow' in f['gen'], f)
            check(f'[{name}] 2.2 the active 🌙 has a dark outline, the label is unchanged', 'drop-shadow' in f['dark'] and f['txt'] == '🌙 Тёмный как Google Maps', f)
            im = await pg.evaluate("['rs2-img', 'sh-img'].map(id => { const e = document.getElementById(id); e.removeAttribute('src'); return getComputedStyle(e).display; })")
            check(f'[{name}] 3.1 a picture without a source takes no room (no empty image frame)', im == ['none', 'none'], im)
            sos = await pg.evaluate("document.querySelector('#ask-sos .note[style*=\"margin:8px\"]').textContent")
            check(f'[{name}] 4.1 SOS names 101, 100 and 102 — пожарные', all(x in sos for x in ['101 — скорая', '100 — полиция', '102 — пожарные']), sos)
            ph = await pg.evaluate("document.getElementById('geo-q').placeholder")
            check(f'[{name}] 5.1 search hint: «Куда? Адрес, место, посёлок…», no Hebrew', ph == 'Куда? Адрес, место, посёлок…' and not any('\u0590' <= c <= '\u05ff' for c in ph), ph)
            wk = await pg.evaluate("""(() => { showTab('profile'); document.querySelectorAll('details.grp').forEach(g => g.open = true);
              const i = document.getElementById('wk-url'), s = document.getElementById('wk-save'); i.scrollIntoView({ block: 'center' });
              const a = i.getBoundingClientRect(), c = s.getBoundingClientRect(), p = i.parentElement.getBoundingClientRect();
              return { below: c.top >= a.bottom - 1, full: a.width >= p.width - 40, w: a.width, pw: p.width }; })()""")
            check(f'[{name}] 6.1 the proxy address has its own full-width line, «Сохранить» under it', wk['below'] and wk['full'], wk)
            check(f'[{name}] 7.1 no JS errors', not log['errors'], log['errors'][:3])
            await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
