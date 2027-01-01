"""A-04: protect local records from a collision with another account. Fake Firebase only."""
import asyncio
from harness import serve, Mocks
from account import Firebase, phone, synced
from acctswitch import sign
from playwright.async_api import async_playwright

ROUTE = """name => ({id:'same_route',name,coords:[[32.1,34.8,2],[32.11,34.81,3]],dist:1500,asc:1,created:1,src:'test',wpts:[]})"""
async def put(pg,name):
    await pg.evaluate(f"async n => {{await DB.put('routes', ({ROUTE})(n)); await Sync.run();}}",name)
async def raw(pg):
    return await pg.evaluate("DB.tx('routes','readonly',s=>s.get('same_route')).then(r=>r&&r.name)")
async def main():
    fb=Firebase(); url=serve(9902)
    async with async_playwright() as p:
        a,ca,pa,la=await phone(p,url,Mocks(),fb)
        b,cb,pb,lb=await phone(p,url,Mocks(),fb)
        try:
            await put(pa,'A local'); await sign(pa,'a-collision@example.invalid',True)
            u1=fb.users['a-collision@example.invalid']['uid']
            await put(pb,'B remote'); await sign(pb,'b-collision@example.invalid',True)
            u2=fb.users['b-collision@example.invalid']['uid']
            assert 'routes~same_route' in fb.items(u1) and 'routes~same_route' in fb.items(u2)
            # Switch the first synthetic app to account B; raw DB must retain A, B remote remains unchanged.
            await pa.evaluate('Acct.out(); clearTimeout(Sync.t); renderAcct()'); await sign(pa,'b-collision@example.invalid',False)
            r=await raw(pa); print('A phone raw route after B sync:',r,flush=True)
            assert r=='A local', 'cross-account synchronization overwrote A local record'
            assert await pa.evaluate("lsGet('syncOwn',{})['routes~same_route']")==u1
            assert await pa.evaluate("DB.all('routes').then(x=>x.every(r=>r.id!=='same_route'))")
            assert await pa.evaluate("Sync.conflicts") == 1
            # B deletion must not affect A's stored data.
            await pb.evaluate("DB.del('routes','same_route').then(()=>Sync.run())"); await synced(pb)
            await pa.evaluate('Sync.run()'); await synced(pa)
            assert await raw(pa)=='A local', 'remote deletion erased a foreign local record'
            # Returning A reveals the original and its cloud record is unchanged.
            await pa.evaluate('Acct.out(); clearTimeout(Sync.t); renderAcct()'); await sign(pa,'a-collision@example.invalid',False)
            assert await pa.evaluate("DB.all('routes').then(x=>x.some(r=>r.id==='same_route'&&r.name==='A local'))")
            assert not fb.items(u1)['routes~same_route'].get('d',{}).get('booleanValue')
            print('PASS: foreign data not overwritten, deleted or made visible; return to A restores original',flush=True)
        finally:
            await a.close(); await b.close()
asyncio.run(main())
