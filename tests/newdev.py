# v173: a new device like the old one. Device A (signed in) downloads an offline map area and roads for offline routes and
# adds an own map file — their LISTS go to the account (offMaps / offRoads / offFiles), what is on A is marked on A only
# (offHave never goes to the account or the backup file). Device B gets the same lists (as the account sync brings them):
# signed in, the «📲 Новое устройство» window opens by itself — what was brought over, location / compass, the maps and roads
# not here yet, the own files to add by hand; «⬇️ Скачать всё» downloads the same tiles and roads (the region keeps its id),
# after which everything is «✓ уже здесь» and the window does not open again; «Не сейчас» is remembered; Settings → Данные
# opens it again; Settings → Офлайн tells «from your other devices»; ru / en / he. Run: python3 tests/newdev.py
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
def overpass(u):   # a small road network for «roads for offline routes»
    nodes = [{'type': 'node', 'id': i, 'lat': 32.08 + i * 0.002, 'lon': 34.87 + i * 0.002} for i in range(1, 7)]
    return {'elements': nodes + [{'type': 'way', 'id': 100, 'nodes': [1, 2, 3, 4, 5, 6], 'tags': {'highway': 'track', 'surface': 'gravel'}}]}
SIGNED = "lsSet('acct', { uid: 'u1', email: 'x@example.com', idToken: 't', refreshToken: 'r', exp: Date.now() + 3600e3 })"
async def main():
    url = serve(9173)
    async with async_playwright() as p:
        # ---- device A
        m = Mocks(); m.overpass = overpass
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m)
        await pg.evaluate(SIGNED + "; lsSet('newdevDone', 1); setBase('ihm_mtb_he'); map.setView([32.09, 34.88], 15, { animate: false }); showTab('profile')"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('#dl-depth [data-z=\"2\"]').click(); document.getElementById('dl-overlay').checked = false; estimateDl()")
        await pg.evaluate("document.getElementById('dl-go').click()"); await pg.wait_for_function("!DL.running && document.getElementById('dl-stat').textContent.startsWith('Готово')", timeout=30000)
        await pg.evaluate("document.getElementById('rg-go').click()"); await pg.wait_for_function("document.getElementById('rg-stat').textContent.startsWith('Готово')", timeout=30000)
        await pg.evaluate("Off.addFile({ id: 'mb1', name: 'Негев 1:50000', size: 120e6 })")
        A = await pg.evaluate("({ maps: Off.maps(), roads: Off.roads(), files: Off.files(), have: Off.have(), ls: (Sync && Sync.lsMap) ? Object.keys(Sync.lsMap()) : null })")
        check('A: the downloaded map area, the roads region and the own file are on the account\'s lists', len(A['maps']) == 1 and A['maps'][0]['n'] > 0 and len(A['roads']) == 1 and len(A['files']) == 1, [len(A['maps']), len(A['roads']), len(A['files'])])
        check('A: they are marked as here on A; that mark never goes to the account', set(A['have']) >= {A['maps'][0]['id'], A['roads'][0]['id'], 'mb1'} and (A['ls'] is None or ('offMaps' in A['ls'] and 'offHave' not in A['ls'] and 'newdevDone' not in A['ls'])), A['ls'] and [k for k in A['ls'] if k.startswith('off')])
        await pg.evaluate("window.__shared = null; navigator.canShare = () => true; navigator.share = async d => { window.__shared = await d.files[0].text(); }; document.getElementById('bk-exp').click()"); await pg.wait_for_timeout(600)
        d = json.loads(await pg.evaluate("window.__shared"))
        check('A: the backup file holds the lists, not this device\'s marks', 'offMaps' in d['ls'] and 'offHave' not in d['ls'], [k for k in d['ls'] if k.startswith('off')])
        await pg.evaluate("Off.addMap({ layer: 'ihm_mtb_he', ov: false, z0: 15, depth: 3, bbox: " + json.dumps(A['maps'][0]['bbox']) + ", n: 40 })")
        check('A: the same area downloaded again is one entry (deeper zoom kept)', len(await pg.evaluate("Off.maps()")) == 1 and await pg.evaluate("Off.maps()[0].depth") == 3)
        check('A: no JS errors', not log['errors'], log['errors'][:3])
        lists = {k: A[k] for k in ('maps', 'roads', 'files')}
        await b.close()
        # ---- device B: the account brought the lists
        m = Mocks(); m.overpass = overpass
        st = [['velo:offMaps', json.dumps([dict(lists['maps'][0], depth=2)])], ['velo:offRoads', json.dumps(lists['roads'])], ['velo:offFiles', json.dumps(lists['files'])]]
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st)
        await pg.evaluate(SIGNED + "; newDevCheck()"); await pg.wait_for_timeout(900)
        r = await pg.evaluate("({ vis: !document.getElementById('ask-newdev').hidden, t: document.getElementById('nd-rows').textContent, all: !document.getElementById('nd-all').hidden, s: document.getElementById('nd-all-s').textContent })")
        check('B signed in: the «Новое устройство» window opens by itself', r['vis'], r)
        check('B: it says what is brought over and what is left: location, compass, 1 map area, the roads region by name, the own file to add by hand', 'Геолокация' in r['t'] and 'Компас' in r['t'] and '1 областей' in r['t'] and lists['roads'][0]['name'] in r['t'] and 'Негев 1:50000' in r['t'] and 'добавьте файлом' in r['t'] and r['all'] and r['s'].startswith('2'), r['t'][:300])
        await pg.evaluate("document.getElementById('nd-all').click()")
        await pg.wait_for_function("document.getElementById('nd-stat').textContent.includes('Всё скачано') || document.getElementById('nd-stat').textContent.includes('не всё')", timeout=40000)
        r = await pg.evaluate("""(async () => { const c = await caches.open('velo-tiles-v1'), urls = tileList(Off.maps()[0]); let n = 0; for (const u of urls) if (await c.match(u)) n++;
          const rm = await DB.all('regionsMeta'); return { stat: document.getElementById('nd-stat').textContent, tiles: [n, urls.length], reg: rm.map(x => x.id), t: document.getElementById('nd-rows').textContent, all: !document.getElementById('nd-all').hidden, done: lsGet('newdevDone', 0) }; })()""")
        check('«⬇️ Скачать всё»: the same map tiles are downloaded on B', r['tiles'][0] == r['tiles'][1] and r['tiles'][1] > 0, r['tiles'])
        check('«⬇️ Скачать всё»: the roads region is downloaded with the same id (offline routes work on B)', lists['roads'][0]['id'] in r['reg'], r['reg'])
        check('after it: «Всё скачано — это устройство готово как прежнее», maps and roads «✓ уже здесь», nothing more to download', 'Всё скачано' in r['stat'] and r['t'].count('уже здесь') == 2 and not r['all'] and r['done'] == 1, [r['stat'], r['t'][:200]])
        await pg.evaluate("document.getElementById('nd-x').click(); newDevCheck()"); await pg.wait_for_timeout(600)
        check('the window does not open again by itself', await pg.evaluate("document.getElementById('ask-newdev').hidden"))
        await pg.evaluate("showTab('profile'); document.getElementById('nd-open').click()"); await pg.wait_for_timeout(500)
        check('Settings → Данные → «📲 Новое устройство» opens it again', await pg.evaluate("!document.getElementById('ask-newdev').hidden"))
        await pg.evaluate("document.getElementById('nd-x').click()")
        check('B: no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- device C: «Не сейчас» remembered; Settings → Офлайн tells about the other devices
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), storage=st[:2])
        await pg.evaluate("navigator.permissions.query = async () => ({ state: 'granted' }); " + SIGNED + "; newDevCheck()"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.getElementById('nd-later').click()"); await pg.wait_for_timeout(300)
        await pg.evaluate("newDevCheck()"); await pg.wait_for_timeout(600)
        r = await pg.evaluate("({ hid: document.getElementById('ask-newdev').hidden, other: document.getElementById('off-other').textContent, vis: !document.getElementById('off-other').hidden })")
        check('«Не сейчас»: not opened again by itself; Settings → Офлайн: «📲 С других ваших устройств: 2 областей · Скачать»', r['hid'] and r['vis'] and 'С других ваших устройств: 2' in r['other'], r)
        check('C: no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- the phone in use (nothing offline missing): not opened by itself even without a position yet
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate("navigator.permissions.query = async () => ({ state: 'prompt' }); " + SIGNED + "; newDevCheck()"); await pg.wait_for_timeout(700)
        check('a device with nothing offline missing: the window does not open by itself (permissions alone are no reason)', await pg.evaluate("document.getElementById('ask-newdev').hidden"))
        await b.close()
        for lang, words in (('en', ['📲 New device', 'Offline maps as on the other device']), ('he', ['📲 מכשיר חדש', 'מפות אופליין כמו במכשיר הקודם'])):
            b, ctx, pg, log = await open_app(p, url + f'?lang={lang}', Mocks(), storage=st)
            await pg.evaluate(SIGNED + "; newDevOpen()"); await pg.wait_for_timeout(700)
            t = await pg.evaluate("document.querySelector('#ask-newdev h2').textContent + ' | ' + document.getElementById('nd-rows').textContent")
            check(f'{lang}: translated', all(w in t for w in words) and not log['errors'], [t[:160], log['errors'][:2]])
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
