# v211: the AI helper «Вело» (Google Gemini by the owner's own key, kept only on the phone). With a key the 🎤 panel sends
# free speech to Gemini with the situation (time, where you are, the ride, the navigation, home) and the app's help; the
# answer is a short reply and actions from a fixed list, which the app runs with its own functions: a route through stops
# and on a chosen surface, a loop, water / a café found and added as a stop, a question answered, a tab opened. Short exact
# commands still go by the plain rules (no AI call). No key, a wrong key or a used-up free limit: plain commands as before.
# The key is in no backup. Gemini is mocked (tests/harness.py, Mocks.gemini).
# Run: python3 tests/v211.py
import asyncio, sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES = []
def check(n, ok, info=''): RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info != '' else ''), flush=True)
KEY = 'AIzaTESTkey1234567890'
NO_SR = 'window.SpeechRecognition = window.webkitSpeechRecognition = undefined;'
SPEECH = """(() => { window.__said = []; const fake = { speaking: false, pending: false, cancel() {}, speak(u) { window.__said.push(u.text); }, getVoices() { return []; } };
  Object.defineProperty(window, 'speechSynthesis', { value: fake, configurable: true }); })()"""

def said_text(body):
    t = body['contents'][-1]['parts'][0]['text']; m = re.search(r'Гонщик сказал: (.*)$', t, re.S); return m.group(1).strip() if m else ''
def reply(obj): return 200, {'candidates': [{'content': {'role': 'model', 'parts': [{'text': json.dumps(obj, ensure_ascii=False)}]}, 'finishReason': 'STOP'}]}

class G:
    def __init__(s): s.mode = 'ok'; s.calls = []
    def __call__(s, u, h, body):
        s.calls.append((u, h, body)); t = said_text(body).lower()
        if s.mode == 'badkey': return 400, {'error': {'code': 400, 'message': 'API key not valid. Please pass a valid API key.', 'status': 'INVALID_ARGUMENT', 'details': [{'reason': 'API_KEY_INVALID'}]}}
        if s.mode == 'quota1' and 'flash-lite' not in u: return 429, {'error': {'code': 429, 'message': 'quota', 'status': 'RESOURCE_EXHAUSTED'}}
        if 'проверка связи' in t: return reply({'say': 'Связь есть', 'actions': []})
        if 'скачать карту' in t: return reply({'say': 'Настройки, Хранилище, Подготовить район без сети.', 'actions': []})
        if 'через парк' in t: return reply({'say': 'Строю маршрут через парк, подальше от шоссе', 'actions': [{'type': 'route', 'to': 'Модиин', 'via': ['парк Яркон'], 'terrain': 'mixed'}]})
        if 'кофе' in t: return reply({'say': '', 'actions': [{'type': 'find', 'what': 'cafe'}, {'type': 'add_stop'}]})
        if 'часок' in t: return reply({'say': 'Подбираю кольцо', 'actions': [{'type': 'loop', 'km': 15, 'dir': 'north', 'terrain': 'off'}]})
        if 'историю' in t: return reply({'say': 'Открываю историю', 'actions': [{'type': 'open', 'screen': 'history'}]})
        if 'всё удали' in t: return reply({'say': 'Этого я не умею', 'actions': [{'type': 'delete_everything'}]})
        if 'а сколько это' in t: return reply({'say': 'Около часа', 'actions': []})
        return reply({'say': 'Не понял, повторите', 'actions': []})

async def ask_panel(pg, text, wait=2500):
    await pg.evaluate("Voice.open(false)"); await pg.fill('#vc-q', text); await pg.click('#vc-go'); await pg.wait_for_timeout(wait)
async def state(pg):
    return await pg.evaluate("""() => ({ ai: document.getElementById('vc-ai').hidden ? '' : document.getElementById('vc-ai').textContent, st: document.getElementById('vc-st').textContent,
      said: (window.__said || []).join(' | '), nav: Nav.route ? { name: Nav.route.name, wpts: (Nav.wpts || []).map(w => w.name), terrain: Nav.route.opts && Nav.route.opts.terrain } : null,
      tab: document.querySelector('.tabs .on') && document.querySelector('.tabs .on').dataset.tab })""")

async def boot(p, url, m, st):
    b, ctx, pg, log = await open_app(p, url + '?lang=ru', m, storage=st)
    await ctx.add_init_script(NO_SR); await pg.reload(); await pg.wait_for_function('window.__appReady === true', timeout=20000); await pg.wait_for_timeout(1200)
    await pg.evaluate(SPEECH)
    return b, ctx, pg, log

