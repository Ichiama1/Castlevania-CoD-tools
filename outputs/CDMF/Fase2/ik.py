"""CDMF 1.15 US. Final pass for a dense, authored Hector motion, before DAR packing."""
import sys
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.ndimage import gaussian_filter1d
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parents[1]/'Gallery'))
from viewer import geometry,View,scan,hr,tracks,require,header

@lru_cache(1)
def library():
    return scan()

def evaluate(p,ik=True):
    view=View(library(),'playhector/0A43',p)
    view.use_ik=ik
    return np.stack([view.matrices(i) for i in range(view.frames+1)])

def soles(m):
    from viewer import geometry
    vv,ids,w,_,inv=geometry('playhector',0xa18)[1]
    ys=(inv@m)[:,:,:,1]
    def surface(b):
        mask=np.isin(ids[:,0],[b,b+4])
        points=sum(np.einsum('ij,fij->fi',vv[mask],ys[:,ids[mask,j]])*w[mask,j] for j in range(4))
        return points.max(1)
    return np.stack([surface(21),surface(22)],axis=1)

def lengths(x):
    return np.linalg.norm(x,axis=-1,keepdims=True)

def unit(v):
    require(np.all(lengths(v)>1e-6),'Segmento ou plano degenerado')
    return v/lengths(v)

def rowmul(vec,mat):
    return np.einsum('fi,fij->fj',vec,mat)

def parent_space(m,bone,x):
    parent=m[:,hr.RIG[bone]]
    return rowmul(x-parent[:,3,:3],parent[:,:3,:3].transpose(0,2,1))

def encode(p,positions,rotations):
    out=bytearray(p)
    n=header(p)[0]+1
    missing={(16,b) for b in positions}|{(13,b) for b in rotations}
    for kind,b,t,values,off in tracks(p):
        if (kind,b) not in missing:continue
        require(np.array_equal(t,np.arange(n)),f'Canal {kind}/{b} precisa de uma amostra por tick')
        if kind==16:
            v=positions[b]
            scale=16  # The port always converts type 16 using four fractional bits.
            require(np.max(np.abs(v))<2047.95,'Posição fora do formato')
            packed=np.column_stack((v,np.ones(n)))*scale
        else:
            q=Rotation.from_matrix(rotations[b].transpose(0,2,1)).as_quat()
            for j in range(1,n):
                if q[j]@q[j-1]<0:q[j]*=-1
            packed=q*32767
        require(np.isfinite(packed).all() and np.max(np.abs(packed))<=32767.1)
        out[off:off+n*8]=np.rint(packed).astype('<i2').tobytes()
        missing.remove((kind,b))
    require(not missing,f'Canais ausentes ou incompatíveis {sorted(missing)}')
    require(len(out)==len(p))
    return bytes(out)

def floor_target(x,b,e,depth,air):
    # Y grows down. Keep the authored pitch of the boot. Only correct the
    # sole at contact, letting a raised boot follow the original trajectory.
    start=x[:,b]
    dest=x[:,e].copy()
    mid=hr.RIG[e]
    reach=lengths(x[:,mid]-start)+lengths(dest-x[:,mid])
    contact=np.clip((depth+5)/5,0,1)
    contact[air]=0
    dest[:,1]-=depth*contact
    # Damp tiny horizontal drift when planted, leave traversals and pivots free.
    flat=dest[:,[0,2]]
    speed=np.linalg.norm(np.gradient(flat,axis=0),axis=1)
    strength=contact*np.clip(1-speed/3,0,1)
    smooth=gaussian_filter1d(flat,1.5,axis=0,mode='nearest')
    dest[:,[0,2]]+=strength[:,None]*(smooth-flat)
    radius=lengths(dest-start)
    far=radius[:,0]>reach[:,0]
    dest[far]=start[far]+(dest-start)[far]*(reach[far]-.002)/radius[far]
    dest[air]=x[air,e]
    return dest

