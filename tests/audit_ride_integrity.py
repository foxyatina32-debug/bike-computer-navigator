# Regressions from independent audit of build 231.
# Run: python3 tests/audit_ride_integrity.py
import asyncio
from playwright.async_api import async_playwright
from harness import serve, open_app, Mocks

async def restore_race(p):
    b, ctx, a, log = await open_app(p, serve(9921), Mocks())
    try:
        # Persist the four-point draft; the fifth point has reached RAM but not the periodic draft save.
        # Emulate the browser rescheduling the second tab's pending lock until the first tab finishes.
        await a.evaluate("""async () => {
          S.autorec=false; Ride.onFix=()=>{};
          Ride.start(); await Ride.claiming;
          const t=Date.now();
          Ride.track=Array.from({length:4},(_,i)=>[32.09+i*.001,34.88,null,t-5000+i*1000]);
          Ride.dist=333; await Ride.persist();
          Ride.track.push([32.094,34.88,null,t-1000]); Ride.dist=444;
        }""")
        old=await a.evaluate("""DB.get('kv','currentRide').then(d=>{if(!d)throw Error('draft missing');return [d.v.rideId,d.v.dist,d.v.track.length]})""")
        assert old[1:]==[333,4],old
        other=await ctx.new_page()
        await other.add_init_script("""(() => {
          navigator.geolocation.watchPosition=()=>1; navigator.geolocation.getCurrentPosition=()=>{};
          const original=navigator.locks.request.bind(navigator.locks);
          navigator.locks.request=(name,...args)=>{
            if(name==='velo-ride' && !window.__auditLockAsked){
              window.__auditLockAsked=true; console.log('AUDIT_ASK');
              return new Promise(r=>window.__auditResumeLock=r).then(()=>original(name,...args));
            }
            return original(name,...args);
          };
        })()""")
        ask=asyncio.Event()
        other.on('console',lambda m: ask.set() if m.text=='AUDIT_ASK' else None)
        await other.goto(a.url)
        await asyncio.wait_for(ask.wait(),10)
        await a.evaluate('Ride.stop(true)')
        history=await a.evaluate("""async id=>{const h=await DB.get('rides',id);return [h?.dist,h?.track?.length]}""",old[0])
        assert history==[444,5],history
        await other.evaluate('window.__auditResumeLock()')
        await other.wait_for_timeout(1800)
        state=await other.evaluate("""async id=>{
            const h=await DB.get('rides',id), d=await DB.get('kv','currentRide');
            return {hist:[h?.dist,h?.track?.length],draft:!!d,loaded:Ride.status}
        }""",old[0])
        # A user trying to finish the second tab must never overwrite the already-completed ride.
        if state['loaded']!='idle':
            await other.evaluate('Ride.stop(true)')
        after=await other.evaluate("""async id=>{const h=await DB.get('rides',id);return [h?.dist,h?.track?.length]}""",old[0])
        assert state=={'hist':[444,5],'draft':False,'loaded':'idle'} and after==[444,5], (state,after)
        assert not log['errors'],log['errors']
    finally:
        await b.close()

async def fresh_gap(p):
    b,ctx,pg,log=await open_app(p,serve(9928),Mocks())
    try:
        result=await pg.evaluate("""async () => {
          S.autorec=false; S.autopause=false;
          Ride.start(); await Ride.claiming;
          const t=Date.now();
          Ride.addPt([32.09,34.88,null,t-9000]); Ride.addPt([32.091,34.88,null,t-5000]);
          Ride.pause(); Ride.start(); // resume, but no subsequent fix yet
          await Ride.stop(false); Ride.start(); await Ride.claiming;
          Ride.track=[]; Ride.dist=0; GPS.still=false;
          const a=[32.09,34.88,null,t], b=[32.091,34.88,null,t+1000];
          const f={acc:5,jump:false};
          Ride.fixStep(f,a,null,0,0,5); Ride.fixStep(f,b,a,0,1000,5);
          const first={dist:Ride.dist,brk:Ride.brk.slice(),expect:hav(a,b)};
          Ride.pause(); Ride.start(); // a real manual pause/resume must still create a break
          const c=[32.092,34.88,null,t+2000];
          Ride.fixStep(f,c,b,0,1000,5);
          return {first, resumed:{dist:Ride.dist,brk:Ride.brk.slice(),point:c[3]}};
        }""")
        a=result['first']; r=result['resumed']
        assert abs(a['dist']-a['expect'])<1 and a['brk']==[],result
        assert r['brk']==[r['point']] and abs(r['dist']-a['dist'])<1,result
        assert not log['errors'],log['errors']
    finally:
        await b.close()

async def main():
    fails=0
    async with async_playwright() as p:
        for test in (restore_race,fresh_gap):
            try:
                await test(p)
                print('PASS',test.__name__,flush=True)
            except AssertionError as exc:
                print('FAIL',test.__name__,exc,flush=True)
                fails+=1
    print(f'{2-fails}/2 passed',flush=True)
    raise SystemExit(bool(fails))

if __name__=='__main__':
    asyncio.run(main())
