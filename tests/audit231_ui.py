"""Audit 231: never use old GPS for a voice command, discard stale voice POIs, SOS reachable during voice."""
import asyncio, json, os, sys
from harness import *
from playwright.async_api import async_playwright

RESULTS=[]
def check(label, cond, details=''):
    RESULTS.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label + (f' — {details}' if not cond else ''), flush=True)
U2=[['velo:ui2force','true'],['velo:onb','true'],['velo:settings',json.dumps({'gsearch':True,'preRide':False})]]

async def gps(pg):
    r=await pg.evaluate("""async () => {
      if(GPS.watch!==null) navigator.geolocation.clearWatch(GPS.watch);
      GPS.watch=-1; GPS.denied=true;
      const t=Date.now()-10800000;
      GPS.fix={lat:32.17,lon:34.81,acc:5,t}; GPS.good=GPS.fix; GPS.lastT=t;
      lsSet('home',{ll:[32.20,34.82],name:'HOME'});
      const orig=routeSoon, calls=[]; routeSoon=async (...args)=>{calls.push(args[0]); throw new Error('mock stop after routing origin')};
      await Voice.run('поехали домой',true);
      const routeDenied={calls:calls.length,status:document.getElementById('vc-st').textContent};
      await Voice.run('запомни дом',true);
      const deniedHome=lsGet('home',null); lsSet('home',{ll:[32.20,34.82],name:'HOME'});
      GPS.denied=false; GPS.spdEma=3;
      const stale=Date.now()-30000;
      GPS.fix={lat:32.17,lon:34.81,acc:5,t:stale}; GPS.good=GPS.fix; GPS.lastT=stale;
      const origN=calls.length;
      setTimeout(()=>{const t=Date.now(); GPS.fix={lat:32.19,lon:34.84,acc:5,t}; GPS.good=GPS.fix; GPS.lastT=t},450);
      await Voice.run('поехали домой', true);
      const origin=calls[origN] && calls[origN][0];
      routeSoon=orig;
      lsSet('home',{ll:[32.20,34.82],name:'HOME'}); await new Promise(r=>setTimeout(r,500));
      await Voice.run('запомни дом',true);
      const validHome=lsGet('home',null);
      return {routeDenied, deniedHome, origin, validHome}
    }""")
    check('A05 denied GPS: no route from old point',r['routeDenied']['calls']==0,r)
    check('A05 denied GPS: do not overwrite saved home',r['deniedHome']['ll']==[32.2,34.82],r)
    check('A05 moving, 30-second-old fix: wait for fresh point before routing',r['origin']==[32.19,34.84],r)
    check('A05 fresh GPS: save current home normally',r['validHome']['ll']==[32.19,34.84],r)

async def poi(pg):
    r=await pg.evaluate("""async ()=>{const t=Date.now(); GPS.fix={lat:32.09,lon:34.88,acc:5,t}; GPS.good=GPS.fix; GPS.lastT=t; GPS.spdEma=0;
      const points=[[32.09,34.88],[32.10,34.88],[32.11,34.89],[32.12,34.90]];
      Nav.set({name:'MOCK',noAsk:true,coords:points});
      const orig=osmRiderPOIs, a0=addStop, added=[];
      const old={type:'water',ll:[32.095,34.88],at:500,off:0,name:'OLD WATER',named:true}, recent={...old,name:'NEW WATER'};
      addStop=async(q)=>{added.push(q.name);return true};
      osmRiderPOIs=async()=>[old]; await Voice.run('где вода',true);
      await Voice.run('заехать',true); const valid=added.splice(0);
      osmRiderPOIs=async()=>[old]; await Voice.run('где вода',true);
      osmRiderPOIs=async()=>[]; await Voice.run('где вода',true); await Voice.run('заехать',true); const empty=added.splice(0);
      osmRiderPOIs=async()=>[old]; await Voice.run('где вода',true);
      osmRiderPOIs=async()=>{throw new Error('offline')}; await Voice.run('где вода',true); await Voice.run('заехать',true); const rejected=added.splice(0);
      let finishOld; osmRiderPOIs=()=>new Promise(r=>finishOld=r); const earlier=Voice.run('где вода',true); await Promise.resolve();
      osmRiderPOIs=async()=>[recent]; await Voice.run('где вода',true); finishOld([old]); await earlier; await Voice.run('заехать',true); const late=added.splice(0);
      osmRiderPOIs=async()=>[recent]; await Voice.run('где вода',true);
      Nav.set({name:'OTHER',noAsk:true,coords:points.map(p=>[p[0]+.01,p[1]+.01])}); await Voice.run('заехать',true); const switched=added.splice(0);
      osmRiderPOIs=orig; addStop=a0; Nav.stop(); return {valid,empty,rejected,late,switched}
    }""")
    check('A06 regular look up then add stop',r['valid']==['OLD WATER'],r)
    check('A06 empty search does not add old POI',r['empty']==[],r)
    check('A06 failed search does not add old POI',r['rejected']==[],r)
    check('A06 older response does not overwrite current POI',r['late']==['NEW WATER'],r)
    check('A06 cannot add a POI from the prior route',r['switched']==[],r)

