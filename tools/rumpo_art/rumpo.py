"""Rumpo, the Rumpus party monster, posed for each game. Usage: rumpo.py POSE OUT SIZE SAMPLES"""
import sys,math,random
from kit import *

def smile(cx,cz,w,h,n=48,curve=.10):
    """Open D-shaped grin, corners turned up."""
    top=[(cx-w+2*w*i/n, cz+curve*(2*i/n-1)**2) for i in range(n+1)]
    bot=[(cx+w*math.cos(a), cz+curve*abs(math.cos(a))**3-h*math.sin(a)**.75) for a in [math.pi*i/n for i in range(1,n)]]
    return top+bot

V=Vector
def base(look=(.1,-1,.06),brow='up',mouth='grin',hat='party',L=None,R=None,shades=False,mask=False,eyes=1,horns=True,feet=True):
    pink=mat('skin','#ff3d7f',.6,sss=.1); dark=mat('mouth','#4a0d2e',.5); tongue=mat('tongue','#ff7a9c',.35,sss=.2)
    white=mat('eye','#ffffff',.12,coat=.6); iris=mat('iris','#24c4e4',.2,coat=.5); pup=mat('pupil','#160a2c',.1,coat=1)
    horn=mat('horn','#ffc433',.35,sss=.15,coat=.3); tooth=mat('tooth','#fffaf0',.25,coat=.4); paw=mat('paw','#7a3cf0',.55,sss=.1)
    F=fur_mat('fur','#ff1f6b','#ff8fba')
    B=Body(.18,2.35,lambda t:1.12*(math.sin(math.pi*t**.80))**.52*(1-.24*t),.86); body=B.mesh('body',pink); mz=1.05
    mw,mh={'grin':(.60,.36),'o':(.34,.34)}.get(mouth,(.001,.001))
    def dens(p):
        if p.y>0: return 1
        e=(p.x/mw)**2+((p.z-(mz-.14))/mh)**2; ey=((abs(p.x)-.34)/.30)**2+((p.z-1.70)/.34)**2
        return 1 if min(e,ey)>1 else 0
    fur(body,F,length=.17,count=8000,children=26,density=group(body,'d',dens),clump=.35,rough=.025)
    lip=mat('lip','#e02a68',.5)
    if mouth=='grin':
        out=smile(0,mz,.56,.50); B.patch('mouth',out,dk:=dark,off=.035)
        B.patch('tongue',[(.34*math.cos(q),mz-.36+(.13 if math.sin(q)>0 else .10)*math.sin(q)) for q in [2*math.pi*i/48 for i in range(48)]],tongue,off=.045,bulge=.05)
        for x,wd in ((-.17,.19),(.10,.15)): rbox('tooth',B.front(x,mz-.07,.055),(wd,.09,.20),tooth,rot=(0,0,x*.8),bev=.45)
        B.line('lip',out[::3],.032,lip,off=.045,closed=True)
    elif mouth=='o':
        c=[(.25*math.cos(q),mz-.12+.27*math.sin(q)) for q in [2*math.pi*i/40 for i in range(40)]]
        B.patch('mouth',c,dark,off=.04); B.line('lip',c[::3],.036,lip,off=.05,closed=True)
        B.patch('tongue',[(.16*math.cos(q),mz-.28+.08*math.sin(q)) for q in [2*math.pi*i/40 for i in range(40)]],tongue,off=.05,bulge=.05)
        rbox('tooth',B.front(-.06,mz+.08,.06),(.15,.08,.13),tooth,bev=.45)
    elif mouth=='smirk':
        P=[(-.36,mz-.10),(-.18,mz-.20),(.06,mz-.20),(.28,mz-.10),(.42,mz+.10)]
        B.line('smirk',P,.05,dark,off=.20); rbox('tooth',B.front(.13,mz-.25,.19),(.15,.08,.15),tooth,bev=.45)
    look=V(look).normalized()
    if not shades:
        for sx,r in ((-1,.33*eyes),(1,.29*eyes)):
            c=B.front(sx*.34,1.72,-.10); ball('eye',c,(r,r*.9,r*1.06),white)
            ball('iris',c+look*r*.62,(r*.56,r*.40,r*.58),iris); ball('pup',c+look*r*.80,(r*.36,r*.25,r*.38),pup)
            ball('hl',c+V((-.09,-r*.98,.12)),.045,mat('hl','#ffffff',.1,emit=1.5))
            z=1.72+r*1.30
            a,b=(.06,-.02) if brow=='up' else ((-.12,.08) if brow=='mean' else (.14,-.10))   # inner, outer
            inner=V(B.front(sx*.14,z+a,.24)); mid=V(B.front(sx*.34,z+.07,.27)); outer=V(B.front(sx*.54,z+b,.24))
            tube('brow',[inner,mid,outer],[.035,.06,.035],mat('brow','#a80d48',.7))
            if mask:
                blk=mat('mask','#1d1233',.45,coat=.4)
                bpy.ops.mesh.primitive_torus_add(major_radius=r*1.08,minor_radius=.10,major_segments=64,location=c+V((0,-.14,0)),rotation=(math.radians(90),0,0))
                t=bpy.context.object; t.scale=(1,1.06,.6); t.data.materials.append(blk); smooth(t)
        if mask:
            tube('bridge',[B.front(-.1,1.72,.16),B.front(0,1.74,.2),B.front(.1,1.72,.16)],[.11,.09,.11],blk)
            for sx in (-1,1): tube('strap',[B.front(sx*.62,1.74,.12),V((sx*.98,-.35,1.78)),V((sx*1.0,.2,1.8))],[.09,.06,.06],blk)
    else:
        g=mat('lens','#170d2b',.05,coat=1); fr=mat('frame','#ffc433',.3,coat=.6)
        for sx in (-1,1):
            c=V(B.front(sx*.36,1.70,.20)); rbox('lens',c,(.60,.10,.42),g,rot=(0,0,sx*.25),bev=.45); rbox('frame',c+V((0,.04,0)),(.68,.09,.50),fr,rot=(0,0,sx*.25),bev=.45)
            tube('temple',[c+V((sx*.30,.05,.08)),V((sx*.98,-.35,1.80)),V((sx*1.0,.1,1.8))],[.04,.04,.04],fr)
        tube('br',[B.front(-.1,1.76,.26),B.front(0,1.80,.28),B.front(.1,1.76,.26)],[.045]*3,fr)
        for sx in (-1,1): tube('brow',[B.front(sx*.16,2.02,.22),B.front(sx*.36,2.13 if sx>0 else 2.06,.24),B.front(sx*.54,2.05 if sx>0 else 2.02,.2)],[.035,.06,.035],mat('brow','#a80d48',.7))
    if horns:
        for sx in (-1,1):
            tube('horn',[(sx*.52,0,2.16),(sx*.68,-.02,2.34),(sx*.80,-.03,2.48),(sx*.80,-.05,2.66)],[.17,.155,.12,.075],horn); ball('ht',(sx*.80,-.05,2.655),.077,horn)
    if hat=='party':
        bpy.ops.mesh.primitive_cone_add(vertices=64,radius1=.30,radius2=.02,depth=.70,location=(.06,-.05,2.78),rotation=(math.radians(8),math.radians(12),0))
        h=bpy.context.object; h.data.materials.append(mat('hat','#24c4e4',.4,coat=.2)); smooth(h); M=h.matrix_world.copy()
        for z,r in ((-.33,.31),(-.12,.215),(.09,.128)):
            bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=.026,major_segments=64); t=bpy.context.object; t.matrix_world=M@Matrix.Translation((0,0,z)); t.data.materials.append(white); smooth(t)
        pb=ball('pom',M@V((0,0,.38)),.085,mat('pom','#ffc433',.7)); fur(pb,fur_mat('pf','#e09a10','#ffdd6b'),length=.07,count=900,children=12,rad=.004)
    if hat=='fedora':
        c1=mat('felt','#3a2468',.8,sheen=.5); bd=mat('band','#ffc433' if shades else '#ff2f4f',.5); rot=(math.radians(10),math.radians(-9),0); o=V((0,-.10,2.46))
        br=ball('brim',o,(.98,.86,.06),c1,rot); cr=ball('crown',o+V((-.04,0,.24)),(.56,.52,.42),c1,rot); 
        bpy.ops.mesh.primitive_torus_add(major_radius=.545,minor_radius=.075,major_segments=64,location=o+V((-.02,0,.10)),rotation=rot); t=bpy.context.object; t.data.materials.append(bd); smooth(t)
    def arm(pts,hand,fing,hs=1):
        a=tube('arm',pts,[.19,.17,.155,.145],pink); fur(a,F,length=.13,count=2000,children=20,clump=.35,rough=.02)
        H=V(hand); ball('hand',H,(.19*hs,.16*hs,.19*hs),paw)
        for f in fing: f=V(f)*hs; tube('f',[H,H+f*.6,H+f],[.09*hs,.085*hs,.075*hs],paw); ball('ft',H+f,.077*hs,paw)
    openL=[(-.20,-.02,.16),(-.06,-.03,.27),(.10,-.03,.24),(.22,-.04,.02)]
    fist=[(-.10,-.13,.08),(.03,-.16,.10),(.13,-.12,.05)]
    L=L or dict(pts=[(-.86,-.05,1.25),(-1.22,-.12,1.28),(-1.42,-.18,1.62),(-1.46,-.22,1.95)],hand=(-1.47,-.24,2.05),f=openL)
    R=R or dict(pts=[(.86,-.05,1.20),(1.22,-.15,1.02),(1.38,-.40,.98),(1.20,-.66,1.06)],hand=(1.14,-.74,1.10),f=[(-.16,-.10,.14),(-.20,-.12,0),(-.02,-.14,.20)])
    for s in (L,R): arm(s['pts'],s['hand'],s.get('f',fist),s.get('hs',1))
    if feet:
        for sx in (-1,1):
            ball('foot',(sx*.47,-.34,.17),(.31,.44,.19),paw)
            for k in (-1,0,1): ball('toe',(sx*.47+k*.15,-.70+abs(k)*.06,.13),(.115,.125,.12),paw)
    return B
