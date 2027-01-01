"""Regression: reverse warnings, stale route responses, saved-route identity (mocked browser)."""
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
from v177 import pt, way, OVR
RES = []
def check(name, ok, detail=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (' — '+str(detail) if detail is not None else ''), flush=True)

async def main():
    url = serve(9232)
    async with async_playwright() as p:
        b, ctx, pg, log = await open_app(p, url+'?lang=ru', Mocks(), geo=(32.09,34.88))
        line = [pt(n,0) for n in range(0,3001,50)]
        await pg.evaluate(OVR, [[way(1,line,highway='path',oneway='yes',name='One-way path')]])
        await pg.evaluate("""line => { S.preRide=true; routeView({kind:'gen',name:'Forward',line,ow:[],owFixed:1},null,null); $('#nr-pv-rev').click(); $('#nr-pv-go').click(); $('#ask-pre').hidden=false; preRender(); }""",line)
        await pg.wait_for_timeout(500)
        st=await pg.evaluate("({ow:Pre.ow,warning:$('#pre-list').textContent.includes('Против одностороннего')})")
        check('reversed generated route recomputes one-way violations', bool(st['ow']) and st['warning'],st)
        await pg.evaluate("""() => { S.preRide=false; Nav.stop(); window.__routes=[]; window.__route0=routeSoon; window.routeSoon=(pts)=>new Promise(resolve=>__routes.push(()=>resolve({coords:pts,distance:1000}))); }""")
        await pg.evaluate("""() => {const line=[[32.09,34.88],[32.091,34.88],[32.093,34.88],[32.1,34.88]]; line.segs=[line.slice(0,2),line.slice(2)]; openTrailPopup({line,tags:{name:'Old OSM'},kind:'mtb'},L.latLng(line[0])); document.querySelector('[data-tr="nav"]').click();}""")
        await pg.wait_for_function('__routes.length === 1')
        await pg.evaluate("""() => {Nav.set({name:'New route', coords:[[32.09,34.88],[32.09,34.91]]}); __routes.shift()();}""")
        await pg.wait_for_timeout(500)
        check('OSM late gap answer cannot replace a newer route',await pg.evaluate('Nav.route.name')=='New route',await pg.evaluate('Nav.route.name'))
        await pg.evaluate("""() => {Nav.stop(); Nav.set({name:'Saved A',rid:'synthetic-A',coords:[[32.09,34.88],[32.12,34.88]],noAsk:true,here:true}); lsSet('home',{ll:[32.12,34.91],name:'Home'}); $('#rt-home').click();}""")
        await pg.wait_for_function('__routes.length === 1')
        await pg.evaluate("Nav.stop(); __routes.shift()()")
        await pg.wait_for_timeout(500)
        check('late Home answer cannot restart stopped navigation',await pg.evaluate('Nav.route === null'),await pg.evaluate('Nav.route && Nav.route.name'))
        await pg.evaluate("""() => {Nav.stop(); Nav.set({name:'Saved A',rid:'synthetic-A',coords:[[32.09,34.88],[32.12,34.88]],noAsk:true,here:true}); $('#rt-home').click();}""")
        await pg.wait_for_function('__routes.length === 1')
        await pg.evaluate('__routes.shift()()'); await pg.wait_for_timeout(500)
        st=await pg.evaluate("({name:Nav.route.name,rid:Nav.rid,active:lsGet('activeNav',{}).rid})")
        check('Home replaces saved route identity, including persisted route',st=={'name':'Домой','rid':None,'active':None},st)
        await pg.evaluate("""() => {Nav.stop(); Nav.set({name:'Current route',coords:[[32.09,34.88],[32.12,34.88]],noAsk:true,here:true});
        const line=[[32.09,34.88],[32.091,34.88],[32.093,34.88],[32.1,34.88]]; line.segs=[line.slice(0,2),line.slice(2)];
        openTrailPopup({line,tags:{name:'Older pending OSM'},kind:'mtb'},L.latLng(line[0])); document.querySelector('[data-tr="nav"]').click();
        }""")
        await pg.wait_for_function('__routes.length === 1')
        await pg.evaluate("$('#rt-home').click()")
        await pg.wait_for_function('__routes.length === 2')
        await pg.evaluate('__routes.shift()()'); await pg.wait_for_timeout(300)
        check('older OSM request cannot win over newer pending Home request',await pg.evaluate('Nav.route.name')=='Current route',await pg.evaluate('Nav.route.name'))
        await pg.evaluate('__routes.shift()()'); await pg.wait_for_timeout(500)
        check('most recent pending Home request wins',await pg.evaluate('Nav.route.name')=='Домой',await pg.evaluate('Nav.route.name'))
        check('no JS errors',not log['errors'],log['errors'][:3])
        await b.close()
    print(f'{sum(RES)}/{len(RES)} passed',flush=True)
    sys.exit(0 if all(RES) else 1)
if __name__=='__main__': asyncio.run(main())
