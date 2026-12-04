# v190 (sharing a route): a friend who opens a route link sees it at once — no splash, the route on the map with its numbers and
# «Поехали», «🧭 Google Maps», «📎 GPX» (and it is kept in «Мои маршруты»); the window «Поделиться» leads with «📤 Картинка и
# ссылка», Google Maps navigation and the GPX file are buttons of their own; the map card has «📤 Поделиться»; «🎬 Видео пролёта»
# of a planned route (the window and the card): the 3D fly-over filmed with the route's name, sent as a video file.
# Run: python3 tests/v190.py
import asyncio, sys, os, json, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
HERE = os.path.dirname(os.path.abspath(__file__))
ROUTE = [[32.09 + i * 0.0003, 34.88 + (i // 25) * 0.002, 40 + i * 0.5] for i in range(80)]
# the MapLibre stub and the style of tests/flyvideo.py (read from it, the file itself is not run)
import ast
_fv = ast.parse(open(os.path.join(HERE, 'flyvideo.py'), encoding='utf-8').read())
_ns = {'json': json}
for _n in _fv.body:
    if isinstance(_n, ast.Assign) and _n.targets[0].id in ('STUB', 'STYLE'): exec(compile(ast.Module([_n], []), 'flyvideo', 'exec'), _ns)
STUB, STYLE = _ns['STUB'], _ns['STYLE']
VIS = "(k => { const e = document.getElementById(k); return !!(e && e.offsetHeight && !e.closest('[hidden]')); })"
TRAP = """window.__opened = []; window.__shared = null; HTMLAnchorElement.prototype.click = function () { window.__opened.push(this.href + '|' + (this.download || '')); };
  navigator.canShare = () => false; navigator.share = d => { window.__shared = { text: d.text, files: (d.files || []).map(f => f.name) }; return Promise.resolve(); }; 0"""
async def main():
    url = serve(9190)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        link = await pg.evaluate(f"routeLink('Кольцо друга', {json.dumps(ROUTE)})")
        # ---- 2. the share window
        await pg.evaluate(TRAP)
        await pg.evaluate(f"openShare({{ name: 'Кольцо друга', coords: {json.dumps(ROUTE)} }})"); await pg.wait_for_timeout(600)
        r = await pg.evaluate("[...document.querySelectorAll('#ask-share button')].filter(b => b.offsetHeight).map(b => b.id)")
        check('2. «Поделиться»: «📤 Картинка и ссылка» first, then WhatsApp, Google Maps, GPX, copy, close', [x for x in r if x != 'sh-video'][:4] == ['sh-send', 'sh-wa', 'sh-gm', 'sh-gpx'] and 'sh-copy' in r, r)
        t = await pg.evaluate("[document.querySelector('#sh-send b').textContent, document.getElementById('sh-gm').textContent, document.getElementById('sh-gpx').textContent]")
        check('2b. the labels: «📤 Картинка и ссылка»; Google Maps «для дорог; на тропах … иначе»; «📎 Файл GPX»', t[0] == '📤 Картинка и ссылка' and 'Для дорог' in t[1] and 'на тропах' in t[1] and '📎 Файл GPX' in t[2], t)
        await pg.click('#sh-gm'); await pg.wait_for_timeout(300)
        sh = await pg.evaluate("window.__shared")
        check('2c. «🧭 Навигация в Google Maps»: a short message — the name and the Google Maps bicycle link only', sh and sh['text'].startswith('Кольцо друга\n🧭') and 'google.com/maps/dir' in sh['text'] and 'travelmode=bicycling' in sh['text'] and '#share&' not in sh['text'], sh)
        await pg.evaluate("navigator.share = undefined; window.__opened = []")
        await pg.click('#sh-gm'); await pg.wait_for_timeout(300)
        o = await pg.evaluate("window.__opened")
        check('2d. no share menu on the phone: WhatsApp with that message', o and o[0].startswith('https://wa.me/?text=') and 'google.com/maps' in urllib.parse.unquote(o[0]), o)
        await pg.evaluate("window.__opened = []"); await pg.click('#sh-gpx'); await pg.wait_for_timeout(500)
        o = await pg.evaluate("window.__opened")
        check('2e. «📎 Файл GPX»: the file saved', any(x.endswith('.gpx') for x in o), o)
        await pg.click('#sh-x')
        # ---- 3. «📤 Поделиться» on the map card
        await pg.evaluate(f"routeView({{ kind: 'mine', name: 'Кольцо друга', line: {json.dumps(ROUTE)} }}, null, null)"); await pg.wait_for_timeout(500)
        r = await pg.evaluate(f"[{VIS}('nr-pv-share'), {VIS}('nr-pv-gm'), {VIS}('nr-pv-gpx')]")
        check('3. the map card: «📤 Поделиться» (Google Maps / GPX only for a route from a link)', r == [True, False, False], r)
        await pg.click('#nr-pv-share'); await pg.wait_for_timeout(500)
        check('3b. it opens «Поделиться» with this route', await pg.evaluate("!document.getElementById('ask-share').hidden && SH.r && SH.r.name === 'Кольцо друга'"))
        top = await pg.evaluate("(() => { const r = document.querySelector('#ask-share .box').getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.bottom - 20); return !!(e && e.closest('#ask-share')); })()")
        check('3c. the window lies above the card (the card does not cover its buttons)', top)
        await pg.click('#sh-x'); await pg.evaluate("nearPvClose()")
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 1. the friend opens the link on a fresh phone
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks())
        await pg.evaluate(TRAP)
        await pg.evaluate(f"location.hash = {json.dumps('#' + link.split('#', 1)[1])}"); await pg.wait_for_timeout(2500)
        r = await pg.evaluate(f"({{ card: {VIS}('nr-pv'), t: document.getElementById('nr-pv-t').textContent, b: [{VIS}('nr-pv-go'), {VIS}('nr-pv-gm'), {VIS}('nr-pv-gpx'), {VIS}('nr-pv-share')], km: document.getElementById('nr-pv-km').textContent }})")
        n = await pg.evaluate("DB.all('routes').then(r => r.length)")
        check('1. the friend: the route on the map with its card and numbers (not the data page), kept in «Мои маршруты»', r['card'] and r['t'] == 'Кольцо друга' and r['km'] and n == 1, [r, n])
        check('1b. «Поехали», «🧭 Google Maps», «📎 GPX», «📤 Поделиться» on it', r['b'] == [True, True, True, True], r['b'])
        await pg.click('#nr-pv-gm'); await pg.wait_for_timeout(300)
        o = await pg.evaluate("window.__opened")
        check('1c. «🧭 Google Maps» opens the Google Maps bicycle directions', o and o[0].startswith('https://www.google.com/maps/dir/') and 'travelmode=bicycling' in o[0], o)
        await pg.evaluate("window.__opened = []"); await pg.click('#nr-pv-gpx'); await pg.wait_for_timeout(500)
        check('1d. «📎 GPX» saves the file', any(x.endswith('.gpx') for x in await pg.evaluate("window.__opened")))
        await pg.click('#nr-pv-go'); await pg.wait_for_timeout(1200)
        check('1e. «Поехали»: our navigation on this route', await pg.evaluate("!!(Nav.route && Nav.route.name === 'Кольцо друга') || !document.getElementById('ask-join').hidden || !document.getElementById('ask-pre').hidden"))
        check('no JS errors (friend)', not log['errors'], log['errors'][:3])
        await b.close()
        # ---- 4. the fly-over video of a planned route
        m = Mocks(); m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.js'] = (STUB, 'application/javascript'); m.pages['maplibre-gl@5.24.0/dist/maplibre-gl.css'] = ('', 'text/css')
        m.pages['tiles.openfreemap.org/styles/liberty'] = (STYLE, 'application/json')
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', m)
        await pg.evaluate("hasWebGL = () => true; window.__shared = []; navigator.canShare = () => true; navigator.share = d => { window.__shared.push({ n: d.files[0].name, s: d.files[0].size, ty: d.files[0].type }); return Promise.resolve(); }; 0")
        await pg.evaluate(f"routeView({{ kind: 'mine', name: 'Кольцо друга', line: {json.dumps(ROUTE)} }}, null, null)"); await pg.wait_for_timeout(500)
        check('4. the map card: «🎬 Видео»', await pg.evaluate(f"{VIS}('nr-pv-video')"))
        await pg.evaluate(f"openShare({{ name: 'Кольцо друга', coords: {json.dumps(ROUTE)} }})"); await pg.wait_for_timeout(500)
        check('4b. the share window: «🎬 Видео пролёта»', await pg.evaluate(f"{VIS}('sh-video')"))
        await pg.click('#sh-video')
        await pg.wait_for_function("VREC.cur && V3.fx && V3.fx.rec", timeout=12000); await pg.wait_for_timeout(1500)
        r = await pg.evaluate("({ sh: document.getElementById('ask-share').hidden, card: getComputedStyle(document.getElementById('nr-pv')).visibility, route: !!(VREC.cur.r && VREC.cur.r.route), w: VREC.cur.out.width })")
        check('4c. filming the route: the share window closed, the map card out of the way, 720 px wide', r['sh'] and r['card'] == 'hidden' and r['route'] and r['w'] == 720, r)
        await pg.evaluate("V3.fx.d = V3.fx.P.total - 30")
        await pg.wait_for_function("!document.getElementById('ask-vrec').hidden", timeout=30000)
        st = await pg.evaluate("({ name: VREC.last.name, size: VREC.last.blob.size })")
        check('4d. «🎬 Видео готово»: the file named after the route', st['name'].startswith('Кольцо друга.') and st['size'] > 2000, st)
        await pg.click('#vr-send'); await pg.wait_for_timeout(400)
        sh = await pg.evaluate("window.__shared")
        check('4e. «📤 Отправить видео» — the share menu gets the video', len(sh) == 1 and sh[0]['ty'].startswith('video/'), sh)
        await pg.evaluate("document.getElementById('ask-vrec').hidden = true; close3D()"); await pg.wait_for_timeout(300)
        check('4f. 3D closed: the map card back', await pg.evaluate("getComputedStyle(document.getElementById('nr-pv')).visibility") == 'visible')
        check('no JS errors (video)', not log['errors'], log['errors'][:3])
        await b.close()
        src = open(os.path.join(HERE, '..', 'dima', 'index.html'), encoding='utf-8').read()
        check('1f. no splash for a route link', "/^#share&/.test(location.hash)" in src)
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
