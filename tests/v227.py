# v227 — five fixes of the audit of build 226. D-01: the trail server is silent → the way to the route, «Кольцом», another transport, a stop and a
# place by voice are ready in seconds from the second server (90–180 s before). D-02: one damaged item of the account does not stop the sync of the
# others. D-03: a tap on the voice language listens in it at once. D-04: a late refusal of the server does not touch another navigation. D-05: a
# command the app does not have is not looked for as a place, and a bare place name does not replace the route without a question.
# Run: python3 tests/v227.py [hang quick unlock dead late lang words swap sync]
import asyncio, base64, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from account import Firebase, phone, synced
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + ('' if ok else f' — {info}'), flush=True)
RT = "{ name: 'R', coords: Array.from({ length: 80 }, (_, i) => [32.12 + i * 2e-4, 34.88 + i * 1e-4, 50]), opts: { bike: 'xc', terrain: 'mixed', engine: 'auto', mode: 'bike' }, noAsk: true }"
TOAST = "document.getElementById('toast').textContent"

class Srv(Mocks):   # hung — BRouter keeps silent; dead — the second server too; no — both refuse, after a while
    hung = dead = no = False; wait = 0
    async def handle(s, route):
        u = route.request.url; br = 'brouter.de' in u; os2 = 'routing.openstreetmap.de' in u
        try:
            if br or os2: s.calls.append(u)
            if s.no and (br or os2): await asyncio.sleep(s.wait); return await route.abort('failed')
            if (br and s.hung) or (os2 and s.dead): await asyncio.sleep(60); return
            return await super().handle(route)
        except Exception: pass
async def opened(p, port, m=None, script=None, **o):
    m = m or Srv(); b, ctx, pg, log = await open_app(p, serve(port), m, **o)
    if script: await ctx.add_init_script(script); await pg.reload(); await pg.wait_for_function('window.__appReady === true')
    await pg.wait_for_function('!!GPS.fix'); return m, b, ctx, pg, log
TIMED = "async js => { const a = Nav.route, t = performance.now(); let e = ''; try { await eval(js); } catch (x) { e = String(x.message || x); } const R = Nav.route; return { s: Math.round((performance.now() - t) / 100) / 10, changed: !!R && R !== a, name: R && R.name, rejoining: Nav.rejoining, err: e, toast: " + TOAST + " }; }"

async def hang(p):
    m, b, ctx, pg, log = await opened(p, 9611)
    for nm, js, top, word in (('the way to the route', 'Nav.joinNearest()', 7, 'запасной сервер'), ('the way to its start', 'Nav.routeToStart()', 7, 'запасной сервер'), ('to the start and back', 'Nav.routeHere()', 7, 'запасной сервер'),
                              ('on foot instead of the bike', "remodeRoute('foot')", 7, None), ('«Кольцом»', "navReturn('loop')", 16, None), ('a new stop', "addStop({ name: 'S', ll: [32.125, 34.9] })", 7, 'запасной сервер'), ('the start moved aside', "Nav.startFrom([32.13, 34.9])", 7, 'запасной сервер')):
        m.hung = False; await pg.evaluate(f"document.querySelectorAll('.ask').forEach(a => a.hidden = true); setMode('bike'); Nav.set({RT}); 0"); await pg.wait_for_timeout(300); m.hung = True
        r = await pg.evaluate(TIMED, js)
        check(f'1.1 BRouter silent, {nm}: ready within {top} s', r['changed'] and r['s'] < top and not r['err'] and not r['rejoining'] and (not word or word in r['toast']), r)
    await b.close()
async def quick(p):
    m, b, ctx, pg, log = await opened(p, 9612); await pg.evaluate(f"Nav.set({RT}); 0"); m.calls.clear()
    r = await pg.evaluate(TIMED, 'Nav.joinNearest()'); check('1.2 BRouter answers: the second server is not asked', r['changed'] and any('brouter.de' in c for c in m.calls) and not any('routing.openstreetmap' in c for c in m.calls), (r, m.calls))
    # an engine picked by hand is not swapped for another; its silence ends too
    await pg.evaluate("window.__p = pause; 0"); m.hung = True; m.calls.clear()
    r = await pg.evaluate("Promise.race([routeSoon([[32.09, 34.88], [32.12, 34.9]], { bike: 'xc', terrain: 'mixed', engine: 'brouter', mode: 'bike' }, { cap: 6000 }).then(() => 'route', e => e.message), new Promise(r => setTimeout(() => r('waits'), 9000))])")
    check('1.3 BRouter picked by hand: not replaced, and not waited for without end', r == 'сервер маршрутов не отвечает' and not any('routing.openstreetmap' in c for c in m.calls), (r, m.calls)); await b.close()
