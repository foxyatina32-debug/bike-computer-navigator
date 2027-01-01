"""SOS overlay remains reachable after scrolling a long voice response."""
import asyncio,sys
from harness import *
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b,c,pg,log=await open_app(p,serve(9765),Mocks(),viewport=(320,568),storage=[['velo:ui2force','true'],['velo:onb','true']])
        await pg.evaluate("""()=>{ document.querySelectorAll('.ask').forEach(a=>a.hidden=true); showTab('rec'); Nav.set({name:'HOME',noAsk:true,coords:[[32.09,34.88],[32.1,34.88],[32.11,34.89],[32.12,34.90]]}); Voice.open(false);
          const x=document.getElementById('vc-ai'); x.hidden=false; x.textContent='Подробный ответ помощника. '.repeat(50); placeGpxBtn();}""")
        await pg.wait_for_timeout(300)
        await pg.locator('#vc-sethome').scroll_into_view_if_needed()
        r=await pg.evaluate("""()=>{const x=document.getElementById('vc'),e=document.getElementById('vc-sos'),r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return {scroll:x.scrollTop, width:r.width,height:r.height,hit:hit&&(hit===e||e.contains(hit))}}""")
        good=r['scroll']>0 and r['width']>=44 and r['height']>=44 and r['hit']
        print(('PASS ' if good else 'FAIL ')+'A17 after scrolling a long voice answer: SOS still reachable',r,flush=True)
        await b.close()
        sys.exit(0 if good else 1)
if __name__=='__main__': asyncio.run(main())