FIST=[(-.10,-.13,.08),(.03,-.16,.10),(.13,-.12,.05)]
UPR=dict(pts=[(.86,-.05,1.25),(1.22,-.12,1.28),(1.42,-.18,1.62),(1.46,-.22,1.95)],hand=(1.47,-.24,2.05),f=[(.20,-.02,.16),(.06,-.03,.27),(-.10,-.03,.24),(-.22,-.04,.02)])
def note(loc,m,s=1):
    l=V(loc); ball('n',l,(.12*s,.05*s,.09*s),m,(0,.4,0)); tube('st',[l+V((.10*s,0,.02)),l+V((.10*s,0,.25*s)),l+V((.10*s,0,.45*s))],[.025*s]*3,m); tube('fl',[l+V((.10*s,0,.45*s)),l+V((.22*s,0,.36*s)),l+V((.26*s,0,.22*s))],[.035*s,.03*s,.015*s],m)
def confetti(n,box,seed=3,smin=.05,smax=.10):
    r=random.Random(seed); ms=[mat('cf'+c,c,.4,coat=.3) for c in ('#ffc433','#ff3d7f','#24c4e4','#36d399','#ffffff')]
    for i in range(n):
        p=[r.uniform(a,b) for a,b in box]; s=r.uniform(smin,smax); o=rbox('cf',p,(s*r.choice((1,2.2)),.02,s),r.choice(ms),rot=[r.uniform(0,3) for _ in range(3)],bev=.2,seg=2)
