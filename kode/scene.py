# SPDX-FileCopyrightText: 2026 Nicolai Brix
# SPDX-License-Identifier: GPL-3.0-or-later
"""Scenen: person, hal, kameraer og lamper. Enhed: 1 W/m2 i Cycles = 1 lux. Lampen renderes altid hvid og ved 100 %."""
import bpy, os, math, json, time
import numpy as np
from mathutils import Vector
K=os.path.dirname(os.path.abspath(__file__)); T=os.path.dirname(K); DATA=os.environ.get('LYS_DATA') or T   # i programmet ligger alt, der gemmes, uden for programmet
LAMPER=json.load(open(K+'/lamper.json')); SETUPS=json.load(open(K+'/setups.json'))
HOVED=Vector((0,0,1.36))
ROTG=float(os.environ.get('ROT','-218'))
CAM={'A':dict(pos=(0,-3.45,1.30),aim=(0,0,1.03),mm=56,T=2.9,krop='FX5',obj='laowa',iso=800,ev=0),'B':dict(pos=(1.72,-1.55,1.38),aim=(0,0,1.3266),mm=110,T=2.8,krop='FX3',obj='s50150',iso=800,ev=0)}
KAM=json.load(open(K+'/kameraer.json')); SILKS=json.load(open(K+'/silks.json')); GOBO=('vindue','persienne','loev')
TING={'molton':('Black molton',1.3,2.0),'flag':('Black flag',.6,.9),'hvid':('White surface',1.0,1.0)}
def pos(l):
    if 'x' in l: return Vector((l['x'],l['y'],l['z']))
    a=math.radians(l['az']); return Vector((math.sin(a)*l['d'],-math.cos(a)*l['d'],l['z']))
def sigt(l):
    """Punktet lampen peger på. sz = højde, ss = meter til siden, set fra lampen. Uden dem peger den på ansigtet."""
    if l.get('op'): return pos(l)+Vector((0,0.0001,1))
    p=pos(l); r=math.hypot(p.x,p.y); q=l.get('ss',0); z=l.get('sz',HOVED.z)
    if r<OVER: return Vector((q,-l.get('sf',0),z))   # hænger over personen: ss = til siden, sf = frem mod A-cam
    return Vector((-p.y/r*q,p.x/r*q,z))
OVER=.55
def silkpos(l):
    """Silken hænger vinkelret på lampens sigte, a meter foran lampen."""
    p=pos(l); return p+(sigt(l)-p).normalized()*l['silk']['a']
def stativtype(l): return l.get('stativ') or ('cstand' if l.get('rolle')=='Hårlys' or math.hypot(pos(l).x,pos(l).y)<OVER else 'gulv')
def stativplads(st,laengde,cams,andet):
    """Finder gulvplads til C-stand eller boom: uden for alle kamerabilleder og fri af personen og det andet udstyr."""
    ks=[]
    for k in cams.values():
        p=Vector(k['pos']); f=(Vector(k['aim'])-p).normalized(); r=f.cross(Vector((0,0,1))).normalized(); ks.append((p,f,r,r.cross(f),KAM['kroppe'][k['krop']]['sw']/2/k['mm']))
    def ses(q): return any((d:=(q-p).dot(f))>0 and abs((q-p).dot(r))<d*t+.012 and abs((q-p).dot(u))<d*t*9/16+.012 for p,f,r,u,t in ks)
    bedst=None
    for i in range(72):
        a=i*math.pi/36; g=Vector((st.x+laengde*math.cos(a),st.y+laengde*math.sin(a),0)); top=st.z-.1
        for ben in[x*.175 for x in range(12)]:
            pk=[Vector((g.x,g.y,top*j/12)) for j in range(13)]+[g+Vector((0,0,top))*(1-j/8)+Vector((st.x,st.y,st.z))*(j/8) for j in range(9)]
            for j in range(3):
                b=j*2.094+ben
                pk+=[Vector((g.x+.42*math.cos(b)*h,g.y+.42*math.sin(b)*h,.32-.3*h)) for h in[x/16 for x in range(1,17)]]
            n=sum(ses(q) for q in pk); fri=min([math.hypot(g.x,g.y)-.35]+[math.hypot(g.x-v.x,g.y-v.y) for v in andet]); v=(n,-min(fri,.7),abs(math.cos(a))<.3)
            if bedst is None or v<bedst[0]: bedst=(v,g,ben)
    return bedst[1],bedst[2],bedst[0][0]==0
def straale(l):
    """Vinkel (halv styrke, hele keglen) og candela. Fresnel: lige linje i log mellem producentens to målinger."""
    k=LAMPER[l['type']]
    if 'zoom' not in k: return k.get('vinkel'),k['cd']
    (a,ca),(b,cb)=k['zoom']; v=max(a,min(b,l.get('zoom',k['vinkel']))); return v,math.exp(math.log(ca)+(math.log(cb)-math.log(ca))*math.log(v/a)/math.log(b/a))
