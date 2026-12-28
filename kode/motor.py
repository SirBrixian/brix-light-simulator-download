# SPDX-FileCopyrightText: 2026 Nicolai Brix
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motoren: holder scenen klar i Blender og svarer simulatoren på http://localhost:8787. Kun denne Mac kan nå den."""
import sys; sys.dont_write_bytecode=True   # programmet må ikke ændre sig selv
import os,json,re,time,queue,threading,math,subprocess,tempfile; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import scene
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
PROFIL=json.load(open(scene.K+'/profil.json'))
A=scene.T+'/app'; PORT=int(os.environ.get('LYS_PORT',8787)); LIVE=scene.DATA+'/live' if os.environ.get('LYS_DATA') else A+'/data/live'; Q=queue.Queue(); HL=json.load(open(scene.K+'/hal.json'))['hallux']; nr=int(time.time())%100000
KV={'hurtig':((640,360),16),'normal':((1280,720),64),'fin':((1600,900),256)}
def tal(v,a,b): v=float(v); assert math.isfinite(v); return max(a,min(b,v))
def rens(s):
    u={'id':'live','lamper':[],'ting':[]}
    for l in s['lamper'][:10]:
        assert l['type'] in scene.LAMPER; n={'id':str(l['id'])[:12],'type':l['type'],'rolle':str(l.get('rolle',''))[:20],'pct':tal(l['pct'],0,100),'paa':bool(l.get('paa',True)),'z':tal(l['z'],.2,4.2),'cct':tal(l.get('cct',5600),1000,20000)}
        if 'x' in l: n.update(x=tal(l['x'],-9,9),y=tal(l['y'],-9,12))
        else: n.update(az=tal(l['az'],-180,180),d=tal(l['d'],.5,8))
        if l.get('op'): n['op']=True
        if 'sz' in l: n['sz']=tal(l['sz'],0,3)
        if 'ss' in l: n['ss']=tal(l['ss'],-2,2)
        if 'sf' in l: n['sf']=tal(l['sf'],-2,2)
        if l.get('stativ') in('gulv','cstand','boom'): n['stativ']=l['stativ']
        if 'zoom' in l and 'zoom' in scene.LAMPER[n['type']]: z=scene.LAMPER[n['type']]['zoom']; n['zoom']=tal(l['zoom'],z[0][0],z[1][0])
        k=scene.LAMPER[n['type']]
        if k.get('pj'):
            n['kant']=tal(l.get('kant',0),0,100)
            if l.get('skaer'): n['skaer']=[tal(x,0,.9) for x in (l['skaer']+[0]*4)[:4]]
            if l.get('gobo') in scene.GOBO: n['gobo']=l['gobo']
        q=l.get('silk')
        if q and q.get('t') in scene.SILKS and not n.get('op') and k['form']!='roer' and n['type'] not in('1200d_diff','900c_bounce'):
            n['silk']={'t':q['t'],'a':.5,'w':tal(q['w'],.3,4),'h':tal(q['h'],.3,4)}; n['silk']['a']=tal(q['a'],.1,max(.1,min(3,(scene.sigt(n)-scene.pos(n)).length-.35)))
        u['lamper'].append(n)
    for t in s['ting'][:6]: u['ting'].append({'id':'t','type':t.get('type') if t.get('type') in scene.TING else 'molton','az':tal(t['az'],-180,180),'d':tal(t['d'],.4,5),'z':tal(t['z'],.3,3),'w':tal(t['w'],.3,4),'h':tal(t['h'],.3,3)})
    c=s.get('cam')
    if c:
        u['cam']={}
        assert 'A' in c
        for n in [x for x in 'ABCDEF' if x in c]:
            k=c[n]; ob=scene.KAM['objektiver'][k['obj']]; assert k['krop'] in scene.KAM['kroppe']
            u['cam'][n]={'krop':k['krop'],'obj':k['obj'],'mm':tal(k['mm'],*ob['mm']),'T':tal(k['T'],ob['T'],22),'iso':tal(k['iso'],100,25600),'ev':tal(k['ev'],-10,4),'pos':[tal(k['pos'][0],-6,6),tal(k['pos'][1],-8,8),tal(k['pos'][2],.2,3)],'aim':[tal(v,-2,3) for v in k['aim']]}
    q=s.get('rum')
    if q and q.get('t') in scene.RUM: u['rum']={'t':q['t'],'v':tal(q.get('v',4),1.5,10)}
    u['hal']=tal(s.get('hal',30),0,500)
    return u
EG=scene.DATA+'/egne'
def egne():
    r=[]
    for f in sorted(os.listdir(EG)):
        if f.endswith('.json'):
            try: r.append(json.load(open(f'{EG}/{f}')))
            except Exception as e: print('FEJL',f,e,flush=True)
    return r