def P_hero():
    base(R=UPR); 
def P_headsUp():
    base(look=(.05,-.75,.75),L=dict(pts=[(-.86,-.05,1.35),(-1.25,-.35,1.5),(-1.15,-.75,1.95),(-.72,-.98,2.30)],hand=(-.60,-1.02,2.36),f=[(.12,-.12,.10),(.14,-.12,-.03),(.02,-.14,.14)]),hat=None,horns=True)
    c=V((.06,-1.0,2.42)); rot=(math.radians(-8),math.radians(-6),0)
    rbox('ph',c,(1.15,.10,.62),mat('ph','#22143f',.25,coat=.8),rot=rot,bev=.9); rbox('sc',c+V((0,-.045,0)),(1.03,.05,.50),mat('sc','#ffc433',.3,emit=.35),rot=rot,bev=.9)
    ink=mat('ink','#22103f',.5)
    for dx,s in ((-.26,1),(.02,1),(.30,1)):
        q=c+V((dx,-.085,.0)); 
        tube('q',[q+V((-.07,0,.09)),q+V((-.03,0,.165)),q+V((.06,0,.13)),q+V((.04,0,.05)),q+V((0,0,.0)),q+V((0,0,-.05))],[.024]*6,ink); ball('qd',q+V((0,0,-.13)),.03,ink)