# Hvidt og sort rum: vægfarve, gulvfarve og loftlysets styrke. Styrken er målt i rumproev.py, så rumlyset har samme skala som hallens
RUM={'hvid':('White room',.8,.6,289),'sort':('Black room',.015,.03,786)}
def rummaal(su):
    """Halv bredde, bagvæg, forvæg og højde. Rummet vokser, hvis udstyr står uden for det. Samme regnestykke som rumMaal på siden."""
    p=[pos(l) for l in su['lamper']]+[pos(t) for t in su['ting']]+[Vector(k['pos']) for k in (su.get('cam') or CAM).values()]
    return max([5]+[abs(q.x)+.5 for q in p]),max([su['rum']['v']]+[q.y+.5 for q in p]),min([-6.5]+[q.y-.5 for q in p]),max([4.5]+[q.z+.3 for q in p])
def look(o,p,aim): o.location=p; o.rotation_euler=(Vector(aim)-Vector(p)).to_track_quat('-Z','Y').to_euler()
class Sim:
    def __init__(s):
        bpy.ops.wm.open_mainfile(filepath=T+'/app/person.blend'); s.sc=sc=bpy.context.scene
        pr=bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type='METAL'; pr.get_devices(); pr.kernel_optimization_level='OFF'
        for d in pr.devices: d.use=d.type=='METAL'
        sc.render.engine='CYCLES'; c=sc.cycles; c.device='GPU'; c.use_denoising=True; c.denoiser='OPENIMAGEDENOISE'; c.max_bounces=6; c.sample_clamp_indirect=0; c.caustics_reflective=c.caustics_refractive=False
        c.use_adaptive_sampling=True; c.adaptive_threshold=0.02; sc.render.use_persistent_data=True
        sc.render.image_settings.file_format='OPEN_EXR'; sc.render.image_settings.color_depth='16'; sc.view_settings.view_transform='Raw'
        s.rum(); s.cams={}
        for n,k in CAM.items():
            cd=bpy.data.cameras.new(n); o=bpy.data.objects.new('KAM_'+n,cd); sc.collection.objects.link(o); s.cams[n]=o; s.stil(n,k)
        bpy.ops.mesh.primitive_cylinder_add(radius=.17,depth=.5,location=(0,.12,.27)); st=bpy.context.object; import sys; sys.path.insert(0,K); import mat; st.data.materials.append(mat.cloth('SKAMMEL',(.05,.04,.035),.6,200))
        s.tmp=[]
    def stil(s,n,k):
        if n not in s.cams: o=bpy.data.objects.new('KAM_'+n,bpy.data.cameras.new(n)); s.sc.collection.objects.link(o); s.cams[n]=o
        o=s.cams[n]; cd=o.data; cd.sensor_width=KAM['kroppe'][k['krop']]['sw']; cd.lens=k['mm']; look(o,k['pos'],k['aim'])
        cd.dof.use_dof=True; cd.dof.aperture_fstop=k['T']; cd.dof.aperture_blades=KAM['objektiver'][k['obj']]['blade']; cd.dof.focus_distance=max(.15,(Vector(k['pos'])-HOVED).length-0.09)
    def rum(s):
        sc=s.sc; hdr=T+'/downloads/hdri/empty_warehouse_01_4k.hdr'; im=bpy.data.images.load(hdr); ROT=math.radians(ROTG)
        w=bpy.data.worlds.new('HAL'); sc.world=w; w.use_nodes=True; t=w.node_tree; bg=t.nodes['Background']; e=t.nodes.new('ShaderNodeTexEnvironment'); e.image=im
        m=t.nodes.new('ShaderNodeMapping'); g=t.nodes.new('ShaderNodeTexCoord'); m.inputs['Rotation'].default_value[2]=ROT
        t.links.new(g.outputs['Generated'],m.inputs[0]); t.links.new(m.outputs[0],e.inputs[0]); t.links.new(e.outputs[0],bg.inputs[0]); s.bg=bg
        bpy.ops.mesh.primitive_cube_add(size=1,location=(0,4,2.3)); o=s.box=bpy.context.object; o.name='RUM'; o.scale=(26,34,4.6)
        def mk(name,emis):
            mt=bpy.data.materials.new(name); mt.use_nodes=True; t=mt.node_tree; t.nodes.clear(); N=t.nodes.new; L=t.links.new
            ge=N('ShaderNodeNewGeometry'); sub=N('ShaderNodeVectorMath'); sub.operation='SUBTRACT'; sub.inputs[1].default_value=(0,-1.2,1.55); L(ge.outputs['Position'],sub.inputs[0])
            nm=N('ShaderNodeVectorMath'); nm.operation='NORMALIZE'; L(sub.outputs[0],nm.inputs[0]); mp=N('ShaderNodeMapping'); mp.inputs['Rotation'].default_value[2]=ROT; L(nm.outputs[0],mp.inputs[0])
            en=N('ShaderNodeTexEnvironment'); en.image=im; L(mp.outputs[0],en.inputs[0]); ou=N('ShaderNodeOutputMaterial')
            if emis: b=N('ShaderNodeEmission'); L(en.outputs[0],b.inputs[0]); L(b.outputs[0],ou.inputs[0]); s.emi=b
            else:
                mi=N('ShaderNodeVectorMath'); mi.operation='SCALE'; mi.inputs['Scale'].default_value=1.7; L(en.outputs[0],mi.inputs[0]); cl=N('ShaderNodeVectorMath'); cl.operation='MINIMUM'; cl.inputs[1].default_value=(.7,.7,.7); L(mi.outputs[0],cl.inputs[0])
                b=N('ShaderNodeBsdfDiffuse'); L(cl.outputs[0],b.inputs[0]); L(b.outputs[0],ou.inputs[0])
            return mt
        s.m_em=mk('RUM_EMI',True); s.m_di=mk('RUM_DIF',False); o.data.materials.append(s.m_di)
        s.m_rum={}; s.rt=None
        for n,(_,va,gu,_) in RUM.items():
            mt=bpy.data.materials.new('RUM_'+n); mt.use_nodes=True; t=mt.node_tree; t.nodes.clear(); N=t.nodes.new; L=t.links.new
            ge=N('ShaderNodeNewGeometry'); sp=N('ShaderNodeSeparateXYZ'); L(ge.outputs['Position'],sp.inputs[0]); c=N('ShaderNodeMapRange'); c.inputs['From Min'].default_value=.002; c.inputs['From Max'].default_value=.004; c.inputs['To Min'].default_value=gu; c.inputs['To Max'].default_value=va; L(sp.outputs[2],c.inputs[0])
            b=N('ShaderNodeBsdfDiffuse'); L(c.outputs[0],b.inputs[0]); tr=N('ShaderNodeBsdfTransparent'); mx=N('ShaderNodeMixShader'); lp=N('ShaderNodeLightPath'); ou=N('ShaderNodeOutputMaterial')
            # set udefra er væggen gennemsigtig for kameraet, så oversigten kan se ind i rummet
            iv=N('ShaderNodeMath'); iv.operation='SUBTRACT'; iv.inputs[0].default_value=1; L(ge.outputs['Backfacing'],iv.inputs[1]); og=N('ShaderNodeMath'); og.operation='MULTIPLY'; L(iv.outputs[0],og.inputs[0]); L(lp.outputs['Is Camera Ray'],og.inputs[1])
            L(og.outputs[0],mx.inputs[0]); L(b.outputs[0],mx.inputs[1]); L(tr.outputs[0],mx.inputs[2]); L(mx.outputs[0],ou.inputs[0]); s.m_rum[n]=mt
        d=bpy.data.lights.new('LOFT','AREA'); d.shape='SQUARE'; d.size=3; s.loft=bpy.data.objects.new('LOFT',d); sc.collection.objects.link(s.loft); s.loft.visible_camera=False; s.loft.hide_render=True
    def saetrum(s,su):
        q=su.get('rum'); s.rt=q['t'] if q else None; s.sc.cycles.max_bounces=12 if s.rt=='hvid' else 6
        if q: x,b,f,h=rummaal(su); s.box.location=(0,(b+f)/2,h/2); s.box.scale=(2*x,b-f,h); s.loft.location=(0,0,h-.05)
        else: s.box.location=(0,4,2.3); s.box.scale=(26,34,4.6)
    def hal(s,on):
        s.loft.hide_render=not(s.rt and on)
        if s.rt:
            s.bg.inputs[1].default_value=0; s.box.data.materials[0]=s.m_rum[s.rt]; s.loft.data.energy=RUM[s.rt][3]*s.halk
            for a in('visible_diffuse','visible_glossy','visible_shadow','visible_transmission'): setattr(s.box,a,True)
            return
        s.bg.inputs[1].default_value=s.halk if on else 0; s.box.data.materials[0]=s.m_em if on else s.m_di; s.emi.inputs[1].default_value=s.halk
        for a in('visible_diffuse','visible_glossy','visible_shadow','visible_transmission'): setattr(s.box,a,not on)
    halk=1.0; sidst=None
    def clear(s):
        s.sidst=None
        for o in s.tmp:
            d=o.data; bpy.data.objects.remove(o)
        s.tmp=[]
    def lampe(s,l):
        k=LAMPER[l['type']]; p=pos(l); aim=sigt(l); vk,cd=straale(l)
        if k['form'] in('disk','rect'):
            d=bpy.data.lights.new('L','AREA'); d.shape='DISK' if k['form']=='disk' else 'RECTANGLE'; d.size=k['w']; d.size_y=k['h']; d.spread=math.radians(k['spread'])
            # Lambert: I0 = P/pi. Spread bevarer effekten og samler lyset; KAL er målt i kalib.py
            d.energy=math.pi*k['cd']*KAL.get(l['type'],1); o=bpy.data.objects.new('L',d); s.sc.collection.objects.link(o); look(o,p,aim); o.visible_camera=False
        elif k['form']=='spot':
            d=bpy.data.lights.new('L','SPOT'); d.spot_size=2*math.acos(2*math.cos(math.radians(vk/2))-1); d.spot_blend=0 if k.get('pj') else 1; d.shadow_soft_size=math.hypot(k['r'],l['silk']['a']*math.tan(math.radians(SILKS[l['silk']['t']]['grader']))) if l.get('silk') else k['r']
            d.energy=4*math.pi*cd*KAL.get(l['type'],1); 
            if k.get('pj'): d.spot_size=math.radians(vk); s._linse(d,l,vk)
            o=bpy.data.objects.new('L',d); s.sc.collection.objects.link(o); look(o,p,aim); o.visible_camera=False
        else:
            bpy.ops.mesh.primitive_cylinder_add(radius=k['r'],depth=k['w'],location=p,vertices=24); o=bpy.context.object
            m=bpy.data.materials.new('ROER'); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); e=t.nodes.new('ShaderNodeEmission'); u=t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(e.outputs[0],u.inputs[0])
            e.inputs[1].default_value=k['cd']/(2*k['r']*k['w']); o.data.materials.append(m)   # radians = I / projiceret areal
        s.tmp.append(o); return o
    def _linse(s,d,l,vk):
        """Projektionslinse: jævn cirkel med kant, fire skær og gobo. u er mod højre og v opad, set fra lampen, -1 til 1."""
        d.use_nodes=True; t=d.node_tree; t.nodes.clear(); N=t.nodes.new; T=math.tan(math.radians(vk/2)); e=.02+.5*l.get('kant',0)/100
        def m(op,*a):
            n=N('ShaderNodeMath'); n.operation=op
            for i,x in enumerate(a):
                if isinstance(x,(int,float)): n.inputs[i].default_value=x
                else: t.links.new(x,n.inputs[i])
            return n.outputs[0]
        def trin(x,b=e):   # 0 til 1 blødt omkring x=0
            n=N('ShaderNodeMapRange'); n.interpolation_type='SMOOTHSTEP'; n.inputs['From Min'].default_value=-b/2; n.inputs['From Max'].default_value=b/2; t.links.new(x,n.inputs['Value']); return n.outputs['Result']
        c=N('ShaderNodeTexCoord'); q=N('ShaderNodeSeparateXYZ'); t.links.new(c.outputs['Normal'],q.inputs[0]); z=m('MULTIPLY',m('ABSOLUTE',q.outputs[2]),T); u=m('DIVIDE',q.outputs[0],z); v=m('DIVIDE',q.outputs[1],z)
        f=trin(m('SUBTRACT',1-e/2,m('SQRT',m('ADD',m('MULTIPLY',u,u),m('MULTIPLY',v,v))))); sk=l.get('skaer') or [0]*4
        for x,a in((m('ADD',u,1-2*sk[0]),sk[0]),(m('SUBTRACT',1-2*sk[1],u),sk[1]),(m('SUBTRACT',1-2*sk[2],v),sk[2]),(m('ADD',v,1-2*sk[3]),sk[3])):
            if a>0: f=m('MULTIPLY',f,trin(x))
        g=l.get('gobo')
        if g=='vindue':
            for x,b in((u,.62),(v,.74)): f=m('MULTIPLY',f,trin(m('SUBTRACT',b,m('ABSOLUTE',x))))
            f=m('MULTIPLY',f,trin(m('SUBTRACT',m('ABSOLUTE',u),.05))); f=m('MULTIPLY',f,trin(m('SUBTRACT',m('ABSOLUTE',m('SUBTRACT',m('ABSOLUTE',v),.25)),.05)))
        if g=='persienne': f=m('MULTIPLY',f,trin(m('SUBTRACT',m('PINGPONG',m('ADD',v,2),.12),.05),min(e,.1)))
        if g=='loev':
            co=N('ShaderNodeCombineXYZ'); t.links.new(u,co.inputs[0]); t.links.new(v,co.inputs[1]); n=N('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=3.2; n.inputs['Detail'].default_value=3; t.links.new(co.outputs[0],n.inputs['Vector']); f=m('MULTIPLY',f,trin(m('SUBTRACT',n.outputs[0],.5),.03+e*.4))
        em=N('ShaderNodeEmission'); ou=N('ShaderNodeOutputLight'); t.links.new(f,em.inputs['Strength']); t.links.new(em.outputs[0],ou.inputs[0])
    def silk(s,l,vis=False):
        """Stof i ramme foran lampen. Lyset deles i direkte, blødt spredt fremad, helt spredt og kastet tilbage.
        Det blødt spredte går lige igennem, og til gengæld gøres lampen større (se lampe): R = a gange tan(vinkel)."""
        q=l['silk']; k=SILKS[q['t']]; nm='SILK_'+q['t']; m=bpy.data.materials.get(nm)
        if not m:
            m=bpy.data.materials.new(nm); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); ou=t.nodes.new('ShaderNodeOutputMaterial'); sidst=None
            for ty,w in(('Transparent',k['T']*(k['direkte']+k['blod'])),('Translucent',k['T']*(1-k['direkte']-k['blod'])),('Diffuse',(1-k['T'])*.9)):
                if w<=0: continue
                b=t.nodes.new('ShaderNodeBsdf'+ty); b.inputs[0].default_value=(w,w,w,1)
                if sidst: a=t.nodes.new('ShaderNodeAddShader'); t.links.new(sidst,a.inputs[0]); t.links.new(b.outputs[0],a.inputs[1]); sidst=a.outputs[0]
                else: sidst=b.outputs[0]
            t.links.new(sidst,ou.inputs[0])
        bpy.ops.mesh.primitive_plane_add(size=1); o=bpy.context.object; o.scale=(q['w'],q['h'],1); look(o,silkpos(l),silkpos(l)+(sigt(l)-pos(l))); o.data.materials.append(m); o.visible_camera=vis; s.tmp.append(o); return o
    def silks(s,setup):
        for l in setup['lamper']:
            if l.get('silk'): s.silk(l)
    def _roerstativ(s,p,k):
        m=_mat('SORTM',(.02,.02,.02),.4); b=p.z-k['w']/2
        def c(a,e,r):
            d=Vector(e)-Vector(a); bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=d.length,vertices=16,location=(Vector(a)+Vector(e))/2); o=bpy.context.object; o.rotation_euler=d.to_track_quat('Z','Y').to_euler(); o.data.materials.append(m); s.tmp.append(o)
        if b>.1:
            c((p.x,p.y,.1),(p.x,p.y,b),.013)
            for i in range(3): a=i*2.094+.4; c((p.x,p.y,.3),(p.x+.35*math.cos(a),p.y+.35*math.sin(a),.02),.011)
    def ting(s,l):
        bpy.ops.mesh.primitive_plane_add(size=1); o=bpy.context.object; o.scale=(l['w'],l['h'],1); look(o,pos(l),(0,0,l['z'])); hv=l.get('type')=='hvid'; nm='HVIDFLADE' if hv else 'MOLTON'; m=bpy.data.materials.get(nm) or bpy.data.materials.new(nm); m.use_nodes=True
        b=m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(.85,.85,.85,1) if hv else (.012,.012,.012,1); b.inputs['Roughness'].default_value=1; b.inputs['Specular IOR Level'].default_value=.1; o.data.materials.append(m); o.visible_camera=False; s.tmp.append(o)
    def render(s,cam,res,spp):
        r=s.sc.render; r.resolution_x,r.resolution_y=res; s.sc.cycles.samples=spp; s.sc.camera=s.cams[cam]; f=DATA+f'/test/_r{os.getpid()}.exr'; r.filepath=f; bpy.ops.render.render(write_still=True)
        i=bpy.data.images.load(f); a=np.empty(res[0]*res[1]*4,np.float32); i.pixels.foreach_get(a); bpy.data.images.remove(i); return a.reshape(res[1],res[0],4)[...,:3]
    def lag(s,setup,lid,cam,res,spp):
        """Ét lag: hallen alene eller én lampe ved 100 % og hvidt lys. Resultat i lux-skala (hvid flade = E/pi)."""
        s.clear(); s.stil(cam,setup.get('cam',CAM)[cam]); s.saetrum(setup)
        for t in setup['ting']: s.ting(t)
        s.silks(setup)
        for l in setup['lamper']:   # rørenes stativer ses af kameraet og skal dække i alle lag
            if LAMPER[l['type']]['form']=='roer': s._roerstativ(pos(l),LAMPER[l['type']])
        s.hal(lid=='hal')
        if lid!='hal': s.lampe(next(l for l in setup['lamper'] if l['id']==lid))
        return s.render(cam,res,spp)
