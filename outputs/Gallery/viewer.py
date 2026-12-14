from library import *
import hector_rig as hr
from PIL import Image, ImageDraw
import math

def choose(info,key):
    name=key.split('/')[0]
    rig=info['clips'][key][1]
    candidates=[(n,k,r) for r,items in info['models'].items() if rig.startswith(r) and r for n,k in items
                if n==name or (r==rig and len(r)>4 and 'shadow' not in n)]
    if not candidates:return None
    return min(candidates,key=lambda a:(a[2]!=rig,a[0]!=name,-len(a[2]),a[0]!='playhector'))

@lru_cache(8)
def geometry(name,key):
    h=archive(name)[key][1]
    a=read('<16I',h)
    bind=np.frombuffer(h,'<f4',a[3]*16,a[2]).reshape(-1,4,4).astype(float)
    inv=np.linalg.inv(bind)
    q=a[9]
    verts=[]; groups=[]; weights=[]; tris=[]; total=0
    for _ in range(a[8]):
        g=read('<18I',h,q)
        o=q+g[2]
        bones=np.frombuffer(h,'<u2',g[7],q+g[8])
        num,=read('<I',h,o)
        require(num<=64)
        for j in range(num):
            base=o+12+52*j
            cmd=read('<13I',h,base)
            ni,nv,stride=cmd[6:9]
            if stride not in (64,68) or not nv or not len(bones) or ni<3:continue
            v=np.frombuffer(h,'<f4',nv*(stride//4),base+12+cmd[11]).reshape(nv,-1)
            ix=np.frombuffer(h,'<u2',ni,base+cmd[10]).astype(int)
            f=np.lib.stride_tricks.sliding_window_view(ix,3)
            f=f[(f.max(1)<nv)&(f[:,0]!=f[:,1])&(f[:,1]!=f[:,2])&(f[:,0]!=f[:,2])]
            if not len(f):continue
            slots=np.rint(v[:,-8:-4]/3).astype(int)
            w=v[:,-4:].astype(float)
            slots[w==0]=0
            pairs=np.frombuffer(h,'<u2',a[5]*2,a[6]).reshape(-1,2)
            pair_ids=np.frombuffer(h,'<u2',g[9],q+g[10])
            palette=np.concatenate((bones,pairs[pair_ids,1]))
            remap=np.frombuffer(h,'<u4',slots.max()+1,base+cmd[12])
            if slots.min()<0 or remap.max()>=len(palette) or palette.max()>=len(bind):continue
            ids=palette[remap[slots]]
            pt=np.column_stack((v[:,:3],np.ones(nv)))
            # Vertex positions are relative to the primary bone.
            verts.append(np.einsum('ni,nij->nj',pt,bind[ids[:,0]]))
            groups.append(ids)
            weights.append(w)
            tris.append(f+total)
            total+=nv
        q+=g[0]
    if not total:return bind,None
    return bind,(np.vstack(verts),np.vstack(groups),np.vstack(weights),np.vstack(tris),inv)

def sample(times,values,t,quaternion):
    j=times.searchsorted(t)
    if j==0:return values[0]
    if j>=len(times):return values[-1]
    alpha=(t-times[j-1])/max(1,times[j]-times[j-1])
    a,b=values[j-1],values[j]
    if quaternion and a@b<0:b=-b
    return a*(1-alpha)+b*alpha

class View:
    def __init__(self,info,key,p):
        self.key=key
        self.frames,self.rig,_=header(p)
        self.model=choose(info,key)
        self.mesh=None
        self.channels=list(tracks(p))
        self.bones={b:ts for kind,b,ts,v,o in self.channels if kind in (13,1)}
        self.rest=np.repeat(np.eye(4)[None],len(self.rig),axis=0)
        if self.model:
            bind,self.mesh=geometry(*self.model[:2])
            for i,mat in enumerate(bind):
                parent=self.rig[i]
                self.rest[i]=mat if parent==255 else mat@np.linalg.inv(bind[parent])
        self.hector=bool(self.model and self.model[:2]==('playhector',0xa18) and self.rig==hr.RIG)
        self.ik=hr.records(p) if self.hector else ()
        self.use_ik=True
        self.center=None
        self.yaw=-.40
        self.pitch=-.10
        self.zoom=1.
        self.last=None

    def matrices(self,t):
        m=self.rest.copy()
        quats=[];bones=[]
        for kind,bone,ts,v,_ in self.channels:
            vec=sample(ts,v,t,kind in (13,1))
            if kind in (13,1):
                if np.linalg.norm(vec)>1e-7:
                    quats.append(vec);bones.append(bone)
            elif vec[3]:m[bone,3,:3]=vec[:3]/vec[3]
        if quats:m[bones,:3,:3]=Rot.from_quat(quats).as_matrix().transpose(0,2,1)
        local=m.copy() if self.use_ik and self.ik else None
        for i,j in enumerate(self.rig):
            if j!=255:m[i]=m[i]@m[j]
        if local is not None:hr.solve(m,local,self.ik)
        return m

    def pose(self,t):
        m=self.matrices(t)
        pts=m[:,3,:3]
        if self.mesh is None:return pts,pts
        v,ids,w,faces,inv=self.mesh
        skin=inv@m[:len(inv)]
        xyz=np.zeros((len(v),3))
        for i in range(4):
            active=w[:,i]!=0
            xyz[active]+=np.einsum('ni,nij->nj',v[active],skin[ids[active,i],:,:3])*w[active,i,None]
        return pts,xyz

    def draw(self,t,width,height,skeleton=False,bone=None):
        pts,xyz=self.pose(t)
        require(len(xyz)>0 and np.isfinite(xyz).all(),"Sem geometria utilizável")
        if self.center is None:
            self.center=(xyz.min(0)+xyz.max(0))/2
            self.span=max(1,np.ptp(xyz,axis=0).max())
        scale=min(width*.82,height*.80)*self.zoom/self.span
        rotation=Rot.from_euler('yx',[self.yaw,self.pitch]).as_matrix().T
        def project(x):
            return ((x-self.center)@rotation)*scale+[width*.5,height*.50,0]
        screen=project(xyz);joints=project(pts);self.last=joints
        image=Image.new("RGB",(width,height),"#111722")
        draw=ImageDraw.Draw(image)
        floor=int(height*.91)
        for n in range(-12,13):
            draw.line((width/2+n*22,floor-32,width/2+n*80,height),fill='#202c3a')
        for delta in [-32,-24,-10,12,42]:draw.line((0,floor+delta,width,floor+delta),fill='#202c3a')
        if self.mesh:
            tri=screen[self.mesh[3]]
            normals=norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]))
            normals[normals[:,2]<0]*=-1
            light=np.clip(normals@np.array([-.45,-.67,.58]),0,1)
            depth=tri[:,:,2].mean(1)
            shade=(light*.85+np.clip(depth/height,-.12,.12)+.1).clip(0,1)
            colors=([48,63,89]+shade[:,None]*[192,159,128]).astype('uint8')
            edges=tri[:,:,:2].reshape(-1,6).round().astype(int).tolist()
            colors=colors.tolist()
            for i in depth.argsort():draw.polygon(edges[i],fill=tuple(colors[i]))
        if skeleton or not self.mesh:
            for i,j in enumerate(self.rig):
                if self.hector and i in (6,7,10,12,13,15,29,30,31,32):continue
                if j!=255:draw.line((*joints[i,:2],*joints[j,:2]),fill='#46e2d2',width=2)
            for x,y,z in joints:draw.ellipse((x-3,y-3,x+3,y+3),fill='#defbf5',outline='#125965')
            if self.hector:
                for target,_,start,end,pole in self.ik:
                    mid=self.rig[end]
                    x,y=joints[target,:2]
                    draw.rectangle((x-6,y-6,x+6,y+6),outline='#ffc55b',width=2)
                    draw.text((x+8,y-9),str(target),fill='#ffc55b')
                    u,v=joints[pole,:2]
                    draw.line((u,v,*joints[mid,:2]),fill='#d694e3',width=1)
                    draw.polygon([(u,v-5),(u-5,v),(u,v+5),(u+5,v)],fill='#e696f4')
                    draw.text((u+6,v),str(pole),fill='#ecaaff')
                for b in (10,15):
                    x,y=joints[b,:2]
                    draw.ellipse((x-5,y-5,x+5,y+5),outline='#88afff',width=2)
                    draw.text((x+6,y),str(b),fill='#a6bfff')
        if bone is not None:
            x,y=joints[bone,:2]
            draw.ellipse((x-7,y-7,x+7,y+7),outline='#ffc358',width=3)
            draw.text((x+9,y-6),str(bone),fill='#ffdb92')
        return image



