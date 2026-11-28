# v161: «tails» out of built loops. A loop is routed through points on a circle; a point off the roads made the router ride to the
# nearest way and straight back the same way. Now such out-and-back stretches (the very same line, ≥ 30 m) are cut at the fork:
# in the route generator and in «Кольцо от меня» (whose points move onto the line, so building it again makes no tail).
# A real switchback (parallel legs a few metres apart) and a tiny dead end are left alone. Run: python3 tests/spurs.py
import asyncio, sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
LAT0, LON0 = 32.09, 34.88
# lines built in the page (metres → degrees there): a 1 km square loop, tails, a switchback
LIB = """(() => {
  const KX = 111320 * Math.cos(32.09 * Math.PI / 180), KY = 110540, P = (n, e) => [32.09 + n / KY, 34.88 + e / KX, 30];
  const seg = (a, b, step = 10) => { const out = [], d = Math.hypot(b[0] - a[0], b[1] - a[1]), k = Math.max(1, Math.round(d / step)); for (let i = 0; i < k; i++) out.push(P(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k)); return out; };
  const path = pts => { let out = []; for (let i = 1; i < pts.length; i++) out = out.concat(seg(pts[i - 1], pts[i])); out.push(P(...pts[pts.length - 1])); return out; };
  // a tail: from a point on the way, out to the tip and back along the very same points
  const tail = (at, tip) => { const go = seg(at, tip); return go.concat([P(...tip)], go.slice(1).reverse()); };
  const square = (tails) => { let out = []; const corners = [[0, 0], [0, 1000], [1000, 1000], [1000, 0], [0, 0]];
    for (let i = 1; i < corners.length; i++) { const a = corners[i - 1], b = corners[i];
      if (tails[i]) { const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; out = out.concat(seg(a, m), tail(m, tails[i])); out = out.concat(seg(m, b)); } else out = out.concat(seg(a, b)); }
    out.push(P(0, 0)); return out; };
  window.__T = { P, seg, path, tail, square, KX, KY };
})()"""
FAR = """(c => { const sq = __T.square({}); let worst = 0; for (const q of c) { let b = Infinity; for (const p of sq) b = Math.min(b, hav(p, q)); worst = Math.max(worst, b); } return Math.round(worst); })"""
async def main():
    url = serve(9151)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url + '?lang=ru', Mocks(), geo=(LAT0, LON0))
        await pg.wait_for_timeout(1200); await pg.evaluate(LIB)
        r = await pg.evaluate(f"""(() => {{ const c = __T.square({{ 2: [800, 500] }}), r = cutSpurs(c);   // a 300 m tail into the square from its east side
          return {{ cut: r.cut, before: Math.round(cumDist(c).pop()), after: Math.round(cumDist(r.coords).pop()), far: ({FAR})(r.coords), farBefore: ({FAR})(c) }}; }})()""")
        check('1.1 a 300 m tail is cut at the fork; the loop stays whole', r['cut'] == 1 and r['farBefore'] > 250 and r['far'] <= 5 and abs(r['after'] - 4000) <= 15 and r['before'] - r['after'] > 550, r)
        r = await pg.evaluate("(() => { const c = __T.square({ 1: [-250, 500], 3: [500, 1300] }), r = cutSpurs(c); return { cut: r.cut, after: Math.round(cumDist(r.coords).pop()) }; })()")
        check('1.2 two tails: both cut', r['cut'] == 2 and abs(r['after'] - 4000) <= 20, r)
        # a switchback: legs 8 m apart, U-turns at the ends — a real trail, not a tail
        r = await pg.evaluate("""(() => { const pts = [[0, 0]]; for (let i = 0; i < 6; i++) { pts.push([i * 8, i % 2 ? 0 : 200]); pts.push([(i + 1) * 8, i % 2 ? 0 : 200]); } pts.push([60, 400]); const c = __T.path(pts), r = cutSpurs(c);
          return { cut: r.cut, same: r.coords.length === c.length }; })()""")
        check('1.3 a switchback (legs 8 m apart) is left alone', r['cut'] == 0 and r['same'], r)
        r = await pg.evaluate("(() => { const c = __T.square({ 2: [500, 1020] }), r = cutSpurs(c); return { cut: r.cut }; })()")
        check('1.4 a tiny dead end (20 m) is left alone', r['cut'] == 0, r)
        r = await pg.evaluate("(() => { const c = __T.square({}), r = cutSpurs(c); return { cut: r.cut, same: r.coords.length === c.length }; })()")
        check('1.5 a loop with no tail is not changed', r['cut'] == 0 and r['same'], r)
        # the generator: whatever the router gives back, its tails are cut (the router here answers a square with a tail)
        await pg.evaluate("window.__rv = routeVia; routeVia = async () => ({ coords: __T.square({ 2: [800, 500] }), ascent: 40, osrmSteps: [{ x: 1 }], engine: 'test' }); 0")
        r = await pg.evaluate(f"""(async () => {{ const best = await genLoopAt([32.09, 34.88], 0, 4000, curOpts());
          return {{ len: Math.round(best.len), far: ({FAR})(best.coords), steps: best.osrmSteps, spurs: best.spurs }}; }})()""")
        check('2.1 route generator: the loop comes without its tail (length counted without it, the router’s turn list dropped)', r['far'] <= 5 and abs(r['len'] - 4000) <= 15 and r['steps'] is None and r['spurs'] == 1, r)
        # «Кольцо от меня»: the line without the tail, and its points moved onto the line
        await pg.evaluate("showTab('routes'); routeSeg('plan'); document.getElementById('pl-fromgps').checked = true; document.getElementById('pl-loop-km').value = 4; 0")
        await pg.evaluate("buildLoop()"); await pg.wait_for_function("Plan.cand && Plan.cand.coords", timeout=15000); await pg.wait_for_timeout(300)
        r = await pg.evaluate(f"""(() => {{ const c = Plan.cand.coords, onLine = Plan.wps.map(w => Math.round(Math.min(...c.map(q => hav(w.ll, q)))));
          return {{ far: ({FAR})(c), wpsOnLine: onLine }}; }})()""")
        check('3.1 «Кольцо от меня»: no tail, and the loop’s points lie on the line (building it again makes no tail)', r['far'] <= 5 and all(d <= 5 for d in r['wpsOnLine']), r)
        await pg.evaluate("routeVia = window.__rv; 0")
        check('no JS errors', not log['errors'], log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
