# v182 (audit 5): the map libraries loaded at every start (Leaflet JS + CSS, leaflet-rotate) carry an integrity hash (SRI):
# a changed file from the CDN is refused instead of running with the app's data and keys. The service worker moved to a new
# libraries cache (velo-libs-v2): an old opaque copy cannot pass that check, a readable one is carried over (offline starts
# keep working), and an opaque copy never answers a request that checks integrity.
# The page is served unmodified (not through harness.app_html, which swaps the CDN tags for local sources).
# Run: python3 tests/v182.py
import asyncio, sys, os, re, base64, hashlib, http.server, threading, functools
os.environ.setdefault('PW_EXPERIMENTAL_SERVICE_WORKER_NETWORK_EVENTS', '1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import ensure_libs, launch, LIBS, APP, WEBKIT
from playwright.async_api import async_playwright
RES = []
def check(name, ok, info=''):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info != '' else ''), flush=True)

CDN = 'https://cdn.jsdelivr.net/npm/'
U_JS, U_CSS, U_ROT = CDN + 'leaflet@1.9.4/dist/leaflet.js', CDN + 'leaflet@1.9.4/dist/leaflet.css', CDN + 'leaflet-rotate@0.2.8/dist/leaflet-rotate.js'
# Leaflet's own install page gives this hash for this jsdelivr address (the built file is not in the Leaflet sources)
LEAFLET_JS_SRI = 'sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo='
def sri(b): return 'sha256-' + base64.b64encode(hashlib.sha256(b).digest()).decode()

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(s, *a): pass
    def end_headers(s): s.send_header('Cache-Control', 'no-store'); super().end_headers()
def serve_raw():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=APP))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}/'

