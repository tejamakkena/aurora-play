"""Small kit for building Rumpus characters in Blender (no outside assets)."""
import bpy, math, random
from mathutils import Vector, Matrix

def hexc(h):
    h=h.lstrip('#'); c=[int(h[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c)+(1,)

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    s.render.engine='CYCLES'; s.cycles.device='CPU'
    s.cycles.use_denoising=True
    s.view_settings.view_transform='Khronos PBR Neutral'
    
    return s

def mat(name,col,rough=.45,sheen=0,sss=0,metal=0,coat=0,emit=0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value=hexc(col)
    b.inputs['Roughness'].default_value=rough
    b.inputs['Metallic'].default_value=metal
    for k,v in (('Sheen Weight',sheen),('Subsurface Weight',sss),('Coat Weight',coat)):
        if k in b.inputs: b.inputs[k].default_value=v
    if sss: b.inputs['Subsurface Radius'].default_value=(.25,.1,.08)
    if emit:
        b.inputs['Emission Color'].default_value=hexc(col); b.inputs['Emission Strength'].default_value=emit
    return m

def fur_mat(name,root,tip,rough=.55):
    m=bpy.data.materials.new(name); m.use_nodes=True
    nt=m.node_tree; nt.nodes.clear()
    out=nt.nodes.new('ShaderNodeOutputMaterial')
    p=nt.nodes.new('ShaderNodeBsdfPrincipled'); p.inputs['Roughness'].default_value=rough
    p.inputs['Sheen Weight'].default_value=.4
    hi=nt.nodes.new('ShaderNodeHairInfo'); r=nt.nodes.new('ShaderNodeValToRGB')
    r.color_ramp.elements[0].color=hexc(root); r.color_ramp.elements[1].color=hexc(tip)
    nt.links.new(hi.outputs['Intercept'],r.inputs[0]); nt.links.new(r.outputs[0],p.inputs['Base Color'])
    nt.links.new(p.outputs[0],out.inputs[0])
    return m

def obj(name,me,mats=()):
    o=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(o)
    for m in mats: me.materials.append(m)
    return o

def smooth(o):
    for p in o.data.polygons: p.use_smooth=True
    return o

def ball(name,loc,scale,m,rot=(0,0,0),seg=64):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg,ring_count=seg//2,location=loc,rotation=rot)
    o=bpy.context.object; o.name=name; o.scale=scale if hasattr(scale,'__len__') else (scale,)*3
    o.data.materials.append(m); return smooth(o)

def rbox(name,loc,size,m,rot=(0,0,0),bev=.3,seg=8):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc,rotation=rot)
    o=bpy.context.object; o.name=name; o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    b=o.modifiers.new('b','BEVEL'); b.width=min(size)*bev; b.segments=seg
    o.data.materials.append(m); return smooth(o)

def tube(name,pts,radii,m,res=24):
    """Tapered smooth tube through points, as a mesh."""
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.bevel_depth=1; cu.bevel_resolution=8
    cu.use_fill_caps=True; cu.resolution_u=res
    sp=cu.splines.new('NURBS'); sp.points.add(len(pts)-1); sp.order_u=min(4,len(pts)); sp.use_endpoint_u=True
    for q,p,r in zip(sp.points,pts,radii): q.co=(*p,1); q.radius=r
    o=bpy.data.objects.new(name,cu); bpy.context.collection.objects.link(o)
    bpy.context.view_layer.update()
    me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o); 
    me.materials.clear(); n=obj(name,me,[m]); return smooth(n)

def fur(o,m,length=.14,count=5000,children=30,density=None,seed=1,rough=.02,clump=.25,curl=0,gravity=-.02,root=.9,tip=.15,rad=.0045):
    o.data.materials.append(m); slot=len(o.data.materials)
    ps_m=o.modifiers.new('fur','PARTICLE_SYSTEM'); ps=ps_m.particle_system; ps.seed=seed; s=ps.settings
    s.type='HAIR'; s.count=count; s.hair_length=length; s.hair_step=5
    s.emit_from='FACE'; s.use_modifier_stack=True; s.distribution='RAND'
    s.child_type='INTERPOLATED'; s.rendered_child_count=children; s.child_percent=2
    s.clump_factor=clump; s.roughness_1=rough; s.roughness_2=rough*1.6; s.roughness_endpoint=rough*1.4
    s.child_length=1; s.child_length_threshold=.2
    s.material=slot; s.root_radius=root; s.tip_radius=tip; s.radius_scale=rad
    s.effector_weights.gravity=0; s.normal_factor=length*.25; s.object_align_factor=(0,0,gravity)
    s.render_step=5; s.display_step=5
    if density: ps.vertex_group_density=density
    return ps

def group(o,name,f):
    g=o.vertex_groups.new(name=name)
    for v in o.data.vertices:
        w=max(0,min(1,f(o.matrix_world@v.co)))
        g.add([v.index],w,'REPLACE')
    return name

def light(name,loc,target,power,size,col='#ffffff'):
    l=bpy.data.lights.new(name,'AREA'); l.energy=power; l.size=size; l.color=hexc(col)[:3]
    o=bpy.data.objects.new(name,l); bpy.context.collection.objects.link(o); o.location=loc
    o.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); return o