def P_guessSong():
    base(look=(-.35,-1,.15),L=dict(pts=[(-.86,-.05,1.25),(-1.25,-.35,1.0),(-1.15,-.85,.95),(-.80,-1.15,1.02)],hand=(-.70,-1.22,1.04)))
    g=mat('grip','#2a1a4a',.35,coat=.5); H=V((-.70,-1.30,1.04)); d=V((.42,-.05,.30)).normalized()
    tube('mic',[H-d*.42,H,H+d*.34],[.075,.085,.11],g); ball('ring',H+d*.36,(.14,.14,.14),mat('gold','#ffc433',.25,metal=.4,coat=.5)); ball('mh',H+d*.52,.20,mat('mesh','#cfd6ff',.35,metal=.5))
    y=mat('ny','#ffc433',.3,coat=.5); c=mat('nc','#24c4e4',.3,coat=.5)
    note((1.25,-.6,2.15),y,1.25); note((-1.35,-.5,2.05),c,1.0); note((1.62,-.5,1.55),c,.8)
def P_truthOrDare():
    base(brow='mean',mouth='smirk',look=(.35,-1,-.05),hat='party')
    gl=mat('glass','#24c4e4',.12,coat=1); o=V((0,-1.35,.16)); d=V((.94,.0,.10)).normalized()
    tube('bot',[o-d*.95,o-d*.80,o-d*.1,o+d*.25,o+d*.52,o+d*.95],[.22,.26,.24,.25,.13,.11],gl); tube('cap',[o+d*.92,o+d*1.0,o+d*1.06],[.11,.115,.11],mat('cap','#ff3d7f',.3,coat=.6)); tube('lab',[o-d*.55,o-d*.3,o-d*.05],[.238,.238,.238],mat('lab','#ffffff',.5))
    w=mat('sw','#ffffff',.5)
    for a0 in (200,20):
        P=[o+V((1.45*math.cos(math.radians(a0+k*9)),0.0-.25*math.sin(math.radians(a0+k*9)),.0+.42*math.sin(math.radians(a0+k*9)))) for k in range(6)]
        tube('arc',P,[.012,.03,.04,.045,.045,.05],w)
def P_wouldYouRather():
    base(brow='worry',look=(-.55,-1,.25),mouth='grin',L=dict(pts=[(-.86,-.05,1.20),(-1.22,-.2,1.05),(-1.48,-.35,1.25),(-1.52,-.42,1.48)],hand=(-1.53,-.45,1.56),f=[(-.17,-.02,.10),(.17,-.02,.10),(0,-.15,.08)]),
         R=dict(pts=[(.86,-.05,1.20),(1.22,-.2,1.05),(1.48,-.35,1.25),(1.52,-.42,1.48)],hand=(1.53,-.45,1.56),f=[(-.17,-.02,.10),(.17,-.02,.10),(0,-.15,.08)]))
    rbox('blue',(-1.55,-.47,1.98),(.56,.56,.56),mat('bl','#24c4e4',.25,coat=.6),rot=(.1,.15,.5),bev=.25)
    ball('yel',(1.55,-.47,2.0),.33,mat('ye','#ffc433',.25,coat=.6))
def P_spy():
    base(hat='fedora',shades=True,mouth='smirk',horns=False,L=dict(pts=[(-.86,-.05,1.2),(-1.25,-.3,.95),(-1.30,-.75,1.0),(-1.10,-1.05,1.22)],hand=(-1.05,-1.12,1.30)))
    c=V((-1.12,-1.22,1.92)); gd=mat('gold','#ffc433',.25,metal=.3,coat=.6)
    bpy.ops.mesh.primitive_torus_add(major_radius=.36,minor_radius=.055,major_segments=64,location=c,rotation=(math.radians(90),0,0)); t=bpy.context.object; t.data.materials.append(gd); smooth(t)
    ball('gl',c,(.34,.03,.34),mat('gls','#bfeaff',.05,coat=1)); tube('h',[c+V((.02,0,-.38)),V((-1.06,-1.24,1.35)),V((-1.02,-1.24,1.02))],[.05,.07,.08],mat('hd','#2a1a4a',.4,coat=.5))
    tube('gsh',[c+V((-.17,-.05,.12)),c+V((-.08,-.05,.2)),c+V((.05,-.05,.22))],[.015,.025,.015],mat('w2','#ffffff',.2,emit=1))
