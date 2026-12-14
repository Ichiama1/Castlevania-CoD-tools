from viewer import View,scan,hr,header,tracks,require,read,put,struct,np
from functools import lru_cache
@lru_cache(maxsize=64)
def bake(source,p):
    # A clip entered through an action can retain the mixer's previous IK.
    # Give it explicit targets in the native parent frames for each edited chain.
    missing=[c for c in hr.records(source) if c not in hr.records(p)]
    if not missing:return p
    n,rig,t=header(p)
    require(rig==hr.RIG and hr.records(source)==hr.CHAINS)
    obj=View(scan(),'playhector/0A43',p)
    obj.use_ik=False
    mats=np.stack([obj.matrices(j) for j in range(n+1)])
    xyz=mats[:,:,3,:3]
    replace={}
    for target,_,start,end,guide in missing:
        a=xyz[:,start];b=xyz[:,rig[end]];c=xyz[:,end]
        axis=c-a
        axis/=np.maximum(1e-7,np.linalg.norm(axis,axis=1,keepdims=True))
        bend=b-a-axis*((b-a)*axis).sum(1,keepdims=True)
        plane=np.linalg.norm(bend,axis=1,keepdims=True)
        require(np.min(plane)>1e-4,'Dobra indeterminada no clipe')
        for j,value in [(target,c),(guide,b+bend*70/plane)]:
            parent=mats[:,rig[j]]
            local=np.einsum('fi,fji->fj',value-parent[:,3,:3],parent[:,:3,:3])
            replace[j]=np.column_stack((local,np.ones(n+1))).astype('<f4')
    out=bytearray(p)
    out[28:t]=source[28:t]
    first=read('<I',p,t+8)[0]
    for off in range(t+8,t+first,4):
        q=read('<I',p,off)[0]
        if not q:continue
        kind,fmt=read('<II',p,t+q)
        j=(fmt>>16)&255
        if j not in replace or kind not in (4,16):continue
        require(q!=first)
        small=int(n<=255)
        times=np.arange(n+1,dtype='u1' if small else '<u2').tobytes()
        times+=bytes(-len(times)%16)
        put('<I',out,off,len(out)-t)
        out.extend(struct.pack('<4I',4,(small<<24)|(j<<16)|(n+1),16,16+len(times)))
        out.extend(times)
        out.extend(replace.pop(j).tobytes())
        out.extend(bytes(-len(out)%128))
    require(not replace and hr.records(out)==hr.CHAINS)
    return bytes(out)
