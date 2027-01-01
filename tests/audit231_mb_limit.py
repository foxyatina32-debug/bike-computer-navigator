"""A-10: oversized offline map is refused before allocating SQL or file buffer."""
import asyncio
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b,ctx,pg,log=await open_app(p,serve(9904),Mocks())
        try:
            r=await pg.evaluate("""async()=>{let sqlCalls=0,reads=0;const old=sql;try{sql=async()=>{sqlCalls++;throw Error('SQL called');};const blob={size:MB_ROOM+1,arrayBuffer:async()=>{reads++;return new ArrayBuffer(0)}};let msg='';try{await openMb({id:'big',size:1,blob})}catch(e){msg=e.message}return {sqlCalls,reads,msg};}finally{sql=old;}}""")
            print(r,flush=True);assert r['sqlCalls']==0 and r['reads']==0 and 'слишком' in r['msg'],r
            print('PASS: oversized file never reaches SQL or arrayBuffer',flush=True)
        finally: await b.close()
asyncio.run(main())