def _live(s,setup,cam,v):
    """Alt lys i ét lille billede, mens et kamera eller en lampe trækkes. v = styrke gange farve pr. lag, regnet ud på siden.
    Lamperne lyser ikke hallens vægge op her. Det kommer med, når de rigtige lag er regnet."""
    s.stil(cam,setup.get('cam',CAM)[cam]); n=json.dumps([setup['ting'],setup['lamper'],v,setup.get('rum') and [setup['rum'],rummaal(setup)]],sort_keys=True)
    if s.sidst==n: return s.render(cam,(320,180),8)   # kun kameraet er flyttet, så scenen kan blive stående
    s.clear(); s.sidst=n; s.saetrum(setup)
    for t in setup['ting']: s.ting(t)
    s.silks(setup)
    old=s.halk; s.halk=max(v.get('hal',[0])); s.hal(True); s.halk=old
    for l in setup['lamper']:
        if LAMPER[l['type']]['form']=='roer': s._roerstativ(pos(l),LAMPER[l['type']])
        w=v.get(l['id'],[0,0,0]); m=max(w)
        if m<=0: continue
        o=s.lampe(l); c=[x/m for x in w]
        if o.type=='LIGHT': o.data.color=c; o.data.energy*=m
        else: e=next(n for n in o.active_material.node_tree.nodes if n.type=='EMISSION'); e.inputs[0].default_value=(*c,1); e.inputs[1].default_value*=m
    return s.render(cam,(320,180),8)
