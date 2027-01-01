# v218: «Какая сложность?» in «Куда поедем?»: the question, the grade of each kind of route, the list, the building, Komoot.
# Run: python3 tests/v218.py (VELO_UI2=1 — the new view). SHOT=<prefix> saves pictures.
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from playwright.async_api import async_playwright

RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'))

async def main():
    url = serve(8418)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.wait_for_function('GPS.fix', timeout=20000)
        Q = "({ t: document.getElementById('gq-t').textContent, n: document.getElementById('gq-n').textContent, v: [...document.querySelectorAll('#gq-body [data-v]')].map(x => x.dataset.v), open: !document.getElementById('ask-gen').hidden })"
        async def ans(sel): await pg.click('#gq-body ' + sel); await pg.wait_for_timeout(120)
        async def start(bike='xc'): await pg.evaluate("b => { RO.bike = b; RO.mode = 'bike'; showTab('routes'); routeSeg('plan'); genOpen({}, false); window.__run = null; }", bike); await pg.wait_for_timeout(200)
        await pg.evaluate("window.__genRun = genRun; genRun = a => { window.__run = JSON.parse(JSON.stringify(a)); }")
        # 1. the question
        await start(); s0 = await pg.evaluate(Q)
        for x in ('[data-v="loop"]', '[data-km="20"]', '[data-v=""]', '[data-v="off"]', '[data-v="mod"]'): await ans(x)
        s = await pg.evaluate(Q)
        check('1.1 MTB: the sixth question, after climbs', '1 из 6' in s0['n'] and s['t'] == 'Какая сложность?' and '6 из 6' in s['n'] and s['v'] == ['easy', 'medium', 'hard', 'any'], [s0, s])
        for w in (320, 390):
            await pg.set_viewport_size({'width': w, 'height': 800}); await pg.wait_for_timeout(200)
            r = await pg.evaluate("Math.max(...[...document.querySelectorAll('#ask-gen *')].map(x => Math.round(x.getBoundingClientRect().right)))"); check(f'1.2 {w} px: nothing sticks out', r <= w, r)
        if os.environ.get('SHOT'): await pg.screenshot(path=os.environ['SHOT'] + '-q.png')
        await ans('[data-v="easy"]'); r = await pg.evaluate("window.__run")
        check('1.3 the answer goes into the request', r and r['diff'] == 'easy' and r['climb'] == 'mod', r)
        await start()
        for x in ('[data-v="loop"]', '[data-km="20"]', '[data-v=""]', '[data-v="road"]'): await ans(x)
        s = await pg.evaluate(Q); await ans('[data-v="any"]'); r = await pg.evaluate("window.__run")
        check('1.4 «По дорогам»: climbs are the last question', '5 из 5' in s['n'] and r and 'diff' not in r, [s, r])
        n = []
        for bk in ('road', 'city'): await start(bk); n.append((await pg.evaluate(Q))['n'])
        check('1.5 road and city bike: not asked', all('1 из 4' in x for x in n), n)
        # «Изменить запрос»: by roads → off road brings the question back; the climb said by voice does not break the end
        await pg.evaluate("RO.bike = 'xc'; Gen.q = { type: 'loop', km: 20, dir: null, terrain: 'road', climb: 'any', diff: 'any' }; document.getElementById('gen-edit').click()"); await pg.wait_for_timeout(200)
        for x in ('[data-v="loop"]', '[data-km="20"]', '[data-v=""]', '[data-v="off"]', '[data-v="any"]'): await ans(x)
        s = await pg.evaluate(Q); check('1.6 «Изменить запрос», roads → off road: asked', s['t'] == 'Какая сложность?', s)
        await pg.evaluate("window.__run = null; genOpen({ type: 'loop', climb: 'flat' }, false)"); await pg.wait_for_timeout(200)
        for x in ('[data-km="20"]', '[data-v=""]', '[data-v="road"]'): await ans(x)
        s = await pg.evaluate(Q); r = await pg.evaluate("window.__run"); check('1.7 climb already said, then roads: the search starts', not s['open'] and r and r['climb'] == 'flat', [s, r])
        # 2. the grade by source
        r = await pg.evaluate("""() => { const L = o => genLevel({ len: 20000, ...o }), rk = d => L({ kind: 'rk', diff: d });
          return { gen: [L({ kind: 'gen', asc: 150, mix: [3000, 16000, 1000, 0], scale: [20000, 0, 0] }), L({ kind: 'gen', asc: 400, mix: [1000, 13000, 6000, 0], scale: [20000, 0, 0] }), L({ kind: 'gen', asc: 400, mix: [0, 8000, 12000, 0], scale: [17000, 0, 3000] })],
            rk: ['קל', 'קלה', 'בינוני', 'קשה', 'אתגרי', 'קלאסי', ''].map(rk), osm: ['0', '1', '2', '3', '4'].map(x => L({ kind: 'mtb', tags: { 'mtb:scale': x }, asc: 100 })),
            osmUp: L({ kind: 'mtb', tags: { 'mtb:scale': '1' }, asc: 400 }), unk: [L({ kind: 'bicycle', tags: {}, asc: 100 }), L({ kind: 'mine', asc: null }), L({ kind: 'gen', asc: 100, mix: null })], steep: L({ kind: 'mine', asc: 700 }) }; }""")
        check('2.1 built: by trails, surfaces and climb', r['gen'] == [0, 1, 2], r['gen'])
        check('2.2 Rochvim Kavuh: its own words; «קלאסי» is not «קל»', r['rk'] == [0, 0, 1, 2, 2, None, None], r['rk'])
        check('2.3 OpenStreetMap: mtb:scale, and climbs on top', r['osm'] == [0, 0, 1, 2, 2] and r['osmUp'] == 1, r)
        check('2.4 nothing says — unknown, not a guess; really steep — hard', r['unk'] == [None, None, None] and r['steep'] == 2, r)
        r = await pg.evaluate("""() => ['דרך הסוכר (קלאסי) — 20 ק״מ (בינוני), מפה ו-GPX', 'סינגל — 17.1 ק״מ (קל), מפה ו-GPX', 'מסלול (ישן) — 5 ק״מ'].map(t => rkParse(`<html><head><title>${t}</title></head><body><h1>x</h1><p>20 ק״מ</p><p>נקודת התחלה 31.95, 34.95</p></body></html>`, 'u').df)""")
        check('2.5 the catalog page: the grade, not the brackets of the name', r == ['בינוני', 'קל', 'ישן'], r)
        # 3. the list
        r = await pg.evaluate("""() => { const me = [31.95, 34.95], ln = [me, [31.99, 34.95], me], B = { len: 20000, loop: true, start: me, mid: me, d: 0, rep: 0, asc: 200, line: ln };
          const it = [{ ...B, kind: 'rk', gsrc: 'rk', rtype: 'loop', name: 'E', diff: 'קל' }, { ...B, kind: 'rk', gsrc: 'rk', rtype: 'loop', name: 'M', diff: 'בינוני' }, { ...B, kind: 'rk', gsrc: 'rk', rtype: 'loop', name: 'H', diff: 'קשה' }, { ...B, kind: 'mine', gsrc: 'mine', name: 'U' },
            { ...B, kind: 'gen', gsrc: 'built', name: 'GH', mix: [0, 8000, 12000, 0], scale: [17000, 0, 3000] }];
          const out = {}; for (const diff of ['easy', 'medium', 'hard', 'any']) { Gen.q = { type: 'loop', km: 20, dir: null, terrain: 'off', climb: 'any', diff }; Gen.me = me; Gen.items = it; Gen.st = { built: 'ok', osm: 'ok', mine: 'ok', rk: 'ok' }; genRenderList(); out[diff] = Gen.shown.map(x => x.name).join(' '); out[diff + 'T'] = document.getElementById('gen-list').textContent; out[diff + 'S'] = genSummary(Gen.q); }
          return out; }""")
        check('3.1 easy: easy first, unknown next, hard ones left out — since build 230 a built one too — and said', r['easy'] == 'E U M' and 'Сложные маршруты скрыты: 2' in r['easyT'], r['easy'])
        check('3.2 hard: hard first, easy ready ones left out', set(r['hard'].split()[:2]) == {'H', 'GH'} and 'E' not in r['hard'].split(), r['hard'])
        check('3.3 moderate: moderate first, nothing left out', r['medium'].split()[0] == 'M' and len(r['medium'].split()) == 5, r['medium'])
        check('3.4 said in the row and in the summary; «Неважно» changes nothing', 'сложный' in r['mediumT'] and 'сложность неизвестна' in r['easyT'] and r['easyS'].endswith('лёгкий') and 'сложност' not in r['anyT'] and len(r['any'].split()) == 5, r)
        # A catalogue row with an unknown route direction must not masquerade as a known loop.
        r = await pg.evaluate("""() => { const me = [31.95, 34.95];
          const B = { kind: 'rk', gsrc: 'rk', len: 20000, loop: true, start: me, mid: me, d: 0, rep: 0, asc: 200, diff: 'קל' };
          Gen.q = { type: 'loop', km: 20, dir: null, terrain: 'off', climb: 'any', diff: 'easy' }; Gen.me = me;
          Gen.items = [{...B, name: 'Unknown direction', rtype: ''}, {...B, name: 'Confirmed loop', rtype: 'loop'}]; genRenderList();
          return { order: Gen.shown.map(x => x.name), text: document.getElementById('gen-list').textContent }; }""")
        check('3.5 known loop before unconfirmed direction, uncertainty visible', r['order'] == ['Confirmed loop', 'Unknown direction'] and 'Направление маршрута неизвестно' in r['text'], r)
        # 4. the building
        r = await pg.evaluate("""() => { const o = (bike, diff, terrain) => { RO.bike = bike; RO.mode = 'bike'; return genOpts({ diff, terrain }).bike; }; const x = [o('xc', 'easy', 'off'), o('emtb', 'easy', 'mixed'), o('xc', 'medium', 'off'), o('xc', 'hard', 'off'), o('xc', 'any', 'off'), o('xc', undefined, 'off'), o('xc', 'easy', 'road'), o('city', 'easy', 'road')]; RO.bike = 'xc'; return x; }""")
        check('4.1 easy off the roads: the gravel profile; the rest: the chosen bike', r == ['gravel', 'gravel', 'xc', 'xc', 'xc', 'xc', 'xc', 'city'], r)
        await pg.evaluate("genRun = window.__genRun; window.__br = []; window.__bf = brFetch; brFetch = (u, t) => { window.__br.push((u.match(/profile=([^&]+)/) || [])[1]); return window.__bf(u, t); }; genRun({ type: 'loop', km: 10, dir: null, terrain: 'off', climb: 'any', diff: 'easy' }); 0")
        await pg.wait_for_function("Gen.st && Gen.st.built !== 'run'", timeout=90000)
        r = await pg.evaluate("({ br: [...new Set(window.__br)], q: Gen.q, sc: Gen.items.filter(x => x.kind === 'gen').length })")
        check('4.2 a real run: BRouter asked for «gravel» first, not «mtb»', 'gravel' in r['br'] and 'mtb' not in r['br'] and r['q']['diff'] == 'easy', r)
        if os.environ.get('SHOT'): await pg.evaluate("document.getElementById('gen-res').scrollIntoView({ block: 'start' })"); await pg.wait_for_timeout(500); await pg.screenshot(path=os.environ['SHOT'] + '-l.png')
        # 5. Komoot
        r = await pg.evaluate("""() => { const k = d => { Gen.q = { type: 'loop', km: 20, dir: null, terrain: 'off', climb: 'any', diff: d }; const a = kmtAsk('gen'); return [new URL(a.url).searchParams.get('difficulties'), a.txt]; }; return ['easy', 'medium', 'hard', 'any'].map(k); }""")
        check('5.1 Komoot gets the difficulty in its own words', [x[0] for x in r] == ['easy', 'moderate', 'difficult', None] and 'лёгкий' in r[0][1], r)
        check('5.2 no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
