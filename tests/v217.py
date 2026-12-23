# v217: «Искать в Komoot» hands over what was chosen in the app's own search menus.
# Run: python3 tests/v217.py (VELO_UI2=1 — the new view). SHOT=<prefix> saves pictures.
import asyncio, os, sys
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright
import generator as G

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'))
def ask(r):
    u = urlparse(r['url']); return {k: v[0] for k, v in parse_qs(u.query).items()}, u.path

async def main():
    url = serve(8417)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.wait_for_function('GPS.fix', timeout=20000)
        async def gen(q, bike='xc', mode='bike'):
            return await pg.evaluate("""([q, bike, mode]) => { RO.bike = bike; RO.mode = mode; Gen.q = q; Gen.me = [31.94743, 34.96419]; kmtRender('gen');
              const a = document.querySelector('a.kmt[data-km=gen]'), n = a.parentElement.nextElementSibling; return { url: a.href, txt: n.textContent, hid: a.parentElement.hidden && n.hidden }; }""", [q, bike, mode])
        base = {'type': 'loop', 'km': 20, 'dir': None, 'terrain': 'mixed', 'climb': 'any'}
        r = await gen(base); q, path = ask(r)
        check('1.1 a 20 km MTB loop: kind, loop, 15–25 km, 30 km around', q == {'sport': 'mtb', 'route_type': 'loop', 'min_length': '15000', 'max_length': '25000', 'max_distance': '30000'}, r)
        check('1.2 the place to about a kilometre, not the exact one', path == '/discover/Current_location/@31.9500000,34.9600000/tours', path)
        check('1.3 the note says what is handed over', 'MTB · кольцо · 15–25 км' in r['txt'] and 'Направление' not in r['txt'], r['txt'])
        r = await gen({**base, 'type': 'any', 'km': 40, 'climb': 'mod', 'terrain': 'off', 'dir': 90}); q, _ = ask(r)
        check('1.4 moderate climbs, off road, any type: no loop asked for, 180–900 m, unpaved', 'route_type' not in q and q['min_uphill'] == '180' and q['max_uphill'] == '900' and q['surface'] == 'prefer_unpaved' and q['min_length'] == '30000' and q['max_length'] == '50000', q)
        check('1.5 a direction: said that Komoot does not know it', 'Направление он не учитывает' in r['txt'], r['txt'])
        q, _ = ask(await gen({**base, 'climb': 'flat'})); q2, _ = ask(await gen({**base, 'climb': 'hill'}))
        check('1.6 flat — at most 175 m; hills — at least 225 m', q.get('max_uphill') == '175' and 'min_uphill' not in q and q2.get('min_uphill') == '225' and 'max_uphill' not in q2, [q, q2])
        s = [ask(await gen({**base, 'terrain': t}, bk, m))[0] for bk, t, m in (('road', 'road', 'bike'), ('city', 'road', 'bike'), ('gravel', 'mixed', 'bike'), ('emtb', 'off', 'bike'), ('xc', 'road', 'bike'), ('xc', 'mixed', 'foot'))]
        check('1.7 each bike its own kind; on foot — hiking; MTB by roads — an ordinary ride, paved', [x['sport'] for x in s] == ['racebike', 'touringbicycle', 'mtb_easy', 'mtb', 'touringbicycle', 'hike'] and s[4]['surface'] == 'prefer_paved' and 'surface' not in s[5] and 'surface' not in s[0], s)
        h = [(await gen({**base, 'type': 'tohome', 'to': [32, 35]}))['hid'], (await gen({**base, 'type': 'viapt', 'via': [32, 35]}))['hid'], (await gen(base, 'xc', 'car'))['hid'], (await gen(base))['hid']]
        check('1.8 home, to a place, by car: no button', h == [True, True, True, False], h)
        # «Маршруты рядом со мной»
        r = await pg.evaluate("""() => { const k = (len, loop, r) => { Near.len = len; Near.loop = loop; Near.r = r; const a = kmtAsk('near'); return a; }; return [k(0, false, 5000), k(1, true, 15000), k(2, false, 30000), k(3, false, 30000)]; }""")
        q = [ask(x)[0] for x in r]
        check('2.1 «Рядом со мной»: its radius, length and «Только кольца»', q[0] == {'sport': 'mtb', 'max_distance': '5000'} and q[1].get('max_length') == '20000' and q[1].get('route_type') == 'loop' and q[1]['max_distance'] == '15000' and (q[2]['min_length'], q[2]['max_length']) == ('20000', '40000') and q[3].get('min_length') == '40000' and 'max_length' not in q[3], q)
        # the real way: «Кольцо от меня» 30 km, then the bike changed before the press
        await pg.evaluate("RO.bike = 'xc'; RO.mode = 'bike'; showTab('routes'); routeSeg('plan'); document.getElementById('pl-fromgps').checked = true; document.getElementById('pl-loop-km').value = 30; buildLoop(); 0")
        await pg.wait_for_function("!document.getElementById('pl-ready').hidden && !Object.values(Ready.st).includes('run')", timeout=60000)
        r = await pg.evaluate("""() => { const a = document.querySelector('a.kmt[data-km=ready]'), u = a.href; a.addEventListener('click', e => e.preventDefault(), { once: true }); RO.bike = 'gravel'; a.click(); return { url: u, now: a.href, vis: !!a.offsetHeight }; }""")
        q, _ = ask(r); q2, _ = ask({'url': r['now']})
        check('3.1 under «Кольцо от меня»: its length; a bike changed later is taken at the press', r['vis'] and q['sport'] == 'mtb' and q['min_length'] == '23000' and q['max_length'] == '38000' and q2['sport'] == 'mtb_easy', r)
        q = await pg.evaluate("(() => { const f = GPS.fix; GPS.fix = null; Gen.me = null; const u = kmtAsk('gen').url; GPS.fix = f; return u; })()")
        check('3.2 no position known: the page asks the phone itself', '/discover/start_from_current_location/tours?' in q, q)
        for w in (320, 430):
            await pg.set_viewport_size({'width': w, 'height': 800}); await pg.wait_for_timeout(200)
            r = await pg.evaluate("Math.max(...[...document.querySelectorAll('#pl-ready *')].map(x => Math.round(x.getBoundingClientRect().right)))"); check(f'3.3 {w} px: nothing sticks out', r <= w, r)
        if os.environ.get('SHOT'): await pg.evaluate("RO.bike = 'xc'; kmtRender('ready'); document.querySelector('a.kmt[data-km=ready]').scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(4000); await pg.screenshot(path=os.environ['SHOT'] + '.png')
        check('3.4 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