def P_mafia():
    base(hat='fedora',mask=True,mouth='smirk',brow='mean',horns=False,look=(.6,-1,.05),R=dict(pts=[(.86,-.05,1.20),(1.22,-.25,.95),(1.15,-.75,.92),(.72,-1.05,1.02)],hand=(.62,-1.10,1.06),f=[(-.13,-.10,.22),(-.02,-.14,.0),(.08,-.12,-.08)]))
    rd=mat('scarf','#e0163f',.7,sheen=.5)
    P=[V((1.13*math.cos(q),-.90*math.sin(q)-.03,.66-.10*math.sin(q))) for q in [math.pi*i/12 for i in range(-1,14)]]; tube('scarf',P,[.17]*len(P),rd); tube('tail',[(.45,-.95,.62),(.62,-1.1,.40),(.60,-1.12,.12)],[.13,.14,.17],rd)
def P_hotPotato():
    base(brow='worry',mouth='o',look=(0,-1,-.45),eyes=1.08,L=dict(pts=[(-.86,-.05,1.15),(-1.2,-.4,.85),(-.95,-.95,.42),(-.55,-1.25,.36)],hand=(-.44,-1.32,.36),f=[(.05,-.05,.17),(-.02,-.12,.1),(.1,-.12,-.05)]),
         R=dict(pts=[(.86,-.05,1.15),(1.2,-.4,.85),(.95,-.95,.42),(.55,-1.25,.36)],hand=(.44,-1.32,.36),f=[(-.05,-.05,.17),(.02,-.12,.1),(-.1,-.12,-.05)]))
    p=ball('pot',(0,-1.42,.42),(.36,.27,.27),mat('pot','#b8763a',.75),(0,.2,0)); 
    for x,z in ((-.15,.08),(.1,.12),(.18,-.05),(-.05,-.1)): ball('eye2',(x,-1.67+abs(x)*.3,.42+z),(.03,.02,.022),mat('pe','#7a4a20',.8))
    for x,h,s in ((-.17,.24,.10),(.02,.34,.13),(.18,.22,.09)):
        for col,k in (('#ff5a1f',1),('#ffc433',.6)):
            b=V((x,-1.42-(1-k)*.12,.60)); tube('fl',[b,b+V((.03,0,h*.35*k)),b+V((-.04,0,h*.7*k)),b+V((.02,0,h*k))],[s*k,s*1.1*k,s*.6*k,.008],mat('fl'+col,col,.4,emit=1.3))
    for sx,x,z in ((-1,-1.18,2.2),(1,1.15,2.3),(-1,-1.35,1.8)): tube('sw',[(x,-.5,z),(x+.0,-.5,z-.09),(x,-.5,z-.17)],[.012,.05,.07],mat('sweat','#7fe3ff',.1,coat=1)); ball('swb',(x,-.5,z-.18),.072,mat('sweat2','#7fe3ff',.1,coat=1))
def P_pointAt():
    base(look=(-.75,-1,.05),brow='up',mouth='grin',L=dict(pts=[(-.86,-.10,1.25),(-1.20,-.30,1.30),(-1.50,-.45,1.38),(-1.74,-.52,1.44)],hand=(-1.84,-.55,1.46),hs=1.2,f=[(-.44,-.06,.07),(-.05,-.15,-.10),(.06,-.15,-.06),(-.02,-.02,.24)]),R=dict(pts=[(.86,-.05,1.20),(1.28,-.1,1.10),(1.40,-.25,.82),(1.08,-.55,.72)],hand=(.98,-.62,.72)))
def P_roadTrip():
    base(feet=False,look=(-.4,-1,.1),hat='party',R=UPR,L=dict(pts=[(-.86,-.05,1.2),(-1.15,-.5,.95),(-1.05,-.95,.72),(-.85,-1.10,.70)],hand=(-.80,-1.14,.72)))
    y=mat('car','#ffc433',.22,coat=.9); k=mat('ty','#22143f',.6); w=mat('wh','#ffffff',.3,coat=.4); c=mat('lt','#fff3b8',.2,emit=.8); cy=mat('cy','#24c4e4',.3,coat=.5)
    rbox('car',(0,-.35,.02),(3.5,1.95,.95),y,bev=.42,seg=12); rbox('stripe',(0,-1.33,.0),(3.1,.08,.16),w,bev=.45); rbox('bump',(0,-1.32,-.30),(3.2,.16,.16),cy,bev=.45)
    for sx in (-1,1):
        ball('hl',(sx*1.25,-1.30,.16),(.21,.10,.21),c); 
        for yy in (-.9,.4): ball('wheel',(sx*1.52,yy,-.40),(.18,.36,.36),k); ball('hub',(sx*1.66,yy,-.40),(.08,.17,.17),w)
    bpy.ops.mesh.primitive_torus_add(major_radius=.34,minor_radius=.045,location=(-.62,-1.12,.62),rotation=(math.radians(65),0,0)); t=bpy.context.object; t.data.materials.append(k); smooth(t)