def gem_egen(d):
    """Gemmer i egne/. Findes navnet i forvejen, flyttes den gamle til _arkiv."""
    navn=' '.join(str(d['navn']).split())[:50]; fil=re.sub(r'[^0-9A-Za-zÆØÅæøå_-]+','_',navn).strip('_'); assert fil,'Enter a name'
    u=rens(d['setup']); u.update(id='egen_'+fil,navn=navn,kort=navn,hvad='Your own scenario.',note=str(d.get('note',''))[:600],hvorfor='',koeb='')
    f=f'{EG}/{fil}.json'
    if os.path.exists(f): os.rename(f,f'{scene.DATA}/_arkiv/{fil}_{int(time.time())}.json')
    json.dump(u,open(f,'w'),ensure_ascii=False,indent=1); return u
CHROME='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'; PDF=scene.DATA+'/PDF'; plaas=threading.Lock()
def lav_pdf(d):
    """Gemmer PDF/<navn>_vNN.pdf og åbner den. Den forrige version flyttes til PDF/_arkiv."""
    navn=' '.join(str(d['navn']).split())[:50]; fil=re.sub(r'[^0-9A-Za-zÆØÅæøå_-]+','_',navn).strip('_') or 'Lighting_plan'
    if not os.path.exists(CHROME): raise Exception('Print needs Google Chrome on this Mac')
    with plaas,tempfile.TemporaryDirectory() as t:
        os.makedirs(PDF+'/_arkiv',exist_ok=True); open(t+'/p.html','w').write(str(d['html']))
        c=subprocess.Popen([CHROME,'--headless','--disable-gpu','--no-first-run','--disable-extensions','--disable-background-networking','--user-data-dir='+t+'/profil','--no-pdf-header-footer','--print-to-pdf='+t+'/p.pdf','file://'+t+'/p.html'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try: c.wait(60)
        except subprocess.TimeoutExpired: c.kill(); c.wait()
        b=open(t+'/p.pdf','rb').read() if os.path.exists(t+'/p.pdf') else b''
        if b[:5]!=b'%PDF-' or b'%%EOF' not in b[-1024:]: raise Exception('Chrome did not make a PDF')
        m=re.compile(re.escape(fil)+r'_v(\d+)\.pdf$'); gl=[(int(q[1]),f,x) for f in(PDF,PDF+'/_arkiv') for x in os.listdir(f) if (q:=m.match(x))]
        ud=f"{fil}_v{max([v for v,_,_ in gl],default=0)+1:02d}.pdf"; open(f'{PDF}/{ud}','wb').write(b)
        for _,f,x in gl:
            if f==PDF: os.rename(f'{PDF}/{x}',f'{PDF}/_arkiv/{x}')
    if 'LYS_DATA' in os.environ or 'LYS_PORT' not in os.environ: subprocess.run(['open',f'{PDF}/{ud}'])
    return {'fil':ud}
class H(SimpleHTTPRequestHandler):
    def __init__(s,*a,**k): super().__init__(*a,directory=A,**k)
    def log_message(s,*a): pass
    def translate_path(s,p):
        q=p.split('?')[0]; return f'{LIVE}/{os.path.basename(q)}' if q.startswith('/data/live/') else super().translate_path(p)
    def ok(s): return s.headers.get('Host','').split(':')[0] in('localhost','127.0.0.1')
    def end_headers(s): s.send_header('Cache-Control','no-store'); super().end_headers()
    def js(s,o,c=200): b=json.dumps(o,ensure_ascii=False).encode(); s.send_response(c); s.send_header('Content-Type','application/json; charset=utf-8'); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        if not s.ok(): return s.send_error(403)
        if s.path=='/api/start': return s.js({'setups':scene.SETUPS,'lamper':scene.LAMPER,'profil':PROFIL,'cam':scene.CAM,'hoved':list(scene.HOVED),'hallux':HL,'kam':scene.KAM,'ting':scene.TING,'silks':scene.SILKS,'rum':{k:v[0] for k,v in scene.RUM.items()},'egne':egne()})
        super().do_GET()
    def do_POST(s):
        if not s.ok() or s.headers.get('Origin','') not in(f'http://localhost:{PORT}',f'http://127.0.0.1:{PORT}'): return s.send_error(403)
        n=int(s.headers.get('Content-Length',0))
        if n>(3e7 if s.path=='/api/print' else 65536): return s.send_error(413)
        try:
            d=json.loads(s.rfile.read(n))
            if s.path=='/api/gem': return s.js(gem_egen(d))
            if s.path=='/api/print':
                try: return s.js(lav_pdf(d))
                except Exception as e: return s.js({'fejl':str(e)},500)
            j={'art':s.path,'stor':d.get('stor')==True,'setup':rens(d['setup']),'lag':str(d.get('lag',''))[:12],'cam':d.get('cam','A'),'kv':d.get('kv','normal'),'ev':threading.Event()}; assert j['cam'] in (j['setup'].get('cam') or scene.CAM) and j['kv'] in KV and s.path in('/api/lag','/api/saet','/api/live') and (s.path!='/api/lag' or j['lag']=='hal' or j['lag'] in [l['id'] for l in j['setup']['lamper']])
            if s.path=='/api/live': j['v']={str(k)[:12]:[tal(x,0,1e4) for x in w[:3]] for k,w in list(d['v'].items())[:12]}
        except Exception as e: return s.js({'fejl':'Invalid message: '+str(e)},400)
        Q.put(j); j['ev'].wait(180); s.js(j.get('svar') or {'fejl':'The engine did not answer'},200 if j.get('svar') and 'fejl' not in j['svar'] else 500)
def web(f): return 'data/live/'+os.path.basename(f) if f.startswith(LIVE) else os.path.relpath(f,A)
def gem_lag(sim,su,lid,cam,kv,f):
    r,spp=KV[kv]; scene.pak(sim.lag(su,lid,cam,r,spp)[::-1]).tofile(f); return {'url':web(f),'w':r[0],'h':r[1]}
def pas_paa():
    """Lukker motoren, hvis programmet, der startede den, er væk."""
    far=os.getppid()
    while os.getppid()==far: time.sleep(1)
    os._exit(0)
if __name__=='__main__':
    if 'LYS_DATA' in os.environ: threading.Thread(target=pas_paa,daemon=True).start()
    for m in(LIVE,EG,scene.DATA+'/_arkiv',scene.DATA+'/test'): os.makedirs(m,exist_ok=True)
    sim=scene.Sim(); sa=scene.Saet(sim)
    if '--forud' in sys.argv:
        vil=sys.argv[sys.argv.index('--forud')+1].split(',')
        for su in scene.SETUPS:
            if su['id'] not in vil: continue
            os.makedirs(f"{A}/data/{su['id']}",exist_ok=True); t=time.time()
            for c in '' if '--kun-saet' in sys.argv else 'AB':
                for l in [x for x in ['hal']+[x['id'] for x in su['lamper']] if '--lag' not in sys.argv or x in sys.argv[sys.argv.index('--lag')+1].split(',')]: gem_lag(sim,su,l,c,'normal',f"{A}/data/{su['id']}/{c}_{l}.bin")
            sa.billede(su,f"{A}/data/{su['id']}/saet.jpg"); json.dump(sa.maerker,open(f"{A}/data/{su['id']}/saet.json",'w'),ensure_ascii=False); print('FORUD',su['id'],round(time.time()-t,1),'alt med' if sa.alt_med else 'IKKE ALT MED',flush=True)
        sys.exit()
    if '--ramme' in sys.argv: sa.ramme(); sys.exit()
    t=time.time(); sim.lag(scene.SETUPS[0],'hal','A',(320,180),4)   # opvarmning: hallen først, ellers oversætter Metal nye kerner i flere minutter
    for l in('key','haar'): sim.lag(scene.SETUPS[0],l,'B',(320,180),4)
    for c in 'AB': sim.live(scene.SETUPS[0],c,{'hal':[.05]*3,'key':[.002]*3,'haar':[.001]*3})   # så første træk ikke hakker
    print('VARM',round(time.time()-t,1),flush=True)
    ThreadingHTTPServer.request_queue_size=64; srv=ThreadingHTTPServer(('127.0.0.1',PORT),H); threading.Thread(target=srv.serve_forever,daemon=True).start(); print(f'KLAR http://localhost:{PORT}',flush=True)
    while True:
        j=Q.get(); t=time.time(); nr+=1
        try:
            if j['art']=='/api/saet': f=f'{LIVE}/saet_{nr}.jpg'; sa.billede(j['setup'],f,*(((1920,1080),64) if j['stor'] else ())); j['svar']={'url':web(f),'maerker':sa.maerker,'alt_med':sa.alt_med,'stativ_fri':sa.stativ_fri}
            elif j['art']=='/api/live': f=f'{LIVE}/{nr}.bin'; scene.pak(sim.live(j['setup'],j['cam'],j['v'])[::-1]).tofile(f); j['svar']={'url':web(f),'w':320,'h':180}
            else: j['svar']=gem_lag(sim,j['setup'],j['lag'],j['cam'],j['kv'],f'{LIVE}/{nr}.bin')
            j['svar']['tid']=round(time.time()-t,2)
            g=sorted((os.path.getmtime(p),p) for p in (f'{LIVE}/'+x for x in os.listdir(LIVE)))
            for _,p in g[:-60]: os.remove(p)   # kun motorens egne midlertidige lag
        except Exception as e: j['svar']={'fejl':str(e)}; print('FEJL',e,flush=True)
        j['ev'].set()
