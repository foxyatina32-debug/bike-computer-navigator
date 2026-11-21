# v153 audit: the app starts whatever was saved in the settings. 72 combinations of the saved settings — the look (Тёмный,
# Яркое солнце, По солнцу, Как Google Maps · День / Ночь / Контраст / По солнцу), the map orientation, the travel mode, the
# base map, the panel folded or not, the search bar, the route colour, the «me» icon, Pro, the language, upright or sideways —
# each starts without a JS error, with the storage open and the map drawn. «По солнцу» used to stop the start (the theme read
# the GPS before it existed): no storage, no map controls.
# Then the saved states: a ride being recorded when the app closed, an account, a map key, home, own proxy — every look, every
# language: no error, the ride restored.
# Run: python3 tests/startup153.py
import asyncio, sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)
THEMES = [{'theme': 'dark'}, {'theme': 'sun'}, {'theme': 'auto'}, {'theme': 'md', 'mdVariant': 'day'}, {'theme': 'md', 'mdVariant': 'night'}, {'theme': 'md', 'mdVariant': 'contrast'}, {'theme': 'md', 'mdVariant': 'auto'}]
BASES = ['ihm_mtb_he', 'ihm_mtb', 'osm', 'cyclosm', 'opentopo', 'esri', 'google', 'mapy_basic', 'mb:nothere']

async def main():
    url = serve(8961); rnd = random.Random(153)
    combos = []
    for k in range(72):
        st = dict(THEMES[k % len(THEMES)])
        st.update({'orient': rnd.choice(['north', 'compass', 'course']), 'compact': rnd.random() < .5, 'compactNav': rnd.random() < .5, 'gsearch': rnd.random() < .7,
                   'places': rnd.random() < .7, 'rideMode': rnd.random() < .8, 'zoomBtns': rnd.random() < .8, 'preRide': rnd.random() < .5, 'voice': rnd.random() < .5,
                   'darkmap': rnd.random() < .5, 'autopause': rnd.random() < .7, 'routeColor': rnd.choice([None, '#ff5fae', '#123456']), 'meIcon': rnd.choice([None, 'arrow', 'bike', 'mtb', 'dot']),
                   'act': rnd.choice(['bike', 'walk', 'car', 'run'])})
        ls = [['velo:settings', json.dumps({k2: v for k2, v in st.items() if v is not None})], ['velo:base', json.dumps(rnd.choice(BASES))], ['velo:pro', json.dumps(rnd.random() < .5)],
              ['velo:routeOpts', json.dumps({'bike': rnd.choice(['road', 'city', 'gravel', 'xc', 'trail', 'emtb']), 'terrain': rnd.choice(['road', 'mixed', 'off']), 'mode': rnd.choice(['bike', 'foot', 'car'])})]]
        combos.append((st, ls, rnd.choice(['ru', 'he', 'en']), rnd.choice([(390, 844), (375, 667), (320, 568), (844, 390)])))
    bad = []
    async with async_playwright() as p:
        for i, (st, ls, lang, vp) in enumerate(combos):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), viewport=vp, storage=ls)
            await pg.wait_for_timeout(900)
            ok = await pg.evaluate("({ db: !!DB.db, map: !!document.querySelector('#map .leaflet-pane'), hud: !!document.getElementById('hud') && !document.getElementById('hud').hidden || document.body.classList.contains('wide') })")
            if log['errors'] or not ok['db'] or not ok['map']:
                bad.append({'theme': st.get('theme'), 'v': st.get('mdVariant'), 'lang': lang, 'vp': vp, 'ok': ok, 'err': log['errors'][:2], 'base': ls[1][1]})
            await b.close()
    check(f'{len(combos)} combinations of saved settings: each starts without an error, with the storage open and the map drawn', not bad, bad[:4])
    # ---- saved states: a ride being recorded when the app closed, a navigation, an account, a map key, home, own proxy — reopened
    SEEDED = """(async () => { const now = Date.now(), tr = []; for (let i = 0; i < 300; i++) tr.push([32.09 + i * 2e-5, 34.88, 30, now - 400e3 + i * 1000]);
      await DB.put('routes', { id: 'rtS', name: 'Маршрут', coords: tr.map(p => [p[0], p[1], p[2]]), dist: 660, asc: 0, created: now, src: 't', wpts: [] });
      await DB.put('rides', { id: 'rdS', name: 'Поездка', start: now - 9e6, end: now - 8e6, type: 'bike', dist: 900, movingMs: 6e5, track: tr });
      await DB.put('kv', { id: 'currentRide', v: { status: 'rec', gap: false, savedAt: now - 30e3, startTs: now - 400e3, movingMs: 3e5, dist: 660, max: 6, asc: 3, desc: 2, brk: [], est: [], track: tr } });
      lsSet('lastFix', { lat: 32.0954, lon: 34.88, t: now - 30e3 }); lsSet('home', { lat: 32.1, lon: 34.9, name: 'Дом' }); lsSet('gkey', 'AIza-test'); lsSet('worker', 'https://wk.test.workers.dev');
      lsSet('acct', { email: 'r@example.com', uid: 'u1', idToken: 't', refreshToken: 'r', exp: now + 36e5 }); lsSet('navState', { rid: 'rtS', at: now - 30e3 }); })()"""
    bad2 = []
    async with async_playwright() as p:
        for th in THEMES:
            for lang in ('ru', 'he', 'en'):
                b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), storage=[['velo:settings', json.dumps(th)]])
                await pg.wait_for_timeout(600); await pg.evaluate(SEEDED); await pg.wait_for_timeout(200)
                await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(1500)
                st = await pg.evaluate("({ db: !!DB.db, ride: Ride.status, n: Ride.track.length })")
                if log['errors'] or not st['db'] or st['ride'] == 'idle' or st['n'] < 300: bad2.append({'th': th, 'lang': lang, 'st': st, 'err': log['errors'][:2]})
                await b.close()
    check('a ride being recorded, an account, a map key, home and own proxy saved — reopened in every look and language: no error, the ride restored', not bad2, bad2[:4])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