def convert(payload,*,air_windows=(),grip=None,offsets=None):
    """Return a new type-18 payload. Offsets are model-space XYZ deltas by
    target/guide node and tick. The input must be the pre-IK export."""
    require(hr.records(payload)==hr.CHAINS,'Esqueleto ou tabela IK incompatível')
    fk=evaluate(payload,False)
    x=fk[:,:,3,:3]
    n=len(x)
    air=np.zeros(n,bool)
    for a,b in air_windows:
        require(0<=a<=b<n)
        air[a:b+1]=True
    y=soles(fk)
    moves={}
    offsets=offsets or {}
    for key,points in offsets.items():
        b=int(key)
        require(b in (6,7,12,13,29,30,31,32) and points,'Controle de IK inválido')
        pairs=sorted((int(t),v) for t,v in points.items())
        times=np.array([t for t,v in pairs])
        vals=np.array([v for t,v in pairs],float)
        require(0<=times[0]<=times[-1]<n and np.all(np.diff(times)>0))
        require(vals.shape==(len(times),3) and np.isfinite(vals).all())
        moves[b]=np.stack([np.interp(np.arange(n),times,col) for col in vals.T],axis=1)
    pos={}
    bind=geometry('playhector',0xa18)[0]
    pelvis=np.linalg.inv(bind[3])@fk[:,3]
    seed={}
    for t,_,b,e,g in hr.CHAINS:
        mid=hr.RIG[e]
        a=x[:,b]
        dest=floor_target(x,b,e,y[:,e-21],air) if e in (21,22) else x[:,e].copy()
        dest+=moves.get(t,0)
        # Carry the actual bend direction into the target plane. Extend the
        # guide past the joint so quantization cannot flip a shallow bend.
        old=unit(x[:,e]-a)
        u=x[:,mid]-a
        if e in (21,22):
            # A near-straight leg loses its pole and can flip on consecutive
            # samples. Use the boot and pelvis frames, including during rolls.
            boot=np.linalg.inv(bind[e])@fk[:,e]
            outward=-1 if e==21 else 1
            bend=unit(.66*boot[:,2,:3]+.34*pelvis[:,2,:3]+.17*outward*pelvis[:,0,:3])
            # Reconstruct the native knee hinge. Its local rotation needs a
            # defined reference plane even at full extension. IK determines
            # the final angle and the hip, foot and torso retain their inputs.
            y1=unit(u)
            normal=unit(np.cross(y1,bend))
            side=np.cross(y1,normal)
            flex=np.arccos(np.clip(np.sum(y1*unit(x[:,e]-x[:,mid]),axis=1),-1,1))
            ang=np.maximum(flex,.12)[:,None]
            y2=y1*np.cos(ang)+side*np.sin(ang)
            thigh=hr.BASES[b]@np.stack([side,y1,normal],axis=1)
            shin=hr.LOWER@np.stack([np.cross(y2,normal),y2,normal],axis=1)
            seed[mid]=shin@thigh.transpose(0,2,1)
        else:
            bend=unit(u-old*np.sum(old*u,axis=1,keepdims=True))
        axis=unit(dest-a)
        lateral=unit(bend-axis*np.sum(bend*axis,axis=1,keepdims=True))
        pole=(a+dest)*.5+lateral*105+moves.get(g,0)
        require(np.min(lengths(np.cross(axis,pole-a)))>1,'Guia quase colinear')
        pos[t]=parent_space(fk,t,dest)
        pos[g]=parent_space(fk,g,pole)
    solved=evaluate(encode(payload,pos,seed))
    rot=dict(seed)
    for end in (21,22):
        parent=solved[:,hr.RIG[end],:3,:3]
        rot[end]=fk[:,end,:3,:3]@parent.transpose(0,2,1)
    # Constant held attachment measured during the stable part of the original
    # clips. Never use a stowed position at the beginning/end of the donor.
    if grip is not None:
        require(grip in (10,15))
        hand=27 if grip==10 else 28
        mount=np.array([[-1,0,0,0],[0,0,1,0],[0,1,0,0],[-13.35,2.5,-3.42 if grip==10 else 3.42,1.]])
        local=mount@solved[:,hand]@np.linalg.inv(solved[:,4])
        pos[grip]=local[:,3,:3]
        rot[grip]=local[:,:3,:3]
    return encode(payload,pos,rot)