Sim.live=_live
def _mat(n,c,r=.5,em=None):
    m=bpy.data.materials.get(n)
    if m: return m
    m=bpy.data.materials.new(n); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(*c,1); b.inputs['Roughness'].default_value=r
    if em: b.inputs['Emission Color'].default_value=(1,1,1,1); b.inputs['Emission Strength'].default_value=em
    return m
class Saet:
    """Modeller af lamper, stativer og kameraer. Bruges kun i oversigtsbilledet."""
    def __init__(s,sim): s.S=sim; s.o=[]; s.taendt=True; s.cams=CAM; s.andet=[]; s.stativ_fri=True
    def add(s,o,m): o.data.materials.clear(); o.data.materials.append(m); s.o.append(o); return o
    def cyl(s,a,b,r,m,r2=None):
        a,b=Vector(a),Vector(b); d=b-a
        bpy.ops.mesh.primitive_cone_add(radius1=r,radius2=r if r2 is None else r2,depth=d.length,vertices=32,location=(a+b)/2); o=bpy.context.object; o.rotation_euler=d.to_track_quat('Z','Y').to_euler(); return s.add(o,m)
    def box(s,p,dim,rot,m):
        bpy.ops.mesh.primitive_cube_add(size=1,location=p); o=bpy.context.object; o.scale=dim; o.rotation_euler=rot; return s.add(o,m)
    def stativ(s,p,top,krom=True,ben=.4):
        m=_mat('KROM',(.6,.6,.6),.25) if krom else _mat('SORTM',(.02,.02,.02),.4)
        if krom: m.node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value=1
        s.cyl((p[0],p[1],.12),(p[0],p[1],top),.014,m)
        for i in range(3): a=i*2.094+ben; s.cyl((p[0],p[1],.32),(p[0]+.42*math.cos(a),p[1]+.42*math.sin(a),.02),.012,m)
    def lampe(s,l):
        k=LAMPER[l['type']]; p=pos(l); sort=_mat('SORT',(.018,.018,.02),.45); lys=_mat('LYSFLADE',(.9,.9,.9),.5,14) if s.taendt else _mat('SLUKKET',(.35,.35,.35),.6)
        d=(sigt(l)-p).normalized(); rot=d.to_track_quat('-Z','Y').to_euler(); t=l['type']
        if k['form']=='roer': s.cyl(p-Vector((0,0,k['w']/2)),p+Vector((0,0,k['w']/2)),.0215,lys); return
        if k['form']=='disk':
            R=k['w']/2; L=R*1.03; s.cyl(p-d*.02,p,R,lys); s.cyl(p-d*L,p-d*.021,.09,sort,R+.005); s.box(p-d*(L+.2),(.21,.25,.36) if R>.4 else (.13,.15,.21),rot,sort); st=p-d*(L+.13)
        elif t in('120c_sb','240c_sb'):
            s.box(p-d*.01,(k['w'],k['h'],.01),rot,lys); s.box(p-d*.08,(k['w']+.03,k['h']+.03,.12),rot,sort); st=p-d*.16
        elif t in('1200d_diff','900c_bounce'):
            w=k['w']; hvid=_mat('STOF',(.85,.85,.85),.8,5) if s.taendt else _mat('STOF_SLUKKET',(.8,.8,.8),.8); s.box(p,(w,w,.01),rot,hvid); side=d.cross(Vector((0,0,1))).normalized()
            for q in(-1,1): e=p+side*q*(w/2+.03); s.cyl((e.x,e.y,max(.1,p.z-w/2)),(e.x,e.y,p.z+w/2),.018,sort); s.stativ(e,max(.5,p.z))
            lp=p-d*1.6 if t=='1200d_diff' else Vector((p.x+d.x*.7,p.y+d.y*.7,.24)); dd=(p-lp).normalized(); r2=dd.to_track_quat('-Z','Y').to_euler(); s.cyl(lp-dd*.2,lp,.09,sort,.17); s.cyl(lp-dd*.02,lp+dd*.004,.15,lys); s.box(lp-dd*.4,(.24,.21,.33),r2,sort); 
            if t=='1200d_diff': s.stativ(lp-dd*.4,lp.z-.1)
            return
        else:
            r=max(.04,k['r']*1.3) if k.get('ny') and not k.get('pj') else .08 if k['r']<.07 and l['type'][:3]!='600' and not k.get('pj') else .13
            if k.get('pj'): r=.075; s.cyl(p-d*.42,p-d*.02,r*.8,sort)
            s.cyl(p-d*.16,p,.07,sort,r); s.cyl(p-d*.01,p+d*.003,r*.9,lys); lb=.55 if k.get('pj') else .27; s.box(p-d*lb,(.13,.15,.21) if k['cd']<9e5 or k.get('pj') else (.21,.25,.36),rot,sort); st=p-d*(lb-.02)
        ty=stativtype(l)
        if ty!='gulv':   # C-stand med gobo-arm (1,05 m) eller boom (2 m) ind over
            f,ben,fri=stativplads(st,1.05 if ty=='cstand' else 2.0,s.cams,[v for v in s.andet if (v-p).length>.01]); s.stativ_fri&=fri; f.z=st.z-.1; krom=ty=='cstand'; m=_mat('KROM',(.6,.6,.6),.25) if krom else sort
            ud=f+(f-st).normalized()*(.12 if krom else .7); s.cyl(ud,st,.01 if krom else .018,m); s.stativ(f,f.z+.05,krom=krom,ben=ben)
            if not krom: s.box(ud,(.16,.16,.2),(0,0,0),sort)   # modvægt
        else: s.stativ(st,st.z,krom=False)
    def silk(s,l):
        """Selve stoffet er det, lyset går igennem. Her kommer ramme og to stativer til."""
        S=s.S; o=S.silk(l,True); bpy.context.view_layer.update(); q=l['silk']; m=_mat('SORT',(.018,.018,.02),.45); h=[o.matrix_world@Vector(c) for c in((-.5,-.5,0),(.5,-.5,0),(.5,.5,0),(-.5,.5,0))]
        for i in range(4): s.cyl(h[i],h[(i+1)%4],.013,m)
        for a,b in((h[0],h[3]),(h[1],h[2])): e=(a+b)/2; ud=(e-silkpos(l)).normalized()*.03; s.stativ(e+ud,e.z,krom=False)
        return h
    def kamera(s,n,cams=CAM):
        k=cams[n]; p=Vector(k['pos']); d=(Vector(k['aim'])-p).normalized(); rot=d.to_track_quat('-Z','Y').to_euler(); g=_mat('KAMERA',(.05,.05,.055),.4)
        s.box(p-d*.12,(.13,.10,.15),rot,g); s.cyl(p-d*.05,p+d*.16,.045,g,.05); s.stativ(p-d*.1,p.z-.06,krom=False)
        if n=='A':
            h=_mat('HOOD',(.012,.012,.012),.6); c=p+d*.42; hx=d.cross(Vector((0,0,1))).normalized(); gul=Vector((0,0,math.atan2(-d.x,d.y))); s.box(c+Vector((0,0,.17)),(.34,.32,.012),gul,h)
            for q in(-1,1): s.box(c+hx*q*.17,(.012,.32,.34),gul,h)
    def forbered(s,su): s.cams=su.get('cam',CAM); s.andet=[pos(l) for l in su['lamper']]+[pos(t) for t in su['ting']]+[Vector(k['pos']) for k in s.cams.values()]+[silkpos(l) for l in su['lamper'] if l.get('silk')]; s.stativ_fri=True
    def ramme(s):
        """Skriver hvilke lamper, stativer og flag der står inde i A- eller B-cams billede."""
        from bpy_extras.object_utils import world_to_camera_view as wv
        sc=s.S.sc; sc.render.resolution_x,sc.render.resolution_y=1280,720
        for su in SETUPS:
            ud=set(); s.forbered(su)
            def tjek(navn):
                bpy.context.view_layer.update()
                for o in s.o:
                    vs=[o.matrix_world@v.co for v in o.data.vertices]; vs+=[(vs[e.vertices[0]]*(1-t)+vs[e.vertices[1]]*t) for e in o.data.edges for t in(.25,.5,.75)]
                    for n in 'AB':
                        if any(0<q.x<1 and 0<q.y<1 and q.z>0 for q in(wv(sc,s.S.cams[n],v) for v in vs)): ud.add((n,navn))
                for o in s.o: bpy.data.objects.remove(o)
                s.o=[]
            for l in su['lamper']:
                if LAMPER[l['type']]['form']!='roer': s.lampe(l); tjek(l['id'])
            for t in su['ting']: q=pos(t); s.stativ(q,t['z']+t['h']/2); s.S.ting(t); s.o.append(s.S.tmp.pop()); tjek('molton')
            print('RAMME',su['id'],sorted(ud),flush=True)
    def billede(s,setup,f,res=(1280,720),spp=32):
        S=s.S; S.clear(); S.saetrum(setup); HL=json.load(open(K+'/hal.json'))['hallux']
        for t in setup['ting']: S.ting(t); S.tmp[-1].visible_camera=True; q=pos(t); s.stativ(q,t['z']+t['h']/2)
        old=S.halk; S.halk=70/HL; S.hal(True); S.halk=old
        s.forbered(setup)
        for l in setup['lamper']:
            if l.get('paa',True):
                o=S.lampe(l); fak=l['pct']/100
                if o.type=='LIGHT': o.data.energy*=fak
                else: o.hide_render=True
            s.taendt=l.get('paa',True); s.lampe(l)
            if LAMPER[l['type']]['form']=='roer': S._roerstativ(pos(l),LAMPER[l['type']])
        cams=setup.get('cam',CAM); s.taendt=True; hj=[h for l in setup['lamper'] if l.get('silk') for h in s.silk(l)]
        for n in cams: s.kamera(n,cams)
        alle=[(Vector(k['pos']),n+'-cam',1) for n,k in cams.items()]+[(pos(l),LAMPER[l['type']]['hoved'],2) for l in setup['lamper']]+[(pos(t)+Vector((0,0,t['h']/2)),TING[t['type']][0],3) for t in setup['ting']]+[(silkpos(l),'Silk',4) for l in setup['lamper'] if l.get('silk')]
        if 'S' not in S.cams:
            cd=bpy.data.cameras.new('S'); cd.lens=25; cd.sensor_width=35.9; o=bpy.data.objects.new('KAM_S',cd); S.sc.collection.objects.link(o); S.cams['S']=o
        from bpy_extras.object_utils import world_to_camera_view as wv
        S.sc.render.resolution_x,S.sc.render.resolution_y=res; ko=S.cams['S']
        pkt=[Vector((0,0,1.5)),Vector((0,-.4,0))]+[q for v,_,_ in alle for q in(v+Vector((0,0,.3)),Vector((v.x,v.y,0)))]+hj
        mx=[(min(v[i] for v in pkt)+max(v[i] for v in pkt))/2 for i in(0,1)]
        for i in range(40):   # træk oversigtskameraet væk, til alt udstyr er med
            g=min(1,i/14); f2=1+i*.07; sigte=Vector((-.35*(1-g)+mx[0]*g,-.35*(1-g)+mx[1]*g,1.0)); look(ko,(sigte.x+4.65*f2,sigte.y-4.55*f2,min(4.25,1+2.5*f2)),sigte); bpy.context.view_layer.update()
            if all(.04<q.x<.96 and .04<q.y<.93 and q.z>.5 for q in(wv(S.sc,ko,v) for v in pkt)): break
        s.maerker=[{'x':round(q.x,4),'y':round(1-q.y,4),'t':t,'k':k} for q,t,k in((wv(S.sc,ko,v),t,k) for v,t,k in alle)]; s.alt_med=i<39
        im=S.render('S',res,spp)
        for o in s.o: bpy.data.objects.remove(o)
        s.o=[]; S.clear(); x=np.maximum(im*math.pi/95,0)**1.15; gem((x/(x+.79))**(1/2.4),f)
def gem(im,f):
    h,w,_=im.shape; b=np.ones((h,w,4),np.float32); b[...,:3]=im+(np.random.random((h,w,1))+np.random.random((h,w,1))-1)/255;   # støj på ét trin mod striber i mørke flader
    o=bpy.data.images.new('o',w,h); o.pixels.foreach_set(b.ravel()); o.filepath_raw=f; o.file_format='JPEG'; o.save(quality=97); bpy.data.images.remove(o)
KAL=json.load(open(K+'/kal.json')) if os.path.exists(K+'/kal.json') else {}
def pak(a):
    """RGB float -> R11G11B10F uint32"""
    a=np.clip(np.nan_to_num(a),0,6e4); a=a*(1+(np.random.random(a.shape[:2]+(1,))-.5)/72)
    def f(x,mb):
        h=x.astype(np.float16).view(np.uint16).astype(np.uint32); return (h>>(10-mb))&((1<<(mb+5))-1)
    return (f(a[...,0],6)|(f(a[...,1],6)<<11)|(f(a[...,2],5)<<22)).astype('<u4')