async def main():
    url = serve(8857); m = Mocks(); g = G(); m.gemini = g
    m.overpass = lambda u: {'elements': [{'type': 'node', 'id': 7, 'lat': 32.0895, 'lon': 34.873, 'tags': {'amenity': 'cafe', 'name': 'Кафе Тест'}}]}
    async with async_playwright() as p:
        # ---- no key: nothing goes to the AI, the panel is as before ----
        b, ctx, pg, log = await boot(p, url, m, [])
        check('0.1 build 211', await pg.evaluate("+APP_BUILD >= 211"))
        await ask_panel(pg, 'как скачать карту без сети')
        check('1.1 no key: free speech is not sent to the AI', not g.calls, len(g.calls))
        s = await state(pg); check('1.2 … the plain rules handle it as before (a place search)', 'нашёл' in s['st'] or 'Строю' in s['st'] or s['nav'], s['st'])
        check('1.3 the settings have «🤖 ИИ-помощник» with the key field and buttons', await pg.evaluate("!!(document.getElementById('s-aikey') && document.getElementById('s-aisave') && document.getElementById('s-aitest') && document.getElementById('s-aidel'))"))
        # the key typed in the settings: saved on the phone, checked at once, kept out of the backup
        await pg.evaluate("showTab('profile')"); await pg.wait_for_timeout(400)
        await pg.evaluate(f"document.getElementById('s-aikey').value = ' {KEY} '"); await pg.evaluate("document.getElementById('s-aisave').click()"); await pg.wait_for_timeout(1200)
        st = await pg.evaluate("[localStorage.getItem('velobanda-ai-key'), document.getElementById('s-aist').textContent, document.getElementById('s-aikey').value, document.getElementById('s-aikey').placeholder]")
        check('1.4 «Сохранить»: the key is stored (spaces trimmed), the field emptied, a masked hint shown', st[0] == KEY and st[2] == '' and '…' in st[3] and KEY not in st[3], st)
        check('1.5 … and checked at once: «✅ Ключ работает»', 'Ключ работает' in st[1], st[1])
        u, h, body = g.calls[-1]
        check('1.6 the request: Gemini generateContent, the key in the x-goog-api-key header (not in the address)', 'generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent' in u and h.get('x-goog-api-key') == KEY and KEY not in u, [u, h.get('x-goog-api-key')])
        bk = await pg.evaluate("(async () => await (await makeBackupFile()).text())()")
        check('1.7 the key is not in the backup file', KEY not in bk and 'velobanda-ai-key' not in bk)
        await pg.evaluate("document.getElementById('s-aidel').click()"); await pg.wait_for_timeout(200)
        check('1.8 «Удалить ключ»: gone from the phone', await pg.evaluate("localStorage.getItem('velobanda-ai-key') === null && !Ai.on()"))
        check('1.9 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- with a key ----
        g.calls.clear()
        b, ctx, pg, log = await boot(p, url, m, [['velobanda-ai-key', KEY]])
        await pg.evaluate("Voice.open(false)"); await pg.wait_for_timeout(200)
        check('2.1 with the key the panel says the AI helper is on', 'ИИ-помощник включён' in await pg.inner_text('#vc-ex'))
        await pg.evaluate("Voice.close()")
        await ask_panel(pg, 'как скачать карту без сети')
        s = await state(pg); u, h, body = g.calls[-1]
        check('2.2 a question about the app goes to the AI and the answer is shown and spoken', 'Подготовить район без сети' in s['ai'] and 'Подготовить район без сети' in s['said'], s)
        sysT = body['systemInstruction']['parts'][0]['text']; last = body['contents'][-1]['parts'][0]['text']
        check('2.3 the request carries the help and the action list', 'СПРАВКА О ПРИЛОЖЕНИИ' in sysT and 'add_stop' in sysT and 'route' in json.dumps(body['generationConfig']['responseJsonSchema']), list(body['generationConfig']))
        check('2.4 … and the situation: time, where you are, the ride, the navigation, home', all(k in last for k in ['Время:', 'Где я: 32.09', 'Запись поездки:', 'Навигация: не идёт', 'Дом: не задан']), last[:300])
        check('2.5 JSON answer requested', body['generationConfig'].get('responseMimeType') == 'application/json')
        n0 = len(g.calls)
        await ask_panel(pg, 'где вода?', 2000)
        await ask_panel(pg, 'поехали домой', 1500)
        check('2.6 short exact commands («где вода?», «поехали домой») go by the plain rules — no AI call', len(g.calls) == n0, len(g.calls) - n0)
        await pg.evaluate("window.__gen = null; window.genRun = q => { window.__gen = q; }")
        await ask_panel(pg, 'кольцо 30 км на север', 1200)
        q = await pg.evaluate("window.__gen")
        check('2.6b «кольцо 30 км на север» (the length said) — the plain rules, no AI call', len(g.calls) == n0 and q and q.get('km') == 30, [len(g.calls) - n0, q])
        await pg.evaluate("showTab('rec')")
        # a route through a stop, away from the highway
        await ask_panel(pg, 'поехали в Модиин через парк и объедь шоссе', 4000)
        s = await state(pg); bro = [c for c in m.calls if 'brouter.de' in c]
        check('2.7 «поехали … через парк и объедь шоссе» goes to the AI (not the plain place search)', said_text(g.calls[-1][2]).startswith('поехали в модиин через парк') or 'через парк' in said_text(g.calls[-1][2]).lower())
        check('2.8 … the route is built and navigation starts, with the park as a stop', s['nav'] and len(s['nav']['wpts']) == 1, s['nav'])
        check('2.9 … on the surface the AI chose (mixed)', s['nav'] and s['nav']['terrain'] == 'mixed', s['nav'])
        check('2.10 … through three points (here → the park → the place)', bro and re.search(r'lonlats=([^&]+)', bro[-1]).group(1).replace('%7C', '|').count('|') == 2, bro[-1][:200] if bro else None)
        check('2.11 … the reply is shown; the app itself says «Маршрут построен»', 'через парк' in s['ai'] and 'Маршрут построен' in s['said'], s)
        # the next request remembers the conversation
        await ask_panel(pg, 'а сколько это по времени', 2000)
        cont = g.calls[-1][2]['contents']
        check('2.12 the conversation is remembered (the earlier turns go with the next question)', len(cont) >= 5 and cont[-2]['role'] == 'model', [c['role'] for c in cont])
        check('2.13 … and the navigation is in the situation now', 'Навигация: «' in cont[-1]['parts'][0]['text'])
        # find a café and add it as a stop
        await ask_panel(pg, 'хочу кофе, заедем по пути', 5000)
        s = await state(pg)
        check('2.14 «хочу кофе, заедем» → the café is found and named', '«Кафе Тест» через' in s['said'] and 'Кафе «Кафе' not in s['said'], s['said'][-200:])
        check('2.15 … and added to the route as a stop', s['nav'] and 'Кафе Тест' in s['nav']['wpts'], s['nav'])
        # a loop
        await pg.evaluate("window.__gen = null; window.genRun = q => { window.__gen = q; }")
        await ask_panel(pg, 'хочу покататься часок по грунту на север', 1500)
        q = await pg.evaluate("window.__gen")
        check('2.16 «покататься часок по грунту на север» → the loop generator: 15 km, north, off-road', q and q.get('type') == 'loop' and q.get('km') == 15 and q.get('dir') == 0 and q.get('terrain') == 'off', q)
        # open a tab; an unknown action is ignored
        await ask_panel(pg, 'открой историю', 1500)
        s = await state(pg); check('2.17 «открой историю» → the History tab', s['tab'] == 'history', s['tab'])
        await pg.evaluate("showTab('rec')"); await pg.wait_for_timeout(300)
        nav0 = (await state(pg))['nav']
        await ask_panel(pg, 'всё удали', 1500)
        s = await state(pg); check('2.18 an action outside the list does nothing (the route and stops stay)', s['nav'] == nav0 and 'не умею' in s['ai'], [s['nav'], nav0])
        check('2.19 no JS errors', not log['errors'], log['errors'][:3]); await b.close()

        # ---- errors: a wrong key — the plain command runs; the free limit used up — the second model ----
        g.calls.clear(); g.mode = 'badkey'
        b, ctx, pg, log = await boot(p, url, m, [['velobanda-ai-key', KEY]])
        await ask_panel(pg, 'поехали в Модиин через парк', 4000)
        s = await state(pg)
        check('3.1 wrong key: says why («ключ не подошёл»)', 'ключ не подошёл' in s['ai'], s['ai'])
        check('3.2 … and runs it as a plain command (a route is built)', s['nav'] is not None, s)
        check('3.3 … one call only (another model would not help)', len(g.calls) == 1, len(g.calls))
        g.calls.clear(); g.mode = 'quota1'
        await pg.evaluate("Nav.stop()"); await pg.wait_for_timeout(300)
        await ask_panel(pg, 'как скачать карту без сети')
        s = await state(pg)
        check('3.4 free limit of the first model used up → the second (flash-lite) answers', len(g.calls) == 2 and 'flash-lite' in g.calls[1][0] and 'Подготовить район' in s['ai'], [c[0][-60:] for c in g.calls])
        g.mode = 'ok'; m.fail.add('generativelanguage.googleapis.com'); g.calls.clear()
        await ask_panel(pg, 'объясни что такое автопауза', 2500)
        s = await state(pg)
        check('3.5 no connection to the AI: a clear message, the plain commands named', 'нет связи с ИИ' in s['st'] or 'нет связи с ИИ' in s['ai'], [s['st'], s['ai']])
        m.fail.discard('generativelanguage.googleapis.com')
        check('3.6 no JS errors', not log['errors'], log['errors'][:3]); await b.close()
    ok = sum(RES); print(f'\n{ok}/{len(RES)} passed'); sys.exit(0 if ok == len(RES) else 1)

asyncio.run(main())
