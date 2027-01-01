"""Regressions: route shape mismatch, OSM omissions, catalogue mixed direction facts."""
import asyncio, os, sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from harness import serve, Mocks, open_app
from playwright.async_api import async_playwright
from v177 import pt
RES=[]
def check(n, ok, d=None):
    RES.append(bool(ok)); print(('PASS ' if ok else 'FAIL ')+n+' — '+str(d),flush=True)
async def main():
    async with async_playwright() as p:
        b,ctx,pg,log=await open_app(p,serve(9238),Mocks())
        st=await pg.evaluate("""() => {
        const q={km:10,type:'loop',climb:'any',terrain:'off',diff:'any'}, me=[32.09,34.88];
        const one=genItem({kind:'mine',name:'One way',line:[me,[32.18,34.88]],len:10000},me);
        const loop=genItem({kind:'mine',name:'Loop',line:[me,[32.13,34.88],me],len:10000},me);
        const near=genItem({kind:'mine',line:[me,[32.13,34.88],[32.0918,34.88]],len:10000},me);
        return {one:genDiffers(q,one), loop:genDiffers(q,loop), inverse:genDiffers({...q,type:'one'},loop), edge:[near.loop,isLoopCoords(near.line)]};
        }""")
        check('requested shape mismatch is marked and closure threshold consistent',bool(st['one']) and not st['loop'] and bool(st['inverse']) and st['edge']==[False,False],st)
        st=await pg.evaluate("""() => {
        const line=joinWays([[[32.09,34.88],[32.106,34.88]],[[32.11,34.88],[32.115,34.88]]]);
        const it={kind:'mtb',name:'Split relation',tags:{name:'Split relation'},line,parts:[[[32.09,34.88],[32.106,34.88]],[[32.11,34.88],[32.115,34.88]]]};
        nearPreview(it);
        return {len:Math.round(cumDist(line).pop()), warning:gapTxt(it),popup:trailPopup(it),preview:$('#nr-pv-w').textContent};
        }""")
        check('omitted OSM relation fragments warned, disconnected pieces not joined', st['len']<1800 and 'не включен' in st['warning'] and 'не включен' in st['popup'] and 'не включен' in st['preview'],{k:v for k,v in st.items() if k!='popup'})
        st=await pg.evaluate("""() => {
        const own='<body><h1>מסלול</h1><p>נקודת התחלה 32.1, 34.8</p><p>חוזר לנקודת ההתחלה</p>';
        return [rkParse(own+'<aside>נקודה לנקודה</aside></body>','u').t,
        rkParse(own+'</body>','u').t,
        rkParse(own+'<p>כיווניות: לולאה</p><aside>נקודה לנקודה</aside></body>','u').t];
        }""")
        check('catalogue does not mistake another recommendation for own direction',st[0] in ['loop',''] and st[1:]==['loop','loop'],st)
        check('no JS errors',not log['errors'],log['errors'][:3]); await b.close()
    print(f'{sum(RES)}/{len(RES)} passed',flush=True); sys.exit(0 if all(RES) else 1)
if __name__=='__main__':asyncio.run(main())
