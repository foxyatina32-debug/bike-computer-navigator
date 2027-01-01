"""A-11: linked route download observes existing import byte cap before parsing."""
import asyncio
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        m=Mocks(); m.pages['synthetic.example/small.gpx']=('a'*16,'application/gpx+xml'); m.pages['synthetic.example/large.gpx']=('a'*33,'application/gpx+xml')
        b,ctx,pg,log=await open_app(p,serve(9903),m)
        try:
            await pg.evaluate("IMP.file=32; S.urlProxy=false; lsSet('worker',null)")
            r=await pg.evaluate("fetchBuf('https://synthetic.example/large.gpx').then(x=>({ok:true,n:x.byteLength}),e=>({ok:false,msg:e.message}))")
            print('oversize:',r,flush=True); assert not r['ok'] and 'слишком большой' in r['msg'],r
            r=await pg.evaluate("fetchBuf('https://synthetic.example/small.gpx').then(x=>x.byteLength)"); assert r==16,r
            # Server emitting a stream without size header: production code must stop once bytes exceed the same cap.
            s=await pg.evaluate("""async()=>{const original=window.fetch;let cancelled=false;window.fetch=async()=>new Response(new ReadableStream({start(c){c.enqueue(new Uint8Array(20));c.enqueue(new Uint8Array(20));},cancel(){cancelled=true;}}));try{const r=await fetchBuf('https://synthetic.example/stream').then(x=>({ok:true}),e=>({ok:false,msg:e.message}));return {...r,cancelled};}finally{window.fetch=original;}}""")
            assert not s['ok'] and s['cancelled'],s
            print('PASS: direct size limit + ordinary response + stream cancellation',flush=True)
        finally: await b.close()
asyncio.run(main())
