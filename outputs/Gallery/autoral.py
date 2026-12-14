"""Create independent type-18 motions from the model's local bind matrices."""
import struct
from functools import lru_cache
import numpy as np
from scipy.spatial.transform import Rotation as R,Slerp
from viewer import geometry,hr,tracks,header,require

# Only used to select Hector's model in the Gallery.
MODEL_KEY='playhector/0A43'
HELPERS={j for t,_,_,_,g in hr.CHAINS for j in (t,g)}
BONES=tuple(j for j in range(33) if j not in HELPERS and j not in (10,15))
@lru_cache(1)
def rest():
    world=geometry('playhector',0xa18)[0]
    require(len(world)==33,'Modelo de Hector incompatível.')
    return np.stack([m if p==255 else m@np.linalg.inv(world[p]) for m,p in zip(world,hr.RIG)])

def points(mapping,n,width,limit):
    require(isinstance(mapping,dict) and 0<len(mapping)<=n+1,'Lista de chaves inválida.')
    require(all(isinstance(k,str) and k in valid(n) for k in mapping),'Chave fora da duração.')
    t=sorted(map(int,mapping))
    values=[mapping[str(k)] for k in t]
    require(all(isinstance(v,list) and len(v)==width and all(type(x) in (int,float) and -limit<=x<=limit for x in v)
                for v in values),f'Cada chave precisa de {width} valores entre −{limit} e {limit}.')
    return t,np.array(values,float)

@lru_cache(32)
def valid(n):
    return frozenset(map(str,range(n+1)))

def interpolate(mapping,n,limit):
    times,v=points(mapping,n,3,limit)
    return np.array([np.interp(np.arange(n+1),times,col) for col in v.T]).T

def poses(spec,keys):
    require(isinstance(spec,dict) and set(spec)<={'duracao','quadril','rotacoes'},'Dados autorais inválidos.')
    n=spec.get('duracao')
    require(type(n)==int and 5<=n<=600,'A duração deve ser de 5 a 600 quadros.')
    imported=spec.get('rotacoes',{})
    for data in (keys,imported):
        require(isinstance(data,dict) and set(data)<=set(map(str,BONES)),'Canal de rotação indisponível.')
    local=np.repeat(rest()[None],n+1,axis=0)
    if 'quadril' in spec:local[:,1,3,:3]+=interpolate(spec['quadril'],n,600)
    for b in BONES:
        k=str(b)
        if k in imported:
            t,q=points(imported[k],n,4,1.001)
            require(np.allclose(np.linalg.norm(q,axis=1),1,atol=.001),'Quaternion inválido.')
            rot=R.from_quat(q)
            if len(t)>1:rot=Slerp(t,rot)(np.clip(np.arange(n+1),t[0],t[-1]))
        else:rot=R.from_matrix(rest()[b,:3,:3].T)
        if k in keys:rot=rot*R.from_euler('xyz',interpolate(keys[k],n,360),degrees=True)
        local[:,b,:3,:3]=rot.as_matrix().swapaxes(-1,-2)
    world=local.copy()
    for b,parent in enumerate(hr.RIG):
        if parent!=255:world[:,b]=local[:,b]@world[:,parent]
    # Reconstruct the native IK target and pole in their own parent spaces.
    xyz=world[:,:,3,:3]
    for target,_,start,end,pole in hr.CHAINS:
        a,b,c=xyz[:,start],xyz[:,hr.RIG[end]],xyz[:,end]
        axis=c-a
        axis/=np.maximum(np.linalg.norm(axis,axis=1,keepdims=True),1e-10)
        bend=b-a-axis*((b-a)*axis).sum(1,keepdims=True)
        length=np.linalg.norm(bend,axis=1,keepdims=True)
        require(length.min()>1e-4,'Cadeia sem plano de dobra. Flexione um pouco o joelho ou cotovelo.')
        for j,v in [(target,c),(pole,b+70*bend/length)]:
            parent=world[:,hr.RIG[j]]
            local[:,j,3,:3]=np.einsum('fi,fji->fj',v-parent[:,3,:3],parent[:,:3,:3])
    return local

def pack(local):
    n=len(local)-1
    rig=struct.pack('<IHHII',0xff010003,33,4,16,82)
    rig+=b''.join(bytes((b,parent)) for b,parent in enumerate(hr.RIG))
    rig+=b''.join(bytes(c) for c in hr.CHAINS)
    rig+=bytes(-len(rig)%4)
    t=28+len(rig)
    payload=bytearray(struct.pack('<7I',0xff010001,n,0,0,28,t,0)+rig+struct.pack('<II',0xff010002,0))
    channels=[]
    for b in range(33):
        if b in BONES:
            q=R.from_matrix(local[:,b,:3,:3].transpose(0,2,1)).as_quat()
            q[1:]*=np.cumprod(np.where(np.sum(q[1:]*q[:-1],axis=1)<0,-1,1))[:,None]
            channels.append((1,b,q))
        if b in HELPERS or b in (0,1):
            channels.append((4,b,local[:,b,3]))
    payload.extend(bytes(4*(len(channels)+1)))
    payload.extend(bytes(-len(payload)%16))
    for slot,(kind,b,values) in enumerate(channels):
        struct.pack_into('<I',payload,t+8+slot*4,len(payload)-t)
        data=values.astype('<f4')
        if np.array_equal(data,np.broadcast_to(data[:1],data.shape)):data=data[:1]
        small=int(n<256)
        stamps=np.arange(len(data),dtype='u1' if small else '<u2').tobytes()
        stamps+=bytes(-len(stamps)%16)
        payload.extend(struct.pack('<4I',kind,(small<<24)|(b<<16)|len(data),16,16+len(stamps)))
        payload.extend(stamps+data.tobytes())
    payload.extend(bytes(-len(payload)%128))
    result=bytes(payload)
    require(header(result)==(n,hr.RIG,t) and hr.records(result)==hr.CHAINS)
    decoded=list(tracks(result))
    require(len(decoded)==len(channels) and all(ts[0]==0 and ts[-1] in (0,n) and np.isfinite(v).all()
            for _,_,ts,v,_ in decoded),'Falha na verificação das trilhas.')
    return result

def render(spec,keys):
    return pack(poses(spec,keys))
