# Audit 231: release offline tile URLs on all exits, remove settled abort handlers,
# and don't accumulate global/retained-container listeners across 3D restarts.
import asyncio, os, sys
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES=[]
def check(name, ok, info=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f' — {info}' if info is not None else ''), flush=True)

TILES='''async () => {
 const oldCache = tileCache, oldCreate = URL.createObjectURL, oldRevoke = URL.revokeObjectURL;
 const urls=new Set(); let allocated=null; URL.createObjectURL=function(b){const u=oldCreate.call(this,b);urls.add(u);if(allocated){allocated();allocated=null;}return u}; URL.revokeObjectURL=function(u){urls.delete(u);return oldRevoke.call(this,u)};
 let done=0; const layer=new CachedTileLayer('https://local-test.invalid/{z}/{x}/{y}.png'); const coord={z:1,x:1,y:1};
 const waitEvent=img=>new Promise(r=>{img.addEventListener('load',r,{once:true});img.addEventListener('error',r,{once:true})});
 const wait=()=>new Promise(r=>setTimeout(r,80));
 let o={}; try {
  const canvas=document.createElement('canvas'); canvas.width=canvas.height=2; canvas.getContext('2d').fillRect(0,0,2,2);
  const good=await new Promise(r=>canvas.toBlob(r,'image/png'));
  tileCache={match:async()=>new Response(good)};let a=layer.createTile(coord,()=>done++);await waitEvent(a);await wait();o.valid={urls:urls.size,done};
  const bad=new Blob(['malformed tile'],{type:'image/png'});tileCache={match:async()=>new Response(bad)};
  let b=layer.createTile(coord,()=>done++);await waitEvent(b);await wait();o.invalid={urls:urls.size,done};
  // Before asynchronous cache lookup finishes, Leaflet removes a tile while panning.
  let resolve;tileCache={match:()=>new Promise(r=>resolve=r)};let c=layer.createTile(coord,()=>done++);layer.fire('tileunload',{tile:c});resolve(new Response(good));await wait();o.delayed={src:c.getAttribute('src'),urls:urls.size,done};
  // A blob was allocated; an immediate tileunload must revoke it, even without image completion.
  tileCache={match:async()=>new Response(good)};let born=new Promise(r=>allocated=r),d=layer.createTile(coord,()=>done++);await born;
  layer.fire('tileabort',{tile:d});await wait();o.removed={urls:urls.size,done};
  return o;
 } finally {for(const u of urls)oldRevoke.call(URL,u);URL.createObjectURL=oldCreate;URL.revokeObjectURL=oldRevoke;tileCache=oldCache;}
}'''
SIGNALS='''async()=>{
 const ac=new AbortController(), sig=ac.signal, add=sig.addEventListener.bind(sig), rem=sig.removeEventListener.bind(sig), live=new Set();
 sig.addEventListener=(e,h,o)=>{if(e==='abort')live.add(h);add(e,h,o)};sig.removeEventListener=(e,h,o)=>{if(e==='abort')live.delete(h);rem(e,h,o)};
 const waits=[];for(let i=0;i<8;i++){await pause(0,sig);await overpass('/*lifecycle*/[out:json];out;',1,false,sig);await rqRun(sig,()=>Promise.resolve(7));}
 const success=live.size; try{await rqRun(sig,()=>Promise.reject(new Error('expected')))}catch{};const failure=live.size;
 const hold=new AbortController(),h=hold.signal;let free; const gates=Array.from({length:RQ.max},()=>rqRun(h,()=>new Promise(r=>waits.push(r))));await Promise.resolve();
 const settled=Promise.allSettled(gates);const queued=rqRun(h,()=>Promise.resolve('unexpected')).then(()=>false,e=>isCancel(e));hold.abort();const stopped=await queued;waits.forEach(r=>r());await settled;await new Promise(r=>setTimeout(r,0));
 return {success,failure,stopped,queued:RQ.q.length,run:RQ.run};
}'''
D3='''async()=>{
 const W=window,C=document.getElementById('n3'), watched=new Set(['pointerup','pointercancel','touchend','touchcancel','pointerdown','touchstart']);
 const count=new Map([[W,new Map()],[C,new Map()]]); const add=EventTarget.prototype.addEventListener, rem=EventTarget.prototype.removeEventListener;
 EventTarget.prototype.addEventListener=function(k,f,o){if(count.has(this)&&watched.has(k)){let l=count.get(this);if(!l.has(k))l.set(k,new Set());l.get(k).add(f)}return add.call(this,k,f,o)};
 EventTarget.prototype.removeEventListener=function(k,f,o){if(count.has(this)&&watched.has(k))count.get(this).get(k)?.delete(f);return rem.call(this,k,f,o)};
 let old={loadMaplibre,n3Protocols,v3Style};const before=()=>[...count.values()].map(m=>[...m.values()].reduce((n,s)=>n+s.size,0));
 try {
  loadMaplibre=async()=>{}; n3Protocols=()=>{}; v3Style=async()=>({version:8,sources:{},layers:[]}); window.maplibregl={Map:class {on(){} getContainer(){return C} remove(){}},Marker:class{setLngLat(){return this}addTo(){return this}}};
  sync3DBtn.gl=true; Nav.set({name:'probe',coords:[[32.09,34.88,40],[32.1,34.88,45]],noAsk:true});
  let live, after, activeDown, released;for(let i=0;i<5;i++){S.nav3d=true;await n3Start(false);live=before();C.dispatchEvent(new Event('pointerdown'));activeDown=N3.down;W.dispatchEvent(new Event('pointerup'));released=N3.down;S.nav3d=false;n3Stop();after=before();}
  return {live,after,activeDown,released};
 }finally{EventTarget.prototype.addEventListener=add;EventTarget.prototype.removeEventListener=rem;loadMaplibre=old.loadMaplibre;n3Protocols=old.n3Protocols;v3Style=old.v3Style;}
}'''
async def main():
 url=serve(9362)
 async with async_playwright() as p:
  b,ctx,pg,log=await open_app(p,url,Mocks())
  try:
   await pg.evaluate('navigator.geolocation.clearWatch(GPS.watch);setFollow(false);')
   r=await pg.evaluate(TILES)
   check('cached valid tile: decoded once and URL revoked',r['valid']=={'done':1,'urls':0},r['valid'])
   check('invalid cached tile: error once and URL revoked',r['invalid']=={'done':2,'urls':0},r['invalid'])
   check('unloaded before cache reply: no src, URL or completion',r['delayed']=={'src':None,'done':2,'urls':0},r['delayed'])
   check('aborted tile: URL freed and no completion',r['removed']=={'done':2,'urls':0},r['removed'])
   r=await pg.evaluate(SIGNALS)
   check('settled success forgets cancellation handlers',r['success']==0,r)
   check('settled failure forgets cancellation handlers',r['failure']==0,r)
   check('cancel queued tasks and give back all occupied slots',r['stopped'] and r['queued']==0 and r['run']==0,r)
   r=await pg.evaluate(D3)
   check('3D gesture callbacks work while map is open',r['activeDown']==1 and r['released']==0,r)
   check('3D restarts: listeners do not accumulate',r['live']==[4,3] and r['after']==[0,0],r)
   check('no page errors',not log['errors'],log['errors'][:3])
  finally: await b.close()
 print(f'{sum(RES)}/{len(RES)} passed');sys.exit(0 if all(RES) else 1)
if __name__=='__main__': asyncio.run(main())