async def ui(pg):
    await pg.evaluate("Voice.close(); Nav.stop(); geoHelp(false); showTab('rec'); 0")
    for w,h in [(320,568),(375,667),(390,844),(430,932),(568,320),(844,390)]:
      await pg.set_viewport_size({'width':w,'height':h})
      await pg.evaluate("Nav.set({name:'HOME',noAsk:true,coords:[[32.09,34.88],[32.1,34.88],[32.11,34.89],[32.12,34.90]]}); Voice.open(false); placeGpxBtn(); 0")
      await pg.wait_for_timeout(250)
      r=await pg.evaluate("""()=>{const ids=['#t-sos','#vc-sos']; const active=ids.find(id=>{const e=document.querySelector(id);if(!e)return false;const r=e.getBoundingClientRect(), t=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return r.width>=44&&r.height>=44&&t&&(e===t||e.contains(t));});return active||null}""")
      check(f'A17 {w}×{h}: reachable 44px SOS while voice open',bool(r),r)
      if r:
        if r=='#vc-sos' and w==320:
          check('A17 voice SOS has accessible name', await pg.locator(r).get_attribute('aria-label')=='SOS — экстренно')
          await pg.keyboard.press('Tab'); await pg.locator(r).focus(); await pg.keyboard.press('Space')
        else: await pg.locator(r).click()
        await pg.wait_for_timeout(100)
        check(f'A17 {w}×{h}: opens actual SOS dialog',await pg.evaluate("!document.getElementById('ask-sos').hidden"))
        await pg.evaluate("SOS.close(); Voice.open(false);")
      if h<=390:
        await pg.locator('#vc-sethome').scroll_into_view_if_needed()
        r2=await pg.evaluate("""()=>{const e=document.querySelector('#vc-sethome'),r=e.getBoundingClientRect(),t=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return r.top>=0&&r.bottom<=innerHeight&&t&&(t===e||e.contains(t))}""")
        check(f'A17 {w}×{h}: end of voice panel scrolls into available screen',bool(r2),r2)
      await pg.evaluate("Voice.close(); Nav.stop()")

async def main():
  async with async_playwright() as p:
    b,c,pg,log=await open_app(p,serve(9764),Mocks(),storage=U2)
    await pg.evaluate("document.querySelectorAll('.ask').forEach(a=>a.hidden=true); 0")
    for fn in [gps,poi,ui]:
      try: await fn(pg)
      except Exception as e: check(fn.__name__ + ' completed without exception',False,str(e)[:400])
    check('no JS errors',not log['errors'],log['errors'][:5])
    await b.close()
  print(f'{sum(RESULTS)}/{len(RESULTS)} passed',flush=True)
  sys.exit(0 if all(RESULTS) else 1)
if __name__=='__main__': asyncio.run(main())