SAYS = "(() => { const L = window.__ph = [], ss = { speaking: false, pending: false, paused: false, getVoices: () => [], cancel() { ss.speaking = false; }, pause() {}, resume() {}, speak(u) { L.push(u.text); ss.speaking = true; } }; Object.defineProperty(window, 'speechSynthesis', { value: ss, configurable: true }); Object.defineProperty(navigator, 'userActivation', { value: { get isActive() { return !!window.__tap; } }, configurable: true }); })()"   # a command of the test counts as a tap, so it is told by hand
async def unlock(p):
    m, b, ctx, pg, log = await opened(p, 9620, script=SAYS)
    await pg.evaluate(f"window.__ph.length = 0; Nav.set({RT}); say('фраза'); Nav.set({RT}); Nav.set({RT}); 0"); r = await pg.evaluate('__ph')
    check('6.1 a route set without a tap or while the voice speaks: no empty phrase for the browser (it stopped the page in WebKit)', '' not in r and 'фраза' in r, r)
    await pg.evaluate("window.__ph.length = 0; window.__tap = true; speechSynthesis.speaking = false; const t = document.createElement('button'); t.id = 'tt'; t.style.cssText = 'position:fixed;left:0;top:0;width:90px;height:90px;z-index:99999'; t.onclick = () => unlockSpeech(); document.body.append(t); 0"); await pg.click('#tt'); r = await pg.evaluate('__ph'); check('6.2 a tap still wakes the voice (iPhone needs it once)', r == [''], r); await b.close()