def P_tv():
    pu=mat('tvb','#7a3cf0',.3,coat=.7); sc=mat('scr','#2b0f6e',.2,emit=.5,coat=.6); y=mat('kn','#ffc433',.3,coat=.6); w=mat('w','#ffffff',.2,coat=.6); k=mat('k','#160a2c',.1,coat=1); pk=mat('pk','#ff3d7f',.35,coat=.5)
    rbox('tv',(0,0,1.25),(2.7,1.1,1.95),pu,bev=.3,seg=12); rbox('scr',(-.22,-.53,1.28),(1.85,.12,1.42),sc,bev=.9,seg=10)
    for z in (1.65,1.25): ball('kn',(1.03,-.57,z),(.14,.09,.14),y)
    for i in range(3): rbox('sp',(1.03,-.56,.86-i*.10),(.26,.05,.045),w,bev=.4)
    for sx in (-1,1):
        ball('e',(-.22+sx*.34,-.62,1.46),(.21,.07,.24),w); ball('p',(-.22+sx*.34+.04,-.67,1.46),(.11,.05,.13),k); ball('h',(-.26+sx*.34,-.71,1.53),.035,w)
        tube('ant',[(sx*.05,0,2.2),(sx*.35,0,2.6),(sx*.62,0,2.92)],[.04,.035,.03],w); ball('at',(sx*.64,0,2.95),.10,pk); tube('leg',[(sx*.8,0,.35),(sx*.92,0,.18),(sx*1.0,0,.02)],[.09,.08,.06],y)
    ol=smile(0,0,.34,.36); n=len(ol); me=bpy.data.meshes.new('m'); me.from_pydata([(-.22+x,-.615,1.12+z) for x,z in ol],[],[tuple(range(n))]); obj('m',me,[mat('mm','#ff3d7f',.4,emit=.4)])
    confetti(16,((-1.7,1.7),(-.8,-.5),(2.3,3.1)),seed=5)
def P_lights():
    b=mat('b','#2d1a5c',.35,coat=.5); cols=['#ff3d7f','#ffc433','#24c4e4','#36d399']
    rbox('base',(0,0,1.2),(2.5,.6,2.5),b,rot=(.25,0,.35),bev=.6,seg=12); M=Matrix.Translation((0,0,1.2))@Matrix.Rotation(.35,4,'Z')@Matrix.Rotation(.25,4,'X')
    for i,c in enumerate(cols):
        o=rbox('bt',(0,0,0),(.92,.35,.92),mat('l'+c,c,.25,coat=.8,emit=(1.6 if i==1 else .12)),bev=.7,seg=10); bpy.context.view_layer.update(); o.matrix_world=M@Matrix.Translation(((-.54 if i%2==0 else .54),-.33,(.54 if i<2 else -.54)))
def P_rush():
    w=mat('w','#ffffff',.3,coat=.5); y=mat('y','#ffc433',.25,coat=.8); k=mat('k','#22103f',.4); pk=mat('pk','#ff3d7f',.3,coat=.6); c=V((0,0,1.25))
    ball('rim',c,(1.18,.32,1.18),y); ball('face',c+V((0,-.13,0)),(1.0,.26,1.0),w); tube('stem',[c+V((0,0,1.1)),c+V((0,0,1.35)),c+V((0,0,1.45))],[.13]*3,y); rbox('btn',c+V((0,0,1.52)),(.5,.4,.22),pk,bev=.45)
    for sx in (-1,1): tube('ear',[c+V((sx*.75,0,.85)),c+V((sx*.88,0,1.0)),c+V((sx*.95,0,1.08))],[.1,.1,.12],pk)
    for i in range(12):
        a=math.pi*i/6; rbox('tk',c+V((.80*math.sin(a),-.30,.80*math.cos(a))),(.07,.05,.17 if i%3==0 else .10),k,rot=(0,a,0),bev=.4)
    tube('hand',[c+V((0,-.40,0)),c+V((.22,-.42,.30)),c+V((.40,-.42,.55))],[.055,.05,.03],pk); ball('pin',c+V((0,-.41,0)),.09,k)
    for i,(z,l) in enumerate(((.55,.55),(.2,.8),(-.15,.5))): rbox('sp',c+V((-1.75+.1*i,0,z)),(l,.09,.09),mat('sl','#24c4e4',.3),bev=.45)
