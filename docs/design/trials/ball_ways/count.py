"""Issue 94: which closed pads open with tracks on the exact middle lines between balls, or a via in the exact middle of a ball. Pads and holes only."""
import collections, itertools, json, math, os, sys
from pathlib import Path
H='.'  # the folder with sh_new (a copy of the sources, with the compiled core in site) and loop82/share (saved runs)
sys.path[:0]=[H+'/sh_new/site',H+'/sh_new']
from copperway.router import board as bmod, small_via
from copperway.router.grid import pad_dist
import numpy as np
C=Path(os.path.expanduser('~/routed/.work/corpus')); man={e['slug']:e['local_pcb'] for e in json.load(open(C/'manifest.json'))}
EPS=1e-4
def study(slug, part):
    B=bmod.load(C/slug/man[slug],'jlcpcb',keep='locked'); r=B.rules; name={}
    for p in B.pads: name[(p.ref,str(p.num))]=p
    rep=[json.load(open(f'{H}/loop82/share/{slug}/new-{o}/report.json')) for o in range(1,2)][0]['open_reasons']['connections']
    closed=[]
    for c in rep:
        if c['category']=='no_way':
            e=c['ends'][c['closed_end']]; closed.append((c['net'],e['part'],str(e['pad'])))
    balls=[p for p in B.pads if p.ref==part]; lay=balls[0].layers[0]
    same=[p for p in B.pads if lay in p.layers]; drilled=[p for p in B.pads if p.drill]
    xs=sorted({round(p.x,4) for p in balls}); P=round(min(b-a for a,b in zip(xs,xs[1:]) if b-a>0.1),4); x0,y0=xs[0],min(p.y for p in balls)
    nx=round((max(p.x for p in balls)-x0)/P); ny=round((max(p.y for p in balls)-y0)/P)
    cl=r.clearance; tr=r.track; hc=r.hole_clearance
    near=lambda S,x,y,R: [p for p in S if abs(p.x-x)<R+max(p.w,p.h) and abs(p.y-y)<R+max(p.w,p.h)]
    def seg(p,a,b):
        dx,dy=b[0]-a[0],b[1]-a[1]; t=0 if dx==dy==0 else max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy))); return math.dist(p,(a[0]+t*dx,a[1]+t*dy))
    def kept(x,y,net,layer,vias=True):  # distance to locked copper of other nets: (to copper, to a hole)
        q=h=1e9
        for k in B.kept:
            if k.net==net or (k.kind!='via' and layer and layer not in k.layers): continue
            d=min(seg((x,y),a,b) for a,b in zip(k.pts,k.pts[1:])) if len(k.pts)>1 else math.dist((x,y),k.pts[0]); q=min(q,d-k.width/2)
        for v in list(B.kept_vias)+[(k.pts[0][0],k.pts[0][1],k.width,getattr(k,'drill',.2) or .2,k.net,False) for k in B.kept if k.kind=='via']:
            d=math.dist((x,y),v[:2]); h=min(h,d-v[3]/2)
            if v[4]!=net: q=min(q,d-v[2]/2)
        return q,h
    def track_ok(net,a,b,pads=None):
        w=1e9
        for t in np.linspace(0,1,27):
            x,y=a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])
            q,h=kept(x,y,net,lay); w=min(w,q-tr/2-cl,h-tr/2-hc)
            for p in near(same,x,y,.6):
                if p.net!=net: w=min(w,float(pad_dist(p,np.float64(x),np.float64(y)))-tr/2-max(cl,p.clearance or 0))
        return w
    def via_ok(net,x,y,d,h):
        q,hh=kept(x,y,net,None); w=min(q-d/2-cl,q-h/2-hc,hh-h/2-r.hole_to_hole)
        for p in near(B.pads,x,y,1.0):
            q=float(pad_dist(p,np.float64(x),np.float64(y)))
            if p.net!=net: w=min(w,q-d/2-max(cl,p.clearance or 0),q-h/2-hc)
            if p.drill: w=min(w,math.dist((x,y),(p.x,p.y))-p.drill/2-h/2-r.hole_to_hole)
        return w
    node=lambda i,j:(x0+(i-.5)*P,y0+(j-.5)*P); N=[(i,j) for i in range(0,nx+2) for j in range(0,ny+2)]
    print('==',slug,part,'pitch',P,'balls',len(balls),'track',tr,'clearance',cl,'via',r.via_d,r.via_drill,'hole clearance',hc,'closed connections',len(closed),'pads',len(set(closed)))
    out={}
    for net,pt,num in sorted(set(closed)):
        p=name[(pt,num)]; vd,vh=r.net_via.get(net,(r.via_d,r.via_drill)); sizes=[('class',vd,vh)]
        try: s=small_via.size(r,net)
        except Exception: s=None
        if s: sizes.append(('small',*s[:2]))
        inpad={k:round(via_ok(net,p.x,p.y,d,h),4) for k,d,h in sizes}
        i,j=round((p.x-x0)/P),round((p.y-y0)/P); start=[(i+a,j+b) for a in(0,1) for b in(0,1)]
        good={n for n in start if track_ok(net,(p.x,p.y),node(*n))>=-EPS}; seen=dict.fromkeys(good,None); Q=collections.deque(good); hit=None; worst=9
        while Q and hit is None:
            n=Q.popleft(); X=node(*n)
            for k,d,h in sizes:
                if via_ok(net,*X,d,h)>=-EPS: hit=(k+' via',n)
            if n[0] in(0,nx+1) or n[1] in(0,ny+1): hit=hit or ('edge of the chip',n)
            for a,b in((1,0),(-1,0),(0,1),(0,-1)):
                m=(n[0]+a,n[1]+b)
                if m in seen or not(0<=m[0]<=nx+1 and 0<=m[1]<=ny+1): continue
                w=track_ok(net,X,node(*m))
                if w>=-EPS: seen[m]=n; Q.append(m)
        L=0; w=9
        if hit:
            m=hit[1]
            while seen[m] is not None: w=min(w,track_ok(net,node(*m),node(*seen[m]))); m=seen[m]; L+=1
        out[(net,pt,num)]=hit; print(' ',net,pt+'.'+num,'| via in the ball, spare:',inpad,'| way on the middle lines:',(hit[0],'%d gaps'%L,'spare %.4f mm each side'%w if L else '') if hit else 'none', '' if hit else 'first gaps %s'%[round(track_ok(net,(p.x,p.y),node(*n)),4) for n in start])
    # all at the same time: no place on the middle lines twice (each net takes the shortest way that is left; several orders)
    import random
    def together(order):
        used=set(); n=0
        for net,pt,num in order:
            p=name[(pt,num)]; vd,vh=r.net_via.get(net,(r.via_d,r.via_drill)); i,j=round((p.x-x0)/P),round((p.y-y0)/P)
            Q=collections.deque(m for m in [(i+a,j+b) for a in(0,1) for b in(0,1)] if m not in used and track_ok(net,(p.x,p.y),node(*m))>=-EPS); seen=dict.fromkeys(Q); hit=None
            while Q and hit is None:
                m=Q.popleft()
                if m[0] in(0,nx+1) or m[1] in(0,ny+1) or via_ok(net,*node(*m),vd,vh)>=-EPS or via_ok(net,*node(*m),.45,.2)>=-EPS: hit=m; break
                for a,b in((1,0),(-1,0),(0,1),(0,-1)):
                    q=(m[0]+a,m[1]+b)
                    if q not in seen and q not in used and 0<=q[0]<=nx+1 and 0<=q[1]<=ny+1 and track_ok(net,node(*m),node(*q))>=-EPS: seen[q]=m; Q.append(q)
            if hit is not None:
                n+=1
                while hit is not None: used.add(hit); hit=seen[hit]
        return n
    track_ok=__import__('functools').lru_cache(None)(track_ok); via_ok=__import__('functools').lru_cache(None)(via_ok)
    L=sorted(set(closed)); print('  at the same time: pads',max(together(random.Random(s).sample(L,len(L))) for s in range(30)),'of',len(L))
    op=lambda c: bool(out[c]) or False
    print('  opened by a track: pads',sum(map(op,set(closed))),'of',len(set(closed)),'; connections',sum(map(op,closed)),'of',len(closed))
study('ottercast-audio-v2','U1'); study('zynq-som-pinguz','U7')