async def dead(p):
    m, b, ctx, pg, log = await opened(p, 9613); await pg.evaluate(f"Nav.set({RT}); 0"); m.hung = m.dead = True
    r = await pg.evaluate(TIMED, 'Nav.joinNearest()'); check('1.4 both servers silent: said within 20 s, the route stays, a new try is possible', not r['changed'] and r['s'] < 20 and 'Не удалось построить путь до маршрута' in r['toast'] and not r['rejoining'], r)
    check('1.5 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

async def late(p):
    m, b, ctx, pg, log = await opened(p, 9614); m.no = True; m.wait = 1
    await pg.evaluate("window.__un = []; window.addEventListener('unhandledrejection', e => __un.push(String(e.reason && e.reason.stack || e.reason).slice(0, 300))); 0")
    for js in ('Nav.joinNearest()', 'Nav.routeToStart()', 'Nav.routeHere()', "remodeRoute('foot')", "navReturn('loop')"):
        for nm, then in (('the navigation is stopped', 'Nav.stop()'), ('another route is started', f"Nav.set({{ ...{RT}, name: 'B' }})")):
            r = await pg.evaluate("async a => { document.querySelectorAll('.ask').forEach(x => x.hidden = true); Nav.set(" + RT + "); await pause(100); const p = Promise.resolve(eval(a[0])).catch(e => { __un.push(String(e)); }); await pause(200); eval(a[1]); Nav.declined = false; const t = document.getElementById('toast'); t.textContent = ''; await p; await pause(50); return { name: Nav.route && Nav.route.name, declined: !!Nav.declined, toast: t.textContent, un: __un.splice(0) }; }", [js, then])
            check(f'4.1 {js}, meanwhile {nm}: the late refusal says and changes nothing', r['name'] == (None if 'stop' in then else 'B') and not r['declined'] and 'Не удалось' not in r['toast'] and 'Не получилось' not in r['toast'] and not r['un'], r)
    check('4.2 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

SRF = '''window.__sr = []; window.__hears = null;
class FSR { start() { const me = this; window.__sr.push(this.lang); setTimeout(() => { if (!me._ab && me.onaudiostart) me.onaudiostart(); }, 30);
  setTimeout(() => { if (me._ab || !window.__hears) return; const res = [{ transcript: window.__hears, confidence: .9 }]; window.__hears = null; res.isFinal = true; me.onresult && me.onresult({ resultIndex: 0, results: [res] }); me.onend && me.onend(); }, 200); }
  abort() { this._ab = true; setTimeout(() => this.onend && this.onend(), 50); } stop() { this.abort(); } }
window.webkitSpeechRecognition = window.SpeechRecognition = FSR;'''
async def lang(p):
    async def one(k, nm, hears, ask):
        class M(Srv):
            slow = 0
            async def handle(s, route):
                u = route.request.url
                if s.slow and re.search('nominatim|photon|overpass|generativelanguage', u): await asyncio.sleep(s.slow)
                return await super().handle(route)
        m = M(); extra = ''
        if k == 2: extra = "localStorage.setItem('velobanda-ai-key', 'k');"; m.gemini = lambda u, h, b: (200, {'candidates': [{'content': {'parts': [{'text': '{"say":"Не понял","actions":[]}'}]}}]})
        _, b, ctx, pg, log = await opened(p, 9620 + k, m, SRF + extra); m.slow = 4 if hears else 0
        if hears: await pg.evaluate("t => { window.__hears = t; }", hears)
        await pg.click('#t-mic'); await pg.wait_for_timeout(1500); await pg.click('#vc-langs [data-l="he"]'); await pg.wait_for_timeout(1500)
        r = await pg.evaluate("({ sr: __sr, on: Voice.listening, st: document.getElementById('vc-st').textContent })")
        check(f'3.1 {nm}: a tap on «עב» listens in Hebrew at once', r['on'] and r['sr'][-1] == 'he-IL', r)
        if hears:
            await pg.wait_for_timeout(5500); q = await pg.evaluate("({ route: !!Nav.route, st: document.getElementById('vc-st').textContent, on: Voice.listening })")
            check(f'3.2 {nm}: the mistaken command comes to nothing', not q['route'] and q['on'] and q['st'] == r['st'], (r, q))
        check(f'3.3 {nm}: no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    await asyncio.gather(one(0, 'while listening', None, 0), one(1, 'while a place is being searched', 'поехали лятрун ма зе', 0)); await asyncio.gather(one(2, 'while the AI helper thinks', 'са ле латрун', 0), one(3, 'while «где вода?» is being looked up', 'где вода', 0))

OK = {'поехали домой': 'home', 'домой': 'home', 'Останови навигацию': 'stopnav', 'не останавливай навигацию': 'neg', 'не надо домой': 'neg', 'не хочу домой': 'neg', 'отмена': 'cancel', 'стоп': 'cancel', 'где вода?': 'ask', 'что дальше': 'ask', 'сколько осталось': 'ask', 'кольцо 30 км на север': 'gen',
      'поехали в Латрун': 'place', 'Латрун': 'place', 'הביתה': 'home', 'סע הביתה': 'home', 'עצור ניווט': 'stopnav', 'לא': 'neg', 'סע לתל אביב': 'place', 'go home': 'home', 'stop navigation': 'stopnav', "don't go home": 'neg', 'запомни дом': 'sethome', '32.1, 34.8': 'point', 'веди к улице Герцль 5': 'place',
      'поехали на улицу Поездки': 'place', 'Старт-Ап Нейшн': 'place', 'Пауза кафе': 'place', 'מסעדת השעה': 'place', 'Speed cafe': 'place'}
NOT = ['останови запись', 'пауза', 'продолжи запись', 'начни запись', 'стоп запись', 'поставь на паузу', 'закончи поездку', 'сохрани трек', 'громче', 'сделай потише', 'выключи звук', 'какая скорость', 'который час', 'сколько времени', 'спасибо', 'приблизь карту', 'открой настройки',
       'עצור הקלטה', 'עצור את ההקלטה', 'השהה', 'מה השעה', 'תודה', 'יותר חזק', 'stop recording', 'start the ride', 'pause', 'louder', 'what time is it', "what's my speed", 'zoom in']
async def words(p):
    m, b, ctx, pg, log = await opened(p, 9616); kinds = "l => l.map(t => (Voice.parse(t) || {}).kind || null)"
    got = await pg.evaluate(kinds, list(OK)); bad = {k: g for (k, w), g in zip(OK.items(), got) if g != w}; check(f'5.1 {len(OK)} usual phrases are understood as before', not bad, bad)
    got = await pg.evaluate(kinds, NOT); bad = {k: g for k, g in zip(NOT, got) if g != 'other'}; check(f'5.2 {len(NOT)} commands the app does not have are known as such', not bad, bad)
    await pg.evaluate(f"Nav.set({RT}); Ride.start(); 0"); await pg.wait_for_timeout(400); m.calls.clear()
    await pg.evaluate("Voice.open(false); Voice.run('останови запись')"); r = await pg.evaluate("({ nav: Nav.route && Nav.route.name, rec: Ride.status, st: document.getElementById('vc-st').textContent })")
    check('5.3 «останови запись»: said that there is no such command; the route and the recording go on', r['nav'] == 'R' and r['rec'] == 'rec' and 'Такой голосовой команды нет' in r['st'] and not any('nominatim' in c for c in m.calls), (r, m.calls))
    await pg.evaluate("document.getElementById('vc-x').click()"); check('5.4 no JS errors', not log['errors'], log['errors'][:3]); await b.close()
async def swap(p):
    m, b, ctx, pg, log = await opened(p, 9617); st = "({ nav: Nav.route && Nav.route.name, q: [...document.querySelectorAll('#vc-alts [data-swap]')].map(b => b.textContent), st: document.getElementById('vc-st').textContent })"
    ask = "Voice.open(false); Voice.run('Латрун')"
    await pg.evaluate(f"Nav.set({RT}); 0"); await pg.evaluate(ask); r = await pg.evaluate(st)
    await pg.screenshot(path=os.environ['SHOT']) if os.environ.get('SHOT') else None; check('5.5 only a place name while a route is followed: asked first', r['nav'] == 'R' and len(r['q']) == 2 and 'Сменить маршрут' in r['st'], r)
    box = await pg.evaluate("[...document.querySelectorAll('#vc-alts [data-swap]')].every(b => { const r = b.getBoundingClientRect(); return r.height >= 44 && r.left >= 0 && r.right <= innerWidth && document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === b; })"); check('5.6 …both buttons are whole and can be pressed', box, await pg.evaluate("[...document.querySelectorAll('#vc-alts [data-swap]')].map(b => { const r = b.getBoundingClientRect(), e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return [r.x, r.y, r.width, r.height, e && (e.id || e.className)]; })"))
    await pg.click('#vc-alts [data-swap="0"]'); await pg.wait_for_timeout(2500); r = await pg.evaluate("({ nav: Nav.route.name, vc: document.getElementById('vc').hidden })"); check('5.7 «Нет»: the route stays, the window closes', r['nav'] == 'R' and r['vc'], r)
    await pg.evaluate(ask); await pg.click('#vc-alts [data-swap="1"]'); await pg.wait_for_function("Nav.route && Nav.route.name !== 'R'", timeout=8000); check('5.8 «Поехать туда»: goes there', True)
    await pg.evaluate(f"Nav.set({RT}); 0"); await pg.evaluate("Voice.open(false); Voice.run('поехали в Латрун')"); r = await pg.evaluate(st); check('5.9 «поехали в …» is not asked about', r['nav'] != 'R' and not r['q'], r)
    m.hung = True; await pg.evaluate("Nav.stop()"); r = await pg.evaluate(TIMED, "Voice.open(false); Voice.run('поехали в Латрун')"); check('1.6 BRouter silent, a place by voice: goes within 7 s', r['changed'] and r['s'] < 7 and 'только по дорогам' in await pg.evaluate('engWarn(Nav.route)'), r)
    check('5.10 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

def RD(i): return {'id': i, 'start': 1.76e12 + int(re.sub(r'\D', '', i)) * 1e6, 'end': 1.76e12 + 3e5, 'dist': 1000, 'time': 300000, 'type': 'bike', 'name': i, 'track': [[32 + k * 1e-4, 34.8, 50, 1.76e12 + k * 1e4] for k in range(30)]}
IDS = "DB.all('rides').then(r => r.map(x => String(x.id)).sort())"
PUT = "async r => { for (const x of r) await DB.put('rides', x); }"
def doc(k): return base64.urlsafe_b64encode(k.encode()).decode().rstrip('=')
async def calm(pg): await pg.wait_for_function('performance.now() > 5000'); await pg.evaluate("Sync.soon = () => {}; clearTimeout(Sync.t); 0"); await pg.wait_for_function('!Sync.busy')
async def run(pg, auto=''): await pg.evaluate(f"clearTimeout(Sync.t); document.getElementById('toast').textContent = ''; Sync.run({auto}); 0"); await pg.wait_for_timeout(100); await pg.wait_for_function('!Sync.busy', timeout=30000); await pg.wait_for_timeout(300)
async def sync(p):
    url = serve(9618); m = Mocks()
    async def one(nm, spoil, key):
        fb = Firebase(); b1, _, A, la = await phone(p, url, m, fb); await A.evaluate(PUT, [RD('r1'), RD('r2')]); await A.fill('#ac-email', 'a@example.com'); await A.fill('#ac-pass', 'secret77'); await A.evaluate("acctGo('up')"); await synced(A); await calm(A); await run(A)
        good = json.dumps(fb.docs['u1'][doc(key)]); spoil(fb.docs['u1'][doc(key)])
        b2, _, B, lb = await phone(p, url, m, fb); await B.evaluate(PUT, [RD('r9')]); await B.fill('#ac-email', 'a@example.com'); await B.fill('#ac-pass', 'secret77'); await B.evaluate("acctGo('in'); 0"); await B.wait_for_timeout(6000); await B.wait_for_function('window.__appReady === true && !Sync.busy'); await calm(B); await run(B)
        r = {'B': await B.evaluate(IDS), 'err': await B.evaluate('Sync.err'), 'cloud': sorted(fb.items('u1')), 'toast': await B.evaluate(TOAST), 'st': await B.evaluate("document.getElementById('ac-st').textContent")}
        want = {'r1', 'r2', 'r9'} - {key.split('~')[1]}
        check(f'2.1 {nm}: the other rides come, the phone’s own go to the account', set(r['B']) == want and 'rides~r9' in r['cloud'] and not r['err'], r)
        check(f'2.2 {nm}: said how many are damaged — in the message and in the section', 'повреждено записей: 1' in r['toast'] and 'повреждено записей: 1' in r['st'] and 'Синхронизировано' in r['st'], r)
        dam = json.dumps(fb.docs['u1'][doc(key)]); spoiled = json.dumps(json.loads(dam)); await B.evaluate("DB.put('rides', " + json.dumps(RD('r8')) + ")"); await run(B, 'true')
        check(f'2.3 {nm}: an automatic sync goes on and does not repeat the message; the damaged item is not overwritten', 'rides~r8' in fb.items('u1') and 'повреждено' not in await B.evaluate(TOAST) and json.dumps(fb.docs['u1'][doc(key)]) == spoiled, await B.evaluate(TOAST))
        fb.docs['u1'][doc(key)] = json.loads(good); await run(B); r = {'B': await B.evaluate(IDS), 'st': await B.evaluate("document.getElementById('ac-st').textContent")}
        check(f'2.4 {nm}: once it is whole again it comes, and the note is gone', (key.split('~')[1] in r['B'] or not key.startswith('rides')) and 'повреждено' not in r['st'], r)
        check(f'2.5 {nm}: no JS errors', not la['errors'] and not lb['errors'], (la['errors'][:2], lb['errors'][:2])); await b1.close(); await b2.close()
    def garbage(D): D['b'] = {'bytesValue': base64.b64encode(b'not gzip at all').decode()}
    def nopart(D): D['n'] = {'integerValue': '3'}; D['pv'] = {'stringValue': 'zz'}
    await one('garbage instead of a ride', garbage, 'rides~r1'); await one('a part of a big ride is missing', nopart, 'rides~r2'); await one('the settings are damaged', garbage, 'ls~all')
    # a server that refuses is still an error of the whole sync
    fb = Firebase(); b1, ctx, A, la = await phone(p, url, m, fb); await A.fill('#ac-email', 'a@example.com'); await A.fill('#ac-pass', 'secret77'); await A.evaluate("acctGo('up')"); await synced(A); await calm(A)
    async def no(route): await route.fulfill(status=503, json={'error': {'status': 'UNAVAILABLE'}}, headers={'Access-Control-Allow-Origin': '*'})
    await ctx.route('**://firestore.googleapis.com/**', no); await run(A); e = await A.evaluate('Sync.err'); check('2.6 the server itself refuses: still an error, not «damaged items»', bool(e) and 'повреждено' not in e, e); await b1.close()

PARTS = dict(hang=hang, quick=quick, unlock=unlock, dead=dead, late=late, lang=lang, words=words, swap=swap, sync=sync)
async def main():
    async with async_playwright() as p:
        for k in sys.argv[1:] or list(PARTS):
            try: await PARTS[k](p)
            except Exception as e: check(f'{k}: the part ran to its end', False, repr(e)[:600])
    print(f'{sum(RES)}/{len(RES)} passed'); sys.exit(0 if all(RES) else 1)
if __name__ == '__main__': asyncio.run(main())
