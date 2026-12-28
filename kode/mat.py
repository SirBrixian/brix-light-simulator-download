# SPDX-FileCopyrightText: 2026 Nicolai Brix
# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
def nt(name):
    m=bpy.data.materials.new(name); m.use_nodes=True; t=m.node_tree; t.nodes.clear()
    o=t.nodes.new('ShaderNodeOutputMaterial'); b=t.nodes.new('ShaderNodeBsdfPrincipled'); t.links.new(b.outputs[0],o.inputs[0]); return m,t,b
def img(t,path,nc=False):
    n=t.nodes.new('ShaderNodeTexImage'); n.image=bpy.data.images.load(path,check_existing=True)
    if nc: n.image.colorspace_settings.name='Non-Color'
    return n
def bump(t,b,scale,strength,dist,detail=3,prev=None,coord='Object',kind='NOISE'):
    c=t.nodes.new('ShaderNodeTexCoord'); n=t.nodes.new('ShaderNodeTexNoise' if kind=='NOISE' else 'ShaderNodeTexVoronoi')
    n.inputs['Scale'].default_value=scale
    if kind=='NOISE': n.inputs['Detail'].default_value=detail
    k=t.nodes.new('ShaderNodeBump'); k.inputs['Strength'].default_value=strength; k.inputs['Distance'].default_value=dist
    t.links.new(c.outputs[coord],n.inputs['Vector']); t.links.new(n.outputs[0],k.inputs['Height'])
    if prev: t.links.new(prev.outputs[0],k.inputs['Normal'])
    t.links.new(k.outputs[0],b.inputs['Normal']); return k,n
def skin(diff,rough=0.44):
    m,t,b=nt('HUD'); i=img(t,diff); t.links.new(i.outputs[0],b.inputs['Base Color'])
    b.subsurface_method='RANDOM_WALK'; b.inputs['Subsurface Weight'].default_value=0.85
    b.inputs['Subsurface Radius'].default_value=(1.0,0.35,0.18); b.inputs['Subsurface Scale'].default_value=0.0022
    b.inputs['Specular IOR Level'].default_value=0.45
    k,_=bump(t,b,260,0.35,0.001,4); k2,v=bump(t,b,1100,0.4,0.0004,prev=k,kind='V')
    c=t.nodes.new('ShaderNodeTexCoord'); n=t.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=14; r=t.nodes.new('ShaderNodeMapRange')
    r.inputs['To Min'].default_value=rough-0.08; r.inputs['To Max'].default_value=rough+0.12
    t.links.new(c.outputs['Object'],n.inputs['Vector']); t.links.new(n.outputs[0],r.inputs[0]); t.links.new(r.outputs[0],b.inputs['Roughness']); return m
def hair(name,mel=0.75,red=0.35,rough=0.28):
    m=bpy.data.materials.new(name); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); o=t.nodes.new('ShaderNodeOutputMaterial'); h=t.nodes.new('ShaderNodeBsdfHairPrincipled')
    h.parametrization='MELANIN'; h.inputs['Melanin'].default_value=mel; h.inputs['Melanin Redness'].default_value=red; h.inputs['Roughness'].default_value=rough
    h.inputs['Radial Roughness'].default_value=0.35; h.inputs['Random Color'].default_value=0.35; h.inputs['Random Roughness'].default_value=0.2
    t.links.new(h.outputs[0],o.inputs[0]); return m
def cloth(name,col,rough=0.85,weave=1800,normal=None):
    m,t,b=nt(name); b.inputs['Base Color'].default_value=(*col,1); b.inputs['Roughness'].default_value=rough; b.inputs['Specular IOR Level'].default_value=0.25
    b.inputs['Sheen Weight'].default_value=0.25; b.inputs['Sheen Roughness'].default_value=0.4
    p=None
    if normal:
        i=img(t,normal,True); p=t.nodes.new('ShaderNodeNormalMap'); t.links.new(i.outputs[0],p.inputs['Color'])
    k,_=bump(t,b,22,0.25,0.004,3,prev=p); bump(t,b,weave,0.35,0.0004,1,prev=k); return m
def tex(name,path,rough=0.6,coat=0,alpha=False):
    m,t,b=nt(name); i=img(t,path); t.links.new(i.outputs[0],b.inputs['Base Color']); b.inputs['Roughness'].default_value=rough
    b.inputs['Coat Weight'].default_value=coat; b.inputs['Coat Roughness'].default_value=0.02
    if alpha: t.links.new(i.outputs[1],b.inputs['Alpha'])
    return m
def eye(path):
    m,t,b=nt('OEJE'); i=img(t,path); t.links.new(i.outputs[0],b.inputs['Base Color']); b.inputs['Roughness'].default_value=0.3; b.inputs['Coat Weight'].default_value=1; b.inputs['Coat Roughness'].default_value=0.01
    N=t.nodes.new; tr=N('ShaderNodeBsdfTransparent'); g=N('ShaderNodeBsdfGlossy'); g.inputs['Roughness'].default_value=0.01; f=N('ShaderNodeFresnel'); f.inputs[0].default_value=1.376
    a=N('ShaderNodeMixShader'); L=t.links.new; L(f.outputs[0],a.inputs[0]); L(tr.outputs[0],a.inputs[1]); L(g.outputs[0],a.inputs[2])
    x=N('ShaderNodeMixShader'); L(i.outputs[1],x.inputs[0]); L(a.outputs[0],x.inputs[1]); L(b.outputs[0],x.inputs[2]); o=[n for n in t.nodes if n.type=='OUTPUT_MATERIAL'][0]; L(x.outputs[0],o.inputs[0]); return m
def setmat(o,m):
    o.data.materials.clear(); o.data.materials.append(m)
    if o.type=='MESH':
        for p in o.data.polygons: p.material_index=0