def camera(loc,target,lens=70):
    c=bpy.data.cameras.new('cam'); c.lens=lens; o=bpy.data.objects.new('cam',c); bpy.context.collection.objects.link(o)
    o.location=loc; o.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
    bpy.context.scene.camera=o; return o

def world(col,strength=.5):
    w=bpy.data.worlds.new('w'); bpy.context.scene.world=w; w.use_nodes=True
    b=next(n for n in w.node_tree.nodes if n.type=='BACKGROUND'); b.inputs[0].default_value=hexc(col); b.inputs[1].default_value=strength

def backdrop(col,z=0):
    """Curved studio floor and wall."""
    pts=[(-14+0,z)]; prof=[(-8,0),(4,0)]+[(4+3*math.sin(a),3-3*math.cos(a)) for a in [i*math.pi/2/12 for i in range(1,13)]]+[(7,14)]
    vs=[];fs=[]
    for y,h in prof: vs+= [(-14,y,z+h),(14,y,z+h)]
    for i in range(len(prof)-1): fs.append((2*i,2*i+1,2*i+3,2*i+2))
    me=bpy.data.meshes.new('bd'); me.from_pydata(vs,[],fs); o=obj('bd',me,[mat('bd',col,.8)]); return smooth(o)

def render(path,res=(768,768),samples=48,transparent=False):
    s=bpy.context.scene; s.render.resolution_x,s.render.resolution_y=res; s.render.resolution_percentage=100
    s.cycles.samples=samples; s.render.film_transparent=transparent
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGBA' if transparent else 'RGB'
    s.render.filepath=path; bpy.ops.render.render(write_still=True)

class Body:
    """Surface of revolution, squashed front to back. prof(t) gives radius for t 0..1."""
    def __init__(self,z0,h,prof,depth=.85):
        self.z0,self.h,self.prof,self.depth=z0,h,prof,depth
    def R(self,z):
        t=(z-self.z0)/self.h
        return 0 if t<=0 or t>=1 else self.prof(t)
    def front(self,x,z,off=0):
        r=self.R(z); q=max(0,r*r-x*x); return Vector((x,-self.depth*math.sqrt(q)-off,z))
    def mesh(self,name,m,n=96,rings=72):
        vs=[];fs=[]
        for i in range(rings+1):
            a=math.pi*i/rings; t=.5-.5*math.cos(a); t=min(max(t,.0004),.9996)
            r=self.prof(t); z=self.z0+self.h*t
            for k in range(n):
                b=2*math.pi*k/n; vs.append((r*math.cos(b),self.depth*r*math.sin(b),z))
        for i in range(rings):
            for k in range(n): fs.append((i*n+k,i*n+(k+1)%n,(i+1)*n+(k+1)%n,(i+1)*n+k))
        fs.append(tuple(range(n))[::-1]); fs.append(tuple(rings*n+k for k in range(n)))
        me=bpy.data.meshes.new(name); me.from_pydata(vs,[],fs); return smooth(obj(name,me,[m]))
    def patch(self,name,outline,m,off=.02,rings=14,bulge=0):
        """Fill a closed 2D outline (x,z) laid on the front of the body."""
        n=len(outline); cx=sum(p[0] for p in outline)/n; cz=sum(p[1] for p in outline)/n
        vs=[self.front(cx,cz,off+bulge)];fs=[]
        for i in range(1,rings+1):
            s=i/rings
            for x,z in outline: vs.append(self.front(cx+(x-cx)*s,cz+(z-cz)*s,off+bulge*(1-s*s)))
        for k in range(n): fs.append((0,1+k,1+(k+1)%n))
        for i in range(rings-1):
            for k in range(n):
                a=1+i*n+k;b=1+i*n+(k+1)%n; fs.append((a,a+n,b+n,b))
        me=bpy.data.meshes.new(name); me.from_pydata(vs,[],fs); return smooth(obj(name,me,[m]))
    def line(self,name,pts,r,m,off=.02,closed=False):
        P=[self.front(x,z,off) for x,z in pts]
        if closed: P=P+P[:2]
        return tube(name,P,[r]*len(P),m,res=4)