async def main():
    ensure_libs()
    css = open(os.path.join(LIBS, 'leaflet-src/dist/leaflet.css'), 'rb').read()
    rot = open(os.path.join(LIBS, 'lr/dist/leaflet-rotate.js'), 'rb').read()
    html = open(os.path.join(APP, 'index.html'), encoding='utf-8').read()

    # ---- the tags ----
    def tag(url):
        m = re.search(r'<(?:script|link)[^>]*(?:src|href)="' + re.escape(url) + r'"[^>]*>', html); return m.group(0) if m else ''
    t_js, t_css, t_rot = tag(U_JS), tag(U_CSS), tag(U_ROT)
    for nm, t in (('leaflet.js', t_js), ('leaflet.css', t_css), ('leaflet-rotate.js', t_rot)):
        check(f'{nm}: integrity and crossorigin="anonymous" on the tag', 'integrity="sha256-' in t and 'crossorigin="anonymous"' in t, t[:160])
    hv = lambda t: (re.search(r'integrity="([^"]+)"', t) or [None, None])[1]
    check('leaflet.js: the hash Leaflet publishes for this address', hv(t_js) == LEAFLET_JS_SRI, hv(t_js))
    check('leaflet.css: the hash of Leaflet 1.9.4 (computed from the sources)', hv(t_css) == sri(css), (hv(t_css), sri(css)))
    check('leaflet-rotate.js: the hash of 0.2.8 (computed from the sources)', hv(t_rot) == sri(rot), (hv(t_rot), sri(rot)))

    base = serve_raw()
    async with async_playwright() as p:
        # ---- a changed file from the CDN is refused; the app says the map library did not load ----
        for case in ('leaflet.js changed', 'leaflet-rotate.js changed'):
            b, ctx = await launch(p, viewport={'width': 390, 'height': 844}, service_workers='block')
            def mk(case):   # (a route handler with two parameters gets the request as the second one — so a closure)
                async def cdn(route):
                    u = route.request.url.split('?')[0]; h = {'Access-Control-Allow-Origin': '*'}
                    if u == U_JS: return await route.fulfill(body='window.L = { tampered: true };', content_type='application/javascript', headers=h)
                    if u == U_CSS: return await route.fulfill(body=css, content_type='text/css', headers=h)
                    if u == U_ROT:
                        body = rot + b'\nwindow.__rotTampered = true;' if case.startswith('leaflet-rotate') else rot
                        return await route.fulfill(body=body, content_type='application/javascript', headers=h)
                    if u.startswith(base): return await route.continue_()
                    return await route.abort()
                return cdn
            await ctx.route('**/*', mk(case))
            pg = await ctx.new_page(); errs = []; cons = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.on('console', lambda m: cons.append(m.text))
            await pg.goto(base + 'index.html?nosplash&lang=ru', wait_until='domcontentloaded', timeout=30000); await pg.wait_for_timeout(2500)
            st = await pg.evaluate("""() => ({ L: typeof window.L, tampered: !!(window.L && window.L.tampered), rotT: !!window.__rotTampered,
              why: (document.getElementById('nojs-why') || {}).textContent || '', fail: !!window.__veloLibFail,
              css: [...document.styleSheets].some(s => { try { return s.href && s.href.includes('leaflet.css') && s.cssRules.length > 50; } catch { return false; } }) })""")
            integ = [c for c in cons if 'integrity' in c.lower()]
            if case.startswith('leaflet.js'):
                check(f'{case}: refused, the changed code did not run', st['L'] == 'undefined' and not st['tampered'], st)
                check(f'{case}: the browser names the integrity check', any('leaflet.js' in c for c in integ), integ[:2])
                check(f'{case}: the app says the map library did not load', st['fail'] and 'библиотека карт' in st['why'], st['why'][:80])
                check(f'{case}: leaflet.css with the right hash is applied', st['css'], st)
                check(f'{case}: leaflet-rotate.js with the right hash ran (it needs Leaflet: «L is not defined»)', any("'L'" in e or 'L is not defined' in e or "Can't find variable: L" in e for e in errs), errs[:2])
            else:
                check(f'{case}: refused, the changed code did not run', not st['rotT'], st)
                check(f'{case}: the browser names the integrity check', any('leaflet-rotate' in c for c in integ), integ[:2])
            await b.close()

        # ---- the service worker: the new libraries cache ----
        if WEBKIT:
            print('(service worker part: Chromium only — Playwright routes service worker requests only there)')
        else:
            b, ctx = await launch(p, viewport={'width': 390, 'height': 844}, service_workers='allow')
            hits = {}
            async def net(route):
                u = route.request.url.split('?')[0]; hits[u] = hits.get(u, 0) + 1; h = {'Access-Control-Allow-Origin': '*'}
                if u == U_CSS: return await route.fulfill(body=css, content_type='text/css', headers=h)
                if u == U_ROT: return await route.fulfill(body=rot, content_type='application/javascript', headers=h)
                if u.startswith(CDN): return await route.fulfill(body='/* lib */', content_type='application/javascript', headers=h)
                if u.startswith(base): return await route.continue_()
                return await route.abort()
            await ctx.route('**/*', net)
            pg = await ctx.new_page()
            await pg.goto(base + 'version.json', timeout=20000)
            # the phone before v182: leaflet-rotate readable (cors), leaflet.js opaque (a page request without crossorigin)
            await pg.evaluate("""async ([js, rot]) => { const c = await caches.open('velo-libs-v1');
              await c.put(rot, await fetch(rot, { mode: 'cors' })); await c.put(js, await fetch(js, { mode: 'no-cors' })); }""", [U_JS, U_ROT])
            before = dict(hits)
            await pg.evaluate("navigator.serviceWorker.register('./sw.js', { scope: './' })")
            await pg.wait_for_function("navigator.serviceWorker.ready.then(r => !!r.active)", timeout=20000)
            await pg.wait_for_function("caches.keys().then(k => !k.includes('velo-libs-v1'))", timeout=10000)
            keys = await pg.evaluate("caches.keys()")
            check('the old libraries cache is removed, the new one is there', 'velo-libs-v2' in keys and 'velo-libs-v1' not in keys, keys)
            ty = await pg.evaluate("""async ([js, rot]) => { const c = await caches.open('velo-libs-v2');
              const a = await c.match(js), r = await c.match(rot); return { js: a && a.type, rot: r && r.type, rotLen: r ? (await r.arrayBuffer()).byteLength : 0 }; }""", [U_JS, U_ROT])
            check('a readable copy is carried over without the network (offline starts keep working)', ty['rot'] in ('cors', 'basic', 'default') and ty['rotLen'] == len(rot) and hits.get(U_ROT, 0) == before.get(U_ROT, 0), (ty, hits.get(U_ROT), before.get(U_ROT)))
            check('the opaque copy is not carried over: a fresh readable one from the network', ty['js'] == 'cors' and hits.get(U_JS, 0) > before.get(U_JS, 0), (ty, hits.get(U_JS), before.get(U_JS)))
            # an opaque copy in the new cache (e.g. saved by a request without crossorigin) never answers a crossorigin request
            await pg.reload(); await pg.wait_for_function("!!navigator.serviceWorker.controller", timeout=10000)
            await pg.evaluate("""async js => { const c = await caches.open('velo-libs-v2'); await c.put(js, await fetch(js + '?x', { mode: 'no-cors' })); }""", U_JS)
            n0 = hits.get(U_JS, 0)
            r = await pg.evaluate("""async js => { const c = await caches.open('velo-libs-v2'), was = (await c.match(js)).type;
              const res = await fetch(js, { mode: 'cors' }); await new Promise(z => setTimeout(z, 300)); return { was, got: res.type, now: (await c.match(js)).type }; }""", U_JS)
            check('an opaque copy does not answer a crossorigin request: the network, and the copy becomes readable', r['was'] == 'opaque' and r['got'] == 'cors' and r['now'] == 'cors' and hits.get(U_JS, 0) > n0, (r, n0, hits.get(U_JS)))
            await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
