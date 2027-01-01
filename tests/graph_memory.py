# Audit 231: overlapping fallback graph downloads are shared and heavy downloads run one at a time.
# A large graph response must be stopped before a full JSON parse/graph construction.
import asyncio, sys
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
RES=[]
def check(n, ok, info=None):
 RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + n + (f' — {info}' if info is not None else ''),flush=True)
PROBE='''async()=>{
 const old=overpass, offline=reallyOffline;reallyOffline=async()=>false;Graphs.online=null;let asked=[],max=0,active=0;
 const wait=()=>new Promise(r=>setTimeout(r,0)); const payload=(a,b)=>({elements:[{type:'node',id:1,lat:a[0],lon:a[1]},{type:'node',id:2,lat:b[0],lon:b[1]},{type:'way',id:3,nodes:[1,2],tags:{highway:'residential'}}]});
 const A=[[32.09,34.88],[32.091,34.88]], B=[[32.19,34.88],[32.191,34.88]], D=[[32.29,34.88],[32.291,34.88]];
 const a=new AbortController(),b=new AbortController(),c=new AbortController(),d=new AbortController();
 overpass=(q,p,part,sig)=>new Promise((ok,no)=>{active++;max=Math.max(max,active);let finished=false;const end=()=>{if(finished)return false;finished=true;active--;return true};const ll=q===overpassGraphQuery(...bboxOf(A,.02),90)?A:q===overpassGraphQuery(...bboxOf(B,.02),90)?B:D;const done=()=>{if(end())ok(payload(...ll))};sig.addEventListener('abort',()=>{if(end())no(cancelErr())},{once:true});asked.push({ll,done});});
 const run=(p,sig)=>builtinRoute(p,'xc','mixed',{sig,quiet:true}).then(r=>r.coords.length,e=>e.code||e.message);
 try{
  const pa=run(A,a.signal), pb=run(B,b.signal), pc=run(A,c.signal), pd=run(D,d.signal);
  for(let i=0;i<20;i++)await wait(); const initially=asked.length;const startA=asked.filter(q=>q.ll===A).length;
  // The shared A download must continue for C; queued D leaves without starting its network.
  a.abort();d.abort();await wait();const afterAbort=active;
  for(let i=0;i<20;i++){asked.forEach(r=>r.done());await wait();}
  const out=await Promise.all([pa,pb,pc,pd]);return {initially,startA,asked:asked.map(q=>q.ll===A?'A':q.ll===B?'B':'D'),afterAbort,max,out,active};
 }finally{overpass=old;reallyOffline=offline;Graphs.online=null;}
}'''
CAP='''async()=>{
 const old=window.fetch;let calls=0,released=false,chunks=0;
 const coords=[[32.09,34.88],[32.091,34.88]],j={elements:[{type:'node',id:1,lat:coords[0][0],lon:coords[0][1]},{type:'node',id:2,lat:coords[1][0],lon:coords[1][1]},{type:'way',id:3,nodes:[1,2],tags:{highway:'residential'}}]};
 const encoder=new TextEncoder(), start=encoder.encode('{"padding":"'),fill=encoder.encode('x'.repeat(1024*1024)), last=encoder.encode('",'+JSON.stringify(j).slice(1));
 const q=overpassGraphQuery(32.07,34.86,32.12,34.9,90), fakeStream=()=>new ReadableStream({start(c){c.enqueue(start);},pull(c){if(chunks++<14)c.enqueue(fill);else{c.enqueue(last);c.close()}},cancel(){released=true}});
 const attempt=async()=>{try{let r=await overpass(q);return r.elements.length;}catch(e){return e.code||e.message;}};
 try{
  window.fetch=(u,...args)=>{if(!String(u).includes('overpass'))return old(u,...args);calls++;return Promise.resolve(new Response(fakeStream(),{status:200}))};const stream=await attempt(), stats={calls,released,chunks};
  calls=0;let fullRead=false;window.fetch=(u,...args)=>{if(!String(u).includes('overpass'))return old(u,...args);calls++;return Promise.resolve(new Response(new ReadableStream({pull(c){fullRead=true;c.enqueue(encoder.encode(JSON.stringify(j)));c.close()}}),{status:200,headers:{'Content-Length':String(14*1024*1024)}}))};const header=await attempt(), hc={calls,fullRead};
  calls=0;window.fetch=(u,...args)=>{if(!String(u).includes('overpass'))return old(u,...args);calls++;return Promise.resolve(new Response(JSON.stringify(j),{status:200,headers:{'Content-Type':'application/json'}}))};const small=await attempt();
  return {stream,stats,header,hc,small,calls};
 }finally{window.fetch=old;}
}'''
async def main():
 url=serve(9372)
 async with async_playwright() as p:
  b,ctx,pg,log=await open_app(p,url,Mocks())
  try:
   await pg.evaluate('navigator.geolocation.clearWatch(GPS.watch);setFollow(false);')
   r=await pg.evaluate(PROBE)
   check('A/B/A: one heavy download at a time, shared A only once, queued D does not start',r['initially']==1 and r['startA']==1 and r['max']==1 and r['asked']==['A','B'],r)
   check('cancel only one A waiter, other finishes; cancelled queued D cannot start',r['out']==['CANCELLED',2,2,'CANCELLED'] and r['active']==0,r)
   r=await pg.evaluate(CAP)
   check('oversize stream: stopped and cancelled, no retry or full JSON',r['stream']=='GRAPH_TOO_LARGE' and r['stats']['calls']==1 and r['stats']['released'] and r['stats']['chunks']<15,r)
   check('oversize content-length: refused once',r['header']=='GRAPH_TOO_LARGE' and r['hc']['calls']==1,r)
   check('small graph answer remains supported',r['small']==3 and r['calls']==1,r)
   check('no page errors',not log['errors'],log['errors'][:3])
  finally: await b.close()
 print(f'{sum(RES)}/{len(RES)} passed');sys.exit(0 if all(RES) else 1)
if __name__=='__main__': asyncio.run(main())
