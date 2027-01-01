"""A-11: a single cloud record must be bounded before collecting parts or parsing."""
import asyncio
from playwright.async_api import async_playwright
from harness import serve, Mocks, open_app
async def main():
    async with async_playwright() as p:
        b,ctx,pg,log=await open_app(p,serve(9905),Mocks())
        try:
            r=await pg.evaluate("""async()=>{let orig=Sync.req;const old=Sync.MAX_BYTES;Sync.MAX_BYTES=64;let calls=0;try{const data=new TextEncoder().encode(JSON.stringify({n:'x'.repeat(120)}));const zipped=new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());const reject=async(fn)=>{try{await fn();return false;}catch{return true;}};const raw=await reject(()=>Sync.unpack(data,'none'));const gunzip=await reject(()=>Sync.unpack(zipped,'gzip'));const write=await reject(()=>Sync.pack({n:'x'.repeat(120)}));const small=await Sync.unpack(new TextEncoder().encode('{"n":"ok"}'),'none');Sync.req=async()=>{calls++;if(calls!==1)throw Error('unexpected part request');return {fields:{d:{booleanValue:false},n:{integerValue:'3'},z:{stringValue:'none'},b:{bytesValue:'e30='}}};};await reject(()=>Sync.down0('routes~test'));return {raw,gunzip,write,small,calls};}finally{Sync.req=orig;Sync.MAX_BYTES=old;}}""")
            print(r,flush=True);assert r=={'raw':True,'gunzip':True,'write':True,'small':{'n':'ok'},'calls':1},r
            print('PASS: bounded raw + decompressed and outgoing records, no excessive part read',flush=True)
        finally: await b.close()
asyncio.run(main())