def P_twenty48():
    cols=[('#ff3d7f',-.55,.55,-.15),('#24c4e4',.62,.55,.12),('#ffc433',.02,1.72,.08)]; w=mat('w','#ffffff',.3,coat=.4)
    font=bpy.data.fonts.load('/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf')
    for (c,x,z,r),t in zip(cols,('4','8','2')):
        rbox('t',(x,0,z),(1.08,1.0,1.08),mat('t'+c,c,.25,coat=.7),rot=(0,0,r-.25),bev=.35,seg=10)
        cu=bpy.data.curves.new('tx','FONT'); cu.body=t; cu.font=font; cu.size=.85; cu.align_x='CENTER'; cu.align_y='CENTER'; cu.extrude=.04; cu.bevel_depth=.012; cu.materials.append(w)
        o=bpy.data.objects.new('tx',cu); bpy.context.collection.objects.link(o); o.matrix_world=Matrix.Translation((x,0,z))@Matrix.Rotation(r-.25,4,'Z')@Matrix.Translation((0,-.52,0))@Matrix.Rotation(math.radians(90),4,'X')
CAMS={'default':((.0,-9.2,1.9),(0,-.1,1.55),66),'pointAt':((.0,-9.2,1.9),(-.35,-.1,1.5),60),'roadTrip':((-.6,-9.4,1.7),(0,-.2,1.12),60),'tv':((-1.6,-9,2.2),(0,0,1.45),62),'lights':((0,-9,2.4),(0,0,1.2),80),'rush':((1.4,-9,2.0),(-.15,0,1.3),70),'twenty48':((-.6,-9,2.6),(.02,0,1.12),76)}
def lights():
    world('#7a5cf0',.75)
    light('key',(-3.5,-5,5.5),(0,0,1.3),900,3); light('fill',(4.5,-4.5,2.5),(0,0,1.2),340,4,'#ffd0e8')
    light('rimL',(-3.5,3.2,3.6),(0,0,1.6),480,2,'#3ad6ff'); light('rimR',(3.6,3.0,3.8),(0,0,1.6),480,2,'#ffb02e')
if __name__=='__main__':
    pose,out,size,samp=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]); reset()
    globals()['P_'+pose](); lights()
    if pose=='hero':
        backdrop('#5a24c4'); cam=((0,-10.5,1.9),(0,0,1.95),58); r=random.Random(4)
        for i,(x,z,c) in enumerate(((-2.15,3.0,'#ffc433'),(-2.65,2.2,'#24c4e4'),(2.25,3.1,'#24c4e4'),(2.75,2.2,'#ffc433'))):
            b=ball('bal',(x,1.6,z),(.46,.46,.56),mat('bal'+str(i),c,.18,coat=1,sss=.2)); tube('str',[(x,1.6,z-.55),(x+.1,1.6,z-1.2),(x-.05,1.6,z-2.0)],[.012]*3,mat('s','#ffffff',.5))
        for i in range(17):
            t=i/16; x=-4+8*t; z=3.93-.72*math.sin(math.pi*t); ball('bulb',(x,1.0,z),.085,mat('blb','#ffe08a',.3,emit=6))
        tube('wire',[(-4+8*i/16,1.0,4.45-.75*math.sin(math.pi*i/16)) for i in range(17)],[.015]*17,mat('wr','#2a1a4a',.6))
        confetti(60,((-2.8,2.8),(-1.0,1.5),(.02,4.3)),seed=9); confetti(24,((-2.6,2.6),(-2.4,.5),(.01,.02)),seed=11)
        camera(*cam); render(out,(size,int(size*1.12)),samp)
    else:
        camera(*CAMS.get(pose,CAMS['default'])); render(out,(size,size if pose!='roadTrip' else int(size*.8)),samp,transparent=True)
