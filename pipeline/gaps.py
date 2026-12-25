"""python gaps.py outdir [open]   (after export.py and: node reach.mjs outdir [open])
Casts rays from everywhere a visitor can walk and lists faces seen from behind, which show as holes, and views out of the basements."""
import json,struct,sys,numpy as np,math
from multiprocessing import Pool
import bpy
from mathutils.bvhtree import BVHTree
from collections import defaultdict
O=sys.argv[1]; OPEN=len(sys.argv)>2 and sys.argv[2]=='open'
def rd(fn):
    b=open(fn,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n]); B=b[28+n:]
    def acc(i):
        a=j['accessors'][i]; v=j['bufferViews'][a['bufferView']]; c={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]; t={5126:'<f4',5125:'<u4',5121:'u1',5120:'i1'}[a['componentType']]
        return np.frombuffer(B,t,a['count']*c,v['byteOffset']+a.get('byteOffset',0)).reshape(-1,c)
    for m in j['meshes']:
        p=m['primitives'][0]; yield m['name'],j['materials'][p['material']]['name'],acc(p['attributes']['POSITION']),acc(p['indices']).reshape(-1,3)
V=[];T=[];info=[];b=0
for lv in ('B2','B1','S','G','L2','L3','R'):
    for nm,mat,P,I in rd(f'{O}/raw_{lv}.glb'):
        k,_,grp,own=nm.split('/')
        if k=='gl' or grp.startswith('part' if OPEN else 'strip'): continue
        V.append(P[:,[0,2,1]].astype(float)); T.append(I+b); b+=len(P); info+=[(k,lv,mat,grp)]*len(I)
V=np.concatenate(V);T=np.concatenate(T); A,B_,C=V[T[:,0]],V[T[:,1]],V[T[:,2]]; N=-np.cross(B_-A,C-A); N/=np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-12)
bvh=BVHTree.FromPolygons(V.tolist(),T.tolist(),epsilon=0)
pl=json.load(open(f'{O}/plan.json'))
def inp(x,y,p):
    c=False;j=len(p)-1
    for i in range(len(p)):
        a,b=p[i],p[j]
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]: c=not c
        j=i
    return c
def near(x,y,p):
    for i in range(len(p)):
        a,b=p[i-1],p[i];dx,dy=b[0]-a[0],b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/((dx*dx+dy*dy) or 1)))
        if math.hypot(a[0]+dx*t-x,a[1]+dy*t-y)<.2: return True
    return False
def pts(step=.8):
    R=set()
    for f in pl['floors']:
        xs=[a[0] for a in f['p']];ys=[a[1] for a in f['p']]
        if max(xs)>40: continue
        st=step if max(xs)-min(xs)>5 else .4
        for x in np.arange(min(xs)+.2,max(xs),st):
            for y in np.arange(min(ys)+.2,min(max(ys),43),st):
                if not inp(x,y,f['p']) or any(inp(x,y,h) for h in f['holes']): continue
                z=f['z']
                if f.get('s'):
                    x0,y0,z0,x1,y1,z1=f['s'];dx,dy=x1-x0,y1-y0;z=z0+(z1-z0)*max(0,min(1,((x-x0)*dx+(y-y0)*dy)/(dx*dx+dy*dy)))
                if any(o['z'][1]>z+.3 and o['z'][0]<z+1.7 and (inp(x,y,o['p']) or near(x,y,o['p'])) for o in pl['obst'] if not(OPEN and o.get('part'))): continue
                R.add((round(float(x),2),round(float(y),2),round(float(z),2)))
    return sorted(R)
rng=np.random.default_rng(1); n=900; i=np.arange(n)+.5; ph=np.arccos(1-2*i/n); th=math.pi*(1+5**.5)*i; DIR=np.c_[np.cos(th)*np.sin(ph),np.sin(th)*np.sin(ph),np.cos(ph)]
def run(ps):
    H=defaultdict(list)
    for p in ps:
        o=(p[0],p[1],p[2]+1.6); a=rng.random()*6.28; c,s=math.cos(a),math.sin(a)
        for d in DIR:
            d=(d[0]*c-d[1]*s,d[0]*s+d[1]*c,d[2]); h=bvh.ray_cast(o,d,200)
            if h[0] is None:
                if o[2]<-.3 and d[2]<.05: H[('ESC','','','')].append((p,d,None))
                continue
            k=info[h[2]]
            if k[0]=='lm' and N[h[2]]@np.array(d)>1e-3: H[k+(tuple(np.round(N[h[2]],1)),round(float(h[0][2]),1))].append((p,d,tuple(h[0])))
    return dict(H)
if __name__=='__main__':
    P=[tuple(p) for p in json.load(open(f'{O}/reach.json'))]; print('points',len(P),'tris',len(T)); H=defaultdict(list)
    with Pool(4) as q:
        for r in q.imap_unordered(run,[P[i::24] for i in range(24)]):
            for k,v in r.items(): H[k]+=v
    tot=sum(map(len,H.values())); print('bad rays',tot,'of',len(P)*n)
    # viewpoints nearest, and hit boxes
    for k,v in sorted(H.items(),key=lambda q:-len(q[1]))[:45]:
        h=np.array([a[2] for a in v if a[2]]) if v[0][2] else np.zeros((1,3)); q=np.array([a[0] for a in v]); e=v[len(v)//2]
        print(len(v),k,'hit',np.round(h.min(0),2).tolist(),np.round(h.max(0),2).tolist(),'from',np.round(q.min(0),1).tolist(),np.round(q.max(0),1).tolist(),'eg',e[0],np.round(e[1],2).tolist())
